"""
Seed script – populates the DB with realistic demo data matching the Figma designs.
Run: python seed.py
"""
import json
from datetime import datetime, timedelta
import random
from app.database import SessionLocal, engine
from app.models.models import Base, User, Site, Zone, Server, PipelineType, Camera, Alarm, Calibration, PipelineAssignment
from app.core.security import get_password_hash

# Force recreation of tables
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

ALARM_TYPES = ["Fire", "Intrusion", "PPE Violation", "Smoke"]
SEVERITIES   = ["Critical", "High", "Medium", "Pending"]
STREAM_TYPES = ["Local File", "Directory", "rtsp", "http"]

def seed():
    db = SessionLocal()
    try:
        # ── Users ─────────────────────────────────────────────────────────
        admin = User(username="admin", email="admin@thinkprecise.ai",
                     password_hash=get_password_hash("Admin@123"), role="admin")
        operator = User(username="operator", email="operator@thinkprecise.ai",
                        password_hash=get_password_hash("Oper@123"), role="operator")
        db.add_all([admin, operator])
        db.commit()
        db.refresh(admin)
        print("✓ Users seeded")

        # ── Sites ─────────────────────────────────────────────────────────
        site_names = ["Head Office", "Corporate HQ", "Regional Office – North",
                      "Regional Office – South", "Admin Block"]
        sites = []
        for name in site_names:
            s = Site(site_name=name, address=f"{name}, New Delhi")
            db.add(s)
            db.commit()
            db.refresh(s)
            sites.append(s)
        print("✓ Sites seeded")

        # ── Zones ─────────────────────────────────────────────────────────
        # Sample coordinates for a polygon
        sample_coords = json.dumps([
            {"x": 0.2, "y": 0.2}, {"x": 0.5, "y": 0.15}, {"x": 0.8, "y": 0.2},
            {"x": 0.8, "y": 0.7}, {"x": 0.2, "y": 0.7}
        ])
        
        zone_defs = [
            ("Reception Area", sites[0]), ("Workstation Zone", sites[0]),
            ("Server Room",     sites[1]), ("Conference Room",  sites[1]),
            ("Main Lobby",      sites[2]), ("Parking Row A",    sites[2]),
            ("North Perimeter", sites[3]), ("Storage Room",     sites[3]),
            ("Elevator 01",     sites[4]),
        ]
        zones = []
        for name, site in zone_defs:
            z = Zone(name=name, site_id=site.id, coordinates=sample_coords if "Area" in name or "Lobby" in name else None)
            db.add(z)
            db.commit()
            db.refresh(z)
            zones.append(z)
        print("✓ Zones seeded")

        # ── Servers ───────────────────────────────────────────────────────
        srv_defs = [
            ("NVR-Main",    "192.168.1.10", 554),
            ("NVR-Backup",  "192.168.1.11", 554),
            ("Edge-Node-01","10.0.0.50",    8080),
        ]
        servers = []
        for name, host, port in srv_defs:
            s = Server(name=name, host=host, port=port, status="active")
            db.add(s)
            db.commit()
            db.refresh(s)
            servers.append(s)
        print("✓ Servers seeded")

        # ── Pipeline Types ────────────────────────────────────────────────
        pt_defs = ["Fire Detection", "Intrusion Detection", "PPE Compliance", "Smoke Detection"]
        pts = []
        for name in pt_defs:
            pt = PipelineType(name=name, description=f"{name} AI pipeline")
            db.add(pt)
            db.commit()
            db.refresh(pt)
            pts.append(pt)
        print("✓ Pipeline types seeded")

        # ── Cameras ───────────────────────────────────────────────────────
        cam_defs = [
            ("C-101", "Lobby Dome",     sites[0].id, zones[0].id, "rtsp",       "rtsp://192.168.1.50:554/live/main"),
            ("C-102", "North Gate",     sites[2].id, zones[4].id, "rtsp",       "rtsp://192.168.1.51:554/live/main"),
            ("C-103", "Vault Interior", sites[1].id, zones[2].id, "Local File",  "C:/Security/Footage/2026-05-01_Event.mp4"),
            ("C-104", "Parking Row A",  sites[2].id, zones[5].id, "http",        "http://10.0.0.15/mjpg/video.mjpg"),
            ("C-105", "Elevator 01",    sites[4].id, zones[8].id, "Directory",   "/mnt/nvr/backups/2026/may/"),
        ]
        cameras = []
        for cid, name, site_id, zone_id, stype, url in cam_defs:
            c = Camera(camera_id=cid, camera_name=name, site_id=site_id,
                       zone_id=zone_id, stream_type=stype, path_url=url, server_id=servers[0].id)
            db.add(c)
            db.commit()
            db.refresh(c)
            cameras.append(c)
        print("✓ Cameras seeded")

        # ── Alarms ───────────────────────────────────────────────────────
        for i in range(62):
            cam = random.choice(cameras)
            ts = datetime.utcnow() - timedelta(
                days=random.randint(0, 6),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59)
            )
            db.add(Alarm(
                camera_id=cam.id,
                alarm_type=random.choice(ALARM_TYPES),
                severity=random.choices(SEVERITIES, weights=[4, 16, 8, 34])[0],
                status=random.choice(["pending", "acknowledged", "resolved"]),
                timestamp=ts,
            ))
        db.commit()
        print("✓ Alarms seeded (62 records)")

        # ── Calibrations ─────────────────────────────────────────────────
        cal_points = json.dumps([
            {"x": 0.25, "y": 0.3}, {"x": 0.75, "y": 0.3},
            {"x": 0.85, "y": 0.8}, {"x": 0.15, "y": 0.8}
        ])
        for cam in cameras[:2]:
            db.add(Calibration(
                camera_id=cam.id,
                user_id=admin.id,
                points=cal_points,
                param_x=500,
                param_y=800,
                is_active=True
            ))
        db.commit()
        print("✓ Calibrations seeded")

        # ── Pipeline Assignments ──────────────────────────────────────────
        for zone in zones[:3]:
            db.add(PipelineAssignment(
                zone_id=zone.id,
                pipeline_type_id=pts[0].id,
                server_id=servers[0].id,
                config=json.dumps({"confidence": 0.85})
            ))
        db.commit()
        print("✓ Pipeline assignments seeded")

        print("\n✅ Database seeded successfully!")
        print("   Login: admin / Admin@123")

    finally:
        db.close()

if __name__ == "__main__":
    seed()
