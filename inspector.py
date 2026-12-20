"""Audio metadata, integrity and RIFF/WAVE chunk inspection."""
import json
import os
import shutil
import struct
import subprocess
from pathlib import Path


def executable(name):
    return shutil.which(name)


def probe(path):
    ffprobe = executable("ffprobe")
    if not ffprobe:
        raise RuntimeError("FFprobe was not found. Install FFmpeg and add its bin folder to PATH.")
    cmd = [ffprobe, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path)]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=True)
        data = json.loads(result.stdout)
    except (subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise ValueError("Audio file is unreadable or corrupted.") from exc
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    if not audio:
        raise ValueError("No audio stream was found in this file.")
    fmt = data.get("format", {})
    return {"filename": Path(path).name, "size_bytes": os.path.getsize(path), "duration_seconds": float(audio.get("duration", fmt.get("duration", 0)) or 0), "format": fmt.get("format_name", "unknown"), "codec": audio.get("codec_name", "unknown"), "sample_rate": int(audio.get("sample_rate", 0) or 0), "channels": int(audio.get("channels", 0) or 0), "channel_layout": audio.get("channel_layout"), "bit_depth": int(audio.get("bits_per_raw_sample", audio.get("bits_per_sample", 0)) or 0) or None, "sample_format": audio.get("sample_fmt"), "metadata": fmt.get("tags", {})}


def wav_chunks(path):
    """Parse bounded RIFF chunks; report malformed files without modifying them."""
    p = Path(path)
    try:
        size = p.stat().st_size
        with p.open("rb") as f:
            header = f.read(12)
            if len(header) != 12 or header[:4] not in (b"RIFF", b"RF64") or header[8:] != b"WAVE":
                return {"valid": False, "error": "Not a RIFF/RF64 WAVE file", "chunks": []}
            declared = struct.unpack("<I", header[4:8])[0]
            boundary = min(size, declared + 8 if declared else size)
            offset, chunks = 12, []
            while offset + 8 <= boundary:
                f.seek(offset)
                chunk_header = f.read(8)
                if len(chunk_header) < 8: break
                cid, length = chunk_header[:4].decode("ascii", "replace"), struct.unpack("<I", chunk_header[4:])[0]
                end = offset + 8 + length
                if end > boundary or end > size:
                    return {"valid": False, "error": f"Chunk {cid} exceeds RIFF boundary", "chunks": chunks}
                essential = cid in ("fmt ", "data")
                chunks.append({"id": cid, "size": length, "essential": essential, "potentially_removable": not essential and cid in ("LIST", "JUNK", "iXML", "ID3", "bext", "smpl")})
                offset = end + (length & 1)
            return {"valid": True, "chunks": chunks}
    except OSError as exc:
        return {"valid": False, "error": str(exc), "chunks": []}
