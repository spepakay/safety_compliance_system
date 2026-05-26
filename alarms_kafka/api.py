"""
REST API for Event Analytics

FastAPI-based REST API for querying events, alerts, and statistics.
Features:
- Event queries with filtering
- Alert management
- Real-time WebSocket streaming
- Statistics and aggregations
- Dashboard data endpoints
"""

import os
import json
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any
from enum import Enum
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel, Field
from pymongo import MongoClient, DESCENDING
from pymongo.database import Database

# Optional Redis for real-time
try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False


# =============================================================================
# CONFIGURATION
# =============================================================================

MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = os.getenv('MONGO_DB_NAME', 'unified_events')
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379/0')

COLLECTIONS = {
    'events': 'all_events',
    'alerts': 'alerts',
    'incidents': 'incidents',
    'safety_violations': 'safety_violations',
    'access_logs': 'access_logs',
    'environmental_readings': 'environmental_readings',
    'equipment_telemetry': 'equipment_telemetry',
    'fleet_telemetry': 'fleet_telemetry',
    'security_events': 'security_events',
    'vision_events': 'vision_events',
    'ppe_violations': 'ppe_violations',
}


# =============================================================================
# MODELS
# =============================================================================

class SeverityLevel(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class EventDomain(str, Enum):
    SAFETY = "safety"
    ACCESS = "access"
    ENVIRONMENTAL = "environmental"
    FIRE = "fire"
    EQUIPMENT = "equipment"
    FLEET = "fleet"
    SECURITY = "security"
    VISION = "vision"


class TimeRange(str, Enum):
    LAST_HOUR = "1h"
    LAST_6_HOURS = "6h"
    LAST_24_HOURS = "24h"
    LAST_7_DAYS = "7d"
    LAST_30_DAYS = "30d"


class EventResponse(BaseModel):
    event_id: str
    domain: Optional[str] = None
    severity: Optional[str] = None
    timestamp: Optional[str] = None
    type: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)


class AlertResponse(BaseModel):
    id: str
    event_id: str
    domain: str
    severity: str
    summary: str
    acknowledged: bool
    created_at: str


class StatsResponse(BaseModel):
    total_events: int
    total_alerts: int
    total_incidents: int
    by_domain: Dict[str, int]
    by_severity: Dict[str, int]
    recent_alerts: List[Dict[str, Any]]


class DashboardStats(BaseModel):
    total_events_24h: int
    total_alerts_24h: int
    critical_alerts: int
    ppe_violations: int
    active_incidents: int
    events_per_hour: List[Dict[str, Any]]
    domain_distribution: Dict[str, int]
    severity_distribution: Dict[str, int]
    recent_events: List[Dict[str, Any]]
    recent_alerts: List[Dict[str, Any]]


# =============================================================================
# DATABASE
# =============================================================================

class DatabaseManager:
    """MongoDB connection manager."""

    def __init__(self):
        self.client: Optional[MongoClient] = None
        self.db: Optional[Database] = None

    def connect(self):
        self.client = MongoClient(MONGO_URI)
        self.db = self.client[DB_NAME]
        print(f"Connected to MongoDB: {DB_NAME}")

    def close(self):
        if self.client:
            self.client.close()

    def get_collection(self, name: str):
        return self.db[COLLECTIONS.get(name, name)]


db_manager = DatabaseManager()


# =============================================================================
# WEBSOCKET MANAGER
# =============================================================================

class ConnectionManager:
    """WebSocket connection manager for real-time updates."""

    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: dict):
        for connection in self.active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                pass


ws_manager = ConnectionManager()


# =============================================================================
# LIFESPAN
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    db_manager.connect()
    yield
    # Shutdown
    db_manager.close()


# =============================================================================
# API APPLICATION
# =============================================================================

