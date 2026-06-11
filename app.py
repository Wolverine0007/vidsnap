from flask import Flask, request, jsonify, send_file, render_template
from flask_cors import CORS
import yt_dlp
import os
import uuid
import threading
import time
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)
CORS(app)

DOWNLOAD_DIR = os.path.join(os.path.dirname(__file__), "downloads")
os.makedirs(DOWNLOAD_DIR, exist_ok=True)

# In-memory job tracker
jobs = {}

def cleanup_old_files():
    """Delete files older than 30 minutes."""
    while True:
        now = time.time()
        for fname in os.listdir(DOWNLOAD_DIR):
            fpath = os.path.join(DOWNLOAD_DIR, fname)
            if os.path.isfile(fpath) and now - os.path.getmtime(fpath) > 1800:
                os.remove(fpath)
        time.sleep(300)

threading.Thread(target=cleanup_old_files, daemon=True).start()


def add_cookies_if_exists(opts):
    cookie_file = os.path.join(os.path.dirname(__file__), "cookies.txt")
    if os.path.exists(cookie_file):
        opts["cookiefile"] = cookie_file
    return opts


def resolve_instagram_via_indown(url):
    try:
        session = requests.Session()
        session.headers.update({
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
        })

        # Fetch CSRF token
        r = session.get("https://indown.io/reels", timeout=10)
        soup = BeautifulSoup(r.text, "html.parser")
        token_input = soup.find("input", {"name": "_token"})
        if not token_input:
            return None, None
        
        csrf_token = token_input.get("value")
        
        payload = {
            "_token": csrf_token,
            "referer": "https://indown.io/reels",
            "locale": "en",
            "link": url,
        }

        # Post to resolve
        resp = session.post("https://indown.io/download", data=payload, timeout=15)
        if resp.status_code != 200:
            return None, None
            
        resp_soup = BeautifulSoup(resp.text, "html.parser")
        
        resolved_url = None
        for a in resp_soup.find_all("a", href=True):
            href = a["href"]
            if "instagram.fna.fbcdn.net" in href or "indown.io/fetch" in href:
                resolved_url = href
                break
                
        thumbnail = None
        for img in resp_soup.find_all("img", src=True):
            src = img["src"]
            if "instagram" in src or "indown.io/fetch" in src or "cdninstagram" in src:
                thumbnail = src
                break
                
        return resolved_url, thumbnail
    except Exception as e:
        print(f"Error in indown resolution: {e}")
    return None, None


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/info", methods=["POST"])
def get_info():
    """Fetch video metadata (title, thumbnail, formats) without downloading."""
    data = request.get_json()
    url = data.get("url", "").strip()
    if not url:
        return jsonify({"error": "No URL provided"}), 400

    # Try resolving Instagram via InDown first
    is_instagram = "instagram.com" in url
    resolved_url = None
    indown_thumb = None
    if is_instagram:
        resolved_url, indown_thumb = resolve_instagram_via_indown(url)

    target_url = resolved_url if resolved_url else url

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
    }
    ydl_opts = add_cookies_if_exists(ydl_opts)

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(target_url, download=False)

        # Prioritize macOS/QuickTime compatible codecs (H.264 video and AAC audio)
        def compatibility_score(f_item):
            vc = f_item.get("vcodec") or ""
            ac = f_item.get("acodec") or ""
            score = 0
            if vc.startswith("avc") or "h264" in vc:
                score += 2
            if ac.startswith("mp4a") or "aac" in ac:
                score += 1
            return score

        raw_formats = info.get("formats", [])
        try:
            raw_formats.sort(key=compatibility_score, reverse=True)
        except Exception:
            pass

        formats = []
        seen = set()

        for f in raw_formats:
            ext = f.get("ext", "")
            vcodec = f.get("vcodec", "none")
            acodec = f.get("acodec", "none")
            height = f.get("height")

            # Only include video formats with audio
            if vcodec != "none" and height:
                label = f"{height}p"
                if label not in seen:
                    seen.add(label)
                    formats.append({
                        "format_id": f["format_id"],
                        "label": label,
                        "ext": ext,
                        "filesize": f.get("filesize") or f.get("filesize_approx"),
                    })

        # Sort best quality first
        formats.sort(key=lambda x: int(x["label"].replace("p", "")), reverse=True)

        # Add audio-only option
        formats.append({"format_id": "bestaudio", "label": "Audio only (MP3)", "ext": "mp3", "filesize": None})

        # If no formats found (some sites), add best
        if len(formats) <= 1:
            formats.insert(0, {"format_id": "best", "label": "Best available", "ext": "mp4", "filesize": None})

        title = info.get("title", "Video")
        thumbnail = info.get("thumbnail")
        if is_instagram:
            if indown_thumb:
                thumbnail = indown_thumb
            shortcode = ""
            parts = url.split("/reel/")
            if len(parts) > 1:
                shortcode = parts[1].split("/")[0].split("?")[0]
            elif len(url.split("/p/")) > 1:
                shortcode = url.split("/p/")[1].split("/")[0].split("?")[0]
            title = f"Instagram Reel - {shortcode}" if shortcode else "Instagram Video"

        return jsonify({
            "title": title,
            "thumbnail": thumbnail,
            "duration": info.get("duration"),
            "uploader": "Instagram" if is_instagram else (info.get("uploader") or info.get("channel")),
            "platform": "Instagram" if is_instagram else info.get("extractor_key", "Unknown"),
            "formats": formats,
        })

    except yt_dlp.utils.DownloadError as e:
        msg = str(e)
        if "Unsupported URL" in msg:
            return jsonify({"error": "This URL is not supported. Make sure it's a direct video link."}), 400
        if "Private video" in msg or "Sign in" in msg or "login" in msg or "available to everyone" in msg:
            return jsonify({"error": "This content is restricted or private. To download it, export your browser cookies to a 'cookies.txt' file in the VidSnap project directory."}), 400
        return jsonify({"error": f"Could not fetch video info: {msg[:200]}"}), 400
    except Exception as e:
        return jsonify({"error": str(e)[:200]}), 500


