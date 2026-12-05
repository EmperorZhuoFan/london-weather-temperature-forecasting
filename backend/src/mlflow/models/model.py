import mlflow
import mlflow.sklearn
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from mlflow.tracking import MlflowClient
from sklearn.pipeline import Pipeline

from backend.src.mlflow.tracking.tracking import setup_tracking

MODEL_NAME = "LinearRegression_Final"


def get_best_parameters(winning_run_id: str) -> dict[str, bool]:
    """Retrieve the winning parameters from the existing tracking run."""

    winning_run = MlflowClient().get_run(winning_run_id)
    raw_params = winning_run.data.params
    best_params = {}

    for name, value in raw_params.items():
        name = name.split("__")[-1]
        if name in ("fit_intercept", "positive"):
            best_params[name] = value.lower() == "true"

    missing_params = {"fit_intercept", "positive"} - best_params.keys()
    if missing_params:
        raise ValueError("The tracking run is missing LinearRegression parameters: " + ", ".join(sorted(missing_params)))

    return best_params


def log_final_model(model: Pipeline, input_example: pd.DataFrame,
    metrics: dict[str, float], best_params: dict[str, bool], winning_run_id: str):
    """Log the already-fitted model with its existing metrics and schema."""

    signature = infer_signature(input_example, model.predict(input_example))

    with mlflow.start_run(run_name=MODEL_NAME):
        mlflow.log_params(best_params)
        mlflow.log_metrics({name: float(value) for name, value in metrics.items()})
        mlflow.set_tag("source_winning_run_id", winning_run_id)

        model_info = mlflow.sklearn.log_model(sk_model=model, name="model", signature=signature,
                                              input_example=input_example)

        print("Model logged successfully.")
        print(f"Model URI: {model_info.model_uri}")

        return model_info


def load_logged_model(model_uri: str):
    """Load the model from MLflow."""

    loaded_model = mlflow.sklearn.load_model(model_uri)
    print("Model loaded successfully.")
    return loaded_model


def verify_model(loaded_model, original_model: Pipeline, x_test: pd.DataFrame) -> None:
    """Verify that the loaded model produces the same predictions."""

    original_predictions = original_model.predict(x_test)
    loaded_predictions = loaded_model.predict(x_test)

    if not np.allclose(original_predictions, loaded_predictions):
        raise RuntimeError("Loaded model predictions do not match.")

    print("Model verification successful.")


def run_mlflow_models(model: Pipeline, input_example: pd.DataFrame, x_test: pd.DataFrame,
                      metrics: dict[str, float], best_params: dict[str, bool], winning_run_id: str) -> dict:
    """Log and verify the fitted model from the existing project workflow."""

    if input_example.empty:
        raise ValueError("An input example is required to log the model.")

    print("=" * 70)
    print("MLFLOW MODELS")
    print("=" * 70)

    setup_tracking()
    tracked_params = get_best_parameters(winning_run_id)
    if tracked_params != best_params:
        raise ValueError("Passed parameters do not match the MLflow tracking run.")

    model_info = log_final_model(
        model,
        input_example,
        metrics,
        tracked_params,
        winning_run_id,
    )
    loaded_model = load_logged_model(model_info.model_uri)
    verify_model(loaded_model, model, x_test)

    print("\n" + "=" * 70)
    print("MLFLOW MODELS COMPLETED")
    print("=" * 70)

    return {
        "model": model,
        "loaded_model": loaded_model,
        "model_uri": model_info.model_uri,
        "run_id": model_info.run_id,
        "best_params": tracked_params,
        "metrics": metrics,
    }
