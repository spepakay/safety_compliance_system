from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from app.database import get_db
from app.models.models import Alarm, Camera, EdgeEvent, Site
from app.schemas.schemas import DashboardStats
from app.core.security import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["Dashboard"])


@router.get("/stats", response_model=DashboardStats)
def get_dashboard_stats(db: Session = Depends(get_db), _=Depends(get_current_user)):
    total_cameras = db.query(Camera).count()
    total_sites = db.query(Site).count()
    total_alarms = db.query(Alarm).count()

    # Counts by severity
    sev_counts = (
        db.query(Alarm.severity, func.count(Alarm.id))
        .group_by(Alarm.severity)
        .all()
    )
    sev_map = {s: c for s, c in sev_counts}

    # Count by status (pending = not yet acknowledged/resolved)
    pending_alarms_count = (
        db.query(func.count(Alarm.id))
        .filter(Alarm.status == "pending")
        .scalar()
    )

    # Alarms by type
    type_counts = (
        db.query(Alarm.alarm_type, func.count(Alarm.id))
        .group_by(Alarm.alarm_type)
        .all()
    )
    alarms_by_type = {t: c for t, c in type_counts}

    # Alarms by camera (top 6)
    cam_counts = (
        db.query(Camera.camera_name, func.count(Alarm.id))
        .join(Alarm, Alarm.camera_id == Camera.id, isouter=True)
        .group_by(Camera.camera_name)
        .order_by(func.count(Alarm.id).desc())
        .limit(6)
        .all()
    )
    alarms_by_camera = [{"camera": name, "count": cnt} for name, cnt in cam_counts]

    # Alarms over time (last 7 days)
    seven_days_ago = datetime.utcnow() - timedelta(days=7)
    daily_counts = (
        db.query(
            func.date(Alarm.timestamp).label("day"),
            func.count(Alarm.id).label("count"),
        )
        .filter(Alarm.timestamp >= seven_days_ago)
        .group_by(func.date(Alarm.timestamp))
        .order_by(func.date(Alarm.timestamp))
        .all()
    )
    alarms_over_time = [{"date": str(d), "count": c} for d, c in daily_counts]

    # Severity distribution
    total = total_alarms or 1
    severity_distribution = {
        "Critical": round(sev_map.get("Critical", 0) / total * 100, 1),
        "High":     round(sev_map.get("High", 0) / total * 100, 1),
        "Medium":   round(sev_map.get("Medium", 0) / total * 100, 1),
        "Pending":  round(sev_map.get("Pending", 0) / total * 100, 1),
    }

    # ── Edge violations (EdgeEvent table) ─────────────────────────────────────
    total_violations = db.query(EdgeEvent).count()

    rule_counts = (
        db.query(EdgeEvent.rule_name, func.count(EdgeEvent.id))
        .filter(EdgeEvent.rule_name.isnot(None))
        .group_by(EdgeEvent.rule_name)
        .all()
    )
    violations_by_rule = {r: c for r, c in rule_counts}

    cam_viol_counts = (
        db.query(EdgeEvent.camera_id, func.count(EdgeEvent.id))
        .filter(EdgeEvent.camera_id.isnot(None))
        .group_by(EdgeEvent.camera_id)
        .order_by(func.count(EdgeEvent.id).desc())
        .limit(6)
        .all()
    )
    violations_by_camera = [{"camera": cam, "count": cnt} for cam, cnt in cam_viol_counts]

    daily_viol = (
        db.query(
            func.date(EdgeEvent.received_at).label("day"),
            func.count(EdgeEvent.id).label("count"),
        )
        .filter(EdgeEvent.received_at >= seven_days_ago)
        .group_by(func.date(EdgeEvent.received_at))
        .order_by(func.date(EdgeEvent.received_at))
        .all()
    )
    violations_over_time = [{"date": str(d), "count": c} for d, c in daily_viol]

    return DashboardStats(
        total_cameras=total_cameras,
        total_sites=total_sites,
        total_alarms=total_alarms,
        critical_alarms=sev_map.get("Critical", 0),
        high_alarms=sev_map.get("High", 0),
        medium_alarms=sev_map.get("Medium", 0),
        pending_alarms=pending_alarms_count,
        alarms_by_type=alarms_by_type,
        alarms_by_camera=alarms_by_camera,
        alarms_over_time=alarms_over_time,
        severity_distribution=severity_distribution,
        total_violations=total_violations,
        violations_by_rule=violations_by_rule,
        violations_by_camera=violations_by_camera,
        violations_over_time=violations_over_time,
    )
