@echo off
rem Double-click to open Honkai Creator (Video Maker, BG Remover, Card Maker). First run creates the Python environment.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
    echo First run: setting up, this takes a few minutes...
    py -3 -m venv .venv || goto :err
    ".venv\Scripts\python" -m pip install -q imageio-ffmpeg numpy pillow || goto :err
)
rem Each mode's libraries (older setups may miss some): Video Maker, Recordings' Windows OCR, YouTube, BG Remover, Music Video
".venv\Scripts\python" -c "import numpy, PIL" 2>nul || ".venv\Scripts\python" -m pip install -q numpy pillow
".venv\Scripts\python" -c "import winrt.windows.media.ocr" 2>nul || ".venv\Scripts\python" -m pip install -q winrt-runtime winrt-Windows.Media.Ocr winrt-Windows.Graphics.Imaging winrt-Windows.Storage.Streams winrt-Windows.Foundation winrt-Windows.Foundation.Collections winrt-Windows.Globalization
".venv\Scripts\python" -c "import googleapiclient, google_auth_oauthlib" 2>nul || ".venv\Scripts\python" -m pip install -q google-api-python-client google-auth-oauthlib google-auth-httplib2
".venv\Scripts\python" -c "import cv2, onnxruntime, rembg, tkinterdnd2" 2>nul || ".venv\Scripts\python" -m pip install -q opencv-python-headless onnxruntime-directml rembg tkinterdnd2
".venv\Scripts\python" -c "import librosa" 2>nul || ".venv\Scripts\python" -m pip install -q librosa
start "" ".venv\Scripts\pythonw.exe" main.py %*
exit /b
:err
echo Setup failed. Install Python 3 from python.org and try again.
pause
