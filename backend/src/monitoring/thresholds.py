import math
from pathlib import Path
from typing import Any

import yaml


THRESHOLDS_PATH = Path(__file__).with_name("thresholds.yaml")


def load_thresholds(path: Path | str = THRESHOLDS_PATH) -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as file:
        thresholds = yaml.safe_load(file)
    if not isinstance(thresholds, dict):
        raise ValueError("Monitoring thresholds must be a YAML mapping.")

    drift_limit = thresholds["data_drift"]["max_drifted_column_share"]
    performance = thresholds["performance"]
    if not math.isfinite(float(drift_limit)) or not 0 <= drift_limit <= 1:
        raise ValueError("Drift share threshold must be between 0 and 1.")
    review_limits = performance["review_limits"]
    for metric in ("mae", "rmse", "r2"):
        value = review_limits.get(metric)
        if value is None or not math.isfinite(float(value)):
            raise ValueError(f"Missing or invalid {metric} review limit.")
    if review_limits["mae"] <= 0 or review_limits["rmse"] <= 0:
        raise ValueError("MAE and RMSE review limits must be positive.")
    return thresholds


def evaluate_thresholds(
    metrics: dict[str, float | None],
    thresholds: dict[str, Any],
) -> tuple[str, list[str]]:
    for name, value in metrics.items():
        if value is not None and not math.isfinite(float(value)):
            raise ValueError(f"Monitoring metric {name!r} must be finite.")
    alerts: list[str] = []
    missing: list[str] = []
    drift_share = metrics.get("drifted_column_share")
    if drift_share is not None:
        limit = thresholds["data_drift"]["max_drifted_column_share"]
        if drift_share > limit:
            alerts.append(
                f"Drifted column share {drift_share:.3f} exceeds review threshold {limit:.3f}."
            )
    else:
        missing.append("drifted column share")

    performance = thresholds["performance"]
    review_limits = performance["review_limits"]
    for metric in ("mae", "rmse"):
        value = metrics.get(metric)
        if value is None:
            missing.append(metric.upper())
            continue
        limit = review_limits[metric]
        if value > limit:
            alerts.append(
                f"{metric.upper()} {value:.3f} exceeds review threshold {limit:.3f}."
            )

    r2 = metrics.get("r2")
    if r2 is not None:
        limit = review_limits["r2"]
        if r2 < limit:
            alerts.append(f"R2 {r2:.3f} is below review threshold {limit:.3f}.")
    else:
        missing.append("R2")

    if alerts:
        if missing:
            alerts.append(
                "Threshold evaluation is partial; unavailable metrics: "
                + ", ".join(missing)
                + "."
            )
        return "WARNING", alerts
    if missing:
        return "INSUFFICIENT_DATA", [
            "Threshold evaluation is incomplete; unavailable metrics: "
            + ", ".join(missing)
            + "."
        ]
    return "OK", []
