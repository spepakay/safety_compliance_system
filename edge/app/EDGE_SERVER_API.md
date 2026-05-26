# Edge Server API Documentation

The Edge Node FastAPI server exposes HTTP endpoints that the backend calls to control the safety pipeline running on the edge device. The backend triggers these when the operator clicks **Assign / Start / Stop** in the UI pipeline control panel.

---

## Base URL

```
http://<edge-host>:<edge-port>
```

Default port: **8080**  
Example: `http://192.168.29.14:8080`

---

## Authentication

None. The edge server runs on a private network and is called only by the backend service.

---

## Endpoints

---

### 1. Health Check

**`GET /health`**

Confirms the edge server process is running and reachable.

#### Request

No body, no query parameters.

#### Response `200 OK`

```json
{
  "status": "ok"
}
```

---

### 2. Pipeline Status

**`GET /pipeline/status`**

Returns the initialisation state and live stats for every pipeline that has been registered on this edge node.

#### Request

No body, no query parameters.

#### Response `200 OK`

```json
{
  "safety_compliance": {
    "init_state": "ready",
    "stats": {
      "uptime": 142.3,
      "cameras": 2,
      "frames_processed": 4821
    }
  },
  "food_inspection": {
    "init_state": "initializing",
    "stats": {}
  }
}
```

| Field | Type | Description |
|-------|------|-------------|
| `<pipeline_type>` | object | Key is the pipeline slug (e.g. `safety_compliance`) |
| `init_state` | string | `"initializing"` \| `"ready"` \| `"error"` \| `"unknown"` |
| `stats` | object | Live stats from `SafetyComplianceEdge.get_stats()`. Empty `{}` while initialising. |

---

### 3. Initialize Pipeline

**`POST /pipeline/initialize`**

Loads AI models and builds the rule/zone engine for a pipeline type. Model loading runs in a **background thread** — the response returns immediately with `202 Accepted` and `"status": "initializing"`. Poll `GET /pipeline/status` until `init_state` is `"ready"` before calling start-camera.

**Idempotent**: calling this again while the pipeline is already `initializing` or `ready` returns `200` immediately without reloading.

#### Request Body

