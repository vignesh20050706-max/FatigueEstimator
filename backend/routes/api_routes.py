"""
REST API blueprint. All endpoints return JSON (except CSV downloads).
Local-only demo build: Mode A (Offline CSV) + Mode B (Simulated Live Demo).
"""
from __future__ import annotations

from flask import Blueprint, Response, jsonify, request

from ml.rule_based_engine import RuleBasedFatigueModel, load_thresholds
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

api = Blueprint("api", __name__, url_prefix="/api")

_model = RuleBasedFatigueModel()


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


# ---------------------------------------------------------- simulation --
@api.get("/sensor-data")
def sensor_data():
    """Latest simulated sensor reading."""
    packet = sim_engine.latest()
    return jsonify({"ok": True, "source": "simulation", **packet})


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