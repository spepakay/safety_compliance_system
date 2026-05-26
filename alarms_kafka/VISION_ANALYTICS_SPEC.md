# Vision Analytics Event Specification

**Version:** 1.0.0
**Date:** May 2026
**Document Type:** External Vendor Integration Specification
**Scope:** AI/ML Computer Vision Analytics Events

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [Event Envelope Format](#3-event-envelope-format)
4. [Common Data Types](#4-common-data-types)
5. [Vision Event Types](#5-vision-event-types)
6. [Evidence Storage](#6-evidence-storage)
7. [Kafka Integration](#7-kafka-integration)
8. [REST API](#8-rest-api)
9. [WebSocket Real-Time Feeds](#9-websocket-real-time-feeds)
10. [Example Payloads](#10-example-payloads)
11. [Integration Guidelines](#11-integration-guidelines)

---

## 1. Overview

### 1.1 Purpose

This specification defines the event schema for AI/ML computer vision analytics in warehouse/industrial environments. The system processes video streams to detect:

- Human actions and activities
- Behavioral patterns and anomalies
- PPE (Personal Protective Equipment) compliance
- Body pose and ergonomic risks
- Zone violations and unauthorized access
- Crowd density and flow
- Operator fatigue
- Fall incidents
- Prohibited items
- Human-object interactions and near-misses

### 1.2 Supported Vision Models

| Model Type | Examples | Use Case |
|------------|----------|----------|
| Object Detection | YOLOv8, YOLO-NAS | PPE, objects, vehicles |
| Pose Estimation | MediaPipe, OpenPose | Skeleton, posture, ergonomics |
| Action Recognition | SlowFast, I3D | Human actions, falls |
| Face Analysis | RetinaFace, SCRFD | Fatigue, attention |
| Tracking | DeepSORT, ByteTrack | Multi-object tracking |

### 1.3 Severity Levels

| Level | Value | Response Time | Description |
|-------|-------|---------------|-------------|
| CRITICAL | `critical` | Immediate | Life-threatening (falls, collisions) |
| HIGH | `high` | < 1 minute | Safety violations requiring urgent action |
| MEDIUM | `medium` | < 15 minutes | Notable issues for timely resolution |
| LOW | `low` | < 1 hour | Minor issues for routine handling |
| INFO | `info` | None | Informational, no action required |

---

## 2. Architecture

```
+------------------+     +------------------+     +------------------+
|   Camera 1       |     |   Camera 2       |     |   Camera N       |
|   (RTSP/RTMP)    |     |   (RTSP/RTMP)    |     |   (RTSP/RTMP)    |
+--------+---------+     +--------+---------+     +--------+---------+
         |                        |                        |
         v                        v                        v
+------------------------------------------------------------------------+
|                      Vision Analytics Engine                            |
|  +-------------+  +-------------+  +-------------+  +-------------+    |
|  | Detection   |  | Tracking    |  | Action      |  | Pose        |    |
|  | (YOLO)      |  | (DeepSORT)  |  | Recognition |  | Estimation  |    |
|  +-------------+  +-------------+  +-------------+  +-------------+    |
+--------+------------------------+------------------------+--------------+
         |                        |                        |
         v                        v                        v
+-------------------+     +-------------------+     +-------------------+
|   Apache Kafka    |     |      MinIO        |     |      Redis        |
| (vision-events)   |     | (clips/snapshots) |     | (real-time cache) |
+-------------------+     +-------------------+     +-------------------+
         |                        |                        |
         v                        v                        v
+-------------------+     +------------------------------------------+
|     MongoDB       |     |              REST API + WebSocket        |
| (event storage)   |     |              (FastAPI Server)            |
+-------------------+     +------------------------------------------+
```

### 2.1 Component Endpoints

| Component | Port | Protocol | Purpose |
|-----------|------|----------|---------|
| Kafka Broker | 9092 | TCP | Event streaming |
| MongoDB | 27017 | TCP | Event persistence |
| MinIO API | 9000 | HTTP/S3 | Media storage |
| Redis | 6379 | TCP | Real-time cache |
| REST API | 8000 | HTTP | Query & management |

---

## 3. Event Envelope Format

All vision events use CloudEvents 1.0 specification.

### 3.1 Envelope Schema

```typescript
interface VisionEventEnvelope {
  // CloudEvents standard fields
  specversion: "1.0";
  id: string;                    // Format: "evt-{12 hex chars}"
  source: string;                // URI: "/warehouse/{zone}/{camera_id}"
  type: string;                  // e.g., "vision.fall_detected"
  time: string;                  // ISO 8601 UTC timestamp
  datacontenttype: "application/json";

  // Vision-specific envelope fields
  subject?: string;              // Primary subject (employee_id or track_id)
  analytics_type: AnalyticsType;
  severity: Severity;
  camera_id: string;

  // Event payload
  data: VisionEvent;

  // Correlation
  correlation_id?: string;       // Links related events
  track_ids: string[];           // All track IDs in this event

  schema_version: "1.0.0";
}
```

### 3.2 Event Type Naming Convention

Format: `vision.{event_type}`

| Event Type | `type` Value |
|------------|--------------|
| Action Recognition | `vision.action_recognized` |
| Unsafe Action | `vision.unsafe_action` |
| Behavior Analysis | `vision.behavior_detected` |
| Anomalous Behavior | `vision.behavior_anomaly` |
| PPE Compliant | `vision.ppe_compliant` |
| PPE Violation | `vision.ppe_violation` |
| Pose Estimation | `vision.pose_estimated` |
| Ergonomic Risk | `vision.ergonomic_risk` |
| Zone Violation | `vision.zone_violation` |
| Near Miss | `vision.near_miss` |
| Collision | `vision.collision` |
| Crowd Normal | `vision.crowd_normal` |
| Overcrowding | `vision.overcrowding` |
| Fatigue Detected | `vision.fatigue_detected` |
| Prohibited Item | `vision.prohibited_item` |
| Fall Detected | `vision.fall_detected` |

---

## 4. Common Data Types

### 4.1 Analytics Types

```typescript
enum AnalyticsType {
  ACTION_RECOGNITION = "action_recognition",
  BEHAVIOR_ANALYSIS = "behavior_analysis",
  PPE_COMPLIANCE = "ppe_compliance",
  POSE_ESTIMATION = "pose_estimation",
  OBJECT_DETECTION = "object_detection",
  ZONE_MONITORING = "zone_monitoring",
  CROWD_ANALYSIS = "crowd_analysis",
  ANOMALY_DETECTION = "anomaly_detection",
  FACE_ANALYSIS = "face_analysis",
  VEHICLE_DETECTION = "vehicle_detection"
}
```

### 4.2 Bounding Box

```typescript
interface BoundingBox {
  x: number;          // Top-left X coordinate (pixels)
  y: number;          // Top-left Y coordinate (pixels)
  width: number;      // Width (pixels)
  height: number;     // Height (pixels)
  confidence: number; // Detection confidence (0.0-1.0)
}
```

### 4.3 Point Coordinates

```typescript
interface Point2D {
  x: number;  // X coordinate (pixels)
  y: number;  // Y coordinate (pixels)
}

interface Point3D {
  x: number;
  y: number;
  z: number;
}
```

### 4.4 Polygon (Zone Definition)

```typescript
interface Polygon {
  points: Point2D[];  // Minimum 3 points
  name?: string;
}
```

### 4.5 World Coordinates

```typescript
interface WorldCoordinates {
  latitude?: number;   // -90 to 90
  longitude?: number;  // -180 to 180
  floor?: number;
  zone_id?: string;
  zone_name?: string;
  building?: string;
}
```

### 4.6 Camera Source

```typescript
interface CameraSource {
  camera_id: string;
  camera_name?: string;
  location?: WorldCoordinates;
  resolution?: [number, number];  // [width, height]
  fps?: number;
  stream_url?: string;
}
```

### 4.7 Frame Information

```typescript
interface FrameInfo {
  frame_number: number;
  timestamp: string;           // ISO 8601
  camera: CameraSource;
  processing_time_ms?: number;
}
```

### 4.8 Pose Skeleton

Compatible with COCO 17-keypoint and MediaPipe formats.

```typescript
interface Keypoint {
  name: string;
  x: number;
  y: number;
  confidence: number;  // 0.0-1.0
  visible: boolean;
}

interface PoseSkeleton {
  // Head (5 keypoints)
  nose?: Keypoint;
  left_eye?: Keypoint;
  right_eye?: Keypoint;
  left_ear?: Keypoint;
  right_ear?: Keypoint;

  // Upper Body (6 keypoints)
  left_shoulder?: Keypoint;
  right_shoulder?: Keypoint;
  left_elbow?: Keypoint;
  right_elbow?: Keypoint;
  left_wrist?: Keypoint;
  right_wrist?: Keypoint;

  // Torso (2 keypoints)
  left_hip?: Keypoint;
  right_hip?: Keypoint;

  // Lower Body (4 keypoints)
  left_knee?: Keypoint;
  right_knee?: Keypoint;
  left_ankle?: Keypoint;
  right_ankle?: Keypoint;

  // Extended - MediaPipe (4 keypoints)
  left_hand?: Keypoint;
  right_hand?: Keypoint;
  left_foot?: Keypoint;
  right_foot?: Keypoint;
}
```

### 4.9 Detected Object

```typescript
interface DetectedObject {
  object_id: string;       // Format: "obj-{8 hex chars}"
  class_name: ObjectClass;
  class_id?: number;
  bbox: BoundingBox;
  track_id?: string;       // Tracking ID across frames
  velocity?: Point2D;      // Pixels per second
  direction?: number;      // 0-360 degrees
  attributes: Record<string, any>;
}

enum ObjectClass {
  PERSON = "person",
  FORKLIFT = "forklift",
  PALLET_JACK = "pallet_jack",
  TRUCK = "truck",
  CAR = "car",
  BICYCLE = "bicycle",
  PALLET = "pallet",
  BOX = "box",
  CONTAINER = "container",
  BARREL = "barrel",
  LADDER = "ladder",
  SCAFFOLD = "scaffold",
  TOOL = "tool",
  CART = "cart",
  FIRE_EXTINGUISHER = "fire_extinguisher",
  SPILL = "spill",
  DEBRIS = "debris",
  SMOKE = "smoke",
  FIRE = "fire",
  PHONE = "phone",
  CIGARETTE = "cigarette",
  FOOD = "food",
  WEAPON = "weapon"
}
```

### 4.10 Detected Person

```typescript
interface DetectedPerson {
  person_id: string;              // Format: "per-{8 hex chars}"
  track_id?: string;              // Tracking ID across frames
  bbox: BoundingBox;

  // Identity (if face recognition enabled)
  employee_id?: string;
  name?: string;
  department?: string;

  // Pose & Posture
  skeleton?: PoseSkeleton;
  posture?: PostureType;
  posture_confidence?: number;    // 0.0-1.0

  // Current Action
  action?: HumanAction;
  action_confidence?: number;     // 0.0-1.0
  action_duration_seconds?: number;

  // Behavior
  behavior?: HumanBehavior;
  behavior_confidence?: number;   // 0.0-1.0

  // Face State (if visible)
  face_visible: boolean;
  face_state?: FaceState;
  face_confidence?: number;       // 0.0-1.0

  // Movement
  velocity?: Point2D;
  speed_mps?: number;             // Meters per second
  direction?: number;             // 0-360 degrees

  // Zone Information
  current_zone?: string;
  zone_entry_time?: string;       // ISO 8601

  // Additional attributes
  attributes: Record<string, any>;
}
```

---

## 5. Vision Event Types

### 5.1 Vision Event Base

All vision events inherit from this base structure.

```typescript
interface VisionEventBase {
  event_id: string;              // Format: "vis-{8 hex chars}"
  timestamp: string;             // ISO 8601 UTC
  analytics_type: AnalyticsType;
  severity: Severity;

  // Source frame
  frame: FrameInfo;

  // Detection confidence
  confidence: number;            // 0.0-1.0

  // Evidence URLs
  snapshot_url?: string;         // S3 URI to frame image
  video_clip_url?: string;       // S3 URI to video clip

  // Model information
  model_name?: string;
  model_version?: string;
}
```

---

### 5.2 Action Recognition Event

Detects and classifies human actions and activities.

```typescript
interface ActionRecognitionEvent extends VisionEventBase {
  analytics_type: "action_recognition";

  person: DetectedPerson;
  action: HumanAction;
  action_confidence: number;     // 0.0-1.0

  // Action timing
  action_start_time?: string;    // ISO 8601
  action_duration_seconds?: number;
  is_ongoing: boolean;

  // Safety assessment
  is_unsafe: boolean;
  risk_factors: string[];        // e.g., ["running_near_machinery", "no_ppe"]

  // Related objects
  interacting_objects: DetectedObject[];
}
```

#### Human Actions Enum

```typescript
enum HumanAction {
  // Locomotion
  STANDING = "standing",
  WALKING = "walking",
  RUNNING = "running",
  JUMPING = "jumping",
  CLIMBING = "climbing",
  CRAWLING = "crawling",

  // Work Activities
  LIFTING = "lifting",
  CARRYING = "carrying",
  PUSHING = "pushing",
  PULLING = "pulling",
  REACHING = "reaching",
  BENDING = "bending",
  KNEELING = "kneeling",
  SQUATTING = "squatting",
  OPERATING_MACHINE = "operating_machine",
  TYPING = "typing",
  WRITING = "writing",

  // Hand Actions
  GRABBING = "grabbing",
  HOLDING = "holding",
  THROWING = "throwing",
  POINTING = "pointing",
  WAVING = "waving",

  // Rest/Idle
  SITTING = "sitting",
  LYING_DOWN = "lying_down",
  RESTING = "resting",
  SLEEPING = "sleeping",

  // Communication
  TALKING = "talking",
  PHONE_CALL = "phone_call",
  GESTURING = "gesturing",

  // Safety Incidents
  FALLING = "falling",
  SLIPPING = "slipping",
  TRIPPING = "tripping",
  COLLAPSING = "collapsing",

  // Policy Violations
  EATING = "eating",
  DRINKING = "drinking",
  SMOKING = "smoking",

  UNKNOWN = "unknown"
}
```

---

### 5.3 Behavior Analysis Event

Detects behavioral patterns, anomalies, and policy violations.

```typescript
interface BehaviorAnalysisEvent extends VisionEventBase {
  analytics_type: "behavior_analysis";

  person: DetectedPerson;
  behavior: HumanBehavior;
  behavior_confidence: number;   // 0.0-1.0

  // Behavior timing
  behavior_start_time?: string;  // ISO 8601
  behavior_duration_seconds?: number;

  // Anomaly detection
  is_anomaly: boolean;
  anomaly_score?: number;        // 0.0-1.0 (higher = more anomalous)
  baseline_deviation?: number;   // Standard deviations from normal

  // Pattern tracking
  pattern_frequency?: number;    // Times observed in session
  similar_incidents_24h?: number;
}
```

#### Human Behaviors Enum

```typescript
enum HumanBehavior {
  // Normal
  NORMAL_ACTIVITY = "normal_activity",
  WORKING = "working",
  PATROLLING = "patrolling",
  INSPECTING = "inspecting",

  // Suspicious/Anomalous
  LOITERING = "loitering",
  WANDERING = "wandering",
  TAILGATING = "tailgating",
  TRESPASSING = "trespassing",
  UNAUTHORIZED_ACCESS = "unauthorized_access",

  // Aggressive/Dangerous
  FIGHTING = "fighting",
  AGGRESSIVE_GESTURE = "aggressive_gesture",
  THROWING_OBJECT = "throwing_object",
  VANDALISM = "vandalism",

  // Distress
  DISTRESS = "distress",
  PANIC = "panic",
  MEDICAL_EMERGENCY = "medical_emergency",
  UNCONSCIOUS = "unconscious",

  // Safety Violations
  UNSAFE_BEHAVIOR = "unsafe_behavior",
  HORSEPLAY = "horseplay",
  RUNNING_IN_RESTRICTED = "running_in_restricted",
  IMPROPER_LIFTING = "improper_lifting",

  // Work Patterns
  FATIGUE = "fatigue",
  DROWSINESS = "drowsiness",
  DISTRACTED = "distracted",
  IDLE_EXTENDED = "idle_extended",

  // Crowd Behaviors
  CROWD_FORMING = "crowd_forming",
  CROWD_DISPERSING = "crowd_dispersing",
  QUEUE_FORMING = "queue_forming",
  GATHERING = "gathering"
}
```

---

### 5.4 PPE Compliance Event

Detects Personal Protective Equipment compliance status.

```typescript
interface PPEComplianceEvent extends VisionEventBase {
  analytics_type: "ppe_compliance";

  compliance: PersonPPECompliance;

  // Violation summary
  is_violation: boolean;
  violation_items: PPEItem[];

  // Response actions
  alert_triggered: boolean;
  notified_parties: string[];    // ["supervisor", "safety_officer"]

  // Repeat tracking
  repeat_violation: boolean;
  violations_today?: number;
}

interface PersonPPECompliance {
  person_id: string;
  person_bbox: BoundingBox;
  track_id?: string;
  employee_id?: string;

  // Zone requirements
  required_ppe: PPEItem[];
  zone_id?: string;
  zone_name?: string;

  // Detection results
  detections: PPEDetection[];

  // Compliance summary
  is_compliant: boolean;
  missing_items: PPEItem[];
  incorrect_items: PPEItem[];
}

interface PPEDetection {
  item: PPEItem;
  status: PPEStatus;
  confidence: number;            // 0.0-1.0
  bbox?: BoundingBox;            // Location of detected PPE
  required: boolean;
  compliant: boolean;
}
```

#### PPE Items Enum

```typescript
enum PPEItem {
  // Head Protection
  HARD_HAT = "hard_hat",
  SAFETY_HELMET = "safety_helmet",
  BUMP_CAP = "bump_cap",

  // High Visibility
  SAFETY_VEST = "safety_vest",
  HIGH_VIS_JACKET = "high_vis_jacket",

  // Eye Protection
  SAFETY_GLASSES = "safety_glasses",
  GOGGLES = "goggles",
  FACE_SHIELD = "face_shield",
  WELDING_MASK = "welding_mask",

  // Respiratory Protection
  RESPIRATOR = "respirator",
  DUST_MASK = "dust_mask",
  N95_MASK = "n95_mask",
  SURGICAL_MASK = "surgical_mask",

  // Hearing Protection
  EAR_PLUGS = "ear_plugs",
  EAR_MUFFS = "ear_muffs",

  // Hand Protection
  SAFETY_GLOVES = "safety_gloves",
  CUT_RESISTANT_GLOVES = "cut_resistant_gloves",
  CHEMICAL_GLOVES = "chemical_gloves",

  // Foot Protection
  SAFETY_BOOTS = "safety_boots",
  STEEL_TOE_SHOES = "steel_toe_shoes",

  // Fall Protection
  SAFETY_HARNESS = "safety_harness",
  FALL_ARREST = "fall_arrest",

  // Body Protection
  LAB_COAT = "lab_coat",
  COVERALLS = "coveralls",
  APRON = "apron",
  ARM_GUARDS = "arm_guards",
  KNEE_PADS = "knee_pads"
}

enum PPEStatus {
  WORN_CORRECTLY = "worn_correctly",
  WORN_INCORRECTLY = "worn_incorrectly",
  NOT_WORN = "not_worn",
  PARTIALLY_VISIBLE = "partially_visible",
  OBSTRUCTED = "obstructed",
  UNKNOWN = "unknown"
}
```

---

### 5.5 Pose Estimation Event

Analyzes body posture for ergonomic risk assessment.

```typescript
interface PoseEstimationEvent extends VisionEventBase {
  analytics_type: "pose_estimation";

  person: DetectedPerson;
  skeleton: PoseSkeleton;
  posture: PostureType;
  posture_confidence: number;    // 0.0-1.0

  // Ergonomic assessment
  is_ergonomic_risk: boolean;
  risk_body_parts: string[];     // ["lower_back", "shoulders", "neck"]
  strain_score?: number;         // 0.0-1.0

  // Joint angles (degrees)
  joint_angles: Record<string, number>;
  // Example: { "left_elbow": 45, "trunk_flexion": 30, "left_knee": 120 }

  // Ergonomic scores
  rula_score?: number;           // 1-7 (Rapid Upper Limb Assessment)
  reba_score?: number;           // 1-15 (Rapid Entire Body Assessment)
}

enum PostureType {
  UPRIGHT = "upright",
  SLOUCHED = "slouched",
  BENT_FORWARD = "bent_forward",
  BENT_BACKWARD = "bent_backward",
  TWISTED = "twisted",
  CROUCHED = "crouched",
  PRONE = "prone",               // Face down
  SUPINE = "supine",             // Face up
  LATERAL = "lateral",           // On side
  KNEELING = "kneeling",
  SITTING_UPRIGHT = "sitting_upright",
  SITTING_SLOUCHED = "sitting_slouched"
}
```

#### Ergonomic Score Reference

**RULA Score (Rapid Upper Limb Assessment):**
| Score | Action Level |
|-------|--------------|
| 1-2 | Acceptable |
| 3-4 | Investigate further |
| 5-6 | Investigate and change soon |
| 7 | Investigate and change immediately |

**REBA Score (Rapid Entire Body Assessment):**
| Score | Risk Level | Action |
|-------|------------|--------|
| 1 | Negligible | None necessary |
| 2-3 | Low | May be necessary |
| 4-7 | Medium | Necessary |
| 8-10 | High | Necessary soon |
| 11-15 | Very High | Necessary immediately |

---

### 5.6 Zone Violation Event

Detects unauthorized zone entry or policy violations.

```typescript
interface ZoneViolationEvent extends VisionEventBase {
  analytics_type: "zone_monitoring";
  severity: "high";              // Zone violations are always high severity

  // Zone information
  zone_id: string;
  zone_name: string;
  zone_type: ZoneType;
  zone_polygon?: Polygon;

  // Violation details
  violation_type: ZoneViolationType;

  // Violator information
  violator_type: ObjectClass;    // "person", "forklift", etc.
  violator_id: string;
  violator_bbox: BoundingBox;
  track_id?: string;

  // Person details (if violator is a person)
  person?: DetectedPerson;
  employee_id?: string;

  // Timing
  entry_time?: string;           // ISO 8601
  duration_seconds?: number;

  // Response
  alarm_triggered: boolean;
  barrier_activated: boolean;
}

enum ZoneType {
  RESTRICTED = "restricted",
  HAZARDOUS = "hazardous",
  HIGH_TRAFFIC = "high_traffic",
  LOADING_AREA = "loading_area",
  MACHINE_ZONE = "machine_zone",
  FORKLIFT_PATH = "forklift_path",
  PEDESTRIAN_ONLY = "pedestrian_only",
  EMERGENCY_EXIT = "emergency_exit",
  ASSEMBLY_POINT = "assembly_point",
  NO_ENTRY = "no_entry",
  SPEED_LIMIT = "speed_limit",
  PPE_REQUIRED = "ppe_required",
  CLEAN_ROOM = "clean_room",
  COLD_STORAGE = "cold_storage"
}

enum ZoneViolationType {
  UNAUTHORIZED_ENTRY = "unauthorized_entry",
  WRONG_DIRECTION = "wrong_direction",
  SPEEDING = "speeding",
  LOITERING = "loitering",
  OVERCROWDING = "overcrowding",
  BLOCKING_EXIT = "blocking_exit",
  NO_PPE = "no_ppe",
  VEHICLE_IN_PEDESTRIAN = "vehicle_in_pedestrian",
  PEDESTRIAN_IN_VEHICLE = "pedestrian_in_vehicle",
  TAILGATING = "tailgating",
  EXTENDED_STAY = "extended_stay"
}
```

---

### 5.7 Interaction Event

Detects human-object or human-human interactions, including near-misses and collisions.

```typescript
interface InteractionEvent extends VisionEventBase {
  analytics_type: "anomaly_detection";

  interaction_type: InteractionType;

  // Participants
  subject: DetectedPerson;
  target: DetectedObject | DetectedPerson;

  // Spatial relationship
  distance_pixels?: number;
  distance_meters?: number;

  // Risk assessment
  is_dangerous: boolean;
  collision_risk?: number;       // 0.0-1.0
  time_to_collision?: number;    // Seconds until potential collision

  // Incident classification
  is_near_miss: boolean;
  is_incident: boolean;
}

enum InteractionType {
  PERSON_PERSON = "person_person",
  PERSON_VEHICLE = "person_vehicle",
  PERSON_MACHINE = "person_machine",
  PERSON_OBJECT = "person_object",
  VEHICLE_VEHICLE = "vehicle_vehicle",
  NEAR_MISS = "near_miss",
  COLLISION = "collision",
  HANDOFF = "handoff",
  ASSISTANCE = "assistance",
  CONFRONTATION = "confrontation"
}
```

---

### 5.8 Crowd Analysis Event

Analyzes crowd density, flow patterns, and capacity.

```typescript
interface CrowdAnalysisEvent extends VisionEventBase {
  analytics_type: "crowd_analysis";

  // Zone
  zone_id: string;
  zone_name?: string;

  // Crowd metrics
  person_count: number;
  density_per_sqm?: number;      // Persons per square meter
  max_capacity?: number;
  occupancy_percentage?: number; // Can exceed 100% when overcrowded

  // Flow analysis
  avg_speed_mps?: number;        // Average speed (meters/second)
  primary_direction?: number;    // 0-360 degrees
  flow_rate_ppm?: number;        // Persons per minute passing through

  // Anomaly flags
  is_overcrowded: boolean;
  is_bottleneck: boolean;
  is_counter_flow: boolean;      // People moving against primary flow

  // Queue detection
  queue_detected: boolean;
  queue_length?: number;
  estimated_wait_minutes?: number;
}
```

---

### 5.9 Fatigue Detection Event

Detects operator/driver fatigue indicators.

```typescript
interface FatigueDetectionEvent extends VisionEventBase {
  analytics_type: "face_analysis";

  person: DetectedPerson;

  // Fatigue indicators
  face_state: FaceState;
  eyes_closed_duration?: number;  // Seconds
  yawn_count_last_5min?: number;
  head_nod_count?: number;

  // PERCLOS metric (Percentage of Eye Closure)
  perclos?: number;               // 0-100

  // Fatigue assessment
  fatigue_level: Severity;
  fatigue_score: number;          // 0.0-1.0

  // Attention metrics
  attention_score?: number;       // 0.0-1.0
  distraction_detected: boolean;
  looking_at?: string;            // "forward", "phone", "dashboard", "down"

  // Alert responses
  alert_sound_played: boolean;
  vibration_triggered: boolean;
}

enum FaceState {
  EYES_OPEN = "eyes_open",
  EYES_CLOSED = "eyes_closed",
  YAWNING = "yawning",
  HEAD_DOWN = "head_down",
  HEAD_UP = "head_up",
  LOOKING_LEFT = "looking_left",
  LOOKING_RIGHT = "looking_right",
  LOOKING_AWAY = "looking_away",
  FOCUSED = "focused",
  DISTRACTED = "distracted"
}
```

#### PERCLOS Reference

| PERCLOS | Fatigue Level | Action |
|---------|---------------|--------|
| 0-15% | Alert | None |
| 15-25% | Mild fatigue | Monitor |
| 25-40% | Moderate fatigue | Warning |
| 40%+ | Severe fatigue | Immediate intervention |

---

### 5.10 Fall Detection Event

Detects person falls with emergency response.

```typescript
interface FallDetectionEvent extends VisionEventBase {
  analytics_type: "action_recognition";
  severity: "critical";          // Falls are always critical

  person: DetectedPerson;

  // Fall characteristics
  fall_type: string;             // "slip", "trip", "collapse", "faint"
  fall_direction?: string;       // "forward", "backward", "sideways"
  impact_severity: Severity;

  // Pre-fall state
  pre_fall_action?: HumanAction;
  pre_fall_posture?: PostureType;

  // Post-fall state
  person_moving: boolean;
  person_responsive?: boolean;
  time_on_ground_seconds?: number;

  // Emergency response
  emergency_alert_sent: boolean;
  medical_assistance_needed: boolean;
}
```

---

### 5.11 Prohibited Item Event

Detects prohibited items (phones, cigarettes, food) in restricted areas.

```typescript
interface ProhibitedItemEvent extends VisionEventBase {
  analytics_type: "object_detection";
  severity: "medium";

  person: DetectedPerson;

  // Prohibited item
  item_class: ObjectClass;       // "phone", "cigarette", "food"
  item_bbox: BoundingBox;
  item_confidence: number;       // 0.0-1.0

  // Associated activity
  activity?: HumanAction;        // "phone_call", "smoking", "eating"

  // Zone context
  zone_id?: string;
  zone_policy?: string;          // "No phones/smoking/eating in work area"
}
```

---

## 6. Evidence Storage

### 6.1 Storage Paths

All evidence is stored in MinIO (S3-compatible) with the following structure:

| Event Type | Snapshot Path | Video Clip Path |
|------------|---------------|-----------------|
| Action Recognition | `s3://vision/snapshots/{id}.jpg` | `s3://vision/clips/action/{id}.mp4` |
| Behavior Analysis | `s3://vision/snapshots/{id}.jpg` | `s3://vision/clips/behavior/{id}.mp4` |
| PPE Compliance | `s3://vision/ppe/{id}.jpg` | `s3://vision/clips/ppe/{id}.mp4` |
| Pose Estimation | `s3://vision/pose/{id}.jpg` | `s3://vision/clips/pose/{id}.mp4` |
| Zone Violation | `s3://vision/zones/{id}.jpg` | `s3://vision/clips/zone/{id}.mp4` |
| Interaction | `s3://vision/interactions/{id}.jpg` | `s3://vision/clips/{id}.mp4` |
| Crowd Analysis | `s3://vision/crowd/{id}.jpg` | `s3://vision/clips/crowd/{id}.mp4` |
| Fatigue Detection | `s3://vision/fatigue/{id}.jpg` | `s3://vision/clips/fatigue/{id}.mp4` |
| Prohibited Item | `s3://vision/prohibited/{id}.jpg` | `s3://vision/clips/prohibited/{id}.mp4` |
| Fall Detection | `s3://vision/falls/{id}.jpg` | `s3://vision/clips/{id}.mp4` |

### 6.2 Video Clip Generation Rules

| Event Condition | Video Clip Generated |
|-----------------|---------------------|
| Fall detected | Always |
| Zone violation | Always |
| Prohibited item | Always |
| Dangerous interaction / near-miss | Always |
| PPE violation | Always |
| Unsafe action | Always |
| Anomalous behavior | Always |
| Ergonomic risk | Always |
| Fatigue detected | Always |
| Overcrowding | Always |
| Normal events | 10-30% sampling rate |

### 6.3 Media Specifications

**Snapshots:**
- Format: JPEG
- Quality: 90%
- Resolution: Same as source camera

**Video Clips:**
- Format: MP4 (H.264 codec)
- Duration: 5-30 seconds
- Frame rate: Same as source camera
- Resolution: Same as source camera
- Audio: None

### 6.4 Retention Policy

| Evidence Type | Retention |
|---------------|-----------|
| Critical events (falls, collisions) | 1 year |
| High severity (violations) | 90 days |
| Medium/Low severity | 30 days |
| Info level | 7 days |

---

## 7. Kafka Integration

### 7.1 Topic Configuration

| Topic | Partitions | Replication | Retention |
|-------|------------|-------------|-----------|
| `vision-events` | 8 | 3 | 7 days |
| `vision-alerts` | 4 | 3 | 30 days |

### 7.2 Message Format

```json
{
  "key": "CAM-001",
  "value": {
    "specversion": "1.0",
    "id": "evt-abc123def456",
    "type": "vision.fall_detected",
    "data": { ... }
  },
  "headers": {
    "event_type": "vision.fall_detected",
    "severity": "critical",
    "camera_id": "CAM-001",
    "timestamp": "2026-05-05T14:30:00.000Z"
  }
}
```

### 7.3 Partitioning Strategy

**Key:** `camera_id`

Events from the same camera are always sent to the same partition, ensuring:
- Ordered processing per camera
- Consistent tracking state
- Efficient consumer scaling

### 7.4 Consumer Group Configuration

```
group.id: vision-analytics-consumer
auto.offset.reset: latest
enable.auto.commit: false
max.poll.records: 100
```

---

## 8. REST API

Base URL: `http://{host}:8000`

### 8.1 Events

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/events` | List vision events (paginated) |
| GET | `/events/{event_id}` | Get event by ID |
| GET | `/events/camera/{camera_id}` | Events by camera |
| GET | `/events/type/{analytics_type}` | Events by analytics type |
| GET | `/events/person/{track_id}` | Events for tracked person |

**Query Parameters:**

| Parameter | Type | Description |
|-----------|------|-------------|
| `start_time` | ISO 8601 | Filter events after this time |
| `end_time` | ISO 8601 | Filter events before this time |
| `severity` | string | Filter by severity level |
| `analytics_type` | string | Filter by analytics type |
| `camera_id` | string | Filter by camera |
| `limit` | integer | Results per page (default: 100, max: 1000) |
| `offset` | integer | Pagination offset |

**Example Request:**
```
GET /events?severity=critical&analytics_type=action_recognition&limit=50
```

### 8.2 Alerts

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/alerts` | List active alerts |
| GET | `/alerts/{alert_id}` | Get alert details |
| POST | `/alerts/{alert_id}/acknowledge` | Acknowledge alert |
| POST | `/alerts/{alert_id}/resolve` | Resolve alert |

### 8.3 Cameras

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/cameras` | List all cameras |
| GET | `/cameras/{camera_id}` | Camera details |
| GET | `/cameras/{camera_id}/events` | Recent events from camera |
| GET | `/cameras/{camera_id}/status` | Camera health status |
| GET | `/cameras/{camera_id}/zones` | Zones visible to camera |

### 8.4 Statistics

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/stats` | Overall vision analytics stats |
| GET | `/stats/hourly` | Hourly breakdown |
| GET | `/stats/by-type` | Events grouped by type |
| GET | `/stats/by-camera` | Events grouped by camera |
| GET | `/stats/compliance` | PPE compliance rates |

### 8.5 Evidence

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/evidence/{event_id}/snapshot` | Get snapshot image |
| GET | `/evidence/{event_id}/video` | Get video clip |
| GET | `/evidence/{event_id}/presigned-url` | Get presigned S3 URL |

---

## 9. WebSocket Real-Time Feeds

### 9.1 Connection

```
ws://{host}:8000/ws/vision
```

### 9.2 Subscription

After connecting, send a subscription message:

```json
{
  "action": "subscribe",
  "filters": {
    "cameras": ["CAM-001", "CAM-002"],
    "analytics_types": ["action_recognition", "ppe_compliance"],
    "severity": ["critical", "high"],
    "zones": ["Zone-A", "Zone-B"]
  }
}
```

**Filter Options:**

| Filter | Type | Description |
|--------|------|-------------|
| `cameras` | string[] | Camera IDs to monitor |
| `analytics_types` | string[] | Analytics types to receive |
| `severity` | string[] | Minimum severity levels |
| `zones` | string[] | Zone IDs to monitor |

### 9.3 Event Messages

```json
{
  "type": "event",
  "data": {
    "event_id": "vis-abc12345",
    "analytics_type": "ppe_compliance",
    "severity": "high",
    "camera_id": "CAM-001",
    "timestamp": "2026-05-05T14:30:00.000Z",
    "snapshot_url": "s3://vision/ppe/abc12345.jpg",
    "video_clip_url": "s3://vision/clips/ppe/abc12345.mp4",
    ...
  }
}
```

### 9.4 Alert Messages

```json
{
  "type": "alert",
  "action": "created",
  "data": {
    "alert_id": "alt-xyz789",
    "event_id": "vis-abc12345",
    "severity": "critical",
    "title": "Fall Detected",
    "description": "Person fall detected in Loading Dock A",
    "camera_id": "CAM-001",
    "timestamp": "2026-05-05T14:30:00.000Z"
  }
}
```

### 9.5 Connection Management

```json
// Ping (client -> server)
{ "action": "ping" }

// Pong (server -> client)
{ "type": "pong", "timestamp": "2026-05-05T14:30:00.000Z" }

// Unsubscribe
{ "action": "unsubscribe" }
```

---

## 10. Example Payloads

### 10.1 PPE Violation Event

```json
{
  "specversion": "1.0",
  "id": "evt-ppe123456789",
  "source": "/warehouse/zone-a/CAM-001",
  "type": "vision.ppe_violation",
  "time": "2026-05-05T14:30:00.000Z",
  "datacontenttype": "application/json",
  "subject": "W-1001",
  "analytics_type": "ppe_compliance",
  "severity": "high",
  "camera_id": "CAM-001",
  "data": {
    "event_id": "vis-ppe12345",
    "timestamp": "2026-05-05T14:30:00.000Z",
    "analytics_type": "ppe_compliance",
    "severity": "high",
    "frame": {
      "frame_number": 45892,
      "timestamp": "2026-05-05T14:30:00.000Z",
      "camera": {
        "camera_id": "CAM-001",
        "camera_name": "Loading Dock A",
        "location": {
          "zone_id": "Zone-A",
          "zone_name": "Loading Dock A",
          "floor": 1,
          "building": "Warehouse-1"
        },
        "resolution": [1920, 1080],
        "fps": 30.0
      },
      "processing_time_ms": 23.5
    },
    "confidence": 0.94,
    "snapshot_url": "s3://vision/ppe/ppe12345.jpg",
    "video_clip_url": "s3://vision/clips/ppe/ppe12345.mp4",
    "model_name": "ppe-detection-yolov8",
    "model_version": "8.1.0",
    "compliance": {
      "person_id": "per-abc12345",
      "person_bbox": {
        "x": 245.0,
        "y": 120.0,
        "width": 85.0,
        "height": 210.0,
        "confidence": 0.96
      },
      "track_id": "trk-def456",
      "employee_id": "W-1001",
      "required_ppe": ["hard_hat", "safety_vest", "safety_boots"],
      "detections": [
        {
          "item": "hard_hat",
          "status": "not_worn",
          "confidence": 0.92,
          "bbox": null,
          "required": true,
          "compliant": false
        },
        {
          "item": "safety_vest",
          "status": "worn_correctly",
          "confidence": 0.95,
          "bbox": {
            "x": 250.0,
            "y": 180.0,
            "width": 75.0,
            "height": 90.0,
            "confidence": 0.95
          },
          "required": true,
          "compliant": true
        },
        {
          "item": "safety_boots",
          "status": "worn_correctly",
          "confidence": 0.88,
          "bbox": {
            "x": 260.0,
            "y": 310.0,
            "width": 50.0,
            "height": 30.0,
            "confidence": 0.88
          },
          "required": true,
          "compliant": true
        }
      ],
      "is_compliant": false,
      "missing_items": ["hard_hat"],
      "incorrect_items": [],
      "zone_id": "Z-007",
      "zone_name": "PPE Required Area"
    },
    "is_violation": true,
    "violation_items": ["hard_hat"],
    "alert_triggered": true,
    "notified_parties": ["supervisor", "safety_officer"],
    "repeat_violation": false,
    "violations_today": 1
  },
  "correlation_id": null,
  "track_ids": ["trk-def456"],
  "schema_version": "1.0.0"
}
```

### 10.2 Fall Detection Event

```json
{
  "specversion": "1.0",
  "id": "evt-fall12345678",
  "source": "/warehouse/floor-1/CAM-003",
  "type": "vision.fall_detected",
  "time": "2026-05-05T15:45:30.000Z",
  "datacontenttype": "application/json",
  "subject": "W-1003",
  "analytics_type": "action_recognition",
  "severity": "critical",
  "camera_id": "CAM-003",
  "data": {
    "event_id": "vis-fall5678",
    "timestamp": "2026-05-05T15:45:30.000Z",
    "analytics_type": "action_recognition",
    "severity": "critical",
    "frame": {
      "frame_number": 98234,
      "timestamp": "2026-05-05T15:45:30.000Z",
      "camera": {
        "camera_id": "CAM-003",
        "camera_name": "Warehouse Floor 1",
        "location": {
          "zone_id": "Floor-1",
          "zone_name": "Warehouse Floor 1",
          "floor": 1,
          "building": "Warehouse-1"
        },
        "resolution": [1920, 1080],
        "fps": 30.0
      },
      "processing_time_ms": 18.2
    },
    "confidence": 0.97,
    "snapshot_url": "s3://vision/falls/fall5678.jpg",
    "video_clip_url": "s3://vision/clips/fall5678.mp4",
    "model_name": "fall-detection-v2",
    "model_version": "2.0.1",
    "person": {
      "person_id": "per-bob12345",
      "track_id": "trk-bob789",
      "bbox": {
        "x": 512.0,
        "y": 380.0,
        "width": 180.0,
        "height": 120.0,
        "confidence": 0.94
      },
      "employee_id": "W-1003",
      "name": "Bob Wilson",
      "department": "Receiving",
      "posture": "supine",
      "posture_confidence": 0.91,
      "action": "falling",
      "action_confidence": 0.97,
      "face_visible": true,
      "face_state": "eyes_closed",
      "current_zone": "Floor-1",
      "attributes": {}
    },
    "fall_type": "slip",
    "fall_direction": "backward",
    "impact_severity": "high",
    "pre_fall_action": "walking",
    "pre_fall_posture": "upright",
    "person_moving": false,
    "person_responsive": true,
    "time_on_ground_seconds": 5.2,
    "emergency_alert_sent": true,
    "medical_assistance_needed": true
  },
  "correlation_id": "incident-2026050501",
  "track_ids": ["trk-bob789"],
  "schema_version": "1.0.0"
}
```

### 10.3 Zone Violation Event

```json
{
  "specversion": "1.0",
  "id": "evt-zone12345678",
  "source": "/warehouse/forklift-zone/CAM-007",
  "type": "vision.zone_violation",
  "time": "2026-05-05T10:15:00.000Z",
  "datacontenttype": "application/json",
  "subject": "W-1002",
  "analytics_type": "zone_monitoring",
  "severity": "high",
  "camera_id": "CAM-007",
  "data": {
    "event_id": "vis-zone9876",
    "timestamp": "2026-05-05T10:15:00.000Z",
    "analytics_type": "zone_monitoring",
    "severity": "high",
    "frame": {
      "frame_number": 23456,
      "timestamp": "2026-05-05T10:15:00.000Z",
      "camera": {
        "camera_id": "CAM-007",
        "camera_name": "Forklift Area",
        "location": {
          "zone_id": "Forklift-Zone",
          "zone_name": "Forklift Area",
          "floor": 1,
          "building": "Warehouse-1"
        },
        "resolution": [1920, 1080],
        "fps": 30.0
      },
      "processing_time_ms": 21.3
    },
    "confidence": 0.95,
    "snapshot_url": "s3://vision/zones/zone9876.jpg",
    "video_clip_url": "s3://vision/clips/zone/zone9876.mp4",
    "model_name": "zone-monitor-v2",
    "model_version": "2.0.0",
    "zone_id": "Z-003",
    "zone_name": "Forklift Lane",
    "zone_type": "forklift_path",
    "zone_polygon": {
      "points": [
        {"x": 100, "y": 100},
        {"x": 500, "y": 100},
        {"x": 500, "y": 400},
        {"x": 100, "y": 400}
      ],
      "name": "Forklift Lane A"
    },
    "violation_type": "pedestrian_in_vehicle",
    "violator_type": "person",
    "violator_id": "per-jane456",
    "violator_bbox": {
      "x": 320.0,
      "y": 180.0,
      "width": 75.0,
      "height": 185.0,
      "confidence": 0.93
    },
    "track_id": "trk-jane789",
    "person": {
      "person_id": "per-jane456",
      "track_id": "trk-jane789",
      "bbox": {
        "x": 320.0,
        "y": 180.0,
        "width": 75.0,
        "height": 185.0,
        "confidence": 0.93
      },
      "employee_id": "W-1002",
      "name": "Jane Doe",
      "department": "Shipping",
      "action": "walking",
      "action_confidence": 0.89,
      "speed_mps": 1.2,
      "direction": 45,
      "attributes": {}
    },
    "employee_id": "W-1002",
    "entry_time": "2026-05-05T10:14:45.000Z",
    "duration_seconds": 15.0,
    "alarm_triggered": true,
    "barrier_activated": false
  },
  "correlation_id": null,
  "track_ids": ["trk-jane789"],
  "schema_version": "1.0.0"
}
```

### 10.4 Fatigue Detection Event

```json
{
  "specversion": "1.0",
  "id": "evt-fatigue12345",
  "source": "/warehouse/forklift-zone/CAM-007",
  "type": "vision.fatigue_detected",
  "time": "2026-05-05T16:30:00.000Z",
  "datacontenttype": "application/json",
  "subject": "W-1004",
  "analytics_type": "face_analysis",
  "severity": "high",
  "camera_id": "CAM-007",
  "data": {
    "event_id": "vis-fatigue123",
    "timestamp": "2026-05-05T16:30:00.000Z",
    "analytics_type": "face_analysis",
    "severity": "high",
    "frame": {
      "frame_number": 156789,
      "timestamp": "2026-05-05T16:30:00.000Z",
      "camera": {
        "camera_id": "CAM-007",
        "camera_name": "Forklift Area",
        "resolution": [1920, 1080],
        "fps": 30.0
      },
      "processing_time_ms": 25.1
    },
    "confidence": 0.91,
    "snapshot_url": "s3://vision/fatigue/fatigue123.jpg",
    "video_clip_url": "s3://vision/clips/fatigue/fatigue123.mp4",
    "model_name": "fatigue-detector-v1",
    "model_version": "1.3.0",
    "person": {
      "person_id": "per-alice789",
      "track_id": "trk-alice456",
      "bbox": {
        "x": 400.0,
        "y": 200.0,
        "width": 90.0,
        "height": 220.0,
        "confidence": 0.92
      },
      "employee_id": "W-1004",
      "name": "Alice Brown",
      "department": "Maintenance",
      "face_visible": true,
      "face_state": "yawning",
      "attributes": {}
    },
    "face_state": "yawning",
    "eyes_closed_duration": 3.2,
    "yawn_count_last_5min": 5,
    "head_nod_count": 3,
    "perclos": 35.5,
    "fatigue_level": "high",
    "fatigue_score": 0.78,
    "attention_score": 0.42,
    "distraction_detected": true,
    "looking_at": "down",
    "alert_sound_played": true,
    "vibration_triggered": true
  },
  "correlation_id": null,
  "track_ids": ["trk-alice456"],
  "schema_version": "1.0.0"
}
```

---

## 11. Integration Guidelines

### 11.1 Event Processing Requirements

| Requirement | Value |
|-------------|-------|
| Idempotency Key | `event_id` |
| Max Processing Latency (Critical) | < 100ms |
| Max Processing Latency (High) | < 500ms |
| Max Processing Latency (Other) | < 2000ms |
| Event Deduplication Window | 5 minutes |

### 11.2 Correlation

Events can be correlated using:

| Field | Purpose |
|-------|---------|
| `correlation_id` | Links events to the same incident |
| `track_id` | Links events to the same tracked person |
| `camera_id` + time window | Events from the same camera |

### 11.3 Track ID Lifecycle

```
New detection → trk-{8 hex chars}
   ↓
Tracked across frames (same camera)
   ↓
Lost for > 30 seconds → New track ID assigned
```

### 11.4 Error Handling

| Scenario | Response |
|----------|----------|
| Invalid JSON | Reject, log error |
| Missing required fields | Reject, log error |
| Invalid enum value | Reject, log error |
| Duplicate event_id | Skip processing |
| Video clip unavailable | Process event, retry clip fetch |
| Database write failure | Retry with exponential backoff |

### 11.5 Rate Expectations

| Metric | Expected Range |
|--------|----------------|
| Events per camera per minute | 100-500 |
| Critical events per hour | 0-10 |
| High severity events per hour | 10-100 |
| Total events per day | 100K-1M |

### 11.6 Health Check Endpoint

```
GET /health
```

Response:
```json
{
  "status": "healthy",
  "components": {
    "kafka": "connected",
    "mongodb": "connected",
    "minio": "connected",
    "redis": "connected"
  },
  "cameras_online": 8,
  "cameras_total": 8,
  "events_last_minute": 342
}
```

### 11.7 Authentication

All API endpoints require Bearer token authentication:

```
Authorization: Bearer <token>
```

WebSocket connections require token in query parameter:
```
ws://{host}:8000/ws/vision?token=<token>
```

---

## Appendix A: Complete Enum Reference

### Severity
`critical`, `high`, `medium`, `low`, `info`

### Analytics Types
`action_recognition`, `behavior_analysis`, `ppe_compliance`, `pose_estimation`, `object_detection`, `zone_monitoring`, `crowd_analysis`, `anomaly_detection`, `face_analysis`, `vehicle_detection`

### Human Actions
`standing`, `walking`, `running`, `jumping`, `climbing`, `crawling`, `lifting`, `carrying`, `pushing`, `pulling`, `reaching`, `bending`, `kneeling`, `squatting`, `operating_machine`, `typing`, `writing`, `grabbing`, `holding`, `throwing`, `pointing`, `waving`, `sitting`, `lying_down`, `resting`, `sleeping`, `talking`, `phone_call`, `gesturing`, `falling`, `slipping`, `tripping`, `collapsing`, `eating`, `drinking`, `smoking`, `unknown`

### Human Behaviors
`normal_activity`, `working`, `patrolling`, `inspecting`, `loitering`, `wandering`, `tailgating`, `trespassing`, `unauthorized_access`, `fighting`, `aggressive_gesture`, `throwing_object`, `vandalism`, `distress`, `panic`, `medical_emergency`, `unconscious`, `unsafe_behavior`, `horseplay`, `running_in_restricted`, `improper_lifting`, `fatigue`, `drowsiness`, `distracted`, `idle_extended`, `crowd_forming`, `crowd_dispersing`, `queue_forming`, `gathering`

### Posture Types
`upright`, `slouched`, `bent_forward`, `bent_backward`, `twisted`, `crouched`, `prone`, `supine`, `lateral`, `kneeling`, `sitting_upright`, `sitting_slouched`

### PPE Items
`hard_hat`, `safety_helmet`, `bump_cap`, `safety_vest`, `high_vis_jacket`, `safety_glasses`, `goggles`, `face_shield`, `welding_mask`, `respirator`, `dust_mask`, `n95_mask`, `surgical_mask`, `ear_plugs`, `ear_muffs`, `safety_gloves`, `cut_resistant_gloves`, `chemical_gloves`, `safety_boots`, `steel_toe_shoes`, `safety_harness`, `fall_arrest`, `lab_coat`, `coveralls`, `apron`, `arm_guards`, `knee_pads`

### PPE Status
`worn_correctly`, `worn_incorrectly`, `not_worn`, `partially_visible`, `obstructed`, `unknown`

### Zone Types
`restricted`, `hazardous`, `high_traffic`, `loading_area`, `machine_zone`, `forklift_path`, `pedestrian_only`, `emergency_exit`, `assembly_point`, `no_entry`, `speed_limit`, `ppe_required`, `clean_room`, `cold_storage`

### Zone Violation Types
`unauthorized_entry`, `wrong_direction`, `speeding`, `loitering`, `overcrowding`, `blocking_exit`, `no_ppe`, `vehicle_in_pedestrian`, `pedestrian_in_vehicle`, `tailgating`, `extended_stay`

### Object Classes
`person`, `forklift`, `pallet_jack`, `truck`, `car`, `bicycle`, `pallet`, `box`, `container`, `barrel`, `ladder`, `scaffold`, `tool`, `cart`, `fire_extinguisher`, `spill`, `debris`, `smoke`, `fire`, `phone`, `cigarette`, `food`, `weapon`

### Face States
`eyes_open`, `eyes_closed`, `yawning`, `head_down`, `head_up`, `looking_left`, `looking_right`, `looking_away`, `focused`, `distracted`

### Interaction Types
`person_person`, `person_vehicle`, `person_machine`, `person_object`, `vehicle_vehicle`, `near_miss`, `collision`, `handoff`, `assistance`, `confrontation`

---

*Document Version: 1.0.0*
*Last Updated: May 2026*
*Scope: Vision Analytics Only*
