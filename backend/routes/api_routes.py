"""
REST API blueprint. All endpoints return JSON. Local-only by design.
"""
from __future__ import annotations

import csv
import io

from flask import Blueprint, Response, jsonify, request, send_file

from services.csv_service import (
    CsvValidationError,
    analyze_records,
    compute_summary,
    export_csv,
    load_sample,
    template_csv,
    validate_and_parse,
)
from services.simulation_service import engine as sim_engine
from services.esp32_service import esp32_service
from ml.rule_based_engine import RuleBasedFatigueModel, load_thresholds

api = Blueprint("api", __name__, url_prefix="/api")

_model = RuleBasedFatigueModel()


@api.get("/health")
def health():
    return jsonify({"status": "ok", "model": _model.name, "thresholds_version": load_thresholds().get("version")})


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
    """Re-export the rows the client currently has (round-trips through the engine)."""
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
    Latest reading. Sources, in priority order:
      ?source=hardware  -> latest ESP32 buffer packet (poll or push)
      ?source=simulation or default -> latest simulation tick
    """
    source = request.args.get("source", "simulation")
    if source == "hardware":
        latest = esp32_service.latest()
        return jsonify({"ok": True, "source": "hardware", "reading": latest,
                        "status": esp32_service.get_status()})
    packet = sim_engine.latest()
    return jsonify({"ok": True, "source": "simulation", **packet})


@api.post("/sensor-data")
def sensor_data_push():
    """ESP32 pushes one JSON packet here. tolerant of missing optional fields."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"ok": False, "errors": ["Request body must be a JSON object."]}), 400
    packet = esp32_service.ingest_push(payload)
    return jsonify({"ok": True, "received": packet})


@api.get("/hardware/status")
def hardware_status():
    return jsonify({"ok": True, "status": esp32_service.get_status(),
                    "latest": esp32_service.latest()})


@api.post("/hardware/poll")
def hardware_poll():
    """Start/stop polling a real ESP32 at the given IP (Mode: Hardware Link)."""
    payload = request.get_json(silent=True) or {}
    ip = str(payload.get("ip", "")).strip()
    if payload.get("action") == "stop":
        esp32_service.stop_polling()
        return jsonify({"ok": True, "status": esp32_service.get_status()})
    if not ip:
        return jsonify({"ok": False, "errors": ["Provide 'ip' (ESP32 LAN address) or action='stop'."]}), 400
    esp32_service.start_polling(ip)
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


@api.get("/simulation/history")
def simulation_history():
    limit = min(int(request.args.get("limit", 300)), 900)
    return jsonify({"ok": True, "rows": sim_engine.get_history(limit)})


@api.get("/simulation/status")
def simulation_status():
    return jsonify({"ok": True, **sim_engine.latest()})


@api.get("/thresholds")
def thresholds():
    return jsonify({"ok": True, "thresholds": load_thresholds()})
