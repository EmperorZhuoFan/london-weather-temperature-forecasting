
import pandas as pd
import time

from sklearn.model_selection import train_test_split
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.tree import DecisionTreeRegressor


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
    y: pd.Series
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series]:
    """Split data chronologically into training and testing sets."""

    return train_test_split(
        x, y, test_size=0.2, shuffle=False
    )


def train_baseline(
    x_train: pd.DataFrame,
    y_train: pd.Series
) -> Pipeline:
    """Train the baseline regression model."""

    baseline = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", DummyRegressor(strategy="median"))
    ])

    baseline.fit(x_train, y_train)

    return baseline


def train_linear_regression(
    x_train: pd.DataFrame,
    y_train: pd.Series
) -> Pipeline:
    """Train Linear Regression using the previously selected parameters."""

    linear_regression = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", LinearRegression(fit_intercept=True))
    ])

    linear_regression.fit(x_train, y_train)

    return linear_regression


def train_decision_tree(
    x_train: pd.DataFrame,
    y_train: pd.Series
) -> Pipeline:
    """Train Decision Tree using the previously selected parameters."""

    decision_tree = Pipeline([
        ("preprocessor", create_preprocessor()),
        ("model", DecisionTreeRegressor(
            criterion="squared_error",
            max_depth=5,
            min_samples_split=2,
            min_samples_leaf=5,
            random_state=42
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
    df: pd.DataFrame
) -> tuple[dict[str, Pipeline], pd.DataFrame, pd.Series]:
    """Run the complete supervised learning workflow."""

    start_time = time.time()

    print("=" * 70)
    print("SUPERVISED LEARNING")
    print("=" * 70)

    print("Preparing model data...")
    x, y = prepare_model_data(df)

    print("Splitting data...")
    x_train, x_test, y_train, y_test = split_data(x, y)

    print("Training baseline...")
    baseline = train_baseline(x_train, y_train)

    print("Training Linear Regression...")
    linear_regression = train_linear_regression(x_train, y_train)

    print("Training Decision Tree...")
    decision_tree = train_decision_tree(x_train, y_train)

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
