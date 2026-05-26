from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import CameraZone, Camera
from app.schemas.schemas import CameraZoneCreate, CameraZoneUpdate, CameraZoneResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/camera-zones", tags=["Camera Zones"])


def _enrich(cz: CameraZone) -> dict:
    d = {c.name: getattr(cz, c.name) for c in cz.__table__.columns}
    d["camera_name"] = cz.camera.camera_name if cz.camera else None
    return d


@router.get("", response_model=List[CameraZoneResponse])
def list_camera_zones(camera_id: int = None, db: Session = Depends(get_db),
                      _=Depends(get_current_user)):
    q = db.query(CameraZone)
    if camera_id:
        q = q.filter(CameraZone.camera_id == camera_id)
    return [_enrich(cz) for cz in q.all()]


@router.post("", response_model=CameraZoneResponse, status_code=201)
def create_camera_zone(zone: CameraZoneCreate, db: Session = Depends(get_db),
                       _=Depends(get_current_user)):
    cam = db.query(Camera).filter(Camera.id == zone.camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    db_zone = CameraZone(**zone.model_dump())
    db.add(db_zone)
    db.commit()
    db.refresh(db_zone)
    return _enrich(db_zone)


@router.get("/{zone_id}", response_model=CameraZoneResponse)
def get_camera_zone(zone_id: int, db: Session = Depends(get_db),
                    _=Depends(get_current_user)):
    cz = db.query(CameraZone).filter(CameraZone.id == zone_id).first()
    if not cz:
        raise HTTPException(status_code=404, detail="Camera zone not found")
    return _enrich(cz)


@router.put("/{zone_id}", response_model=CameraZoneResponse)
def update_camera_zone(zone_id: int, updates: CameraZoneUpdate,
                       db: Session = Depends(get_db), _=Depends(get_current_user)):
    cz = db.query(CameraZone).filter(CameraZone.id == zone_id).first()
    if not cz:
        raise HTTPException(status_code=404, detail="Camera zone not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(cz, key, val)
    db.commit()
    db.refresh(cz)
    return _enrich(cz)


@router.delete("/{zone_id}", status_code=204)
def delete_camera_zone(zone_id: int, db: Session = Depends(get_db),
                       _=Depends(get_current_user)):
    cz = db.query(CameraZone).filter(CameraZone.id == zone_id).first()
    if not cz:
        raise HTTPException(status_code=404, detail="Camera zone not found")
    db.delete(cz)
    db.commit()
