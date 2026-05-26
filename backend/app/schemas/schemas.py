from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, EmailStr


# ─── USER ──────────────────────────────────────────────────────────────────
class UserBase(BaseModel):
    username: str
    email: EmailStr
    role: Optional[str] = "viewer"

class UserCreate(UserBase):
    password: str

class UserResponse(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    model_config = {"from_attributes": True}

class LoginRequest(BaseModel):
    username: str
    password: str

class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    username: Optional[str] = None

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    new_password: str


# ─── SITE ──────────────────────────────────────────────────────────────────
class SiteBase(BaseModel):
    site_name: str
    address: Optional[str] = None

class SiteCreate(SiteBase):
    pass

class SiteUpdate(BaseModel):
    site_name: Optional[str] = None
    address: Optional[str] = None

class SiteResponse(SiteBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


# ─── ZONE ──────────────────────────────────────────────────────────────────
class ZoneBase(BaseModel):
    name: str
    site_id: int
    description: Optional[str] = None
    coordinates: Optional[str] = None
    zone_type: Optional[str] = None          # loading | restricted | hazardous | general
    ppe_required: Optional[str] = None       # JSON array: ["Hardhat","Safety Vest"]
    vehicles_allowed: Optional[str] = None   # JSON array: ["forklift","pallet_jack"]

class ZoneCreate(ZoneBase):
    pass

class ZoneUpdate(BaseModel):
    name: Optional[str] = None
    site_id: Optional[int] = None
    description: Optional[str] = None
    coordinates: Optional[str] = None
    zone_type: Optional[str] = None
    ppe_required: Optional[str] = None
    vehicles_allowed: Optional[str] = None

class ZoneResponse(ZoneBase):
    id: int
    created_at: datetime
    site_name: Optional[str] = None
    model_config = {"from_attributes": True}


# ─── SERVER ────────────────────────────────────────────────────────────────
class ServerBase(BaseModel):
    name: str
    username: Optional[str] = None
    host: str
    port: Optional[int] = 8080
    status: Optional[str] = "active"
    description: Optional[str] = None
    # password is intentionally excluded from Base — never returned in responses

class ServerCreate(ServerBase):
    password: Optional[str] = None

class ServerUpdate(BaseModel):
    name: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    status: Optional[str] = None
    description: Optional[str] = None

class ServerResponse(ServerBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


# ─── PIPELINE TYPE ─────────────────────────────────────────────────────────
class PipelineTypeBase(BaseModel):
    name: str
    description: Optional[str] = None

class PipelineTypeCreate(PipelineTypeBase):
    pass

class PipelineTypeUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None

class PipelineTypeResponse(PipelineTypeBase):
    id: int
    created_at: datetime
    model_config = {"from_attributes": True}


# ─── CAMERA ────────────────────────────────────────────────────────────────
class CameraBase(BaseModel):
    camera_id: str
    camera_name: str
    site_id: Optional[int] = None
    zone_id: Optional[int] = None
    server_id: Optional[int] = None
    pipeline_type_id: Optional[int] = None
    stream_type: Optional[str] = None
    path_url: Optional[str] = None
    zones_json: Optional[str] = None  # JSON array of zone IDs e.g. "[1,2,3]"

class CameraCreate(CameraBase):
    pass

class CameraUpdate(BaseModel):
    camera_name: Optional[str] = None
    site_id: Optional[int] = None
    zone_id: Optional[int] = None
    server_id: Optional[int] = None
    pipeline_type_id: Optional[int] = None
    stream_type: Optional[str] = None
    path_url: Optional[str] = None
    zones_json: Optional[str] = None
    is_active: Optional[bool] = None

class CameraResponse(CameraBase):
    id: int
    is_active: bool
    created_at: datetime
    site_name: Optional[str] = None
    zone_name: Optional[str] = None
    model_config = {"from_attributes": True}


# ─── CAMERA ZONE ───────────────────────────────────────────────────────────
class CameraZoneBase(BaseModel):
    camera_id: int
    name: str
    coordinates: Optional[str] = None

class CameraZoneCreate(CameraZoneBase):
    pass

class CameraZoneUpdate(BaseModel):
    name: Optional[str] = None
    coordinates: Optional[str] = None

class CameraZoneResponse(CameraZoneBase):
    id: int
    created_at: datetime
    camera_name: Optional[str] = None
    model_config = {"from_attributes": True}


# ─── ALARM ─────────────────────────────────────────────────────────────────
class AlarmBase(BaseModel):
    camera_id: Optional[int] = None
    alarm_type: str
    severity: str
    status: Optional[str] = "pending"
    description: Optional[str] = None
    snapshot_url: Optional[str] = None

class AlarmCreate(AlarmBase):
    pass

class AlarmUpdate(BaseModel):
    status: Optional[str] = None
    description: Optional[str] = None

class AlarmResponse(AlarmBase):
    id: int
    timestamp: datetime
    camera_name: Optional[str] = None
    site_name: Optional[str] = None
    model_config = {"from_attributes": True}


# ─── DASHBOARD STATS ───────────────────────────────────────────────────────
class DashboardStats(BaseModel):
    total_cameras: int
    total_sites: int
    total_alarms: int
    critical_alarms: int
    high_alarms: int
    medium_alarms: int
    pending_alarms: int
    alarms_by_type: dict
    alarms_by_camera: List[dict]
    alarms_over_time: List[dict]
    severity_distribution: dict
    total_violations: int = 0
    violations_by_rule: dict = {}
    violations_by_camera: List[dict] = []
    violations_over_time: List[dict] = []


# ─── PIPELINE ASSIGNMENT ───────────────────────────────────────────────────
class PipelineAssignmentBase(BaseModel):
    zone_id: Optional[int] = None
    camera_zone_id: Optional[int] = None
    pipeline_type_id: int
    server_id: Optional[int] = None
    config: Optional[str] = None

class PipelineAssignmentCreate(PipelineAssignmentBase):
    pass

class PipelineAssignmentUpdate(BaseModel):
    pipeline_type_id: Optional[int] = None
    server_id: Optional[int] = None
    camera_zone_id: Optional[int] = None
    config: Optional[str] = None
    status: Optional[str] = None

class PipelineAssignmentResponse(PipelineAssignmentBase):
    id: int
    camera_zone_id: Optional[int] = None
    status: Optional[str] = "stopped"
    created_at: datetime
    model_config = {"from_attributes": True}


# ─── CALIBRATION ───────────────────────────────────────────────────────────
class CalibrationBase(BaseModel):
    camera_id: int
    points: str
    param_x: Optional[int] = None
    param_y: Optional[int] = None
    version: Optional[int] = 1
    is_active: Optional[bool] = True
    error_metrics: Optional[str] = None

class CalibrationCreate(CalibrationBase):
    pass

class CalibrationUpdate(BaseModel):
    points: Optional[str] = None
    param_x: Optional[int] = None
    param_y: Optional[int] = None
    is_active: Optional[bool] = None
    error_metrics: Optional[str] = None

class CalibrationResponse(CalibrationBase):
    id: int
    user_id: Optional[int] = None
    created_at: datetime
    model_config = {"from_attributes": True}


# ─── RULE ──────────────────────────────────────────────────────────────────
class RuleBase(BaseModel):
    name: str
    pipeline_type_id: int
    severity: str
    is_active: Optional[bool] = True
    definition_json: Optional[str] = None  # JSON: {conditions, cooldown_seconds, zone_ids}

class RuleCreate(RuleBase):
    pass

class RuleUpdate(BaseModel):
    name: Optional[str] = None
    pipeline_type_id: Optional[int] = None
    severity: Optional[str] = None
    is_active: Optional[bool] = None
    definition_json: Optional[str] = None

class RuleResponse(RuleBase):
    id: int
    created_at: datetime
    pipeline_type_name: Optional[str] = None
    model_config = {"from_attributes": True}
