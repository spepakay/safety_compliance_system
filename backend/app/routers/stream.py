"""Stream proxy.

Two modes:
  - /api/stream/live/{camera_id}  — streams RTSP as WebM (VP8) directly to the
    browser via a chunked HTTP response.  No JS library needed; the browser's
    native <video> element handles WebM out of the box.
  - /api/stream/hls/{camera_id}/… — HLS endpoints kept for reference.
"""

import asyncio
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.models.models import Camera

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/stream", tags=["Stream"])

_FFMPEG = shutil.which("ffmpeg")
_HLS_BASE = os.path.join(tempfile.gettempdir(), "tp_rtsp_hls")
os.makedirs(_HLS_BASE, exist_ok=True)

IDLE_TIMEOUT = 30

_processes: dict = {}
_lock = threading.Lock()


# ── background cleanup (HLS) ──────────────────────────────────────────────────

def _cleanup_loop():
    while True:
        time.sleep(10)
        now = time.time()
        with _lock:
            stale = [
                cid for cid, s in _processes.items()
                if now - s["last_access"] > IDLE_TIMEOUT or s["proc"].poll() is not None
            ]
            for cid in stale:
                state = _processes.pop(cid)
                try:
                    state["proc"].terminate()
                    logger.info(f"[STREAM] Stopped HLS FFmpeg for camera {cid}")
                except Exception:
                    pass


threading.Thread(target=_cleanup_loop, daemon=True).start()


# ── auth helper ───────────────────────────────────────────────────────────────

