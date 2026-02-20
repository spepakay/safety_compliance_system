"""
Event Service
FastAPI backend for event ingestion and querying
Supports both HTTP and Kafka event ingestion
"""
import logging
import os
import threading
import time
from datetime import datetime
from typing import Optional, List
from fastapi import FastAPI, HTTPException, Query, UploadFile, File
from pydantic import BaseModel, Field
from enum import Enum

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Safety Compliance Event Service",
    description="Event ingestion and lifecycle management",
    version="1.0.0"
)


class EventSeverity(str, Enum):
    CRITICAL = 'critical'
    HIGH = 'high'
    MEDIUM = 'medium'
    LOW = 'low'
    INFO = 'info'


class EventStatus(str, Enum):
    NEW = 'new'
    ACKNOWLEDGED = 'acknowledged'
    RESOLVED = 'resolved'
    DISMISSED = 'dismissed'
    FALSE_ALARM = 'false_alarm'


class EventCreate(BaseModel):
    """Event creation request"""
    camera_id: str
    rule_id: str
    timestamp: float
    severity: EventSeverity
    track_ids: List[int] = []
    bboxes: List[List[float]] = []
    zone_id: Optional[str] = None
    details: dict = {}
    confidence: float = 0.0


class EventResponse(BaseModel):
    """Event response"""
    id: str
    camera_id: str
    rule_id: str
    timestamp: float
    severity: EventSeverity
    status: EventStatus = EventStatus.NEW
    track_ids: List[int] = []
    bboxes: List[List[float]] = []
    zone_id: Optional[str] = None
    details: dict = {}
    confidence: float = 0.0
    snapshot_key: Optional[str] = None
    video_clip_key: Optional[str] = None
    acknowledged_by: Optional[str] = None
    acknowledged_at: Optional[float] = None
    notes: Optional[str] = None
    created_at: float


class EventStatusUpdate(BaseModel):
    """Event status update request"""
    status: EventStatus
    acknowledged_by: Optional[str] = None
    notes: Optional[str] = None


class EventListResponse(BaseModel):
    """Paginated event list response"""
    events: List[EventResponse]
    total: int
    page: int
    page_size: int


# Configuration from environment variables
KAFKA_CONFIG = {
    'bootstrap_servers': os.getenv('KAFKA_BOOTSTRAP_SERVERS', 'localhost:9092'),
    'topic': os.getenv('KAFKA_TOPIC', 'safety-events'),
    'group_id': os.getenv('KAFKA_GROUP_ID', 'event-service-workers'),
    'enabled': os.getenv('KAFKA_ENABLED', 'false').lower() == 'true'
}

MONGODB_CONFIG = {
    'uri': os.getenv('MONGODB_URI', 'mongodb://localhost:27017/'),
    'db_name': os.getenv('MONGODB_DB_NAME', 'safety_compliance'),
    'collection': 'events'
}

# Storage
mongo_storage = None
kafka_consumer = None
kafka_consumer_thread = None
_consumer_running = False

# In-memory storage (fallback if MongoDB not available)
_events_db = {}
_event_counter = 0


def get_db():
    """Get database connection"""
    if mongo_storage:
        return mongo_storage
    # Fallback to in-memory
    return _events_db


