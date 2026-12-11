import hashlib
import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.src.data.loading import load_data
from backend.src.data.preparation import handle_missing_values
from backend.src.features.engineering import build_features
from backend.src.monitoring.store import (
    FeedbackAlreadyRecordedError,
    InvalidObservationTimeError,
    MonitoringStore,
    PredictionNotFoundError,
)
from backend.src.training.supervised import (
    load_params,
    prepare_model_data,
    split_data,
    train_linear_regression,
)

DATA_PATH = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "raw"
    / "london_weather.csv"
)
logger = logging.getLogger(__name__)
CORS_ORIGINS = [
    origin.strip()
    for origin in os.environ.get(
        "CORS_ORIGINS",
        "https://emperorzhuofan.github.io,http://localhost:8443,http://127.0.0.1:8443",
    ).split(",")
    if origin.strip()
]


class WeatherInputs(BaseModel):
    cloud: float = Field(ge=0, le=8)
    sunshine: float = Field(ge=0, le=16)
    radiation: float = Field(ge=0, le=350)
    precip: float = Field(ge=0, le=30)
    pressure: float = Field(ge=970, le=1050)
    snow: float = Field(ge=0, le=20)


class PredictionRequest(BaseModel):
    date: date
    inputs: WeatherInputs


class PredictionResponse(PredictionRequest):
    prediction_id: str
    predicted_at: datetime
    model_version: str
    temp: float
    low: float
    high: float
    category: Literal["cold", "hot", "rainy", "cloudy", "mild"]
    rule: str


class PredictionFeedback(BaseModel):
    prediction_id: str = Field(min_length=36, max_length=36)
    actual_temp: float = Field(allow_inf_nan=False)
    observed_at: datetime | None = None


class WeatherPredictor:
    def __init__(self, dataset_path: Path):
        data = handle_missing_values(load_data(dataset_path))
        self.history = data.copy()
        self.history["date"] = pd.to_datetime(
            self.history["date"], format="%Y%m%d", errors="raise"
        )
        self.history = self.history.sort_values("date").reset_index(drop=True)
        self.daily_climatology = self.history.groupby(
            self.history["date"].dt.strftime("%m-%d")
        )["mean_temp"].mean()

        model_data = handle_missing_values(build_features(data))
        x, y = prepare_model_data(model_data)
        x_train, x_test, y_train, y_test = split_data(x, y)
        params = load_params()
        model_fingerprint = hashlib.sha256()
        model_fingerprint.update(dataset_path.read_bytes())
        model_fingerprint.update(json.dumps(params, sort_keys=True).encode("utf-8"))
        for source_path in (
            Path(__file__),
            Path(__file__).parent / "features" / "engineering.py",
            Path(__file__).parent / "training" / "supervised.py",
        ):
            model_fingerprint.update(source_path.read_bytes())
        self.model_version = (
            f"api-linear-regression-{model_fingerprint.hexdigest()[:12]}"
        )

        validation_model = train_linear_regression(x_train, y_train, params)
        errors = np.abs(y_test - validation_model.predict(x_test))
        self.interval = float(np.quantile(errors, 0.9))
        self.model = train_linear_regression(x, y, params)

    def _recent_temperatures(
        self, prediction_date: date, history: pd.Series
    ) -> pd.Series:
        target = pd.Timestamp(prediction_date)
        if target <= self.history["date"].max():
            return history.tail(30).reset_index(drop=True)

        recent_days = pd.date_range(
            end=target - pd.Timedelta(days=1), periods=30, freq="D"
        )
        temperatures = []
        for day in recent_days:
            key = day.strftime("%m-%d")
            temperature = self.daily_climatology.get(key, np.nan)
            if pd.isna(temperature) and key == "02-29":
                adjacent_days = self.daily_climatology.reindex(["02-28", "03-01"])
                if adjacent_days.notna().all():
                    temperature = adjacent_days.mean()
            if pd.isna(temperature):
                raise ValueError(f"No historical temperature data is available for {key}.")
            temperatures.append(float(temperature))

        return pd.Series(temperatures)

    def predict(self, prediction_date: date, inputs: WeatherInputs) -> dict:
        history = self.history.loc[
            self.history["date"] < pd.Timestamp(prediction_date), "mean_temp"
        ]
        if len(history) < 30:
            raise ValueError("At least 30 earlier temperature observations are required.")

        recent = self._recent_temperatures(prediction_date, history)
        month = prediction_date.month
        features = pd.DataFrame(
            [
                {
                    "month_sin": np.sin(2 * np.pi * month / 12),
                    "month_cos": np.cos(2 * np.pi * month / 12),
                    "cloud_cover": inputs.cloud,
                    "sunshine": inputs.sunshine,
                    "global_radiation": inputs.radiation,
                    "precipitation": inputs.precip,
                    "pressure": inputs.pressure,
                    "snow_depth": inputs.snow,
                    "mean_temp_lag_1": recent.iloc[-1],
                    "mean_temp_lag_7": recent.iloc[-7],
                    "mean_temp_lag_30": recent.iloc[0],
                    "rolling_mean_7": recent.tail(7).mean(),
                    "rolling_mean_30": recent.mean(),
                }
            ]
        )
        temperature = float(self.model.predict(features)[0])
        category, rule = classify_weather(temperature, inputs)

        return {
            "date": prediction_date,
            "inputs": inputs,
            "temp": temperature,
            "low": temperature - self.interval,
            "high": temperature + self.interval,
            "category": category,
            "rule": rule,
        }


