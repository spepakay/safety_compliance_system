"""
Vision Analytics Event Factory

Generate sample vision analytics events for testing and simulation.
"""

import random
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from uuid import uuid4

from vision_models import (
    # Enums
    Severity, AnalyticsType, HumanAction, HumanBehavior, PostureType,
    PPEItem, PPEStatus, ZoneType, ZoneViolationType, ObjectClass,
    FaceState, InteractionType,
    # Geometry
    Point2D, BoundingBox, Polygon, WorldCoordinates,
    # Pose
    Keypoint, PoseSkeleton,
    # Detection
    CameraSource, FrameInfo, DetectedObject, DetectedPerson,
    PPEDetection, PersonPPECompliance,
    # Events
    ActionRecognitionEvent, BehaviorAnalysisEvent, PPEComplianceEvent,
    PoseEstimationEvent, ZoneViolationEvent, InteractionEvent,
    CrowdAnalysisEvent, FatigueDetectionEvent, ProhibitedItemEvent,
    FallDetectionEvent, VisionAnalyticsSummary, UnifiedVisionEvent,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


# =============================================================================
# SAMPLE DATA
# =============================================================================

CAMERAS = [
    ("CAM-001", "Loading Dock A", "Zone-A"),
    ("CAM-002", "Loading Dock B", "Zone-B"),
    ("CAM-003", "Warehouse Floor 1", "Floor-1"),
    ("CAM-004", "Warehouse Floor 2", "Floor-2"),
    ("CAM-005", "Entrance Gate", "Entrance"),
    ("CAM-006", "Cold Storage", "Cold-Storage"),
    ("CAM-007", "Forklift Area", "Forklift-Zone"),
    ("CAM-008", "Assembly Line", "Assembly"),
]

WORKERS = [
    ("W-1001", "John Smith", "Logistics"),
    ("W-1002", "Jane Doe", "Shipping"),
    ("W-1003", "Bob Wilson", "Receiving"),
    ("W-1004", "Alice Brown", "Maintenance"),
    ("W-1005", "Charlie Davis", "Quality"),
]

ZONES = [
    ("Z-001", "Loading Dock A", ZoneType.LOADING_AREA),
    ("Z-002", "Restricted Storage", ZoneType.RESTRICTED),
    ("Z-003", "Forklift Lane", ZoneType.FORKLIFT_PATH),
    ("Z-004", "Pedestrian Walkway", ZoneType.PEDESTRIAN_ONLY),
    ("Z-005", "Emergency Exit", ZoneType.EMERGENCY_EXIT),
    ("Z-006", "Cold Storage", ZoneType.COLD_STORAGE),
    ("Z-007", "PPE Required Area", ZoneType.PPE_REQUIRED),
]


# =============================================================================
# FACTORY CLASS
# =============================================================================

class VisionEventFactory:
    """Factory for generating vision analytics events."""

    @staticmethod
    def create_camera() -> CameraSource:
        """Create a random camera source."""
        cam_id, cam_name, zone = random.choice(CAMERAS)
        return CameraSource(
            camera_id=cam_id,
            camera_name=cam_name,
            location=WorldCoordinates(
                zone_id=zone,
                zone_name=cam_name,
                floor=random.randint(1, 2),
                building="Warehouse-1",
            ),
            resolution=(1920, 1080),
            fps=30.0,
        )

    @staticmethod
    def create_frame_info(camera: Optional[CameraSource] = None) -> FrameInfo:
        """Create frame information."""
        return FrameInfo(
            frame_number=random.randint(1000, 100000),
            timestamp=utc_now(),
            camera=camera or VisionEventFactory.create_camera(),
            processing_time_ms=random.uniform(15, 50),
        )

    @staticmethod
    def create_bbox(
        x_range: tuple = (100, 800),
        y_range: tuple = (100, 600),
        size_range: tuple = (80, 200),
    ) -> BoundingBox:
        """Create a random bounding box."""
        w = random.uniform(*size_range)
        h = w * random.uniform(1.5, 2.5)  # Person aspect ratio
        return BoundingBox(
            x=random.uniform(*x_range),
            y=random.uniform(*y_range),
            width=w,
            height=h,
            confidence=random.uniform(0.85, 0.99),
        )

    @staticmethod
    def create_keypoint(name: str, x: float, y: float) -> Keypoint:
        """Create a pose keypoint."""
        return Keypoint(
            name=name,
            x=x + random.uniform(-5, 5),
            y=y + random.uniform(-5, 5),
            confidence=random.uniform(0.7, 0.99),
            visible=random.random() > 0.1,
        )

    @staticmethod
    def create_skeleton(bbox: BoundingBox) -> PoseSkeleton:
        """Create a pose skeleton based on bounding box."""
        cx = bbox.x + bbox.width / 2
        cy = bbox.y + bbox.height / 2
        h = bbox.height

        return PoseSkeleton(
            # Head
            nose=VisionEventFactory.create_keypoint("nose", cx, bbox.y + h * 0.05),
            left_eye=VisionEventFactory.create_keypoint("left_eye", cx - 10, bbox.y + h * 0.03),
            right_eye=VisionEventFactory.create_keypoint("right_eye", cx + 10, bbox.y + h * 0.03),
            left_ear=VisionEventFactory.create_keypoint("left_ear", cx - 20, bbox.y + h * 0.05),
            right_ear=VisionEventFactory.create_keypoint("right_ear", cx + 20, bbox.y + h * 0.05),
            # Upper body
            left_shoulder=VisionEventFactory.create_keypoint("left_shoulder", cx - 30, bbox.y + h * 0.15),
            right_shoulder=VisionEventFactory.create_keypoint("right_shoulder", cx + 30, bbox.y + h * 0.15),
            left_elbow=VisionEventFactory.create_keypoint("left_elbow", cx - 40, bbox.y + h * 0.30),
            right_elbow=VisionEventFactory.create_keypoint("right_elbow", cx + 40, bbox.y + h * 0.30),
            left_wrist=VisionEventFactory.create_keypoint("left_wrist", cx - 45, bbox.y + h * 0.40),
            right_wrist=VisionEventFactory.create_keypoint("right_wrist", cx + 45, bbox.y + h * 0.40),
            # Torso
            left_hip=VisionEventFactory.create_keypoint("left_hip", cx - 20, bbox.y + h * 0.50),
            right_hip=VisionEventFactory.create_keypoint("right_hip", cx + 20, bbox.y + h * 0.50),
            # Lower body
            left_knee=VisionEventFactory.create_keypoint("left_knee", cx - 15, bbox.y + h * 0.70),
            right_knee=VisionEventFactory.create_keypoint("right_knee", cx + 15, bbox.y + h * 0.70),
            left_ankle=VisionEventFactory.create_keypoint("left_ankle", cx - 15, bbox.y + h * 0.95),
            right_ankle=VisionEventFactory.create_keypoint("right_ankle", cx + 15, bbox.y + h * 0.95),
        )

    @staticmethod
    def create_detected_person(
        with_identity: bool = False,
        with_skeleton: bool = True,
    ) -> DetectedPerson:
        """Create a detected person."""
        bbox = VisionEventFactory.create_bbox()
        worker = random.choice(WORKERS) if with_identity else None

        return DetectedPerson(
            track_id=f"trk-{uuid4().hex[:6]}",
            bbox=bbox,
            employee_id=worker[0] if worker else None,
            name=worker[1] if worker else None,
            department=worker[2] if worker else None,
            skeleton=VisionEventFactory.create_skeleton(bbox) if with_skeleton else None,
            posture=random.choice(list(PostureType)),
            posture_confidence=random.uniform(0.8, 0.99),
            action=random.choice(list(HumanAction)),
            action_confidence=random.uniform(0.75, 0.95),
            behavior=random.choice([HumanBehavior.NORMAL_ACTIVITY, HumanBehavior.WORKING]),
            behavior_confidence=random.uniform(0.8, 0.95),
            face_visible=random.random() > 0.3,
            face_state=random.choice(list(FaceState)) if random.random() > 0.3 else None,
            speed_mps=random.uniform(0, 2.5),
            direction=random.uniform(0, 359),
            current_zone=random.choice(ZONES)[0],
        )

    @staticmethod
    def create_detected_object(object_class: Optional[ObjectClass] = None) -> DetectedObject:
        """Create a detected object."""
        return DetectedObject(
            class_name=object_class or random.choice([
                ObjectClass.FORKLIFT, ObjectClass.PALLET, ObjectClass.BOX,
                ObjectClass.CART, ObjectClass.LADDER,
            ]),
            bbox=VisionEventFactory.create_bbox(size_range=(100, 300)),
            track_id=f"obj-{uuid4().hex[:6]}",
            velocity=Point2D(x=random.uniform(-50, 50), y=random.uniform(-50, 50)),
            direction=random.uniform(0, 359),
        )

    # =========================================================================
    # EVENT GENERATORS
    # =========================================================================

    @staticmethod
    def create_action_recognition_event(
        action: Optional[HumanAction] = None,
        unsafe: bool = False,
    ) -> ActionRecognitionEvent:
        """Create an action recognition event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        if unsafe:
            action = action or random.choice([
                HumanAction.RUNNING, HumanAction.CLIMBING, HumanAction.JUMPING,
                HumanAction.THROWING, HumanAction.FALLING,
            ])

        action = action or person.action or random.choice(list(HumanAction))

        # Generate video clip for unsafe actions or significant events
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/action/{clip_id}.mp4" if unsafe else (
            f"s3://vision/clips/action/{clip_id}.mp4" if random.random() > 0.7 else None
        )

        return ActionRecognitionEvent(
            analytics_type=AnalyticsType.ACTION_RECOGNITION,
            severity=Severity.HIGH if unsafe else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.85, 0.98),
            snapshot_url=f"s3://vision/snapshots/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="action-recognition-v2",
            model_version="2.3.1",
            person=person,
            action=action,
            action_confidence=random.uniform(0.8, 0.95),
            action_start_time=utc_now() - timedelta(seconds=random.uniform(1, 30)),
            action_duration_seconds=random.uniform(1, 30),
            is_ongoing=random.random() > 0.3,
            is_unsafe=unsafe,
            risk_factors=["running_near_machinery", "no_ppe"] if unsafe else [],
        )

    @staticmethod
    def create_behavior_analysis_event(
        behavior: Optional[HumanBehavior] = None,
        anomaly: bool = False,
    ) -> BehaviorAnalysisEvent:
        """Create a behavior analysis event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        if anomaly:
            behavior = behavior or random.choice([
                HumanBehavior.LOITERING, HumanBehavior.FIGHTING, HumanBehavior.FATIGUE,
                HumanBehavior.DISTRACTED, HumanBehavior.UNSAFE_BEHAVIOR,
            ])

        behavior = behavior or random.choice(list(HumanBehavior))

        # Generate video clip for anomalies or extended behavior patterns
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/behavior/{clip_id}.mp4" if anomaly else (
            f"s3://vision/clips/behavior/{clip_id}.mp4" if random.random() > 0.8 else None
        )

        return BehaviorAnalysisEvent(
            analytics_type=AnalyticsType.BEHAVIOR_ANALYSIS,
            severity=Severity.HIGH if anomaly else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.8, 0.95),
            snapshot_url=f"s3://vision/snapshots/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="behavior-analysis-v1",
            model_version="1.5.0",
            person=person,
            behavior=behavior,
            behavior_confidence=random.uniform(0.75, 0.95),
            behavior_start_time=utc_now() - timedelta(minutes=random.uniform(1, 15)),
            behavior_duration_seconds=random.uniform(60, 900),
            is_anomaly=anomaly,
            anomaly_score=random.uniform(0.7, 0.95) if anomaly else random.uniform(0.1, 0.3),
            pattern_frequency=random.randint(1, 10),
        )

    @staticmethod
    def create_ppe_compliance_event(
        compliant: bool = True,
        missing_items: Optional[List[PPEItem]] = None,
    ) -> PPEComplianceEvent:
        """Create a PPE compliance event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        required_ppe = [PPEItem.HARD_HAT, PPEItem.SAFETY_VEST, PPEItem.SAFETY_BOOTS]

        if not compliant:
            missing_items = missing_items or random.sample(required_ppe, k=random.randint(1, 2))
        else:
            missing_items = []

        detections = []
        for item in required_ppe:
            if item in missing_items:
                status = PPEStatus.NOT_WORN
                is_compliant = False
            else:
                status = PPEStatus.WORN_CORRECTLY
                is_compliant = True

            detections.append(PPEDetection(
                item=item,
                status=status,
                confidence=random.uniform(0.85, 0.98),
                bbox=VisionEventFactory.create_bbox(size_range=(30, 60)) if is_compliant else None,
                required=True,
                compliant=is_compliant,
            ))

        compliance = PersonPPECompliance(
            person_id=person.person_id,
            person_bbox=person.bbox,
            track_id=person.track_id,
            employee_id=person.employee_id,
            required_ppe=required_ppe,
            detections=detections,
            is_compliant=compliant,
            missing_items=missing_items,
            zone_id=person.current_zone,
        )

        # Always generate video clip for PPE violations, occasionally for compliant checks
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/ppe/{clip_id}.mp4" if not compliant else (
            f"s3://vision/clips/ppe/{clip_id}.mp4" if random.random() > 0.9 else None
        )

        return PPEComplianceEvent(
            analytics_type=AnalyticsType.PPE_COMPLIANCE,
            severity=Severity.HIGH if not compliant else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.9, 0.98),
            snapshot_url=f"s3://vision/ppe/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="ppe-detection-yolov8",
            model_version="8.1.0",
            compliance=compliance,
            is_violation=not compliant,
            violation_items=missing_items,
            alert_triggered=not compliant,
            notified_parties=["supervisor", "safety_officer"] if not compliant else [],
            repeat_violation=random.random() < 0.3 if not compliant else False,
            violations_today=random.randint(1, 5) if not compliant else 0,
        )

    @staticmethod
    def create_pose_estimation_event(
        ergonomic_risk: bool = False,
    ) -> PoseEstimationEvent:
        """Create a pose estimation event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_skeleton=True)

        posture = PostureType.BENT_FORWARD if ergonomic_risk else random.choice(list(PostureType))

        # Generate video clip for ergonomic risk assessments
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/pose/{clip_id}.mp4" if ergonomic_risk else (
            f"s3://vision/clips/pose/{clip_id}.mp4" if random.random() > 0.85 else None
        )

        return PoseEstimationEvent(
            analytics_type=AnalyticsType.POSE_ESTIMATION,
            severity=Severity.MEDIUM if ergonomic_risk else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.85, 0.95),
            snapshot_url=f"s3://vision/pose/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="mediapipe-pose",
            model_version="0.10.0",
            person=person,
            skeleton=person.skeleton,
            posture=posture,
            posture_confidence=random.uniform(0.8, 0.95),
            is_ergonomic_risk=ergonomic_risk,
            risk_body_parts=["lower_back", "shoulders"] if ergonomic_risk else [],
            strain_score=random.uniform(0.6, 0.9) if ergonomic_risk else random.uniform(0.1, 0.4),
            joint_angles={
                "left_elbow": random.uniform(30, 150),
                "right_elbow": random.uniform(30, 150),
                "left_knee": random.uniform(90, 180),
                "right_knee": random.uniform(90, 180),
                "trunk_flexion": random.uniform(0, 60) if ergonomic_risk else random.uniform(0, 20),
            },
            rula_score=random.randint(5, 7) if ergonomic_risk else random.randint(1, 3),
            reba_score=random.randint(8, 12) if ergonomic_risk else random.randint(1, 4),
        )

    @staticmethod
    def create_zone_violation_event(
        violation_type: Optional[ZoneViolationType] = None,
    ) -> ZoneViolationEvent:
        """Create a zone violation event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)
        zone = random.choice(ZONES)

        violation_type = violation_type or random.choice(list(ZoneViolationType))

        # Always generate video clip for zone violations (high severity events)
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/zone/{clip_id}.mp4"

        return ZoneViolationEvent(
            analytics_type=AnalyticsType.ZONE_MONITORING,
            severity=Severity.HIGH,
            frame=frame,
            confidence=random.uniform(0.9, 0.98),
            snapshot_url=f"s3://vision/zones/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="zone-monitor-v2",
            model_version="2.0.0",
            zone_id=zone[0],
            zone_name=zone[1],
            zone_type=zone[2],
            zone_polygon=Polygon(points=[
                Point2D(x=100, y=100),
                Point2D(x=500, y=100),
                Point2D(x=500, y=400),
                Point2D(x=100, y=400),
            ]),
            violation_type=violation_type,
            violator_type=ObjectClass.PERSON,
            violator_id=person.person_id,
            violator_bbox=person.bbox,
            track_id=person.track_id,
            person=person,
            employee_id=person.employee_id,
            entry_time=utc_now() - timedelta(seconds=random.uniform(5, 120)),
            duration_seconds=random.uniform(5, 120),
            alarm_triggered=True,
        )

    @staticmethod
    def create_interaction_event(
        dangerous: bool = False,
        near_miss: bool = False,
    ) -> InteractionEvent:
        """Create a human-object interaction event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)
        obj = VisionEventFactory.create_detected_object(ObjectClass.FORKLIFT)

        interaction_type = InteractionType.NEAR_MISS if near_miss else (
            InteractionType.COLLISION if dangerous else InteractionType.PERSON_VEHICLE
        )

        return InteractionEvent(
            analytics_type=AnalyticsType.ANOMALY_DETECTION,
            severity=Severity.CRITICAL if dangerous else (Severity.HIGH if near_miss else Severity.INFO),
            frame=frame,
            confidence=random.uniform(0.85, 0.95),
            snapshot_url=f"s3://vision/interactions/{uuid4().hex[:8]}.jpg",
            video_clip_url=f"s3://vision/clips/{uuid4().hex[:8]}.mp4" if dangerous or near_miss else None,
            model_name="interaction-detector-v1",
            model_version="1.2.0",
            interaction_type=interaction_type,
            subject=person,
            target=obj,
            distance_pixels=random.uniform(20, 200),
            distance_meters=random.uniform(0.5, 5),
            is_dangerous=dangerous,
            collision_risk=random.uniform(0.7, 0.95) if dangerous or near_miss else random.uniform(0.1, 0.3),
            time_to_collision=random.uniform(0.5, 3) if dangerous else None,
            is_near_miss=near_miss,
            is_incident=dangerous,
        )

    @staticmethod
    def create_crowd_analysis_event(
        overcrowded: bool = False,
    ) -> CrowdAnalysisEvent:
        """Create a crowd analysis event."""
        frame = VisionEventFactory.create_frame_info()
        zone = random.choice(ZONES)

        max_capacity = 25
        person_count = random.randint(30, 45) if overcrowded else random.randint(5, 15)
        occupancy_pct = (person_count / max_capacity) * 100  # Can exceed 100% when overcrowded

        # Generate video clip for overcrowding situations
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/crowd/{clip_id}.mp4" if overcrowded else (
            f"s3://vision/clips/crowd/{clip_id}.mp4" if random.random() > 0.85 else None
        )

        return CrowdAnalysisEvent(
            analytics_type=AnalyticsType.CROWD_ANALYSIS,
            severity=Severity.HIGH if overcrowded else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.9, 0.98),
            snapshot_url=f"s3://vision/crowd/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="crowd-density-v2",
            model_version="2.1.0",
            zone_id=zone[0],
            zone_name=zone[1],
            person_count=person_count,
            density_per_sqm=person_count / 100,
            max_capacity=max_capacity,
            occupancy_percentage=occupancy_pct,
            avg_speed_mps=random.uniform(0.5, 1.5),
            primary_direction=random.uniform(0, 359),
            flow_rate_ppm=random.uniform(5, 20),
            is_overcrowded=overcrowded,
            is_bottleneck=overcrowded and random.random() > 0.5,
            queue_detected=random.random() > 0.7,
            queue_length=random.randint(5, 15) if random.random() > 0.7 else None,
        )

    @staticmethod
    def create_fatigue_detection_event(
        fatigued: bool = True,
    ) -> FatigueDetectionEvent:
        """Create a fatigue detection event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        face_state = random.choice([FaceState.EYES_CLOSED, FaceState.YAWNING, FaceState.HEAD_DOWN]) if fatigued else FaceState.EYES_OPEN

        # Always generate video clip for fatigue detection (critical safety concern)
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/fatigue/{clip_id}.mp4" if fatigued else (
            f"s3://vision/clips/fatigue/{clip_id}.mp4" if random.random() > 0.9 else None
        )

        return FatigueDetectionEvent(
            analytics_type=AnalyticsType.FACE_ANALYSIS,
            severity=Severity.HIGH if fatigued else Severity.INFO,
            frame=frame,
            confidence=random.uniform(0.85, 0.95),
            snapshot_url=f"s3://vision/fatigue/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="fatigue-detector-v1",
            model_version="1.3.0",
            person=person,
            face_state=face_state,
            eyes_closed_duration=random.uniform(2, 5) if fatigued else random.uniform(0.1, 0.5),
            yawn_count_last_5min=random.randint(3, 8) if fatigued else random.randint(0, 1),
            head_nod_count=random.randint(2, 6) if fatigued else 0,
            perclos=random.uniform(30, 60) if fatigued else random.uniform(5, 15),
            fatigue_level=Severity.HIGH if fatigued else Severity.LOW,
            fatigue_score=random.uniform(0.7, 0.95) if fatigued else random.uniform(0.1, 0.3),
            attention_score=random.uniform(0.3, 0.5) if fatigued else random.uniform(0.8, 0.95),
            distraction_detected=fatigued,
            looking_at="down" if fatigued else "forward",
            alert_sound_played=fatigued,
            vibration_triggered=fatigued and random.random() > 0.5,
        )

    @staticmethod
    def create_prohibited_item_event(
        item: Optional[ObjectClass] = None,
    ) -> ProhibitedItemEvent:
        """Create a prohibited item detection event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        item = item or random.choice([ObjectClass.PHONE, ObjectClass.CIGARETTE, ObjectClass.FOOD])

        activity_map = {
            ObjectClass.PHONE: HumanAction.PHONE_CALL,
            ObjectClass.CIGARETTE: HumanAction.SMOKING,
            ObjectClass.FOOD: HumanAction.EATING,
        }

        # Always generate video clip for prohibited items (policy violation evidence)
        clip_id = uuid4().hex[:8]
        video_clip_url = f"s3://vision/clips/prohibited/{clip_id}.mp4"

        return ProhibitedItemEvent(
            analytics_type=AnalyticsType.OBJECT_DETECTION,
            severity=Severity.MEDIUM,
            frame=frame,
            confidence=random.uniform(0.85, 0.95),
            snapshot_url=f"s3://vision/prohibited/{uuid4().hex[:8]}.jpg",
            video_clip_url=video_clip_url,
            model_name="prohibited-items-v1",
            model_version="1.1.0",
            person=person,
            item_class=item,
            item_bbox=VisionEventFactory.create_bbox(size_range=(20, 50)),
            item_confidence=random.uniform(0.8, 0.95),
            activity=activity_map.get(item),
            zone_id=person.current_zone,
            zone_policy="No phones/smoking/eating in work area",
        )

    @staticmethod
    def create_fall_detection_event() -> FallDetectionEvent:
        """Create a fall detection event."""
        frame = VisionEventFactory.create_frame_info()
        person = VisionEventFactory.create_detected_person(with_identity=True)

        return FallDetectionEvent(
            analytics_type=AnalyticsType.ACTION_RECOGNITION,
            severity=Severity.CRITICAL,
            frame=frame,
            confidence=random.uniform(0.9, 0.98),
            snapshot_url=f"s3://vision/falls/{uuid4().hex[:8]}.jpg",
            video_clip_url=f"s3://vision/clips/{uuid4().hex[:8]}.mp4",
            model_name="fall-detection-v2",
            model_version="2.0.1",
            person=person,
            fall_type=random.choice(["slip", "trip", "collapse", "faint"]),
            fall_direction=random.choice(["forward", "backward", "sideways"]),
            impact_severity=random.choice([Severity.HIGH, Severity.CRITICAL]),
            pre_fall_action=random.choice([HumanAction.WALKING, HumanAction.RUNNING, HumanAction.CLIMBING]),
            pre_fall_posture=PostureType.UPRIGHT,
            person_moving=random.random() > 0.3,
            person_responsive=random.random() > 0.2,
            time_on_ground_seconds=random.uniform(2, 30),
            emergency_alert_sent=True,
            medical_assistance_needed=random.random() > 0.5,
        )


