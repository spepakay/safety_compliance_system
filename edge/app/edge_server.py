"""
Edge Node FastAPI Server
Exposes HTTP endpoints to initialize, start, and stop the safety pipeline.
The backend calls these endpoints when the operator clicks Assign / Start / Stop
in the UI pipeline control panel.
"""
import logging
import math
import sys
import threading
from pathlib import Path
from typing import Dict, Optional, Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

# Ensure the project root (parent of 'edge/') is on sys.path so that
# `from edge.app.main import SafetyComplianceEdge` resolves correctly.
_project_root = str(Path(__file__).resolve().parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)

from edge.app.main import SafetyComplianceEdge  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Edge Node API", version="1.0.0")

# ── Global state ──────────────────────────────────────────────────────────────
# One SafetyComplianceEdge instance per pipeline_type key.
_pipelines: Dict[str, SafetyComplianceEdge] = {}
_init_states: Dict[str, str] = {}   # pipeline_type -> "initializing" | "ready" | "error"
_pipelines_lock = threading.Lock()


# ── Request / response models ─────────────────────────────────────────────────

class InitializeRequest(BaseModel):
    pipeline_type: str
    config: Dict[str, Any]


class CameraRequest(BaseModel):
    pipeline_type: str
    camera: Dict[str, Any]   # single camera entry matching CameraConfig fields


class StopCameraRequest(BaseModel):
    pipeline_type: str
    camera_id: str
    wait_video_timeout: float = 30.0


# ── Helpers ───────────────────────────────────────────────────────────────────

def _sanitize_json(obj):
    """Replace NaN/Inf and numpy scalars (invalid JSON) with None, recursively."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, (int, str)):
        return obj
    # Catches Python float AND numpy float32/float64/float16
    try:
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        pass
    return str(obj)


def _get_pipeline(pipeline_type: str) -> SafetyComplianceEdge:
    with _pipelines_lock:
        p = _pipelines.get(pipeline_type)
    if p is None:
        raise HTTPException(status_code=404, detail=f"Pipeline '{pipeline_type}' not initialised")
    return p


# ── Endpoints ─────────────────────────────────────────────────────────────────

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/pipeline/status")
def pipeline_status():
    with _pipelines_lock:
        return {
            pt: {
                "init_state": _init_states.get(pt, "unknown"),
                "stats": _sanitize_json(_pipelines[pt].get_stats()) if pt in _pipelines else {},
            }
            for pt in _init_states
        }


@app.post("/pipeline/initialize", status_code=202)
def initialize_pipeline(req: InitializeRequest):
    """
    Cold start: load models in a background thread.
    Warm path: refresh the in-memory config in place so a newly-assigned
    pipeline (different zones/rules/calibration) takes effect on the next
    frame without restarting the container or interrupting running cameras.
    In-flight init: return early so the running init thread can finish.
    """
    with _pipelines_lock:
        existing_state = _init_states.get(req.pipeline_type)
        existing_pipeline = _pipelines.get(req.pipeline_type)

        if existing_state == "initializing":
            return JSONResponse(
                status_code=200,
                content={
                    "status": "already_initializing",
                    "pipeline_type": req.pipeline_type,
                    "init_state": existing_state,
                },
            )

        if existing_state == "ready" and existing_pipeline is not None:
            try:
                existing_pipeline.refresh_config(req.config)
            except Exception as exc:
                logger.exception(
                    f"[INIT] Refresh failed for '{req.pipeline_type}': {exc}"
                )
                raise HTTPException(
                    status_code=500, detail=f"Refresh failed: {exc}"
                ) from exc
            logger.info(
                f"[INIT] Pipeline '{req.pipeline_type}' config refreshed in place."
            )
            return JSONResponse(
                status_code=200,
                content={
                    "status": "refreshed",
                    "pipeline_type": req.pipeline_type,
                    "init_state": "ready",
                },
            )

        _init_states[req.pipeline_type] = "initializing"

    def _init_worker():
        try:
            logger.info(f"[INIT] Starting pipeline '{req.pipeline_type}'…")
            edge = SafetyComplianceEdge(config=req.config)
            logger.info(f"{req.config}, sai the actual configuration which is coming in")
            edge.initialize()
            with _pipelines_lock:
                _pipelines[req.pipeline_type] = edge
                _init_states[req.pipeline_type] = "ready"
            logger.info(f"[INIT] Pipeline '{req.pipeline_type}' ready.")
        except Exception as exc:
            logger.exception(f"[INIT] Pipeline '{req.pipeline_type}' failed: {exc}")
            with _pipelines_lock:
                _init_states[req.pipeline_type] = "error"

    threading.Thread(target=_init_worker, daemon=True,
                     name=f"init-{req.pipeline_type}").start()

    return {"status": "initializing", "pipeline_type": req.pipeline_type}


@app.post("/pipeline/start-camera")
def start_camera(req: CameraRequest):
    """
    Start the pipeline processing loop (once, idempotent) then hot-add the
    requested camera.  Calling this multiple times for the same camera is safe.
    """
    edge = _get_pipeline(req.pipeline_type)
    logger.info(f"{edge}, sai the actual edge which is coming in for {req.camera} camera")

    # Start the pipeline processing threads the first time a camera is added.
    # SafetyComplianceEdge.start() is idempotent only if _running is False.
    if not getattr(edge, "_running", False):
        try:
            edge.start()
            logger.info(f"[START] Pipeline '{req.pipeline_type}' processing started.")
        except Exception as exc:
            raise HTTPException(status_code=500,
                                detail=f"Failed to start pipeline: {exc}") from exc

    ok, msg = edge.add_camera(req.camera)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    camera_id = req.camera.get("camera_id", "")
    logger.info(f"[START] Camera '{camera_id}' added to pipeline '{req.pipeline_type}'.")
    return {"status": "started", "camera_id": camera_id, "message": msg}


@app.post("/pipeline/stop-camera")
def stop_camera(req: StopCameraRequest):
    """
    Stop a camera, wait for any in-flight video to finish writing, then return.
    Blocking so the backend can treat a successful response as "fully stopped"
    and update the UI only after the video file is complete.
    """
    edge = _get_pipeline(req.pipeline_type)
    try:
        success, msg = edge.remove_camera(
            req.camera_id, wait_video_timeout=req.wait_video_timeout
        )
        logger.info(f"[STOP] Camera '{req.camera_id}' (pipeline '{req.pipeline_type}'): {msg}")
        return {
            "status": "stopped" if success else "error",
            "camera_id": req.camera_id,
            "message": msg,
        }
    except Exception as exc:
        logger.warning(f"[STOP] Error stopping camera '{req.camera_id}': {exc}")
        raise HTTPException(status_code=500, detail=str(exc))


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    uvicorn.run("edge.app.edge_server:app", host="0.0.0.0", port=8080, reload=False)
