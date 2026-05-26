import glob
import json
import logging
import mimetypes
import os
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import EdgeEvent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/media", tags=["Media"])

VIDEO_EXTENSIONS = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".m4v", ".ogv"}

_env_clips = os.environ.get("EVENT_CLIPS_DIR")
_server_clips = os.path.expanduser("~/edge-node/event_clips")
_repo_clips = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "event_clips")
)

if _env_clips:
    CLIPS_DIR = os.path.abspath(os.path.expanduser(_env_clips))
elif os.path.isdir(_server_clips):
    CLIPS_DIR = _server_clips
else:
    CLIPS_DIR = _repo_clips

# ── MinIO fallback ────────────────────────────────────────────────────────────
# When a clip is not on local disk (edge node deployed on a different machine),
# the backend streams it from MinIO. The browser only ever talks to the backend,
# so MinIO does not need to be reachable from the browser.
_MINIO_ENDPOINT = os.environ.get("MINIO_ENDPOINT", "localhost:9000")
_MINIO_ACCESS_KEY = os.environ.get("MINIO_ACCESS_KEY", "minioadmin")
_MINIO_SECRET_KEY = os.environ.get("MINIO_SECRET_KEY", "minioadmin")
_MINIO_BUCKET_CLIPS = os.environ.get("MINIO_BUCKET_CLIPS", "video-clips")
_MINIO_SECURE = os.environ.get("MINIO_SECURE", "false").lower() == "true"

_minio_client = None
_minio_init_failed = False


# ── H.264 transcoding ─────────────────────────────────────────────────────────
# Edge nodes write event clips with OpenCV, whose only working codec is
# MPEG-4 Part 2 — which browsers cannot decode in a <video> element. Any clip
# not already in a browser-supported codec is transcoded to H.264 once and
# cached on disk, keyed by event_id, so repeat plays are served instantly.
_FFMPEG = shutil.which("ffmpeg")
_FFPROBE = shutil.which("ffprobe")
_BROWSER_CODECS = {"h264", "vp8", "vp9", "av1"}
_TRANSCODE_DIR = os.path.join(tempfile.gettempdir(), "clip_h264_cache")
os.makedirs(_TRANSCODE_DIR, exist_ok=True)

_transcode_locks = {}
_transcode_locks_guard = threading.Lock()


def _transcode_lock(event_id: str) -> threading.Lock:
    """Return a per-event lock so concurrent requests transcode a clip only once."""
    with _transcode_locks_guard:
        lock = _transcode_locks.get(event_id)
        if lock is None:
            lock = threading.Lock()
            _transcode_locks[event_id] = lock
        return lock


def _safe_remove(path: str):
    """Delete a file, ignoring any error (used for temp cleanup)."""
    try:
        os.remove(path)
    except OSError:
        pass


def _video_codec(path: str) -> str:
    """Return the video codec name of a file (e.g. 'h264', 'mpeg4'); '' if unknown."""
    if not _FFPROBE:
        return ""
    try:
        out = subprocess.run(
            [_FFPROBE, "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=codec_name", "-of", "default=nw=1:nk=1", path],
            capture_output=True, text=True, timeout=20,
        )
        return out.stdout.strip()
    except Exception as exc:
        logger.warning(f"[MEDIA] ffprobe failed for {path}: {exc}")
        return ""


