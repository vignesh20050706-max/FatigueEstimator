"""
REST API blueprint. All endpoints return JSON (except CSV downloads).
Local-only build: Mode A (Offline CSV), Mode B (Simulated Live Demo),
and Hardware Link (real or mock ESP32 push/poll).
"""
from __future__ import annotations

from flask import Blueprint, Response, jsonify, request

from ml.ml_model import load_active_model
from ml.rule_based_engine import load_thresholds
from services.csv_service import (
    CsvValidationError,
    analyze_records,
    compute_summary,
    export_csv,
    load_sample,
    template_csv,
    validate_and_parse,
)
from services.esp32_service import esp32_service
from services.simulation_service import engine as sim_engine

api = Blueprint("api", __name__, url_prefix="/api")

_model = load_active_model()


@api.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "model": _model.name,
        "thresholds_version": load_thresholds().get("version"),
    })


# ---------------------------------------------------------------- CSV --
@api.post("/csv/validate")
def csv_validate():
    """Strict validation + full analysis of an uploaded session CSV."""
    if "file" not in request.files:
        return jsonify({"ok": False, "errors": ["No file part in the request. Use form field 'file'."]}), 400
    f = request.files["file"]
    try:
        result = validate_and_parse(f.read(), f.filename or "upload.csv")
    except CsvValidationError as exc:
        return jsonify({"ok": False, "errors": exc.errors, "warnings": exc.warnings}), 422
    rows = analyze_records(result["records"], _model)
    return jsonify({
        "ok": True,
        "filename": f.filename,
        "warnings": result["warnings"],
        "row_count": len(rows),
        "summary": compute_summary(rows),
        "rows": rows,
    })


@api.get("/csv/sample")
def csv_sample():
    """Load the bundled sample session (same shape as an upload)."""
    try:
        raw = load_sample()
    except FileNotFoundError:
        return jsonify({"ok": False, "errors": ["sample-session.csv not found on disk."]}), 404
    result = validate_and_parse(raw, "sample-session.csv")
    rows = analyze_records(result["records"], _model)
    return jsonify({
        "ok": True,
        "filename": "sample-session.csv",
        "warnings": result["warnings"],
        "row_count": len(rows),
        "summary": compute_summary(rows),
        "rows": rows,
    })


@api.get("/csv/template")
def csv_template():
    return Response(
        template_csv(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=csv-template.csv"},
    )


@api.post("/csv/export")
def csv_export():
    """Export analyzed rows as CSV."""
    payload = request.get_json(silent=True) or {}
    rows = payload.get("rows")
    if not isinstance(rows, list) or not rows:
        return jsonify({"ok": False, "errors": ["Body must contain a non-empty 'rows' array."]}), 400
    csv_text = export_csv(rows)
    return Response(
        csv_text,
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=analyzed-session.csv"},
    )


# -------------------------------------------------------- sensor data --
@api.get("/sensor-data")
def sensor_data():
    """
    Latest reading.
      ?source=hardware -> latest ESP32 / mock packet
      ?source=simulation (default) -> latest simulation tick
    """
    source = request.args.get("source", "simulation")
    if source == "hardware":
        return jsonify({
            "ok": True,
            "source": "hardware",
            "reading": esp32_service.latest(),
            "status": esp32_service.get_status(),
        })
    packet = sim_engine.latest()
    return jsonify({"ok": True, "source": "simulation", **packet})


@api.post("/sensor-data")
def sensor_data_push():
    """Real ESP32 or fake_esp32.py pushes one JSON packet here."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "errors": ["Request body must be a JSON object."]}), 400
    packet = esp32_service.ingest_push(payload)
    return jsonify({"ok": True, "received": packet})


@api.get("/hardware/status")
def hardware_status():
    return jsonify({
        "ok": True,
        "status": esp32_service.get_status(),
        "latest": esp32_service.latest(),
    })


@api.get("/hardware/history")
def hardware_history():
    raw_limit = request.args.get("limit", "120")
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"ok": False, "errors": ["Query parameter 'limit' must be an integer."]}), 400
    limit = max(1, min(limit, 900))
    return jsonify({"ok": True, "rows": esp32_service.get_history(limit)})


@api.post("/hardware/poll")
def hardware_poll():
    """Start or stop polling a real/mock ESP32 at the given local IP."""
    payload = request.get_json(silent=True) or {}
    if payload.get("action") == "stop":
        esp32_service.stop_polling()
        return jsonify({"ok": True, "status": esp32_service.get_status()})
    ip = str(payload.get("ip", "")).strip()
    if not ip:
        return jsonify({"ok": False, "errors": ["Provide 'ip' (local/LAN address) or action='stop'."]}), 400
    try:
        esp32_service.start_polling(ip)
    except ValueError as exc:
        return jsonify({"ok": False, "errors": [str(exc)]}), 400
    return jsonify({"ok": True, "status": esp32_service.get_status()})


@api.post("/hardware/clear")
def hardware_clear():
    esp32_service.clear()
    return jsonify({"ok": True, "status": esp32_service.get_status()})


# ---------------------------------------------------------- simulation --
@api.post("/simulation/start")
def simulation_start():
    sim_engine.start()
    return jsonify({"ok": True, "running": True, **sim_engine.latest()})


@api.post("/simulation/stop")
def simulation_stop():
    sim_engine.stop()
    return jsonify({"ok": True, "running": False})


@api.post("/simulation/reset")
def simulation_reset():
    sim_engine.reset()
    return jsonify({"ok": True, **sim_engine.latest()})


@api.get("/simulation/history")
def simulation_history():
    raw_limit = request.args.get("limit", "300")
    try:
        limit = int(raw_limit)
    except ValueError:
        return jsonify({"ok": False, "errors": ["Query parameter 'limit' must be an integer."]}), 400
    limit = max(1, min(limit, 900))
    return jsonify({"ok": True, "rows": sim_engine.get_history(limit)})


@api.get("/simulation/status")
def simulation_status():
    return jsonify({"ok": True, **sim_engine.latest()})


@api.get("/thresholds")
def thresholds():
    return jsonify({"ok": True, "thresholds": load_thresholds()})