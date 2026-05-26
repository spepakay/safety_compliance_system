from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import PipelineType
from app.schemas.schemas import PipelineTypeCreate, PipelineTypeUpdate, PipelineTypeResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/pipeline-types", tags=["Pipeline Types"])


@router.get("", response_model=List[PipelineTypeResponse])
def list_pipeline_types(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.query(PipelineType).all()


@router.post("", response_model=PipelineTypeResponse, status_code=201)
def create_pipeline_type(pt: PipelineTypeCreate, db: Session = Depends(get_db),
                         _=Depends(get_current_user)):
    if db.query(PipelineType).filter(PipelineType.name == pt.name).first():
        raise HTTPException(status_code=400, detail="Pipeline type name already exists")
    db_pt = PipelineType(**pt.model_dump())
    db.add(db_pt)
    db.commit()
    db.refresh(db_pt)
    return db_pt


@router.get("/{pt_id}", response_model=PipelineTypeResponse)
def get_pipeline_type(pt_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pt = db.query(PipelineType).filter(PipelineType.id == pt_id).first()
    if not pt:
        raise HTTPException(status_code=404, detail="Pipeline type not found")
    return pt


@router.put("/{pt_id}", response_model=PipelineTypeResponse)
def update_pipeline_type(pt_id: int, updates: PipelineTypeUpdate, db: Session = Depends(get_db),
                         _=Depends(get_current_user)):
    pt = db.query(PipelineType).filter(PipelineType.id == pt_id).first()
    if not pt:
        raise HTTPException(status_code=404, detail="Pipeline type not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(pt, key, val)
    db.commit()
    db.refresh(pt)
    return pt


@router.delete("/{pt_id}", status_code=204)
def delete_pipeline_type(pt_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    pt = db.query(PipelineType).filter(PipelineType.id == pt_id).first()
    if not pt:
        raise HTTPException(status_code=404, detail="Pipeline type not found")
    db.delete(pt)
    db.commit()