def _ensure_browser_playable(src_path: str, event_id: str, src_is_temp: bool) -> str:
    """
    Return a path to a browser-playable version of the clip.

    Already-supported codecs (H.264/VP8/VP9/AV1) are served as-is. Anything
    else — notably the MPEG-4 Part 2 that edge OpenCV produces — is transcoded
    to H.264 once and cached under event_id.

    For a ``src_is_temp`` source (a MinIO download) the result is always a
    distinct cache file, so the caller can safely delete the temp afterwards.
    Falls back to the original path only when ffmpeg is missing/fails AND the
    source is a permanent local file.
    """
    cached = os.path.join(_TRANSCODE_DIR, f"{event_id}.mp4")
    if os.path.isfile(cached) and os.path.getsize(cached) > 0:
        return cached

    codec = _video_codec(src_path)

    # Already playable — serve the local file directly; copy a temp into the
    # cache so the temp can be released.
    if codec in _BROWSER_CODECS:
        if not src_is_temp:
            return src_path
        try:
            shutil.copyfile(src_path, cached)
            return cached
        except OSError:
            return src_path

    # Needs transcoding.
    if _FFMPEG:
        with _transcode_lock(event_id):
            if os.path.isfile(cached) and os.path.getsize(cached) > 0:
                return cached  # produced by a concurrent request while we waited
            fd, tmp = tempfile.mkstemp(suffix=".mp4", dir=_TRANSCODE_DIR)
            os.close(fd)
            try:
                subprocess.run(
                    [_FFMPEG, "-y", "-i", src_path,
                     "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                     "-movflags", "+faststart", "-an", tmp],
                    check=True, capture_output=True, timeout=300,
                )
                os.replace(tmp, cached)
                logger.info(f"[MEDIA] Transcoded clip {event_id} ({codec or 'unknown'} -> h264)")
                return cached
            except Exception as exc:
                stderr = getattr(exc, "stderr", b"") or b""
                if isinstance(stderr, bytes):
                    stderr = stderr.decode("utf-8", "ignore")
                logger.warning(f"[MEDIA] Transcode failed for {event_id}: {exc} {stderr[-300:]}")
                _safe_remove(tmp)
    else:
        logger.warning(
            f"[MEDIA] ffmpeg unavailable — cannot transcode clip {event_id} "
            f"('{codec or 'unknown'}'); the browser may not play it"
        )

    # ffmpeg missing or transcode failed. For a temp source, still copy it into
    # the cache so the caller can release the temp (serving the original bytes,
    # unplayable as they may be, beats leaking the file).
    if src_is_temp:
        try:
            shutil.copyfile(src_path, cached)
            return cached
        except OSError:
            pass
    return src_path


def _get_minio_client():
    """Lazily create the MinIO client. Returns None if MinIO is unavailable."""
    global _minio_client, _minio_init_failed
    if _minio_client is not None:
        return _minio_client
    if _minio_init_failed:
        return None
    try:
        from minio import Minio
        _minio_client = Minio(
            _MINIO_ENDPOINT,
            access_key=_MINIO_ACCESS_KEY,
            secret_key=_MINIO_SECRET_KEY,
            secure=_MINIO_SECURE,
        )
        logger.info(f"[MEDIA] MinIO client ready ({_MINIO_ENDPOINT})")
        return _minio_client
    except Exception as exc:
        logger.warning(
            f"[MEDIA] MinIO client init failed: {exc}. Clips served from local disk only."
        )
        _minio_init_failed = True
        return None


def _parse_range(range_header: str, file_size: int):
    """Parse an HTTP Range header into (start, end). Returns None if absent."""
    if not range_header:
        return None
    range_val = range_header.strip().lower().replace("bytes=", "")
    start_str, _, end_str = range_val.partition("-")
    start = int(start_str) if start_str else 0
    end = int(end_str) if end_str else file_size - 1
    end = min(end, file_size - 1)
    return start, end


def _build_streaming_response(path: str, request: Request) -> StreamingResponse:
    """Stream a local video file with HTTP Range support so browsers can seek."""
    file_size = os.path.getsize(path)
    mime_type = mimetypes.guess_type(path)[0] or "video/mp4"
    rng = _parse_range(request.headers.get("range"), file_size)

    if rng:
        start, end = rng
        chunk_size = end - start + 1

        def iter_range():
            with open(path, "rb") as f:
                f.seek(start)
                remaining = chunk_size
                while remaining > 0:
                    data = f.read(min(65536, remaining))
                    if not data:
                        break
                    remaining -= len(data)
                    yield data

        return StreamingResponse(
            iter_range(),
            status_code=206,
            media_type=mime_type,
            headers={
                "Content-Range": f"bytes {start}-{end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(chunk_size),
            },
        )

    def iter_full():
        with open(path, "rb") as f:
            while True:
                data = f.read(65536)
                if not data:
                    break
                yield data

    return StreamingResponse(
        iter_full(),
        media_type=mime_type,
        headers={
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
        },
    )


def _object_key_from_clip_url(clip_url: str):
    """
    Extract ``(bucket, object_key)`` from a clip URL registered by the edge
    node, e.g. ``http://host:9000/video-clips/<cam>/<YYYY/MM/DD>/<event>.mp4``.
    Returns ``(None, None)`` when the URL cannot be parsed.
    """
    try:
        path = urlparse(clip_url).path.lstrip("/")
        bucket, _, object_key = path.partition("/")
        if bucket and object_key:
            return bucket, object_key
    except Exception:
        pass
    return None, None


def _resolve_minio_object(event_id: str, db: Session):
    """
    Resolve the MinIO ``(bucket, object_key)`` for an event.

    Prefers the exact ``clip_url`` the edge node registered after uploading
    the clip — that is authoritative. Falls back to reconstructing the key
    from ``camera_id`` + ``timestamp`` for events stored before clip-URL
    registration existed. Returns ``(None, None)`` when neither is available.
    """
    ev = db.query(EdgeEvent).filter(EdgeEvent.event_id == event_id).first()
    if ev is None:
        return None, None

    # 1. Authoritative: the URL the edge node registered post-upload.
    if ev.payload_json:
        try:
            clip_url = json.loads(ev.payload_json).get("clip_url")
        except Exception:
            clip_url = None
        if clip_url:
            bucket, object_key = _object_key_from_clip_url(clip_url)
            if object_key:
                return bucket, object_key

    # 2. Fallback: reconstruct the key from the edge node's layout.
    if ev.timestamp is None or not ev.camera_id:
        return None, None
    date = datetime.utcfromtimestamp(ev.timestamp).strftime("%Y/%m/%d")
    return _MINIO_BUCKET_CLIPS, f"{ev.camera_id}/{date}/{event_id}.mp4"


def _download_clip_from_minio(event_id: str, db: Session):
    """
    Download the event's clip from MinIO to a local temp file so it can be
    inspected and transcoded. Returns the temp path, or None when the clip is
    not in MinIO. The caller owns the returned file and must delete it.
    """
    client = _get_minio_client()
    if client is None:
        return None

    bucket, object_key = _resolve_minio_object(event_id, db)
    if object_key is None:
        return None

    fd, tmp = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    try:
        client.fget_object(bucket, object_key, tmp)
        return tmp
    except Exception as exc:
        logger.info(f"[MEDIA] Clip not in MinIO ({bucket}/{object_key}): {exc}")
        _safe_remove(tmp)
        return None


@router.get("/stream")
async def stream_video(path: str, request: Request):
    """Stream a local video file with HTTP Range support so browsers can seek."""
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="File not found")
    ext = os.path.splitext(path)[1].lower()
    if ext not in VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Not a supported video file")
    return _build_streaming_response(path, request)


