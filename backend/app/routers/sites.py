from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Site
from app.schemas.schemas import SiteCreate, SiteUpdate, SiteResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/sites", tags=["Sites"])


@router.get("", response_model=List[SiteResponse])
def list_sites(skip: int = 0, limit: int = 100, db: Session = Depends(get_db),
               _=Depends(get_current_user)):
    return db.query(Site).offset(skip).limit(limit).all()


@router.post("", response_model=SiteResponse, status_code=201)
def create_site(site: SiteCreate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    if db.query(Site).filter(Site.site_name == site.site_name).first():
        raise HTTPException(status_code=400, detail="Site name already exists")
    db_site = Site(**site.model_dump())
    db.add(db_site)
    db.commit()
    db.refresh(db_site)
    return db_site


@router.get("/{site_id}", response_model=SiteResponse)
def get_site(site_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    return site


@router.put("/{site_id}", response_model=SiteResponse)
def update_site(site_id: int, updates: SiteUpdate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(site, key, val)
    db.commit()
    db.refresh(site)
    return site


@router.delete("/{site_id}", status_code=204)
def delete_site(site_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    site = db.query(Site).filter(Site.id == site_id).first()
    if not site:
        raise HTTPException(status_code=404, detail="Site not found")
    db.delete(site)
    db.commit()
