import json
from pathlib import Path

import mlflow
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline

PROJECT_ROOT = Path(__file__).resolve().parents[4]
tracking_uri = f"sqlite:///{(PROJECT_ROOT / 'mlflow.db').as_posix()}"
experiment_name = "London Temperature Forecasting"
output_dir = PROJECT_ROOT / "artifacts" / "mlflow_tracking"


def setup_tracking() -> None:
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    print(f"Tracking URI: {tracking_uri}")
    print(f"Experiment: {experiment_name}")


def track_linearegression(
    model: Pipeline,
    metrics: dict[str, float],
) -> tuple[pd.DataFrame, dict[str, bool]]:
    """Track the fitted project model and its existing evaluation results."""

    setup_tracking()

    estimator = model.named_steps.get("model")
    if not isinstance(estimator, LinearRegression):
        raise TypeError("The supplied pipeline must contain a LinearRegression model.")

    estimator_params = estimator.get_params(deep=False)
    best_params = {
        "fit_intercept": bool(estimator_params["fit_intercept"]),
        "positive": bool(estimator_params["positive"]),
    }

    run_name = "LinearRegression_Existing_Project_Pipeline"
    output_dir.mkdir(parents=True, exist_ok=True)
    comparison_path = output_dir / "linear_regression_runs.csv"
    best_params_path = output_dir / "best_linear_regression_params.json"

    with mlflow.start_run(run_name=run_name) as active_run:
        run_id = active_run.info.run_id
        mlflow.log_params(best_params)
        mlflow.log_metrics({name: float(value) for name, value in metrics.items()})
        mlflow.set_tag("model_type", "LinearRegression")
        mlflow.set_tag("source", "existing_project_pipeline")

        results_df = pd.DataFrame([{
            "run_id": run_id,
            "run_name": run_name,
            **best_params,
            **metrics,
        }])
        results_df.to_csv(comparison_path, index=False)

        best_model_info = {
            "model_type": "LinearRegression",
            "best_run_id": run_id,
            "best_params": best_params,
            "evaluation_metrics": {
                name: float(value) for name, value in metrics.items()
            },
        }
        with best_params_path.open("w", encoding="utf-8") as file:
            json.dump(best_model_info, file, indent=4)

        mlflow.log_artifact(str(comparison_path))
        mlflow.log_artifact(str(best_params_path))

    print("\nMLflow tracking completed successfully.")
    print(f"Tracked project run: {run_id}")
    print(f"Comparison saved: {comparison_path}")
    print(f"Best parameters saved: {best_params_path}")

    return results_df, best_params
