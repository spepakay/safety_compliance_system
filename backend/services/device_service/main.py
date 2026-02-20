"""
Device Service
FastAPI backend for device registration and management
"""
import logging
from datetime import datetime
from typing import Optional, List, Dict
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from enum import Enum

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Safety Compliance Device Service",
    description="Edge device registration and management",
    version="1.0.0"
)


class DeviceStatus(str, Enum):
    ONLINE = 'online'
    OFFLINE = 'offline'
    DEGRADED = 'degraded'
    MAINTENANCE = 'maintenance'


class DeviceType(str, Enum):
    EDGE_NODE = 'edge_node'
    CAMERA = 'camera'
    GATEWAY = 'gateway'


class DeviceRegister(BaseModel):
    """Device registration request"""
    device_id: str
    device_type: DeviceType
    name: str = ''
    site_id: Optional[str] = None
    capabilities: Dict = {}
    metadata: Dict = {}


class DeviceResponse(BaseModel):
    """Device response"""
    id: str
    device_id: str
    device_type: DeviceType
    name: str
    site_id: Optional[str]
    status: DeviceStatus = DeviceStatus.OFFLINE
    capabilities: Dict = {}
    metadata: Dict = {}
    last_heartbeat: Optional[float] = None
    config_version: str = "1.0.0"
    registered_at: float
    updated_at: float


class HeartbeatRequest(BaseModel):
    """Heartbeat request"""
    status: DeviceStatus = DeviceStatus.ONLINE
    metrics: Dict = {}


class HeartbeatResponse(BaseModel):
    """Heartbeat response"""
    acknowledged: bool = True
    config_update_available: bool = False
    commands: List[Dict] = []


class CameraInfo(BaseModel):
    """Camera information"""
    camera_id: str
    rtsp_url: str
    name: str = ''
    location: str = ''
    enabled: bool = True
    ppe_required: List[str] = []
    zones: List[str] = []


class DeviceConfig(BaseModel):
    """Device configuration response"""
    device_id: str
    config_version: str
    cameras: List[CameraInfo] = []
    zones: List[Dict] = []
    rules: List[Dict] = []
    schedules: List[Dict] = []
    settings: Dict = {}


# In-memory storage (replace with MongoDB in production)
_devices_db = {}
_configs_db = {}


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "device_service"}


@app.post("/api/devices/register", response_model=DeviceResponse)
async def register_device(device: DeviceRegister):
    """
    Register a new edge device

    Args:
        device: Device registration request

    Returns:
        Registered device
    """
    now = datetime.utcnow().timestamp()

    # Check if device already exists
    if device.device_id in _devices_db:
        # Update existing device
        existing = _devices_db[device.device_id]
        existing["name"] = device.name
        existing["site_id"] = device.site_id
        existing["capabilities"] = device.capabilities
        existing["metadata"] = device.metadata
        existing["updated_at"] = now
        existing["status"] = DeviceStatus.ONLINE

        logger.info(f"Device re-registered: {device.device_id}")
        return DeviceResponse(**existing)

    device_data = {
        "id": device.device_id,
        "device_id": device.device_id,
        "device_type": device.device_type,
        "name": device.name,
        "site_id": device.site_id,
        "status": DeviceStatus.ONLINE,
        "capabilities": device.capabilities,
        "metadata": device.metadata,
        "last_heartbeat": now,
        "config_version": "1.0.0",
        "registered_at": now,
        "updated_at": now
    }

    _devices_db[device.device_id] = device_data

    logger.info(f"Device registered: {device.device_id}")

    return DeviceResponse(**device_data)


@app.post("/api/devices/{device_id}/heartbeat", response_model=HeartbeatResponse)
async def device_heartbeat(device_id: str, heartbeat: HeartbeatRequest):
    """
    Device heartbeat

    Args:
        device_id: Device identifier
        heartbeat: Heartbeat request with status and metrics

    Returns:
        Heartbeat response with commands
    """
    device = _devices_db.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    now = datetime.utcnow().timestamp()

    device["status"] = heartbeat.status
    device["last_heartbeat"] = now
    device["updated_at"] = now

    if heartbeat.metrics:
        device["metadata"]["last_metrics"] = heartbeat.metrics

    # Check if config update is available
    config_update = False
    config = _configs_db.get(device_id)
    if config:
        config_update = config.get("version", "1.0.0") != device.get("config_version", "1.0.0")

    return HeartbeatResponse(
        acknowledged=True,
        config_update_available=config_update,
        commands=[]  # Commands could be queued for the device
    )


@app.get("/api/devices/{device_id}/config", response_model=DeviceConfig)
async def get_device_config(device_id: str):
    """
    Get device configuration

    Args:
        device_id: Device identifier

    Returns:
        Device configuration
    """
    device = _devices_db.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    # Get or create config
    config = _configs_db.get(device_id, {
        "device_id": device_id,
        "config_version": "1.0.0",
        "cameras": [],
        "zones": [],
        "rules": [],
        "schedules": [],
        "settings": {
            "detection_confidence": 0.7,
            "enable_smoke_fire": True,
            "enable_ppe_detection": True,
            "enable_vehicle_detection": True,
            "frame_buffer_seconds": 30,
            "target_fps": 15
        }
    })

    return DeviceConfig(**config)


@app.put("/api/devices/{device_id}/config", response_model=DeviceConfig)
async def update_device_config(device_id: str, config: DeviceConfig):
    """
    Update device configuration

    Args:
        device_id: Device identifier
        config: New configuration

    Returns:
        Updated configuration
    """
    device = _devices_db.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    _configs_db[device_id] = config.model_dump()

    logger.info(f"Config updated for device {device_id}")

    return config


@app.get("/api/devices", response_model=List[DeviceResponse])
async def list_devices(
    site_id: Optional[str] = Query(None, description="Filter by site"),
    status: Optional[DeviceStatus] = Query(None, description="Filter by status"),
    device_type: Optional[DeviceType] = Query(None, description="Filter by type")
):
    """
    List all devices

    Returns:
        List of devices
    """
    devices = list(_devices_db.values())

    if site_id:
        devices = [d for d in devices if d["site_id"] == site_id]
    if status:
        devices = [d for d in devices if d["status"] == status]
    if device_type:
        devices = [d for d in devices if d["device_type"] == device_type]

    return [DeviceResponse(**d) for d in devices]


@app.get("/api/devices/{device_id}", response_model=DeviceResponse)
async def get_device(device_id: str):
    """
    Get device by ID

    Args:
        device_id: Device identifier

    Returns:
        Device details
    """
    device = _devices_db.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")

    return DeviceResponse(**device)


@app.delete("/api/devices/{device_id}")
async def delete_device(device_id: str):
    """
    Delete device

    Args:
        device_id: Device identifier

    Returns:
        Deletion confirmation
    """
    if device_id not in _devices_db:
        raise HTTPException(status_code=404, detail="Device not found")

    del _devices_db[device_id]
    if device_id in _configs_db:
        del _configs_db[device_id]

    logger.info(f"Device deleted: {device_id}")

    return {"message": f"Device {device_id} deleted"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
