"""One-file process, verify, analyze and report pipeline."""
from pathlib import Path
from datetime import datetime, timezone
import uuid
from inspector import probe, wav_chunks
from processor import convert
from qc import analyze, overall, check
from report import write_reports


def run_one(source, out_dir, settings, config, source_filename=None):
    source = Path(source); out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    rid = uuid.uuid4().hex[:12]
    source_info = probe(source)
    display_name = Path(source_filename).name if source_filename else source.name
    source_info['filename'] = display_name
    stem = Path(display_name).stem[:80]
    out = out_dir / f"{stem}_clean.{settings['format']}"
    convert(source, out, settings)
    output_info = probe(out)
    output_info["filename"] = out.name
    if settings["format"] == "wav" and settings.get("inspect_chunks", True):
        chunks = wav_chunks(out)
        if not chunks["valid"] or not {"fmt ", "data"}.issubset({x["id"] for x in chunks["chunks"]}): raise RuntimeError("Output WAV structure verification failed.")
    elif settings["format"] == "wav": chunks = {"valid": None, "chunks": [], "note": "WAV chunk inspection was disabled in processing settings."}
    else: chunks = {"valid": None, "chunks": [], "note": "WAV chunk inspection does not apply to this output."}
    qc = analyze(out, output_info, config)
    # Output contract is explicit and independently inspected.
    expected = settings
    checks = qc["checks"]
    actual_depth = output_info.get("bit_depth")
    fmt_ok = output_info["format"].lower().find(settings["format"]) >= 0 or (settings["format"] == "wav" and "wav" in output_info["format"].lower())
    depth_ok = settings["format"] != "wav" or actual_depth == int(settings["bit_depth"])
    checks += [check("Output format", "PASS" if fmt_ok else "FAIL", output_info["format"], settings["format"], "Verified independently using FFprobe."), check("Output bit depth", "PASS" if depth_ok else "FAIL", actual_depth, settings["bit_depth"] if settings["format"] == "wav" else "codec-defined", "Verified using FFprobe; encoding label is not used as a substitute for inspection."), check("WAV chunks", "PASS" if chunks.get("valid") is True else "NOT CHECKED" if chunks.get("valid") is None else "FAIL", chunks.get("chunks", []), "fmt and data chunks", chunks.get("error", "Output structure inspected."))]
    if int(output_info["sample_rate"]) != int(settings["sample_rate"]): checks.append(check("Output sample rate", "FAIL", output_info["sample_rate"], settings["sample_rate"], "Output rate verification failed."))
    if int(output_info["channels"]) != int(settings["channels"]): checks.append(check("Output channels", "FAIL", output_info["channels"], settings["channels"], "Output channel verification failed."))
    result = {"id": rid, "filename": display_name, "processing_date": datetime.now(timezone.utc).isoformat(), "source": source_info, "processing": settings, "output": output_info, "qc": qc, "wav_chunks": chunks, "status": overall(checks), "checks": checks, "report_json": f"{rid}.json", "report_html": f"{rid}.html"}
    jp, hp = write_reports(out_dir, result)
    result["report_json"] = Path(jp).name; result["report_html"] = Path(hp).name
    # Rewrite now that filenames are final.
    write_reports(out_dir, result)
    return result
