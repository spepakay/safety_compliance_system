"""
Event Models for Warehouse Safety, Compliance, and Security System

Based on industry standards:
- CloudEvents 1.0 (base envelope)
- OCSF (security events)
- OSHA/ISO 45001 (safety)
- NFPA 72 (fire safety)
- AEMP 2.0 / ISO 15143-3 (equipment/fleet)
- Smart Data Models (environmental)
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from uuid import uuid4


def utc_now() -> datetime:
    """Return current UTC time as timezone-aware datetime."""
    return datetime.now(timezone.utc)


# =============================================================================
# ENUMS
# =============================================================================

class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class EventCategory(str, Enum):
    SAFETY = "safety"
    ACCESS_CONTROL = "access_control"
    ENVIRONMENTAL = "environmental"
    FIRE = "fire"
    EQUIPMENT = "equipment"
    FLEET = "fleet"
    SECURITY = "security"


# --- Safety Enums ---
class ViolationType(str, Enum):
    NO_HELMET = "no_helmet"
    NO_SAFETY_VEST = "no_safety_vest"
    NO_GLOVES = "no_gloves"
    NO_SAFETY_GLASSES = "no_safety_glasses"
    NO_HARNESS = "no_harness"
    FORKLIFT_OVERSPEED = "forklift_overspeed"
    UNAUTHORIZED_ZONE_ENTRY = "unauthorized_zone_entry"
    IMPROPER_LIFTING = "improper_lifting"
    BLOCKED_EXIT = "blocked_exit"
    SPILL_DETECTED = "spill_detected"
    FATIGUE_DETECTED = "fatigue_detected"
    PHONE_USAGE = "phone_usage"
    SMOKING = "smoking"


class DetectionMethod(str, Enum):
    AI_VISION = "ai_vision"
    SENSOR = "sensor"
    MANUAL = "manual"
    RFID = "rfid"
    WEARABLE = "wearable"


class SubjectType(str, Enum):
    WORKER = "worker"
    VEHICLE = "vehicle"
    EQUIPMENT = "equipment"
    VISITOR = "visitor"
    CONTRACTOR = "contractor"


# --- Access Control Enums ---
class AccessEventType(str, Enum):
    ENTRY = "entry"
    EXIT = "exit"
    DENIED = "denied"
    TAILGATING = "tailgating"
    FORCED_ENTRY = "forced_entry"
    DOOR_HELD_OPEN = "door_held_open"


class CredentialType(str, Enum):
    BADGE_RFID = "badge_rfid"
    BIOMETRIC = "biometric"
    PIN = "pin"
    MOBILE = "mobile"
    FACE_RECOGNITION = "face_recognition"


class ClearanceLevel(str, Enum):
    STANDARD = "standard"
    ELEVATED = "elevated"
    ADMIN = "admin"
    RESTRICTED = "restricted"


# --- Environmental Enums ---
class SensorType(str, Enum):
    TEMPERATURE = "temperature"
    HUMIDITY = "humidity"
    AIR_QUALITY = "air_quality"
    GAS = "gas"
    NOISE = "noise"
    LIGHT = "light"
    PRESSURE = "pressure"
    MULTI = "multi"


class EnvironmentalAlertType(str, Enum):
    THRESHOLD_EXCEEDED = "threshold_exceeded"
    RAPID_CHANGE = "rapid_change"
    SENSOR_MALFUNCTION = "sensor_malfunction"
    CALIBRATION_REQUIRED = "calibration_required"


# --- Fire Safety Enums ---
class FireEventType(str, Enum):
    ALARM = "alarm"
    TROUBLE = "trouble"
    SUPERVISORY = "supervisory"
    RESTORED = "restored"
    DRILL = "drill"


class FireDeviceType(str, Enum):
    SMOKE_DETECTOR = "smoke_detector"
    HEAT_DETECTOR = "heat_detector"
    MANUAL_PULL = "manual_pull"
    SPRINKLER_FLOW = "sprinkler_flow"
    DUCT_DETECTOR = "duct_detector"
    FLAME_DETECTOR = "flame_detector"
    GAS_DETECTOR = "gas_detector"


class FirePriority(str, Enum):
    LIFE_SAFETY = "life_safety"
    PROPERTY = "property"
    SUPERVISORY = "supervisory"


# --- Equipment Enums ---
class EquipmentEventType(str, Enum):
    READING = "reading"
    ANOMALY = "anomaly"
    FAILURE = "failure"
    MAINTENANCE_DUE = "maintenance_due"
    STARTED = "started"
    STOPPED = "stopped"


class AssetType(str, Enum):
    FORKLIFT = "forklift"
    CONVEYOR = "conveyor"
    COMPRESSOR = "compressor"
    HVAC = "hvac"
    PUMP = "pump"
    MOTOR = "motor"
    CRANE = "crane"
    AGV = "agv"


class MaintenanceAction(str, Enum):
    SCHEDULE_INSPECTION = "schedule_inspection"
    IMMEDIATE_SHUTDOWN = "immediate_shutdown"
    REPLACE_PART = "replace_part"
    LUBRICATION = "lubrication"
    CALIBRATION = "calibration"
    NO_ACTION = "no_action"


# --- Fleet Enums ---
class VehicleEventType(str, Enum):
    LOCATION = "location"
    TRIP_START = "trip_start"
    TRIP_END = "trip_end"
    ALERT = "alert"
    IDLE = "idle"
    GEOFENCE_ENTER = "geofence_enter"
    GEOFENCE_EXIT = "geofence_exit"


class VehicleType(str, Enum):
    FORKLIFT = "forklift"
    TRUCK = "truck"
    AGV = "agv"
    PALLET_JACK = "pallet_jack"
    REACH_TRUCK = "reach_truck"
    ORDER_PICKER = "order_picker"


class EngineState(str, Enum):
    RUNNING = "running"
    IDLE = "idle"
    OFF = "off"


# --- Security Enums ---
class SecurityEventType(str, Enum):
    AUTHENTICATION = "authentication"
    NETWORK = "network"
    INTRUSION = "intrusion"
    MALWARE = "malware"
    DATA_ACCESS = "data_access"
    POLICY_VIOLATION = "policy_violation"


class SecurityStatus(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


# =============================================================================
# SHARED MODELS
# =============================================================================

class Coordinates(BaseModel):
    """GPS coordinates"""
    lat: float = Field(..., ge=-90, le=90, description="Latitude")
    lon: float = Field(..., ge=-180, le=180, description="Longitude")
    altitude: Optional[float] = Field(None, description="Altitude in meters")


class Location(BaseModel):
    """Physical location information"""
    zone_id: str = Field(..., description="Zone identifier")
    coordinates: Optional[Coordinates] = None
    floor: Optional[int] = Field(None, description="Floor number")
    area_type: Optional[str] = Field(None, description="Type of area")
    building: Optional[str] = Field(None, description="Building identifier")


class Reading(BaseModel):
    """Generic sensor reading with value and unit"""
    value: float
    unit: str
    min_threshold: Optional[float] = None
    max_threshold: Optional[float] = None


class Evidence(BaseModel):
    """Evidence attachments for events"""
    image_url: Optional[str] = None
    video_clip_url: Optional[str] = None
    thumbnail_url: Optional[str] = None
    audio_url: Optional[str] = None
    duration_seconds: Optional[float] = None


class Detection(BaseModel):
    """Detection metadata"""
    method: DetectionMethod
    confidence: float = Field(..., ge=0, le=1, description="Confidence score 0-1")
    model_version: Optional[str] = None
    processing_time_ms: Optional[int] = None


# =============================================================================
# CLOUDEVENTS BASE ENVELOPE
# =============================================================================

class CloudEventEnvelope(BaseModel):
    """
    CloudEvents 1.0 compliant base envelope.
    https://cloudevents.io/
    """
    specversion: str = Field(default="1.0", description="CloudEvents spec version")
    id: str = Field(default_factory=lambda: f"evt-{uuid4().hex[:12]}", description="Unique event ID")
    source: str = Field(..., description="Event source URI")
    type: str = Field(..., description="Event type")
    time: datetime = Field(default_factory=utc_now, description="Event timestamp")
    datacontenttype: str = Field(default="application/json")
    subject: Optional[str] = Field(None, description="Event subject")
    data: Optional[Dict[str, Any]] = Field(None, description="Event payload")


# =============================================================================
# SAFETY EVENTS
# =============================================================================

class SafetySubject(BaseModel):
    """Subject of a safety violation"""
    type: SubjectType
    id: str
    name: Optional[str] = None
    department: Optional[str] = None
    supervisor_id: Optional[str] = None


class SafetyResponse(BaseModel):
    """Response actions for safety events"""
    auto_alert_sent: bool = False
    notified_parties: List[str] = Field(default_factory=list)
    escalated: bool = False
    work_stopped: bool = False


class SafetyViolationEvent(BaseModel):
    """
    Safety violation event - PPE, behavior, hazard detection.
    Standards: OSHA, ISO 45001
    """
    event_id: str = Field(default_factory=lambda: f"saf-{uuid4().hex[:8]}")
    type: str = Field(default="safety.violation")
    category: EventCategory = Field(default=EventCategory.SAFETY)
    violation_type: ViolationType
    severity: Severity
    timestamp: datetime = Field(default_factory=utc_now)
    location: Location
    subject: SafetySubject
    detection: Detection
    evidence: Optional[Evidence] = None
    response: SafetyResponse = Field(default_factory=SafetyResponse)
    description: Optional[str] = None
    osha_recordable: bool = False
    near_miss: bool = False

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# ACCESS CONTROL EVENTS
# =============================================================================

class Credential(BaseModel):
    """Access credential information"""
    type: CredentialType
    card_format: Optional[str] = Field(None, description="e.g., wiegand_26, osdp")
    facility_code: Optional[str] = None
    card_number: Optional[str] = None


class AccessUser(BaseModel):
    """User attempting access"""
    employee_id: str
    name: Optional[str] = None
    clearance_level: ClearanceLevel = ClearanceLevel.STANDARD
    department: Optional[str] = None
    company: Optional[str] = None  # For contractors/visitors


class AccessPoint(BaseModel):
    """Access point (door, gate, turnstile)"""
    reader_id: str
    door_id: str
    zone: str
    direction: str = Field(..., description="entry or exit")
    door_name: Optional[str] = None


class AccessResult(BaseModel):
    """Result of access attempt"""
    granted: bool
    denial_reason: Optional[str] = None
    tailgating_detected: bool = False
    duress_code_used: bool = False


class AccessControlEvent(BaseModel):
    """
    Access control event - entry, exit, denied access.
    Standards: OSDP, IEC 60839-11-5
    """
    event_id: str = Field(default_factory=lambda: f"acc-{uuid4().hex[:8]}")
    type: AccessEventType
    category: EventCategory = Field(default=EventCategory.ACCESS_CONTROL)
    timestamp: datetime = Field(default_factory=utc_now)
    credential: Credential
    user: AccessUser
    access_point: AccessPoint
    result: AccessResult
    photo_captured: bool = False
    photo_url: Optional[str] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# ENVIRONMENTAL EVENTS
# =============================================================================

class Sensor(BaseModel):
    """Environmental sensor information"""
    id: str
    type: SensorType
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    calibration_date: Optional[datetime] = None
    firmware_version: Optional[str] = None


class EnvironmentalReadings(BaseModel):
    """Environmental sensor readings"""
    temperature: Optional[Reading] = None
    humidity: Optional[Reading] = None
    co2_level: Optional[Reading] = None
    co_level: Optional[Reading] = None
    pm25: Optional[Reading] = None
    pm10: Optional[Reading] = None
    voc: Optional[Reading] = None
    noise_level: Optional[Reading] = None
    light_level: Optional[Reading] = None
    pressure: Optional[Reading] = None


class ThresholdViolation(BaseModel):
    """Threshold violation details"""
    violated: bool
    parameter: str
    limit: float
    actual: float
    direction: str = Field(..., description="above or below")


class EnvironmentalEvent(BaseModel):
    """
    Environmental monitoring event.
    Standards: Smart Data Models, ISO 14001
    """
    event_id: str = Field(default_factory=lambda: f"env-{uuid4().hex[:8]}")
    type: str = Field(default="environment.reading")
    alert_type: Optional[EnvironmentalAlertType] = None
    category: EventCategory = Field(default=EventCategory.ENVIRONMENTAL)
    timestamp: datetime = Field(default_factory=utc_now)
    sensor: Sensor
    location: Location
    readings: EnvironmentalReadings
    threshold_violation: Optional[ThresholdViolation] = None
    battery_level: Optional[float] = Field(None, ge=0, le=1)
    signal_strength: Optional[int] = Field(None, description="RSSI in dBm")

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# FIRE SAFETY EVENTS
# =============================================================================

class FireDevice(BaseModel):
    """Fire detection device"""
    id: str
    type: FireDeviceType
    address: str = Field(..., description="Loop/device address")
    zone: str
    description: Optional[str] = None
    last_inspection: Optional[datetime] = None


class AlarmState(BaseModel):
    """Current alarm state"""
    active: bool
    acknowledged: bool = False
    silenced: bool = False
    reset: bool = False


class FireDetectionData(BaseModel):
    """Detection sensor data"""
    smoke_density: Optional[float] = None
    heat_rate_of_rise: bool = False
    fixed_temp_exceeded: bool = False
    current_temp: Optional[float] = None
    gas_concentration: Optional[float] = None


class FireResponseActions(BaseModel):
    """Automated fire response actions"""
    notification_appliances_activated: bool = False
    hvac_shutdown: bool = False
    door_release: bool = False
    elevator_recall: bool = False
    suppression_activated: bool = False
    fire_dept_notified: bool = False


class FireSafetyEvent(BaseModel):
    """
    Fire and life safety event.
    Standards: NFPA 72
    """
    event_id: str = Field(default_factory=lambda: f"fire-{uuid4().hex[:8]}")
    type: FireEventType
    priority: FirePriority
    category: EventCategory = Field(default=EventCategory.FIRE)
    timestamp: datetime = Field(default_factory=utc_now)
    device: FireDevice
    location: Location
    alarm_state: AlarmState
    detection_data: Optional[FireDetectionData] = None
    response_actions: FireResponseActions = Field(default_factory=FireResponseActions)
    verification_required: bool = False
    false_alarm: Optional[bool] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# EQUIPMENT / PREDICTIVE MAINTENANCE EVENTS
# =============================================================================

class Asset(BaseModel):
    """Equipment asset information"""
    id: str
    type: AssetType
    name: Optional[str] = None
    manufacturer: Optional[str] = None
    model: Optional[str] = None
    serial_number: Optional[str] = None
    install_date: Optional[datetime] = None
    last_maintenance: Optional[datetime] = None


class VibrationReading(BaseModel):
    """3-axis vibration data"""
    x: float
    y: float
    z: float
    unit: str = "mm/s"
    rms: Optional[float] = None


class EquipmentTelemetry(BaseModel):
    """Equipment sensor telemetry"""
    vibration: Optional[VibrationReading] = None
    temperature: Optional[Reading] = None
    runtime_hours: Optional[float] = None
    fuel_level: Optional[float] = Field(None, ge=0, le=1)
    battery_voltage: Optional[float] = None
    motor_current: Optional[float] = None
    oil_pressure: Optional[Reading] = None
    load_percentage: Optional[float] = Field(None, ge=0, le=100)


class MaintenancePrediction(BaseModel):
    """Predictive maintenance data"""
    health_score: float = Field(..., ge=0, le=1)
    predicted_failure: Optional[str] = None
    confidence: float = Field(..., ge=0, le=1)
    estimated_rul_hours: Optional[float] = Field(None, description="Remaining Useful Life")
    recommended_action: MaintenanceAction = MaintenanceAction.NO_ACTION
    failure_probability: Optional[float] = Field(None, ge=0, le=1)


class EquipmentEvent(BaseModel):
    """
    Equipment monitoring and predictive maintenance event.
    Standards: ISO 15143-3, ISO 55000
    """
    event_id: str = Field(default_factory=lambda: f"equip-{uuid4().hex[:8]}")
    type: EquipmentEventType
    severity: Optional[Severity] = None
    category: EventCategory = Field(default=EventCategory.EQUIPMENT)
    timestamp: datetime = Field(default_factory=utc_now)
    asset: Asset
    location: Location
    telemetry: EquipmentTelemetry
    maintenance: Optional[MaintenancePrediction] = None
    fault_codes: List[str] = Field(default_factory=list)
    operator_id: Optional[str] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# FLEET / VEHICLE TELEMATICS EVENTS
# =============================================================================

class Vehicle(BaseModel):
    """Vehicle information"""
    id: str
    type: VehicleType
    license_plate: Optional[str] = None
    vin: Optional[str] = None
    driver_id: Optional[str] = None
    driver_name: Optional[str] = None


class GPSData(BaseModel):
    """GPS telemetry data"""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    altitude: Optional[float] = None
    speed: float = Field(..., ge=0, description="Speed in km/h")
    heading: Optional[float] = Field(None, ge=0, lt=360, description="Heading in degrees")
    accuracy: Optional[float] = Field(None, description="GPS accuracy in meters")
    satellites: Optional[int] = None


class EngineData(BaseModel):
    """Engine telemetry"""
    state: EngineState
    rpm: Optional[int] = None
    fuel_consumption_rate: Optional[float] = None
    odometer: Optional[float] = None
    engine_hours: Optional[float] = None
    coolant_temp: Optional[float] = None


class VehicleAlerts(BaseModel):
    """Vehicle driving alerts"""
    overspeed: bool = False
    harsh_braking: bool = False
    harsh_acceleration: bool = False
    sharp_turn: bool = False
    geofence_violation: bool = False
    impact_detected: bool = False
    seatbelt_unfastened: bool = False
    fatigue_warning: bool = False


class TripData(BaseModel):
    """Trip information"""
    id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    distance_km: Optional[float] = None
    start_location: Optional[str] = None
    end_location: Optional[str] = None


class FleetEvent(BaseModel):
    """
    Fleet/vehicle telematics event.
    Standards: AEMP 2.0, ISO 15143-3
    """
    event_id: str = Field(default_factory=lambda: f"fleet-{uuid4().hex[:8]}")
    type: VehicleEventType
    category: EventCategory = Field(default=EventCategory.FLEET)
    timestamp: datetime = Field(default_factory=utc_now)
    vehicle: Vehicle
    gps: GPSData
    engine: Optional[EngineData] = None
    alerts: VehicleAlerts = Field(default_factory=VehicleAlerts)
    trip: Optional[TripData] = None
    geofence_id: Optional[str] = None
    geofence_name: Optional[str] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# SECURITY / CYBERSECURITY EVENTS (OCSF-INSPIRED)
# =============================================================================

class SecurityActor(BaseModel):
    """Actor performing security-relevant action"""
    user_id: Optional[str] = None
    username: Optional[str] = None
    email: Optional[str] = None
    session_id: Optional[str] = None
    ip_address: Optional[str] = None
    mac_address: Optional[str] = None
    device_name: Optional[str] = None
    user_agent: Optional[str] = None


class SecurityTarget(BaseModel):
    """Target of security event"""
    resource_type: str
    resource_name: str
    resource_id: Optional[str] = None
    ip_address: Optional[str] = None
    port: Optional[int] = None
    url: Optional[str] = None


class Observable(BaseModel):
    """Security observable"""
    type: str  # ip_address, user_name, file_hash, domain, etc.
    value: str
    reputation: Optional[str] = None


class MitreAttack(BaseModel):
    """MITRE ATT&CK mapping"""
    tactic: Optional[str] = None
    technique_id: Optional[str] = None
    technique_name: Optional[str] = None
    subtechnique_id: Optional[str] = None


class SecurityEvent(BaseModel):
    """
    Security/cybersecurity event.
    Standards: OCSF, CEF, ECS
    """
    event_id: str = Field(default_factory=lambda: f"sec-{uuid4().hex[:8]}")
    type: SecurityEventType
    severity: Severity
    category: EventCategory = Field(default=EventCategory.SECURITY)
    category_uid: Optional[int] = Field(None, description="OCSF category UID")
    class_uid: Optional[int] = Field(None, description="OCSF class UID")
    timestamp: datetime = Field(default_factory=utc_now)
    actor: SecurityActor
    target: SecurityTarget
    activity_name: str
    activity_id: Optional[int] = None
    status: SecurityStatus
    status_detail: Optional[str] = None
    observables: List[Observable] = Field(default_factory=list)
    mitre_attack: Optional[MitreAttack] = None
    raw_data: Optional[str] = None
    risk_score: Optional[int] = Field(None, ge=0, le=100)

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}


# =============================================================================
# UNIFIED EVENT WRAPPER
# =============================================================================

class UnifiedEvent(BaseModel):
    """
    Unified event wrapper that can contain any event type.
    Uses CloudEvents envelope with typed payload.
    """
    # CloudEvents envelope fields
    specversion: str = Field(default="1.0")
    id: str = Field(default_factory=lambda: f"evt-{uuid4().hex[:12]}")
    source: str
    type: str
    time: datetime = Field(default_factory=utc_now)
    datacontenttype: str = Field(default="application/json")
    subject: Optional[str] = None

    # Event category for routing
    category: EventCategory

    # Severity for filtering/alerting
    severity: Severity = Severity.INFO

    # The actual event payload (one of the event types)
    data: Dict[str, Any]

    # Correlation for related events
    correlation_id: Optional[str] = None
    causation_id: Optional[str] = None

    # Processing metadata
    schema_version: str = Field(default="1.0.0")

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat() + "Z"}
