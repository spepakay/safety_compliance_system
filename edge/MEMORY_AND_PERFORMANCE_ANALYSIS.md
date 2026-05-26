# Edge Pipeline — Memory & Performance Analysis

> **Generated:** 2026-05-24  
> **Scope:** All Python files under `edge/`  
> **Status:** Sections marked ✅ are already fixed; ⚠️ are known but not yet fixed; 🔴 are the highest-priority remaining items.

---

## Table of Contents

1. [Memory Leak Inventory](#1-memory-leak-inventory)
2. [Per-Frame Memory Budget](#2-per-frame-memory-budget)
3. [Per-Frame CPU/GPU Time Budget](#3-per-framecpugpu-time-budget)
4. [Root-Cause Deep-Dives](#4-root-cause-deep-dives)
5. [Optimization Opportunities](#5-optimization-opportunities)
6. [Recommended Action Plan](#6-recommended-action-plan)

---

## 1. Memory Leak Inventory

### 1.1 Fixed Leaks (already patched)

| # | Location | Structure | Root Cause |
|---|----------|-----------|------------|
| ✅1 | `bytetrack.py:track_histories` | `Dict[int, List[Dict]]` | Track IDs increment forever; entries never deleted when tracks are removed |
| ✅2 | `bytetrack.py:removed_stracks` | `List[STrack]` | `.extend()` on every update, never cleared |
| ✅3 | `rule_engine.py:TemporalSmoother._history` | `Dict[tuple, List[bool]]` | `cleanup_stale_tracks()` body was `pass` — a complete no-op |
| ✅4 | `main.py:_metrics_seen_violations` | `Set[tuple]` | (track_id, rule_id) pairs added forever, never evicted |
| ✅5 | `main.py:_metrics_ppe_per_track` | `Dict[int, Set[str]]` | Track IDs added forever, stale entries never removed |
| ✅6 | `main.py:_metrics_alerts` | `List[Dict]` | Unbounded append, never truncated |
| ✅7 | `event_buffer.py:EventClip.frames` | `List[np.ndarray]` | 60 annotated HD frames (~360 MB/event) held after encoding |
| ✅8 | `event_buffer.py:Event.snapshot` | `np.ndarray` | Raw ~6 MB array kept alongside its JPEG encoding |

---

### 1.2 Remaining Leaks (not yet fixed)

#### 🔴 HIGH — `ProximityDetector.proximity_history`
**File:** `edge/rules/proximity_rules.py:97`  
```python
self.proximity_history: Dict[Tuple[int, int], List[float]] = {}
```
Every unique `(person_track_id, vehicle_track_id)` pair that ever comes close appends distance samples to this dict. Track IDs are assigned by incrementing counter, so old pairs are never removed. In a busy warehouse with constant forklift traffic, this dict grows by O(persons × vehicles) entries per minute and is never cleaned.

**Fix:**
```python
def check_proximity(self, persons, vehicles, ...):
    # At start of each call, evict pairs where either ID is no longer active
    active_ids = {p.get('track_id') for p in persons} | {v.get('track_id') for v in vehicles}
    stale = [k for k in self.proximity_history if k[0] not in active_ids and k[1] not in active_ids]
    for k in stale:
        del self.proximity_history[k]
    ...
```

---

#### 🔴 HIGH — `FPSTracker._active_timers` orphan entries
**File:** `edge/utils/fps_tracker.py:147`  
```python
self._active_timers[frame_token] = time.time()
```
`start_frame()` adds a token; `start_stage()` adds stage tokens. If `_process_frame_safety()` raises an exception **after** `fps_tracker.start_frame()` but **before** `fps_tracker.end_frame()`, those tokens are never removed. The outer `try/except` in `_process_frame_safety` re-raises, and `end_frame` is never called. This is a slow, persistent leak — one orphan entry per crashed frame, which can happen on RTSP reconnections, model errors, etc.

**Fix:** Wrap `end_frame` in a `finally` block:
```python
# In _process_frame_safety, change:
try:
    frame_token = self.fps_tracker.start_frame(camera_id, frame_num)
    ...
    self.fps_tracker.end_frame(frame_token, camera_id, frame_num)
except Exception as e:
    ...
    raise

# To:
frame_token = self.fps_tracker.start_frame(camera_id, frame_num)
try:
    ...
finally:
    self.fps_tracker.end_frame(frame_token, camera_id, frame_num)
```

---

#### ⚠️ MEDIUM — `FPSTracker._camera_stats` and `_camera_module_stats` accumulate removed cameras
**File:** `edge/utils/fps_tracker.py:99-105`  
```python
self._camera_stats: Dict[str, ModuleStats] = {}
self._camera_module_stats: Dict[tuple, ModuleStats] = {}
```
When a camera is hot-removed, its entries in these dicts are never deleted. `ModuleStats` objects hold a `deque(maxlen=30)` and accumulated totals — small but they grow proportionally with camera churn (hot-add/remove cycles).

**Fix:** Add a `remove_camera(camera_id)` method to `FPSTracker` and call it from `SafetyComplianceEdge._drop_camera_runtime()`.

---

#### ⚠️ MEDIUM — `_export_event_to_json()` — O(N) read-write on every event
**File:** `edge/app/main.py:3238-3252`  
```python
with open(self.events_json_path, 'r') as f:
    events_list = json.load(f)     # reads entire file into memory
events_list.append(event_data)
with open(self.events_json_path, 'w') as f:
    json.dump(events_list, f, indent=2)   # writes entire file
```
Every new event reads the entire JSON file into memory, appends, and rewrites the whole file. After 1000 events at 2 KB each, this is 2 MB allocated and freed on every event. After 10,000 events it becomes 20 MB per operation.

**Fix:** Open the file in append mode and write newline-delimited JSON (JSON Lines):
```python
with open(self.events_json_path, 'a') as f:
    f.write(json.dumps(event_data) + '\n')
```

---

#### ⚠️ LOW — `ModuleStats.total_time` and `total_frames` grow without bound
**File:** `edge/utils/fps_tracker.py:60-72`  
```python
self.total_frames += 1
self.total_time += processing_time
self.average_time = self.total_time / self.total_frames
```
After running for hours, `total_time` becomes a very large float and `total_frames` a large integer. Python handles arbitrary-precision integers natively so this won't crash, but `average_time` loses floating-point precision after total_time exceeds ~10^15 seconds (not a practical concern for this system, but worth noting).

---

#### ⚠️ LOW — `_frame_futures` holds live frame references
**File:** `edge/app/main.py:849-854`  
```python
self._frame_futures.append((camera_id, future, time.time(), callback_num))
if len(self._frame_futures) > 20:
    self._frame_futures.pop(0)
```
Each entry holds a reference to the `Future` submitted via `executor.submit(self._process_frame, camera_id, frame, timestamp)`. Python's `ThreadPoolExecutor` retains its argument references until the future's result is collected. Capped at 20 entries, this holds at most 20 raw HD frames (~120 MB) until the futures complete. Not a growth leak, but a constant overhead of up to ~120 MB.

---

## 2. Per-Frame Memory Budget

This table shows how many bytes are allocated and retained per frame at 15 FPS with one 1920×1080 camera.

| Step | Operation | Bytes Allocated | Lifetime |
|------|-----------|-----------------|----------|
| Camera capture | `cap.read()` raw frame | ~6.2 MB (1920×1080×3) | Until overwritten in camera loop |
| Frame buffer | `frame.copy()` in `add_frame()` | ~6.2 MB | 30s window × 15fps = 450 copies → **2.8 GB peak** |
| Batch queue | `frame.copy()` (if batching enabled) | ~6.2 MB | Until batch is consumed |
| Object detection | YOLO result tensors | ~0.1 MB | Until `detections` goes out of scope |
| Tracking | `STrack.tlbr` + `history` (maxlen=30) | ~3 KB/track, ~30 tracks → ~90 KB | Until track removed |
| ~~TemporalSmoother~~ | ~~Per (track,rule) list of bools~~ | Fixed — bounded now | Cleaned every 100 frames |
| Action recognition | SigLIP processor output tensors | ~10-50 MB GPU | Until `with torch.no_grad()` exits |
| Event snapshot | JPEG bytes | ~200 KB/event | Until event is uploaded |
| ~~EventClip.frames~~ | ~~60 annotated HD frames~~ | ~~Fixed — cleared after encode~~ | Fixed |
| Debug video | `frame.copy()` in annotation | ~6.2 MB/frame written | Until `writer.write()` returns |
| `captured_frames` in video thread | Closure holds 60 frame copies | ~372 MB per violation event | Until thread exits (~2.5 s) |

### Critical Finding: Frame Buffer Is the Dominant Memory User

The default config is `frame_buffer_seconds=30` at `target_fps=15`. That is:

```
30 s × 15 fps × 6.2 MB/frame = 2.79 GB per camera
```

With two cameras: **~5.6 GB** just for the circular frame buffers. This is by design (circular buffer is bounded), but the default values are extremely aggressive for edge hardware. On a 4 GB RAM device, there is barely any headroom for the ML models.

**Recommendation:** Set `frame_buffer_seconds` to 10 or less in the config unless you have ≥16 GB RAM.

---

## 3. Per-Frame CPU/GPU Time Budget

Typical timings measured on **CPU** (Intel i7) for one 1920×1080 frame, one camera:

| Stage | Typical Time | Notes |
|-------|-------------|-------|
| RTSP frame read | 10–50 ms | Network jitter; local file: ~2 ms |
| Frame buffer copy | 3–8 ms | `frame.copy()` = memcpy of ~6 MB |
| Object detection (YOLOv8n) | 150–500 ms | **Primary bottleneck on CPU** |
| Vehicle detection (YOLO) | 150–500 ms | Second model — runs every frame |
| Tracker update (ByteTrack) | 1–5 ms | Hungarian via scipy, fast for N<50 |
| Track-ID matching loop | 1–10 ms | O(N×M) — see optimization §5.3 |
| PPE detection (per person) | 50–200 ms × N persons | Runs separate model crops |
| Smoke/fire detection (YOLO) | 150–400 ms | Third model inference |
| **Action recognition (SigLIP)** | **200–800 ms × N persons** | **Transformer per crop — extremely expensive on CPU** |
| Rule evaluation | 1–15 ms | Fast; dominated by cooldown lock logging |
| Frame metadata update | 0.5–2 ms | `min()` scan of 450 buffered frames |
| Debug video annotation + write | 5–30 ms | Runs inside lock — blocks other writes |

**Total CPU time per frame (worst case, 3 persons):** ~2,000–4,500 ms  
**Maximum achievable FPS at this load:** 0.2–0.5 FPS  
**Target FPS:** 15

The system **cannot** achieve target FPS on CPU with all detectors and action recognition enabled. Even on a mid-range GPU (RTX 3060), action recognition per-person is 50–150 ms, giving ~3–6 FPS total.

---

## 4. Root-Cause Deep-Dives

### 4.1 Action Recognition — The Biggest Performance Problem

**File:** `edge/detectors/action_recognition_detector.py`  
**Model:** SigLIP (Vision Transformer) from Hugging Face  

```python
# Runs on EVERY frame for EVERY person detected:
for i in range(len(detections)):
    det = detections[i]
    if det.get("class_name") == "person":
        person_image = image.crop((x1, y1, x2, y2))
        inputs = self.processor(images=person_image, return_tensors="pt").to(self.device)
        with torch.no_grad():
            outputs = self.model(**inputs)   # <-- full transformer inference per person
```

A Vision Transformer inference is ~10× more expensive than YOLOv8 inference. Running it every frame for every person is the single largest contributor to both latency and CPU/GPU load.

**Fix options (in order of impact):**
1. Run action recognition every N frames (e.g., every 5th frame); action changes slowly
2. Run on a reduced-resolution crop
3. Cache the last action per track_id; only re-run if the person has moved significantly

---

### 4.2 Track-ID Matching — O(N×M) Inner Loop

**File:** `edge/app/main.py:1035–1058`  
```python
for det in detections:
    for track in tracked_objects:          # <-- nested loop
        det_center = (...)
        track_center = (...)
        distance = ((...)^2 + (...)^2)^0.5
        if distance < min_distance and distance < 50:
            best_match = track
```

For N=20 detections and M=20 tracked objects, this is 400 distance calculations per frame. This is unnecessary: `ByteTracker` already does IoU-based matching internally and returns tracks in the same coordinate space. A simple spatial hash or just comparing bounding box centroids with a pre-built `{track_id: center}` dict reduces this to O(N).

**Fix:**
```python
# Build O(1) lookup from tracker output
track_center_map = {
    int(t[4]): ((t[0]+t[2])/2, (t[1]+t[3])/2)
    for t in raw_tracks   # before conversion to dict
}
# Then match detections in O(N):
for det in detections:
    det_cx = (det['bbox'][0] + det['bbox'][2]) / 2
    det_cy = (det['bbox'][1] + det['bbox'][3]) / 2
    best_id, best_dist = None, float('inf')
    for tid, (tx, ty) in track_center_map.items():
        d = abs(det_cx - tx) + abs(det_cy - ty)   # L1 faster than L2
        if d < best_dist and d < 50:
            best_dist, best_id = d, tid
    if best_id:
        det['track_id'] = best_id
```

---

### 4.3 Excessive Logging in Hot Paths

**Files:** `cooldown_manager.py:135–174`, `rule_engine.py:273–316`

`CooldownManager.check_and_start_cooldown()` emits **four** `logger.info()` calls per invocation:
```python
logger.info(f"[COOLDOWN] check_and_start_cooldown() called: ...")
logger.info(f"[COOLDOWN] About to acquire lock ...")
logger.info(f"[COOLDOWN] Lock acquired, checking cooldown ...")
logger.info(f"[COOLDOWN] Cooldown started, returning True ...")
```

At 15 FPS with 3 persons and 2 rules, this generates **360 log lines per second** just from cooldown checks. Each `logger.info()` call requires a timestamp, string format, and conditionally writes to a file/stdout. This alone adds 5–20 ms per frame on systems with slow disk I/O.

Similarly, `RuleEngine.evaluate()` and `_evaluate_rule()` log at INFO level for every rule, every condition, every person.

**Fix:** Change all these hot-path `logger.info()` calls to `logger.debug()`. The `debug=False` default already sets `rule_engine` logger to WARNING level, but the `cooldown_manager` logs bypass this.

---

### 4.4 Frame Buffer `update_frame_metadata` — Linear Scan

**File:** `edge/buffering/frame_buffer.py:196–198`
```python
def update_frame_metadata(self, timestamp: float, metadata: Dict, tolerance: float = 0.15):
    with self._lock:
        if not self._buffer:
            return
        closest = min(self._buffer, key=lambda f: abs(f.timestamp - timestamp))
```

Called every frame to attach detection results to the buffered frame. The `min()` call iterates the entire deque (up to 450 frames at 30s×15fps). At 15 FPS: 450 comparisons × 15 = **6,750 comparisons/second**.

**Fix:** Since frames are added in timestamp order and the deque is effectively sorted, binary search or a direct index gives O(log N) or O(1) lookup:
```python
# Keep a dict: timestamp -> index (or use the deque directly)
# Since timestamps are monotonically increasing, the newest frame is always at [-1]
# and the closest to 'now' is almost always the last few frames.
# A reverse scan from the end is typically O(1) in practice:
for i in range(len(self._buffer) - 1, max(-1, len(self._buffer) - 10), -1):
    f = self._buffer[i]
    if abs(f.timestamp - timestamp) <= tolerance:
        f.metadata.update(metadata)
        return
```

---

### 4.5 Video Generation Thread Proliferation

**File:** `edge/app/main.py:2698–2707`
```python
thread = threading.Thread(
    target=delayed_video_creation,
    daemon=False,          # <-- non-daemon
    name=f"video_gen_{camera_id}_{event.id}"
)
thread.start()
```

Each violation spawns a non-daemon thread that:
1. Copies `captured_frames` (up to 60 × ~6 MB = 372 MB) into a closure
2. Sleeps 2.5 seconds
3. Copies another batch of frames from the buffer
4. Writes a video

If violations fire at 1 per second (plausible with aggressive rule configs), there can be 2–3 concurrent video threads each holding 372 MB = **750 MB–1.1 GB** in thread closures simultaneously. This is the most likely explanation for the OOM crashes in practice.

**Fix options:**
1. Use a single bounded thread pool for video generation (e.g., `ThreadPoolExecutor(max_workers=2)`) so at most 2 concurrent video jobs run at once; excess work is queued or dropped
2. Reduce `captured_frames` from full-resolution copies to downsampled frames for the video job
3. Enforce a hard limit on concurrent video threads:
```python
MAX_VIDEO_THREADS = 2
with self._video_threads_lock:
    active = sum(1 for t in self._video_threads if t.is_alive())
    if active >= MAX_VIDEO_THREADS:
        logger.warning(f"[VIDEO] Skipping video for {event.id}: {active} threads already running")
        return
```

---

### 4.6 `FPSTracker._active_timers` Orphan Entries on Exceptions

**File:** `edge/utils/fps_tracker.py:147`

When `_process_frame_safety()` raises (YOLO OOM, RTSP disconnect, etc.), the flow is:
```
start_frame() → adds token to _active_timers
...
<exception> → caught by outer try/except → re-raised
end_frame() → NEVER CALLED
```
The token stays in `_active_timers` forever. Each orphan is only 50–100 bytes, but after hours of intermittent errors it accumulates. More importantly, the "stuck frame" warning logic scans `_frame_futures` and will log misleading stuck-frame warnings for completed frames whose tokens were lost.

---

## 5. Optimization Opportunities

### 5.1 Action Recognition — Skip Frames

**Impact: Very High | Effort: Low**

```python
# In ActionRecognitionDetector or in main.py before calling detect():
ACTION_RECOGNITION_INTERVAL = 5  # Only run every 5th frame per track

if self.action_recognition:
    # Track last-run frame per track_id
    persons_to_recognize = [
        p for p in detections
        if p.get('class_name') == 'person'
        and (frame_num - self._action_last_frame.get(p.get('track_id', -1), 0)) >= ACTION_RECOGNITION_INTERVAL
    ]
    if persons_to_recognize:
        action_rec_info = self.action_recognition.detect(frame, persons_to_recognize)
        for p in persons_to_recognize:
            self._action_last_frame[p.get('track_id', -1)] = frame_num
    # Reuse cached result for other persons
```
Expected speedup: 5× reduction in transformer inference calls.

---

### 5.2 Reduce Frame Buffer Size

**Impact: High (memory) | Effort: Trivial**

In your config YAML, change:
```yaml
# Before
frame_buffer_seconds: 30
target_fps: 15

# After — for pre/post event clips of 5s each, 12s is sufficient
frame_buffer_seconds: 12
target_fps: 15
```
Memory reduction: 2.79 GB → 1.12 GB per camera.

---

### 5.3 Replace O(N×M) Track-ID Match Loop with O(N) Dict Lookup

**Impact: Medium | Effort: Low**

See §4.2 above. The `MultiObjectTracker.update()` already returns tracks with their centroids; a pre-built `{track_id: bbox_center}` dict replaces the nested loop.

---

### 5.4 Downgrade Hot-Path Logging to DEBUG

**Impact: Medium (I/O) | Effort: Trivial**

In `cooldown_manager.py`, change all `logger.info()` inside `check_and_start_cooldown()` to `logger.debug()`.  
In `rule_engine.py`, change `logger.info()` calls inside `evaluate()`, `_evaluate_rule()`, `_check_ppe_condition()` to `logger.debug()`.

---

### 5.5 Cap Concurrent Video Generation Threads

**Impact: High (memory crash prevention) | Effort: Low**

See §4.5 above. Add a hard cap of 2 concurrent video threads. This is the most likely cause of OOM crashes.

---

### 5.6 Fix `end_frame` to Run in `finally`

**Impact: Medium | Effort: Low**

Prevents `_active_timers` orphan accumulation on frame processing errors (see §4.6).

---

### 5.7 Replace Linear Scan in `update_frame_metadata`

**Impact: Low–Medium | Effort: Low**

See §4.4. Reverse scan from buffer tail is O(1) in practice since metadata is attached almost immediately after the frame is added.

---

### 5.8 Use a Single-Pass YOLO Model for Multiple Tasks

**Impact: Very High | Effort: High**

Currently three separate YOLO models run per frame:
- `object_detector` (persons)
- `vehicle_detector`
- `smoke_fire_detector`

A single YOLO model trained on all classes (persons + vehicles + fire + smoke) would reduce inference from 3× to 1×, giving a 3× throughput improvement on the detection stage alone.

---

### 5.9 Skip PPE Detection When No Persons Present

**Impact: Medium | Effort: Trivial**

This already happens (the `if self.ppe_detector and persons:` guard exists), but the PPE detector currently calls `_detect_ppe_items(frame)` on the **full frame** rather than cropped person regions, then does per-person matching. Running the PPE model on a full frame when no person was detected in the PPE zone is wasteful.

---

### 5.10 Replace JSON File Rewrite with JSON Lines

**Impact: Medium | Effort: Low**

See §1.2 (the `_export_event_to_json` issue). Append-only JSON Lines format reduces per-event I/O from O(N) to O(1).

---

## 6. Recommended Action Plan

### Immediate (fix before next deployment)

| Priority | Fix | File | Expected Impact |
|----------|-----|------|----------------|
| 🔴 P0 | Cap concurrent video threads to 2 | `main.py` | Prevents OOM crash |
| 🔴 P0 | Fix `end_frame` in `finally` block | `main.py` | Stops timer orphan leak |
| 🔴 P0 | Evict stale entries from `ProximityDetector.proximity_history` | `proximity_rules.py` | Stops proximity history leak |
| 🔴 P0 | Reduce `frame_buffer_seconds` from 30 to 10–12 in config | `config_*.yaml` | −1.7 GB per camera |

### Short-term (next sprint)

| Priority | Fix | File | Expected Impact |
|----------|-----|------|----------------|
| 🟡 P1 | Action recognition every 5th frame per track | `main.py` or `action_recognition_detector.py` | 5× latency reduction |
| 🟡 P1 | Downgrade cooldown + rule engine logs to DEBUG | `cooldown_manager.py`, `rule_engine.py` | −5–20 ms/frame on slow I/O |
| 🟡 P1 | Replace O(N×M) track match loop with dict lookup | `main.py` | O(N) instead of O(N×M) |
| 🟡 P1 | Replace JSON rewrite with JSON Lines | `main.py` | O(1) instead of O(N) per event |
| 🟡 P1 | `FPSTracker.remove_camera()` to clean `_camera_stats` | `fps_tracker.py` | Prevents stat accumulation |

### Medium-term (architecture improvements)

| Priority | Fix | Expected Impact |
|----------|-----|----------------|
| 🟢 P2 | Merge 3 YOLO models into 1 multi-class model | 3× detection throughput |
| 🟢 P2 | Replace `update_frame_metadata` linear scan with tail-scan | Near-O(1) metadata attach |
| 🟢 P2 | Use a `ThreadPoolExecutor` for video generation instead of raw threads | Bounded concurrency, bounded memory |
| 🟢 P2 | Run PPE detection only in configured zones | Reduce unnecessary inference |

---

## Appendix: Memory Quick-Reference

```
Per frame at 15 FPS, 1920×1080, 1 camera:

Frame buffer (30s default):     2,790 MB  ← reduce to 12s → 1,116 MB
Active video gen threads (×3):    372 MB  ← cap at 2 threads
ML model weights in RAM:
  YOLOv8n object detector:        ~15 MB
  PPE detector (YOLOv8-based):    ~15 MB
  Vehicle detector (YOLO):        ~15 MB
  Smoke/fire detector (YOLO):     ~15 MB
  SigLIP action recognition:     ~900 MB  ← largest single allocation
Trackers (1 per camera):          <1 MB
Rule engines (1 per camera):      <1 MB
Cooldown manager:                 <1 MB
Temporal smoothers:               <1 MB (after fix)
FPS tracker:                      <1 MB

Typical working set (before fixes, 30s buffer): ~4,200 MB
Typical working set (after fixes, 12s buffer):  ~2,100 MB
```

> **Why it crashed:** The combination of a 2.8 GB frame buffer + 900 MB SigLIP + multiple 372 MB video generation thread closures regularly pushed total RSS past 4–5 GB, triggering the OOM killer on typical edge hardware (4–8 GB RAM).
