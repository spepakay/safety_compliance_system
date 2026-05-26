from datetime import datetime
from typing import Optional
from sqlalchemy import (
    Column, Integer, String, ForeignKey, DateTime, Boolean, Text, Float
)
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="viewer")  # admin, operator, viewer
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class Site(Base):
    __tablename__ = "sites"

    id = Column(Integer, primary_key=True, index=True)
    site_name = Column(String(200), unique=True, nullable=False)
    address = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    zones = relationship("Zone", back_populates="site", cascade="all, delete-orphan")
    cameras = relationship("Camera", back_populates="site")


class Zone(Base):
    """Zonal - sub-area within a Site."""
    __tablename__ = "zones"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id", ondelete="CASCADE"), nullable=False)
    description = Column(Text, nullable=True)
    coordinates = Column(Text, nullable=True)  # JSON string of points
    zone_type = Column(String(100), nullable=True)          # loading | restricted | hazardous | general
    ppe_required = Column(Text, nullable=True)              # JSON array e.g. ["Hardhat","Safety Vest"]
    vehicles_allowed = Column(Text, nullable=True)          # JSON array e.g. ["forklift","pallet_jack"]
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    site = relationship("Site", back_populates="zones")
    cameras = relationship("Camera", back_populates="zone")
    pipeline_assignments = relationship("PipelineAssignment", back_populates="zone", cascade="all, delete-orphan")


class Server(Base):
    __tablename__ = "servers"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    username = Column(String(200), nullable=True)
    password = Column(Text, nullable=True)  # SSH/API credential, not returned in responses
    host = Column(String(255), nullable=False)
    port = Column(Integer, default=8080)
    status = Column(String(50), default="active")  # active, inactive, maintenance
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    cameras = relationship("Camera", back_populates="server")


class PipelineType(Base):
    __tablename__ = "pipeline_types"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), unique=True, nullable=False)
    description = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    cameras = relationship("Camera", back_populates="pipeline_type")


class Camera(Base):
    __tablename__ = "cameras"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(String(50), unique=True, index=True, nullable=False)  # e.g. C-101
    camera_name = Column(String(200), nullable=False)
    site_id = Column(Integer, ForeignKey("sites.id"), nullable=True)
    zone_id = Column(Integer, ForeignKey("zones.id"), nullable=True)
    server_id = Column(Integer, ForeignKey("servers.id"), nullable=True)
    pipeline_type_id = Column(Integer, ForeignKey("pipeline_types.id"), nullable=True)
    stream_type = Column(String(50), nullable=True)  # Local File, rtsp, http, Directory
    path_url = Column(Text, nullable=True)
    zones_json = Column(Text, nullable=True)  # JSON array of zone IDs, e.g. [1, 2, 3]
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    site = relationship("Site", back_populates="cameras")
    zone = relationship("Zone", back_populates="cameras")
    server = relationship("Server", back_populates="cameras")
    pipeline_type = relationship("PipelineType", back_populates="cameras")
    alarms = relationship("Alarm", back_populates="camera")
    camera_zones = relationship("CameraZone", back_populates="camera", cascade="all, delete-orphan")


class CameraZone(Base):
    """A drawn polygon zone belonging to a specific camera."""
    __tablename__ = "camera_zones"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(200), nullable=False)
    coordinates = Column(Text, nullable=True)  # JSON: [{x,y},...] normalized 0-1
    created_at = Column(DateTime, default=datetime.utcnow)

    camera = relationship("Camera", back_populates="camera_zones")
    pipeline_assignments = relationship("PipelineAssignment", back_populates="camera_zone", cascade="all, delete-orphan")


class Alarm(Base):
    __tablename__ = "alarms"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id"), nullable=True)
    alarm_type = Column(String(100), nullable=False)  # Fire, Intrusion, PPE Violation, Smoke
    severity = Column(String(50), nullable=False)     # Critical, High, Medium, Pending
    status = Column(String(50), default="pending")    # pending, acknowledged, resolved
    description = Column(Text, nullable=True)
    snapshot_url = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    # Relationships
    camera = relationship("Camera", back_populates="alarms")


class EdgeEvent(Base):
    """Events received from edge nodes via POST /api/events."""
    __tablename__ = "edge_events"

    id          = Column(Integer, primary_key=True, index=True)
    event_id    = Column(String(200), unique=True, index=True, nullable=False)
    camera_id   = Column(String(100), index=True, nullable=False)
    rule_id     = Column(String(100), index=True, nullable=True)
    rule_name   = Column(String(200), nullable=True)
    severity    = Column(String(50), nullable=True)
    alarm_type  = Column(String(50), nullable=True)   # periodic / pre_event / post_event
    timestamp   = Column(Float, nullable=True, index=True)
    payload_json = Column(Text, nullable=True)         # full JSON payload from edge
    received_at = Column(DateTime, default=datetime.utcnow, index=True)


class PipelineAssignment(Base):
    __tablename__ = "pipeline_assignments"

    id = Column(Integer, primary_key=True, index=True)
    zone_id = Column(Integer, ForeignKey("zones.id", ondelete="CASCADE"), nullable=True)
    camera_zone_id = Column(Integer, ForeignKey("camera_zones.id", ondelete="CASCADE"), nullable=True)
    pipeline_type_id = Column(Integer, ForeignKey("pipeline_types.id"), nullable=False)
    server_id = Column(Integer, ForeignKey("servers.id"), nullable=True)
    config = Column(Text, nullable=True)  # JSON string for parameters
    status = Column(String(50), default="stopped")  # running, stopped
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    zone = relationship("Zone", back_populates="pipeline_assignments")
    camera_zone = relationship("CameraZone", back_populates="pipeline_assignments")
    pipeline_type = relationship("PipelineType")
    server = relationship("Server")
    pipeline_config = relationship("PipelineConfig", back_populates="assignment", uselist=False, cascade="all, delete-orphan")


class PipelineConfig(Base):
    __tablename__ = "pipeline_configs"

    id = Column(Integer, primary_key=True, index=True)
    assignment_id = Column(Integer, ForeignKey("pipeline_assignments.id", ondelete="CASCADE"), unique=True, nullable=False)
    settings_json = Column(Text, nullable=True)  # JSON of user-editable settings
    updated_at = Column(DateTime, default=datetime.utcnow)

    assignment = relationship("PipelineAssignment", back_populates="pipeline_config")


class Calibration(Base):
    __tablename__ = "calibrations"

    id = Column(Integer, primary_key=True, index=True)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    points = Column(Text, nullable=False)  # JSON string of 4 points
    param_x = Column(Integer, nullable=True)
    param_y = Column(Integer, nullable=True)
    version = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    error_metrics = Column(Text, nullable=True)  # JSON string
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    camera = relationship("Camera")
    user = relationship("User")


class Rule(Base):
    __tablename__ = "rules"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    camera_id = Column(Integer, ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    pipeline_type_id = Column(Integer, ForeignKey("pipeline_types.id"), nullable=False)
    severity = Column(String(50), nullable=False)  # Critical, High, Medium, Pending
    is_active = Column(Boolean, default=True)
    definition_json = Column(Text, nullable=True)  # JSON: {conditions, cooldown_seconds, zone_ids}
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    pipeline_type = relationship("PipelineType")
