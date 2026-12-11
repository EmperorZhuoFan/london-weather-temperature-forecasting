import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.src import api
from backend.src.monitoring import pipeline
from backend.src.monitoring.store import (
    FeedbackAlreadyRecordedError,
    InvalidObservationTimeError,
    MonitoringStore,
    PredictionNotFoundError,
)
from backend.src.monitoring.thresholds import evaluate_thresholds, load_thresholds


@pytest.mark.parametrize(
    "script",
    [
        "backend/src/training/pipeline.py",
        "backend/src/monitoring/pipeline.py",
    ],
)
def test_pipeline_scripts_import_from_outside_project_root(tmp_path, script):
    project_root = Path(__file__).resolve().parents[1]
    script_path = project_root / script
    subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import runpy, sys; "
                "runpy.run_path(sys.argv[1], run_name='import_check')"
            ),
            str(script_path),
        ],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )


def test_thresholds_use_validation_baseline_and_review_tolerances():
    thresholds = load_thresholds()
    baseline = thresholds["performance"]["review_limits"]
    status, alerts = evaluate_thresholds(
        {
            "drifted_column_share": 0.4,
            "mae": baseline["mae"],
            "rmse": baseline["rmse"],
            "r2": baseline["r2"],
        },
        thresholds,
    )

    assert status == "OK"
    assert alerts == []

    status, alerts = evaluate_thresholds(
        {
            "drifted_column_share": 0.1,
            "mae": baseline["mae"] + 0.1,
            "rmse": baseline["rmse"],
            "r2": baseline["r2"],
        },
        thresholds,
    )
    assert status == "WARNING"
    assert any("MAE" in alert for alert in alerts)


def test_thresholds_warn_on_drift_and_missing_metrics_are_not_ok():
    thresholds = load_thresholds()
    status, alerts = evaluate_thresholds(
        {
            "drifted_column_share": 0.6,
            "mae": None,
            "rmse": None,
            "r2": None,
        },
        thresholds,
    )

    assert status == "WARNING"
    assert any("Drifted column share" in alert for alert in alerts)
    assert any("partial" in alert for alert in alerts)

    status, alerts = evaluate_thresholds(
        {
            "drifted_column_share": None,
            "mae": None,
            "rmse": None,
            "r2": None,
        },
        thresholds,
    )
    assert status == "INSUFFICIENT_DATA"
    assert alerts


