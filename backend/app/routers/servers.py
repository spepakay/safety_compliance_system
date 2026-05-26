from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Server
from app.schemas.schemas import ServerCreate, ServerUpdate, ServerResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/servers", tags=["Servers"])


@router.get("", response_model=List[ServerResponse])
def list_servers(db: Session = Depends(get_db), _=Depends(get_current_user)):
    return db.query(Server).all()


@router.post("", response_model=ServerResponse, status_code=201)
def create_server(server: ServerCreate, db: Session = Depends(get_db),
                  _=Depends(get_current_user)):
    db_server = Server(**server.model_dump())
    db.add(db_server)
    db.commit()
    db.refresh(db_server)
    return db_server


@router.get("/{server_id}", response_model=ServerResponse)
def get_server(server_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    server = db.query(Server).filter(Server.id == server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Server not found")
    return server


@router.put("/{server_id}", response_model=ServerResponse)
def update_server(server_id: int, updates: ServerUpdate, db: Session = Depends(get_db),
                  _=Depends(get_current_user)):
    server = db.query(Server).filter(Server.id == server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Server not found")
    update_data = updates.model_dump(exclude_none=True)
    # Don't overwrite password with an empty string — omit means "keep existing"
    if "password" in update_data and not update_data["password"]:
        del update_data["password"]
    for key, val in update_data.items():
        setattr(server, key, val)
    db.commit()
    db.refresh(server)
    return server


@router.delete("/{server_id}", status_code=204)
def delete_server(server_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    server = db.query(Server).filter(Server.id == server_id).first()
    if not server:
        raise HTTPException(status_code=404, detail="Server not found")
    db.delete(server)
    db.commit()