def _kafka_consumer_worker():
    """Background worker to consume events from Kafka"""
    global kafka_consumer, mongo_storage, _consumer_running
    
    if not KAFKA_CONFIG['enabled']:
        logger.info("Kafka consumer disabled")
        return
    
    try:
        from kafka import KafkaConsumer
        from kafka.errors import KafkaError
        import json
        
        logger.info(f"Starting Kafka consumer: topic={KAFKA_CONFIG['topic']}, "
                   f"group={KAFKA_CONFIG['group_id']}, "
                   f"servers={KAFKA_CONFIG['bootstrap_servers']}")
        
        consumer = KafkaConsumer(
            KAFKA_CONFIG['topic'],
            bootstrap_servers=KAFKA_CONFIG['bootstrap_servers'].split(','),
            group_id=KAFKA_CONFIG['group_id'],
            value_deserializer=lambda m: json.loads(m.decode('utf-8')),
            auto_offset_reset='earliest',
            enable_auto_commit=True,
            consumer_timeout_ms=1000,      # Timeout for polling
            session_timeout_ms=10000,       # 10 seconds (default)
            request_timeout_ms=30000,       # 30 seconds (must be > session_timeout)
            heartbeat_interval_ms=3000      # 3 seconds (should be < session_timeout/3)
        )
        
        kafka_consumer = consumer
        _consumer_running = True
        
        events_processed = 0
        events_failed = 0
        
        while _consumer_running:
            try:
                # Poll for messages (with timeout)
                message_batch = consumer.poll(timeout_ms=1000)
                
                for topic_partition, messages in message_batch.items():
                    for message in messages:
                        try:
                            event_data = message.value
                            logger.debug(f"Received event from Kafka: {event_data.get('event_id')}")
                            
                            # Extract event payload
                            event_payload = event_data.get('payload', event_data)
                            
                            # Kafka metadata
                            kafka_metadata = {
                                'topic': topic_partition.topic,
                                'partition': topic_partition.partition,
                                'offset': message.offset
                            }
                            
                            # Store in MongoDB
                            if mongo_storage:
                                mongo_storage.store_event(event_payload, kafka_metadata)
                                events_processed += 1
                                logger.debug(f"Event stored from Kafka: {event_data.get('event_id')}")
                            else:
                                logger.warning("MongoDB storage not available, cannot store Kafka event")
                                events_failed += 1
                                
                        except Exception as e:
                            events_failed += 1
                            logger.error(f"Error processing Kafka message: {e}", exc_info=True)
                
                # Log stats periodically
                if (events_processed + events_failed) % 100 == 0 and (events_processed + events_failed) > 0:
                    logger.info(f"Kafka consumer stats: processed={events_processed}, failed={events_failed}")
                    
            except KafkaError as e:
                logger.error(f"Kafka consumer error: {e}")
                time.sleep(5)  # Wait before retrying
            except Exception as e:
                logger.error(f"Unexpected error in Kafka consumer: {e}", exc_info=True)
                time.sleep(5)
        
        consumer.close()
        logger.info("Kafka consumer stopped")
        
    except ImportError:
        logger.error("kafka-python not installed. Install with: pip install kafka-python")
    except Exception as e:
        logger.error(f"Failed to start Kafka consumer: {e}", exc_info=True)


@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global mongo_storage, kafka_consumer_thread
    
    # Initialize MongoDB storage
    try:
        from .mongo_storage import MongoEventStorage
        mongo_storage = MongoEventStorage(
            mongo_uri=MONGODB_CONFIG['uri'],
            db_name=MONGODB_CONFIG['db_name'],
            collection_name=MONGODB_CONFIG['collection']
        )
        logger.info("MongoDB storage initialized")
    except Exception as e:
        logger.warning(f"Failed to initialize MongoDB storage: {e}. Using in-memory storage.")
        mongo_storage = None
    
    # Start Kafka consumer if enabled
    if KAFKA_CONFIG['enabled']:
        kafka_consumer_thread = threading.Thread(
            target=_kafka_consumer_worker,
            daemon=True,
            name="kafka-consumer-worker"
        )
        kafka_consumer_thread.start()
        logger.info("Kafka consumer worker started")


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    global _consumer_running, kafka_consumer, mongo_storage
    
    logger.info("Shutting down event service...")
    
    # Stop Kafka consumer
    _consumer_running = False
    if kafka_consumer:
        try:
            kafka_consumer.close()
        except:
            pass
    
    if kafka_consumer_thread:
        kafka_consumer_thread.join(timeout=5.0)
    
    # Close MongoDB connection
    if mongo_storage:
        mongo_storage.close()
    
    logger.info("Event service shutdown complete")


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    health_status = {
        "status": "healthy",
        "service": "event_service",
        "mongodb": "connected" if mongo_storage else "disconnected",
        "kafka": "enabled" if KAFKA_CONFIG['enabled'] else "disabled"
    }
    return health_status


