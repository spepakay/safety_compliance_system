from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Calibration, User
from app.schemas.schemas import CalibrationCreate, CalibrationUpdate, CalibrationResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/calibrations", tags=["Calibrations"])


@router.get("", response_model=List[CalibrationResponse])
def list_calibrations(camera_id: int = None, db: Session = Depends(get_db),
                      _=Depends(get_current_user)):
    q = db.query(Calibration)
    if camera_id:
        q = q.filter(Calibration.camera_id == camera_id)
    return q.order_by(Calibration.created_at.desc()).all()


@router.post("", response_model=CalibrationResponse, status_code=201)
def create_calibration(cal: CalibrationCreate, db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    # Set existing active calibrations for this camera to inactive
    db.query(Calibration).filter(
        Calibration.camera_id == cal.camera_id,
        Calibration.is_active == True
    ).update({"is_active": False})

    db_cal = Calibration(**cal.model_dump(), user_id=current_user.id)
    db.add(db_cal)
    db.commit()
    db.refresh(db_cal)
    return db_cal


@router.get("/{cal_id}", response_model=CalibrationResponse)
def get_calibration(cal_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    cal = db.query(Calibration).filter(Calibration.id == cal_id).first()
    if not cal:
        raise HTTPException(status_code=404, detail="Calibration not found")
    return cal


@router.put("/{cal_id}", response_model=CalibrationResponse)
def update_calibration(cal_id: int, updates: CalibrationUpdate, db: Session = Depends(get_db),
                       _=Depends(get_current_user)):
    cal = db.query(Calibration).filter(Calibration.id == cal_id).first()
    if not cal:
        raise HTTPException(status_code=404, detail="Calibration not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(cal, key, val)
    db.commit()
    db.refresh(cal)
    return cal


@router.delete("/{cal_id}", status_code=204)
def delete_calibration(cal_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    cal = db.query(Calibration).filter(Calibration.id == cal_id).first()
    if not cal:
        raise HTTPException(status_code=404, detail="Calibration not found")
    db.delete(cal)
    db.commit()
