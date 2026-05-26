from typing import Any, Dict
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
import json
import yaml as pyyaml

from app.database import get_db
from app.models.models import PipelineAssignment, PipelineConfig, Camera, CameraZone, Rule, Zone, Calibration
from app.core.security import get_current_user

router = APIRouter(prefix="/api/pipeline-configs", tags=["Pipeline Configs"])


def _slug(t: str) -> str:
    return t.lower().replace(" ", "_").replace("-", "_")


def _parse_rule_def(rule: Rule) -> dict:
    if not rule.definition_json:
        return {"conditions": [], "cooldown_seconds": 300, "zone_ids": []}
    try:
        return json.loads(rule.definition_json)
    except Exception:
        return {"conditions": [], "cooldown_seconds": 300, "zone_ids": []}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "backend_url": "http://host.docker.internal:8000",
    "max_cameras": 8,
    "target_fps": 15,
    "frame_buffer_seconds": 30,
    "pixels_per_meter": 50,
    "enable_video_clips": True,
    "clip_pre_seconds": 5,
    "clip_post_seconds": 5,
    "clip_output_dir": "/tmp/event_clips",
    "debug_enabled": False,
    "debug_output_dir": "output/videos/debug",
    "draw_detections": True,
    "draw_tracks": True,
    "draw_violations": True,
    "queue_db_path": "/tmp/event_queue.db",
    "max_queue_size": 10000,
    # Kafka — service name "kafka" resolves inside the Docker Compose network
    "kafka_enabled": True,
    "kafka_bootstrap_servers": "kafka:9092",
    "kafka_topic": "safety-events",
    "kafka_acks": "all",
    "kafka_retries": 3,
    # MinIO — service name "minio" resolves inside the Docker Compose network
    "minio_enabled": True,
    "minio_endpoint": "minio:9000",
    "minio_access_key": "minioadmin",
    "minio_secret_key": "minioadmin",
    "minio_bucket_snapshots": "snapshots",
    "minio_bucket_clips": "video-clips",
    "minio_secure": False,
    # MongoDB — service name "mongodb" resolves inside the Docker Compose network
    "mongodb_enabled": True,
    "mongodb_uri": "mongodb://mongodb:27017/",
    "mongodb_database": "warehouse_safety",
    # Redis — service name "redis" resolves inside the Docker Compose network
    "redis_enabled": True,
    "redis_url": "redis://redis:6379",
    "redis_channel": "safety_alerts",
    "alarm_interval_seconds": 4.0,
    "alarm_pre_seconds": 0.5,
    "alarm_post_seconds": 0.5,
    "alarms_enabled": True,
    "tracker_max_age": 30,
    "tracker_min_hits": 3,
    "det_device": "cpu",
    "confidence_threshold": 0.5,
    "object_model": "models/yolov8n.pt",
    "ppe_model": "models/ppe_detector.pt",
    "smoke_fire_model": "models/smoke_fire.pt",
    "key_point_model": "models/key_point_detection.pt",
    "vehicle_model": "models/vehicle.pt",
    "action_model": "prithivMLmods/Human-Action-Recognition",
    "enable_ppe": True,
    "enable_vehicle": True,
    "enable_smoke_fire": True,
    "enable_action_recognition": True,
    "vehicle_classes": ["forklift", "truck", "loader", "pallet_jack"],
    "default_ppe_required": ["Safety Vest"],
    "temporal_window": 10,
    "log_level": "INFO",
    "log_file": "logs/edge_node.log",
    "log_max_size_mb": 100,
    "log_backup_count": 5,
}


def _camera_zonals(c: Camera, db: Session) -> list:
    """Return [{id, name}] for all Zonals (Zone table) linked to a camera."""
    zone_ids = set()
    if c.zone_id:
        zone_ids.add(c.zone_id)
    if c.zones_json:
        try:
            parsed = json.loads(c.zones_json)
            if isinstance(parsed, list):
                for zid in parsed:
                    zone_ids.add(int(zid))
        except Exception:
            pass
    if not zone_ids:
        return []
    zones = db.query(Zone).filter(Zone.id.in_(zone_ids)).all()
    return [{"id": z.id, "name": z.name} for z in zones]


_STALE_ACTION_MODEL = "models/action_recognition.h5"

