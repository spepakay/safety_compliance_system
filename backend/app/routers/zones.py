from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Zone
from app.schemas.schemas import ZoneCreate, ZoneUpdate, ZoneResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/zones", tags=["Zones"])


def _enrich(zone: Zone) -> dict:
    d = {c.name: getattr(zone, c.name) for c in zone.__table__.columns}
    d["site_name"] = zone.site.site_name if zone.site else None
    return d


@router.get("", response_model=List[ZoneResponse])
def list_zones(site_id: int = None, db: Session = Depends(get_db),
               _=Depends(get_current_user)):
    q = db.query(Zone)
    if site_id:
        q = q.filter(Zone.site_id == site_id)
    return [_enrich(z) for z in q.all()]


@router.post("", response_model=ZoneResponse, status_code=201)
def create_zone(zone: ZoneCreate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    db_zone = Zone(**zone.model_dump())
    db.add(db_zone)
    db.commit()
    db.refresh(db_zone)
    return _enrich(db_zone)


@router.get("/{zone_id}", response_model=ZoneResponse)
def get_zone(zone_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    return _enrich(zone)


@router.put("/{zone_id}", response_model=ZoneResponse)
def update_zone(zone_id: int, updates: ZoneUpdate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(zone, key, val)
    db.commit()
    db.refresh(zone)
    return _enrich(zone)


@router.delete("/{zone_id}", status_code=204)
def delete_zone(zone_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    db.delete(zone)
    db.commit()