# =============================================================================
# DEMONSTRATION
# =============================================================================

def generate_sample_vision_events():
    """Generate one sample event of each type."""
    factory = VisionEventFactory()

    events = {
        "action_recognition": factory.create_action_recognition_event(),
        "unsafe_action": factory.create_action_recognition_event(unsafe=True),
        "behavior_analysis": factory.create_behavior_analysis_event(),
        "anomalous_behavior": factory.create_behavior_analysis_event(anomaly=True),
        "ppe_compliant": factory.create_ppe_compliance_event(compliant=True),
        "ppe_violation": factory.create_ppe_compliance_event(compliant=False),
        "pose_estimation": factory.create_pose_estimation_event(),
        "ergonomic_risk": factory.create_pose_estimation_event(ergonomic_risk=True),
        "zone_violation": factory.create_zone_violation_event(),
        "near_miss": factory.create_interaction_event(near_miss=True),
        "crowd_normal": factory.create_crowd_analysis_event(),
        "overcrowding": factory.create_crowd_analysis_event(overcrowded=True),
        "fatigue_detected": factory.create_fatigue_detection_event(fatigued=True),
        "prohibited_item": factory.create_prohibited_item_event(),
        "fall_detected": factory.create_fall_detection_event(),
    }

    return events


if __name__ == "__main__":
    import json

    print("=" * 80)
    print("VISION ANALYTICS SAMPLE EVENTS")
    print("=" * 80)

    events = generate_sample_vision_events()

    for name, event in events.items():
        print(f"\n{'─' * 40}")
        print(f"EVENT: {name.upper()}")
        print(f"TYPE: {event.analytics_type.value}")
        print(f"SEVERITY: {event.severity.value}")
        print(f"{'─' * 40}")
        # Print truncated JSON
        json_str = json.dumps(event.model_dump(mode='json'), indent=2, default=str)
        if len(json_str) > 800:
            print(json_str[:800] + "\n... (truncated)")
        else:
            print(json_str)