def _get_or_create_pc(assignment_id: int, db: Session) -> PipelineConfig:
    pc = db.query(PipelineConfig).filter(PipelineConfig.assignment_id == assignment_id).first()
    if not pc:
        pc = PipelineConfig(assignment_id=assignment_id, settings_json=json.dumps(DEFAULT_SETTINGS))
        db.add(pc)
        db.commit()
        db.refresh(pc)
    else:
        try:
            s = json.loads(pc.settings_json)
            if s.get("action_model") == _STALE_ACTION_MODEL:
                s["action_model"] = DEFAULT_SETTINGS["action_model"]
                pc.settings_json = json.dumps(s)
                db.commit()
        except Exception:
            pass
    return pc


def _assembled(pa: PipelineAssignment, db: Session) -> dict:
    zone = pa.zone           # Zonal (Zone table)
    server = pa.server
    pt = pa.pipeline_type
    camera_zone = pa.camera_zone  # drawn polygon CameraZone (may be None)

    # ── Resolve cameras and Zonal context ─────────────────────────────────────
    if pa.camera_zone_id and camera_zone:
        cameras = [camera_zone.camera] if camera_zone.camera else []
        zonal_name = (
            camera_zone.camera.zone.name
            if camera_zone.camera and camera_zone.camera.zone
            else ""
        )
        site = camera_zone.camera.site if (camera_zone.camera and camera_zone.camera.site) else None
    elif pa.zone_id:
        all_cams = db.query(Camera).all()
        cameras = []
        for cam in all_cams:
            if cam.zone_id == pa.zone_id:
                cameras.append(cam)
                continue
            if cam.zones_json:
                try:
                    ids = [int(z) for z in json.loads(cam.zones_json)]
                    if pa.zone_id in ids:
                        cameras.append(cam)
                except Exception:
                    pass
        zonal_name = zone.name if zone else ""
        site = zone.site if zone else None
    else:
        cameras = []
        zonal_name = ""
        site = None

    # ── Rules: all rules for this pipeline type apply to every camera ──────────
    if pa.pipeline_type_id:
        rules = db.query(Rule).filter(Rule.pipeline_type_id == pa.pipeline_type_id).all()
    else:
        rules = []

    # ── CameraZone defs: drawn polygon zones (used for rules.zones in config) ──
    # For a per-CameraZone assignment use just that one zone; otherwise collect
    # all CameraZones that belong to the cameras in this pipeline.
    if pa.camera_zone_id and camera_zone:
        raw_czones = [camera_zone]
    else:
        raw_czones = []
        seen_cz_ids: set = set()
        for cam in cameras:
            for cz in db.query(CameraZone).filter(CameraZone.camera_id == cam.id).all():
                if cz.id not in seen_cz_ids:
                    raw_czones.append(cz)
                    seen_cz_ids.add(cz.id)

    def _ppe_veh_from_rules():
        """Derive ppe_required / vehicles_allowed from all rules in scope."""
        ppe: set = set()
        veh: set = set()
        for r in rules:
            rdef = _parse_rule_def(r)
            for cond in rdef.get("conditions", []):
                if cond.get("type") == "ppe_missing":
                    for item in cond.get("parameters", {}).get("items", []):
                        ppe.add(item)
                elif cond.get("type") == "proximity":
                    for v in cond.get("parameters", {}).get("vehicle_classes", []):
                        veh.add(v)
        return sorted(ppe), sorted(veh)

    ppe_req, veh_allow = _ppe_veh_from_rules()

    camera_zone_defs = []
    for cz in raw_czones:
        polygon = []
        if cz.coordinates:
            try:
                pts = json.loads(cz.coordinates)
                # Stored as normalised 0-1; keep as-is for the config
                polygon = [[round(p["x"], 4), round(p["y"], 4)] for p in pts]
            except Exception:
                pass
        camera_zone_defs.append({
            "czone_id": cz.id,
            "camera_db_id": cz.camera_id,
            "slug": _slug(cz.name),
            "name": cz.name,
            "type": "restricted",
            "polygon": polygon,
            "ppe_required": ppe_req,
            "vehicles_allowed": veh_allow,
        })

    # ── Zonal defs (Zone table): kept for resolving rule zone_ids ──────────────
    all_zone_ids: set = set()
    if pa.zone_id:
        all_zone_ids.add(pa.zone_id)
    for cam in cameras:
        if cam.zone_id:
            all_zone_ids.add(cam.zone_id)
    for r in rules:
        rdef = _parse_rule_def(r)
        for zid in rdef.get("zone_ids", []):
            all_zone_ids.add(int(zid))
    zonal_objects = db.query(Zone).filter(Zone.id.in_(all_zone_ids)).all() if all_zone_ids else []
    zonal_defs = [{"id": z.id, "slug": _slug(z.name), "name": z.name} for z in zonal_objects]

    # ── Enrich rules ───────────────────────────────────────────────────────────
    enriched_rules = []
    for r in rules:
        rdef = _parse_rule_def(r)
        enriched_rules.append({
            "id": r.id,
            "name": r.name,
            "severity": r.severity,
            "camera_name": None,
            "is_active": r.is_active,
            "conditions": rdef.get("conditions", []),
            "cooldown_seconds": rdef.get("cooldown_seconds", 300),
            "zone_ids": [int(zid) for zid in rdef.get("zone_ids", [])],
        })

    pc = _get_or_create_pc(pa.id, db)
    stored: dict = {}
    if pc.settings_json:
        try:
            stored = json.loads(pc.settings_json)
        except Exception:
            stored = {}
    settings = {**DEFAULT_SETTINGS, **stored}

    def _cam_zonals(c: Camera) -> list:
        """Zonal names for a camera (organisational floor/area grouping)."""
        names = []
        if c.zone_id:
            z = db.query(Zone).filter(Zone.id == c.zone_id).first()
            if z:
                names.append(z.name)
        if c.zones_json:
            try:
                for zid in json.loads(c.zones_json):
                    z = db.query(Zone).filter(Zone.id == int(zid)).first()
                    if z and z.name not in names:
                        names.append(z.name)
            except Exception:
                pass
        return names

    def _cam_zone_slugs(c: Camera) -> list:
        """Drawn polygon zone slugs for a camera (match rules.zones IDs)."""
        if pa.camera_zone_id and camera_zone and c.id == camera_zone.camera_id:
            return [_slug(camera_zone.name)]
        czs = db.query(CameraZone).filter(CameraZone.camera_id == c.id).all()
        return [_slug(cz.name) for cz in czs]

    def _cam_calibration(c: Camera):
        """Active calibration for a camera, or None if not calibrated.

        Returns a dict with the normalized 0-1 image points and real-world
        dimensions so the edge can build a GroundPlaneCalibrator at runtime.
        """
        cal = (
            db.query(Calibration)
            .filter(Calibration.camera_id == c.id, Calibration.is_active == True)
            .first()
        )
        if not cal or not cal.points:
            return None
        try:
            points = json.loads(cal.points)  # [{x, y}, ...]  normalized 0-1
        except Exception:
            return None
        if len(points) < 4:
            return None
        return {
            "points": points,
            "param_x": cal.param_x,   # floor length in cm
            "param_y": cal.param_y,   # floor width in cm
        }

    return {
        "assignment_id": pa.id,
        "auto": {
            "pipeline_type": pt.name if pt else "—",
            "pipeline_type_description": (pt.description or "") if pt else "",
            "server_name": server.name if server else "—",
            "server_host": server.host if server else "—",
            "server_port": server.port if server else 8080,
            "server_username": server.username if server else "—",
            "site_name": site.site_name if site else "—",
            "zonal_name": zonal_name,
            "zone_name": zonal_name,  # kept for backward compat
            "cameras": [
                {
                    "camera_id": c.camera_id,
                    "name": c.camera_name,
                    "stream_url": c.path_url or "",
                    "stream_type": c.stream_type or "—",
                    "is_active": c.is_active,
                    "zonals": _cam_zonals(c),           # Zonal names (floor/area)
                    "zones": _cam_zone_slugs(c),        # drawn polygon zone slugs
                    "calibration": _cam_calibration(c), # active calibration or None
                }
                for c in cameras
            ],
            "rules": enriched_rules,
            "camera_zone_defs": camera_zone_defs,  # drawn polygon CameraZone definitions
            "zone_defs": zonal_defs,               # Zonal (Zone table) records for rule mapping
        },
        "settings": settings,
    }


