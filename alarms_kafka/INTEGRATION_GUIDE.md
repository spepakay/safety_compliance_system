# Alarms Kafka — Complete Integration Guide

This document covers:
1. What is in the `alarms_kafka` directory and what each file does
2. How to start the full infrastructure stack
3. How the edge node already uses Kafka and how to enable it
4. How to connect the edge node to MinIO, MongoDB, and Redis
5. End-to-end data flow diagram

---

## 1. What Is in `alarms_kafka/`

The directory is a **self-contained event pipeline** that sits between your edge nodes and any downstream dashboard, alerting system, or data lake.

```
alarms_kafka/
├── docker-compose.yml      ← Starts all infrastructure services
├── requirements.txt        ← Python dependencies for this module
│
├── models.py               ← Pydantic event models (safety, access, fire, …)
├── event_factory.py        ← Generates sample events of every type
│
├── producer.py             ← Simple Kafka producer (safety violations only)
├── consumer.py             ← Simple Kafka consumer → MongoDB + MinIO
│
├── unified_producer.py     ← Advanced producer for ALL event domains
├── unified_consumer.py     ← Advanced consumer with Redis, MongoDB, alerts
│
├── vision_models.py        ← Pydantic models for vision analytics events
├── vision_factory.py       ← Generates sample vision events
├── vision_producer.py      ← Vision-specific Kafka producer
├── vision_consumer.py      ← Vision consumer → MongoDB + MinIO
│
└── api.py                  ← FastAPI REST + WebSocket query layer on top of MongoDB
```

---

## 2. Infrastructure: `docker-compose.yml`

A single `docker-compose up -d` starts **six services**:

| Service | Port | What it does |
|---|---|---|
| **Kafka** (KRaft, no Zookeeper) | `9092` | Message broker — receives events from edge, delivers to consumers |
| **Kafka UI** | `8080` | Web dashboard to browse topics, messages, consumer groups |
| **MongoDB** | `27017` | Persistent event storage — every consumed event is stored here |
| **Mongo Express** | `8081` | Web UI for MongoDB (login: `admin` / `admin`) |
| **MinIO** | `9000` (API) `9001` (Console) | S3-compatible object store for snapshots, video clips, evidence |
| **Redis** | `6379` | In-memory cache for real-time alerts and deduplication |

### Start everything

```bash
cd alarms_kafka/
docker-compose up -d
```

### Verify

```bash
docker-compose ps          # all services should be "Up"
```

Web UIs after startup:
- Kafka UI → http://localhost:8080
- Mongo Express → http://localhost:8081 (admin / admin)
- MinIO Console → http://localhost:9001 (minioadmin / minioadmin)

### MinIO buckets (auto-created by `minio-setup`)

| Bucket | Purpose |
|---|---|
| `violations` | Safety violation snapshots |
| `vision-evidence` | Vision analytics evidence frames |
| `snapshots` | General camera snapshots |
| `video-clips` | Event video clips |

All buckets have public **download** access so the backend can serve URLs directly.

---

## 3. Event Models

### `models.py` — General Events

Seven event categories, all wrapped in a `UnifiedEvent` CloudEvents 1.0 envelope:

| Class | Kafka topic | What it carries |
|---|---|---|
| `SafetyViolationEvent` | `safety_violations` | PPE missing, unsafe behaviour, proximity hazards |
| `AccessControlEvent` | `access_control` | Entry, exit, denied access |
| `EnvironmentalEvent` | `environmental` | Temperature, humidity, air quality |
| `FireSafetyEvent` | `fire_safety` | Smoke detection, heat alerts, alarm state |
| `EquipmentEvent` | `equipment` | Predictive maintenance, sensor faults |
| `FleetEvent` | `fleet` | Vehicle telematics, forklift proximity |
| `SecurityEvent` | `security` | Authentication events, intrusion detection |

All events share common fields: `event_id`, `camera_id`, `timestamp`, `severity`, `site_id`, `zone_id`.

### `vision_models.py` — Vision Analytics Events

Specialised models for what comes out of the AI pipeline:

