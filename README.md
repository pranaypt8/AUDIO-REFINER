# Vocal QC & Cleaner

A local-first Flask application for technical audio conversion and vocal recording QC. It performs explicit format, sample-rate, channel and bit-depth conversion; it does not apply enhancement, gain, normalization, EQ, denoising or other creative processing.

## Features

- Upload one or multiple WAV, MP3, FLAC, M4A, AAC, or OGG files.
- Inspect input/output stream details through FFprobe.
- Convert with FFmpeg; default Vocal Dataset Standard is WAV, mono, 48 kHz, 24-bit PCM.
- Analyze peak, clipping, RMS, DC offset, silence, duration, and heuristic anomalies with NumPy/SoundFile.
- Inspect RIFF/WAVE chunks with boundary and padding checks.
- View results and play converted audio in the browser; download audio and standalone JSON/HTML reports.
- Batch processing isolates failures and creates a ZIP with successful outputs, reports, and summary.
- Save local QC thresholds to JSON.

## Architecture

`server.py` provides the Flask routes and UI. `pipeline.py` connects inspection, conversion, QC and reports. `processor.py` runs FFmpeg with argument arrays and a timeout. `inspector.py` uses FFprobe and a bounded RIFF chunk parser. `qc.py` contains the signal checks. `store.py` keeps configuration and recent results as JSON. Templates and static assets provide a small responsive interface.

## Requirements

- Windows 10/11
- Python 3.10 or later
- FFmpeg including `ffmpeg.exe` and `ffprobe.exe` on PATH

Install FFmpeg from [ffmpeg.org](https://ffmpeg.org/download.html) or with Windows Package Manager:

```powershell
winget install Gyan.FFmpeg
```

Close and reopen PowerShell after installation, then check `ffmpeg -version` and `ffprobe -version`.

## Windows setup and launch

Run these commands from the project folder:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python run.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000). The server binds to loopback and is intended for local use. Processing happens only when you submit files.

Optional command-line conversion/QC:

```powershell
python cli.py "C:\path\to\recording.wav"
```

## Use

1. Choose or drop one or more supported recordings on the dashboard.
2. Select output format, sample rate, channels and WAV bit depth. The default options match the standard preset.
3. Submit **Process & run QC**. Each item succeeds or fails independently.
4. Review status, metrics, check details and any flagged timestamps. Listen to the processed output and download reports or the batch ZIP.
5. Adjust QC thresholds under **QC settings**; saved settings live in `config/user_config.json`.

Converted audio and reports are stored under `outputs/<batch-id>/`; recent result metadata is in `outputs/index.json`. Original recordings are retained under `uploads/<batch-id>/` for browser playback, are not modified, and are not included in batch downloads.

## Troubleshooting

- **FFmpeg/FFprobe not found:** install FFmpeg, add its `bin` directory to PATH, and restart the terminal.
- **Could not process a file:** confirm it is valid audio and that FFmpeg can decode it. Other files in that batch continue independently.
- **Port 5000 is occupied:** stop the other local service before launching this app.
- **PowerShell blocks activation:** run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in the current terminal, then activate the environment.

## QC limitations

Noise floor and dynamic range are rough frame-RMS estimates, not standardized measurements. Silence and abrupt level changes are simple heuristics; speech pauses can trigger them. Sample peaks cannot prove analog clipping. Integrated loudness is marked **NOT CHECKED**. Lossy formats have codec-defined bit depth. Technical conversions, especially resampling, channel mixing, and lossy encoding, can change audio samples. Always listen to flagged regions and verify material using the intended delivery specification.

## Interview explanation

“I separated the Flask interface from a Python audio pipeline. FFprobe supplies stream metadata, FFmpeg performs only configured technical conversions, SoundFile and NumPy compute signal measurements, and a bounded RIFF parser inspects WAV chunks. A JSON-backed store avoids a database. Each batch item is isolated so a failed decode does not stop the rest, and the generated reports preserve measured values alongside heuristic limitations.”

