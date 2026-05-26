"""
Vision Analytics Event Models

Specialized models for AI/ML computer vision analytics including:
- Human action recognition
- Behavior analysis
- PPE compliance detection
- Pose estimation
- Object detection & tracking
- Zone monitoring
- Anomaly detection

Designed for YOLO, OpenPose, MediaPipe, and similar vision systems.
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
# ENUMS - VISION ANALYTICS
# =============================================================================

class Severity(str, Enum):
    """Event severity levels."""
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class AnalyticsType(str, Enum):
    """Type of vision analytics."""
    ACTION_RECOGNITION = "action_recognition"
    BEHAVIOR_ANALYSIS = "behavior_analysis"
    PPE_COMPLIANCE = "ppe_compliance"
    POSE_ESTIMATION = "pose_estimation"
    OBJECT_DETECTION = "object_detection"
    ZONE_MONITORING = "zone_monitoring"
    CROWD_ANALYSIS = "crowd_analysis"
    ANOMALY_DETECTION = "anomaly_detection"
    FACE_ANALYSIS = "face_analysis"
    VEHICLE_DETECTION = "vehicle_detection"


# --- Human Actions ---
class HumanAction(str, Enum):
    """Detected human actions/activities."""
    # Locomotion
    STANDING = "standing"
    WALKING = "walking"
    RUNNING = "running"
    JUMPING = "jumping"
    CLIMBING = "climbing"
    CRAWLING = "crawling"

    # Work Activities
    LIFTING = "lifting"
    CARRYING = "carrying"
    PUSHING = "pushing"
    PULLING = "pulling"
    REACHING = "reaching"
    BENDING = "bending"
    KNEELING = "kneeling"
    SQUATTING = "squatting"
    OPERATING_MACHINE = "operating_machine"
    TYPING = "typing"
    WRITING = "writing"

    # Hand Actions
    GRABBING = "grabbing"
    HOLDING = "holding"
    THROWING = "throwing"
    POINTING = "pointing"
    WAVING = "waving"

    # Rest/Idle
    SITTING = "sitting"
    LYING_DOWN = "lying_down"
    RESTING = "resting"
    SLEEPING = "sleeping"

    # Communication
    TALKING = "talking"
    PHONE_CALL = "phone_call"
    GESTURING = "gesturing"

    # Safety Incidents
    FALLING = "falling"
    SLIPPING = "slipping"
    TRIPPING = "tripping"
    COLLAPSING = "collapsing"

    # Other
    EATING = "eating"
    DRINKING = "drinking"
    SMOKING = "smoking"
    UNKNOWN = "unknown"


class HumanBehavior(str, Enum):
    """Detected human behaviors (patterns/anomalies)."""
    # Normal Behaviors
    NORMAL_ACTIVITY = "normal_activity"
    WORKING = "working"
    PATROLLING = "patrolling"
    INSPECTING = "inspecting"

    # Suspicious/Anomalous
    LOITERING = "loitering"
    WANDERING = "wandering"
    TAILGATING = "tailgating"
    TRESPASSING = "trespassing"
    UNAUTHORIZED_ACCESS = "unauthorized_access"

    # Aggressive/Dangerous
    FIGHTING = "fighting"
    AGGRESSIVE_GESTURE = "aggressive_gesture"
    THROWING_OBJECT = "throwing_object"
    VANDALISM = "vandalism"

    # Distress
    DISTRESS = "distress"
    PANIC = "panic"
    MEDICAL_EMERGENCY = "medical_emergency"
    UNCONSCIOUS = "unconscious"

    # Safety Violations
    UNSAFE_BEHAVIOR = "unsafe_behavior"
    HORSEPLAY = "horseplay"
    RUNNING_IN_RESTRICTED = "running_in_restricted"
    IMPROPER_LIFTING = "improper_lifting"

    # Work Patterns
    FATIGUE = "fatigue"
    DROWSINESS = "drowsiness"
    DISTRACTED = "distracted"
    IDLE_EXTENDED = "idle_extended"

    # Social
    CROWD_FORMING = "crowd_forming"
    CROWD_DISPERSING = "crowd_dispersing"
    QUEUE_FORMING = "queue_forming"
    GATHERING = "gathering"


class PostureType(str, Enum):
    """Body posture classifications."""
    UPRIGHT = "upright"
    SLOUCHED = "slouched"
    BENT_FORWARD = "bent_forward"
    BENT_BACKWARD = "bent_backward"
    TWISTED = "twisted"
    CROUCHED = "crouched"
    PRONE = "prone"
    SUPINE = "supine"
    LATERAL = "lateral"
    KNEELING = "kneeling"
    SITTING_UPRIGHT = "sitting_upright"
    SITTING_SLOUCHED = "sitting_slouched"


class PPEItem(str, Enum):
    """Personal Protective Equipment items."""
    HARD_HAT = "hard_hat"
    SAFETY_HELMET = "safety_helmet"
    BUMP_CAP = "bump_cap"
    SAFETY_VEST = "safety_vest"
    HIGH_VIS_JACKET = "high_vis_jacket"
    SAFETY_GLASSES = "safety_glasses"
    GOGGLES = "goggles"
    FACE_SHIELD = "face_shield"
    WELDING_MASK = "welding_mask"
    RESPIRATOR = "respirator"
    DUST_MASK = "dust_mask"
    N95_MASK = "n95_mask"
    SURGICAL_MASK = "surgical_mask"
    EAR_PLUGS = "ear_plugs"
    EAR_MUFFS = "ear_muffs"
    SAFETY_GLOVES = "safety_gloves"
    CUT_RESISTANT_GLOVES = "cut_resistant_gloves"
    CHEMICAL_GLOVES = "chemical_gloves"
    SAFETY_BOOTS = "safety_boots"
    STEEL_TOE_SHOES = "steel_toe_shoes"
    SAFETY_HARNESS = "safety_harness"
    FALL_ARREST = "fall_arrest"
    LAB_COAT = "lab_coat"
    COVERALLS = "coveralls"
    APRON = "apron"
    ARM_GUARDS = "arm_guards"
    KNEE_PADS = "knee_pads"


class PPEStatus(str, Enum):
    """PPE detection status."""
    WORN_CORRECTLY = "worn_correctly"
    WORN_INCORRECTLY = "worn_incorrectly"
    NOT_WORN = "not_worn"
    PARTIALLY_VISIBLE = "partially_visible"
    OBSTRUCTED = "obstructed"
    UNKNOWN = "unknown"


class ZoneType(str, Enum):
    """Types of monitored zones."""
    RESTRICTED = "restricted"
    HAZARDOUS = "hazardous"
    HIGH_TRAFFIC = "high_traffic"
    LOADING_AREA = "loading_area"
    MACHINE_ZONE = "machine_zone"
    FORKLIFT_PATH = "forklift_path"
    PEDESTRIAN_ONLY = "pedestrian_only"
    EMERGENCY_EXIT = "emergency_exit"
    ASSEMBLY_POINT = "assembly_point"
    NO_ENTRY = "no_entry"
    SPEED_LIMIT = "speed_limit"
    PPE_REQUIRED = "ppe_required"
    CLEAN_ROOM = "clean_room"
    COLD_STORAGE = "cold_storage"


class ZoneViolationType(str, Enum):
    """Types of zone violations."""
    UNAUTHORIZED_ENTRY = "unauthorized_entry"
    WRONG_DIRECTION = "wrong_direction"
    SPEEDING = "speeding"
    LOITERING = "loitering"
    OVERCROWDING = "overcrowding"
    BLOCKING_EXIT = "blocking_exit"
    NO_PPE = "no_ppe"
    VEHICLE_IN_PEDESTRIAN = "vehicle_in_pedestrian"
    PEDESTRIAN_IN_VEHICLE = "pedestrian_in_vehicle"
    TAILGATING = "tailgating"
    EXTENDED_STAY = "extended_stay"


class ObjectClass(str, Enum):
    """Detected object classes relevant to safety."""
    PERSON = "person"
    FORKLIFT = "forklift"
    PALLET_JACK = "pallet_jack"
    TRUCK = "truck"
    CAR = "car"
    BICYCLE = "bicycle"
    PALLET = "pallet"
    BOX = "box"
    CONTAINER = "container"
    BARREL = "barrel"
    LADDER = "ladder"
    SCAFFOLD = "scaffold"
    TOOL = "tool"
    CART = "cart"
    FIRE_EXTINGUISHER = "fire_extinguisher"
    SPILL = "spill"
    DEBRIS = "debris"
    SMOKE = "smoke"
    FIRE = "fire"
    PHONE = "phone"
    CIGARETTE = "cigarette"
    FOOD = "food"
    WEAPON = "weapon"


class FaceState(str, Enum):
    """Face/head state detection."""
    EYES_OPEN = "eyes_open"
    EYES_CLOSED = "eyes_closed"
    YAWNING = "yawning"
    HEAD_DOWN = "head_down"
    HEAD_UP = "head_up"
    LOOKING_LEFT = "looking_left"
    LOOKING_RIGHT = "looking_right"
    LOOKING_AWAY = "looking_away"
    FOCUSED = "focused"
    DISTRACTED = "distracted"


class InteractionType(str, Enum):
    """Human-object or human-human interactions."""
    PERSON_PERSON = "person_person"
    PERSON_VEHICLE = "person_vehicle"
    PERSON_MACHINE = "person_machine"
    PERSON_OBJECT = "person_object"
    VEHICLE_VEHICLE = "vehicle_vehicle"
    NEAR_MISS = "near_miss"
    COLLISION = "collision"
    HANDOFF = "handoff"
    ASSISTANCE = "assistance"
    CONFRONTATION = "confrontation"


# =============================================================================
# GEOMETRY & SPATIAL MODELS
# =============================================================================

class Point2D(BaseModel):
    """2D point in image coordinates."""
    x: float = Field(..., description="X coordinate (pixels)")
    y: float = Field(..., description="Y coordinate (pixels)")


class Point3D(BaseModel):
    """3D point in world coordinates."""
    x: float
    y: float
    z: float


class BoundingBox(BaseModel):
    """Bounding box for detected objects."""
    x: float = Field(..., description="Top-left X coordinate")
    y: float = Field(..., description="Top-left Y coordinate")
    width: float = Field(..., ge=0)
    height: float = Field(..., ge=0)
    confidence: float = Field(..., ge=0, le=1)

    @property
    def center(self) -> Point2D:
        return Point2D(x=self.x + self.width / 2, y=self.y + self.height / 2)

    @property
    def area(self) -> float:
        return self.width * self.height


class Polygon(BaseModel):
    """Polygon zone definition."""
    points: List[Point2D] = Field(..., min_length=3)
    name: Optional[str] = None


class WorldCoordinates(BaseModel):
    """Real-world location coordinates."""
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    floor: Optional[int] = None
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None
    building: Optional[str] = None


# =============================================================================
# SKELETON / POSE MODELS
# =============================================================================

class Keypoint(BaseModel):
    """Single keypoint in pose estimation."""
    name: str
    x: float
    y: float
    confidence: float = Field(..., ge=0, le=1)
    visible: bool = True


class PoseSkeleton(BaseModel):
    """
    Full body pose skeleton.
    Compatible with COCO, OpenPose, MediaPipe formats.
    """
    # Head
    nose: Optional[Keypoint] = None
    left_eye: Optional[Keypoint] = None
    right_eye: Optional[Keypoint] = None
    left_ear: Optional[Keypoint] = None
    right_ear: Optional[Keypoint] = None

    # Upper Body
    left_shoulder: Optional[Keypoint] = None
    right_shoulder: Optional[Keypoint] = None
    left_elbow: Optional[Keypoint] = None
    right_elbow: Optional[Keypoint] = None
    left_wrist: Optional[Keypoint] = None
    right_wrist: Optional[Keypoint] = None

    # Torso
    left_hip: Optional[Keypoint] = None
    right_hip: Optional[Keypoint] = None

    # Lower Body
    left_knee: Optional[Keypoint] = None
    right_knee: Optional[Keypoint] = None
    left_ankle: Optional[Keypoint] = None
    right_ankle: Optional[Keypoint] = None

    # Extended (MediaPipe)
    left_hand: Optional[Keypoint] = None
    right_hand: Optional[Keypoint] = None
    left_foot: Optional[Keypoint] = None
    right_foot: Optional[Keypoint] = None

    def get_keypoints(self) -> List[Keypoint]:
        """Return all non-null keypoints."""
        return [kp for kp in self.__dict__.values() if isinstance(kp, Keypoint)]

    def average_confidence(self) -> float:
        """Calculate average confidence of all keypoints."""
        keypoints = self.get_keypoints()
        if not keypoints:
            return 0.0
        return sum(kp.confidence for kp in keypoints) / len(keypoints)


# =============================================================================
# DETECTION MODELS
# =============================================================================

class CameraSource(BaseModel):
    """Camera/video source information."""
    camera_id: str
    camera_name: Optional[str] = None
    location: Optional[WorldCoordinates] = None
    resolution: Optional[tuple[int, int]] = Field(None, description="(width, height)")
    fps: Optional[float] = None
    stream_url: Optional[str] = None


class FrameInfo(BaseModel):
    """Video frame information."""
    frame_number: int
    timestamp: datetime
    camera: CameraSource
    processing_time_ms: Optional[float] = None


class DetectedObject(BaseModel):
    """Generic detected object."""
    object_id: str = Field(default_factory=lambda: f"obj-{uuid4().hex[:8]}")
    class_name: ObjectClass
    class_id: Optional[int] = None
    bbox: BoundingBox
    track_id: Optional[str] = Field(None, description="Tracking ID across frames")
    velocity: Optional[Point2D] = Field(None, description="Pixels per second")
    direction: Optional[float] = Field(None, ge=0, lt=360, description="Movement direction in degrees")
    attributes: Dict[str, Any] = Field(default_factory=dict)


class DetectedPerson(BaseModel):
    """Detected person with full attributes."""
    person_id: str = Field(default_factory=lambda: f"per-{uuid4().hex[:8]}")
    track_id: Optional[str] = Field(None, description="Tracking ID across frames")
    bbox: BoundingBox

    # Identity (if recognized)
    employee_id: Optional[str] = None
    name: Optional[str] = None
    department: Optional[str] = None

    # Pose & Posture
    skeleton: Optional[PoseSkeleton] = None
    posture: Optional[PostureType] = None
    posture_confidence: Optional[float] = Field(None, ge=0, le=1)

    # Current Action
    action: Optional[HumanAction] = None
    action_confidence: Optional[float] = Field(None, ge=0, le=1)
    action_duration_seconds: Optional[float] = None

    # Behavior
    behavior: Optional[HumanBehavior] = None
    behavior_confidence: Optional[float] = Field(None, ge=0, le=1)

    # Face State
    face_visible: bool = False
    face_state: Optional[FaceState] = None
    face_confidence: Optional[float] = Field(None, ge=0, le=1)

    # Movement
    velocity: Optional[Point2D] = None
    speed_mps: Optional[float] = Field(None, ge=0, description="Speed in meters/second")
    direction: Optional[float] = Field(None, ge=0, lt=360)

    # Zone Information
    current_zone: Optional[str] = None
    zone_entry_time: Optional[datetime] = None

    # Additional attributes
    attributes: Dict[str, Any] = Field(default_factory=dict)


class PPEDetection(BaseModel):
    """PPE item detection for a person."""
    item: PPEItem
    status: PPEStatus
    confidence: float = Field(..., ge=0, le=1)
    bbox: Optional[BoundingBox] = None
    required: bool = True
    compliant: bool = Field(default=False)


class PersonPPECompliance(BaseModel):
    """Full PPE compliance status for a person."""
    person_id: str
    person_bbox: BoundingBox
    track_id: Optional[str] = None
    employee_id: Optional[str] = None

    # Required PPE for current zone
    required_ppe: List[PPEItem] = Field(default_factory=list)

    # Detection results
    detections: List[PPEDetection] = Field(default_factory=list)

    # Overall compliance
    is_compliant: bool = False
    missing_items: List[PPEItem] = Field(default_factory=list)
    incorrect_items: List[PPEItem] = Field(default_factory=list)

    # Zone context
    zone_id: Optional[str] = None
    zone_name: Optional[str] = None


# =============================================================================
# EVENT MODELS
# =============================================================================

class VisionEventBase(BaseModel):
    """Base model for all vision analytics events."""
    event_id: str = Field(default_factory=lambda: f"vis-{uuid4().hex[:8]}")
    timestamp: datetime = Field(default_factory=utc_now)
    analytics_type: AnalyticsType
    severity: Severity = Severity.INFO

    # Source
    frame: FrameInfo

    # Detection confidence
    confidence: float = Field(..., ge=0, le=1)

    # Evidence
    snapshot_url: Optional[str] = None
    video_clip_url: Optional[str] = None

    # Model info
    model_name: Optional[str] = None
    model_version: Optional[str] = None

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}


class ActionRecognitionEvent(VisionEventBase):
    """Human action recognition event."""
    analytics_type: AnalyticsType = AnalyticsType.ACTION_RECOGNITION

    person: DetectedPerson
    action: HumanAction
    action_confidence: float = Field(..., ge=0, le=1)

    # Action context
    action_start_time: Optional[datetime] = None
    action_duration_seconds: Optional[float] = None
    is_ongoing: bool = True

    # Risk assessment
    is_unsafe: bool = False
    risk_factors: List[str] = Field(default_factory=list)

    # Related objects
    interacting_objects: List[DetectedObject] = Field(default_factory=list)


class BehaviorAnalysisEvent(VisionEventBase):
    """Human behavior analysis event (patterns/anomalies)."""
    analytics_type: AnalyticsType = AnalyticsType.BEHAVIOR_ANALYSIS

    person: DetectedPerson
    behavior: HumanBehavior
    behavior_confidence: float = Field(..., ge=0, le=1)

    # Behavior context
    behavior_start_time: Optional[datetime] = None
    behavior_duration_seconds: Optional[float] = None

    # Anomaly scoring
    is_anomaly: bool = False
    anomaly_score: Optional[float] = Field(None, ge=0, le=1)
    baseline_deviation: Optional[float] = None

    # Pattern info
    pattern_frequency: Optional[int] = Field(None, description="Times observed in session")
    similar_incidents_24h: Optional[int] = None


class PPEComplianceEvent(VisionEventBase):
    """PPE compliance detection event."""
    analytics_type: AnalyticsType = AnalyticsType.PPE_COMPLIANCE

    compliance: PersonPPECompliance

    # Violation details
    is_violation: bool
    violation_items: List[PPEItem] = Field(default_factory=list)

    # Response
    alert_triggered: bool = False
    notified_parties: List[str] = Field(default_factory=list)

    # Repeat tracking
    repeat_violation: bool = False
    violations_today: Optional[int] = None


class PoseEstimationEvent(VisionEventBase):
    """Pose estimation event with ergonomic analysis."""
    analytics_type: AnalyticsType = AnalyticsType.POSE_ESTIMATION

    person: DetectedPerson
    skeleton: PoseSkeleton
    posture: PostureType
    posture_confidence: float = Field(..., ge=0, le=1)

    # Ergonomic assessment
    is_ergonomic_risk: bool = False
    risk_body_parts: List[str] = Field(default_factory=list)
    strain_score: Optional[float] = Field(None, ge=0, le=1)

    # Joint angles (degrees)
    joint_angles: Dict[str, float] = Field(default_factory=dict)

    # RULA/REBA scores (ergonomic assessments)
    rula_score: Optional[int] = Field(None, ge=1, le=7)
    reba_score: Optional[int] = Field(None, ge=1, le=15)


class ZoneViolationEvent(VisionEventBase):
    """Zone monitoring violation event."""
    analytics_type: AnalyticsType = AnalyticsType.ZONE_MONITORING

    # Zone info
    zone_id: str
    zone_name: str
    zone_type: ZoneType
    zone_polygon: Optional[Polygon] = None

    # Violation
    violation_type: ZoneViolationType

    # Violator
    violator_type: ObjectClass
    violator_id: str
    violator_bbox: BoundingBox
    track_id: Optional[str] = None

    # Person details if applicable
    person: Optional[DetectedPerson] = None
    employee_id: Optional[str] = None

    # Timing
    entry_time: Optional[datetime] = None
    duration_seconds: Optional[float] = None

    # Response
    alarm_triggered: bool = False
    barrier_activated: bool = False


class InteractionEvent(VisionEventBase):
    """Human-object or human-human interaction event."""
    analytics_type: AnalyticsType = AnalyticsType.ANOMALY_DETECTION

    interaction_type: InteractionType

    # Participants
    subject: DetectedPerson
    target: DetectedObject | DetectedPerson

    # Spatial relationship
    distance_pixels: Optional[float] = None
    distance_meters: Optional[float] = None

    # Risk assessment
    is_dangerous: bool = False
    collision_risk: Optional[float] = Field(None, ge=0, le=1)
    time_to_collision: Optional[float] = Field(None, description="Seconds")

    # Near miss / incident
    is_near_miss: bool = False
    is_incident: bool = False


class CrowdAnalysisEvent(VisionEventBase):
    """Crowd density and flow analysis event."""
    analytics_type: AnalyticsType = AnalyticsType.CROWD_ANALYSIS

    # Zone
    zone_id: str
    zone_name: Optional[str] = None

    # Crowd metrics
    person_count: int
    density_per_sqm: Optional[float] = None
    max_capacity: Optional[int] = None
    occupancy_percentage: Optional[float] = Field(None, ge=0, description="Can exceed 100 when overcrowded")

    # Flow
    avg_speed_mps: Optional[float] = None
    primary_direction: Optional[float] = Field(None, ge=0, lt=360)
    flow_rate_ppm: Optional[float] = Field(None, description="Persons per minute")

    # Anomalies
    is_overcrowded: bool = False
    is_bottleneck: bool = False
    is_counter_flow: bool = False

    # Queue detection
    queue_detected: bool = False
    queue_length: Optional[int] = None
    estimated_wait_minutes: Optional[float] = None


class FatigueDetectionEvent(VisionEventBase):
    """Driver/operator fatigue detection event."""
    analytics_type: AnalyticsType = AnalyticsType.FACE_ANALYSIS

    person: DetectedPerson

    # Fatigue indicators
    face_state: FaceState
    eyes_closed_duration: Optional[float] = Field(None, description="Seconds")
    yawn_count_last_5min: Optional[int] = None
    head_nod_count: Optional[int] = None

    # PERCLOS metric (% eyes closed)
    perclos: Optional[float] = Field(None, ge=0, le=100)

    # Fatigue level
    fatigue_level: Severity
    fatigue_score: float = Field(..., ge=0, le=1)

    # Attention
    attention_score: Optional[float] = Field(None, ge=0, le=1)
    distraction_detected: bool = False
    looking_at: Optional[str] = None  # "road", "phone", "dashboard", etc.

    # Response
    alert_sound_played: bool = False
    vibration_triggered: bool = False


class ProhibitedItemEvent(VisionEventBase):
    """Prohibited item detection (phone, cigarette, food, etc.)."""
    analytics_type: AnalyticsType = AnalyticsType.OBJECT_DETECTION

    person: DetectedPerson

    # Prohibited item
    item_class: ObjectClass
    item_bbox: BoundingBox
    item_confidence: float = Field(..., ge=0, le=1)

    # Activity with item
    activity: Optional[HumanAction] = None  # e.g., PHONE_CALL, SMOKING, EATING

    # Zone context
    zone_id: Optional[str] = None
    zone_policy: Optional[str] = None


class FallDetectionEvent(VisionEventBase):
    """Fall detection event."""
    analytics_type: AnalyticsType = AnalyticsType.ACTION_RECOGNITION

    person: DetectedPerson

    # Fall characteristics
    fall_type: str = Field(..., description="slip, trip, collapse, etc.")
    fall_direction: Optional[str] = None
    impact_severity: Severity

    # Pre-fall state
    pre_fall_action: Optional[HumanAction] = None
    pre_fall_posture: Optional[PostureType] = None

    # Post-fall state
    person_moving: bool = True
    person_responsive: Optional[bool] = None
    time_on_ground_seconds: Optional[float] = None

    # Emergency response
    emergency_alert_sent: bool = False
    medical_assistance_needed: bool = False


# =============================================================================
# AGGREGATED / SUMMARY MODELS
# =============================================================================

class VisionAnalyticsSummary(BaseModel):
    """Summary of vision analytics for a time period."""
    summary_id: str = Field(default_factory=lambda: f"sum-{uuid4().hex[:8]}")
    start_time: datetime
    end_time: datetime
    camera_id: str

    # Counts
    total_persons_detected: int = 0
    total_events: int = 0

    # By type
    events_by_type: Dict[str, int] = Field(default_factory=dict)
    events_by_severity: Dict[str, int] = Field(default_factory=dict)

    # Safety
    ppe_violations: int = 0
    zone_violations: int = 0
    unsafe_actions: int = 0
    falls_detected: int = 0
    near_misses: int = 0

    # Compliance rate
    ppe_compliance_rate: Optional[float] = Field(None, ge=0, le=100)

    # Top issues
    top_violations: List[Dict[str, Any]] = Field(default_factory=list)
    repeat_offenders: List[str] = Field(default_factory=list)


# =============================================================================
# UNIFIED VISION EVENT
# =============================================================================

class UnifiedVisionEvent(BaseModel):
    """
    Unified wrapper for any vision analytics event.
    CloudEvents compatible.
    """
    # CloudEvents fields
    specversion: str = Field(default="1.0")
    id: str = Field(default_factory=lambda: f"vis-{uuid4().hex[:12]}")
    source: str = Field(..., description="Camera/system source URI")
    type: str = Field(..., description="Event type")
    time: datetime = Field(default_factory=utc_now)
    datacontenttype: str = Field(default="application/json")

    # Vision specific
    analytics_type: AnalyticsType
    severity: Severity
    camera_id: str

    # Payload
    data: Dict[str, Any]

    # Correlation
    correlation_id: Optional[str] = None
    track_ids: List[str] = Field(default_factory=list)

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}