def classify_weather(temperature: float, inputs: WeatherInputs) -> tuple[str, str]:
    if inputs.snow > 0:
        return "cold", "Snow depth above 0 cm"
    if inputs.precip >= 1.5 and temperature > 2:
        return "rainy", "Precipitation of 1.5 mm or more"
    if temperature >= 23:
        return "hot", "Predicted temperature of 23°C or more"
    if temperature <= 6:
        return "cold", "Predicted temperature of 6°C or less"
    if inputs.cloud >= 6:
        return "cloudy", "Cloud cover of 6 oktas or more"
    return "mild", "Moderate temperature, light cloud and little rain"


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.predictor = WeatherPredictor(DATA_PATH)
    app.state.monitoring_store = MonitoringStore()
    yield


app = FastAPI(title="London Weather Forecast API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health(request: Request) -> dict[str, str]:
    return {"status": "ok" if hasattr(request.app.state, "predictor") else "starting"}


@app.post("/api/predict", response_model=PredictionResponse)
def predict_weather(
    prediction: PredictionRequest, request: Request
) -> PredictionResponse:
    try:
        result = request.app.state.predictor.predict(
            prediction.date, prediction.inputs
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    prediction_id = str(uuid4())
    predicted_at = datetime.now(timezone.utc)
    predictor = request.app.state.predictor
    try:
        request.app.state.monitoring_store.record_prediction(
            prediction_id=prediction_id,
            predicted_at=predicted_at,
            forecast_date=prediction.date,
            model_version=predictor.model_version,
            predicted_temp=result["temp"],
            inputs=prediction.inputs.model_dump(),
        )
    except sqlite3.Error as error:
        logger.exception(
            "Could not persist prediction; returning service unavailable."
        )
        raise HTTPException(
            status_code=503,
            detail="Prediction logging is unavailable; this prediction was not accepted.",
        ) from error

    return PredictionResponse(
        **result,
        prediction_id=prediction_id,
        predicted_at=predicted_at,
        model_version=predictor.model_version,
    )


@app.post("/api/feedback")
def record_prediction_feedback(
    feedback: PredictionFeedback, request: Request
) -> dict[str, str]:
    try:
        request.app.state.monitoring_store.record_actual(
            feedback.prediction_id,
            feedback.actual_temp,
            feedback.observed_at,
        )
    except PredictionNotFoundError as error:
        raise HTTPException(
            status_code=404, detail="Prediction ID was not found."
        ) from error
    except FeedbackAlreadyRecordedError as error:
        raise HTTPException(
            status_code=409, detail="Actual temperature is already recorded."
        ) from error
    except InvalidObservationTimeError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except sqlite3.Error as error:
        logger.exception("Could not persist prediction feedback.")
        raise HTTPException(
            status_code=503, detail="Prediction feedback storage is unavailable."
        ) from error
    return {"prediction_id": feedback.prediction_id, "status": "recorded"}


@app.get("/api/monitoring/runs")
def get_monitoring_runs(request: Request, limit: int = 50) -> list[dict]:
    try:
        return request.app.state.monitoring_store.list_monitoring_runs(limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except sqlite3.Error as error:
        logger.exception("Could not read batch monitoring history.")
        raise HTTPException(
            status_code=503, detail="Batch monitoring history is unavailable."
        ) from error


@app.get("/api/monitoring/production-performance")
def get_production_performance(
    model_version: str, request: Request
) -> dict[str, float | int | str | None]:
    try:
        return request.app.state.monitoring_store.production_performance(
            model_version
        )
    except sqlite3.Error as error:
        logger.exception("Could not read production monitoring metrics.")
        raise HTTPException(
            status_code=503, detail="Production monitoring history is unavailable."
        ) from error
