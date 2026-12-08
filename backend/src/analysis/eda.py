import math

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib.figure import Figure
from sklearn.pipeline import Pipeline

target = "mean_temp"
weather_features = [
    "cloud_cover",
    "sunshine",
    "global_radiation",
    "max_temp",
    "min_temp",
    "precipitation",
    "pressure",
    "snow_depth",
]
model_names = {
    "Linear Regression": "LinearRegression model",
    "Decision Tree": "DecisionTreeRegressor model",
}


def plot_temperature_distribution(df: pd.DataFrame) -> Figure:
    """Plot the distribution of mean temperatures."""

    figure, axis = plt.subplots(figsize=(8, 5))
    sns.histplot(data=df, x=target, kde=True, ax=axis)
    axis.set(title="Temperature Distribution", xlabel="Mean temperature")
    figure.tight_layout()
    return figure


def plot_features_vs_target(df: pd.DataFrame) -> Figure:
    """Plot each weather feature against mean temperature."""

    columns = 2
    rows = math.ceil(len(weather_features) / columns)
    figure, axes = plt.subplots(
        rows, columns, figsize=(12, rows * 4), squeeze=False
    )

    for axis, feature in zip(axes.flat, weather_features):
        sns.scatterplot(
            data=df,
            x=feature,
            y=target,
            alpha=0.25,
            s=12,
            ax=axis,
        )
        axis.set_title(f"{feature} vs. {target}")

    for axis in axes.flat[len(weather_features):]:
        axis.set_visible(False)

    figure.tight_layout()
    return figure


def plot_correlation_heatmap(df: pd.DataFrame) -> Figure:
    """Plot correlations between numerical columns."""

    numeric_data = df.select_dtypes(include="number")
    correlations = numeric_data.corr()

    figure, axis = plt.subplots(figsize=(12, 10))
    sns.heatmap(
        correlations,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        center=0,
        ax=axis,
    )
    axis.set_title("Correlation Heatmap")
    figure.tight_layout()
    return figure


def plot_model_performance(evaluation_results: pd.DataFrame) -> Figure:
    """Compare Linear Regression and Decision Tree evaluation metrics."""

    required_models = list(model_names.values())
    model_results = evaluation_results[
        evaluation_results["Model"].isin(required_models)
    ].copy()
    missing_models = set(required_models) - set(model_results["Model"])
    if missing_models:
        raise ValueError(
            f"Missing evaluation results for: {', '.join(sorted(missing_models))}"
        )

    model_results["Model"] = model_results["Model"].map(
        {value: label for label, value in model_names.items()}
    )
    model_order = list(model_names)
    metrics = ["MAE", "RMSE", "R2"]

    figure, axes = plt.subplots(1, len(metrics), figsize=(15, 5))
    for axis, metric in zip(axes, metrics):
        sns.barplot(
            data=model_results,
            x="Model",
            y=metric,
            order=model_order,
            color="steelblue",
            ax=axis,
        )
        axis.set_title(metric)
        axis.set_xlabel("")
        axis.tick_params(axis="x", rotation=15)

    figure.suptitle("Model Performance Comparison")
    figure.tight_layout()
    return figure


def plot_actual_vs_predicted(
    models: dict[str, Pipeline],
    x_test: pd.DataFrame,
    y_test: pd.Series,
) -> Figure:
    """Plot actual temperatures against predictions from both models."""

    model_labels = {
        model_name: display_name
        for display_name, model_name in model_names.items()
    }
    missing_models = set(model_labels) - set(models)
    if missing_models:
        raise ValueError(
            f"Missing trained models: {', '.join(sorted(missing_models))}"
        )

    figure, axes = plt.subplots(1, len(model_labels), figsize=(12, 5))
    predictions = {
        model_name: models[model_name].predict(x_test)
        for model_name in model_labels
    }
    value_range = [
        y_test.min(),
        y_test.max(),
        *(prediction.min() for prediction in predictions.values()),
        *(prediction.max() for prediction in predictions.values()),
    ]
    lower, upper = min(value_range), max(value_range)

    for axis, (model_name, display_name) in zip(axes, model_labels.items()):
        sns.scatterplot(
            x=y_test,
            y=predictions[model_name],
            alpha=0.5,
            s=18,
            ax=axis,
        )
        axis.plot([lower, upper], [lower, upper], "r--")
        axis.set(
            title=display_name,
            xlabel="Actual mean temperature",
            ylabel="Predicted mean temperature",
        )

    figure.suptitle("Actual vs. Predicted Temperatures")
    figure.tight_layout()
    return figure


def create_eda_plots(
    df: pd.DataFrame,
    models: dict[str, Pipeline],
    x_test: pd.DataFrame,
    y_test: pd.Series,
    evaluation_results: pd.DataFrame,
) -> list[Figure]:
    """Create all EDA and model evaluation charts."""

    return [
        plot_temperature_distribution(df),
        plot_features_vs_target(df),
        plot_correlation_heatmap(df),
        plot_model_performance(evaluation_results),
        plot_actual_vs_predicted(models, x_test, y_test),
    ]
