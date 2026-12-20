from flask import Flask, render_template, request, redirect, url_for, flash, send_file, abort, jsonify
from pathlib import Path
from werkzeug.utils import secure_filename
import json, uuid, zipfile, shutil, os, secrets
from store import ROOT, UPLOADS_DIR, OUTPUTS_DIR, TEMP_DIR, load_config, save_config, all_results, add_result, reconcile_results
from pipeline import run_one
from inspector import probe

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024
UPLOADS, OUTPUTS = UPLOADS_DIR, OUTPUTS_DIR
ALLOWED = {"wav", "mp3", "flac", "m4a", "aac", "ogg"}
for directory in (UPLOADS, OUTPUTS, TEMP_DIR):
    directory.mkdir(parents=True, exist_ok=True)
reconcile_results()


def get_result(rid):
    return next((x for x in all_results() if x["id"] == rid), None)


@app.get("/")
def index():
    rows = all_results()
    totals = {k: sum(r.get("status") == k for r in rows) for k in ("PASS", "FAIL", "WARNING", "REVIEW")}
    totals["total"] = len(rows)
    return render_template("index.html", results=rows, totals=totals)


@app.post("/upload")
def upload():
    files = request.files.getlist("files")
    if not files or all(not f.filename for f in files):
        flash("Choose one or more audio files first.", "error"); return redirect(url_for("index"))
    config = load_config(); settings = config["processing"]
    form = request.form
    settings = {**settings, "format": form.get("format", settings["format"]), "sample_rate": int(form.get("sample_rate", settings["sample_rate"])), "channels": int(form.get("channels", settings["channels"])), "bit_depth": int(form.get("bit_depth", settings["bit_depth"])), "remove_metadata": form.get("remove_metadata") == "on", "inspect_chunks": form.get("inspect_chunks") == "on"}
    if settings["format"] not in {"wav", "flac", "mp3", "ogg", "m4a"} or settings["sample_rate"] not in (16000,22050,44100,48000,96000) or settings["channels"] not in (1,2) or settings["bit_depth"] not in (16,24,32):
        flash("One or more processing settings are invalid.", "error"); return redirect(url_for("index"))
    batch_id = uuid.uuid4().hex[:10]; batch_dir = OUTPUTS / batch_id; batch_dir.mkdir()
    batch_results = []
    for item in files:
        raw_name = item.filename or ""
        name = secure_filename(Path(raw_name).name)
        if not name or "." not in name or name.rsplit(".",1)[1].lower() not in ALLOWED:
            batch_results.append({"filename": raw_name or "(unnamed)", "status": "FAIL", "error": "Unsupported file type. Use WAV, MP3, FLAC, M4A, AAC or OGG."}); continue
        upload_id = uuid.uuid4().hex
        src = UPLOADS / f"{upload_id}_{name}"
        item.save(src)
        try:
            if src.stat().st_size == 0: raise ValueError("The uploaded file is empty.")
            result = run_one(src, batch_dir, settings, config, source_filename=name)
            result["batch_id"] = batch_id
            originals = UPLOADS / batch_id
            originals.mkdir(exist_ok=True)
            retained = f"{result['id']}_original{Path(name).suffix.lower()}"
            shutil.copy2(src, originals / retained)
            result["original_file"] = retained
            from report import write_reports
            write_reports(batch_dir, result)
            add_result(result); batch_results.append(result)
        except Exception as exc:
            batch_results.append({"filename": name, "status": "FAIL", "error": str(exc)})
        finally:
            src.unlink(missing_ok=True)
    summary = {"batch_id": batch_id, "results": batch_results, "total": len(batch_results), "passed": sum(x["status"] == "PASS" for x in batch_results), "failed": sum(x["status"] == "FAIL" for x in batch_results)}
    (batch_dir / "batch_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    with zipfile.ZipFile(batch_dir / "batch_download.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        for p in batch_dir.iterdir():
            if p.is_file() and p.name != "batch_download.zip": zf.write(p, p.name)
    return render_template("results.html", results=batch_results, batch_id=batch_id)


@app.get("/results/<rid>")
def result_page(rid):
    result = get_result(rid)
    if not result: abort(404)
    return render_template("results.html", results=[result], batch_id=result.get("batch_id"))


@app.get("/media/<rid>/<kind>")
def media(rid, kind):
    r = get_result(rid)
    if not r or kind not in ("original", "processed"): abort(404)
    if kind == "original":
        if not r.get("original_file"): abort(404)
        path = UPLOADS / r["batch_id"] / r["original_file"]
        if not path.is_file(): abort(404)
        return send_file(path, conditional=True, as_attachment=False)
    path = OUTPUTS / r["batch_id"] / r["output"]["filename"]
    if not path.is_file(): abort(404)
    return send_file(path, conditional=True, as_attachment=False)


@app.get("/download/<rid>/<kind>")
def download(rid, kind):
    r = get_result(rid)
    if not r: abort(404)
    folder = OUTPUTS / r["batch_id"]
    if kind == "audio": path = folder / r["output"]["filename"]
    elif kind in ("json", "html"): path = folder / r[f"report_{kind}"]
    else: abort(404)
    if not path.is_file(): abort(404)
    return send_file(path, as_attachment=True, download_name=path.name)


@app.get("/batch/<batch_id>.zip")
def batch_zip(batch_id):
    path = OUTPUTS / batch_id / "batch_download.zip"
    if not path.is_file(): abort(404)
    return send_file(path, as_attachment=True, download_name=f"vocal-qc-{batch_id}.zip")


@app.route("/settings", methods=["GET", "POST"])
def settings():
    config = load_config()
    if request.method == "POST":
        if request.form.get("reset"):
            save_config(json.loads((ROOT / "config" / "default_config.json").read_text(encoding="utf-8")))
            flash("Settings reset to Vocal Dataset Standard.", "success"); return redirect(url_for("settings"))
        try:
            q = config["qc"]
            q.update({"near_clip_dbfs": float(request.form["near_clip_dbfs"]), "clip_sample": float(request.form["clip_sample"]), "silence_threshold_dbfs": float(request.form["silence_threshold_dbfs"]), "min_silence_seconds": float(request.form["min_silence_seconds"]), "max_peak_dbfs": float(request.form["max_peak_dbfs"]), "min_duration_seconds": float(request.form["min_duration_seconds"]), "max_duration_seconds": float(request.form["max_duration_seconds"]), "max_dc_offset": float(request.form["max_dc_offset"])})
            if not (-120 <= q["silence_threshold_dbfs"] <= 0 and 0 < q["clip_sample"] <= 1 and 0 < q["min_silence_seconds"] <= 60 and 0 < q["min_duration_seconds"] < q["max_duration_seconds"] <= 86400 and -120 <= q["max_peak_dbfs"] <= 0 and 0 < q["max_dc_offset"] <= 1): raise ValueError("Thresholds are outside their valid ranges.")
            for key in ("peak", "clipping", "silence", "anomalies", "duration", "dc_offset", "integrity"): q[key] = request.form.get(key) == "on"
            save_config(config); flash("QC settings saved.", "success")
        except (ValueError, KeyError) as exc: flash(f"Settings were not saved: {exc}", "error")
        return redirect(url_for("settings"))
    return render_template("settings.html", config=config)


@app.get("/api/inspect")
def inspect_api():
    return jsonify({"available": bool(__import__("shutil").which("ffprobe"))})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
