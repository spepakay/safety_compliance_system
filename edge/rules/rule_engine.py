"""
Rule Engine Module
Core rule evaluation with temporal smoothing and multi-condition support
"""
import logging
import time
from typing import List, Dict, Optional, Set, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
from collections import defaultdict
import threading

from .zone_rules import ZoneManager, Zone, ZoneViolation
from .schedule_rules import ScheduleManager
from .proximity_rules import ProximityDetector, ProximityEvent, ProximityAlertLevel
from .cooldown_manager import CooldownManager

logger = logging.getLogger(__name__)


class RuleSeverity(str, Enum):
    """Rule severity levels"""
    CRITICAL = 'critical'
    HIGH = 'high'
    MEDIUM = 'medium'
    LOW = 'low'
    INFO = 'info'


class ConditionType(str, Enum):
    """Condition types for rules"""
    PPE_MISSING = 'ppe_missing'
    PROXIMITY = 'proximity'
    ZONE_ENTRY = 'zone_entry'
    ZONE_EXIT = 'zone_exit'
    VEHICLE_IN_ZONE = 'vehicle_in_zone'
    ACTION_DETECTED = 'action_detected'
    SMOKE_FIRE = 'smoke_fire'
    SPEED_LIMIT = 'speed_limit'
    CUSTOM = 'custom'
    # Food inspection conditions
    GLOVES_MISSING = 'gloves_missing'
    FOOD_HANDLING = 'food_handling'
    HAND_WASHING = 'hand_washing'
    FOOD_CONTAMINATION = 'food_contamination'


@dataclass
class RuleCondition:
    """A single rule condition"""
    type: ConditionType
    parameters: Dict = field(default_factory=dict)

    # For PPE_MISSING: {'items': ['hardhat', 'vest']}
    # For PROXIMITY: {'vehicle_classes': ['forklift'], 'distance_meters': 3.0}
    # For ZONE_ENTRY: {'zone_ids': ['restricted_1']}
    # For ACTION_DETECTED: {'actions': ['running', 'climbing']}


@dataclass
class Rule:
    """A safety rule definition"""
    id: str
    name: str
    conditions: List[RuleCondition]
    severity: RuleSeverity = RuleSeverity.MEDIUM
    zone_ids: List[str] = field(default_factory=list)  # Empty = applies everywhere
    schedule_id: Optional[str] = None  # None = always active
    cooldown_seconds: float = 300.0
    confidence_threshold: float = 0.7
    temporal_smoothing_frames: int = 5
    enabled: bool = True
    description: Optional[str] = None
    tags: List[str] = field(default_factory=list)

    # Action to take when rule triggers
    auto_acknowledge: bool = False
    notification_channels: List[str] = field(default_factory=lambda: ['dashboard', 'api'])


@dataclass
class RuleViolation:
    """A rule violation event"""
    rule_id: str
    rule_name: str
    severity: RuleSeverity
    track_ids: List[int]
    bboxes: List[List[float]]
    zone_id: Optional[str]
    confidence: float
    details: Dict
    timestamp: float = field(default_factory=time.time)
    frame_id: Optional[int] = None

    def to_dict(self) -> Dict:
        return {
            'rule_id': self.rule_id,
            'rule_name': self.rule_name,
            'severity': self.severity.value,
            'track_ids': self.track_ids,
            'bboxes': self.bboxes,
            'zone_id': self.zone_id,
            'confidence': self.confidence,
            'details': self.details,
            'timestamp': self.timestamp,
            'frame_id': self.frame_id
        }


class TemporalSmoother:
    """Temporal smoothing for detection consistency"""

    def __init__(self, window_size: int = 5, threshold: float = 0.6):
        """
        Initialize temporal smoother

        Args:
            window_size: Number of frames to consider
            threshold: Fraction of frames where condition must be true
        """
        self.window_size = window_size
        self.threshold = threshold

        # History: (track_id, rule_id) -> list of bool (condition met)
        self._history: Dict[tuple, List[bool]] = defaultdict(list)
        self._lock = threading.Lock()

    def update(self, track_id: int, rule_id: str, condition_met: bool) -> bool:
        """
        Update history and return smoothed result

        Args:
            track_id: Object track ID
            rule_id: Rule identifier
            condition_met: Whether condition was met in current frame

        Returns:
            True if condition is consistently met (passes smoothing)
        """
        key = (track_id, rule_id)

        with self._lock:
            history = self._history[key]
            history.append(condition_met)

            # Keep only recent frames
            if len(history) > self.window_size:
                self._history[key] = history[-self.window_size:]
                history = self._history[key]

            # Calculate consistency
            if len(history) < self.window_size:
                # Not enough history, require condition to be met
                return condition_met

            consistency = sum(history) / len(history)
            return consistency >= self.threshold

    def cleanup_track(self, track_id: int):
        """Remove history for a track"""
        with self._lock:
            keys_to_remove = [k for k in self._history if k[0] == track_id]
            for key in keys_to_remove:
                del self._history[key]

    def cleanup_stale_tracks(self, active_track_ids: Set[int]):
        """Remove history for tracks that are no longer active"""
        with self._lock:
            stale = [k for k in self._history if k[0] not in active_track_ids]
            for key in stale:
                del self._history[key]

    def reset(self):
        """Reset all history"""
        with self._lock:
            self._history.clear()


