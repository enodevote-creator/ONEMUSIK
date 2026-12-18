import os
import re
import time
import uuid
import shutil
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, send_file, abort
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
import yt_dlp

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
app.config["JSON_SORT_KEYS"] = False

# Render deployment uses one Gunicorn worker. A single conversion worker keeps
# memory and CPU use predictable on small hosting plans.
executor = ThreadPoolExecutor(max_workers=1)
jobs = {}
jobs_lock = threading.Lock()
JOB_TTL_SECONDS = 60 * 60
MAX_DURATION_SECONDS = 60 * 60

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
)

ALLOWED_HOSTS = {
    "youtube.com", "www.youtube.com", "m.youtube.com",
    "youtu.be", "music.youtube.com"
}

def valid_youtube_url(value):
    try:
        parsed = urlparse(value.strip())
        return (
            parsed.scheme in ("http", "https")
            and (parsed.hostname or "").lower() in ALLOWED_HOSTS
        )
    except Exception:
        return False

def cleanup_old_jobs():
    cutoff = time.time() - JOB_TTL_SECONDS
    with jobs_lock:
        old_ids = [
            job_id for job_id, job in jobs.items()
            if job.get("created", time.time()) < cutoff
            and job.get("status") in ("done", "error")
        ]
        for job_id in old_ids:
            job = jobs.pop(job_id, None)
            if job and job.get("workdir"):
                shutil.rmtree(job["workdir"], ignore_errors=True)

def run_conversion(job_id, url, quality):
    with jobs_lock:
        jobs[job_id]["status"] = "processing"
        jobs[job_id]["message"] = "Mengambil audio dan mengonversi ke WAV..."

    workdir = tempfile.mkdtemp(prefix="ytwav_")
    try:
        sample_rate = {"best": None, "high": "48000", "standard": "44100"}.get(quality)
        def duration_filter(info, *, incomplete):
            duration = info.get("duration")
            if duration and duration > MAX_DURATION_SECONDS:
                return "Durasi video maksimal 60 menit untuk menjaga kapasitas server."
            return None

        postprocessor_args = {}
        if sample_rate:
            postprocessor_args["ffmpeg"] = ["-ar", sample_rate]

        opts = {
            "format": "bestaudio/best",
            "outtmpl": os.path.join(workdir, "%(title).120B.%(ext)s"),
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "restrictfilenames": True,
            "match_filter": duration_filter,
            "postprocessor_args": postprocessor_args,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
            }],
        }

        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title") or "audio"

        wav_files = [
            os.path.join(workdir, name)
            for name in os.listdir(workdir)
            if name.lower().endswith(".wav")
        ]
        if not wav_files:
            raise RuntimeError("File WAV hasil konversi tidak ditemukan.")

        safe_title = re.sub(r'[\\/:*?"<>|]+', "_", title).strip(" ._") or "audio"
        with jobs_lock:
            jobs[job_id].update({
                "status": "done",
                "message": "Konversi selesai. File siap diunduh.",
                "path": wav_files[0],
                "filename": f"{safe_title}.wav",
                "workdir": workdir,
            })
    except Exception as exc:
        message = str(exc)
        if "ffmpeg" in message.lower():
            message = "FFmpeg tidak tersedia di server."
        with jobs_lock:
            jobs[job_id].update({
                "status": "error",
                "message": f"Konversi gagal: {message[:280]}",
                "workdir": workdir,
            })
        shutil.rmtree(workdir, ignore_errors=True)

@app.get("/")
def index():
    return render_template("index.html")

@app.get("/health")
def health():
    return jsonify(status="ok")

@app.post("/api/convert")
@limiter.limit("5 per hour")
def create_conversion():
    cleanup_old_jobs()
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    quality = data.get("quality", "best")
    authorized = data.get("authorized") is True

    if not authorized:
        return jsonify(error="Konfirmasikan bahwa Anda memiliki hak atau izin atas konten ini."), 400
    if not valid_youtube_url(url):
        return jsonify(error="Masukkan URL YouTube yang valid."), 400
    if quality not in ("best", "high", "standard"):
        return jsonify(error="Pilihan kualitas tidak valid."), 400

    job_id = uuid.uuid4().hex
    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "message": "Menunggu giliran konversi...",
            "created": time.time(),
            "owner": get_remote_address(),
        }
    executor.submit(run_conversion, job_id, url, quality)
    return jsonify(job_id=job_id), 202

@app.get("/api/status/<job_id>")
def conversion_status(job_id):
    cleanup_old_jobs()
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job.get("owner") != get_remote_address():
            abort(404)
        return jsonify(status=job["status"], message=job["message"])

@app.get("/api/download/<job_id>")
def download_conversion(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job.get("owner") != get_remote_address() or job.get("status") != "done":
            abort(404)
        path = job["path"]
        filename = job["filename"]
        workdir = job["workdir"]

    if not os.path.isfile(path):
        abort(404)

    response = send_file(path, mimetype="audio/wav", as_attachment=True, download_name=filename)
    def remove_after_send():
        shutil.rmtree(workdir, ignore_errors=True)
        with jobs_lock:
            jobs.pop(job_id, None)
    response.call_on_close(remove_after_send)
    return response

@app.errorhandler(429)
def rate_limited(_error):
    return jsonify(error="Batas konversi tercapai. Silakan coba lagi nanti."), 429

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
