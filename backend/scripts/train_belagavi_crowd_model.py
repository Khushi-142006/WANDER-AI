"""
Train, benchmark, and export the Belagavi Peak Crowd ML model from
belagavi_peak_crowd_2010_2030.csv.

Usage:
    ./venv/bin/python scripts/train_belagavi_crowd_model.py
    python3 scripts/train_belagavi_crowd_model.py   # also verifies sklearn parity if installed
"""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.belagavi_crowd_model_service import (  # noqa: E402
    DEFAULT_MODEL_ARTIFACT_PATH,
    BelagaviCrowdModelService,
)


def main() -> None:
    svc = BelagaviCrowdModelService()
    artifact_path = svc.export_artifact(DEFAULT_MODEL_ARTIFACT_PATH)
    info = svc.get_model_info()

    print(f"Model: {info['model_name']}")
    print(f"Dataset: {info['dataset_path']} ({info['dataset_total_rows']} rows)")
    print(
        f"Trained on {info['training_rows']} non-projected rows ({info['training_years']}); "
        f"held out {info['held_out_projected_rows']} projected rows."
    )
    print(
        f"Evidence-inferred precisions: alpha={info['hyperparameters_inferred_by_evidence']['noise_precision_alpha']}, "
        f"lambda={info['hyperparameters_inferred_by_evidence']['weight_precision_lambda']}"
    )
    print("\nTemporal Evaluation Metrics:")
    for split_name, metrics in info["evaluation_metrics"].items():
        print(f"  {split_name:32s}: {metrics}")

    print(f"\nExported trained model artifact to: {artifact_path}")

    # Optional parity check if scikit-learn is available in the active interpreter
    try:
        import math
        import numpy as np
        from sklearn.linear_model import BayesianRidge

        from services.belagavi_crowd_model_service import _encode_row

        X_tr = np.array(
            [
                _encode_row(
                    year=r.year,
                    site=r.site,
                    category=r.category,
                    peak_season=r.peak_season,
                    peak_window=r.peak_window,
                    sites=svc.model.known_sites,
                    categories=svc.model.known_categories,
                    seasons=svc.model.known_peak_seasons,
                    windows=svc.model.known_peak_windows,
                )
                for r in svc.train_records
            ]
        )
        y_tr = np.array([math.log(r.modeled_peak_crowd) for r in svc.train_records])
        sk = BayesianRidge(fit_intercept=True, max_iter=300, tol=1e-6).fit(X_tr, y_tr)
        max_w_diff = float(np.max(np.abs(sk.coef_ - np.array(svc.model.weights))))
        print(f"\nscikit-learn BayesianRidge parity check: max |coef_diff| = {max_w_diff:.3e}")
    except ImportError:
        pass


if __name__ == "__main__":
    main()