def _verify_token(request: Request, token: Optional[str] = None) -> str:
    """Accept JWT from Authorization header OR ?token= query param."""
    raw: Optional[str] = token
    if raw is None:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            raw = auth[len("Bearer "):]
    if not raw:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(raw, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        username: Optional[str] = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    return username


# ── WebM live stream ──────────────────────────────────────────────────────────

@router.get("/live/{camera_id}")
async def live_stream(
    camera_id: int,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Stream RTSP as WebM/VP8 directly to the browser's <video> element.

    FFmpeg transcodes on the fly.  The browser receives a single chunked HTTP
    response — no JS library or CORS workarounds needed.
    """
    _verify_token(request, token)

    if not _FFMPEG:
        raise HTTPException(status_code=503, detail="ffmpeg not installed on server")

    cam: Camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    if not cam.path_url:
        raise HTTPException(status_code=400, detail="Camera has no stream URL configured")

    proc = await asyncio.create_subprocess_exec(
        _FFMPEG,
        "-loglevel", "warning",
        "-rtsp_transport", "tcp",
        "-i", cam.path_url,
        # VP8 with fastest settings — low CPU, acceptable quality for surveillance
        "-c:v", "libvpx",
        "-b:v", "1000k",
        "-deadline", "realtime",
        "-cpu-used", "8",
        "-an",           # no audio
        "-f", "webm",
        "pipe:1",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
    )

    logger.info(f"[STREAM] Started WebM stream for camera {camera_id} (pid {proc.pid})")

    async def generate():
        try:
            while True:
                chunk = await proc.stdout.read(32768)
                if not chunk:
                    break
                yield chunk
        except asyncio.CancelledError:
            pass
        finally:
            try:
                proc.kill()
            except Exception:
                pass
            await proc.wait()
            logger.info(f"[STREAM] WebM stream ended for camera {camera_id}")

    return StreamingResponse(
        generate(),
        media_type="video/webm",
        headers={
            "Cache-Control": "no-cache, no-store",
            "Accept-Ranges": "none",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ── HLS helpers ───────────────────────────────────────────────────────────────

def _cam_hls_dir(camera_id: int) -> str:
    d = os.path.join(_HLS_BASE, str(camera_id))
    os.makedirs(d, exist_ok=True)
    return d


def _start_stream(camera_id: int, rtsp_url: str) -> str:
    with _lock:
        state = _processes.get(camera_id)
        if state and state["proc"].poll() is None:
            state["last_access"] = time.time()
            return state["hls_dir"]

        hls_d = _cam_hls_dir(camera_id)
        for pat in ("*.ts", "*.m3u8"):
            for f in Path(hls_d).glob(pat):
                try:
                    f.unlink()
                except OSError:
                    pass

        playlist = os.path.join(hls_d, "index.m3u8")
        proc = subprocess.Popen(
            [
                _FFMPEG, "-loglevel", "warning",
                "-rtsp_transport", "tcp",
                "-i", rtsp_url,
                "-c:v", "copy",
                "-an",
                "-f", "hls",
                "-hls_time", "2",
                "-hls_list_size", "10",
                "-hls_flags", "delete_segments+append_list",
                "-hls_segment_filename", os.path.join(hls_d, "seg%05d.ts"),
                playlist,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        def _log_stderr(p, cid):
            for line in p.stderr:
                txt = line.decode("utf-8", "replace").rstrip()
                if txt:
                    logger.warning(f"[STREAM] ffmpeg cam {cid}: {txt}")

        threading.Thread(target=_log_stderr, args=(proc, camera_id), daemon=True).start()

        _processes[camera_id] = {
            "proc": proc,
            "hls_dir": hls_d,
            "last_access": time.time(),
        }
        logger.info(f"[STREAM] Started HLS FFmpeg (pid {proc.pid}) for camera {camera_id}")
        return hls_d


def _wait_for_playlist(path: str, timeout: float = 12.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.isfile(path):
            try:
                content = open(path).read()
                if "#EXTINF" in content:
                    return True
            except OSError:
                pass
        time.sleep(0.25)
    return False


# ── HLS endpoints ─────────────────────────────────────────────────────────────

@router.get("/snapshot/{camera_id}")
async def snapshot(
    camera_id: int,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Grab a single JPEG frame from an RTSP stream and return it."""
    _verify_token(request, token)

    if not _FFMPEG:
        raise HTTPException(status_code=503, detail="ffmpeg not installed on server")

    cam: Camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    if not cam.path_url:
        raise HTTPException(status_code=400, detail="Camera has no stream URL configured")

    try:
        proc = await asyncio.create_subprocess_exec(
            _FFMPEG,
            "-loglevel", "warning",
            "-rtsp_transport", "tcp",
            "-i", cam.path_url,
            "-frames:v", "1",
            "-f", "image2pipe",
            "-vcodec", "mjpeg",
            "pipe:1",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise HTTPException(status_code=504, detail="Timed out capturing frame from stream")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"FFmpeg error: {exc}") from exc

    if not stdout:
        raise HTTPException(status_code=502, detail="No frame returned — verify RTSP URL and credentials")

    return Response(content=stdout, media_type="image/jpeg")


@router.get("/hls/{camera_id}/index.m3u8")
def hls_playlist(
    camera_id: int,
    request: Request,
    token: Optional[str] = None,
    db: Session = Depends(get_db),
):
    _verify_token(request, token)

    if not _FFMPEG:
        raise HTTPException(status_code=503, detail="ffmpeg not installed on server")

    cam: Camera = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    if not cam.path_url:
        raise HTTPException(status_code=400, detail="Camera has no stream URL configured")

    hls_d = _start_stream(camera_id, cam.path_url)
    playlist = os.path.join(hls_d, "index.m3u8")

    if not _wait_for_playlist(playlist):
        raise HTTPException(
            status_code=503,
            detail="Stream not ready — verify the RTSP URL and camera credentials",
        )

    return FileResponse(
        playlist,
        media_type="application/vnd.apple.mpegurl",
        headers={"Cache-Control": "no-cache, no-store"},
    )


@router.get("/hls/{camera_id}/{segment}")
def hls_segment(camera_id: int, segment: str):
    if not segment.endswith(".ts") or "/" in segment or ".." in segment:
        raise HTTPException(status_code=400, detail="Invalid segment name")

    hls_d = _cam_hls_dir(camera_id)
    seg_path = os.path.join(hls_d, segment)

    if not os.path.isfile(seg_path):
        raise HTTPException(status_code=404, detail="Segment not found")

    with _lock:
        if camera_id in _processes:
            _processes[camera_id]["last_access"] = time.time()

    return FileResponse(
        seg_path,
        media_type="video/MP2T",
        headers={"Cache-Control": "no-cache, no-store"},
    )
