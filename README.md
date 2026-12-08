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
python -m pip install -r requirements.txt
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

## Run MLflow parameter tracking

From the project root, run the tracking module:

```powershell
python -m backend.src.mlops.tracking
```

You can also run the script directly:

```powershell
python backend\src\mlflow\tracking\tracking.py
```

The experiment is recorded in `mlflow.db`, with comparison results saved under
`artifacts/mlflow_tracking/`.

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
