# London Weather Forecast

This project includes a FastAPI backend that trains the existing linear-regression
pipeline from `data/raw/london_weather.csv` and a mobile-friendly React frontend.
Predictions use your selected daily weather conditions and temperature history
from the dataset. The API trains the model on startup, so no saved model artifact
is required.

The supplied historical dataset ends in 2020 and the app does not fetch live
weather data. For dates after the dataset, the model uses historical averages
for the matching calendar days to build its temperature lag features; daily
weather conditions are entered in the app.

## Run the API

From the project root:

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn backend.src.api:app --host 0.0.0.0 --port 8001
```

The API trains its model when it starts. Open `http://localhost:8001/docs` to
try the API, or check `http://localhost:8001/api/health`.

## Run with Docker

From the project root, build and start both containers on the same Compose
network:

```powershell
docker compose up --build -d
```

Open `http://localhost:8443`. The frontend's Nginx server forwards `/api/`
requests to the backend container. Check the API at
`http://localhost:8443/api/health`; Compose waits for the backend health check
before starting the frontend.

If ports 8443 or 8000 are already in use, set different host ports before
starting Compose (for example, `$env:FRONTEND_PORT = "8080"` and
`$env:BACKEND_PORT = "8001"`). Stop the containers with
`docker compose down`.

## Run the training pipeline

From the project root, run the training pipeline as a module:

```powershell
python -m backend.src.training.pipeline
```

The training pipeline can also be started directly from its file:

```powershell
python backend\src\training\pipeline.py
```

The pipeline records the MLflow experiment in `mlflow.db`, with comparison
results saved under `artifacts/mlflow_tracking/`. Running Python modules with
`-m` from the project root is the recommended form; direct pipeline execution
also resolves project imports when started from another working directory.

## Run the mobile-friendly frontend

In a second terminal:

```powershell
Set-Location "frontend"
pnpm install
pnpm dev -- --host 0.0.0.0
```

Open the address printed by Vite (normally `http://localhost:8443`). To try it
on a phone on the same Wi-Fi, open `http://<computer-ip>:8443`; Vite forwards
API requests to port 8001 on the computer. The UI is responsive for mobile
browsers; this project does not package a native iOS or Android application.

For a frontend hosted separately from the API, set `VITE_API_URL` to the API's
base URL when building the frontend.

## Publish the frontend with a laptop-hosted API

The `Deploy frontend to GitHub Pages` workflow publishes the frontend when
changes are pushed to `main`. It uses the repository variable `VITE_API_URL`
as the public HTTPS API base URL. Set that variable in the repository's
Settings under **Secrets and variables > Actions > Variables**.

To expose the local API for a demo, start the API and then run
`cloudflared tunnel --url http://127.0.0.1:8001`. Set `VITE_API_URL` to the
HTTPS `trycloudflare.com` URL it prints, then run the Pages workflow again.
The quick-tunnel URL changes when restarted, and predictions only work while
the laptop and API/tunnel process are online. The API allows the GitHub Pages
origin by default; override it with the comma-separated `CORS_ORIGINS`
environment variable if needed.

## API request

Send `POST /api/predict` with a date and weather input values:

```json
{
  "date": "2026-07-22",
  "inputs": {
    "cloud": 1,
    "sunshine": 12,
    "radiation": 280,
    "precip": 0,
    "pressure": 1022,
    "snow": 0
  }
}
```

The response contains the predicted mean temperature, a validation-based
prediction range, and a weather category used by the frontend.

## Model monitoring

Install the backend dependencies from the repository root, then run the
monitoring pipeline:

```powershell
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

### Prediction feedback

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

### Scheduling and troubleshooting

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
