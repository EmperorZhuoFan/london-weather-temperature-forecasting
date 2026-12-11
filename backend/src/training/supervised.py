import yaml

from pathlib import Path
import pandas as pd
import time

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor

# For DVC params.yaml file
def load_params() -> dict:
    """Load training parameteres from the params.yaml"""

    project_root = Path(__file__).resolve().parents[3]
    params_path = project_root / "params.yaml"

    with open(params_path, "r") as file:
        return yaml.safe_load(file)



features = [
    "month_sin", "month_cos", "cloud_cover", "sunshine",
    "global_radiation", "precipitation", "pressure",
    "snow_depth", "mean_temp_lag_1", "mean_temp_lag_7",
    "mean_temp_lag_30", "rolling_mean_7", "rolling_mean_30"
]

target = "mean_temp"


def prepare_model_data(
    df: pd.DataFrame
) -> tuple[pd.DataFrame, pd.Series]:
    """Separate features from the target."""

    df = df.copy()

    x = df[features]
    y = df[target]

    return x, y


def create_preprocessor() -> ColumnTransformer:
    """Create the numerical preprocessing pipeline."""

    numerical_transformer = Pipeline([
        ("scaler", StandardScaler())
    ])

    preprocessor = ColumnTransformer([
        ("num", numerical_transformer, features)
    ])

    return preprocessor


def split_data(
    x: pd.DataFrame,
    y: pd.Series,
    test_size: float=0.2
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Split data chronologically into training and testing sets."""

    return train_test_split(
        x, y, test_size=0.2, shuffle=False
    )


def train_baseline(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    params: dict
) -> Pipeline:
    """Train the baseline regression model."""

    baseline = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", DummyRegressor(strategy=params["training"]["baseline_model"]))
    ])

    baseline.fit(x_train, y_train)

    return baseline


def train_linear_regression(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    params: dict
) -> Pipeline:
    """Train Linear Regression using the previously selected parameters."""

    linear_regression = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", LinearRegression(fit_intercept=params["training"]["linear_regression"]["fit_intercept"]))
    ])

    linear_regression.fit(x_train, y_train)

    return linear_regression


def train_decision_tree(
    x_train: pd.DataFrame,
    y_train: pd.Series,
    params: dict
) -> Pipeline:
    """Train Decision Tree using the previously selected parameters."""

    tree_params = params["training"]["decision_tree"]

    decision_tree = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", DecisionTreeRegressor(
            criterion=tree_params["criterion"],
            max_depth=tree_params["max_depth"],
            min_samples_split=tree_params["min_samples_split"],
            min_samples_leaf=tree_params["min_samples_leaf"],
            random_state=params["training"]["random_state"]
        ))
    ])

    decision_tree.fit(x_train, y_train)

    return decision_tree


def build_models_registry(
    baseline: Pipeline,
    linear_regression: Pipeline,
    decision_tree: Pipeline
) -> dict[str, Pipeline]:
    """Register the trained models."""

    return {
        "Baseline model": baseline,
        "LinearRegression model": linear_regression,
        "DecisionTreeRegressor model": decision_tree
    }


def run_supervised_learning(
    df: pd.DataFrame, params: dict
) -> tuple[dict[str, Pipeline], pd.DataFrame, pd.Series]:
    """Run the complete supervised learning workflow."""

    start_time = time.time()

    print("=" * 70)
    print("SUPERVISED LEARNING")
    print("=" * 70)

    print("Preparing model data...")
    x, y = prepare_model_data(df)

    print("Splitting data...")
    x_train, x_test, y_train, y_test = split_data(x, y, test_size=params["data"]["test_size"])

    print("Training baseline...")
    baseline = train_baseline(x_train, y_train, params)

    print("Training Linear Regression...")
    linear_regression = train_linear_regression(x_train, y_train, params)

    print("Training Decision Tree...")
    decision_tree = train_decision_tree(x_train, y_train, params)

    models = build_models_registry(
        baseline,
        linear_regression,
        decision_tree
    )

    print("-" * 70)
    print("SUPERVISED LEARNING COMPLETED")
    print(f"Total time: {time.time() - start_time:.2f} seconds")
    print("=" * 70)

    return models, x_test, y_test
