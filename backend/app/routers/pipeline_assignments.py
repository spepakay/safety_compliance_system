import json as _json
import logging
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

import paramiko
import requests
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models.models import Camera, CameraZone, PipelineAssignment
from app.schemas.schemas import (
    PipelineAssignmentCreate,
    PipelineAssignmentResponse,
    PipelineAssignmentUpdate,
)
from app.core.security import get_current_user
from app.routers.pipeline_configs import _build_edge_config, _slug

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pipeline-assignments", tags=["Pipeline Assignments"])

# Project root: backend/app/routers/ → up 4 levels → repo root
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent

# ── In-memory deployment state per server ─────────────────────────────────────
_deploy_states: Dict[str, str] = {}
_deploy_lock = threading.Lock()


# ── URL / path helpers ────────────────────────────────────────────────────────

def _is_local_path(url: str) -> bool:
    """True when url is a local filesystem path rather than RTSP/HTTP/HTTPS."""
    if not url:
        return False
    lower = url.lower()
    return not (
        lower.startswith("rtsp://")
        or lower.startswith("http://")
        or lower.startswith("https://")
    )


def _container_path(local_path: str) -> str:
    """Map a local file path to its container-internal /data/<filename> path."""
    return f"/data/{Path(local_path).name}"


def _resolve_url(url: str) -> str:
    """Return the URL as-is for RTSP/HTTP, or the /data/<name> path for local files."""
    return _container_path(url) if _is_local_path(url) else url


def _rewrite_config_paths(config: dict) -> dict:
    """Replace local file paths in camera rtsp_url fields with /data/<filename>."""
    for cam in config.get("cameras", []):
        url = cam.get("rtsp_url", "")
        if _is_local_path(url):
            cam["rtsp_url"] = _container_path(url)
    return config


# ── DB helper ─────────────────────────────────────────────────────────────────

def _cameras_for_zone(pa: PipelineAssignment, db: Session) -> List[Camera]:
    """Return camera(s) for this assignment. Per-camera-zone assignments return exactly one camera."""
    if pa.camera_zone_id:
        cz = db.query(CameraZone).filter(CameraZone.id == pa.camera_zone_id).first()
        if cz and cz.camera:
            return [cz.camera]
        return []
    if not pa.zone_id:
        return []
    cameras: List[Camera] = []
    for cam in db.query(Camera).all():
        if cam.zone_id == pa.zone_id:
            cameras.append(cam)
            continue
        if cam.zones_json:
            try:
                if pa.zone_id in [int(z) for z in _json.loads(cam.zones_json)]:
                    cameras.append(cam)
            except Exception:
                pass
    return cameras


# ── Edge helpers ──────────────────────────────────────────────────────────────

LOCAL_EDGE_URL = "http://localhost:8080"


def _edge_url(pa: PipelineAssignment) -> str:
    """Return the edge server base URL. Falls back to localhost:8080 when no SSH server is configured."""
    if pa.server and pa.server.host:
        port = pa.server.port or 8080
        return f"http://{pa.server.host}:{port}"
    return LOCAL_EDGE_URL


def _call_edge(base_url: str, path: str, payload: dict, timeout: int = 10) -> Optional[dict]:
    url = f"{base_url}{path}"
    try:
        resp = requests.post(url, json=payload, timeout=timeout)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:
        logger.warning(f"[EDGE] POST {url} failed: {exc}")
        return None


def _is_healthy(base_url: str) -> bool:
    try:
        return requests.get(f"{base_url}/health", timeout=5).status_code == 200
    except Exception:
        return False


# ── SFTP helpers ──────────────────────────────────────────────────────────────

def _sftp_mkdir_p(sftp: paramiko.SFTPClient, remote_path: str):
    """Create remote directory and all parents (like mkdir -p)."""
    parts = remote_path.replace("\\", "/").split("/")
    current = ""
    for part in parts:
        if not part:
            continue
        current = f"{current}/{part}" if current else part
        try:
            sftp.stat(current)
        except FileNotFoundError:
            sftp.mkdir(current)


