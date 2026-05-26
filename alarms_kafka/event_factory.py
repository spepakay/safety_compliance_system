"""
Event Factory - Generate sample events for all categories.
Useful for testing, simulation, and demonstration.
"""

import random
from datetime import datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4


def utc_now() -> datetime:
    """Return current UTC time as timezone-aware datetime."""
    return datetime.now(timezone.utc)

from models import (
    # Enums
    Severity, EventCategory, ViolationType, DetectionMethod, SubjectType,
    AccessEventType, CredentialType, ClearanceLevel, SensorType,
    EnvironmentalAlertType, FireEventType, FireDeviceType, FirePriority,
    EquipmentEventType, AssetType, MaintenanceAction, VehicleEventType,
    VehicleType, EngineState, SecurityEventType, SecurityStatus,
    # Shared Models
    Coordinates, Location, Reading, Evidence, Detection,
    # Safety
    SafetySubject, SafetyResponse, SafetyViolationEvent,
    # Access Control
    Credential, AccessUser, AccessPoint, AccessResult, AccessControlEvent,
    # Environmental
    Sensor, EnvironmentalReadings, ThresholdViolation, EnvironmentalEvent,
    # Fire
    FireDevice, AlarmState, FireDetectionData, FireResponseActions, FireSafetyEvent,
    # Equipment
    Asset, VibrationReading, EquipmentTelemetry, MaintenancePrediction, EquipmentEvent,
    # Fleet
    Vehicle, GPSData, EngineData, VehicleAlerts, TripData, FleetEvent,
    # Security
    SecurityActor, SecurityTarget, Observable, MitreAttack, SecurityEvent,
    # Unified
    UnifiedEvent,
)


# =============================================================================
# SAMPLE DATA
# =============================================================================

ZONES = ["Zone-A", "Zone-B", "Zone-C", "Dock-1", "Dock-2", "Aisle-1", "Aisle-2", "Cold-Storage", "Loading-Bay"]
BUILDINGS = ["Warehouse-1", "Warehouse-2", "Office", "Distribution-Center"]
DEPARTMENTS = ["Logistics", "Shipping", "Receiving", "Inventory", "Maintenance", "Quality"]
WORKERS = [
    ("W-1001", "John Smith"), ("W-1002", "Jane Doe"), ("W-1003", "Bob Wilson"),
    ("W-1004", "Alice Brown"), ("W-1005", "Charlie Davis"), ("W-1006", "Diana Miller"),
]
FORKLIFTS = ["FORK-101", "FORK-102", "FORK-103", "FORK-104"]
CONVEYORS = ["CONV-A1", "CONV-A2", "CONV-B1", "CONV-B2"]


# =============================================================================
# FACTORY FUNCTIONS
# =============================================================================

