from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session
from datetime import datetime, timedelta
from app.database import get_db
from app.models.models import Alarm, Camera, Site
from app.schemas.schemas import AlarmCreate, AlarmUpdate, AlarmResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/alarms", tags=["Alarms"])


def _enrich_alarm(alarm: Alarm) -> dict:
    d = {c.name: getattr(alarm, c.name) for c in alarm.__table__.columns}
    d["camera_name"] = alarm.camera.camera_name if alarm.camera else None
    d["site_name"] = alarm.camera.site.site_name if alarm.camera and alarm.camera.site else None
    return d


@router.get("", response_model=List[AlarmResponse])
def list_alarms(severity: str = None, status: str = None, skip: int = 0, limit: int = 100,
                db: Session = Depends(get_db), _=Depends(get_current_user)):
    q = db.query(Alarm)
    if severity:
        q = q.filter(Alarm.severity == severity)
    if status:
        q = q.filter(Alarm.status == status)
    alarms = q.order_by(Alarm.timestamp.desc()).offset(skip).limit(limit).all()
    return [_enrich_alarm(a) for a in alarms]


@router.post("", response_model=AlarmResponse, status_code=201)
def create_alarm(alarm: AlarmCreate, db: Session = Depends(get_db),
                 _=Depends(get_current_user)):
    db_alarm = Alarm(**alarm.model_dump())
    db.add(db_alarm)
    db.commit()
    db.refresh(db_alarm)
    return _enrich_alarm(db_alarm)


@router.get("/{alarm_id}", response_model=AlarmResponse)
def get_alarm(alarm_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
    if not alarm:
        raise HTTPException(status_code=404, detail="Alarm not found")
    return _enrich_alarm(alarm)


@router.put("/{alarm_id}", response_model=AlarmResponse)
def update_alarm(alarm_id: int, updates: AlarmUpdate, db: Session = Depends(get_db),
                 _=Depends(get_current_user)):
    alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
    if not alarm:
        raise HTTPException(status_code=404, detail="Alarm not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(alarm, key, val)
    db.commit()
    db.refresh(alarm)
    return _enrich_alarm(alarm)


@router.delete("/{alarm_id}", status_code=204)
def delete_alarm(alarm_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    alarm = db.query(Alarm).filter(Alarm.id == alarm_id).first()
    if not alarm:
        raise HTTPException(status_code=404, detail="Alarm not found")
    db.delete(alarm)
    db.commit()