_SKIP = {"__pycache__", ".git", ".venv", "node_modules"}
_SKIP_EXT = {".pyc", ".pyo"}


def _sftp_upload_dir(sftp: paramiko.SFTPClient, local_dir: Path, remote_dir: str):
    """Recursively upload local_dir to remote_dir via SFTP, skipping caches."""
    _sftp_mkdir_p(sftp, remote_dir)
    for item in sorted(local_dir.iterdir()):
        if item.name in _SKIP or item.suffix in _SKIP_EXT:
            continue
        remote_path = f"{remote_dir}/{item.name}"
        if item.is_dir():
            _sftp_upload_dir(sftp, item, remote_path)
        else:
            logger.info(f"[SCP] {item}  →  {remote_path}")
            sftp.put(str(item), remote_path)


def _deploy_files(client: paramiko.SSHClient):
    """Copy all edge-node source files to ~/edge-node/ on the remote server."""
    sftp = client.open_sftp()
    try:
        _sftp_mkdir_p(sftp, "edge-node")

        for dir_name in ["edge", "models", "configs"]:
            local = PROJECT_ROOT / dir_name
            if local.exists():
                logger.info(f"[SCP] Uploading {dir_name}/ …")
                _sftp_upload_dir(sftp, local, f"edge-node/{dir_name}")

        for fname in ["requirements_cpu.txt", "profiling_utils.py"]:
            local = PROJECT_ROOT / fname
            if local.exists():
                logger.info(f"[SCP] Uploading {fname} …")
                sftp.put(str(local), f"edge-node/{fname}")

        dockerfile = PROJECT_ROOT / "edge" / "Dockerfile"
        if dockerfile.exists():
            logger.info("[SCP] Uploading Dockerfile …")
            sftp.put(str(dockerfile), "edge-node/Dockerfile")

        compose_file = PROJECT_ROOT / "edge" / "docker-compose.yml"
        if compose_file.exists():
            logger.info("[SCP] Uploading docker-compose.yml …")
            sftp.put(str(compose_file), "edge-node/docker-compose.yml")
    finally:
        sftp.close()


def _upload_camera_files(client: paramiko.SSHClient, cameras: List[Camera]):
    """
    Upload local video files (non-RTSP camera paths) to ~/edge-node/edge/data/ on
    the remote server.  Skips cameras that already use RTSP/HTTP URLs.
    docker-compose.yml lives at ~/edge-node/edge/ and mounts ./data as /data inside
    the container, so ~/edge-node/edge/data/<file> is visible as /data/<file>.
    """
    local_cams = [c for c in cameras if _is_local_path(c.path_url or "")]
    if not local_cams:
        return

    # Ensure the directory exists and is writable by the SSH user.
    # Using SSH exec (not SFTP mkdir) so it works even if Docker previously
    # created the directory as root.
    _ssh_exec(client, "mkdir -p ~/edge-node/edge/data && chmod 755 ~/edge-node/edge/data")

    sftp = client.open_sftp()
    try:
        for cam in local_cams:
            local = Path(cam.path_url)
            if local.exists():
                remote = f"edge-node/edge/data/{local.name}"
                logger.info(f"[SCP] Uploading video {local} → ~/{remote}")
                sftp.put(str(local), remote)
            else:
                logger.warning(f"[SCP] Local video file not found, skipping: {cam.path_url}")
    finally:
        sftp.close()


# ── SSH helper ────────────────────────────────────────────────────────────────

def _ssh_exec(client: paramiko.SSHClient, cmd: str, timeout: int = 120):
    _, stdout, stderr = client.exec_command(cmd, timeout=timeout)
    out = stdout.read().decode().strip()
    err = stderr.read().decode().strip()
    rc  = stdout.channel.recv_exit_status()
    logger.info(f"[SSH] $ {cmd}  →  rc={rc}")
    if out: logger.info(f"[SSH] stdout: {out[:400]}")
    if err: logger.info(f"[SSH] stderr: {err[:400]}")
    return rc, out, err


# ── Background deploy ─────────────────────────────────────────────────────────

