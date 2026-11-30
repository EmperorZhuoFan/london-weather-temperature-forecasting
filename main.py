from pathlib import Path

import matplotlib.pyplot as plt

from backend.src.data.loading import load_data, save_processed_data
from backend.src.data.preparation import (
    handle_missing_values,
    validate_duplicates,
    validate_missing_values,
)
from backend.src.evaluation.supervised_eval import run_evaluation_supervised
from backend.src.feature_engineering.feature_engineering import build_features
from backend.src.models.eda import create_eda_plots
from backend.src.models.supervised import run_supervised_learning

PROJECT_ROOT = Path(__file__).resolve().parent
DATA_DIR = PROJECT_ROOT / "data"

procesed_data_path = Path(DATA_DIR / "processed" / "processed_london_weather.csv")
file_path = Path(DATA_DIR / "raw" / "london_weather.csv")



def main() -> None:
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
        run_supervised_learning(df)
    )
    evaluation_results = run_evaluation_supervised(models,
                                                   x_test, y_test)
    print(f"Evaluation regression models:\n{evaluation_results}")

    print("=" * 70)

    path = PROJECT_ROOT / "artifacts" / "evaluation" / "evaluation_results.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    evaluation_results.to_csv(path, index=False)

    create_eda_plots(df, models, x_test, y_test, evaluation_results)
    plt.show()


if __name__ == "__main__":
    main()