| `AnalyticsType` | What it captures |
|---|---|
| `ACTION_RECOGNITION` | Detected human actions (running, falling, lifting) |
| `BEHAVIOR_ANALYSIS` | Loitering, crowd formation, restricted area breach |
| `PPE_COMPLIANCE` | Per-person PPE check (hardhat, vest, gloves, boots) |
| `POSE_ESTIMATION` | COCO/MediaPipe skeleton keypoints + ergonomic risk score |
| `ZONE_MONITORING` | Entry/exit/dwell counts per drawn polygon zone |
| `CROWD_ANALYSIS` | Crowd density, social distancing, evacuation monitoring |
| `FATIGUE_DETECTION` | Eye closure, head drop, microsleep events |
| `FALL_DETECTION` | Person fall with confidence and recovery status |

---

## 4. Producers

### `producer.py` — Simple (safety violations only)

```bash
cd alarms_kafka/
pip install -r requirements.txt
python producer.py
```

Reads `KAFKA_BOOTSTRAP_SERVERS` from environment (default `localhost:9092`) and sends safety violation events to the `safety_violations` topic in a loop.

### `unified_producer.py` — All event types

```bash
# Send all event types, one every second
python unified_producer.py --mode random --interval 1.0

# Run a realistic warehouse-day scenario
python unified_producer.py --mode scenario --scenario warehouse_day

# Send only safety events
python unified_producer.py --domain safety
```

Environment variables:
```bash
export KAFKA_BOOTSTRAP_SERVERS=localhost:9092
export KAFKA_TOPIC_SAFETY=safety_violations
export KAFKA_TOPIC_VISION=vision_events
# … (see file for full list)
```

### `vision_producer.py` — Vision analytics only

```bash
python vision_producer.py --mode random --interval 0.5
python vision_producer.py --mode scenario --scenario busy_shift
```

---

## 5. Consumers

### `consumer.py` — Simple

Reads from `safety_violations`, stores each event in **MongoDB** (`warehouse_safety.violations`), and uploads the raw JSON as evidence to **MinIO** (`violations` bucket).

```bash
python consumer.py
```

### `unified_consumer.py` — All event types

Subscribes to all topics simultaneously. For each event:
1. Parses and validates the message
2. Routes to a domain-specific handler
3. Stores in MongoDB with the right collection
4. Generates an alert document if severity is `critical` or `high`
5. Pushes the alert to **Redis** (if available) for real-time dashboards

```bash
python unified_consumer.py --topics all safety vision --redis
```

MongoDB collections created:

| Collection | Contents |
|---|---|
| `safety_events` | Safety violation records |
| `access_events` | Access control records |
| `environmental_events` | Sensor readings |
| `fire_events` | Fire safety events |
| `equipment_events` | Maintenance events |
| `fleet_events` | Vehicle telematics |
| `security_events` | Auth / intrusion |
| `vision_events` | All vision analytics |
| `alerts` | Auto-generated alert records |
| `incidents` | Escalated incident reports |

### `vision_consumer.py` — Vision analytics

Same pattern as `unified_consumer.py` but handles the richer vision models. Also uploads evidence frames to MinIO (`vision-evidence` bucket).

```bash
python vision_consumer.py
```

---

## 6. REST + WebSocket API (`api.py`)

A FastAPI server that sits in front of MongoDB and exposes query endpoints and live WebSocket streams.

```bash
uvicorn api:app --host 0.0.0.0 --port 8000 --reload
```

Key endpoints:

| Method | Path | What it does |
|---|---|---|
| `GET` | `/events` | Query events by domain, severity, camera, time range, limit |
| `GET` | `/alerts` | List unacknowledged alerts |
| `POST` | `/alerts/{id}/acknowledge` | Mark an alert as acknowledged |
| `GET` | `/statistics` | Aggregate counts by domain and severity |
| `GET` | `/dashboard` | Combined summary for a dashboard widget |
| `WS` | `/ws/alerts` | WebSocket — pushed whenever a new alert arrives (via Redis pub/sub) |
| `WS` | `/ws/events` | WebSocket — live stream of all events |

---

## 7. How the Edge Node Uses Kafka (Already Built In)

The edge node (`edge/app/main.py`) already has a complete Kafka integration via `edge/device_agent/kafka_producer.py`. You only need to enable it in the pipeline config.

### How it works

```
Safety violation detected
        │
        ▼
  alarm_scheduler.register_violation()
        │
        ▼
  SafetyComplianceEdge._publish_event()
        │
        ├── kafka_producer.publish_event()   ← Kafka (primary, if enabled)
        │
        └── POST /api/events                 ← HTTP fallback to backend
```

