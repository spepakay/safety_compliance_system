from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Camera, Site, Zone
from app.schemas.schemas import CameraCreate, CameraUpdate, CameraResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/cameras", tags=["Cameras"])


def _enrich(camera: Camera) -> dict:
    d = {c.name: getattr(camera, c.name) for c in camera.__table__.columns}
    d["site_name"] = camera.site.site_name if camera.site else None
    d["zone_name"] = camera.zone.name if camera.zone else None
    return d


@router.get("", response_model=List[CameraResponse])
def list_cameras(site_id: int = None, db: Session = Depends(get_db),
                 _=Depends(get_current_user)):
    q = db.query(Camera)
    if site_id:
        q = q.filter(Camera.site_id == site_id)
    cameras = q.all()
    return [_enrich(c) for c in cameras]


@router.post("", response_model=CameraResponse, status_code=201)
def create_camera(camera: CameraCreate, db: Session = Depends(get_db),
                  _=Depends(get_current_user)):
    if db.query(Camera).filter(Camera.camera_id == camera.camera_id).first():
        raise HTTPException(status_code=400, detail="Camera ID already exists")
    db_cam = Camera(**camera.model_dump())
    db.add(db_cam)
    db.commit()
    db.refresh(db_cam)
    return _enrich(db_cam)


@router.get("/{camera_id}", response_model=CameraResponse)
def get_camera(camera_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    return _enrich(cam)


@router.put("/{camera_id}", response_model=CameraResponse)
def update_camera(camera_id: int, updates: CameraUpdate, db: Session = Depends(get_db),
                  _=Depends(get_current_user)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(cam, key, val)
    db.commit()
    db.refresh(cam)
    return _enrich(cam)


@router.delete("/{camera_id}", status_code=204)
def delete_camera(camera_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    db.delete(cam)
    db.commit()
