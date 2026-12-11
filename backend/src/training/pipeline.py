import os
import sys
from pathlib import Path

import yaml
import matplotlib.pyplot as plt

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if __package__ in (None, ""):
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.src.data.loading import load_data, save_processed_data
from backend.src.data.preparation import (
    handle_missing_values,
    validate_duplicates,
    validate_missing_values,
)
from backend.src.evaluation.supervised_eval import run_evaluation_supervised
from backend.src.features.engineering import build_features
from backend.src.mlops.model import (
    load_logged_model,
    run_mlflow_models,
    verify_model,
)
from backend.src.mlops.registry import register_model
from backend.src.mlops.tracking import track_linearegression
from backend.src.analysis.eda import create_eda_plots
from backend.src.training.supervised import run_supervised_learning

DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "raw" / "london_weather.csv"
PROCESSED_DATA_PATH = (DATA_DIR / "processed" / "processed_london_weather.csv")

procesed_data_path = PROCESSED_DATA_PATH
file_path = RAW_DATA_PATH


def main() -> None:

    with open(PROJECT_ROOT / "params.yaml", "r") as file:
        params = yaml.safe_load(file)

    df = load_data(file_path)

    print("Missing values:")
    missing_report = validate_missing_values(df)
    print(missing_report)
    print(f"Duplicate rows: {validate_duplicates(df)}")

    df = handle_missing_values(df)
    df = build_features(df)
    df = handle_missing_values(df)

    save_processed_data(df, procesed_data_path)

    models, x_test, y_test = (
        run_supervised_learning(df, params)
    )
    evaluation_results = run_evaluation_supervised(models, x_test, y_test)
    print(f"Evaluation regression models:\n{evaluation_results}")

    print("=" * 70)

    path = PROJECT_ROOT / "artifacts" / "evaluation" / "evaluation_results.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    evaluation_results.to_csv(path, index=False)

    linear_regression_name = "LinearRegression model"
    linear_regression = models[linear_regression_name]
    linear_regression_result = evaluation_results.loc[
        evaluation_results["Model"] == linear_regression_name
    ]
    if len(linear_regression_result) != 1:
        raise ValueError(
            "Expected exactly one evaluation result for the Linear Regression model."
        )

    linear_regression_metrics = {
        name: float(value)
        for name, value in linear_regression_result.iloc[0]
        .drop(labels=["Model"])
        .items()
    }

    print("Tracking the evaluated Linear Regression pipeline with MLflow...")
    tracking_results, best_params = track_linearegression(
        linear_regression,
        linear_regression_metrics,
    )
    tracking_run_id = str(tracking_results.iloc[0]["run_id"])

    print("Logging and verifying the existing pipeline with MLflow Models...")
    mlflow_results = run_mlflow_models(
        model=linear_regression,
        input_example=x_test.head(5),
        x_test=x_test,
        metrics=linear_regression_metrics,
        best_params=best_params,
        winning_run_id=tracking_run_id,
    )
    print(f"MLflow model URI: {mlflow_results['model_uri']}")
    print(f"MLflow tracking run: {tracking_run_id}")

    print("Registering and loading the logged model...")
    registered_model = register_model(mlflow_results["model_uri"])
    registered_model_uri = (f"models:/{registered_model.name}/{registered_model.version}")
    registered_pipeline = load_logged_model(registered_model_uri)
    verify_model(registered_pipeline, linear_regression, x_test)
    print(f"Registered model URI: {registered_model_uri}")

    create_eda_plots(df, models, x_test, y_test, evaluation_results)
    plt.show()


if __name__ == "__main__":
    # MLflow Projects sets this for its wrapper run; project tracking uses its own runs.
    os.environ.pop("MLFLOW_RUN_ID", None)
    main()
