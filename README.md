# 🎬 VidSnap — Self-Hosted Video Downloader

VidSnap is a clean, modern, self-hosted web application that allows you to download videos and audio from YouTube, Instagram, TikTok, Twitter/X, Reddit, Vimeo, and 1000+ sites. 

Designed with a premium dark cyber-aesthetic, it handles video merging (resolutions up to 4K/1080p), MP3 audio extraction, and dynamic download progress tracking.

> ⚠️ **Personal use only.** Respect copyright laws and the Terms of Service of each platform.

---

## Key Features

*   **Universal Downloader**: Powered by `yt-dlp` supporting 1000+ sites.
*   **High-Quality Formats**: Choose from various video resolutions (1080p, 720p, etc.) or extract high-quality Audio (MP3).
*   **Apple Device Native Compatibility**: Automatically detects and transcodes video tracks using `ffmpeg` to standard H.264 video codec and AAC audio codec in an `.mp4` container. No more "Not compatible with QuickTime Player" errors on macOS, iPadOS, or iOS!
*   **Instagram Reel Bypass**: Features an automatic, native InDown.io scraper fallback to bypass Instagram's restrictive "audience-only/login-restricted" walls without requiring manual cookie extraction.
*   **Active Job Cancellation**: Cancel any download in progress gracefully from the UI. The server terminates the download process immediately and automatically cleans up partial files.
*   **In-Memory Job Tracker**: Asynchronous downloader threads report real-time percentage progress.
*   **Auto-Cleanup**: Temporary downloaded files are purged from the server after 30 minutes to maintain disk space.

---

## Requirements

*   **Python 3.8+**
*   **[FFmpeg](https://ffmpeg.org/download.html)**: Required for post-processing, audio extraction, and merging video/audio formats.

---

## Setup & Local Run

### 1. Install FFmpeg
*   **macOS**:
    ```bash
    brew install ffmpeg
    ```
*   **Ubuntu / Debian**:
    ```bash
    sudo apt update && sudo apt install -y ffmpeg
    ```
*   **Windows**: Download a release build from [FFmpeg](https://ffmpeg.org/download.html) and add the binary `/bin` folder to your system PATH environment variable.

### 2. Set Up a Virtual Environment & Install Dependencies
Navigate to the root directory and install dependencies:
```bash
# Create a virtual environment
python3 -m venv venv

# Activate the virtual environment
# On macOS/Linux:
source venv/bin/activate
# On Windows (cmd):
venv\Scripts\activate.bat
# On Windows (PowerShell):
venv\Scripts\Activate.ps1

# Install requirements
pip install -r requirements.txt
```

### 3. Start the Server
Run the Flask server:
```bash
python app.py
```
*Note: The server is configured to run on port **`5001`** (since macOS uses port `5000` for AirPlay Receiver).*

Open your browser and navigate to: **[http://localhost:5001](http://localhost:5001)**

---

## Bypassing Login-Restricted Content (Optional)
While Instagram Reels are bypassed automatically using our integrated InDown resolver, other platforms (like private/restricted YouTube videos) might require login sessions. 

1. Install a browser extension like **"Get cookies.txt LOCALLY"** (Chrome/Firefox).
2. Log into the target site (e.g., YouTube) in your browser.
3. Export cookies for the site and save the file as `cookies.txt` in the root `vidsnap/` directory.
4. VidSnap will automatically detect `cookies.txt` and authenticate requests through it.
*(Note: `cookies.txt` is already ignored in `.gitignore` so your login sessions will never be pushed to GitHub).*

---

## Deployment (Private Use)
It is highly recommended to run this on a home server (like a Raspberry Pi or local NAS) to use your residential IP, as cloud hosting providers (like AWS, DigitalOcean, Heroku) might get IP-banned by major video platforms.

If deploying to a VPS, secure it using **Gunicorn** and a reverse proxy like Nginx:
```bash
pip install gunicorn
gunicorn -w 2 -b 127.0.0.1:5001 app:app
```
Add Nginx configuration with **Basic Authentication** (htpasswd) to keep the utility private.
