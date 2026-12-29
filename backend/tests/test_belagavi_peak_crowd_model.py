"""Tests for the Belagavi Peak Crowd ML model trained on belagavi_peak_crowd_2010_2030.csv."""

from fastapi.testclient import TestClient
import pytest

from data.belagavi_peak_crowd_dataset import (
    load_belagavi_peak_crowd_dataset,
    parse_peak_window_months,
    resolve_site_name,
)
from services.belagavi_crowd_model_service import BelagaviCrowdModelService


def test_belagavi_peak_crowd_dataset_loads_210_rows_and_parses_windows() -> None:
    records = load_belagavi_peak_crowd_dataset()
    assert len(records) == 210
    sites = sorted({r.site for r in records})
    assert len(sites) == 10
    assert min(r.year for r in records) == 2010
    assert max(r.year for r in records) == 2030

    assert parse_peak_window_months("Oct-Jan") == [10, 11, 12, 1]
    assert parse_peak_window_months("Jul-Sep") == [7, 8, 9]
    assert parse_peak_window_months("Oct") == [10]
    assert parse_peak_window_months("Feb-Mar") == [2, 3]

    assert resolve_site_name("VEN-BGM-GOKAK-FALLS", sites) == "Gokak Falls"
    assert resolve_site_name("VEN-BGM-KITTUR-FORT", sites) == "Kittur Fort"
    assert resolve_site_name("unknown place xyz", sites) is None


def test_bayesian_ridge_model_trains_on_non_projected_and_generalizes() -> None:
    svc = BelagaviCrowdModelService()
    info = svc.get_model_info()

    assert info["training_rows"] == 170
    assert info["training_years"] == "2010-2026"
    assert info["held_out_projected_rows"] == 40

    metrics = info["evaluation_metrics"]
    assert metrics["baseline_to_2024_2025"]["r2"] >= 0.99
    assert metrics["baseline_to_estimated_2026"]["r2"] >= 0.99
    assert metrics["observed_to_projected_2027_2030"]["r2"] >= 0.995
    assert metrics["observed_to_projected_2027_2030"]["mape_pct"] <= 5.0

    # Predictions must come from the trained model (including out-of-sample 2027 and unseen 2031)
    pred_2027 = svc.predict("Rajahamsagad (Yellur) Fort", 2027, month=11)
    assert pred_2027["predicted_peak_crowd"] > 900_000
    assert pred_2027["prediction_interval_95"]["lower"] < pred_2027["predicted_peak_crowd"]
    assert pred_2027["prediction_interval_95"]["upper"] > pred_2027["predicted_peak_crowd"]
    assert pred_2027["in_peak_window"] is True
    assert pred_2027["dataset_reference"]["used_in_training"] is False
    assert pred_2027["dataset_reference"]["data_status"] == "projected"

    pred_2031 = svc.predict("Rajahamsagad (Yellur) Fort", 2031, month=6)
    assert pred_2031["predicted_peak_crowd"] > pred_2027["predicted_peak_crowd"]
    assert pred_2031["in_peak_window"] is False
    assert pred_2031["dataset_reference"] is None

    # Unknown site without category must raise rather than assuming values
    with pytest.raises(ValueError, match="Unknown Belagavi site"):
        svc.predict("Nonexistent Place", 2027)


def test_belagavi_model_api_endpoints_and_preview_integration(
    client: TestClient,
    isolated_unconfigured_env: None,
) -> None:
    info_resp = client.get("/crowd/belagavi-model/info")
    assert info_resp.status_code == 200
    info = info_resp.json()
    assert info["dataset_total_rows"] == 210
    assert len(info["sites"]) == 10

    pred_resp = client.post(
        "/crowd/belagavi-model/predict",
        json={"site": "VEN-BGM-GOKAK-FALLS", "year": 2028, "month": 8},
    )
    assert pred_resp.status_code == 200
    pred = pred_resp.json()
    assert pred["site"] == "Gokak Falls"
    assert pred["venue_id"] == "VEN-BGM-GOKAK-FALLS"
    assert pred["peak_window"] == "Jul-Sep"
    assert pred["in_peak_window"] is True
    assert pred["predicted_peak_crowd"] > 700_000
    assert pred["dataset_reference"]["data_status"] == "projected"
    assert pred["dataset_reference"]["used_in_training"] is False

    bad_resp = client.post(
        "/crowd/belagavi-model/predict",
        json={"site": "Unlisted Place", "year": 2027},
    )
    assert bad_resp.status_code == 422

    all_resp = client.get("/crowd/belagavi-model/predict-all?year=2027&sort_by=predicted_asc")
    assert all_resp.status_code == 200
    all_data = all_resp.json()
    assert all_data["total_sites"] == 10
    counts = [item["predicted_peak_crowd"] for item in all_data["predictions"]]
    assert counts == sorted(counts)

    series_resp = client.get("/crowd/belagavi-model/series?site=Kittur+Fort&start_year=2018&end_year=2030")
    assert series_resp.status_code == 200
    series = series_resp.json()
    assert series["site"] == "Kittur Fort"
    assert len(series["series"]) == 13

    # Verify /belagavi-preview-recommendations attaches ML predictions while preserving WR0001-WR0037
    preview = client.post(
        "/belagavi-preview-recommendations",
        json={
            "location": "Belagavi District",
            "available_time_minutes": 180,
            "budget": "500.00",
            "group_size": 2,
            "include_unknown_prices": True,
        },
    )
    assert preview.status_code == 200
    by_venue = {rec["venue"]["id"]: rec for rec in preview.json()["recommendations"]}
    assert by_venue["VEN-BGM-GOKAK-FALLS"]["belagavi_peak_crowd_prediction"]["site"] == "Gokak Falls"
    assert by_venue["VEN-BGM-KITTUR-FORT"]["belagavi_peak_crowd_prediction"]["site"] == "Kittur Fort"
    assert by_venue["VEN-BGM-KITTUR-FORT"]["crowd_estimate"]["crowd_estimate_status"] == "insufficient_data"
