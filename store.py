"""JSON-backed local result and configuration storage."""
import json
from pathlib import Path

ROOT = Path(__file__).parent
UPLOADS_DIR = ROOT / "uploads"
OUTPUTS_DIR = ROOT / "outputs"
TEMP_DIR = ROOT / "temp"
CONFIG_PATH = ROOT / "config" / "user_config.json"
INDEX_PATH = OUTPUTS_DIR / "index.json"
for directory in (UPLOADS_DIR, OUTPUTS_DIR, TEMP_DIR, CONFIG_PATH.parent):
    directory.mkdir(parents=True, exist_ok=True)


def load_config():
    path = CONFIG_PATH if CONFIG_PATH.exists() else ROOT / "config" / "default_config.json"
    return json.loads(path.read_text(encoding="utf-8"))


def save_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")


def all_results():
    try:
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []


def add_result(result):
    rows = all_results()
    rows.insert(0, result)
    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps(rows, indent=2), encoding="utf-8")


def reconcile_results():
    """Restore library entries from per-file reports if the index is incomplete."""
    rows = all_results()
    known = {row.get("id") for row in rows if row.get("id")}
    for report_path in OUTPUTS_DIR.glob("*/*.json"):
        if report_path.name in {"batch_summary.json", "index.json"}:
            continue
        try:
            result = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if result.get("id") and result["id"] not in known and result.get("output") and result.get("filename"):
            result.setdefault("batch_id", report_path.parent.name)
            rows.append(result)
            known.add(result["id"])
    rows.sort(key=lambda row: row.get("processing_date", ""), reverse=True)
    INDEX_PATH.write_text(json.dumps(rows, indent=2), encoding="utf-8")
