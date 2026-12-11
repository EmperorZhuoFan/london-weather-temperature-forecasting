
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split
from backend.src.training.supervised import features, target


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROCESSED_DATA_PATH = (PROJECT_ROOT / "data" / "processed" / "processed_london_weather.csv")
MONITORING_DATA_DIR = PROJECT_ROOT / "data" / "monitoring"

def prepare_monitoring_data() -> None:
    if not PROCESSED_DATA_PATH.is_file():
        raise FileNotFoundError(
            f"Processed monitoring source is missing: {PROCESSED_DATA_PATH}"
        )
    df = pd.read_csv(PROCESSED_DATA_PATH)
    required_columns = features + [target]
    missing_columns = sorted(set(required_columns) - set(df.columns))
    if missing_columns:
        raise ValueError(
            "Processed monitoring data is missing columns: "
            + ", ".join(missing_columns)
        )
    if len(df) < 10:
        raise ValueError(
            "At least 10 rows are required for an 80/20 split with two rows "
            "in each comparison dataset."
        )

    x = df[features]
    y = df[target]

    x_reference, x_current, y_reference, y_current = train_test_split(
        x, y, test_size=0.2, shuffle=False
    )

    MONITORING_DATA_DIR.mkdir(parents=True, exist_ok=True)

    x_reference.to_csv(MONITORING_DATA_DIR / "reference_data.csv", index=False)
    x_current.to_csv(MONITORING_DATA_DIR / "current_data.csv", index=False)

    y_current.to_frame(name=target).to_csv(
        MONITORING_DATA_DIR / "current_targets.csv", index=False
    )
    y_reference.to_frame(name=target).to_csv(
        MONITORING_DATA_DIR / "reference_targets.csv", index=False
    )

    print("Monitoring datasets prepared.")
    print(f"Reference: {x_reference.shape}")
    print(f"Current: {x_current.shape}")


if __name__ == "__main__":
    prepare_monitoring_data()
