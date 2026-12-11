import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if __package__ in (None, ""):
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.src.monitoring.predict import generate_predictions
from backend.src.monitoring.prepare_data import prepare_monitoring_data
from backend.src.monitoring.report import generate_monitoring_report
from backend.src.monitoring.store import MonitoringStore


def run_monitoring_pipeline() -> dict:
    print("[1/3] Preparing historical reference/current datasets.")
    prepare_monitoring_data()

    print("[2/3] Generating predictions with the latest READY MLflow model.")
    model_version = generate_predictions()

    print("[3/3] Generating the Evidently report and recording monitoring history.")
    result = generate_monitoring_report(model_version=model_version)

    print(
        "Monitoring pipeline completed: "
        + json.dumps(
            {
                "run_id": result["run_id"],
                "model_version": result["model_version"],
                "data_source": result["data_source"],
                "status": result["status"],
                "metrics": result["metrics"],
            },
            sort_keys=True,
        )
    )
    return result


def print_history(limit: int) -> None:
    runs = MonitoringStore().list_monitoring_runs(limit=limit)
    if not runs:
        print("No monitoring runs have been recorded.")
        return
    for index, run in enumerate(runs):
        print(
            f"{run['recorded_at']} | {run['data_source']} | "
            f"model={run['model_version']} | status={run['status']} | "
            f"drift={run['drifted_column_share']} | MAE={run['mae']} | "
            f"RMSE={run['rmse']} | R2={run['r2']}"
        )
        for alert in run["alerts"]:
            print(f"  WARNING: {alert}")
        previous_run = next(
            (
                candidate
                for candidate in runs[index + 1 :]
                if candidate["model_version"] == run["model_version"]
                and candidate["data_source"] == run["data_source"]
            ),
            None,
        )
        if previous_run is not None:
            metric_changes = {
                metric: run[metric] - previous_run[metric]
                for metric in ("mae", "rmse", "r2")
                if run[metric] is not None and previous_run[metric] is not None
            }
            if metric_changes:
                print(
                    "  Change vs. older run with same model/source: "
                    + ", ".join(
                        f"{metric.upper()} {change:+.4f}"
                        for metric, change in metric_changes.items()
                    )
                )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run or inspect the London weather monitoring pipeline."
    )
    parser.add_argument(
        "--history",
        action="store_true",
        help="List persisted monitoring runs instead of running the pipeline.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=20,
        help="Maximum history rows to show (1-500).",
    )
    args = parser.parse_args()

    if args.history:
        print_history(args.limit)
    else:
        run_monitoring_pipeline()


if __name__ == "__main__":
    main()
