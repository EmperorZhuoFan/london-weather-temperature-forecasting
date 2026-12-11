import json
import math
import os
import sqlite3
import uuid
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_DATABASE_PATH = (
    PROJECT_ROOT / "data" / "monitoring" / "monitoring_history.sqlite3"
)
LONDON_TIMEZONE = ZoneInfo("Europe/London")


class PredictionNotFoundError(LookupError):
    pass


class FeedbackAlreadyRecordedError(ValueError):
    pass


class InvalidObservationTimeError(ValueError):
    pass


def _utc_datetime(value: datetime | None = None) -> datetime:
    value = value or datetime.now(timezone.utc)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


class MonitoringStore:
    def __init__(self, database_path: Path | str | None = None):
        configured_path = database_path or os.environ.get(
            "MONITORING_DB_PATH", str(DEFAULT_DATABASE_PATH)
        )
        self.database_path = Path(configured_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS monitoring_runs (
                    run_id TEXT PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    data_source TEXT NOT NULL,
                    reference_rows INTEGER NOT NULL,
                    current_rows INTEGER NOT NULL,
                    drifted_column_share REAL,
                    mae REAL,
                    rmse REAL,
                    r2 REAL,
                    status TEXT NOT NULL,
                    alerts_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS production_predictions (
                    prediction_id TEXT PRIMARY KEY,
                    predicted_at TEXT NOT NULL,
                    forecast_date TEXT NOT NULL,
                    model_version TEXT NOT NULL,
                    predicted_temp REAL NOT NULL,
                    inputs_json TEXT NOT NULL,
                    actual_temp REAL,
                    observed_at TEXT
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_production_model_labels
                ON production_predictions (model_version, actual_temp)
                """
            )

    def record_monitoring_run(
        self,
        *,
        model_version: str,
        data_source: str,
        reference_rows: int,
        current_rows: int,
        metrics: dict[str, float | None],
        status: str,
        alerts: list[str],
        recorded_at: datetime | None = None,
    ) -> str:
        if not model_version.strip():
            raise ValueError("A model version is required for monitoring history.")
        if reference_rows < 0 or current_rows < 0:
            raise ValueError("Monitoring row counts cannot be negative.")
        for name, value in metrics.items():
            if value is not None and not math.isfinite(float(value)):
                raise ValueError(f"Monitoring metric {name!r} must be finite.")
        run_id = str(uuid.uuid4())
        timestamp = _utc_datetime(recorded_at).isoformat()
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO monitoring_runs (
                    run_id, recorded_at, model_version, data_source,
                    reference_rows, current_rows, drifted_column_share,
                    mae, rmse, r2, status, alerts_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    timestamp,
                    model_version,
                    data_source,
                    reference_rows,
                    current_rows,
                    metrics.get("drifted_column_share"),
                    metrics.get("mae"),
                    metrics.get("rmse"),
                    metrics.get("r2"),
                    status,
                    json.dumps(alerts),
                ),
            )
        return run_id

    def list_monitoring_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("History limit must be between 1 and 500.")
        with closing(self._connect()) as connection, connection:
            rows = connection.execute(
                """
                SELECT run_id, recorded_at, model_version, data_source,
                       reference_rows, current_rows, drifted_column_share,
                       mae, rmse, r2, status, alerts_json
                FROM monitoring_runs
                ORDER BY recorded_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        runs = []
        for row in rows:
            item = dict(row)
            item["alerts"] = json.loads(item.pop("alerts_json"))
            runs.append(item)
        return runs

    def record_prediction(
        self,
        *,
        prediction_id: str,
        predicted_at: datetime,
        forecast_date: date,
        model_version: str,
        predicted_temp: float,
        inputs: dict[str, float],
    ) -> None:
        if not math.isfinite(predicted_temp):
            raise ValueError("Predicted temperature must be finite.")
        with closing(self._connect()) as connection, connection:
            connection.execute(
                """
                INSERT INTO production_predictions (
                    prediction_id, predicted_at, forecast_date, model_version,
                    predicted_temp, inputs_json
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    prediction_id,
                    _utc_datetime(predicted_at).isoformat(),
                    forecast_date.isoformat(),
                    model_version,
                    predicted_temp,
                    json.dumps(inputs, allow_nan=False),
                ),
            )

    def record_actual(
        self,
        prediction_id: str,
        actual_temp: float,
        observed_at: datetime | None = None,
    ) -> None:
        if not math.isfinite(actual_temp):
            raise ValueError("Actual temperature must be finite.")
        observation_time = _utc_datetime(observed_at)
        if observation_time > datetime.now(timezone.utc):
            raise InvalidObservationTimeError(
                "Observation time cannot be in the future."
            )

        with closing(self._connect()) as connection, connection:
            prediction = connection.execute(
                """
                SELECT forecast_date, actual_temp
                FROM production_predictions
                WHERE prediction_id = ?
                """,
                (prediction_id,),
            ).fetchone()
            if prediction is None:
                raise PredictionNotFoundError(prediction_id)
            if prediction["actual_temp"] is not None:
                raise FeedbackAlreadyRecordedError(
                    f"Actual temperature is already recorded for {prediction_id}."
                )
            forecast_date = date.fromisoformat(prediction["forecast_date"])
            if observation_time.astimezone(LONDON_TIMEZONE).date() < forecast_date:
                raise InvalidObservationTimeError(
                    "Observation time cannot precede the forecast date."
                )
            result = connection.execute(
                """
                UPDATE production_predictions
                SET actual_temp = ?, observed_at = ?
                WHERE prediction_id = ? AND actual_temp IS NULL
                """,
                (actual_temp, observation_time.isoformat(), prediction_id),
            )
            if result.rowcount != 1:
                raise FeedbackAlreadyRecordedError(
                    f"Actual temperature is already recorded for {prediction_id}."
                )

    def production_performance(
        self, model_version: str
    ) -> dict[str, float | int | str | None]:
        query = """
            SELECT predicted_temp, actual_temp
            FROM production_predictions
            WHERE actual_temp IS NOT NULL AND model_version = ?
        """
        with closing(self._connect()) as connection, connection:
            rows = connection.execute(query, (model_version,)).fetchall()

        count = len(rows)
        if count == 0:
            return {
                "status": "INSUFFICIENT_LABELS",
                "label_count": 0,
                "mae": None,
                "rmse": None,
                "r2": None,
            }

        errors = [
            float(row["predicted_temp"]) - float(row["actual_temp"])
            for row in rows
        ]
        mae = sum(abs(error) for error in errors) / count
        rmse = math.sqrt(sum(error * error for error in errors) / count)
        actuals = [float(row["actual_temp"]) for row in rows]
        if count < 2:
            r2 = None
            status = "INSUFFICIENT_LABELS"
        else:
            actual_mean = sum(actuals) / count
            total_sum_squares = sum((actual - actual_mean) ** 2 for actual in actuals)
            residual_sum_squares = sum(error * error for error in errors)
            r2 = (
                1.0 - residual_sum_squares / total_sum_squares
                if total_sum_squares > 0
                else None
            )
            status = "METRICS_AVAILABLE" if r2 is not None else "R2_UNDEFINED"

        return {
            "status": status,
            "label_count": count,
            "mae": mae,
            "rmse": rmse,
            "r2": r2,
        }
