from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.models import Rule
from app.schemas.schemas import RuleCreate, RuleUpdate, RuleResponse
from app.core.security import get_current_user

router = APIRouter(prefix="/api/rules", tags=["Rules"])


def _enrich_rule(rule: Rule) -> dict:
    d = {c.name: getattr(rule, c.name) for c in rule.__table__.columns}
    d["pipeline_type_name"] = rule.pipeline_type.name if rule.pipeline_type else None
    return d


@router.get("", response_model=List[RuleResponse])
def list_rules(skip: int = 0, limit: int = 100, db: Session = Depends(get_db),
               _=Depends(get_current_user)):
    rules = db.query(Rule).offset(skip).limit(limit).all()
    return [_enrich_rule(r) for r in rules]


@router.post("", response_model=RuleResponse, status_code=201)
def create_rule(rule: RuleCreate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    db_rule = Rule(**rule.model_dump())
    db.add(db_rule)
    db.commit()
    db.refresh(db_rule)
    return _enrich_rule(db_rule)


@router.get("/{rule_id}", response_model=RuleResponse)
def get_rule(rule_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    rule = db.query(Rule).filter(Rule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    return _enrich_rule(rule)


@router.put("/{rule_id}", response_model=RuleResponse)
def update_rule(rule_id: int, updates: RuleUpdate, db: Session = Depends(get_db),
                _=Depends(get_current_user)):
    rule = db.query(Rule).filter(Rule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    for key, val in updates.model_dump(exclude_none=True).items():
        setattr(rule, key, val)
    db.commit()
    db.refresh(rule)
    return _enrich_rule(rule)


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db), _=Depends(get_current_user)):
    rule = db.query(Rule).filter(Rule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    db.delete(rule)
    db.commit()