class RuleEngine:
    """
    Core rule engine for safety compliance
    Evaluates rules against detections with temporal smoothing
    """

    def __init__(self,
                 rules: Optional[List[Rule]] = None,
                 zone_manager: Optional[ZoneManager] = None,
                 schedule_manager: Optional[ScheduleManager] = None,
                 proximity_detector: Optional[ProximityDetector] = None,
                 cooldown_manager: Optional[CooldownManager] = None,
                 default_temporal_smoothing: int = 5):
        """
        Initialize rule engine

        Args:
            rules: List of rule definitions
            zone_manager: Zone manager for spatial rules
            schedule_manager: Schedule manager for time-based rules
            proximity_detector: Proximity detector for distance rules
            cooldown_manager: Cooldown manager for alert throttling
            default_temporal_smoothing: Default smoothing window size
        """
        self.rules: Dict[str, Rule] = {}
        if rules:
            for rule in rules:
                self.rules[rule.id] = rule

        self.zone_manager = zone_manager or ZoneManager()
        self.schedule_manager = schedule_manager or ScheduleManager()
        self.proximity_detector = proximity_detector
        self.cooldown_manager = cooldown_manager or CooldownManager()

        # Temporal smoothing per rule
        self._smoothers: Dict[str, TemporalSmoother] = {}
        self.default_temporal_smoothing = default_temporal_smoothing

        # Custom condition handlers
        self._custom_handlers: Dict[str, Callable] = {}

        # Frame counter
        self._frame_id = 0

        logger.info(f"Rule engine initialized with {len(self.rules)} rules")

    def add_rule(self, rule: Rule):
        """Add or update a rule"""
        self.rules[rule.id] = rule

        # Create smoother for this rule
        self._smoothers[rule.id] = TemporalSmoother(
            window_size=rule.temporal_smoothing_frames,
            threshold=0.6
        )

        # Set rule-specific cooldown
        self.cooldown_manager.set_rule_cooldown(rule.id, rule.cooldown_seconds)

        logger.info(f"Rule added/updated: {rule.id} ({rule.name})")

    def remove_rule(self, rule_id: str):
        """Remove a rule"""
        if rule_id in self.rules:
            del self.rules[rule_id]
            if rule_id in self._smoothers:
                del self._smoothers[rule_id]
            logger.info(f"Rule removed: {rule_id}")

    def register_custom_handler(self, condition_type: str, handler: Callable):
        """
        Register a custom condition handler

        Args:
            condition_type: Condition type string
            handler: Function(detection, condition, context) -> bool
        """
        self._custom_handlers[condition_type] = handler
        logger.info(f"Custom handler registered: {condition_type}")

    def evaluate(self,
                detections: List[Dict],
                frame_size: Optional[tuple] = None,
                detected_ppe: Optional[Dict[int, Set[str]]] = None,
                detected_actions: Optional[Dict[int, List[str]]] = None,
                smoke_fire_alerts: Optional[List[Dict]] = None,
                context: Optional[Dict] = None) -> List[RuleViolation]:
        """
        Evaluate all rules against current detections

        Args:
            detections: List of detections with track_id, bbox, class_name
            frame_size: (width, height) of frame
            detected_ppe: Dict mapping track_id to detected PPE items
            detected_actions: Dict mapping track_id to detected actions
            smoke_fire_alerts: List of smoke/fire detection alerts
            context: Additional context for custom handlers

        Returns:
            List of rule violations
        """
        logger.info(f"[RULE_ENGINE] evaluate() called: frame_id={self._frame_id+1}, detections={len(detections)}, rules={len(self.rules)}")
        self._frame_id += 1
        violations = []
        context = context or {}

        # Separate persons and vehicles
        persons = [d for d in detections if d.get('class_name', '').lower() == 'person']
        vehicles = [d for d in detections if d.get('vehicle_type')]
        logger.info(f"[RULE_ENGINE] Separated: {len(persons)} persons, {len(vehicles)} vehicles")

        # Evaluate each rule
        rule_count = 0
        for rule in self.rules.values():
            rule_count += 1
            logger.info(f"[RULE_ENGINE] Evaluating rule {rule_count}/{len(self.rules)}: {rule.id} ({rule.name})")
            if not rule.enabled:
                logger.info(f"[RULE_ENGINE] Rule {rule.id} is disabled, skipping")
                continue

            # Check schedule
            if rule.schedule_id:
                logger.info(f"[RULE_ENGINE] Checking schedule for rule {rule.id}")
                if not self.schedule_manager.is_schedule_active(rule.schedule_id):
                    logger.info(f"[RULE_ENGINE] Schedule not active for rule {rule.id}, skipping")
                    continue

            # Evaluate rule for each relevant detection
            logger.info(f"[RULE_ENGINE] Calling _evaluate_rule for {rule.id}")
            rule_violations = self._evaluate_rule(
                rule=rule,
                persons=persons,
                vehicles=vehicles,
                detections=detections,
                frame_size=frame_size,
                detected_ppe=detected_ppe,
                detected_actions=detected_actions,
                smoke_fire_alerts=smoke_fire_alerts,
                context=context
            )
            logger.info(f"[RULE_ENGINE] Rule {rule.id} returned {len(rule_violations)} violations")
            violations.extend(rule_violations)

        logger.info(f"[RULE_ENGINE] evaluate() returning {len(violations)} total violations")
        return violations
    
    def evaluate_food_inspection(self,
                                 hands: List[Dict],
                                 food_objects: List[Dict],
                                 glove_detections: List[Dict],
                                 frame_size: Optional[tuple] = None) -> List[RuleViolation]:
        """
        Evaluate food inspection rules
        
        Args:
            hands: List of detected/tracked hands with track_id, bbox
            food_objects: List of detected food objects with bbox, class
            glove_detections: List of glove detection results with bbox, has_gloves, confidence
            frame_size: (width, height) of frame
        
        Returns:
            List of rule violations
        """
        self._frame_id += 1
        violations = []
        
        # Create a mapping of hand bbox to glove detection
        glove_map = {}
        for glove_det in glove_detections:
            bbox = tuple(glove_det['bbox'])
            glove_map[bbox] = glove_det
        
        # Evaluate each rule
        for rule in self.rules.values():
            if not rule.enabled:
                continue
            
            # Check schedule
            if rule.schedule_id:
                if not self.schedule_manager.is_schedule_active(rule.schedule_id):
                    continue
            
            # Evaluate rule for each hand
            for hand in hands:
                track_id = hand.get('track_id', -1)
                if track_id <= 0:
                    continue
                
                hand_bbox = tuple(hand.get('bbox', []))
                glove_info = glove_map.get(hand_bbox, {})
                has_gloves = glove_info.get('has_gloves', False)
                
                # Check all conditions
                all_conditions_met = True
                violation_details = {}
                
                for condition in rule.conditions:
                    condition_met = False
                    
                    if condition.type == ConditionType.GLOVES_MISSING:
                        # Check if gloves are required but missing
                        required_zones = condition.parameters.get('zones', [])
                        in_required_zone = False
                        
                        if required_zones:
                            # Check if hand is in a required zone (simplified - would need zone manager)
                            in_required_zone = True  # Placeholder
                        
                        if in_required_zone and not has_gloves:
                            condition_met = True
                            violation_details['gloves_missing'] = True
                            violation_details['glove_confidence'] = glove_info.get('confidence', 0.0)
                    
                    elif condition.type == ConditionType.FOOD_HANDLING:
                        # Check if hand is near food objects
                        hand_center = self._get_bbox_center(hand.get('bbox', []))
                        min_distance = condition.parameters.get('max_distance_pixels', 50)
                        
                        for food_obj in food_objects:
                            food_center = self._get_bbox_center(food_obj.get('bbox', []))
                            distance = self._calculate_distance(hand_center, food_center)
                            
                            if distance < min_distance:
                                condition_met = True
                                violation_details['food_handling'] = True
                                violation_details['food_class'] = food_obj.get('class', 'unknown')
                                violation_details['distance'] = distance
                                break
                    
                    elif condition.type == ConditionType.HAND_WASHING:
                        # Check if hand washing is required (would need temporal tracking)
                        # Placeholder for hand washing detection
                        required_duration = condition.parameters.get('required_duration_seconds', 20)
                        violation_details['hand_washing_required'] = True
                    
                    elif condition.type == ConditionType.FOOD_CONTAMINATION:
                        # Check for potential contamination scenarios
                        # E.g., bare hand touching food
                        if not has_gloves:
                            # Check if hand is touching food
                            hand_center = self._get_bbox_center(hand.get('bbox', []))
                            for food_obj in food_objects:
                                food_bbox = food_obj.get('bbox', [])
                                if self._bbox_overlap(hand.get('bbox', []), food_bbox):
                                    condition_met = True
                                    violation_details['food_contamination'] = True
                                    violation_details['food_class'] = food_obj.get('class', 'unknown')
                                    break
                    
                    if not condition_met:
                        all_conditions_met = False
                        break
                
                # Apply temporal smoothing
                if all_conditions_met:
                    smoother = self._smoothers.get(rule.id)
                    if smoother:
                        smoothed = smoother.update(track_id, rule.id, True)
                        if not smoothed:
                            continue  # Not consistent enough
                    else:
                        # Create smoother if it doesn't exist
                        smoother = TemporalSmoother(
                            window_size=rule.temporal_smoothing_frames,
                            threshold=0.6
                        )
                        self._smoothers[rule.id] = smoother
                        smoothed = smoother.update(track_id, rule.id, True)
                        if not smoothed:
                            continue
                    
                    # Check cooldown (returns True if alert is allowed, False if suppressed)
                    if not self.cooldown_manager.check_and_start_cooldown(track_id, rule.id):
                        continue
                    
                    # Create violation
                    violation = RuleViolation(
                        rule_id=rule.id,
                        rule_name=rule.name,
                        severity=rule.severity,
                        track_ids=[track_id],
                        bboxes=[hand.get('bbox', [])],
                        zone_id=None,  # Could be determined from zone manager
                        confidence=glove_info.get('confidence', 1.0),
                        details=violation_details,
                        frame_id=self._frame_id
                    )
                    
                    violations.append(violation)
        
        return violations
    
    def _get_bbox_center(self, bbox: List[float]) -> tuple:
        """Get center point of bounding box"""
        if len(bbox) >= 4:
            return ((bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2)
        return (0, 0)
    
    def _calculate_distance(self, point1: tuple, point2: tuple) -> float:
        """Calculate Euclidean distance between two points"""
        return ((point1[0] - point2[0])**2 + (point1[1] - point2[1])**2)**0.5
    
    def _bbox_overlap(self, bbox1: List[float], bbox2: List[float]) -> bool:
        """Check if two bounding boxes overlap"""
        if len(bbox1) < 4 or len(bbox2) < 4:
            return False
        
        x1_min, y1_min, x1_max, y1_max = bbox1[0], bbox1[1], bbox1[2], bbox1[3]
        x2_min, y2_min, x2_max, y2_max = bbox2[0], bbox2[1], bbox2[2], bbox2[3]
        
        return not (x1_max < x2_min or x2_max < x1_min or y1_max < y2_min or y2_max < y1_min)

    def _evaluate_rule(self,
                      rule: Rule,
                      persons: List[Dict],
                      vehicles: List[Dict],
                      detections: List[Dict],
                      frame_size: Optional[tuple],
                      detected_ppe: Optional[Dict[int, Set[str]]],
                      detected_actions: Optional[Dict[int, List[str]]],
                      smoke_fire_alerts: Optional[List[Dict]],
                      context: Dict) -> List[RuleViolation]:
        """Evaluate a single rule"""
        logger.info(f"[RULE_ENGINE] _evaluate_rule() called for rule {rule.id} with {len(rule.conditions)} conditions")
        violations = []
        logger.info(f"[RULE_ENGINE] _evaluate_rule() called for rule {rule.id} with {(rule.conditions)} conditions, sai")

        for cond_idx, condition in enumerate(rule.conditions):
            logger.info(f"[RULE_ENGINE] Evaluating condition {cond_idx+1}/{len(rule.conditions)}: {condition.type}")
            try:
                cond_violations = self._evaluate_condition(
                    rule=rule,
                    condition=condition,
                    persons=persons,
                    vehicles=vehicles,
                    detections=detections,
                    frame_size=frame_size,
                    detected_ppe=detected_ppe,
                    detected_actions=detected_actions,
                    smoke_fire_alerts=smoke_fire_alerts,
                    context=context
                )
                logger.info(f"[RULE_ENGINE] Condition {cond_idx+1} returned {len(cond_violations)} violations")
                violations.extend(cond_violations)
            except Exception as e:
                logger.error(f"[RULE_ENGINE] Error evaluating condition {cond_idx+1}: {e}", exc_info=True)
                # Continue with next condition

        logger.info(f"[RULE_ENGINE] _evaluate_rule() returning {len(violations)} violations for rule {rule.id}")
        return violations

    def _evaluate_condition(self,
                           rule: Rule,
                           condition: RuleCondition,
                           persons: List[Dict],
                           vehicles: List[Dict],
                           detections: List[Dict],
                           frame_size: Optional[tuple],
                           detected_ppe: Optional[Dict[int, Set[str]]],
                           detected_actions: Optional[Dict[int, List[str]]],
                           smoke_fire_alerts: Optional[List[Dict]],
                           context: Dict) -> List[RuleViolation]:
        """Evaluate a single condition"""
        violations = []

        if condition.type == ConditionType.PPE_MISSING:
            violations = self._check_ppe_condition(
                rule, condition, persons, frame_size, detected_ppe
            )

        elif condition.type == ConditionType.PROXIMITY:
            violations = self._check_proximity_condition(
                rule, condition, persons, vehicles, frame_size
            )

        elif condition.type == ConditionType.ZONE_ENTRY:
            violations = self._check_zone_entry_condition(
                rule, condition, detections, frame_size
            )

        elif condition.type == ConditionType.VEHICLE_IN_ZONE:
            violations = self._check_vehicle_zone_condition(
                rule, condition, vehicles, frame_size
            )

        elif condition.type == ConditionType.ACTION_DETECTED:
            violations = self._check_action_condition(
                rule, condition, persons, detected_actions
            )

        elif condition.type == ConditionType.SMOKE_FIRE:
            violations = self._check_smoke_fire_condition(
                rule, condition, smoke_fire_alerts
            )

        elif condition.type == ConditionType.CUSTOM:
            handler = self._custom_handlers.get(condition.parameters.get('handler'))
            if handler:
                violations = handler(rule, condition, detections, context)

        return violations

    def _check_ppe_condition(self,
                            rule: Rule,
                            condition: RuleCondition,
                            persons: List[Dict],
                            frame_size: Optional[tuple],
                            detected_ppe: Optional[Dict[int, Set[str]]]) -> List[RuleViolation]:
        """Check PPE missing condition"""
        logger.info(f"[RULE_ENGINE] _check_ppe_condition() called for rule {rule.id}, {len(persons)} persons")
        violations = []
        required_items = set(condition.parameters.get('items', []))

        if not required_items or detected_ppe is None:
            logger.info(f"[RULE_ENGINE] _check_ppe_condition() returning early: required_items={required_items}, detected_ppe={detected_ppe is not None}")
            return violations

        logger.info(f"[RULE_ENGINE] Checking {len(persons)} persons for missing PPE: {required_items}")
        for person_idx, person in enumerate(persons):
            track_id = person.get('track_id', -1)
            bbox = person.get('bbox', [])
            confidence = person.get('confidence', 0.0)

            if confidence < rule.confidence_threshold:
                continue

            # Check if person is in rule's zones (if specified)
            if rule.zone_ids:
                logger.info(f"[RULE_ENGINE] Checking zones for person {person_idx+1}, track_id={track_id}")
                try:
                    person_zones = self.zone_manager.get_zones_for_bbox(bbox, frame_size)
                    logger.info(f"[RULE_ENGINE] Person {person_idx+1} is in {len(person_zones)} zones")
                    person_zone_ids = [z.id for z in person_zones]
                    logger.info(f"[RULE_ENGINE] Person {person_idx+1} has zones: {person_zone_ids}")
                    if not any(z in rule.zone_ids for z in person_zone_ids):
                        continue
                    zone_id = next((z for z in person_zone_ids if z in rule.zone_ids), None)
                except Exception as e:
                    logger.error(f"[RULE_ENGINE] Error checking zones for person {person_idx+1}: {e}", exc_info=True)
                    continue
            else:
                zone_id = None

            # Check PPE
            person_ppe = detected_ppe.get(track_id, set())
            missing = required_items - person_ppe

            if missing:
                # Apply temporal smoothing
                smoother = self._smoothers.get(rule.id)
                if smoother:
                    logger.info(f"[RULE_ENGINE] Applying temporal smoothing for person {person_idx+1}, track_id={track_id}")
                    condition_met = len(missing) > 0
                    if not smoother.update(track_id, rule.id, condition_met):
                        logger.info(f"[RULE_ENGINE] Temporal smoothing filtered out violation for person {person_idx+1}")
                        continue

                # Check cooldown
                logger.info(f"[RULE_ENGINE] Checking cooldown for person {person_idx+1}, track_id={track_id}, rule={rule.id}")
                try:
                    cooldown_allowed = self.cooldown_manager.check_and_start_cooldown(track_id, rule.id)
                    #cooldown_allowed = True
                    logger.info(f"[RULE_ENGINE] Cooldown check returned: {cooldown_allowed}")
                    if not cooldown_allowed:
                        logger.info(f"[RULE_ENGINE] Cooldown filtered out violation for person {person_idx+1}")
                        continue
                except Exception as e:
                    logger.error(f"[RULE_ENGINE] Error checking cooldown for person {person_idx+1}: {e}", exc_info=True)
                    # Continue without cooldown check
                    pass

                logger.info(f"[RULE_ENGINE] Creating violation for person {person_idx+1}, track_id={track_id}, missing={missing}")
                violations.append(RuleViolation(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    track_ids=[track_id],
                    bboxes=[bbox],
                    zone_id=zone_id,
                    confidence=confidence,
                    details={
                        'missing_ppe': list(missing),
                        'detected_ppe': list(person_ppe),
                        'required_ppe': list(required_items)
                    },
                    frame_id=self._frame_id
                ))

        logger.info(f"[RULE_ENGINE] _check_ppe_condition() returning {len(violations)} violations")
        return violations

    def _check_proximity_condition(self,
                                  rule: Rule,
                                  condition: RuleCondition,
                                  persons: List[Dict],
                                  vehicles: List[Dict],
                                  frame_size: Optional[tuple]) -> List[RuleViolation]:
        """Check vehicle-human proximity condition"""
        violations = []

        if self.proximity_detector is None:
            return violations

        vehicle_classes = condition.parameters.get('vehicle_classes', [])
        distance_threshold = condition.parameters.get('distance_meters', 3.0)

        # Filter vehicles by class if specified
        filtered_vehicles = vehicles
        if vehicle_classes:
            filtered_vehicles = [v for v in vehicles
                               if v.get('vehicle_type') in vehicle_classes]

        # Determine zone for this check
        zone_id = rule.zone_ids[0] if rule.zone_ids else None

        # Check proximity
        proximity_events = self.proximity_detector.check_proximity(
            persons=persons,
            vehicles=filtered_vehicles,
            zone_id=zone_id
        )

        for event in proximity_events:
            if event.distance_meters <= distance_threshold:
                track_id = event.person_track_id

                # Apply temporal smoothing
                smoother = self._smoothers.get(rule.id)
                if smoother:
                    if not smoother.update(track_id, rule.id, True):
                        continue

                # Check cooldown
                if not self.cooldown_manager.check_and_start_cooldown(track_id, rule.id):
                    continue

                violations.append(RuleViolation(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    track_ids=[event.person_track_id, event.vehicle_track_id],
                    bboxes=[event.person_bbox, event.vehicle_bbox],
                    zone_id=zone_id,
                    confidence=1.0,  # Proximity is deterministic
                    details={
                        'distance_meters': event.distance_meters,
                        'vehicle_type': event.vehicle_type,
                        'alert_level': event.alert_level.value,
                        'threshold_meters': distance_threshold
                    },
                    frame_id=self._frame_id
                ))

        return violations

    def _check_zone_entry_condition(self,
                                   rule: Rule,
                                   condition: RuleCondition,
                                   detections: List[Dict],
                                   frame_size: Optional[tuple]) -> List[RuleViolation]:
        """Check unauthorized zone entry"""
        violations = []
        restricted_zones = condition.parameters.get('zone_ids', [])

        for detection in detections:
            track_id = detection.get('track_id', -1)
            bbox = detection.get('bbox', [])
            confidence = detection.get('confidence', 0.0)

            if confidence < rule.confidence_threshold:
                continue

            # Check which zones detection is in
            zones = self.zone_manager.get_zones_for_bbox(bbox, frame_size)
            zone_ids = [z.id for z in zones]

            # Check if in any restricted zone
            in_restricted = [z for z in zone_ids if z in restricted_zones]
            if in_restricted:
                # Apply temporal smoothing
                smoother = self._smoothers.get(rule.id)
                if smoother:
                    if not smoother.update(track_id, rule.id, True):
                        continue

                # Check cooldown
                if not self.cooldown_manager.check_and_start_cooldown(track_id, rule.id):
                    continue

                violations.append(RuleViolation(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    track_ids=[track_id],
                    bboxes=[bbox],
                    zone_id=in_restricted[0],
                    confidence=confidence,
                    details={
                        'entered_zones': in_restricted,
                        'object_type': detection.get('class_name', 'unknown')
                    },
                    frame_id=self._frame_id
                ))

        return violations

    def _check_vehicle_zone_condition(self,
                                     rule: Rule,
                                     condition: RuleCondition,
                                     vehicles: List[Dict],
                                     frame_size: Optional[tuple]) -> List[RuleViolation]:
        """Check vehicle in restricted zone"""
        violations = []
        restricted_zones = condition.parameters.get('zone_ids', [])
        allowed_vehicles = condition.parameters.get('allowed_vehicles', [])

        for vehicle in vehicles:
            track_id = vehicle.get('track_id', -1)
            bbox = vehicle.get('bbox', [])
            vehicle_type = vehicle.get('vehicle_type', '')
            confidence = vehicle.get('confidence', 0.0)

            if confidence < rule.confidence_threshold:
                continue

            # Skip if vehicle is in allowed list
            if vehicle_type in allowed_vehicles:
                continue

            # Check zones
            zones = self.zone_manager.get_zones_for_bbox(bbox, frame_size)
            zone_ids = [z.id for z in zones]

            in_restricted = [z for z in zone_ids if z in restricted_zones]
            if in_restricted:
                # Apply temporal smoothing
                smoother = self._smoothers.get(rule.id)
                if smoother:
                    if not smoother.update(track_id, rule.id, True):
                        continue

                # Check cooldown
                if not self.cooldown_manager.check_and_start_cooldown(track_id, rule.id):
                    continue

                violations.append(RuleViolation(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    track_ids=[track_id],
                    bboxes=[bbox],
                    zone_id=in_restricted[0],
                    confidence=confidence,
                    details={
                        'vehicle_type': vehicle_type,
                        'restricted_zones': in_restricted
                    },
                    frame_id=self._frame_id
                ))

        return violations

    def _check_action_condition(self,
                               rule: Rule,
                               condition: RuleCondition,
                               persons: List[Dict],
                               detected_actions: Optional[Dict[int, List[str]]]) -> List[RuleViolation]:
        """Check for dangerous actions"""
        violations = []
        prohibited_actions = set(condition.parameters.get('actions', []))

        if not prohibited_actions or detected_actions is None:
            return violations

        for person in detected_actions:
            track_id = person.get('track_id', -1)
            bbox = person.get('bbox', [])
            confidence = person.get('confidence', 0.0)

            # if confidence < rule.confidence_threshold:
            #     continue

            raw_actions = person.get("action_label")
            if not raw_actions:
                continue
            action_list = raw_actions if isinstance(raw_actions, list) else [raw_actions]
            detected_prohibited = next((a for a in action_list if a in prohibited_actions), None)

            if detected_prohibited:
                # Apply temporal smoothing
                smoother = self._smoothers.get(rule.id)
                if smoother:
                    if not smoother.update(track_id, rule.id, True):
                        continue

                # Check cooldown
                if not self.cooldown_manager.check_and_start_cooldown(track_id, rule.id):
                    continue

                violations.append(RuleViolation(
                    rule_id=rule.id,
                    rule_name=rule.name,
                    severity=rule.severity,
                    track_ids=[track_id],
                    bboxes=[bbox],
                    zone_id=None,
                    confidence=confidence,
                    details={
                        'detected_actions': [detected_prohibited],
                        'all_actions': action_list
                    },
                    frame_id=self._frame_id
                ))

        return violations

    def _check_smoke_fire_condition(self,
                                   rule: Rule,
                                   condition: RuleCondition,
                                   smoke_fire_alerts: Optional[List[Dict]]) -> List[RuleViolation]:
        """Check for smoke/fire alerts"""
        violations = []

        if not smoke_fire_alerts:
            return violations

        hazard_types = condition.parameters.get('hazard_types', ['fire', 'smoke'])
        min_severity = condition.parameters.get('min_severity', 'low')

        severity_order = ['low', 'medium', 'high', 'critical']
        min_severity_idx = severity_order.index(min_severity) if min_severity in severity_order else 0

        for alert in smoke_fire_alerts:
            hazard_type = alert.get('hazard_type', alert.get('type', ''))
            severity = alert.get('severity', 'low')
            confidence = alert.get('confidence', 0.0)

            if hazard_type not in hazard_types:
                continue

            # if confidence < rule.confidence_threshold:
            #     continue

            severity_idx = severity_order.index(severity) if severity in severity_order else 0
            if severity_idx < min_severity_idx:
                continue

            # Use frame_id as pseudo track_id for cooldown
            pseudo_track_id = alert.get('frame_id', hash(str(alert.get('bbox', []))) % 10000)

            # Check cooldown
            if not self.cooldown_manager.check_and_start_cooldown(pseudo_track_id, rule.id):
                continue

            violations.append(RuleViolation(
                rule_id=rule.id,
                rule_name=rule.name,
                severity=RuleSeverity(severity) if severity in [s.value for s in RuleSeverity] else rule.severity,
                track_ids=[pseudo_track_id],
                bboxes=[alert.get('bbox', [])],
                zone_id=None,
                confidence=confidence,
                details={
                    'hazard_type': hazard_type,
                    'original_severity': severity,
                    'temporal_consistency': alert.get('temporal_consistency', 0)
                },
                frame_id=self._frame_id
            ))

        return violations

    def cleanup_stale_tracks(self, active_track_ids: Set[int]):
        """Clean up data for tracks that no longer exist"""
        self.cooldown_manager.cleanup_stale_tracks(active_track_ids)
        for smoother in self._smoothers.values():
            smoother.cleanup_stale_tracks(active_track_ids)

    def get_stats(self) -> Dict:
        """Get engine statistics"""
        return {
            'rules_count': len(self.rules),
            'enabled_rules': len([r for r in self.rules.values() if r.enabled]),
            'frame_id': self._frame_id,
            'cooldown_stats': self.cooldown_manager.get_stats()
        }

    def to_dict(self) -> Dict:
        """Export configuration to dictionary"""
        return {
            'rules': {
                rid: {
                    'id': r.id,
                    'name': r.name,
                    'conditions': [
                        {'type': c.type.value, 'parameters': c.parameters}
                        for c in r.conditions
                    ],
                    'severity': r.severity.value,
                    'zone_ids': r.zone_ids,
                    'schedule_id': r.schedule_id,
                    'cooldown_seconds': r.cooldown_seconds,
                    'confidence_threshold': r.confidence_threshold,
                    'temporal_smoothing_frames': r.temporal_smoothing_frames,
                    'enabled': r.enabled,
                    'description': r.description,
                    'tags': r.tags
                }
                for rid, r in self.rules.items()
            },
            'default_temporal_smoothing': self.default_temporal_smoothing
        }

    @classmethod
    def from_dict(cls,
                  data: Dict,
                  zone_manager: Optional[ZoneManager] = None,
                  schedule_manager: Optional[ScheduleManager] = None,
                  proximity_detector: Optional[ProximityDetector] = None) -> 'RuleEngine':
        """Create rule engine from dictionary"""
        rules = []
        for rid, rdata in data.get('rules', {}).items():
            conditions = [
                RuleCondition(
                    type=ConditionType(c['type']),
                    parameters=c.get('parameters', {})
                )
                for c in rdata.get('conditions', [])
            ]

            rules.append(Rule(
                id=rdata['id'],
                name=rdata['name'],
                conditions=conditions,
                severity=RuleSeverity(rdata.get('severity', 'medium')),
                zone_ids=rdata.get('zone_ids', []),
                schedule_id=rdata.get('schedule_id'),
                cooldown_seconds=rdata.get('cooldown_seconds', 300.0),
                confidence_threshold=rdata.get('confidence_threshold', 0.7),
                temporal_smoothing_frames=rdata.get('temporal_smoothing_frames', 5),
                enabled=rdata.get('enabled', True),
                description=rdata.get('description'),
                tags=rdata.get('tags', [])
            ))

        return cls(
            rules=rules,
            zone_manager=zone_manager,
            schedule_manager=schedule_manager,
            proximity_detector=proximity_detector,
            default_temporal_smoothing=data.get('default_temporal_smoothing', 5)
        )