@router.get("/clip/{event_id}")
def stream_clip(event_id: str, request: Request, db: Session = Depends(get_db)):
    """
    Stream an event clip, transcoded to H.264 when needed so it plays in the
    browser. Declared as a plain ``def`` so FastAPI runs it — and the blocking
    ffmpeg transcode — in a worker thread, off the event loop.

    Resolution order:
      1. H.264 transcode cache — produced on an earlier request.
      2. Local disk — when the edge node is co-located with the backend.
      3. MinIO      — when the edge node runs on a different machine/network.

    Edge clips are written by OpenCV as MPEG-4 Part 2, which browsers cannot
    decode, so any non-H.264 source is transcoded once and cached.
    """
    # Sanitise: event_id must be alphanumeric/dash/underscore only
    if not all(c.isalnum() or c in "-_" for c in event_id):
        raise HTTPException(status_code=400, detail="Invalid event_id")

    # 1. Already-transcoded cache hit
    cached = os.path.join(_TRANSCODE_DIR, f"{event_id}.mp4")
    if os.path.isfile(cached) and os.path.getsize(cached) > 0:
        return _build_streaming_response(cached, request)

    # 2. Local disk source
    matches = glob.glob(os.path.join(CLIPS_DIR, f"{event_id}_*"))
    matches = [m for m in matches if os.path.splitext(m)[1].lower() in VIDEO_EXTENSIONS]
    source = matches[0] if matches else None

    # 3. MinIO source — downloaded to a temp file
    minio_tmp = None
    if source is None:
        minio_tmp = _download_clip_from_minio(event_id, db)
        source = minio_tmp

    if source is None:
        raise HTTPException(status_code=404, detail="Clip not found")

    playable = _ensure_browser_playable(source, event_id, src_is_temp=minio_tmp is not None)

    # The raw MinIO download is only needed until it has been transcoded/copied
    # into the cache; drop it unless it is itself what we are about to serve.
    if minio_tmp and playable != minio_tmp:
        _safe_remove(minio_tmp)

    return _build_streaming_response(playable, request)
