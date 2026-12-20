"""Practical, documented technical QC checks; heuristics require human review."""
import math
from datetime import datetime, timezone
import numpy as np
import soundfile as sf


def check(name, status, measured, expected, explanation, severity=None, timestamp=None):
    return {"name": name, "status": status, "measured": measured, "expected": expected, "explanation": explanation, "severity": severity, "timestamp": timestamp}


def analyze(path, info, config):
    q, checks = config["qc"], []
    try:
        data, rate = sf.read(path, dtype="float32", always_2d=True)
    except Exception as exc:
        return {"checks": [check("Integrity", "FAIL", str(exc), "Readable audio", "Decoder could not read the file.", "high")], "metrics": {}, "anomalies": []}
    if not len(data): return {"checks": [check("Integrity", "FAIL", "0 samples", "Non-empty audio", "Audio stream is empty.", "high")], "metrics": {}, "anomalies": []}
    finite = bool(np.isfinite(data).all())
    peak = float(np.max(np.abs(data)))
    peak_db = 20 * math.log10(max(peak, 1e-12))
    rms = float(np.sqrt(np.mean(np.square(data, dtype=np.float64))))
    rms_db = 20 * math.log10(max(rms, 1e-12))
    dc = np.mean(data, axis=0).tolist()
    duration = len(data) / rate
    metrics = {"peak": peak, "peak_dbfs": peak_db, "rms": rms, "rms_dbfs": rms_db, "dc_offset": dc, "duration_seconds": duration, "sample_rate": rate, "channels": data.shape[1], "samples": len(data), "clipped_samples": int(np.count_nonzero(np.abs(data) >= q["clip_sample"]))}
    if q.get("integrity", True): checks.append(check("Integrity", "PASS" if finite else "FAIL", "finite samples" if finite else "NaN/Inf samples", "Finite decoded samples", "Audio decoded successfully." if finite else "Non-finite samples detected.", None if finite else "high"))
    checks += [check("Peak", "PASS" if peak_db <= q["max_peak_dbfs"] else "WARNING", f"{peak_db:.2f} dBFS", f"≤ {q['max_peak_dbfs']} dBFS", "Sample peak level; this does not determine perceived loudness.", "medium" if peak_db > q["max_peak_dbfs"] else None)] if q.get("peak", True) else []
    if q.get("clipping", True):
        n = metrics["clipped_samples"]
        checks.append(check("Clipping", "FAIL" if n else ("WARNING" if peak_db >= q["near_clip_dbfs"] else "PASS"), f"{n} samples ≥ {q['clip_sample']} FS; peak {peak_db:.2f} dBFS", f"No samples ≥ {q['clip_sample']} FS; near-clip {q['near_clip_dbfs']} dBFS", "Digital full-scale sample heuristic; it cannot establish analog distortion.", "high" if n else ("medium" if peak_db >= q["near_clip_dbfs"] else None)))
    dcmax = max(abs(x) for x in dc)
    if q.get("dc_offset", True): checks.append(check("DC offset", "WARNING" if dcmax > q["max_dc_offset"] else "PASS", [round(x, 6) for x in dc], f"absolute per-channel mean ≤ {q['max_dc_offset']}", "Mean sample value per channel.", "medium" if dcmax > q["max_dc_offset"] else None))
    if q.get("duration", True):
        ok = q["min_duration_seconds"] <= duration <= q["max_duration_seconds"]
        checks.append(check("Duration", "PASS" if ok else "FAIL", round(duration, 3), f"{q['min_duration_seconds']}–{q['max_duration_seconds']} seconds", "Decoded sample count divided by sample rate.", None if ok else "medium"))
    checks += [check("Sample rate", "PASS" if rate in q["accepted_sample_rates"] else "WARNING", rate, q["accepted_sample_rates"], "Decoded sample rate.", "low" if rate not in q["accepted_sample_rates"] else None), check("Channels", "PASS" if data.shape[1] in q["accepted_channels"] else "WARNING", data.shape[1], q["accepted_channels"], "Decoded channel count.")]
    anomalies, silence_segments = [], []
    frame = max(1, int(rate * 0.05)); threshold = 10 ** (q["silence_threshold_dbfs"] / 20)
    frame_rms = np.sqrt(np.mean(np.square(data[:len(data)//frame*frame].reshape(-1, frame, data.shape[1]), dtype=np.float64), axis=(1, 2))) if len(data) >= frame else np.array([])
    silent = frame_rms < threshold
    if len(silent):
        starts = np.where(silent & ~np.r_[False, silent[:-1]])[0]; ends = np.where(silent & ~np.r_[silent[1:], False])[0]
        for a, b in zip(starts, ends):
            start, end = a * .05, min(duration, (b + 1) * .05)
            if end - start >= q["min_silence_seconds"]: silence_segments.append({"start": round(start, 3), "end": round(end, 3), "duration": round(end-start, 3), "threshold_dbfs": q["silence_threshold_dbfs"]})
    if q.get("silence", True): checks.append(check("Silence", "WARNING" if silence_segments else "PASS", silence_segments, f"No ≥ {q['min_silence_seconds']}s below {q['silence_threshold_dbfs']} dBFS", "50 ms frame RMS heuristic; intended silence may be valid.", "low" if silence_segments else None))
    if q.get("anomalies", True):
        for seg in silence_segments:
            if seg["start"] > 0 and seg["end"] < duration:
                anomalies.append({**seg, "type": "internal silence / possible dropout", "severity": "review", "method": "50 ms frame RMS threshold", "recommendation": "Listen to this region; quiet speech may trigger this heuristic."})
        # Adjacent-frame RMS changes are a screening signal, not proof of a fault.
        if len(frame_rms) > 2:
            changes = np.abs(np.diff(20*np.log10(np.maximum(frame_rms, 1e-8))))
            for ix in np.where(changes > 30)[0][:20]:
                t = round((ix+1)*.05, 3)
                anomalies.append({"timestamp": t, "type": "abrupt level change", "severity": "review", "method": "adjacent 50 ms frame RMS difference > 30 dB", "recommendation": "Listen around this timestamp; natural speech dynamics can trigger this heuristic."})
        checks.append(check("Anomaly screening", "REVIEW" if anomalies else "PASS", len(anomalies), "Human review if flagged", "Heuristic screening only; no anomaly is definitive.", "low" if anomalies else None))
    # Robust noise-floor estimate: 10th percentile of non-silent 50 ms frame RMS.
    nonsilent = frame_rms[frame_rms >= threshold]
    noise = float(np.percentile(nonsilent, 10)) if len(nonsilent) else 0
    metrics["noise_floor_estimate_dbfs"] = round(20*math.log10(max(noise, 1e-12)), 2)
    metrics["dynamic_range_estimate_db"] = round(float(np.percentile(20*np.log10(np.maximum(frame_rms, 1e-8)), 95) - np.percentile(20*np.log10(np.maximum(frame_rms, 1e-8)), 10)), 2) if len(frame_rms) else None
    checks.append(check("Loudness", "NOT CHECKED", None, "EBU R128 integrated loudness", "Reliable loudness measurement is not configured; RMS is reported separately."))
    return {"checks": checks, "metrics": metrics, "silence_segments": silence_segments, "anomalies": anomalies, "analysis_timestamp": datetime.now(timezone.utc).isoformat(), "limitations": ["Silence and anomaly checks are signal heuristics and need listening review.", "Noise floor and dynamic range are rough frame-RMS estimates, not standardized measurements.", "Peak samples alone cannot identify analog clipping or distortion."]}


def overall(checks):
    statuses = [c["status"] for c in checks]
    return "FAIL" if "FAIL" in statuses else "WARNING" if "WARNING" in statuses else "REVIEW" if "REVIEW" in statuses else "PASS"