```json
{
  "pipeline_type": "safety_compliance",
  "config": {
    "cameras": [
      {
        "camera_id": "cam_01",
        "rtsp_url": "rtsp://192.168.1.100:554/stream",
        "name": "Entrance Camera",
        "location": "Reception Area",
        "enabled": true,
        "target_fps": 15,
        "calibration": {
          "points": [
            {"x": 0.1, "y": 0.2},
            {"x": 0.8, "y": 0.2},
            {"x": 0.8, "y": 0.9},
            {"x": 0.1, "y": 0.9}
          ],
          "param_x": 500,
          "param_y": 300
        }
      }
    ],
    "rules": {
      "zones": [
        {
          "id": "zone_reception",
          "name": "Reception Zone",
          "polygon": [[100, 100], [500, 100], [500, 400], [100, 400]]
        }
      ],
      "rules": [
        {
          "rule_id": "no_ppe",
          "name": "PPE Violation",
          "enabled": true,
          "severity": "high"
        }
      ]
    },
    "clip_output_dir": "./event_clips",
    "pre_event_seconds": 5,
    "post_event_seconds": 5,
    "pixels_per_meter": 50
  }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `pipeline_type` | string | Yes | Slug identifying this pipeline (e.g. `safety_compliance`, `food_inspection`) |
| `config` | object | Yes | Full pipeline configuration built by the backend |
| `config.cameras` | array | Yes | List of camera configurations |
| `config.cameras[].camera_id` | string | Yes | Unique camera identifier |
| `config.cameras[].rtsp_url` | string | Yes | RTSP stream URL or `/data/<filename>` for local video files |
| `config.cameras[].calibration` | object | No | Homography calibration data. `points` are normalized 0–1 coordinates. `param_x`/`param_y` are floor dimensions in cm |
| `config.rules` | object | Yes | Zone and rule definitions |
| `config.clip_output_dir` | string | No | Directory for event video clips. Defaults to `./event_clips` |
| `config.pre_event_seconds` | float | No | Seconds of video before event. Default `5` |
| `config.post_event_seconds` | float | No | Seconds of video after event. Default `5` |

#### Response `202 Accepted` — pipeline is now initialising

```json
{
  "status": "initializing",
  "pipeline_type": "safety_compliance"
}
```

#### Response `200 OK` — pipeline was already initialised (idempotent)

```json
{
  "status": "already_initialized",
  "pipeline_type": "safety_compliance",
  "init_state": "ready"
}
```

---

### 4. Start Camera

**`POST /pipeline/start-camera`**

Starts the pipeline processing loop (once, idempotent) and hot-adds a camera. Safe to call multiple times for the same camera.

**Prerequisite**: the pipeline must be in `init_state: "ready"` (poll `GET /pipeline/status` after initialise before calling this).

#### Request Body

```json
{
  "pipeline_type": "safety_compliance",
  "camera": {
    "camera_id": "cam_01",
    "rtsp_url": "rtsp://192.168.1.100:554/stream",
    "name": "Entrance Camera",
    "location": "Reception Area",
    "enabled": true,
    "target_fps": 15,
    "zonals": ["Reception Area"],
    "zones": ["reception_zone", "exit_zone"]
  }
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `pipeline_type` | string | Yes | Must match the type passed to `/pipeline/initialize` |
| `camera` | object | Yes | Camera configuration |
| `camera.camera_id` | string | Yes | Unique camera identifier |
| `camera.rtsp_url` | string | Yes | RTSP stream URL or `/data/<filename>` |
| `camera.name` | string | No | Human-readable camera name |
| `camera.location` | string | No | Physical location label |
| `camera.enabled` | bool | No | Whether camera is active. Default `true` |
| `camera.target_fps` | float | No | Target frames per second. Default `15` |
| `camera.zonals` | array | No | Organisational area labels (floor/zone grouping) |
| `camera.zones` | array | No | Drawn polygon zone slugs this camera participates in |

#### Response `200 OK`

```json
{
  "status": "started",
  "camera_id": "cam_01",
  "message": "Camera cam_01 added successfully"
}
```

#### Response `400 Bad Request` — camera could not be added

```json
{
  "detail": "Camera cam_01 could not be added (already exists or max cameras reached)"
}
```

#### Response `404 Not Found` — pipeline not initialised

```json
{
  "detail": "Pipeline 'safety_compliance' not initialised"
}
```

#### Response `500 Internal Server Error` — pipeline processing failed to start

```json
{
  "detail": "Failed to start pipeline: <error message>"
}
```

---

### 5. Stop Camera

**`POST /pipeline/stop-camera`**

Stops a camera's capture thread and waits for any in-flight video-writing threads to finish before returning. **Blocking** — the backend waits for the response (up to 45 s HTTP timeout) before marking the assignment as stopped in the DB.

The rest of the pipeline (AI models, other cameras) keeps running.

#### Request Body

```json
{
  "pipeline_type": "safety_compliance",
  "camera_id": "cam_01",
  "wait_video_timeout": 30.0
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `pipeline_type` | string | Yes | Pipeline slug |
| `camera_id` | string | Yes | Camera to stop |
| `wait_video_timeout` | float | No | Max seconds to wait per video-writing thread. Default `30.0` |

#### Response `200 OK`

```json
{
  "status": "stopped",
  "camera_id": "cam_01",
  "message": "Camera cam_01 stopped and removed"
}
```

If the camera was already stopped or not found:

```json
{
  "status": "stopped",
  "camera_id": "cam_01",
  "message": "Camera cam_01 was not active (already stopped)"
}
```

#### Response `404 Not Found` — pipeline not initialised

```json
{
  "detail": "Pipeline 'safety_compliance' not initialised"
}
```

#### Response `500 Internal Server Error`

```json
{
  "detail": "<error message>"
}
```

---

## Typical Call Sequence

```
1. POST /pipeline/initialize   →  202 (background model loading begins)
        ↓
2. GET  /pipeline/status       →  poll until init_state == "ready"
        ↓
3. POST /pipeline/start-camera →  200 (camera capture + inference starts)
        ↓
   ... pipeline runs, events are uploaded to backend ...
        ↓
4. POST /pipeline/stop-camera  →  200 (blocks until video clips are written)
```

---

## Running in Bruno

[Bruno](https://www.usebruno.com/) is an open-source API client. Follow these steps to test the Edge Server API.

### Step 1 — Install Bruno

Download from [usebruno.com](https://www.usebruno.com/) and install it.

---

### Step 2 — Create a Collection

1. Open Bruno.
2. Click **Create Collection**.
3. Name it **Edge Server API**.
4. Choose a folder on your machine to store the collection files.
5. Click **Create**.

---

### Step 3 — Add an Environment

1. In the top-right of the collection panel, click **Environments → Configure**.
2. Click **Add Environment** and name it **Local Edge**.
3. Add a variable:

| Variable | Value |
|----------|-------|
| `base_url` | `http://192.168.29.14:8080` |

4. Click **Save** and select **Local Edge** as the active environment.

---

### Step 4 — Add Requests

#### Request 1: Health Check

1. Right-click the collection → **New Request**.
2. Set method to **GET**, URL to `{{base_url}}/health`.
3. Name it `Health Check`.
4. Click **Send**. Expected response:
```json
{ "status": "ok" }
```

---

#### Request 2: Pipeline Status

1. New Request → **GET** → `{{base_url}}/pipeline/status`.
2. Name it `Pipeline Status`.
3. Click **Send**. Returns init state and stats for all pipelines.

---

#### Request 3: Initialize Pipeline

1. New Request → **POST** → `{{base_url}}/pipeline/initialize`.
2. Name it `Initialize Pipeline`.
3. Go to **Body** tab → select **JSON**.
4. Paste:

```json
{
  "pipeline_type": "safety_compliance",
  "config": {
    "cameras": [
      {
        "camera_id": "cam_01",
        "rtsp_url": "rtsp://192.168.1.100:554/stream",
        "name": "Entrance Camera",
        "location": "Reception Area",
        "enabled": true,
        "target_fps": 15
      }
    ],
    "rules": {
      "zones": [],
      "rules": []
    },
    "clip_output_dir": "./event_clips",
    "pre_event_seconds": 5,
    "post_event_seconds": 5
  }
}
```

5. Click **Send**. Expected `202`:
```json
{ "status": "initializing", "pipeline_type": "safety_compliance" }
```
6. Re-send `Pipeline Status` (Request 2) and wait until `init_state` is `"ready"` before proceeding.

---

#### Request 4: Start Camera

1. New Request → **POST** → `{{base_url}}/pipeline/start-camera`.
2. Name it `Start Camera`.
3. Body → JSON:

```json
{
  "pipeline_type": "safety_compliance",
  "camera": {
    "camera_id": "cam_01",
    "rtsp_url": "rtsp://192.168.1.100:554/stream",
    "name": "Entrance Camera",
    "location": "Reception Area",
    "enabled": true,
    "target_fps": 15,
    "zonals": ["Reception Area"],
    "zones": []
  }
}
```

4. Click **Send**. Expected `200`:
```json
{ "status": "started", "camera_id": "cam_01", "message": "Camera cam_01 added successfully" }
```

---

#### Request 5: Stop Camera

1. New Request → **POST** → `{{base_url}}/pipeline/stop-camera`.
2. Name it `Stop Camera`.
3. Body → JSON:

```json
{
  "pipeline_type": "safety_compliance",
  "camera_id": "cam_01",
  "wait_video_timeout": 30.0
}
```

4. Click **Send**. This request **blocks** on the server side for up to 30 s while video clips are finalised. Expected `200`:
```json
{ "status": "stopped", "camera_id": "cam_01", "message": "Camera cam_01 stopped and removed" }
```

---

### Step 5 — Suggested Request Order in Bruno

Run the requests in this sequence for a full end-to-end test:

```
1. Health Check          →  verify server is reachable
2. Initialize Pipeline   →  start model loading
3. Pipeline Status       →  repeat until init_state == "ready"
4. Start Camera          →  begin processing
5. Pipeline Status       →  confirm camera is active
6. Stop Camera           →  stop and wait for video flush
7. Pipeline Status       →  confirm camera is gone
```

---

### Troubleshooting

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| `Connection refused` on all requests | Edge container not running | SSH into edge machine and run `docker compose up -d` |
| `404` on start/stop | `initialize` not called yet or `init_state` not `"ready"` | Call initialize and poll status |
| `400` on start-camera | Camera already added or max cameras reached | Stop the camera first, then re-add |
| Stop-camera times out (>45 s) | Video threads taking too long | Increase `wait_video_timeout` in request body |
| `init_state` stuck at `"initializing"` | Model loading failed | Check edge container logs: `docker logs edge-node` |
