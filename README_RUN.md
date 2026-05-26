# Thinkprecise Smart Surveillance — Run Guide

End-to-end instructions for running the platform and configuring it from scratch.

---

## Table of Contents

1. [Architecture Overview](#1-architecture-overview)
2. [Prerequisites](#2-prerequisites)
3. [Running Locally (Development)](#3-running-locally-development)
4. [Step-by-Step: First-Time Setup in the UI](#4-step-by-step-first-time-setup-in-the-ui)
   - [4.1 Log In](#41-log-in)
   - [4.2 Add a Site](#42-add-a-site)
   - [4.3 Add a Server (Edge Node)](#43-add-a-server-edge-node)
   - [4.4 Add a Zonal (Zone/Area)](#44-add-a-zonal-zonearea)
   - [4.5 Add a Camera](#45-add-a-camera)
   - [4.6 Configure Zones on a Camera](#46-configure-zones-on-a-camera)
   - [4.7 Calibrate a Camera](#47-calibrate-a-camera)
   - [4.8 Add Rules](#48-add-rules)
   - [4.9 Create a Pipeline Assignment](#49-create-a-pipeline-assignment)
   - [4.10 Start the Pipeline](#410-start-the-pipeline)
5. [Running the Edge Node Directly (Debug Mode)](#5-running-the-edge-node-directly-debug-mode)
6. [Running the Edge Stack via Docker](#6-running-the-edge-stack-via-docker)
7. [Monitoring](#7-monitoring)
8. [Port Reference](#8-port-reference)
9. [Config File Reference](#9-config-file-reference)
10. [Common Issues](#10-common-issues)

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                        Operator Browser                         │
│                    http://localhost:3000                         │
│                   Frontend  (Next.js + React)                   │
└──────────────────────────┬──────────────────────────────────────┘
                           │  REST API calls (Axios, JWT)
                           ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Backend  (FastAPI)                            │
│                    http://localhost:8000                         │
│  SQLite DB (thinkprecise.db)                                    │
│  Manages: Users, Sites, Zones, Cameras, Servers,                │
│           Rules, Pipeline Assignments, Events                    │
└────────┬────────────────────────────────────────────────────────┘
         │  HTTP + SSH/SFTP (Paramiko)
         ▼
┌─────────────────────────────────────────────────────────────────┐
│                  Edge Node  (FastAPI + PyTorch)                  │
│                    http://<edge-host>:8080                       │
│  Runs YOLOv8, PPE detector, Smoke/Fire detector,                │
│  Action recognition, ByteTrack tracker, Rule Engine             │
│                                                                  │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐       │
│  │  Kafka   │  │ MongoDB  │  │  MinIO   │  │  Redis   │       │
│  │ :9092    │  │ :27017   │  │:9000/9001│  │  :6379   │       │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘       │
└─────────────────────────────────────────────────────────────────┘
         │
         └─► POST /api/events → Backend (stores events + creates alarms)
```

**Data flow:**
1. Cameras stream video → Edge node processes frames
2. Edge detects violations → creates events → POSTs to backend `/api/events`
3. Backend stores events and auto-creates Alarm records
4. Frontend polls the backend to display alarms, events, and statistics

---

## 2. Prerequisites

### System Requirements
- Python 3.10+
- Node.js 18+
- Docker + Docker Compose (for the edge stack)
- OpenCV-compatible GPU (optional — CPU works but is slow for inference)

### Python Virtual Environment (backend & edge)

```bash
cd /path/to/repos/test
python -m venv .venv
source .venv/bin/activate
```

### Backend Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### Frontend Dependencies

```bash
cd frontend
npm install
```

### Edge Dependencies

```bash
# From the project root (so edge/ and profiling_utils.py are importable)
pip install -r requirements.txt
# Or for CPU-only (no CUDA):
pip install -r requirements_cpu.txt
```

---

## 3. Running Locally (Development)

Run all three components in separate terminals.

### Terminal 1 — Backend

```bash
cd backend
source ../.venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

The backend will:
- Create `thinkprecise.db` (SQLite) on first run
- Run all schema migrations automatically
- Be available at http://localhost:8000
- Serve the interactive API docs at http://localhost:8000/docs

### Terminal 2 — Frontend

```bash
cd frontend
npm run dev
```

Available at http://localhost:3000.

### Terminal 3 — Edge Server (optional, for local testing)

```bash
cd /path/to/repos/test   # project root — must be run from here
source .venv/bin/activate
PYTHONPATH=/path/to/repos/test uvicorn edge.app.edge_server:app --host 0.0.0.0 --port 8080 --reload
```

The edge server will be available at http://localhost:8080.

> **Note:** The edge server requires ML models under `models/`. If they are not present the
> server still starts but `/pipeline/initialize` will fail when trying to load the detectors.

---

## 4. Step-by-Step: First-Time Setup in the UI

Open http://localhost:3000 and follow each step in order.

---

### 4.1 Log In

Navigate to `/login`. The default admin credentials are:

| Field    | Value     |
|----------|-----------|
| Username | `admin`   |
| Password | `admin123`|

> Change the password immediately in production.

---

### 4.2 Add a Site

A **Site** represents a physical location (warehouse, factory floor, office building).

1. Go to **Infrastructure → Sites** (or the Sites section in the sidebar).
2. Click **+ Add Site**.
3. Fill in:
   - **Site Name** — e.g. `Warehouse A`
   - **Address** — physical address (optional but useful for multi-site deployments)
4. Click **Save**.

Sites are the top-level organisational unit. All Zonals, Cameras, and Servers belong to a site.

---

### 4.3 Add a Server (Edge Node)

A **Server** is the machine that runs the edge processing stack. It can be a local machine, a Jetson AGX, or a GPU workstation.

1. Go to **Infrastructure → Servers**.
2. Click **+ Add Server**.
3. Fill in:
   - **Name** — e.g. `Warehouse-Edge-01`
   - **Host** — IP address or hostname of the edge machine (e.g. `192.168.1.50`). Use `localhost` if running locally.
   - **Port** — The edge server HTTP port. Default: `8080`
   - **SSH Username** — Username for SSH access (used for remote deployment via SFTP). e.g. `ubuntu`
   - **SSH Password** — SSH password (used for automated docker-compose deployment)
4. Click **Save**.

The backend uses SSH/SFTP to push the edge code and start Docker on remote servers when you deploy a pipeline.

---

### 4.4 Add a Zonal (Zone/Area)

A **Zonal** (called Zone in the database) represents a named area within a Site — e.g. `Loading Dock A`, `Warehouse Floor`, `Reception`.

1. Go to **Zones** in the sidebar.
2. Click **+ Add Zone**.
3. Fill in:
   - **Zone Name** — e.g. `Loading Dock A`
   - **Site** — Select the site this zone belongs to.
   - **Zone Type** — `loading`, `restricted`, `hazardous`, or `general`
   - **PPE Required** — Select required PPE items (Hardhat, Safety Vest, etc.)
   - **Vehicles Allowed** — Select allowed vehicle types (forklift, truck, etc.)
4. Click **Save**.

Zonals are organisational. Cameras are assigned to Zonals. The edge pipeline uses Zonal names when generating config slugs.

---

### 4.5 Add a Camera

A **Camera** is a video source — an RTSP stream, HTTP stream, or a local video file (for testing).

1. Go to **Cameras** in the sidebar.
2. Click **+ Add Camera**.
3. Fill in:
   - **Camera ID** — Unique identifier, no spaces (e.g. `cam_loading_dock_01`)
   - **Camera Name** — Human-readable name (e.g. `Loading Dock Camera`)
   - **Site** — Select the site
   - **Zonal** — Select the zonal (zone/area) this camera covers
   - **Server** — Select the edge server that will process this camera's stream
   - **Stream Type** — Choose:
     - `rtsp` — for IP cameras (e.g. `rtsp://admin:password@192.168.1.20:554/`)
     - `http` — for HTTP-based streams
     - `Local File` — for video files (useful for testing, e.g. `./data/demoTestClips/fireSmokeTwo.mp4`)
   - **Path/URL** — The RTSP URL, HTTP URL, or absolute file path
   - **Active** — Leave checked to include this camera in processing
4. Click **Save**.

**Assigning Zones to a Camera:**
After saving, you can assign drawn polygon zones (CameraZones) to this camera. These are the zones drawn on the camera's video frame. See [Step 4.6](#46-configure-zones-on-a-camera).

---

### 4.6 Configure Zones on a Camera

**CameraZones** are drawn polygons on the camera's video frame — e.g. the exact loading bay area visible in that specific camera's view. They are different from Zonals (which are organisational).

1. Go to **Cameras** and click the camera you want to configure.
2. Open the **Camera Zones** tab or section.
3. Click **+ Draw Zone**.
4. On the video frame preview, click to place polygon vertices around the area of interest.
5. Fill in:
   - **Zone Name** — e.g. `Loading Zone A`
   - **Coordinates** are saved automatically (normalised 0.0–1.0 relative to frame size)
6. Click **Save Zone**.

These drawn zones are used by the rule engine to restrict rule evaluation to specific areas. When you create a rule with zone scope, you select from these camera zones.

---

### 4.7 Calibrate a Camera

Calibration maps pixel distances to real-world metres — required for **Proximity (Vehicle)** rules to compute accurate distances.

1. Go to **Calibration** in the sidebar.
2. Select the camera to calibrate.
3. On the camera frame, place 4 calibration points at known real-world positions.
4. Enter the real-world coordinates (in metres) for each point.
5. Click **Save Calibration**.

The backend stores the homography matrix. The edge reads it when evaluating proximity rules.

---

### 4.8 Add Rules

Rules define what constitutes a violation. There are two types managed from **Rules** in the sidebar.

#### Zone Configurations (Tab 1)

Zone Configurations set the PPE requirements and allowed vehicle types **per zone per camera**. They map to the `rules.zones` section of the edge config YAML.

1. Go to **Rules → Zone Configurations**.
2. Select a camera from the dropdown.
3. Click **Edit** on a zone card.
4. Set:
   - **Zone Type** — `loading`, `restricted`, `hazardous`, `general`
   - **PPE Required** — checkboxes for Hardhat, Safety Vest, Gloves, etc.
   - **Vehicles Allowed** — checkboxes for forklift, truck, etc.
5. Click **Save**.

#### Rule Definitions (Tab 2)

Rule Definitions are global detection rules — they apply to all cameras for the selected pipeline type. They map to the `rules.rules` section of the edge config YAML.

1. Go to **Rules → Rule Definitions**.
2. Click **+ Add Rule**.
3. Fill in:
   - **Rule Name** — e.g. `Hardhat Required in Loading Zone`
   - **Pipeline Type** — select the detection pipeline this rule applies to (e.g. `Safety Compliance`)
   - **Severity** — `Critical`, `High`, `Medium`, or `Pending`
   - **Cooldown (seconds)** — minimum seconds between repeated alerts for the same person/object (default 300)
   - **Enabled** — uncheck to temporarily disable without deleting
4. **Add Conditions** — click **+ Add Condition** for each detection type:

   | Condition Type | Parameters |
   |---------------|------------|
   | **PPE Missing** | Select which PPE items must be present (Hardhat, Safety Vest, Gloves, Safety Glasses, Boots, Hi-Vis Jacket) |
   | **Proximity (Vehicle)** | Select vehicle classes + minimum distance in metres |
   | **Smoke / Fire** | Select hazard types (fire, smoke) + minimum severity (low/medium/high) |
   | **Intrusion** | No parameters — triggers on any person entering a restricted zone |
   | **Action Alert** | Select actions to alert on: falling, running, sleeping, fighting, etc. |

5. **Zone Scope** (optional) — check specific zones to restrict this rule to those areas. Leave all unchecked to apply globally to every zone.
6. Click **Save Rule**.

---

### 4.9 Create a Pipeline Assignment

A **Pipeline Assignment** links a Zonal + Camera Zone to a Pipeline Type + Server. It is the unit that gets started/stopped.

1. Go to **Pipeline Control** or **Pipeline Config** in the sidebar.
2. Click **+ New Assignment**.
3. Fill in:
   - **Zone / Camera Zone** — the zonal or drawn camera zone this assignment covers
   - **Pipeline Type** — e.g. `Safety Compliance`
   - **Server** — the edge server that will run this pipeline
4. Click **Create**.

After creation, the assignment appears with status `stopped`. You can now configure its settings before starting.

#### Configuring Pipeline Settings

1. Click on the assignment to open its config.
2. Under **Settings**, adjust:
   - **Detection Device** — `cpu` or `cuda`
   - **Target FPS** — frames per second to process (15 is typical)
   - **Enable PPE / Smoke-Fire / Vehicle / Action Recognition** — toggles for each detector
   - **Model Paths** — paths to YOLOv8, PPE model, smoke/fire model, etc.
   - **Kafka / MinIO / MongoDB / Redis** — toggle and configure each backend service
   - **Clip Settings** — pre/post event seconds, output directory
3. Click **Save Settings**.

---

### 4.10 Start the Pipeline

1. Go to **Pipeline Control**.
2. Find the assignment you created.
3. Click **Start** next to the camera you want to activate.

What happens behind the scenes:
1. Backend calls `POST /pipeline/initialize` on the edge server with the full assembled config JSON.
2. Edge loads models into memory (this takes 30–120 seconds depending on hardware).
3. When models are ready (status turns `ready`), backend calls `POST /pipeline/start-camera`.
4. Edge begins reading frames from the camera stream and processing them.
5. Violations are detected → events POSTed to `/api/events` → appear in **Alarms** tab.

To stop: click **Stop** on the same row. The edge flushes any in-progress video clips before stopping.

---

## 5. Running the Edge Node Directly (Debug Mode)

Use this to test a config YAML without the full backend/frontend stack.

```bash
cd /path/to/repos/test   # MUST run from project root
source .venv/bin/activate

python edge/app/main.py \
  --config configs/edge/example_edge_config.yaml \
  --debug
```

**Arguments:**

| Argument | Description | Default |
|----------|-------------|---------|
| `--config` | Path to YAML config file | *(required)* |
| `--debug` | Enable detailed per-frame logging | off |
| `--max-frames N` | Stop after N frames (useful for testing) | unlimited |
| `--duration N` | Stop after N seconds | unlimited |
| `--events-json PATH` | Export events to a JSON file | disabled |
| `--video-output-dir DIR` | Save annotated event clips to directory | disabled |

**Example — run 500 frames with debug output:**

```bash
python edge/app/main.py \
  --config configs/edge/example_edge_config.yaml \
  --debug \
  --max-frames 500
```

> **Important:** The `--config` path must point to an existing file. The `configs/edge/example_edge_config.yaml`
> file in this repo is a ready-to-use starting point — it has one camera pointed at a local MP4 file
> and uses CPU-only inference.

**To run cameras:** After `start()`, cameras loaded from the YAML are pre-registered with `start=False`.
Call `start_all()` explicitly or trigger via the HTTP edge server endpoints. The `main()` function needs
the following line after `app.start()` to start cameras in direct mode:

```python
app.camera_manager.start_all()
```

---

## 6. Running the Edge Stack via Docker

The edge comes with a full Docker Compose stack (Kafka, MongoDB, MinIO, Redis + the edge node itself).

```bash
cd edge
docker compose up --build -d
```

This starts:
- **edge-node** on port `8080`
- **kafka** on port `9092`
- **mongodb** on port `27017`
- **minio** on ports `9000` (API) and `9001` (console)
- **redis** on port `6379`

**View logs:**

```bash
docker compose logs -f edge-node
```

**Stop the stack:**

```bash
docker compose down
```

**Stop and remove all data volumes:**

```bash
docker compose down -v
```

### Initialising the Edge via the Backend

Once the edge Docker stack is running, use the backend (or curl) to initialise a pipeline:

```bash
# Check edge health
curl http://localhost:8080/health

# Check pipeline status
curl http://localhost:8080/pipeline/status
```

The backend does this automatically when you click **Start** in the UI for a pipeline assignment whose server host is the edge machine.

---

## 7. Monitoring

### Alarms Tab

Go to **Alarms** in the frontend. Shows all triggered violations with camera, severity, timestamp, and status. Click an alarm to acknowledge or resolve it.

### Dashboard

Go to **Dashboard** for aggregated statistics: active cameras, recent violations, alarm breakdown by type and severity.

### Realtime Alerts

Go to **Realtime** for live streaming alerts (uses Redis pub/sub under the hood). Shows alerts as they arrive from the edge without polling.

### MinIO Console

Access the MinIO web console at http://localhost:9001 (login: `minioadmin` / `minioadmin`) to browse:
- `snapshots/` — JPEG snapshots of each violation
- `video-clips/` — MP4 clips of each violation event (includes action label overlay for action events)

### Kafka / MongoDB (Alarms Stack)

If you need the full Kafka + MongoDB stack for event streaming:

```bash
cd alarms_kafka
docker compose up -d
```

- **Kafka UI** at http://localhost:8080
- **MongoDB Express** at http://localhost:8081

---

## 8. Port Reference

| Service | Port | URL |
|---------|------|-----|
| Frontend (dev) | 3000 | http://localhost:3000 |
| Backend API | 8000 | http://localhost:8000 |
| Backend API Docs | 8000 | http://localhost:8000/docs |
| Edge Server | 8080 | http://localhost:8080 |
| Edge Health | 8080 | http://localhost:8080/health |
| Kafka | 9092 | `kafka://localhost:9092` |
| MongoDB | 27017 | `mongodb://localhost:27017` |
| MinIO API | 9000 | http://localhost:9000 |
| MinIO Console | 9001 | http://localhost:9001 |
| Redis | 6379 | `redis://localhost:6379` |
| Kafka UI (alarms stack) | 8080 | http://localhost:8080 |
| MongoDB Express (alarms) | 8081 | http://localhost:8081 |

---

## 9. Config File Reference

The edge YAML config (`configs/edge/example_edge_config.yaml`) is the master config for a running edge node. Key sections:

```yaml
pipeline:
  type: "safety"          # "safety" or "food_inspection"

device:
  device_id: "edge_node_001"
  backend_url: "http://localhost:8000"   # Where to POST events

detection:
  device: "cpu"           # "cpu" or "cuda"
  object_model: "models/yolov8n.pt"
  ppe_model: "models/ppe_detector.pt"
  smoke_fire_model: "models/smoke_fire.pt"
  enable_ppe: true
  enable_smoke_fire: true
  enable_action_recognition: true

cameras:
  - camera_id: "cam_001"
    rtsp_url: "/path/to/video.mp4"    # RTSP URL or local file path
    name: "Loading Dock Camera"
    enabled: true
    target_fps: 15
    ppe_required:
      - Hardhat
      - Safety Vest
    zones:
      - loading_zone_a    # Must match a slug in rules.zones below

rules:
  zones:
    - id: "loading_zone_a"
      name: "Loading Zone A"
      polygon:            # Normalised coords (0.0–1.0 relative to frame)
        - [0.10, 0.33]
        - [0.55, 0.37]
        - [0.55, 0.97]
        - [0.10, 0.97]
      type: "loading"
      ppe_required:
        - Hardhat
        - Safety Vest

  rules:
    - id: "ppe_hardhat_required"
      name: "Hardhat Required"
      conditions:
        - type: "ppe_missing"
          parameters:
            items:
              - Hardhat
      severity: "high"
      cooldown_seconds: 300
      enabled: true

    - id: "smoke_fire_alert"
      name: "Smoke/Fire Detection"
      conditions:
        - type: "smoke_fire"
          parameters:
            hazard_types: [fire, smoke]
            min_severity: "medium"
      severity: "critical"
      cooldown_seconds: 30
      enabled: true

    - id: "falling_alert"
      name: "Person Falling"
      conditions:
        - type: "action_detected"
          parameters:
            actions: [falling]
      severity: "critical"
      cooldown_seconds: 60
      enabled: true
```

---

## 10. Common Issues

### Backend won't start — `ModuleNotFoundError`

```bash
# Make sure the venv is activated and dependencies are installed
source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app ...
```

### Frontend shows "Network Error" on all API calls

Check that the backend is running on port 8000. The frontend hard-codes `http://localhost:8000` in `frontend/src/lib/api.js`.

### Edge server fails to load models

Models must be present in the `models/` directory relative to where you run the edge. Check paths in the config YAML:
```yaml
detection:
  object_model: "models/yolov8n.pt"    # must exist
  ppe_model: "models/ppe_detector.pt"  # must exist
```

For `action_recognition`, the model is downloaded automatically from HuggingFace (`prithivMLmods/Human-Action-Recognition`) on first run. This requires internet access.

### Edge Docker container can't reach backend

Inside Docker, `localhost` refers to the container itself. Use:
```yaml
device:
  backend_url: "http://host.docker.internal:8000"   # macOS/Windows
  # or on Linux:
  backend_url: "http://172.17.0.1:8000"             # default Docker bridge gateway
```

### Pipeline status stays "initializing" forever

The edge is loading ML models. Check edge logs:
```bash
docker compose logs -f edge-node
# or, for direct run:
# watch the terminal where you ran main.py
```
Model loading typically takes 30–120 seconds on CPU, 10–30 seconds on GPU.

### Events not appearing in Alarms tab

1. Check the edge logs for `Event created:` lines — confirms violations are being detected.
2. Check `upload_queue` in edge logs — `HTTP upload failed` means the backend URL is wrong or unreachable.
3. Verify the backend `/api/events` endpoint is reachable: `curl -X POST http://localhost:8000/api/events -H "Content-Type: application/json" -d '{}'`

### `ObjectDeletedError` on pipeline-config page

This is a SQLAlchemy expire-on-commit issue. Restart the backend to clear any stale sessions. If it recurs consistently, it indicates a mid-session `db.commit()` in the pipeline config assembly path.

### VS Code debugger fails to start edge/app/main.py

The "Edge Pipeline (direct, debug)" launch config in `.vscode/launch.json` has a broken `PYTHONPATH` (points to a Python binary instead of a directory). Fix it:

```json
"env": {
    "PYTHONPATH": "${workspaceFolder}"
}
```

And verify `--config` points to an existing file, e.g.:
```json
"args": ["--config", "${workspaceFolder}/configs/edge/example_edge_config.yaml", "--debug"]
```