app = FastAPI(
    title="Event Analytics API",
    description="REST API for querying safety, compliance, and vision analytics events",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_time_filter(time_range: TimeRange) -> datetime:
    """Convert time range to datetime filter."""
    now = datetime.now(timezone.utc)
    deltas = {
        TimeRange.LAST_HOUR: timedelta(hours=1),
        TimeRange.LAST_6_HOURS: timedelta(hours=6),
        TimeRange.LAST_24_HOURS: timedelta(hours=24),
        TimeRange.LAST_7_DAYS: timedelta(days=7),
        TimeRange.LAST_30_DAYS: timedelta(days=30),
    }
    return now - deltas.get(time_range, timedelta(hours=24))


def serialize_doc(doc: dict) -> dict:
    """Serialize MongoDB document for JSON response."""
    if doc is None:
        return {}
    doc = dict(doc)
    if '_id' in doc:
        doc['id'] = str(doc.pop('_id'))
    return doc


# =============================================================================
# ROUTES - EVENTS
# =============================================================================

@app.get("/api/events", response_model=List[EventResponse], tags=["Events"])
async def get_events(
    domain: Optional[EventDomain] = None,
    severity: Optional[SeverityLevel] = None,
    time_range: TimeRange = TimeRange.LAST_24_HOURS,
    limit: int = Query(default=100, le=1000),
    offset: int = Query(default=0, ge=0),
):
    """Get events with optional filtering."""
    collection = db_manager.get_collection('events')

    # Build query
    query = {}
    if domain:
        query['_domain'] = domain.value
    if severity:
        query['severity'] = severity.value

    # Time filter
    time_filter = get_time_filter(time_range)
    query['timestamp'] = {'$gte': time_filter.isoformat()}

    # Execute query
    cursor = collection.find(query).sort('timestamp', DESCENDING).skip(offset).limit(limit)
    events = []
    for doc in cursor:
        events.append(EventResponse(
            event_id=doc.get('event_id', ''),
            domain=doc.get('_domain'),
            severity=doc.get('severity'),
            timestamp=doc.get('timestamp'),
            type=doc.get('type') or doc.get('analytics_type'),
            data=serialize_doc(doc),
        ))
    return events


@app.get("/api/events/{event_id}", tags=["Events"])
async def get_event(event_id: str):
    """Get a specific event by ID."""
    collection = db_manager.get_collection('events')
    doc = collection.find_one({'event_id': event_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Event not found")
    return serialize_doc(doc)


@app.get("/api/events/domain/{domain}", tags=["Events"])
async def get_events_by_domain(
    domain: EventDomain,
    time_range: TimeRange = TimeRange.LAST_24_HOURS,
    limit: int = Query(default=100, le=1000),
):
    """Get events for a specific domain."""
    collection = db_manager.get_collection('events')

    time_filter = get_time_filter(time_range)
    query = {
        '_domain': domain.value,
        'timestamp': {'$gte': time_filter.isoformat()},
    }

    cursor = collection.find(query).sort('timestamp', DESCENDING).limit(limit)
    return [serialize_doc(doc) for doc in cursor]


# =============================================================================
# ROUTES - ALERTS
# =============================================================================

@app.get("/api/alerts", response_model=List[AlertResponse], tags=["Alerts"])
async def get_alerts(
    acknowledged: Optional[bool] = None,
    domain: Optional[EventDomain] = None,
    severity: Optional[SeverityLevel] = None,
    limit: int = Query(default=50, le=500),
):
    """Get alerts with optional filtering."""
    collection = db_manager.get_collection('alerts')

    query = {}
    if acknowledged is not None:
        query['acknowledged'] = acknowledged
    if domain:
        query['domain'] = domain.value
    if severity:
        query['severity'] = severity.value

    cursor = collection.find(query).sort('created_at', DESCENDING).limit(limit)
    alerts = []
    for doc in cursor:
        alerts.append(AlertResponse(
            id=str(doc.get('_id', '')),
            event_id=doc.get('event_id', ''),
            domain=doc.get('domain', ''),
            severity=doc.get('severity', ''),
            summary=doc.get('summary', ''),
            acknowledged=doc.get('acknowledged', False),
            created_at=doc.get('created_at', ''),
        ))
    return alerts


@app.post("/api/alerts/{alert_id}/acknowledge", tags=["Alerts"])
async def acknowledge_alert(alert_id: str):
    """Acknowledge an alert."""
    from bson import ObjectId
    collection = db_manager.get_collection('alerts')

    result = collection.update_one(
        {'_id': ObjectId(alert_id)},
        {'$set': {'acknowledged': True, 'acknowledged_at': datetime.now(timezone.utc).isoformat()}}
    )

    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Alert not found")

    return {"status": "acknowledged", "alert_id": alert_id}


@app.get("/api/alerts/unacknowledged/count", tags=["Alerts"])
async def get_unacknowledged_count():
    """Get count of unacknowledged alerts."""
    collection = db_manager.get_collection('alerts')
    count = collection.count_documents({'acknowledged': False})
    return {"count": count}


# =============================================================================
# ROUTES - INCIDENTS
# =============================================================================

@app.get("/api/incidents", tags=["Incidents"])
async def get_incidents(
    incident_type: Optional[str] = None,
    time_range: TimeRange = TimeRange.LAST_24_HOURS,
    limit: int = Query(default=100, le=500),
):
    """Get incidents."""
    collection = db_manager.get_collection('incidents')

    query = {}
    if incident_type:
        query['type'] = incident_type

    time_filter = get_time_filter(time_range)
    query['created_at'] = {'$gte': time_filter.isoformat()}

    cursor = collection.find(query).sort('created_at', DESCENDING).limit(limit)
    return [serialize_doc(doc) for doc in cursor]


@app.get("/api/incidents/types", tags=["Incidents"])
async def get_incident_types():
    """Get all incident types with counts."""
    collection = db_manager.get_collection('incidents')

    pipeline = [
        {'$group': {'_id': '$type', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}},
    ]

    result = list(collection.aggregate(pipeline))
    return {item['_id']: item['count'] for item in result}


# =============================================================================
# ROUTES - STATISTICS
# =============================================================================

@app.get("/api/stats", response_model=StatsResponse, tags=["Statistics"])
async def get_stats(time_range: TimeRange = TimeRange.LAST_24_HOURS):
    """Get overall statistics."""
    time_filter = get_time_filter(time_range)
    time_query = {'timestamp': {'$gte': time_filter.isoformat()}}
    created_query = {'created_at': {'$gte': time_filter.isoformat()}}

    events_col = db_manager.get_collection('events')
    alerts_col = db_manager.get_collection('alerts')
    incidents_col = db_manager.get_collection('incidents')

    # Counts
    total_events = events_col.count_documents(time_query)
    total_alerts = alerts_col.count_documents(created_query)
    total_incidents = incidents_col.count_documents(created_query)

    # By domain
    domain_pipeline = [
        {'$match': time_query},
        {'$group': {'_id': '$_domain', 'count': {'$sum': 1}}},
    ]
    by_domain = {item['_id']: item['count'] for item in events_col.aggregate(domain_pipeline) if item['_id']}

    # By severity
    severity_pipeline = [
        {'$match': time_query},
        {'$group': {'_id': '$severity', 'count': {'$sum': 1}}},
    ]
    by_severity = {item['_id']: item['count'] for item in events_col.aggregate(severity_pipeline) if item['_id']}

    # Recent alerts
    recent_alerts = [
        serialize_doc(doc) for doc in
        alerts_col.find().sort('created_at', DESCENDING).limit(10)
    ]

    return StatsResponse(
        total_events=total_events,
        total_alerts=total_alerts,
        total_incidents=total_incidents,
        by_domain=by_domain,
        by_severity=by_severity,
        recent_alerts=recent_alerts,
    )


@app.get("/api/stats/dashboard", response_model=DashboardStats, tags=["Statistics"])
async def get_dashboard_stats():
    """Get dashboard statistics."""
    now = datetime.now(timezone.utc)
    last_24h = now - timedelta(hours=24)
    time_query = {'timestamp': {'$gte': last_24h.isoformat()}}
    created_query = {'created_at': {'$gte': last_24h.isoformat()}}

    events_col = db_manager.get_collection('events')
    alerts_col = db_manager.get_collection('alerts')
    incidents_col = db_manager.get_collection('incidents')
    ppe_col = db_manager.get_collection('ppe_violations')

    # Basic counts
    total_events = events_col.count_documents(time_query)
    total_alerts = alerts_col.count_documents(created_query)
    critical_alerts = alerts_col.count_documents({**created_query, 'severity': 'critical'})
    ppe_violations = ppe_col.count_documents({'timestamp': {'$gte': last_24h.isoformat()}})
    active_incidents = incidents_col.count_documents({**created_query})

    # Events per hour (last 24 hours)
    events_per_hour = []
    for i in range(24):
        hour_start = now - timedelta(hours=i+1)
        hour_end = now - timedelta(hours=i)
        count = events_col.count_documents({
            'timestamp': {
                '$gte': hour_start.isoformat(),
                '$lt': hour_end.isoformat(),
            }
        })
        events_per_hour.append({
            'hour': hour_start.strftime('%H:00'),
            'count': count,
        })
    events_per_hour.reverse()

    # Domain distribution
    domain_pipeline = [
        {'$match': time_query},
        {'$group': {'_id': '$_domain', 'count': {'$sum': 1}}},
    ]
    domain_distribution = {
        item['_id']: item['count']
        for item in events_col.aggregate(domain_pipeline)
        if item['_id']
    }

    # Severity distribution
    severity_pipeline = [
        {'$match': time_query},
        {'$group': {'_id': '$severity', 'count': {'$sum': 1}}},
    ]
    severity_distribution = {
        item['_id']: item['count']
        for item in events_col.aggregate(severity_pipeline)
        if item['_id']
    }

    # Recent events
    recent_events = [
        serialize_doc(doc) for doc in
        events_col.find().sort('timestamp', DESCENDING).limit(20)
    ]

    # Recent alerts
    recent_alerts = [
        serialize_doc(doc) for doc in
        alerts_col.find().sort('created_at', DESCENDING).limit(10)
    ]

    return DashboardStats(
        total_events_24h=total_events,
        total_alerts_24h=total_alerts,
        critical_alerts=critical_alerts,
        ppe_violations=ppe_violations,
        active_incidents=active_incidents,
        events_per_hour=events_per_hour,
        domain_distribution=domain_distribution,
        severity_distribution=severity_distribution,
        recent_events=recent_events,
        recent_alerts=recent_alerts,
    )


# =============================================================================
# ROUTES - DOMAIN SPECIFIC
# =============================================================================

@app.get("/api/ppe/violations", tags=["PPE"])
async def get_ppe_violations(
    time_range: TimeRange = TimeRange.LAST_24_HOURS,
    limit: int = Query(default=100, le=500),
):
    """Get PPE violations."""
    collection = db_manager.get_collection('ppe_violations')
    time_filter = get_time_filter(time_range)

    cursor = collection.find(
        {'timestamp': {'$gte': time_filter.isoformat()}}
    ).sort('timestamp', DESCENDING).limit(limit)

    return [serialize_doc(doc) for doc in cursor]


@app.get("/api/ppe/stats", tags=["PPE"])
async def get_ppe_stats(time_range: TimeRange = TimeRange.LAST_24_HOURS):
    """Get PPE violation statistics."""
    collection = db_manager.get_collection('ppe_violations')
    time_filter = get_time_filter(time_range)
    time_query = {'timestamp': {'$gte': time_filter.isoformat()}}

    total = collection.count_documents(time_query)

    # By item type
    item_pipeline = [
        {'$match': time_query},
        {'$unwind': '$missing_items'},
        {'$group': {'_id': '$missing_items', 'count': {'$sum': 1}}},
        {'$sort': {'count': -1}},
    ]
    by_item = {item['_id']: item['count'] for item in collection.aggregate(item_pipeline)}

    # Repeat offenders
    offender_pipeline = [
        {'$match': time_query},
        {'$group': {'_id': '$employee_id', 'count': {'$sum': 1}}},
        {'$match': {'count': {'$gte': 2}}},
        {'$sort': {'count': -1}},
        {'$limit': 10},
    ]
    repeat_offenders = list(collection.aggregate(offender_pipeline))

    return {
        'total_violations': total,
        'by_item': by_item,
        'repeat_offenders': repeat_offenders,
    }


@app.get("/api/environmental/readings", tags=["Environmental"])
async def get_environmental_readings(
    zone_id: Optional[str] = None,
    time_range: TimeRange = TimeRange.LAST_24_HOURS,
    limit: int = Query(default=100, le=500),
):
    """Get environmental readings."""
    collection = db_manager.get_collection('environmental_readings')
    time_filter = get_time_filter(time_range)

    query = {'timestamp': {'$gte': time_filter.isoformat()}}
    if zone_id:
        query['location.zone_id'] = zone_id

    cursor = collection.find(query).sort('timestamp', DESCENDING).limit(limit)
    return [serialize_doc(doc) for doc in cursor]


@app.get("/api/equipment/health", tags=["Equipment"])
async def get_equipment_health(limit: int = Query(default=50, le=200)):
    """Get latest equipment health status."""
    collection = db_manager.get_collection('equipment_telemetry')

    # Get latest reading for each asset
    pipeline = [
        {'$sort': {'timestamp': -1}},
        {'$group': {
            '_id': '$asset.id',
            'latest': {'$first': '$$ROOT'},
        }},
        {'$replaceRoot': {'newRoot': '$latest'}},
        {'$limit': limit},
    ]

    result = list(collection.aggregate(pipeline))
    return [serialize_doc(doc) for doc in result]


# =============================================================================
# WEBSOCKET - REAL-TIME UPDATES
# =============================================================================

@app.websocket("/ws/events")
async def websocket_events(websocket: WebSocket):
    """WebSocket endpoint for real-time event updates."""
    await ws_manager.connect(websocket)
    try:
        while True:
            # Keep connection alive
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


@app.websocket("/ws/alerts")
async def websocket_alerts(websocket: WebSocket):
    """WebSocket endpoint for real-time alerts."""
    await ws_manager.connect(websocket)

    # If Redis is available, subscribe to alerts channel
    if REDIS_AVAILABLE:
        try:
            redis_client = aioredis.from_url(REDIS_URL)
            pubsub = redis_client.pubsub()
            await pubsub.psubscribe('alerts:*')

            async for message in pubsub.listen():
                if message['type'] == 'pmessage':
                    data = json.loads(message['data'])
                    await websocket.send_json(data)

        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception as e:
            print(f"Redis subscription error: {e}")
            ws_manager.disconnect(websocket)
    else:
        # Fallback: poll MongoDB
        try:
            last_check = datetime.now(timezone.utc)
            while True:
                await asyncio.sleep(2)
                alerts_col = db_manager.get_collection('alerts')
                new_alerts = alerts_col.find({
                    'created_at': {'$gt': last_check.isoformat()},
                    'acknowledged': False,
                }).sort('created_at', DESCENDING).limit(10)

                for alert in new_alerts:
                    await websocket.send_json(serialize_doc(alert))

                last_check = datetime.now(timezone.utc)

        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)


# =============================================================================
# DASHBOARD
# =============================================================================

@app.get("/", response_class=HTMLResponse, tags=["Dashboard"])
async def dashboard():
    """Serve the dashboard HTML."""
    dashboard_path = os.path.join(os.path.dirname(__file__), 'dashboard.html')
    if os.path.exists(dashboard_path):
        return FileResponse(dashboard_path)
    return HTMLResponse("<h1>Dashboard not found. Please create dashboard.html</h1>")


# =============================================================================
# HEALTH CHECK
# =============================================================================

@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    try:
        # Check MongoDB
        db_manager.client.admin.command('ping')
        mongo_status = "healthy"
    except Exception:
        mongo_status = "unhealthy"

    return {
        "status": "healthy" if mongo_status == "healthy" else "degraded",
        "mongodb": mongo_status,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# =============================================================================
# MAIN
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "api:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
    )