def test_monitoring_history_persists_runs_across_store_instances(tmp_path):
    database_path = tmp_path / "monitoring.sqlite3"
    store = MonitoringStore(database_path)
    run_id = store.record_monitoring_run(
        model_version="3",
        data_source="historical_holdout",
        reference_rows=20,
        current_rows=5,
        metrics={
            "drifted_column_share": 0.2,
            "mae": 1.5,
            "rmse": 2.0,
            "r2": 0.8,
        },
        status="OK",
        alerts=[],
        recorded_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    persisted_store = MonitoringStore(database_path)
    saved_runs = persisted_store.list_monitoring_runs()

    assert len(saved_runs) == 1
    assert saved_runs[0]["run_id"] == run_id
    assert saved_runs[0]["data_source"] == "historical_holdout"
    assert saved_runs[0]["model_version"] == "3"


def test_feedback_is_associated_and_performance_handles_insufficient_labels(tmp_path):
    store = MonitoringStore(tmp_path / "monitoring.sqlite3")
    prediction_id = "prediction-1"
    store.record_prediction(
        prediction_id=prediction_id,
        predicted_at=datetime.now(timezone.utc),
        forecast_date=date.today() - timedelta(days=2),
        model_version="api-model-a",
        predicted_temp=12.0,
        inputs={"cloud": 4.0},
    )

    assert store.production_performance("api-model-a") == {
        "status": "INSUFFICIENT_LABELS",
        "label_count": 0,
        "mae": None,
        "rmse": None,
        "r2": None,
    }

    store.record_actual(prediction_id, 10.0)
    one_label = store.production_performance("api-model-a")
    assert one_label["status"] == "INSUFFICIENT_LABELS"
    assert one_label["label_count"] == 1
    assert one_label["mae"] == 2.0
    assert one_label["r2"] is None

    store.record_prediction(
        prediction_id="prediction-1b",
        predicted_at=datetime.now(timezone.utc),
        forecast_date=date.today() - timedelta(days=2),
        model_version="api-model-a",
        predicted_temp=10.0,
        inputs={"cloud": 4.0},
    )
    store.record_actual("prediction-1b", 12.0)
    multiple_labels = store.production_performance("api-model-a")
    assert multiple_labels["status"] == "METRICS_AVAILABLE"
    assert multiple_labels["label_count"] == 2
    assert multiple_labels["r2"] == -3.0

    with pytest.raises(FeedbackAlreadyRecordedError):
        store.record_actual(prediction_id, 10.0)
    with pytest.raises(PredictionNotFoundError):
        store.record_actual("unknown", 10.0)


def test_feedback_rejects_observation_before_forecast_date(tmp_path):
    store = MonitoringStore(tmp_path / "monitoring.sqlite3")
    store.record_prediction(
        prediction_id="prediction-2",
        predicted_at=datetime.now(timezone.utc),
        forecast_date=date.today(),
        model_version="api-model-a",
        predicted_temp=12.0,
        inputs={"cloud": 4.0},
    )

    with pytest.raises(InvalidObservationTimeError):
        store.record_actual(
            "prediction-2",
            10.0,
            datetime.combine(date.today() - timedelta(days=1), datetime.min.time(), timezone.utc),
        )


def test_pipeline_runs_stages_in_order(monkeypatch):
    stages = []

    monkeypatch.setattr(
        pipeline,
        "prepare_monitoring_data",
        lambda: stages.append("prepare"),
    )
    monkeypatch.setattr(
        pipeline,
        "generate_predictions",
        lambda: stages.append("predict") or "model-v3",
    )
    monkeypatch.setattr(
        pipeline,
        "generate_monitoring_report",
        lambda model_version: stages.append(("report", model_version))
        or {"run_id": "run-1", "model_version": model_version,
            "data_source": "historical_holdout", "status": "OK", "metrics": {}},
    )

    result = pipeline.run_monitoring_pipeline()

    assert stages == ["prepare", "predict", ("report", "model-v3")]
    assert result["run_id"] == "run-1"


def test_pipeline_stops_after_failed_stage(monkeypatch):
    stages = []

    def fail_preparation():
        stages.append("prepare")
        raise FileNotFoundError("missing source")

    monkeypatch.setattr(pipeline, "prepare_monitoring_data", fail_preparation)
    monkeypatch.setattr(
        pipeline,
        "generate_predictions",
        lambda: stages.append("predict"),
    )

    with pytest.raises(FileNotFoundError, match="missing source"):
        pipeline.run_monitoring_pipeline()

    assert stages == ["prepare"]


def test_api_prediction_feedback_and_metrics_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "MONITORING_DB_PATH", str(tmp_path / "api-monitoring.sqlite3")
    )
    dates = pd.date_range("2019-01-01", "2019-12-31", freq="D")
    dataset_path = tmp_path / "london_weather.csv"
    pd.DataFrame(
        {
            "date": dates.strftime("%Y%m%d").astype(int),
            "cloud_cover": [day.day % 9 for day in dates],
            "sunshine": [day.dayofyear % 17 for day in dates],
            "global_radiation": [100 + day.dayofyear % 200 for day in dates],
            "precipitation": [day.dayofyear % 5 for day in dates],
            "pressure": [1000 + day.dayofyear % 25 for day in dates],
            "snow_depth": [0 for _ in dates],
            "mean_temp": [8 + day.month + day.day % 5 for day in dates],
        }
    ).to_csv(dataset_path, index=False)
    monkeypatch.setattr(api, "DATA_PATH", dataset_path)

    with TestClient(api.app) as client:
        prediction_response = client.post(
            "/api/predict",
            json={
                "date": "2020-07-22",
                "inputs": {
                    "cloud": 1,
                    "sunshine": 12,
                    "radiation": 280,
                    "precip": 0,
                    "pressure": 1022,
                    "snow": 0,
                },
            },
        )
        assert prediction_response.status_code == 200
        prediction = prediction_response.json()
        assert prediction["prediction_id"]
        assert prediction["model_version"].startswith("api-linear-regression-")
        assert prediction["predicted_at"]

        feedback_response = client.post(
            "/api/feedback",
            json={
                "prediction_id": prediction["prediction_id"],
                "actual_temp": 19.0,
            },
        )
        assert feedback_response.status_code == 200

        metrics_response = client.get(
            "/api/monitoring/production-performance",
            params={"model_version": prediction["model_version"]},
        )
        assert metrics_response.status_code == 200
        assert metrics_response.json()["label_count"] == 1
        assert metrics_response.json()["r2"] is None

        duplicate_response = client.post(
            "/api/feedback",
            json={
                "prediction_id": prediction["prediction_id"],
                "actual_temp": 20.0,
            },
        )
        assert duplicate_response.status_code == 409