@app.post("/api/events", response_model=EventResponse)
async def create_event(event: EventCreate):
    """
    Create a new safety event (HTTP endpoint for backward compatibility)

    Args:
        event: Event creation request

    Returns:
        Created event
    """
    global _event_counter
    _event_counter += 1

    event_id = f"evt_{_event_counter:06d}"
    now = datetime.utcnow().timestamp()

    event_data = {
        "id": event_id,
        "camera_id": event.camera_id,
        "rule_id": event.rule_id,
        "timestamp": event.timestamp,
        "severity": event.severity,
        "status": EventStatus.NEW,
        "track_ids": event.track_ids,
        "bboxes": event.bboxes,
        "zone_id": event.zone_id,
        "details": event.details,
        "confidence": event.confidence,
        "snapshot_key": None,
        "video_clip_key": None,
        "acknowledged_by": None,
        "acknowledged_at": None,
        "notes": None,
        "created_at": now,
        "source": "http_api"
    }

    # Store in MongoDB if available, otherwise use in-memory
    if mongo_storage:
        try:
            mongo_storage.store_event(event_data)
            logger.info(f"Event stored in MongoDB: {event_id} (rule={event.rule_id}, severity={event.severity})")
        except Exception as e:
            logger.error(f"Failed to store event in MongoDB: {e}")
            # Fallback to in-memory
            _events_db[event_id] = event_data
    else:
        _events_db[event_id] = event_data
        logger.info(f"Event created (in-memory): {event_id} (rule={event.rule_id}, severity={event.severity})")

    return EventResponse(**event_data)


@app.get("/api/events", response_model=EventListResponse)
async def list_events(
    camera_id: Optional[str] = Query(None, description="Filter by camera ID"),
    zone_id: Optional[str] = Query(None, description="Filter by zone ID"),
    rule_id: Optional[str] = Query(None, description="Filter by rule ID"),
    severity: Optional[EventSeverity] = Query(None, description="Filter by severity"),
    status: Optional[EventStatus] = Query(None, description="Filter by status"),
    from_timestamp: Optional[float] = Query(None, description="Filter from timestamp"),
    to_timestamp: Optional[float] = Query(None, description="Filter to timestamp"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=100, description="Page size")
):
    """
    List events with filtering and pagination

    Returns:
        Paginated list of events
    """
    # Use MongoDB if available, otherwise in-memory
    if mongo_storage:
        events = mongo_storage.list_events(
            camera_id=camera_id,
            rule_id=rule_id,
            severity=severity.value if severity else None,
            status=status.value if status else None,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
            limit=page_size,
            skip=(page - 1) * page_size
        )
        # Get total count for pagination
        total = mongo_storage.get_stats(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        ).get('total_events', 0)
        
        # Convert to EventResponse format
        event_responses = []
        for e in events:
            event_responses.append(EventResponse(
                id=e.get('event_id', ''),
                camera_id=e.get('camera_id', ''),
                rule_id=e.get('rule_id', ''),
                timestamp=e.get('timestamp', 0),
                severity=e.get('severity', 'medium'),
                status=EventStatus(e.get('status', 'new')),
                track_ids=e.get('track_ids', []),
                bboxes=e.get('bboxes', []),
                zone_id=e.get('zone_id'),
                details=e.get('details', {}),
                confidence=e.get('confidence', 0.0),
                snapshot_key=e.get('snapshot_key'),
                video_clip_key=e.get('video_clip_key'),
                acknowledged_by=e.get('acknowledged_by'),
                acknowledged_at=e.get('acknowledged_at'),
                notes=e.get('notes'),
                created_at=e.get('created_at', time.time())
            ))
        
        return EventListResponse(
            events=event_responses,
            total=total,
            page=page,
            page_size=page_size
        )
    else:
        # Fallback to in-memory
        events = list(_events_db.values())

        # Apply filters
        if camera_id:
            events = [e for e in events if e["camera_id"] == camera_id]
        if zone_id:
            events = [e for e in events if e["zone_id"] == zone_id]
        if rule_id:
            events = [e for e in events if e["rule_id"] == rule_id]
        if severity:
            events = [e for e in events if e["severity"] == severity]
        if status:
            events = [e for e in events if e["status"] == status]
        if from_timestamp:
            events = [e for e in events if e["timestamp"] >= from_timestamp]
        if to_timestamp:
            events = [e for e in events if e["timestamp"] <= to_timestamp]

        # Sort by timestamp descending
        events.sort(key=lambda e: e["timestamp"], reverse=True)

        # Paginate
        total = len(events)
        start = (page - 1) * page_size
        end = start + page_size
        paginated = events[start:end]

        return EventListResponse(
            events=[EventResponse(**e) for e in paginated],
            total=total,
            page=page,
            page_size=page_size
        )


