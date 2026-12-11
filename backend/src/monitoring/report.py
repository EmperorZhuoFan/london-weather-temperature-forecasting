from pathlib import Path

import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from evidently import Dataset, DataDefinition, Report
from evidently.core.report import Snapshot
from evidently.core.datasets import Regression
from evidently.presets import (
    DataDriftPreset,
    DataSummaryPreset,
    RegressionPreset,
)
from evidently.sdk.models import PanelMetric
from evidently.sdk.panels import bar_plot_panel, counter_panel, line_plot_panel
from evidently.ui.workspace import Project, Workspace

from backend.src.training.supervised import features, target
from backend.src.monitoring.predict import latest_registered_model_version
from backend.src.monitoring.store import MonitoringStore
from backend.src.monitoring.thresholds import evaluate_thresholds, load_thresholds

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MONITORING_DIR = PROJECT_ROOT / "data" / "monitoring"
REPORT_DIR = PROJECT_ROOT / "artifacts" / "monitoring"

REFERENCE_PATH = MONITORING_DIR / "reference_predictions.csv"
CURRENT_PATH = MONITORING_DIR / "current_predictions.csv"
REPORT_PATH = REPORT_DIR / "monitoring_report.html"

WORKSPACE_PATH = PROJECT_ROOT / "workspace"
PROJECT_ID = "01a2636f-b7ee-7981-885e-20b507ce6c7d"
PROJECT_NAME = "London Weather Temperature Monitoring"
PROJECT_DESCRIPTION = (
    "Monitoring data drift, prediction drift, and regression performance "
    "for the London Weather forecasting model."
)


def configure_dashboard(project: Project) -> None:
    if project.dashboard.model().panels:
        return

    drift_columns = features + [target, "prediction"]
    project.dashboard.add_panel(
        counter_panel(
            title="Share of Drifted Columns",
            size="half",
            values=[
                PanelMetric(
                    legend="Drifted share",
                    metric="DriftedColumnsCount",
                    metric_labels={"value_type": "share"},
                )
            ],
        )
    )
    project.dashboard.add_panel(
        counter_panel(
            title="Regression Performance",
            size="full",
            values=[
                PanelMetric(legend="MAE", metric="MAE"),
                PanelMetric(legend="RMSE", metric="RMSE"),
                PanelMetric(legend="R2", metric="R2Score"),
            ],
        )
    )
    project.dashboard.add_panel(
        line_plot_panel(
            title="Mean Target vs Prediction",
            size="full",
            values=[
                PanelMetric(
                    legend="Observed temperature",
                    metric="MeanValue",
                    metric_labels={"column": target},
                ),
                PanelMetric(
                    legend="Predicted temperature",
                    metric="MeanValue",
                    metric_labels={"column": "prediction"},
                ),
            ],
        )
    )
    project.dashboard.add_panel(
        bar_plot_panel(
            title="Data Drift by Column",
            size="full",
            values=[
                PanelMetric(
                    legend=column,
                    metric="ValueDrift",
                    metric_labels={"column": column},
                )
                for column in drift_columns
            ],
        )
    )


def calculate_metrics(
    current_df: pd.DataFrame,
    drifted_column_share: float,
) -> dict[str, float]:
    required = features + [target, "prediction"]
    missing_columns = sorted(set(required) - set(current_df.columns))
    if missing_columns:
        raise ValueError(
            "Current monitoring predictions are missing columns: "
            + ", ".join(missing_columns)
        )
    if len(current_df) < 2:
        raise ValueError(
            "At least two labeled current rows are required to calculate R2."
        )
    evaluated = current_df[required].apply(pd.to_numeric, errors="coerce")
    if evaluated.isna().any().any():
        raise ValueError(
            "Current monitoring predictions contain missing or non-numeric values."
        )

    actual = evaluated[target]
    predicted = evaluated["prediction"]
    mse = mean_squared_error(actual, predicted)
    return {
        "drifted_column_share": drifted_column_share,
        "mae": float(mean_absolute_error(actual, predicted)),
        "rmse": float(mse**0.5),
        "r2": float(r2_score(actual, predicted)),
    }


def extract_drifted_column_share(snapshot: Snapshot) -> float:
    metric_type = "evidently:metric_v2:DriftedColumnsCount"
    for metric_result in snapshot.metric_results.values():
        location = getattr(metric_result, "metric_value_location", None)
        if (
            location is not None
            and location.metric.params.get("type") == metric_type
        ):
            return float(metric_result.share.value)
    raise ValueError(
        "Evidently report did not include the drifted-column share metric."
    )


def generate_monitoring_report(model_version: str | None = None) -> dict:
    model_version = model_version or latest_registered_model_version()
    reference_df = pd.read_csv(REFERENCE_PATH)
    current_df = pd.read_csv(CURRENT_PATH)

    required = features + [target, "prediction"]
    for dataset_name, dataset in (
        ("reference", reference_df),
        ("current", current_df),
    ):
        missing_columns = sorted(set(required) - set(dataset.columns))
        if missing_columns:
            raise ValueError(
                f"{dataset_name.capitalize()} predictions are missing columns: "
                + ", ".join(missing_columns)
            )
        if len(dataset) < 2:
            raise ValueError(
                f"At least two {dataset_name} rows are required for monitoring."
            )
        if dataset[required].isna().any().any():
            raise ValueError(
                f"{dataset_name.capitalize()} monitoring predictions contain missing values."
            )

    data_definition = DataDefinition(
        numerical_columns=features + [target, "prediction"],
        regression=[Regression(target=target, prediction="prediction")],
    )

    reference_dataset = Dataset.from_pandas(
        reference_df,
        data_definition=data_definition,
    )

    current_dataset = Dataset.from_pandas(
        current_df,
        data_definition=data_definition,
    )

    report = Report(
        [
            DataDriftPreset(),
            DataSummaryPreset(),
            RegressionPreset(),
        ]
    )

    snapshot = report.run(current_dataset, reference_dataset)
    metrics = calculate_metrics(
        current_df,
        extract_drifted_column_share(snapshot),
    )
    status, alerts = evaluate_thresholds(metrics, load_thresholds())
    ws = Workspace.create(str(WORKSPACE_PATH))
    project = ws.get_project(PROJECT_ID)
    if project is None:
        matching_projects = ws.search_project(PROJECT_NAME)
        if len(matching_projects) > 1:
            raise RuntimeError(
                f"Multiple Evidently projects are named {PROJECT_NAME!r}."
            )
        project = (
            matching_projects[0]
            if matching_projects
            else ws.create_project(PROJECT_NAME, PROJECT_DESCRIPTION)
        )

    configure_dashboard(project)
    ws.add_run(project.id, snapshot, include_data=False)

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    snapshot.save_html(str(REPORT_PATH))

    run_id = MonitoringStore().record_monitoring_run(
        model_version=model_version,
        data_source="historical_holdout",
        reference_rows=len(reference_df),
        current_rows=len(current_df),
        metrics=metrics,
        status=status,
        alerts=alerts,
    )

    print(f"Monitoring snapshot uploaded to Evidently dashboard: {project.id}")
    print(f"Monitoring run: {run_id} ({status})")
    for alert in alerts:
        print(f"WARNING: {alert}")
    print("Monitoring report generated successfully.")
    print(f"Report saved to: {REPORT_PATH}")
    return {
        "run_id": run_id,
        "model_version": model_version,
        "data_source": "historical_holdout",
        "metrics": metrics,
        "status": status,
        "alerts": alerts,
    }


if __name__ == "__main__":
    generate_monitoring_report()
