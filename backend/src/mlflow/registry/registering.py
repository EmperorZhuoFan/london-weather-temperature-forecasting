import mlflow
from mlflow import MlflowClient

from backend.src.mlflow.tracking.tracking import setup_tracking

MODEL_NAME = "LondonTemperatureForecasting"


def register_model(model_uri: str, model_name: str = MODEL_NAME):
    """Register the model logged by the current project workflow."""

    if not model_uri:
        raise ValueError("A logged MLflow model URI is required for registration.")

    setup_tracking()
    client = MlflowClient()

    print("=" * 60)
    print("MLFLOW MODEL REGISTRY")
    print("=" * 60)

    print(f"Model Name: {model_name}")
    print(f"Model URI: {model_uri}")

    registered_model = mlflow.register_model(model_uri=model_uri, name=model_name)

    print("Model registered successfully.")

    print(f"Registered Model: {registered_model.name}")
    print(f"Model Version: {registered_model.version}")

    model_version = client.get_model_version(
        name=model_name,
        version=registered_model.version,
    )
    if model_version.status != "READY":
        raise RuntimeError(
            f"Registered model version {model_version.version} is "
            f"{model_version.status}, not READY."
        )

    print("Registration verified.")
    print(f"Version: {model_version.version}")
    print(f"Status: {model_version.status}")
    print(f"Source: {model_version.source}")

    print("=" * 60)
    print("MLFLOW MODEL REGISTRY COMPLETED")
    print("=" * 60)

    return registered_model