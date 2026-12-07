"""
AI-Based Operational Load and Fatigue Risk Assessment System
B.Tech graduation prototype - Flask entry point.

Run from the project root:
    python backend/app.py
Then open http://127.0.0.1:5000 in a browser (fully offline, no CDN).

Flask serves the frontend/ directory directly, so there is a single command
to start and zero CORS complexity.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent

# Make `services` and `ml` importable when launched as `python backend/app.py`
sys.path.insert(0, str(BACKEND_DIR))

from flask import Flask, send_from_directory  # noqa: E402

from routes.api_routes import api  # noqa: E402

app = Flask(
    __name__,
    static_folder=str(ROOT / "frontend"),
    static_url_path="",
)

app.register_blueprint(api)


@app.get("/")
def index():
    return send_from_directory(str(ROOT / "frontend"), "index.html")


@app.get("/<path:path>")
def static_files(path: str):
    return send_from_directory(str(ROOT / "frontend"), path)


if __name__ == "__main__":
    print("=" * 68)
    print(" AI-Based Operational Load and Fatigue Risk Assessment System")
    print(" Experimental student prototype - not a medical device.")
    print(f" Serving frontend from: {ROOT / 'frontend'}")
    print(" Open: http://127.0.0.1:5000")
    print("=" * 68)
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
