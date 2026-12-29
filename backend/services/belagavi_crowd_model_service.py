"""
ML Crowd Prediction Model trained strictly on belagavi_peak_crowd_2010_2030.csv.

Model selection rationale:
- belagavi_peak_crowd_2010_2030.csv is a longitudinal panel dataset (10 Belagavi sites
  across 2010-2030, 210 rows) with multiplicative site scales (17k to 1.19M),
  compound annual growth (~3-5%/yr), and a shared 2020-2022 pandemic shock/rebound.
- Tree ensembles (RandomForest / GradientBoosting) plateau on unseen future years
  because decision trees cannot extrapolate linear/exponential time trends.
- Log-Linear Bayesian Ridge Panel Regression models log(Modeled_Peak_Crowd) with
  site/category intercepts, site/category growth slopes, and 2020-2022 shock terms,
  automatically inferring L2 regularization via marginal likelihood maximization
  and providing exact 95% predictive confidence intervals without external assumptions.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any, Optional

from data.belagavi_peak_crowd_dataset import (
    BELAGAVI_SITE_TO_VENUE_ID,
    DEFAULT_BELAGAVI_PEAK_CROWD_PATH,
    BelagaviPeakCrowdRecord,
    load_belagavi_peak_crowd_dataset,
    parse_peak_window_months,
    resolve_site_name,
)

DEFAULT_MODEL_ARTIFACT_PATH = (
    Path(__file__).resolve().parents[1] / "data" / "belagavi_peak_crowd_model.json"
)


def _invert_matrix(matrix: list[list[float]]) -> list[list[float]]:
    """Invert a square matrix via Gauss-Jordan elimination with partial pivoting."""
    n = len(matrix)
    aug = [
        [float(matrix[i][j]) for j in range(n)]
        + [1.0 if i == j else 0.0 for j in range(n)]
        for i in range(n)
    ]
    for col in range(n):
        pivot_row = max(range(col, n), key=lambda r: abs(aug[r][col]))
        aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        diag = aug[col][col]
        if abs(diag) < 1e-15:
            raise ValueError("Singular matrix encountered while solving Bayesian Ridge.")
        inv_diag = 1.0 / diag
        for j in range(col, 2 * n):
            aug[col][j] *= inv_diag
        for r in range(n):
            if r != col and aug[r][col] != 0.0:
                factor = aug[r][col]
                for j in range(col, 2 * n):
                    aug[r][j] -= factor * aug[col][j]
    return [row[n:] for row in aug]


def _percentile(sorted_vals: list[int], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return float(sorted_vals[0])
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return float(sorted_vals[lo]) * (1.0 - frac) + float(sorted_vals[hi]) * frac


def _compute_regression_metrics(
    y_true: list[int],
    y_pred: list[float],
) -> dict[str, float]:
    n = len(y_true)
    if n == 0:
        return {"count": 0, "mae": 0.0, "rmse": 0.0, "mape_pct": 0.0, "r2": 0.0}
    abs_errs = [abs(float(yt) - yp) for yt, yp in zip(y_true, y_pred)]
    sq_errs = [(float(yt) - yp) ** 2 for yt, yp in zip(y_true, y_pred)]
    pct_errs = [
        abs(float(yt) - yp) / max(1.0, float(yt)) * 100.0
        for yt, yp in zip(y_true, y_pred)
    ]
    mean_y = sum(float(yt) for yt in y_true) / n
    ss_tot = sum((float(yt) - mean_y) ** 2 for yt in y_true)
    ss_res = sum(sq_errs)
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0
    return {
        "count": n,
        "mae": round(sum(abs_errs) / n, 2),
        "rmse": round(math.sqrt(sum(sq_errs) / n), 2),
        "mape_pct": round(sum(pct_errs) / n, 2),
        "r2": round(r2, 5),
    }


@dataclass
class _FittedBayesianRidge:
    feature_names: list[str]
    x_mean: list[float]
    weights: list[float]
    intercept: float
    alpha: float  # noise precision
    lam: float  # weight precision
    posterior_cov: list[list[float]]
    known_sites: list[str]
    known_categories: list[str]
    known_peak_seasons: list[str]
    known_peak_windows: list[str]

    def predict_log(self, x_row: list[float]) -> tuple[float, float]:
        mu = self.intercept + sum(
            val * w for val, w in zip(x_row, self.weights)
        )
        xc = [val - m for val, m in zip(x_row, self.x_mean)]
        var_w = 0.0
        p = len(xc)
        for i in range(p):
            if xc[i] == 0.0:
                continue
            row_cov = self.posterior_cov[i]
            dot = 0.0
            for j in range(p):
                if xc[j] != 0.0:
                    dot += row_cov[j] * xc[j]
            var_w += xc[i] * dot
        total_var = max(1e-12, (1.0 / self.alpha) + var_w)
        return mu, math.sqrt(total_var)


def _build_feature_vocab(
    records: list[BelagaviPeakCrowdRecord],
) -> tuple[list[str], list[str], list[str], list[str], list[str]]:
    sites = sorted({r.site for r in records})
    categories = sorted({r.category for r in records})
    seasons = sorted({r.peak_season for r in records})
    windows = sorted({r.peak_window for r in records})

    feature_names: list[str] = []
    feature_names.extend(f"Site_{s}" for s in sites)
    feature_names.extend(f"Category_{c}" for c in categories)
    feature_names.extend(f"Peak_Season_{ps}" for ps in seasons)
    feature_names.extend(f"Peak_Window_{pw}" for pw in windows)
    feature_names.extend(f"Site_{s}_x_t" for s in sites)
    feature_names.extend(f"Category_{c}_x_t" for c in categories)
    feature_names.extend(["t_global", "is_2020", "is_2021", "is_2022"])
    return feature_names, sites, categories, seasons, windows


def _encode_row(
    *,
    year: int,
    site: Optional[str],
    category: str,
    peak_season: str,
    peak_window: str,
    sites: list[str],
    categories: list[str],
    seasons: list[str],
    windows: list[str],
) -> list[float]:
    t = float(year - 2010)
    row: list[float] = []
    row.extend(1.0 if site == s else 0.0 for s in sites)
    row.extend(1.0 if category == c else 0.0 for c in categories)
    row.extend(1.0 if peak_season == ps else 0.0 for ps in seasons)
    row.extend(1.0 if peak_window == pw else 0.0 for pw in windows)
    row.extend(t if site == s else 0.0 for s in sites)
    row.extend(t if category == c else 0.0 for c in categories)
    row.extend(
        [
            t,
            1.0 if year == 2020 else 0.0,
            1.0 if year == 2021 else 0.0,
            1.0 if year == 2022 else 0.0,
        ]
    )
    return row


def _fit_bayesian_ridge(
    records: list[BelagaviPeakCrowdRecord],
    *,
    max_iter: int = 300,
    tol: float = 1e-6,
) -> _FittedBayesianRidge:
    feature_names, sites, categories, seasons, windows = _build_feature_vocab(records)
    X = [
        _encode_row(
            year=r.year,
            site=r.site,
            category=r.category,
            peak_season=r.peak_season,
            peak_window=r.peak_window,
            sites=sites,
            categories=categories,
            seasons=seasons,
            windows=windows,
        )
        for r in records
    ]
    y = [math.log(max(1, r.modeled_peak_crowd)) for r in records]

    n = len(X)
    p = len(feature_names)
    x_mean = [sum(X[i][j] for i in range(n)) / n for j in range(p)]
    y_mean = sum(y) / n

    Xc = [[X[i][j] - x_mean[j] for j in range(p)] for i in range(n)]
    yc = [y[i] - y_mean for i in range(n)]

    XtX = [
        [sum(Xc[i][a] * Xc[i][b] for i in range(n)) for b in range(p)]
        for a in range(p)
    ]
    Xty = [sum(Xc[i][a] * yc[i] for i in range(n)) for a in range(p)]

    y_var = sum(v * v for v in yc) / max(1, n)
    alpha = 1.0 / max(y_var, 1e-12)
    lam = 1.0

    for _ in range(max_iter):
        A = [
            [alpha * XtX[a][b] + (lam if a == b else 0.0) for b in range(p)]
            for a in range(p)
        ]
        S = _invert_matrix(A)
        rhs = [alpha * v for v in Xty]
        w = [sum(S[a][b] * rhs[b] for b in range(p)) for a in range(p)]

        trace_s = sum(S[a][a] for a in range(p))
        gamma = max(1e-12, p - lam * trace_s)
        w_sq = sum(v * v for v in w)
        rss = sum(
            (yc[i] - sum(Xc[i][j] * w[j] for j in range(p))) ** 2
            for i in range(n)
        )
        new_lam = gamma / max(w_sq, 1e-12)
        new_alpha = max(1e-12, (n - gamma)) / max(rss, 1e-12)

        if abs(new_lam - lam) < tol and abs(new_alpha - alpha) < tol:
            lam, alpha = new_lam, new_alpha
            break
        lam, alpha = new_lam, new_alpha

    A = [
        [alpha * XtX[a][b] + (lam if a == b else 0.0) for b in range(p)]
        for a in range(p)
    ]
    S = _invert_matrix(A)
    rhs = [alpha * v for v in Xty]
    w = [sum(S[a][b] * rhs[b] for b in range(p)) for a in range(p)]
    intercept = y_mean - sum(w[j] * x_mean[j] for j in range(p))

    return _FittedBayesianRidge(
        feature_names=feature_names,
        x_mean=x_mean,
        weights=w,
        intercept=intercept,
        alpha=alpha,
        lam=lam,
        posterior_cov=S,
        known_sites=sites,
        known_categories=categories,
        known_peak_seasons=seasons,
        known_peak_windows=windows,
    )


class BelagaviCrowdModelService:
    """
    Trained ML Crowd Predictor for Belagavi tourist places using belagavi_peak_crowd_2010_2030.csv.
    """

    _cache: dict[tuple[str, float, int], "BelagaviCrowdModelService"] = {}

    def __init__(
        self,
        dataset_path: Path = DEFAULT_BELAGAVI_PEAK_CROWD_PATH,
        *,
        max_train_year: int = 2026,
    ) -> None:
        self.dataset_path = dataset_path
        self.max_train_year = max_train_year
        self.records: list[BelagaviPeakCrowdRecord] = load_belagavi_peak_crowd_dataset(
            dataset_path
        )
        self._by_site_year: dict[tuple[str, int], BelagaviPeakCrowdRecord] = {
            (r.site, r.year): r for r in self.records
        }
        self._site_metadata: dict[str, BelagaviPeakCrowdRecord] = {}
        for r in sorted(self.records, key=lambda rec: rec.year):
            self._site_metadata[r.site] = r

        # Train strictly on non-projected rows (2010-2026) so future projections (2027-2030)
        # are genuine out-of-sample model forecasts rather than memorization.
        self.train_records = [
            r for r in self.records if r.year <= self.max_train_year
        ]
        if not self.train_records:
            self.train_records = list(self.records)

        self.model = _fit_bayesian_ridge(self.train_records)
        self.trained_at_utc = datetime.now(timezone.utc).isoformat()
        self._train_crowd_sorted = sorted(
            r.modeled_peak_crowd for r in self.train_records
        )
        self.evaluation_metrics = self._evaluate_temporal_splits()

    @classmethod
    def get_cached(
        cls,
        dataset_path: Path = DEFAULT_BELAGAVI_PEAK_CROWD_PATH,
        *,
        max_train_year: int = 2026,
    ) -> "BelagaviCrowdModelService":
        mtime = dataset_path.stat().st_mtime if dataset_path.exists() else 0.0
        key = (str(dataset_path.resolve()), mtime, max_train_year)
        if key not in cls._cache:
            cls._cache[key] = cls(dataset_path=dataset_path, max_train_year=max_train_year)
        return cls._cache[key]

    def _evaluate_temporal_splits(self) -> dict[str, Any]:
        splits: dict[str, Any] = {}

        def eval_split(
            split_name: str,
            train_end: int,
            test_start: int,
            test_end: int,
        ) -> None:
            tr = [r for r in self.records if r.year <= train_end]
            te = [r for r in self.records if test_start <= r.year <= test_end]
            if not tr or not te:
                return
            fitted = _fit_bayesian_ridge(tr)
            y_true = [r.modeled_peak_crowd for r in te]
            y_pred = [
                math.exp(
                    fitted.predict_log(
                        _encode_row(
                            year=r.year,
                            site=r.site,
                            category=r.category,
                            peak_season=r.peak_season,
                            peak_window=r.peak_window,
                            sites=fitted.known_sites,
                            categories=fitted.known_categories,
                            seasons=fitted.known_peak_seasons,
                            windows=fitted.known_peak_windows,
                        )
                    )[0]
                )
                for r in te
            ]
            splits[split_name] = {
                "train_years": f"{min(r.year for r in tr)}-{train_end}",
                "test_years": f"{test_start}-{test_end}",
                **_compute_regression_metrics(y_true, y_pred),
            }

        eval_split("baseline_to_2024_2025", 2023, 2024, 2025)
        eval_split("baseline_to_estimated_2026", 2025, 2026, 2026)
        eval_split("observed_to_projected_2027_2030", 2026, 2027, 2030)

        # In-sample fit on training split
        y_tr_true = [r.modeled_peak_crowd for r in self.train_records]
        y_tr_pred = [
            math.exp(
                self.model.predict_log(
                    _encode_row(
                        year=r.year,
                        site=r.site,
                        category=r.category,
                        peak_season=r.peak_season,
                        peak_window=r.peak_window,
                        sites=self.model.known_sites,
                        categories=self.model.known_categories,
                        seasons=self.model.known_peak_seasons,
                        windows=self.model.known_peak_windows,
                    )
                )[0]
            )
            for r in self.train_records
        ]
        splits["training_fit"] = {
            "train_years": f"{min(r.year for r in self.train_records)}-{self.max_train_year}",
            **_compute_regression_metrics(y_tr_true, y_tr_pred),
        }
        return splits

    def _classify_crowd_level(self, crowd_count: int) -> tuple[str, float]:
        pool = self._train_crowd_sorted
        p25 = _percentile(pool, 25.0)
        p50 = _percentile(pool, 50.0)
        p75 = _percentile(pool, 75.0)
        min_v = float(pool[0])
        max_v = max(float(pool[-1]), p75 + 1.0)

        if crowd_count <= p25:
            span = max(1.0, p25 - min_v)
            score = 0.10 + 0.15 * max(0.0, crowd_count - min_v) / span
            return "Low", round(min(1.0, max(0.05, score)), 3)
        if crowd_count <= p50:
            span = max(1.0, p50 - p25)
            score = 0.25 + 0.25 * (crowd_count - p25) / span
            return "Moderate", round(min(1.0, max(0.0, score)), 3)
        if crowd_count <= p75:
            span = max(1.0, p75 - p50)
            score = 0.50 + 0.25 * (crowd_count - p50) / span
            return "High", round(min(1.0, max(0.0, score)), 3)
        span = max(1.0, max_v - p75)
        score = 0.75 + 0.25 * min(1.0, (crowd_count - p75) / span)
        return "Very High", round(min(1.0, max(0.0, score)), 3)

    def _learned_site_cagr_pct(self, site: str) -> float:
        meta = self._site_metadata[site]
        x_2025 = _encode_row(
            year=2025,
            site=site,
            category=meta.category,
            peak_season=meta.peak_season,
            peak_window=meta.peak_window,
            sites=self.model.known_sites,
            categories=self.model.known_categories,
            seasons=self.model.known_peak_seasons,
            windows=self.model.known_peak_windows,
        )
        x_2026 = _encode_row(
            year=2026,
            site=site,
            category=meta.category,
            peak_season=meta.peak_season,
            peak_window=meta.peak_window,
            sites=self.model.known_sites,
            categories=self.model.known_categories,
            seasons=self.model.known_peak_seasons,
            windows=self.model.known_peak_windows,
        )
        mu_25, _ = self.model.predict_log(x_2025)
        mu_26, _ = self.model.predict_log(x_2026)
        return round((math.exp(mu_26 - mu_25) - 1.0) * 100.0, 2)

    def predict(
        self,
        site_or_venue_id: str,
        year: int,
        *,
        category: Optional[str] = None,
        peak_season: Optional[str] = None,
        peak_window: Optional[str] = None,
        month: Optional[int] = None,
    ) -> dict[str, Any]:
        """Predict peak-season crowd using the trained Log-Linear Bayesian Ridge model."""
        resolved_site = resolve_site_name(site_or_venue_id, self.model.known_sites)

        if resolved_site is not None:
            meta = self._site_metadata[resolved_site]
            eff_category = category or meta.category
            eff_season = peak_season or meta.peak_season
            eff_window = peak_window or meta.peak_window
            site_matched = True
            display_site = resolved_site
        else:
            if not category:
                raise ValueError(
                    f"Unknown Belagavi site '{site_or_venue_id}'. Provide one of the 10 "
                    "dataset sites (or pass 'category' to generalize by site category)."
                )
            if category not in self.model.known_categories:
                raise ValueError(
                    f"Unknown category '{category}'. Known categories: {', '.join(self.model.known_categories)}"
                )
            eff_category = category
            eff_season = peak_season or ""
            eff_window = peak_window or ""
            site_matched = False
            display_site = site_or_venue_id.strip()

        x_row = _encode_row(
            year=year,
            site=resolved_site,
            category=eff_category,
            peak_season=eff_season,
            peak_window=eff_window,
            sites=self.model.known_sites,
            categories=self.model.known_categories,
            seasons=self.model.known_peak_seasons,
            windows=self.model.known_peak_windows,
        )
        mu, std = self.model.predict_log(x_row)
        predicted_crowd = max(0, int(round(math.exp(mu))))
        lower_95 = max(0, int(round(math.exp(mu - 1.96 * std))))
        upper_95 = max(0, int(round(math.exp(mu + 1.96 * std))))

        crowd_level, norm_score = self._classify_crowd_level(predicted_crowd)
        growth_pct = (
            self._learned_site_cagr_pct(resolved_site)
            if resolved_site is not None
            else None
        )

        peak_months = parse_peak_window_months(eff_window) if eff_window else []
        in_peak_window: Optional[bool] = None
        if month is not None and peak_months:
            in_peak_window = month in peak_months

        csv_row = (
            self._by_site_year.get((resolved_site, year))
            if resolved_site is not None
            else None
        )
        dataset_reference: Optional[dict[str, Any]] = None
        if csv_row is not None:
            diff = predicted_crowd - csv_row.modeled_peak_crowd
            err_pct = round(
                (diff / max(1, csv_row.modeled_peak_crowd)) * 100.0, 2
            )
            dataset_reference = {
                "modeled_peak_crowd": csv_row.modeled_peak_crowd,
                "data_status": csv_row.data_status,
                "confidence_tier": csv_row.confidence_tier,
                "notes": csv_row.notes,
                "prediction_residual": diff,
                "prediction_error_pct": err_pct,
                "used_in_training": csv_row.year <= self.max_train_year,
            }

        return {
            "site": display_site,
            "matched_dataset_site": site_matched,
            "venue_id": BELAGAVI_SITE_TO_VENUE_ID.get(display_site),
            "year": year,
            "category": eff_category,
            "peak_season": eff_season or None,
            "peak_window": eff_window or None,
            "peak_months": peak_months,
            "requested_month": month,
            "in_peak_window": in_peak_window,
            "predicted_peak_crowd": predicted_crowd,
            "prediction_interval_95": {
                "lower": lower_95,
                "upper": upper_95,
            },
            "crowd_level": crowd_level,
            "normalized_crowd_score": norm_score,
            "estimated_annual_growth_pct": growth_pct,
            "model_name": "Log-Linear Bayesian Ridge Panel Regression",
            "prediction_target": "Modeled_Peak_Crowd",
            "training_years": f"{min(r.year for r in self.train_records)}-{self.max_train_year}",
            "dataset_reference": dataset_reference,
            "provenance_note": (
                "Predicted directly by the Log-Linear Bayesian Ridge model trained on "
                "belagavi_peak_crowd_2010_2030.csv (peak-season modeled figures; "
                "Confidence_Tier=Low; no external assumptions added)."
            ),
        }

    def predict_all_sites(
        self,
        year: int,
        *,
        month: Optional[int] = None,
        sort_by: str = "predicted_desc",
    ) -> list[dict[str, Any]]:
        results = [
            self.predict(site, year, month=month)
            for site in self.model.known_sites
        ]
        if sort_by == "predicted_asc":
            results.sort(key=lambda item: item["predicted_peak_crowd"])
        else:
            results.sort(key=lambda item: item["predicted_peak_crowd"], reverse=True)
        return results

    def get_site_series(
        self,
        site_or_venue_id: str,
        *,
        start_year: int = 2010,
        end_year: int = 2030,
    ) -> dict[str, Any]:
        resolved = resolve_site_name(site_or_venue_id, self.model.known_sites)
        if resolved is None:
            raise ValueError(
                f"Unknown Belagavi site '{site_or_venue_id}'. Known sites: {', '.join(self.model.known_sites)}"
            )
        meta = self._site_metadata[resolved]
        points = [
            self.predict(resolved, yr)
            for yr in range(start_year, end_year + 1)
        ]
        return {
            "site": resolved,
            "venue_id": BELAGAVI_SITE_TO_VENUE_ID.get(resolved),
            "category": meta.category,
            "peak_season": meta.peak_season,
            "peak_window": meta.peak_window,
            "estimated_annual_growth_pct": self._learned_site_cagr_pct(resolved),
            "series": points,
        }

    def get_model_info(self) -> dict[str, Any]:
        p25 = _percentile(self._train_crowd_sorted, 25.0)
        p50 = _percentile(self._train_crowd_sorted, 50.0)
        p75 = _percentile(self._train_crowd_sorted, 75.0)

        sites_info = []
        for site in self.model.known_sites:
            meta = self._site_metadata[site]
            sites_info.append(
                {
                    "site": site,
                    "venue_id": BELAGAVI_SITE_TO_VENUE_ID.get(site),
                    "category": meta.category,
                    "peak_season": meta.peak_season,
                    "peak_window": meta.peak_window,
                    "peak_months": parse_peak_window_months(meta.peak_window),
                    "learned_annual_growth_pct": self._learned_site_cagr_pct(site),
                }
            )

        return {
            "model_name": "Log-Linear Bayesian Ridge Panel Regression",
            "target_column": "Modeled_Peak_Crowd",
            "dataset_path": str(self.dataset_path),
            "dataset_total_rows": len(self.records),
            "training_rows": len(self.train_records),
            "training_years": f"{min(r.year for r in self.train_records)}-{self.max_train_year}",
            "held_out_projected_rows": len(self.records) - len(self.train_records),
            "feature_count": len(self.model.feature_names),
            "features": self.model.feature_names,
            "hyperparameters_inferred_by_evidence": {
                "noise_precision_alpha": round(self.model.alpha, 4),
                "weight_precision_lambda": round(self.model.lam, 4),
                "intercept_log": round(self.model.intercept, 6),
            },
            "crowd_level_thresholds_from_dataset": {
                "low_max_p25": round(p25, 1),
                "moderate_max_p50": round(p50, 1),
                "high_max_p75": round(p75, 1),
                "min_observed": self._train_crowd_sorted[0],
                "max_observed": self._train_crowd_sorted[-1],
            },
            "evaluation_metrics": self.evaluation_metrics,
            "sites": sites_info,
            "trained_at_utc": self.trained_at_utc,
        }

    def export_artifact(
        self,
        output_path: Path = DEFAULT_MODEL_ARTIFACT_PATH,
    ) -> Path:
        payload = {
            **self.get_model_info(),
            "weights": dict(
                zip(
                    self.model.feature_names,
                    [round(w, 8) for w in self.model.weights],
                )
            ),
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return output_path
