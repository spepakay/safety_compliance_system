from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from app.database import engine
from app.models.models import Base
from app.routers import auth, sites, zones, cameras, alarms, servers, pipeline_types, dashboard, pipeline_assignments, calibrations, rules, media, pipeline_configs, events, camera_zones, stream

# Create all tables on startup
Base.metadata.create_all(bind=engine)

# Migrate: add missing columns to existing tables without losing data
with engine.connect() as _conn:
    _pa_cols = [row[1] for row in _conn.execute(text("PRAGMA table_info(pipeline_assignments)"))]
    if "status" not in _pa_cols:
        _conn.execute(text("ALTER TABLE pipeline_assignments ADD COLUMN status TEXT DEFAULT 'stopped'"))
        _conn.commit()
    if "camera_zone_id" not in _pa_cols:
        _conn.execute(text("ALTER TABLE pipeline_assignments ADD COLUMN camera_zone_id INTEGER REFERENCES camera_zones(id) ON DELETE CASCADE"))
        _conn.commit()

    _srv_cols = [row[1] for row in _conn.execute(text("PRAGMA table_info(servers)"))]
    if "username" not in _srv_cols:
        _conn.execute(text("ALTER TABLE servers ADD COLUMN username TEXT"))
        _conn.commit()
    if "password" not in _srv_cols:
        _conn.execute(text("ALTER TABLE servers ADD COLUMN password TEXT"))
        _conn.commit()

    _cam_cols = [row[1] for row in _conn.execute(text("PRAGMA table_info(cameras)"))]
    if "zones_json" not in _cam_cols:
        _conn.execute(text("ALTER TABLE cameras ADD COLUMN zones_json TEXT"))
        _conn.commit()

    _rule_cols = [row[1] for row in _conn.execute(text("PRAGMA table_info(rules)"))]
    if "definition_json" not in _rule_cols:
        _conn.execute(text("ALTER TABLE rules ADD COLUMN definition_json TEXT"))
        _conn.commit()

    # Make rules.camera_id nullable — rules now apply to all cameras globally.
    # SQLite can't ALTER COLUMN, so recreate the table preserving all data.
    _rule_info = {row[1]: row[3] for row in _conn.execute(text("PRAGMA table_info(rules)"))}
    if _rule_info.get("camera_id") == 1:  # notnull == 1 means NOT NULL constraint exists
        _conn.execute(text("""
            CREATE TABLE IF NOT EXISTS rules_new (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                camera_id INTEGER REFERENCES cameras(id) ON DELETE SET NULL,
                pipeline_type_id INTEGER NOT NULL REFERENCES pipeline_types(id),
                severity TEXT NOT NULL,
                is_active BOOLEAN DEFAULT 1,
                definition_json TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))
        _conn.execute(text("INSERT INTO rules_new SELECT id, name, camera_id, pipeline_type_id, severity, is_active, definition_json, created_at FROM rules"))
        _conn.execute(text("DROP TABLE rules"))
        _conn.execute(text("ALTER TABLE rules_new RENAME TO rules"))
        _conn.commit()

    _zone_cols = [row[1] for row in _conn.execute(text("PRAGMA table_info(zones)"))]
    if "zone_type" not in _zone_cols:
        _conn.execute(text("ALTER TABLE zones ADD COLUMN zone_type TEXT"))
        _conn.commit()
    if "ppe_required" not in _zone_cols:
        _conn.execute(text("ALTER TABLE zones ADD COLUMN ppe_required TEXT"))
        _conn.commit()
    if "vehicles_allowed" not in _zone_cols:
        _conn.execute(text("ALTER TABLE zones ADD COLUMN vehicles_allowed TEXT"))
        _conn.commit()

    # Create camera_zones table if it doesn't exist (new per-camera zone model)
    _tables = [row[0] for row in _conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
    if "camera_zones" not in _tables:
        _conn.execute(text("""
            CREATE TABLE camera_zones (
                id INTEGER PRIMARY KEY,
                camera_id INTEGER NOT NULL REFERENCES cameras(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                coordinates TEXT,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """))
        _conn.commit()

app = FastAPI(
    title="Thinkprecise – Smart Surveillance API",
    description="Backend API for the Thinkprecise video surveillance platform.",
    version="1.0.0",
    redirect_slashes=False,
)

# CORS – allow frontend dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(sites.router)
app.include_router(zones.router)
app.include_router(cameras.router)
app.include_router(alarms.router)
app.include_router(servers.router)
app.include_router(pipeline_types.router)
app.include_router(pipeline_assignments.router)
app.include_router(calibrations.router)
app.include_router(rules.router)
app.include_router(media.router)
app.include_router(pipeline_configs.router)
app.include_router(events.router)
app.include_router(camera_zones.router)
app.include_router(stream.router)


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "message": "Thinkprecise Surveillance API"}