class EventFactory:
    """Factory for creating sample events of all types."""

    @staticmethod
    def create_location(zone_id: Optional[str] = None) -> Location:
        """Create a random location."""
        return Location(
            zone_id=zone_id or random.choice(ZONES),
            coordinates=Coordinates(
                lat=40.7128 + random.uniform(-0.01, 0.01),
                lon=-74.0060 + random.uniform(-0.01, 0.01),
            ),
            floor=random.randint(1, 3),
            area_type=random.choice(["loading_dock", "aisle", "storage", "office", "entrance"]),
            building=random.choice(BUILDINGS),
        )

    # -------------------------------------------------------------------------
    # SAFETY EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_safety_violation(
        violation_type: Optional[ViolationType] = None,
        severity: Optional[Severity] = None,
    ) -> SafetyViolationEvent:
        """Create a safety violation event."""
        worker_id, worker_name = random.choice(WORKERS)
        vtype = violation_type or random.choice(list(ViolationType))

        # Map violation types to typical severities
        severity_map = {
            ViolationType.NO_HELMET: Severity.HIGH,
            ViolationType.NO_SAFETY_VEST: Severity.MEDIUM,
            ViolationType.FORKLIFT_OVERSPEED: Severity.CRITICAL,
            ViolationType.UNAUTHORIZED_ZONE_ENTRY: Severity.HIGH,
            ViolationType.BLOCKED_EXIT: Severity.CRITICAL,
            ViolationType.FATIGUE_DETECTED: Severity.HIGH,
        }

        return SafetyViolationEvent(
            violation_type=vtype,
            severity=severity or severity_map.get(vtype, Severity.MEDIUM),
            location=EventFactory.create_location(),
            subject=SafetySubject(
                type=SubjectType.WORKER,
                id=worker_id,
                name=worker_name,
                department=random.choice(DEPARTMENTS),
            ),
            detection=Detection(
                method=DetectionMethod.AI_VISION,
                confidence=random.uniform(0.85, 0.99),
                model_version="yolov8-ppe-v2.1",
            ),
            evidence=Evidence(
                image_url=f"s3://violations/images/{uuid4().hex[:8]}.jpg",
                video_clip_url=f"s3://violations/clips/{uuid4().hex[:8]}.mp4",
            ),
            response=SafetyResponse(
                auto_alert_sent=True,
                notified_parties=["supervisor", "safety_officer"],
            ),
            description=f"{vtype.value} detected for worker {worker_name}",
        )

    # -------------------------------------------------------------------------
    # ACCESS CONTROL EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_access_event(
        event_type: Optional[AccessEventType] = None,
        granted: Optional[bool] = None,
    ) -> AccessControlEvent:
        """Create an access control event."""
        worker_id, worker_name = random.choice(WORKERS)
        etype = event_type or random.choice([AccessEventType.ENTRY, AccessEventType.EXIT, AccessEventType.DENIED])
        is_granted = granted if granted is not None else (etype != AccessEventType.DENIED)

        return AccessControlEvent(
            type=etype,
            credential=Credential(
                type=CredentialType.BADGE_RFID,
                card_format="osdp",
                facility_code="1001",
                card_number=f"{random.randint(10000, 99999)}",
            ),
            user=AccessUser(
                employee_id=worker_id,
                name=worker_name,
                clearance_level=random.choice(list(ClearanceLevel)),
                department=random.choice(DEPARTMENTS),
            ),
            access_point=AccessPoint(
                reader_id=f"R-{random.randint(100, 199)}",
                door_id=f"D-{random.randint(10, 50)}",
                zone=random.choice(["main_entrance", "restricted_area", "loading_dock", "server_room"]),
                direction="entry" if etype == AccessEventType.ENTRY else "exit",
                door_name=f"Door {random.randint(1, 20)}",
            ),
            result=AccessResult(
                granted=is_granted,
                denial_reason="Insufficient clearance" if not is_granted else None,
                tailgating_detected=random.random() < 0.05,
            ),
        )

    # -------------------------------------------------------------------------
    # ENVIRONMENTAL EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_environmental_event(
        alert: bool = False,
        sensor_type: Optional[SensorType] = None,
    ) -> EnvironmentalEvent:
        """Create an environmental monitoring event."""
        temp_value = random.uniform(-5, 30) if not alert else random.uniform(35, 45)
        humidity_value = random.uniform(0.3, 0.7) if not alert else random.uniform(0.85, 0.95)

        threshold_violation = None
        if alert:
            threshold_violation = ThresholdViolation(
                violated=True,
                parameter="temperature",
                limit=30.0,
                actual=temp_value,
                direction="above",
            )

        return EnvironmentalEvent(
            type="environment.alert" if alert else "environment.reading",
            alert_type=EnvironmentalAlertType.THRESHOLD_EXCEEDED if alert else None,
            sensor=Sensor(
                id=f"S-{random.randint(100, 999)}",
                type=sensor_type or SensorType.MULTI,
                manufacturer="Honeywell",
                model="AQ-500",
                calibration_date=utc_now() - timedelta(days=random.randint(1, 90)),
            ),
            location=EventFactory.create_location(),
            readings=EnvironmentalReadings(
                temperature=Reading(value=temp_value, unit="celsius", max_threshold=30.0),
                humidity=Reading(value=humidity_value, unit="ratio", max_threshold=0.8),
                co2_level=Reading(value=random.uniform(400, 800), unit="ppm", max_threshold=1000),
                noise_level=Reading(value=random.uniform(50, 85), unit="dB", max_threshold=85),
            ),
            threshold_violation=threshold_violation,
            battery_level=random.uniform(0.5, 1.0),
            signal_strength=random.randint(-80, -40),
        )

    # -------------------------------------------------------------------------
    # FIRE SAFETY EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_fire_event(
        event_type: Optional[FireEventType] = None,
        device_type: Optional[FireDeviceType] = None,
    ) -> FireSafetyEvent:
        """Create a fire safety event."""
        etype = event_type or random.choice([FireEventType.ALARM, FireEventType.TROUBLE, FireEventType.DRILL])
        dtype = device_type or random.choice(list(FireDeviceType))

        is_alarm = etype == FireEventType.ALARM
        priority = FirePriority.LIFE_SAFETY if is_alarm else FirePriority.SUPERVISORY

        return FireSafetyEvent(
            type=etype,
            priority=priority,
            device=FireDevice(
                id=f"FD-{random.randint(100, 999)}",
                type=dtype,
                address=f"Loop{random.randint(1, 4)}-Dev{random.randint(1, 100):03d}",
                zone=f"Fire-Zone-{random.randint(1, 10)}",
                description=f"{dtype.value} in {random.choice(ZONES)}",
            ),
            location=EventFactory.create_location(),
            alarm_state=AlarmState(
                active=is_alarm,
                acknowledged=False,
                silenced=False,
            ),
            detection_data=FireDetectionData(
                smoke_density=random.uniform(0.5, 3.0) if is_alarm else None,
                heat_rate_of_rise=random.random() < 0.3 if is_alarm else False,
                current_temp=random.uniform(25, 80) if dtype == FireDeviceType.HEAT_DETECTOR else None,
            ) if is_alarm else None,
            response_actions=FireResponseActions(
                notification_appliances_activated=is_alarm,
                hvac_shutdown=is_alarm,
                door_release=is_alarm,
                elevator_recall=is_alarm,
                fire_dept_notified=is_alarm and random.random() < 0.8,
            ) if is_alarm else FireResponseActions(),
        )

    # -------------------------------------------------------------------------
    # EQUIPMENT EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_equipment_event(
        event_type: Optional[EquipmentEventType] = None,
        asset_type: Optional[AssetType] = None,
        anomaly: bool = False,
    ) -> EquipmentEvent:
        """Create an equipment monitoring event."""
        etype = event_type or (EquipmentEventType.ANOMALY if anomaly else EquipmentEventType.READING)
        atype = asset_type or random.choice(list(AssetType))

        # Generate telemetry with potential anomalies
        vibration_multiplier = 3.0 if anomaly else 1.0
        temp_offset = 30 if anomaly else 0

        health_score = random.uniform(0.3, 0.5) if anomaly else random.uniform(0.75, 0.95)

        return EquipmentEvent(
            type=etype,
            severity=Severity.HIGH if anomaly else Severity.INFO,
            asset=Asset(
                id=random.choice(FORKLIFTS) if atype == AssetType.FORKLIFT else f"{atype.value.upper()}-{random.randint(100, 999)}",
                type=atype,
                name=f"{atype.value.title()} Unit {random.randint(1, 20)}",
                manufacturer=random.choice(["Toyota", "Caterpillar", "Siemens", "ABB"]),
                model=f"Model-{random.randint(1000, 9999)}",
                install_date=utc_now() - timedelta(days=random.randint(365, 1825)),
                last_maintenance=utc_now() - timedelta(days=random.randint(1, 90)),
            ),
            location=EventFactory.create_location(),
            telemetry=EquipmentTelemetry(
                vibration=VibrationReading(
                    x=random.uniform(0.1, 0.5) * vibration_multiplier,
                    y=random.uniform(0.1, 0.4) * vibration_multiplier,
                    z=random.uniform(0.2, 0.8) * vibration_multiplier,
                    rms=random.uniform(0.3, 0.6) * vibration_multiplier,
                ),
                temperature=Reading(value=random.uniform(40, 60) + temp_offset, unit="celsius"),
                runtime_hours=random.uniform(1000, 10000),
                fuel_level=random.uniform(0.2, 0.9),
                motor_current=random.uniform(8, 15),
                load_percentage=random.uniform(20, 80),
            ),
            maintenance=MaintenancePrediction(
                health_score=health_score,
                predicted_failure="bearing_wear" if anomaly else None,
                confidence=random.uniform(0.75, 0.95),
                estimated_rul_hours=random.uniform(50, 200) if anomaly else random.uniform(500, 2000),
                recommended_action=MaintenanceAction.SCHEDULE_INSPECTION if anomaly else MaintenanceAction.NO_ACTION,
                failure_probability=random.uniform(0.5, 0.8) if anomaly else random.uniform(0.01, 0.1),
            ),
            fault_codes=["E-201", "E-305"] if anomaly else [],
            operator_id=random.choice(WORKERS)[0] if atype == AssetType.FORKLIFT else None,
        )

    # -------------------------------------------------------------------------
    # FLEET EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_fleet_event(
        event_type: Optional[VehicleEventType] = None,
        vehicle_type: Optional[VehicleType] = None,
        alert: bool = False,
    ) -> FleetEvent:
        """Create a fleet/vehicle telematics event."""
        etype = event_type or (VehicleEventType.ALERT if alert else VehicleEventType.LOCATION)
        vtype = vehicle_type or random.choice(list(VehicleType))
        driver_id, driver_name = random.choice(WORKERS)

        speed = random.uniform(25, 40) if alert else random.uniform(5, 15)

        return FleetEvent(
            type=etype,
            vehicle=Vehicle(
                id=random.choice(FORKLIFTS) if vtype == VehicleType.FORKLIFT else f"V-{random.randint(100, 999)}",
                type=vtype,
                license_plate=f"ABC-{random.randint(1000, 9999)}" if vtype == VehicleType.TRUCK else None,
                driver_id=driver_id,
                driver_name=driver_name,
            ),
            gps=GPSData(
                latitude=40.7128 + random.uniform(-0.01, 0.01),
                longitude=-74.0060 + random.uniform(-0.01, 0.01),
                altitude=random.uniform(5, 20),
                speed=speed,
                heading=random.uniform(0, 359),
                accuracy=random.uniform(1, 5),
                satellites=random.randint(6, 12),
            ),
            engine=EngineData(
                state=EngineState.RUNNING,
                rpm=random.randint(1500, 3500),
                fuel_consumption_rate=random.uniform(1, 5),
                odometer=random.uniform(5000, 50000),
                engine_hours=random.uniform(500, 5000),
                coolant_temp=random.uniform(80, 95),
            ),
            alerts=VehicleAlerts(
                overspeed=alert and speed > 20,
                harsh_braking=alert and random.random() < 0.3,
                geofence_violation=alert and random.random() < 0.5,
            ),
            trip=TripData(
                id=f"T-{uuid4().hex[:8]}",
                start_time=utc_now() - timedelta(hours=random.uniform(0.5, 4)),
                distance_km=random.uniform(1, 20),
                start_location=random.choice(ZONES),
            ),
            geofence_id="GF-001" if alert else None,
            geofence_name="Restricted Loading Area" if alert else None,
        )

    # -------------------------------------------------------------------------
    # SECURITY EVENTS
    # -------------------------------------------------------------------------
    @staticmethod
    def create_security_event(
        event_type: Optional[SecurityEventType] = None,
        status: Optional[SecurityStatus] = None,
    ) -> SecurityEvent:
        """Create a security event (OCSF-inspired)."""
        etype = event_type or random.choice(list(SecurityEventType))
        estatus = status or random.choice([SecurityStatus.SUCCESS, SecurityStatus.FAILURE])

        return SecurityEvent(
            type=etype,
            severity=Severity.HIGH if estatus == SecurityStatus.FAILURE else Severity.INFO,
            category_uid=3,  # OCSF Identity & Access
            class_uid=3001,  # Authentication
            actor=SecurityActor(
                user_id=f"U-{random.randint(1000, 9999)}",
                username=random.choice(["jsmith", "jdoe", "bwilson", "admin", "operator"]),
                ip_address=f"192.168.{random.randint(1, 10)}.{random.randint(1, 254)}",
                mac_address=":".join([f"{random.randint(0, 255):02X}" for _ in range(6)]),
                device_name=f"workstation-{random.randint(1, 50)}",
            ),
            target=SecurityTarget(
                resource_type=random.choice(["server", "application", "database", "plc"]),
                resource_name=random.choice(["scada-01", "wms-server", "inventory-db", "hmi-panel"]),
                ip_address=f"10.0.{random.randint(1, 10)}.{random.randint(1, 254)}",
                port=random.choice([22, 80, 443, 502, 1433, 3306]),
            ),
            activity_name="Logon" if etype == SecurityEventType.AUTHENTICATION else etype.value,
            activity_id=1,
            status=estatus,
            status_detail="Invalid credentials" if estatus == SecurityStatus.FAILURE else "OK",
            observables=[
                Observable(type="ip_address", value=f"192.168.1.{random.randint(1, 254)}"),
                Observable(type="user_name", value="jsmith"),
            ],
            mitre_attack=MitreAttack(
                tactic="Initial Access" if estatus == SecurityStatus.FAILURE else None,
                technique_id="T1078" if estatus == SecurityStatus.FAILURE else None,
                technique_name="Valid Accounts" if estatus == SecurityStatus.FAILURE else None,
            ) if estatus == SecurityStatus.FAILURE else None,
            risk_score=random.randint(60, 90) if estatus == SecurityStatus.FAILURE else random.randint(0, 20),
        )

    # -------------------------------------------------------------------------
    # UNIFIED EVENT
    # -------------------------------------------------------------------------
    @staticmethod
    def wrap_as_unified(event, source: str) -> UnifiedEvent:
        """Wrap any event in a CloudEvents-compatible UnifiedEvent envelope."""
        return UnifiedEvent(
            source=source,
            type=f"{event.category.value}.{event.type if hasattr(event, 'type') else 'event'}",
            subject=getattr(event, 'event_id', None),
            category=event.category,
            severity=getattr(event, 'severity', Severity.INFO),
            data=event.model_dump(mode='json'),
        )


# =============================================================================
# DEMONSTRATION
# =============================================================================

def generate_sample_events():
    """Generate one sample event of each type."""
    factory = EventFactory()

    events = {
        "safety_violation": factory.create_safety_violation(ViolationType.NO_HELMET),
        "access_control": factory.create_access_event(AccessEventType.DENIED, granted=False),
        "environmental": factory.create_environmental_event(alert=True),
        "fire_alarm": factory.create_fire_event(FireEventType.ALARM, FireDeviceType.SMOKE_DETECTOR),
        "equipment_anomaly": factory.create_equipment_event(anomaly=True),
        "fleet_alert": factory.create_fleet_event(alert=True),
        "security_failure": factory.create_security_event(status=SecurityStatus.FAILURE),
    }

    return events


if __name__ == "__main__":
    import json

    print("=" * 80)
    print("SAMPLE EVENTS")
    print("=" * 80)

    events = generate_sample_events()

    for name, event in events.items():
        print(f"\n{'─' * 40}")
        print(f"EVENT: {name.upper()}")
        print(f"{'─' * 40}")
        print(json.dumps(event.model_dump(mode='json'), indent=2, default=str))
