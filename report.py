import html, json
from pathlib import Path


def write_reports(folder, result):
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    stem = result["id"]
    jp = folder / f"{stem}.json"; hp = folder / f"{stem}.html"
    jp.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    body = html.escape(json.dumps(result, indent=2, ensure_ascii=False))
    hp.write_text(f"<!doctype html><meta charset='utf-8'><title>Vocal QC report</title><style>body{{font:15px system-ui;max-width:1000px;margin:3rem auto;background:#10141b;color:#e6edf3}}pre{{white-space:pre-wrap;background:#171e29;padding:1.5rem;border-radius:10px}}</style><h1>Vocal QC &amp; Cleaner</h1><p>Automated technical report. Heuristic findings require human review.</p><pre>{body}</pre>", encoding="utf-8")
    return str(jp), str(hp)