def _ensure_edge_running_bg(pa_id: int):
    """
    Background thread: ensure the edge container is running, then call
    /pipeline/initialize.  Uses its own DB session (request session is gone).
    """
    db = SessionLocal()
    try:
        pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
        if not pa or not pa.server:
            return

        server     = pa.server
        server_key = str(server.id)
        base_url   = _edge_url(pa)
        host_port  = server.port or 8080

        # ── Step 1: already healthy? ──────────────────────────────────────────
        if _is_healthy(base_url):
            logger.info(f"[DEPLOY] Edge server already healthy at {base_url}")
            # Still upload any new local video files via SFTP (volume is live)
            cameras = _cameras_for_zone(pa, db)
            if any(_is_local_path(c.path_url or "") for c in cameras):
                client = paramiko.SSHClient()
                client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                client.connect(
                    hostname=server.host, port=22,
                    username=server.username, password=server.password, timeout=15,
                )
                _upload_camera_files(client, cameras)
                client.close()
            _initialize_pipeline(pa, db, base_url)
            return

        # ── Step 2: SSH in ────────────────────────────────────────────────────
        with _deploy_lock:
            _deploy_states[server_key] = "deploying"

        logger.info(f"[DEPLOY] Edge not reachable — connecting via SSH to {server.host}")
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        client.connect(
            hostname=server.host, port=22,
            username=server.username, password=server.password, timeout=15,
        )

        cameras = _cameras_for_zone(pa, db)

        # Write EDGE_PORT to .env alongside the compose file so docker compose picks it up
        _ssh_exec(client, f"mkdir -p ~/edge-node/edge && echo 'EDGE_PORT={host_port}' > ~/edge-node/edge/.env")

        compose_cmd = "cd ~/edge-node/edge && docker compose up --build -d"
        compose_down_cmd = "cd ~/edge-node/edge && docker compose down --remove-orphans"

        rc, status_out, _ = _ssh_exec(
            client,
            "docker ps -a --filter name=edge-node --format '{{.Status}}'"
        )

        if status_out.startswith("Up"):
            # Container running but HTTP health failed — restart the stack
            logger.info("[DEPLOY] Container is Up but health failed — restarting stack…")
            _upload_camera_files(client, cameras)
            rc, _, err = _ssh_exec(client, compose_cmd, timeout=900)
            if rc != 0:
                raise RuntimeError(f"docker compose up failed: {err}")

        elif status_out.startswith("Exited"):
            # Stale Exited containers must be removed before recreating — old
            # container records reference volume paths that no longer exist on
            # disk, causing "no such file or directory" errors on recreate.
            # docker compose down clears that state cleanly.
            logger.info("[DEPLOY] Container exited — removing stale containers before restart…")
            _ssh_exec(client, compose_down_cmd, timeout=120)
            _upload_camera_files(client, cameras)
            rc, _, err = _ssh_exec(client, compose_cmd, timeout=900)
            if rc != 0:
                raise RuntimeError(f"docker compose up failed: {err}")

        else:
            # No container at all — first deploy: copy all files then build & start
            logger.info("[DEPLOY] No container found — copying files to remote server…")
            _deploy_files(client)
            _upload_camera_files(client, cameras)

            logger.info("[DEPLOY] Starting full stack (Kafka, MongoDB, MinIO, Redis, edge-node) — first build may take 10+ min…")
            rc, _, err = _ssh_exec(client, compose_cmd, timeout=900)
            if rc != 0:
                raise RuntimeError(f"docker compose up failed: {err}")

        client.close()

        # ── Step 3: wait for health (up to 90 s) ─────────────────────────────
        logger.info(f"[DEPLOY] Waiting for health check at {base_url}…")
        for _ in range(45):
            time.sleep(2)
            if _is_healthy(base_url):
                logger.info("[DEPLOY] Edge server is healthy!")
                break
        else:
            raise RuntimeError("Health check timed out after 90 s")

        with _deploy_lock:
            _deploy_states[server_key] = "running"

        # ── Step 4: initialize pipeline ───────────────────────────────────────
        _initialize_pipeline(pa, db, base_url)

    except Exception as exc:
        logger.exception(f"[DEPLOY] Failed for assignment {pa_id}: {exc}")
        if pa and pa.server:
            with _deploy_lock:
                _deploy_states[str(pa.server.id)] = f"failed: {exc}"
    finally:
        db.close()