def _config_dict(auto: dict, s: dict) -> dict:
    """Build the full edge config dict from assembled auto/settings data."""
    zonal_name = auto.get("zonal_name") or auto.get("zone_name", "")
    czds = auto["camera_zone_defs"]   # drawn polygon zone definitions

    # Calibration state per camera (used for generated_runtime and per-camera entry)
    _calibrated_cams = [c["camera_id"] for c in auto["cameras"] if c.get("calibration")]
    _missing_cams    = [c["camera_id"] for c in auto["cameras"] if not c.get("calibration")]

    def _rule_zone_ids(rule_zone_ids: list) -> list:
        """Map Zonal IDs stored in rule definitions to drawn zone slugs."""
        if czds:
            # Per-CameraZone assignment: the drawn zones ARE the restriction scope
            return [czd["slug"] for czd in czds]
        # Legacy Zonal-level: resolve integer zone ID → Zonal slug
        return [
            next((z["slug"] for z in auto["zone_defs"] if z["id"] == zid), str(zid))
            for zid in rule_zone_ids
        ]

    return {
        "pipeline": {"type": _slug(auto["pipeline_type"])},
        "device": {
            "device_id": f"edge_{_slug(auto['server_name'])}",
            "name": auto["server_name"],
            "site_id": auto["site_name"],
            "backend_url": s.get("backend_url", "http://host.docker.internal:8000"),
        },
        "kafka": {
            "enabled": s["kafka_enabled"],
            "bootstrap_servers": s["kafka_bootstrap_servers"],
            "topic": s["kafka_topic"],
            "acks": s["kafka_acks"],
            "retries": s["kafka_retries"],
        },
        "minio": {
            "enabled": s["minio_enabled"],
            "endpoint": s["minio_endpoint"],
            "access_key": s["minio_access_key"],
            "secret_key": s["minio_secret_key"],
            "bucket_snapshots": s["minio_bucket_snapshots"],
            "bucket_clips": s["minio_bucket_clips"],
            "secure": s["minio_secure"],
        },
        "mongodb": {
            "enabled": s["mongodb_enabled"],
            "uri": s["mongodb_uri"],
            "database": s["mongodb_database"],
        },
        "redis": {
            "enabled": s["redis_enabled"],
            "url": s["redis_url"],
            "alerts_channel": s["redis_channel"],
        },
        "max_cameras": s["max_cameras"],
        "target_fps": s["target_fps"],
        "frame_buffer_seconds": s["frame_buffer_seconds"],
        "pixels_per_meter": s["pixels_per_meter"],
        "enable_video_clips": s["enable_video_clips"],
        "pre_event_seconds": s["clip_pre_seconds"],
        "post_event_seconds": s["clip_post_seconds"],
        "clip_output_dir": s["clip_output_dir"],
        "debug_visualization": {
            "enabled": s["debug_enabled"],
            "output_dir": s["debug_output_dir"],
            "draw_detections": s["draw_detections"],
            "draw_tracks": s["draw_tracks"],
            "draw_violations": s["draw_violations"],
        },
        "queue_db_path": s["queue_db_path"],
        "max_queue_size": s["max_queue_size"],
        "alarms": {
            "periodic_interval_seconds": s["alarm_interval_seconds"],
            "pre_event_seconds": s["alarm_pre_seconds"],
            "post_event_seconds": s["alarm_post_seconds"],
            "enabled": s["alarms_enabled"],
        },
        "tracker_max_age": s["tracker_max_age"],
        "tracker_min_hits": s["tracker_min_hits"],
        "detection": {
            "device": s["det_device"],
            "confidence_threshold": s["confidence_threshold"],
            "object_model": s["object_model"],
            "ppe_model": s["ppe_model"],
            "smoke_fire_model": s["smoke_fire_model"],
            "key_point_det_model": s["key_point_model"],
            "vehicle_det_model": s["vehicle_model"],
            "action_recognition_model": s["action_model"],
            "enable_ppe": s["enable_ppe"],
            "enable_vehicle": s["enable_vehicle"],
            "enable_smoke_fire": s["enable_smoke_fire"],
            "enable_action_recognition": s["enable_action_recognition"],
            "vehicle_classes": s["vehicle_classes"],
            "default_ppe_required": s["default_ppe_required"],
            "temporal_window": s["temporal_window"],
        },
        "cameras": [
            {
                "camera_id": c["camera_id"],
                "rtsp_url": c["stream_url"],
                "name": c["name"],
                "location": zonal_name,
                "enabled": c["is_active"],
                "target_fps": s["target_fps"],
                # zonals = Zonal/floor-area names (organisational)
                "zonals": c["zonals"],
                # zones = drawn polygon zone slugs (must match rules.zones[].id)
                "zones": c["zones"] if c["zones"] else [_slug(zonal_name)],
                # calibration = active GroundPlane calibration data, or absent if not calibrated.
                # Edge converts normalized points → pixels at runtime using the actual frame size.
                **({"calibration": c["calibration"]} if c.get("calibration") else {}),
            }
            for c in auto["cameras"]
        ],
        # Tells the edge which cameras have calibration and whether proximity
        # distance rules can be enabled.
        "generated_runtime": {
            "calibration": {
                "distance_rules_enabled": len(_missing_cams) == 0,
                "calibrated_camera_ids": _calibrated_cams,
                "missing_camera_ids": _missing_cams,
            }
        },
        "rules": {
            # Drawn polygon CameraZone definitions with polygon coordinates
            "zones": [
                {
                    "id": z["slug"],
                    "name": z["name"],
                    "polygon": z["polygon"],
                    "type": z["type"],
                    **({"ppe_required": z["ppe_required"]} if z["ppe_required"] else {}),
                    **({"vehicles_allowed": z["vehicles_allowed"]} if z["vehicles_allowed"] else {}),
                }
                for z in czds
            ] or [{"id": _slug(zonal_name), "name": zonal_name, "type": "restricted", "polygon": []}],
            "rules": [
                {
                    "id": _slug(r["name"]),
                    "name": r["name"],
                    "conditions": r["conditions"],
                    "severity": r["severity"].lower(),
                    "cooldown_seconds": r["cooldown_seconds"],
                    "enabled": r["is_active"],
                    **({"zone_ids": _rule_zone_ids(r["zone_ids"])} if r["zone_ids"] else {}),
                }
                for r in auto["rules"]
            ],
        },
        "logging": {
            "level": s["log_level"],
            "file": s["log_file"],
            "max_size_mb": s["log_max_size_mb"],
            "backup_count": s["log_backup_count"],
        },
    }


