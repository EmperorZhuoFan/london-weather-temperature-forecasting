# Model monitoring and prediction feedback

> Moved from the main README. For a project overview, see [`../README.md`](../README.md).

## Monitoring pipeline

Install the backend dependencies from the repository root, then run the
monitoring pipeline:

```bash
python -m pip install -r backend/requirements.txt
python -m backend.src.monitoring.pipeline
```

The pipeline prepares chronological reference/current splits from
`data/processed/processed_london_weather.csv`, predicts with the latest READY
MLflow model version, generates an Evidently report, evaluates the configured
review thresholds, and records the run in
`data/monitoring/monitoring_history.sqlite3`. These runs are labeled
`historical_holdout`; they are historical backtests, not live production
measurements. The pipeline does not train, register, or promote a model.

Start the Evidently UI in a separate terminal:

```powershell
python -m backend.src.monitoring.ui
```

Open `http://127.0.0.1:8050`. The dashboard uses the local `workspace` folder.
To inspect persisted monitoring runs and warnings:

```powershell
python -m backend.src.monitoring.pipeline --history --limit 20
```

Thresholds are configured in
`backend/src/monitoring/thresholds.yaml`. The performance baseline comes from
the existing chronological LinearRegression held-out evaluation in
`artifacts/evaluation/evaluation_results.csv`; a metric crossing that measured
validation limit asks for review, not an incident. The 0.5 drifted-column
share is aligned with Evidently's default dataset-level drift share and is also
only a review signal. Recalibrate these values against multiple time-based
validation windows before using them operationally. A threshold warning is
not an automatic production incident.

## Prediction feedback

The existing API model is trained locally at startup rather than loaded from
the MLflow registry. Each successful `POST /api/predict` now returns a
`prediction_id`, UTC `predicted_at`, and a stable model identifier derived from
the training data, parameters, and model implementation files. The API stores
those fields, the forecast date, predicted temperature, and input conditions
in the same SQLite database.
The API model identifier is distinct from an MLflow registry version.

When the observed temperature becomes available, associate it with the original
prediction ID:

```json
{
  "prediction_id": "<prediction_id from /api/predict>",
  "actual_temp": 18.4
}
```

Send that body to `POST /api/feedback`. `observed_at` is optional and defaults
to the current UTC time; a supplied timestamp cannot be in the future or
before the forecast date. Timestamps without a timezone are interpreted as
UTC. A prediction can be labeled only once. To calculate production metrics
for one model identifier, request
`GET /api/monitoring/production-performance?model_version=<model_version>`.
With no labels, or fewer than two labels, R2 is reported as unavailable rather
than fabricated; metrics are never calculated from the historical holdout and
presented as production feedback. A `METRICS_AVAILABLE` status means only that
the metrics were calculable; it is not a pass/fail production health verdict.

Set `MONITORING_DB_PATH` before starting the API or monitoring commands to use
a different SQLite file. The default database is local and is ignored by Git.
Docker Compose has no persistence volume for this database; because Compose is
intentionally unchanged, container users must configure a writable mounted
path themselves if records need to survive container replacement. The feedback
endpoint is not authenticated, so do not expose it as a public production
write endpoint without adding authentication and request controls.

## Scheduling and troubleshooting

For local Windows scheduling, create a task in **Task Scheduler** with a
time-based trigger and this action:

- **Program/script:** the `python.exe` from the environment used for the project
- **Add arguments:** `-m backend.src.monitoring.pipeline`
- **Start in:** the repository root directory

Schedule it after the processed dataset and registered model have been updated.
Review Task Scheduler's last-run result and inspect successful run metrics and
warnings using the history command above. Task Scheduler does not show command
output by default; configure output redirection to a log file if you need full
failure tracebacks. Do not schedule retraining or model promotion through this
task.

Common issues:

- **No READY model:** register a model version in the existing MLflow registry
  and confirm the tracking URI configured in
  `backend/src/mlops/tracking.py` points to the intended MLflow database.
- **Processed data missing:** run the existing data preparation workflow so
  `data/processed/processed_london_weather.csv` exists.
- **Dashboard has no runs:** run the monitoring pipeline successfully, then
  refresh the Evidently UI using the same repository `workspace` directory.
- **Feedback returns 404 or 409:** verify the prediction ID and whether feedback
  was already submitted for that prediction.
- **SQLite write errors:** verify the configured database path is writable.

This is a local monitoring and feedback foundation, not a production-ready
deployment: no live weather/label source, authentication, durable shared
database, or incident-response process is configured.