def _initialize_pipeline(pa: PipelineAssignment, db: Session, base_url: str):
    pipeline_type = _slug(pa.pipeline_type.name) if pa.pipeline_type else "unknown"
    try:
        config = _build_edge_config(pa, db)
        config = _rewrite_config_paths(config)   # local paths → /data/<filename>
    except Exception as exc:
        logger.warning(f"[EDGE] Could not build config for assignment {pa.id}: {exc}")
        config = {}
    result = _call_edge(base_url, "/pipeline/initialize", {
        "pipeline_type": pipeline_type,
        "config": config,
    })
    logger.info(f"[EDGE] /pipeline/initialize → {result}")


# ── Routes ────────────────────────────────────────────────────────────────────

@router.get("", response_model=List[PipelineAssignmentResponse])
def list_assignments(zone_id: int = None, camera_zone_id: int = None,
                     db: Session = Depends(get_db), _=Depends(get_current_user)):
    q = db.query(PipelineAssignment)
    if zone_id:
        q = q.filter(PipelineAssignment.zone_id == zone_id)
    if camera_zone_id:
        q = q.filter(PipelineAssignment.camera_zone_id == camera_zone_id)
    return q.all()


@router.post("", response_model=PipelineAssignmentResponse, status_code=201)
def create_assignment(pa: PipelineAssignmentCreate, db: Session = Depends(get_db),
                      _=Depends(get_current_user)):
    db_pa = PipelineAssignment(**pa.model_dump())
    db.add(db_pa)
    db.commit()
    db.refresh(db_pa)

    # Fire-and-forget: ensure container is running, upload local video files, then initialize
    if db_pa.server:
        threading.Thread(
            target=_ensure_edge_running_bg,
            args=(db_pa.id,),
            daemon=True,
            name=f"deploy-{db_pa.id}",
        ).start()

    return db_pa