@app.get("/api/events/{event_id}", response_model=EventResponse)
async def get_event(event_id: str):
    """
    Get event by ID

    Args:
        event_id: Event identifier

    Returns:
        Event details
    """
    # Try MongoDB first
    if mongo_storage:
        event = mongo_storage.get_event(event_id)
        if event:
            return EventResponse(
                id=event.get('event_id', ''),
                camera_id=event.get('camera_id', ''),
                rule_id=event.get('rule_id', ''),
                timestamp=event.get('timestamp', 0),
                severity=event.get('severity', 'medium'),
                status=EventStatus(event.get('status', 'new')),
                track_ids=event.get('track_ids', []),
                bboxes=event.get('bboxes', []),
                zone_id=event.get('zone_id'),
                details=event.get('details', {}),
                confidence=event.get('confidence', 0.0),
                snapshot_key=event.get('snapshot_key'),
                video_clip_key=event.get('video_clip_key'),
                acknowledged_by=event.get('acknowledged_by'),
                acknowledged_at=event.get('acknowledged_at'),
                notes=event.get('notes'),
                created_at=event.get('created_at', time.time())
            )
    
    # Fallback to in-memory
    event = _events_db.get(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    return EventResponse(**event)


@app.patch("/api/events/{event_id}/status", response_model=EventResponse)
async def update_event_status(event_id: str, update: EventStatusUpdate):
    """
    Update event status

    Args:
        event_id: Event identifier
        update: Status update request

    Returns:
        Updated event
    """
    event = _events_db.get(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    event["status"] = update.status

    if update.acknowledged_by:
        event["acknowledged_by"] = update.acknowledged_by
        event["acknowledged_at"] = datetime.utcnow().timestamp()

    if update.notes:
        event["notes"] = update.notes

    logger.info(f"Event {event_id} status updated to {update.status}")

    return EventResponse(**event)


@app.post("/api/events/{event_id}/snapshot")
async def upload_snapshot(event_id: str, file: UploadFile = File(...)):
    """
    Upload snapshot for event

    Args:
        event_id: Event identifier
        file: Snapshot image file

    Returns:
        Upload confirmation
    """
    event = _events_db.get(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    # In production, upload to S3 and store key
    snapshot_key = f"snapshots/{event_id}/{file.filename}"
    event["snapshot_key"] = snapshot_key

    return {"message": "Snapshot uploaded", "key": snapshot_key}


@app.post("/api/events/{event_id}/video")
async def upload_video(event_id: str, file: UploadFile = File(...)):
    """
    Upload video clip for event

    Args:
        event_id: Event identifier
        file: Video clip file

    Returns:
        Upload confirmation
    """
    event = _events_db.get(event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    # In production, upload to S3 and store key
    video_key = f"videos/{event_id}/{file.filename}"
    event["video_clip_key"] = video_key

    return {"message": "Video uploaded", "key": video_key}


@app.get("/api/events/stats")
async def get_event_stats(
    camera_id: Optional[str] = None,
    from_timestamp: Optional[float] = None,
    to_timestamp: Optional[float] = None
):
    """
    Get event statistics

    Returns:
        Event statistics
    """
    # Use MongoDB if available
    if mongo_storage:
        stats = mongo_storage.get_stats(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        return stats
    else:
        # Fallback to in-memory
        events = list(_events_db.values())

        if camera_id:
            events = [e for e in events if e["camera_id"] == camera_id]
        if from_timestamp:
            events = [e for e in events if e["timestamp"] >= from_timestamp]
        if to_timestamp:
            events = [e for e in events if e["timestamp"] <= to_timestamp]

        # Calculate statistics
        by_severity = {}
        by_status = {}
        by_rule = {}

        for event in events:
            sev = event["severity"]
            by_severity[sev] = by_severity.get(sev, 0) + 1

            status = event["status"]
            by_status[status] = by_status.get(status, 0) + 1

            rule = event["rule_id"]
            by_rule[rule] = by_rule.get(rule, 0) + 1

        return {
            "total_events": len(events),
            "by_severity": by_severity,
            "by_status": by_status,
            "by_rule": by_rule
        }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
