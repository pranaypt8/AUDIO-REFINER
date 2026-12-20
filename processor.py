"""Explicit technical audio conversion using FFmpeg; never enhances the signal."""
import shutil
import subprocess
import os
import struct
from pathlib import Path

FORMATS = {"wav": ("wav", "pcm_s16le"), "flac": ("flac", "flac"), "mp3": ("mp3", "libmp3lame"), "ogg": ("ogg", "libvorbis"), "m4a": ("ipod", "aac")}


def _strip_wav_list_chunks(path):
    """Remove RIFF LIST chunks without changing the audio or other WAV chunks."""
    path = Path(path)
    temp_path = path.with_name(path.name + ".metadata-cleaning")

    def copy_bytes(source, target, count):
        while count:
            block = source.read(min(count, 1024 * 1024))
            if not block:
                raise RuntimeError("WAV ended unexpectedly while removing metadata.")
            target.write(block)
            count -= len(block)

    try:
        with path.open("rb") as source:
            header = source.read(12)
            if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
                return
            file_size = path.stat().st_size
            declared_size = struct.unpack("<I", header[4:8])[0]
            boundary = min(file_size, declared_size + 8 if declared_size else file_size)
            offset = 12
            removed = False
            with temp_path.open("wb") as target:
                target.write(header)
                while offset + 8 <= boundary:
                    source.seek(offset)
                    chunk_header = source.read(8)
                    if len(chunk_header) != 8:
                        raise RuntimeError("WAV chunk header is incomplete.")
                    chunk_id = chunk_header[:4]
                    chunk_size = struct.unpack("<I", chunk_header[4:])[0]
                    chunk_end = offset + 8 + chunk_size + (chunk_size & 1)
                    if chunk_end > boundary or chunk_end > file_size:
                        raise RuntimeError("WAV chunk exceeds the RIFF boundary.")
                    if chunk_id == b"LIST":
                        removed = True
                    else:
                        source.seek(offset)
                        copy_bytes(source, target, chunk_end - offset)
                    offset = chunk_end

                if offset != boundary:
                    raise RuntimeError("WAV contains an incomplete trailing chunk.")
                if boundary < file_size:
                    source.seek(boundary)
                    copy_bytes(source, target, file_size - boundary)

                if removed:
                    output_size = target.tell()
                    if output_size - 8 > 0xFFFFFFFF:
                        raise RuntimeError("WAV is too large to update its RIFF size safely.")
                    target.seek(4)
                    target.write(struct.pack("<I", output_size - 8))

        if temp_path.exists():
            if removed:
                os.replace(temp_path, path)
            else:
                temp_path.unlink()
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def convert(source, destination, settings):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg was not found. Install FFmpeg and add its bin folder to PATH.")
    fmt = settings["format"]
    if fmt not in FORMATS: raise ValueError("Unsupported output format.")
    codec = {16: "pcm_s16le", 24: "pcm_s24le", 32: "pcm_s32le"}.get(int(settings["bit_depth"]), "pcm_s24le") if fmt == "wav" else FORMATS[fmt][1]
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source), "-vn", "-ar", str(int(settings["sample_rate"])), "-ac", str(int(settings["channels"])), "-c:a", codec]
    if settings.get("remove_metadata", True): cmd += ["-map_metadata", "-1"]
    cmd += ["-f", FORMATS[fmt][0], str(destination)]
    try:
        subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=True)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Conversion timed out after 3 minutes.") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("FFmpeg conversion failed: " + (exc.stderr or "unsupported input/output").strip()[-500:]) from exc
    if not Path(destination).is_file() or Path(destination).stat().st_size < 44: raise RuntimeError("FFmpeg did not produce a valid output file.")
    if fmt == "wav" and settings.get("remove_metadata", True):
        _strip_wav_list_chunks(destination)