The edge node **automatically falls back** to HTTP if Kafka publish fails. You never lose an event.

### Enable Kafka in a pipeline config

In the pipeline-config page, under **Kafka Settings**, set:

| Setting | Value |
|---|---|
| Kafka Enabled | `true` |
| Bootstrap Servers | `<alarms_kafka_host>:9092` |
| Topic | `safety_violations` (or any topic name you want) |
| Acks | `all` |
| Retries | `3` |

Or in a YAML config file directly:

```yaml
kafka:
  enabled: true
  bootstrap_servers: "192.168.1.100:9092"   # host running docker-compose
  topic: "safety_violations"
  acks: "all"
  retries: 3
```

The event published by the edge looks like:

```json
{
  "event_id": "evt_abc123",
  "camera_id": "cam_001",
  "rule_id": "ppe_hardhat_required",
  "timestamp": 1718000000.0,
  "severity": "high",
  "payload": { "...full event..." },
  "source": "edge_device",
  "device_type": "cpu",
  "published_at": 1718000000.5
}
```

This is consumed by `consumer.py` or `unified_consumer.py` running against the same Kafka broker.

---

## 8. Connecting the Edge to MinIO (Evidence Storage)

The edge node currently saves debug videos and event clips to the local filesystem inside the container. To additionally upload snapshots or clips to MinIO you need to add a MinIO uploader in `edge/device_agent/`.

### Step 1 — Add MinIO dependency

In `edge/requirements_cpu.txt` (or equivalent):

```
minio>=7.2.5
```

### Step 2 — Create `edge/device_agent/minio_uploader.py`

```python
import io
import logging
from minio import Minio
from minio.error import S3Error

logger = logging.getLogger(__name__)

class MinIOUploader:
    def __init__(self, endpoint: str, access_key: str, secret_key: str,
                 bucket: str = "snapshots", secure: bool = False):
        self.bucket = bucket
        self.client = Minio(endpoint, access_key=access_key,
                            secret_key=secret_key, secure=secure)
        self._ensure_bucket()

    def _ensure_bucket(self):
        if not self.client.bucket_exists(self.bucket):
            self.client.make_bucket(self.bucket)

    def upload_bytes(self, data: bytes, object_name: str,
                     content_type: str = "image/jpeg") -> str:
        """Upload raw bytes, return the object URL."""
        self.client.put_object(
            self.bucket, object_name,
            io.BytesIO(data), length=len(data),
            content_type=content_type,
        )
        return f"/{self.bucket}/{object_name}"

    def upload_file(self, local_path: str, object_name: str,
                    content_type: str = "video/mp4") -> str:
        """Upload a local file, return the object URL."""
        self.client.fput_object(self.bucket, object_name, local_path,
                                content_type=content_type)
        return f"/{self.bucket}/{object_name}"
```

### Step 3 — Wire it in `edge/app/main.py`

In `SafetyComplianceEdge.__init__`:
```python
self.minio_uploader = None
```

In `SafetyComplianceEdge.initialize()` alongside the Kafka setup:
```python
minio_cfg = self.config.get("minio", {})
if minio_cfg.get("enabled", False):
    from edge.device_agent.minio_uploader import MinIOUploader
    self.minio_uploader = MinIOUploader(
        endpoint=minio_cfg.get("endpoint", "localhost:9000"),
        access_key=minio_cfg.get("access_key", "minioadmin"),
        secret_key=minio_cfg.get("secret_key", "minioadmin"),
        bucket=minio_cfg.get("bucket", "snapshots"),
    )
```

In `_publish_event()` (after Kafka publish, attach the MinIO URL to the event):
```python
if self.minio_uploader and snapshot_frame is not None:
    import cv2, time
    ok, buf = cv2.imencode(".jpg", snapshot_frame)
    if ok:
        obj_name = f"{camera_id}/{int(time.time())}_{event.id}.jpg"
        url = self.minio_uploader.upload_bytes(buf.tobytes(), obj_name)
        event.payload["snapshot_url"] = url
```

### Step 4 — Add MinIO to the YAML config

```yaml
minio:
  enabled: true
  endpoint: "192.168.1.100:9000"
  access_key: "minioadmin"
  secret_key: "minioadmin"
  bucket: "snapshots"
  secure: false
```

