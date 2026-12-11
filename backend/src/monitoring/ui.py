import argparse
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_PATH = PROJECT_ROOT / "workspace"


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the Evidently monitoring UI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8050)
    args = parser.parse_args()

    evidently_cli = shutil.which("evidently")
    if evidently_cli is None:
        raise RuntimeError(
            "Evidently CLI is missing. Install project dependencies with "
            "`python -m pip install -r backend/requirements.txt`."
        )

    WORKSPACE_PATH.mkdir(parents=True, exist_ok=True)
    print(f"Starting Evidently UI at http://{args.host}:{args.port}")
    subprocess.run(
        [
            evidently_cli,
            "ui",
            "--workspace",
            str(WORKSPACE_PATH),
            "--host",
            args.host,
            "--port",
            str(args.port),
        ],
        check=True,
    )


if __name__ == "__main__":
    main()