@app.route("/api/download", methods=["POST"])
def start_download():
    """Start an async download job and return a job ID."""
    data = request.get_json()
    url = data.get("url", "").strip()
    format_id = data.get("format_id", "best")

    if not url:
        return jsonify({"error": "No URL provided"}), 400

    # Try resolving Instagram via InDown first
    is_instagram = "instagram.com" in url
    resolved_url = None
    if is_instagram:
        resolved_url, _ = resolve_instagram_via_indown(url)
        if resolved_url:
            format_id = "best"

    job_id = str(uuid.uuid4())
    jobs[job_id] = {"status": "pending", "progress": 0, "filename": None, "error": None}

    def run_download():
        def progress_hook(d):
            if jobs.get(job_id, {}).get("status") == "cancelled":
                raise ValueError("cancelled")
            if d["status"] == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                downloaded = d.get("downloaded_bytes", 0)
                if total:
                    jobs[job_id]["progress"] = round((downloaded / total) * 100)
                    jobs[job_id]["status"] = "downloading"
            elif d["status"] == "finished":
                jobs[job_id]["progress"] = 95
                jobs[job_id]["status"] = "processing"

        output_path = os.path.join(DOWNLOAD_DIR, f"{job_id}.%(ext)s")

        if format_id == "bestaudio":
            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": output_path,
                "quiet": True,
                "no_warnings": True,
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "192",
                }],
                "progress_hooks": [progress_hook],
            }
        else:
            ydl_opts = {
                "format": f"{format_id}+bestaudio/{format_id}/best",
                "outtmpl": output_path,
                "quiet": True,
                "no_warnings": True,
                "merge_output_format": "mp4",
                "postprocessors": [{
                    "key": "FFmpegVideoConvertor",
                    "preferedformat": "mp4",
                }],
                "postprocessor_args": {
                    "video-convertor": [
                        "-c:v", "libx264",
                        "-c:a", "aac",
                    ]
                },
                "progress_hooks": [progress_hook],
            }
        ydl_opts = add_cookies_if_exists(ydl_opts)

        target_url = resolved_url if resolved_url else url

        try:
            if jobs.get(job_id, {}).get("status") == "cancelled":
                return
            jobs[job_id]["status"] = "downloading"
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([target_url])

            if jobs.get(job_id, {}).get("status") == "cancelled":
                raise ValueError("cancelled")

            # Find the downloaded file
            for fname in os.listdir(DOWNLOAD_DIR):
                if fname.startswith(job_id):
                    jobs[job_id]["filename"] = fname
                    jobs[job_id]["status"] = "done"
                    jobs[job_id]["progress"] = 100
                    break
            else:
                jobs[job_id]["status"] = "error"
                jobs[job_id]["error"] = "File not found after download."

        except Exception as e:
            if jobs.get(job_id, {}).get("status") == "cancelled" or str(e) == "cancelled":
                jobs[job_id]["status"] = "cancelled"
                # Clean up any partial files
                for fname in os.listdir(DOWNLOAD_DIR):
                    if fname.startswith(job_id):
                        try:
                            os.remove(os.path.join(DOWNLOAD_DIR, fname))
                        except Exception:
                            pass
            else:
                jobs[job_id]["status"] = "error"
                msg = str(e)
                if "Private video" in msg or "Sign in" in msg or "login" in msg or "available to everyone" in msg:
                    jobs[job_id]["error"] = "This content is restricted or private. Please export your browser cookies as 'cookies.txt' and place it in the project folder."
                else:
                    jobs[job_id]["error"] = msg[:300]

    threading.Thread(target=run_download, daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/progress/<job_id>")
def get_progress(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.route("/api/cancel/<job_id>", methods=["POST"])
def cancel_download(job_id):
    job = jobs.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    
    if job["status"] in ["pending", "downloading", "processing"]:
        job["status"] = "cancelled"
        return jsonify({"success": True, "message": "Download cancellation requested"})
    else:
        return jsonify({"error": f"Cannot cancel download in '{job['status']}' state"}), 400


@app.route("/api/file/<job_id>")
def serve_file(job_id):
    job = jobs.get(job_id)
    if not job or job["status"] != "done":
        return jsonify({"error": "File not ready"}), 404

    fpath = os.path.join(DOWNLOAD_DIR, job["filename"])
    if not os.path.exists(fpath):
        return jsonify({"error": "File missing"}), 404

    return send_file(fpath, as_attachment=True, download_name=job["filename"].split(".", 1)[1])


if __name__ == "__main__":
    print("\n🎬  VidSnap is running at http://localhost:5001\n")
    app.run(debug=False, host="0.0.0.0", port=5001)