---

## 9. Connecting the Edge to MongoDB (Direct Write)

For lower latency you can write events directly to MongoDB from the edge instead of going via Kafka → consumer. This is optional — Kafka is the recommended path.

```yaml
mongodb:
  enabled: true
  uri: "mongodb://192.168.1.100:27017/"
  database: "warehouse_safety"
  collection: "violations"
```

Add `pymongo>=4.7.0` to edge requirements and create `edge/device_agent/mongo_writer.py` following the same pattern as `MinIOUploader`.

---

## 10. Redis — Real-Time Alerts

Redis is used by `unified_consumer.py` and `api.py` for pub/sub of alerts. The WebSocket endpoint at `/ws/alerts` subscribes to the Redis `alerts` channel and pushes new alert JSON to all connected browser clients in real time.

You do **not** need to touch the edge node for Redis — it is purely a consumer-side concern.

To use it:
```bash
# Start the consumer with Redis enabled
python unified_consumer.py --redis

# Start the API with Redis
REDIS_URL=redis://localhost:6379 uvicorn api:app --port 8000
```

---

## 11. End-to-End Data Flow

```
┌─────────────────────────────┐
│  Edge Node (Docker)         │
│                             │
│  Camera → Detector          │
│        → Tracker            │
│        → AlarmScheduler     │
│        → _publish_event()   │
│             │               │
│             ├── Kafka ──────┼──► Kafka Broker (localhost:9092)
│             │               │         │
│             └── HTTP ───────┼──► Backend API (fallback)
│                             │         │
│  Debug video → /app/output  │    (volume: ~/edge-node/output)
│  Event clips → /event_clips │    (volume: ~/edge-node/event_clips)
└─────────────────────────────┘

           Kafka Broker
                │
        ┌───────┴──────────┐
        ▼                  ▼
  consumer.py        vision_consumer.py
  unified_consumer.py
        │                  │
        ▼                  ▼
   MongoDB            MinIO
   (events,           (snapshots,
    alerts,            evidence,
    incidents)         video-clips)
        │
        ▼
     api.py  (FastAPI + WebSocket)
        │
        ▼
   Dashboard / Frontend
```

---

## 12. Quick-Start Checklist

```bash
# 1. Start infrastructure
cd alarms_kafka/
docker-compose up -d

# 2. Install Python deps
pip install -r requirements.txt

# 3. Run a test producer to verify Kafka works
python producer.py

# 4. In another terminal, run the consumer
python consumer.py

# 5. Check events in MongoDB
# Open http://localhost:8081 → warehouse_safety → violations

# 6. Check evidence in MinIO
# Open http://localhost:9001 → violations bucket

# 7. Start the query API
uvicorn api:app --port 8000 --reload
# Open http://localhost:8000/docs

# 8. Enable Kafka on the edge node
# In pipeline-config page → Kafka Settings → set enabled=true,
# bootstrap_servers=<this_machine_ip>:9092
# Then start the pipeline — events flow edge → Kafka → MongoDB automatically
```

---

## 13. Environment Variable Reference

All components read configuration from environment variables, making them easy to run in Docker or configure per-environment without touching code.

| Variable | Default | Used by |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | producer, consumer, edge |
| `KAFKA_TOPIC` | `safety_violations` | consumer.py |
| `KAFKA_TOPIC_SAFETY` | `safety_violations` | unified_* |
| `KAFKA_TOPIC_VISION` | `vision_events` | unified_*, vision_* |
| `KAFKA_TOPIC_ALL` | `all_events` | unified_* |
| `KAFKA_TOPIC_ALERTS` | `alerts` | unified_* |
| `KAFKA_GROUP_ID` | `safety_group` | consumers |
| `MONGO_URI` | `mongodb://localhost:27017/` | consumer, unified_consumer, api |
| `MONGO_DB_NAME` | `warehouse_safety` | consumer.py |
| `MINIO_ENDPOINT` | `localhost:9000` | consumers, edge (if added) |
| `MINIO_ACCESS_KEY` | `minioadmin` | consumers, edge |
| `MINIO_SECRET_KEY` | `minioadmin` | consumers, edge |
| `MINIO_BUCKET` | `violations` | consumer.py |
| `REDIS_URL` | `redis://localhost:6379` | unified_consumer, api |
