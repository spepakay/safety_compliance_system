import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import Alarm, Camera, EdgeEvent
from app.core.security import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/events", tags=["Events"])


_ALARM_SCHEDULER_TYPES = {"periodic", "pre_event", "post_event"}


@router.post("", status_code=200)
def receive_event(payload: Dict[str, Any], db: Session = Depends(get_db)):
    """
    Accept an event POSTed by an edge node.
    No auth required — edge nodes don't hold user tokens.
    """
    # Alarm-scheduler events (periodic/pre_event/post_event) are notification
    # triggers, not violation records — discard them here to avoid flooding the UI.
    if payload.get("alarm_type") in _ALARM_SCHEDULER_TYPES:
        return {"status": "ignored"}

    event_id = payload.get("event_id") or payload.get("id") or (
        f"{payload.get('camera_id','?')}_{payload.get('rule_id','?')}_{int(time.time()*1000)}"
    )

    # Deduplicate: ignore if already stored
    if db.query(EdgeEvent.id).filter(EdgeEvent.event_id == event_id).first():
        return {"status": "duplicate"}

    ev = EdgeEvent(
        event_id=event_id,
        camera_id=payload.get("camera_id", ""),
        rule_id=payload.get("rule_id"),
        rule_name=payload.get("rule_name"),
        severity=payload.get("severity"),
        alarm_type=payload.get("alarm_type"),
        timestamp=payload.get("timestamp"),
        payload_json=json.dumps(payload),
    )
    db.add(ev)

    # Auto-create an Alarm entry so it appears in the Alarms tab / Dashboard
    alarm_type = _rule_to_alarm_type(payload.get("rule_id", ""))
    sev_raw = (payload.get("severity") or "medium").lower()
    severity = {"high": "High", "critical": "Critical", "medium": "Medium"}.get(sev_raw, "Pending")
    cam_str = payload.get("camera_id", "")
    cam_row = db.query(Camera).filter(Camera.camera_id == cam_str).first()
    ts_val = payload.get("timestamp")
    ts = datetime.utcfromtimestamp(ts_val) if ts_val else datetime.utcnow()
    alarm = Alarm(
        camera_id=cam_row.id if cam_row else None,
        alarm_type=alarm_type,
        severity=severity,
        status="pending",
        description=f"{payload.get('rule_name', alarm_type)} | Camera: {cam_str}",
        snapshot_url=payload.get("snapshot_url"),
        timestamp=ts,
    )
    db.add(alarm)
    db.commit()
    logger.debug(f"[EVENTS] Stored event {event_id} from camera {ev.camera_id}")
    return {"status": "ok", "event_id": event_id}


def _rule_to_alarm_type(rule_id: str) -> str:
    rule_id = (rule_id or "").lower()
    if any(k in rule_id for k in ("ppe", "hardhat", "vest", "helmet", "glove")):
        return "PPE Violation"
    if any(k in rule_id for k in ("fire", "smoke")):
        return "Smoke"
    if any(k in rule_id for k in ("vehicle", "forklift")):
        return "Intrusion"
    return "Intrusion"


@router.get("", response_model=List[Dict[str, Any]])
def list_events(
    camera_id: Optional[str] = Query(None),
    rule_id: Optional[str] = Query(None),
    limit: int = Query(100, le=1000),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    q = db.query(EdgeEvent).order_by(EdgeEvent.received_at.desc())
    if camera_id:
        q = q.filter(EdgeEvent.camera_id == camera_id)
    if rule_id:
        q = q.filter(EdgeEvent.rule_id == rule_id)
    # Exclude alarm-scheduler events. NULL alarm_type = real violation (must be allowed).
    # Plain NOT IN excludes NULLs in SQL, so we must explicitly include them.
    q = q.filter(
        or_(EdgeEvent.alarm_type.is_(None),
            ~EdgeEvent.alarm_type.in_(list(_ALARM_SCHEDULER_TYPES)))
    )
    rows = q.limit(limit).all()
    return [
        {
            "id": r.id,
            "event_id": r.event_id,
            "camera_id": r.camera_id,
            "rule_id": r.rule_id,
            "rule_name": r.rule_name,
            "severity": r.severity,
            "alarm_type": r.alarm_type,
            "timestamp": r.timestamp,
            "received_at": r.received_at.isoformat() if r.received_at else None,
            "payload": json.loads(r.payload_json) if r.payload_json else {},
        }
        for r in rows
    ]


@router.post("/{event_id}/clip", status_code=200)
def set_event_clip_url(event_id: str, body: Dict[str, Any], db: Session = Depends(get_db)):
    """
    Register the MinIO clip URL for an event once the edge node finishes
    uploading the clip. No auth — edge nodes call this, same as POST /api/events.

    The clip URL is merged into the stored payload so it is returned by
    GET /api/events and the dashboard can play the clip directly from MinIO,
    regardless of where the edge node is deployed.
    """
    clip_url = body.get("clip_url")
    if not clip_url:
        raise HTTPException(status_code=400, detail="clip_url required")

    ev = db.query(EdgeEvent).filter(EdgeEvent.event_id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")

    payload = json.loads(ev.payload_json) if ev.payload_json else {}
    payload["clip_url"] = clip_url
    ev.payload_json = json.dumps(payload)
    db.commit()
    logger.debug(f"[EVENTS] Registered clip URL for event {event_id}")
    return {"status": "ok", "event_id": event_id}