def _build_edge_config(pa: PipelineAssignment, db: Session) -> dict:
    """Return the full edge config dict for *pa* (same structure as the YAML export)."""
    data = _assembled(pa, db)
    return _config_dict(data["auto"], data["settings"])


@router.get("")
def list_configs(db: Session = Depends(get_db), _=Depends(get_current_user)):
    assignments = db.query(PipelineAssignment).all()
    result = []
    for pa in assignments:
        zone = pa.zone
        server = pa.server
        pt = pa.pipeline_type
        site = zone.site if zone else None
        result.append({
            "assignment_id": pa.id,
            "pipeline_type": pt.name if pt else "—",
            "zone_name": zone.name if zone else "—",
            "site_name": site.site_name if site else "—",
            "server_name": server.name if server else "—",
        })
    return result


@router.get("/{assignment_id}")
def get_config(assignment_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == assignment_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")
    return _assembled(pa, db)


class SettingsPayload(BaseModel):
    settings: Dict[str, Any]


@router.put("/{assignment_id}/settings")
def save_settings(assignment_id: int, body: SettingsPayload, db: Session = Depends(get_db),
                  _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == assignment_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")
    pc = _get_or_create_pc(assignment_id, db)
    pc.settings_json = json.dumps(body.settings)
    pc.updated_at = datetime.utcnow()
    db.commit()
    return {"status": "ok"}


@router.get("/{assignment_id}/yaml", response_class=PlainTextResponse)
def export_yaml(assignment_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pa = db.query(PipelineAssignment).filter(PipelineAssignment.id == assignment_id).first()
    if not pa:
        raise HTTPException(status_code=404, detail="Assignment not found")

    data = _assembled(pa, db)
    config = _config_dict(data["auto"], data["settings"])
    return pyyaml.dump(config, default_flow_style=False, sort_keys=False, allow_unicode=True)
