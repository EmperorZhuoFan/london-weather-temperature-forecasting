
from pathlib import Path

import pandas as pd
from mlflow.tracking import MlflowClient

from backend.src.mlops.registry import MODEL_NAME
from backend.src.mlops.model import load_logged_model
from backend.src.mlops.tracking import setup_tracking
from backend.src.training.supervised import features, target

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MONITORING_DIR = PROJECT_ROOT / "data" / "monitoring"


def latest_registered_model_version() -> str:
    setup_tracking()
    client = MlflowClient()
    versions = client.search_model_versions(f"name='{MODEL_NAME}'")
    ready_versions = [version for version in versions if version.status == "READY"]
    if not ready_versions:
        raise RuntimeError(
            f"No READY registered model versions found for {MODEL_NAME!r}."
        )
    latest_version = max(ready_versions, key=lambda version: int(version.version))
    return str(latest_version.version)


def generate_predictions() -> str:
    version = latest_registered_model_version()
    model_uri = f"models:/{MODEL_NAME}/{version}"

    print(f"Loading registered model: {model_uri}")
    model = load_logged_model(model_uri)

    for period in ["reference", "current"]:
        data = pd.read_csv(MONITORING_DIR / f"{period}_data.csv")
        targets = pd.read_csv(MONITORING_DIR / f"{period}_targets.csv")
        if target not in targets:
            raise ValueError(f"{period.capitalize()} targets lack {target!r}.")
        if len(data) != len(targets):
            raise ValueError(
                f"{period.capitalize()} feature and target row counts do not match."
            )
        if data[features].isna().any().any() or targets[target].isna().any():
            raise ValueError(
                f"{period.capitalize()} monitoring data contains missing values."
            )

        predictions = model.predict(data[features])

        monitoring_data = data.copy()
        monitoring_data[target] = targets[target].to_numpy()
        monitoring_data["prediction"] = predictions

        output_path = MONITORING_DIR / f"{period}_predictions.csv"
        monitoring_data.to_csv(output_path, index=False)

        print(f"{period.capitalize()} predictions: {len(predictions)}")
        print(f"Saved to: {output_path}")

    print(f"MLflow model version: {version}")
    return version


if __name__ == "__main__":
    generate_predictions()