@router.get("/{pa_id}", response_model=PipelineAssignmentResponse)
def get_assignment(pa_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return pa


@router.put("/{pa_id}", response_model=PipelineAssignmentResponse)
def update_assignment(pa_id: int, updates: PipelineAssignmentUpdate,
                      db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(pa, key, val)
    db.commit()
    db.refresh(pa)
    return pa


@router.delete("/{pa_id}", status_code=204)
def delete_assignment(pa_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")
    db.delete(pa)
    db.commit()


@router.get("/{pa_id}/edge-status")
def get_edge_status(pa_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")

    base_url = _edge_url(pa)
    pipeline_type = _slug(pa.pipeline_type.name) if pa.pipeline_type else "unknown"

    server_key = str(pa.server.id) if pa.server else None
    if server_key:
        with _deploy_lock:
            deploy_state = _deploy_states.get(server_key)
        if deploy_state == "deploying":
            return {"pipeline_type": pipeline_type, "init_state": "deploying",
                    "detail": "Starting container on edge server…", "edge_url": base_url}
        if deploy_state and deploy_state.startswith("failed:"):
            return {"pipeline_type": pipeline_type, "init_state": "error",
                    "detail": deploy_state, "edge_url": base_url}

    url = f"{base_url}/pipeline/status"
    try:
        resp = requests.get(url, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        pt_status = data.get(pipeline_type, {})
        return {
            "pipeline_type": pipeline_type,
            "init_state": pt_status.get("init_state", "not_initialized"),
            "detail": None,
            "edge_url": url,
        }
    except requests.exceptions.ConnectionError as exc:
        detail = f"Connection refused at {base_url} — container may have crashed. Run: docker logs edge-node"
        logger.warning(f"[EDGE-STATUS] {detail} | raw: {exc}")
        return {"pipeline_type": pipeline_type, "init_state": "unreachable",
                "detail": detail, "edge_url": url}
    except requests.exceptions.Timeout:
        detail = f"Timed out after 5 s at {base_url}"
        logger.warning(f"[EDGE-STATUS] {detail}")
        return {"pipeline_type": pipeline_type, "init_state": "unreachable",
                "detail": detail, "edge_url": url}
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        logger.warning(f"[EDGE-STATUS] Unexpected error querying {url}: {detail}")
        return {"pipeline_type": pipeline_type, "init_state": "unreachable",
                "detail": detail, "edge_url": url}


@router.post("/{pa_id}/start", response_model=PipelineAssignmentResponse)
def start_pipeline(pa_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")

    pa.status = "running"
    db.commit()
    db.refresh(pa)

    base_url = _edge_url(pa)
    if pa.zone_id or pa.camera_zone_id:
        pipeline_type = _slug(pa.pipeline_type.name) if pa.pipeline_type else "unknown"

        # Always (re-)send this PA's config to the edge so its zones, rules,
        # and per-camera calibration take effect before start-camera is sent.
        # On a cold edge, /pipeline/initialize loads models in a background
        # thread and we wait below for it to become "ready". On a warm edge
        # it refreshes the in-memory config synchronously and the first
        # status poll returns "ready" immediately.
        logger.info(f"[START] Sending pipeline '{pipeline_type}' config to edge…")
        _initialize_pipeline(pa, db, base_url)
        for _ in range(90):
            try:
                s = requests.get(f"{base_url}/pipeline/status", timeout=5).json()
                if s.get(pipeline_type, {}).get("init_state") == "ready":
                    logger.info(f"[START] Pipeline '{pipeline_type}' is ready.")
                    break
            except Exception:
                pass
            time.sleep(1)

        # Zonal = floor/area grouping; zone_name = drawn CameraZone name
        if pa.camera_zone_id and pa.camera_zone:
            drawn_zone_name = pa.camera_zone.name
            zonal_name = (
                pa.camera_zone.camera.zone.name
                if pa.camera_zone.camera and pa.camera_zone.camera.zone
                else ""
            )
        else:
            drawn_zone_name = pa.zone.name if pa.zone else ""
            zonal_name = drawn_zone_name

        for cam in _cameras_for_zone(pa, db):
            # Collect all drawn zone slugs for this camera under this assignment
            if pa.camera_zone_id and pa.camera_zone and cam.id == pa.camera_zone.camera_id:
                drawn_zone_slugs = [_slug(pa.camera_zone.name)]
            else:
                czones = db.query(CameraZone).filter(CameraZone.camera_id == cam.id).all()
                drawn_zone_slugs = [_slug(cz.name) for cz in czones] or [_slug(drawn_zone_name)]

            url = cam.path_url or ""
            cam_payload = {
                "camera_id": cam.camera_id,
                "rtsp_url": _resolve_url(url),
                "name": cam.camera_name,
                "location": zonal_name,
                "enabled": cam.is_active,
                "target_fps": 15,
                "zonals": [zonal_name] if zonal_name else [],   # Zonal/floor-area (organisational)
                "zones": drawn_zone_slugs,                       # drawn polygon zone slugs
            }
            _call_edge(base_url, "/pipeline/start-camera", {
                "pipeline_type": pipeline_type,
                "camera": cam_payload,
            })

    return pa


@router.post("/{pa_id}/stop", response_model=PipelineAssignmentResponse)
def stop_pipeline(pa_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == pa_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")

    # Call the edge first and wait for it to finish writing video before
    # marking the assignment as stopped.  The edge endpoint is synchronous
    # and waits up to wait_video_timeout (default 30 s) for video threads.
    # Use a 45 s HTTP timeout to give the edge enough headroom.
    base_url = _edge_url(pa)
    if pa.zone_id or pa.camera_zone_id:
        pipeline_type = _slug(pa.pipeline_type.name) if pa.pipeline_type else "unknown"
        for cam in _cameras_for_zone(pa, db):
            _call_edge(base_url, "/pipeline/stop-camera", {
                "pipeline_type": pipeline_type,
                "camera_id": cam.camera_id,
            }, timeout=45)

    pa.status = "stopped"
    db.commit()
    db.refresh(pa)

    return pa
