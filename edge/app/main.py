"""
Edge Application Main Entry Point
Safety Compliance System - Edge Node
"""
import logging
import asyncio
import signal
import sys
import time
import argparse
from pathlib import Path
from typing import Optional, Dict, Set, List
from concurrent.futures import ThreadPoolExecutor
# from concurrent.futures import ProcessPoolExecutor
import threading
import yaml


import matplotlib
matplotlib.use("Agg")


# Add project root to sys.path
# This file is in edge/app/main.py, so root is ../../
project_root = str(Path(__file__).resolve().parent.parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)


from profiling_utils import profile, init_csv  # assume file name


# Import FPS tracker components for use in _process_frame
from edge.utils.fps_tracker import ProcessingStage, PerformanceContext

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SafetyComplianceEdge:
    """
    Main edge application for safety compliance monitoring
    Orchestrates cameras, detection, rules, and event generation
    """

    def __init__(self, config_path: str = None, debug: bool = False,
                 events_json_path: Optional[str] = None,
                 video_output_dir: Optional[str] = None,
                 video_clip_duration: float = 1.0,
                 config: Optional[Dict] = None):
        """
        Initialize edge application

        Args:
            config_path: Path to configuration file
            debug: Enable debug-level logging for detailed pipeline tracking
            events_json_path: Optional path to JSON file for event export
            video_output_dir: Optional directory for annotated event videos
        """
        self.config_path = config_path
        # Accept a pre-built config dict directly, avoiding repeated disk reads
        if config is not None:
            self.config = config
        elif config_path is not None:
            self.config = self._load_config(config_path)
        else:
            raise ValueError("Either config or config_path must be provided")
        self.debug_mode = debug
        self.events_json_path = events_json_path
        self.video_output_dir = video_output_dir or self.config.get('clip_output_dir')
        self.video_clip_duration = video_clip_duration
        self._clip_last_written: Dict[str, float] = {}   # camera+rule -> last clip epoch
        self._clip_cooldown_seconds: float = float(
            self.config.get('clip_cooldown_seconds', 120)
        )

        # Components (initialized lazily)
        self.camera_manager = None
        self.frame_buffer = None
        self.batch_queue = None  # Frame batch queue for multi-stream processing
        self.object_detector = None
        self.ppe_detector = None
        self.vehicle_detector = None
        self.smoke_fire_detector = None
        self.tracker = None
        self.schedule_manager = None        # shared — stateless across cameras
        # Per-camera rule/zone runtime. Tracker IDs are NOT unique across
        # cameras, so each camera needs its own zone manager, proximity
        # detector and rule engine — otherwise cooldowns and temporal
        # smoothing from one camera leak into another. See _get_camera_runtime.
        self.zone_managers = {}      # camera_id -> ZoneManager
        self.rule_engines = {}       # camera_id -> RuleEngine
        self._runtime_lock = threading.Lock()
        self._zones_config = []      # raw zone defs from config
        self._rules_template = []    # shared Rule objects, reused by every engine
        self._distance_estimator = None   # kept only as a shared DistanceEstimator fallback
        self._distance_rules_enabled = True
        self._pixels_per_meter = 50
        # Per-camera calibration: populated from config, consumed by _ensure_calibrator.
        self._calibration_configs = {}    # camera_id -> {points, param_x, param_y}
        self._calibrated_cameras = set()  # cameras whose calibrator has been attached
        self.event_buffer = None
        self.upload_queue = None
        self.connectivity_monitor = None
        self.kafka_producer = None
        self.minio_uploader = None
        self.mongo_writer = None
        self.redis_publisher = None
        self.alarm_scheduler = None
        self.action_recognition = None
        
        # Pipeline type
        self.pipeline_type = None  # 'safety' or 'food_inspection'
        
        # Food inspection components
        self.hand_detector = None
        self.food_detector = None
        self.glove_detector = None
        self.hand_tracker = None  # Separate tracker for hands

        # State
        self._running = False
        self._frame_count = 0
        self._start_time = None
        self._stopping_cameras: Set[str] = set()  # cameras mid-removal; drop their frames

        # Per-camera active track IDs — keyed by camera_id so cleanup is camera-scoped
        self._active_track_ids: Dict[str, Set[int]] = {}

        # FPS tracking
        self.fps_tracker = None
        
        # Batch processing
        self._batch_processing_thread = None
        self._batch_enabled = False
        
        # Frame processing thread pool (to prevent blocking capture loop)
        self._frame_executor = None

        # Event export
        self._events_list = []  # List to store events for JSON export
        self._events_file_lock = threading.Lock()  # Lock for thread-safe JSON writing
        
        # Video generation tracking
        self._video_threads = []  # Track video generation threads
        self._video_threads_lock = threading.Lock()  # Lock for thread list

        # Debug visualization video output (full-length per camera, for debugging only)
        debug_vis_config = self.config.get('debug_visualization', {})
        self.debug_video_enabled = debug_vis_config.get('enabled', False)
        self.debug_video_output_dir = debug_vis_config.get('output_dir')
        self.debug_video_draw_detections = debug_vis_config.get('draw_detections', True)
        self.debug_video_draw_tracks = debug_vis_config.get('draw_tracks', True)
        self.debug_video_draw_violations = debug_vis_config.get('draw_violations', True)
        self._debug_video_writers = {}
        self._debug_video_writers_lock = threading.Lock()  # Lock for thread-safe writer creation
        self._debug_frame_queue = {}  # Per-camera frame queues to ensure ordered writing
        self._debug_frame_counters = {}  # Per-camera frame counters

        # --- Metrics tracking for companion JSON file ---
        # PPE compliance: track_id -> set of detected PPE items (populated during frame processing)
        self._metrics_ppe_per_track: Dict[int, Set[str]] = {}  # track_id -> set of detected ppe class names
        self._metrics_ppe_lock = threading.Lock()
        # Recent alerts: list of unique (track_id, rule_id) -> alert dict (logged only once)
        self._metrics_alerts: List[Dict] = []
        self._metrics_seen_violations: Set = set()  # (track_id, rule_id) to deduplicate
        self._metrics_alerts_lock = threading.Lock()
        # Per-camera video path tracking (for knowing which .json to write alongside the video)
        self._metrics_video_paths: Dict[str, str] = {}  # camera_id -> video_path str

        # Setup debug logging if enabled
        if self.debug_mode:
            logging.getLogger().setLevel(logging.DEBUG)
            # Enable detailed logging in specific modules
            logging.getLogger('edge.app.main').setLevel(logging.DEBUG)
            logging.getLogger('edge.rules.rule_engine').setLevel(logging.DEBUG)
            logging.getLogger('edge.rules.cooldown_manager').setLevel(logging.DEBUG)
            logging.getLogger('edge.utils.fps_tracker').setLevel(logging.DEBUG)
            logging.getLogger('edge.detectors.object_detector').setLevel(logging.DEBUG)
            logger.info("Debug mode enabled - detailed logging activated")
        else:
            # In non-debug mode, reduce verbose logging
            logging.getLogger('edge.app.main').setLevel(logging.INFO)
            logging.getLogger('edge.rules.rule_engine').setLevel(logging.WARNING)
            logging.getLogger('edge.rules.cooldown_manager').setLevel(logging.WARNING)
            logging.getLogger('edge.utils.fps_tracker').setLevel(logging.WARNING)
            logging.getLogger('edge.detectors.object_detector').setLevel(logging.WARNING)

        # Setup video output directory (per-event clips)
        if self.video_output_dir:
            from pathlib import Path
            Path(self.video_output_dir).mkdir(parents=True, exist_ok=True)
            logger.info(f"Vo output directory: {self.video_output_dir}")

        # Setup debug visualization video output directory (full-length videos)
        if self.debug_video_enabled:
            from pathlib import Path
            # If no explicit debug output dir is provided, fall back to a sensible default
            if not self.debug_video_output_dir:
                self.debug_video_output_dir = "output/videos/debug"
            Path(self.debug_video_output_dir).mkdir(parents=True, exist_ok=True)
            logger.info(
                f"Debug visualization video output enabled. Directory: {self.debug_video_output_dir}"
            )

        # Setup JSON export file
        if self.events_json_path:
            from pathlib import Path
            Path(self.events_json_path).parent.mkdir(parents=True, exist_ok=True)
            # Initialize with empty array
            import json
            with open(self.events_json_path, 'w') as f:
                json.dump([], f)
            logger.info(f"Events JSON export enabled: {self.events_json_path}")

        if config_path:
            logger.info(f"SafetyComplianceEdge initialized with config: {config_path}")
        else:
            logger.info("SafetyComplianceEdge initialized with in-memory config dict")
        init_csv()
    def _load_config(self, config_path: str) -> Dict:
        """Load configuration from YAML file"""
        with open(config_path, 'r') as f:
            return yaml.safe_load(f)
    # @profile
    def initialize(self):
        """Initialize all components"""
        logger.info("Initializing components...")

        # Import components
        from edge.app.camera_manager import CameraManager, CameraConfig
        from edge.buffering.frame_buffer import MultiCameraFrameBuffer
        from edge.buffering.frame_batch_queue import FrameBatchQueue
        from edge.buffering.event_buffer import EventBuffer, VideoEncoder
        from edge.detectors.object_detector import ObjectDetector
        from edge.detectors.ppe_detector import PPEDetector
        from edge.detectors.vehicle_detector import VehicleDetector
        from edge.detectors.smoke_fire_detector import SmokeFireDetector
        from edge.detectors.action_recognition_detector import ActionRecognitionDetector
        from edge.tracking.bytetrack import MultiObjectTracker
        from edge.rules.zone_rules import ZoneManager
        from edge.rules.schedule_rules import ScheduleManager
        from edge.rules.proximity_rules import ProximityDetector
        from edge.rules.rule_engine import RuleEngine
        from edge.calibration.homography import DistanceEstimator
        from edge.device_agent.connectivity import StoreAndForwardQueue, ConnectivityMonitor
        from edge.device_agent.kafka_producer import KafkaEventProducer
        from edge.utils.fps_tracker import FPSTracker, ProcessingStage
        from edge.rules.alarm_scheduler import AlarmScheduler
        

        # Determine pipeline type
        pipeline_config = self.config.get('pipeline', {})
        self.pipeline_type = pipeline_config.get('type', 'safety')
        logger.info(f"Pipeline type: {self.pipeline_type}")

        # Get config sections
        detection_config = self.config.get('detection', {})
        cameras_config = self.config.get('cameras', [])
        rules_config = self.config.get('rules', {})
        device_config = self.config.get('device', {})

        # Initialize frame buffer
        self.frame_buffer = MultiCameraFrameBuffer(
            default_duration_seconds=self.config.get('frame_buffer_seconds', 30),
            default_fps=self.config.get('target_fps', 15)
        )
        
        # Initialize batch queue if batching is enabled
        batching_config = self.config.get('batching', {})
        self._batch_enabled = batching_config.get('enabled', False)
        
        if self._batch_enabled:
            self.batch_queue = FrameBatchQueue(
                batch_size=batching_config.get('batch_size', 16),
                max_wait_time=batching_config.get('max_wait_time_ms', 100) / 1000.0,
                max_queue_size=batching_config.get('max_queue_size', 10)
            )
            logger.info(f"Batch processing enabled: batch_size={batching_config.get('batch_size', 16)}, "
                      f"max_wait_time={batching_config.get('max_wait_time_ms', 100)}ms")
        else:
            logger.info("Batch processing disabled - using sequential processing")

        # Initialize camera manager
        self.camera_manager = CameraManager(
            frame_callback=self._on_frame,
            max_cameras=self.config.get('max_cameras', 16)
        )

        # Add cameras from config
        # Cache camera configs to avoid lock contention during processing
        self._camera_config_cache: Dict[str, CameraConfig] = {}
        for cam_config in cameras_config:
            camera = CameraConfig(
                camera_id=cam_config['camera_id'],
                rtsp_url=cam_config['rtsp_url'],
                name=cam_config.get('name', ''),
                location=cam_config.get('location', ''),
                enabled=cam_config.get('enabled', True),
                target_fps=cam_config.get('target_fps', 15),
                ppe_required=cam_config.get('ppe_required', []),
                zones_enabled=cam_config.get('zones', [])
            )
            self.camera_manager.add_camera(camera, start=False)
            # Cache the config
            self._camera_config_cache[camera.camera_id] = camera

        # Store per-camera calibration data from the backend-generated config.
        # Each entry is {points: [{x,y},...], param_x: int (cm), param_y: int (cm)}.
        # _ensure_calibrator() converts these to pixel coords on the first frame.
        self._calibration_configs = {}
        for cam_config in cameras_config:
            cam_id = cam_config.get('camera_id', '')
            if cam_id and cam_config.get('calibration'):
                self._calibration_configs[cam_id] = cam_config['calibration']
        logger.info(
            f"Calibration configs loaded for {len(self._calibration_configs)} "
            f"of {len(cameras_config)} camera(s): {list(self._calibration_configs.keys())}"
        )

        # Initialize pipeline-specific components
        device = detection_config.get('device', 'cpu')
        
        if self.pipeline_type == 'food_inspection':
            self._initialize_food_inspection_pipeline(device, detection_config)
        else:
            self._initialize_safety_pipeline(device, detection_config)
        
        # Initialize tracker (used by both pipelines) This only works for single camera if there are multiple cameras there is no camera ID to the tracker
        self.tracker = MultiObjectTracker(
            max_age=self.config.get('tracker_max_age', 30),
            min_hits=self.config.get('tracker_min_hits', 3)
        )

        # Initialize shared rule components.
        # ScheduleManager is stateless across cameras, so it is shared. Zone
        # managers, proximity detectors and rule engines are built PER CAMERA
        # (see _get_camera_runtime) because tracker IDs are not unique across
        # cameras — a shared engine would let one camera's cooldowns and
        # temporal smoothing leak into another's.
        self.schedule_manager = ScheduleManager()

        # Distance estimator (shared — stateless calibration helper).
        # The ProximityDetector that wraps it IS per-camera, because it keeps
        # distance-smoothing history keyed by (person_id, vehicle_id).
        self._distance_estimator = DistanceEstimator()
        self._pixels_per_meter = self.config.get('pixels_per_meter', 50)
        runtime_calibration = self.config.get('generated_runtime', {}).get('calibration', {})
        self._distance_rules_enabled = bool(runtime_calibration.get('distance_rules_enabled', True))
        if not self._distance_rules_enabled:
            missing_ids = runtime_calibration.get('missing_camera_ids', [])
            logger.warning(
                "Distance-based rules disabled due to missing camera calibration: %s",
                ", ".join(missing_ids) if missing_ids else "unknown"
            )

        # Store raw zone definitions. Each camera's ZoneManager is built from
        # only the zones it owns — CameraConfig.zones_enabled holds the slugs.
        self._zones_config = rules_config.get('zones', [])

        # Build the shared rule template once. Rule objects are immutable
        # config and are reused by every per-camera RuleEngine; only the
        # engine's cooldown + smoothing state is per-camera.
        # Uses _rule_from_data so cold init and refresh_config produce
        # identical Rule objects (per-rule zone_ids, not the "all zones"
        # union — see _rule_from_data docstring for why).
        self._rules_template = [
            self._rule_from_data(rule_data)
            for rule_data in rules_config.get('rules', [])
        ]

        # Pre-build the zone manager + rule engine for every configured camera.
        for camera_id in list(self._camera_config_cache.keys()):
            self._get_camera_runtime(camera_id)

        # Initialize event buffer
        video_encoder = VideoEncoder(
            output_dir=self.config.get('clip_output_dir', './event_clips')
        )
        self.event_buffer = EventBuffer(
            frame_buffer=self.frame_buffer,
            video_encoder=video_encoder,
            pre_event_seconds=self.config.get('pre_event_seconds', 5),
            post_event_seconds=self.config.get('post_event_seconds', 5),
            enable_video_clips=self.config.get('enable_video_clips', True)
        )
        if self.video_output_dir:
            self.event_buffer.on_clip_ready = self._handle_clip_ready

        # Initialize Kafka producer if enabled
        kafka_config = self.config.get('kafka', {})
        if kafka_config.get('enabled', False):
            try:
                device_type = detection_config.get('device', 'cpu')
                self.kafka_producer = KafkaEventProducer(
                    bootstrap_servers=kafka_config.get('bootstrap_servers', 'localhost:9092'),
                    topic=kafka_config.get('topic', 'safety-events'),
                    client_id=device_config.get('device_id', 'edge_node_001'),
                    enable_kafka=True,
                    acks=kafka_config.get('acks', 'all'),
                    retries=kafka_config.get('retries', 3)
                )
                logger.info("Kafka producer initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Kafka producer: {e}. Will use HTTP fallback.")
                self.kafka_producer = None
        else:
            logger.info("Kafka disabled in config. Using HTTP for event uploads.")
            self.kafka_producer = None

        # Initialize MinIO uploader
        minio_config = self.config.get('minio', {})
        if minio_config.get('enabled', False):
            try:
                from edge.device_agent.minio_uploader import MinIOUploader
                self.minio_uploader = MinIOUploader(
                    endpoint=minio_config.get('endpoint', 'localhost:9000'),
                    access_key=minio_config.get('access_key', 'minioadmin'),
                    secret_key=minio_config.get('secret_key', 'minioadmin'),
                    bucket_snapshots=minio_config.get('bucket_snapshots', 'snapshots'),
                    bucket_clips=minio_config.get('bucket_clips', 'video-clips'),
                    secure=minio_config.get('secure', False),
                )
                logger.info("MinIO uploader initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize MinIO uploader: {e}. Snapshots will not be uploaded.")
                self.minio_uploader = None
        else:
            logger.info("MinIO disabled in config.")
            self.minio_uploader = None

        # Initialize MongoDB writer
        mongo_config = self.config.get('mongodb', {})
        if mongo_config.get('enabled', False):
            try:
                from edge.device_agent.mongo_writer import MongoWriter
                self.mongo_writer = MongoWriter(
                    uri=mongo_config.get('uri', 'mongodb://localhost:27017/'),
                    database=mongo_config.get('database', 'warehouse_safety'),
                )
                logger.info("MongoDB writer initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize MongoDB writer: {e}. Events will not be written to MongoDB.")
                self.mongo_writer = None
        else:
            logger.info("MongoDB disabled in config.")
            self.mongo_writer = None

        # Initialize Redis alert publisher
        redis_config = self.config.get('redis', {})
        if redis_config.get('enabled', False):
            try:
                from edge.device_agent.redis_client import RedisAlertPublisher
                self.redis_publisher = RedisAlertPublisher(
                    url=redis_config.get('url', 'redis://localhost:6379'),
                    channel=redis_config.get('alerts_channel', 'safety_alerts'),
                )
                logger.info("Redis alert publisher initialized")
            except Exception as e:
                logger.warning(f"Failed to initialize Redis publisher: {e}. Real-time alerts will be disabled.")
                self.redis_publisher = None
        else:
            logger.info("Redis disabled in config.")
            self.redis_publisher = None

        # Initialize store-and-forward queue
        self.upload_queue = StoreAndForwardQueue(
            db_path=self.config.get('queue_db_path', '/tmp/event_queue.db'),
            max_queue_size=self.config.get('max_queue_size', 10000)
        )

        # Set upload handler (use dummy handler if backend is disabled)
        backend_url = device_config.get('backend_url', 'http://localhost:8001')
        if device_config.get('disable_backend_upload', False) or backend_url == 'disabled':
            # Use dummy handler that just marks events as uploaded
            self.upload_queue.set_upload_handler(lambda event: True)
        else:
            self.upload_queue.set_upload_handler(self._upload_event)

        # Initialize connectivity monitor
        backend_url = device_config.get('backend_url', 'http://localhost:8001')
        self.connectivity_monitor = ConnectivityMonitor(
            check_url=f"{backend_url}/health",
            check_interval_seconds=30
        )

        # Initialize FPS tracker
        fps_config = self.config.get('fps_tracking', {})
        self.fps_tracker = FPSTracker(
            window_size=fps_config.get('window_size', 30),
            report_interval=fps_config.get('report_interval_seconds', 5.0)
        )

        # Initialize alarm scheduler
        alarm_config = self.config.get('alarms', {})
        if alarm_config.get('enabled', True):
            self.alarm_scheduler = AlarmScheduler(
                periodic_interval_seconds=alarm_config.get('periodic_interval_seconds', 4.0),
                pre_event_seconds=alarm_config.get('pre_event_seconds', 0.5),
                post_event_seconds=alarm_config.get('post_event_seconds', 0.5),
                alarm_callback=self._send_alarm
            )
            logger.info("Alarm scheduler initialized")
        else:
            logger.info("Alarm scheduler disabled")
            self.alarm_scheduler = None

        logger.info("All components initialized")

    # ── Per-camera rule/zone runtime ──────────────────────────────────────────

    def _build_zone_manager(self, camera_id: str, zone_slugs: list):
        """Build a ZoneManager holding only the zones that belong to one camera.

        zone_slugs are the drawn-polygon zone slugs from CameraConfig.zones_enabled
        (config key ``cameras[].zones``). When empty, the camera gets every zone
        as a safe fallback.
        """
        from edge.rules.zone_rules import ZoneManager, Zone, ZoneType
        zm = ZoneManager()
        wanted = set(zone_slugs or [])
        for zone_data in self._zones_config:
            if wanted and zone_data['id'] not in wanted:
                continue
            zm.add_zone(Zone(
                id=zone_data['id'],
                name=zone_data['name'],
                polygon=[tuple(p) for p in zone_data.get('polygon', [])],
                zone_type=ZoneType(zone_data.get('type', 'restricted')),
                ppe_required=zone_data.get('ppe_required', []),
                vehicles_allowed=zone_data.get('vehicles_allowed', [])
            ))
        if wanted and not zm.zones:
            logger.warning(
                f"[RUNTIME] Camera '{camera_id}' lists zones {sorted(wanted)} but none "
                f"matched the configured zone definitions — camera has no zones."
            )
        return zm

    def _build_rule_engine(self, zone_manager):
        """Build a RuleEngine with its own cooldown + temporal-smoothing state.

        Each camera gets its own ProximityDetector AND its own DistanceEstimator
        so that (a) distance-smoothing history never crosses cameras and (b) the
        calibrator can be swapped in per-camera once the first frame arrives.
        """
        from edge.rules.rule_engine import RuleEngine
        proximity_detector = None
        if self._distance_rules_enabled:
            from edge.rules.proximity_rules import ProximityDetector
            from edge.calibration.homography import DistanceEstimator
            distance_estimator = DistanceEstimator()
            distance_estimator.default_pixels_per_meter = self._pixels_per_meter
            proximity_detector = ProximityDetector(
                distance_estimator=distance_estimator,
                default_pixels_per_meter=self._pixels_per_meter
            )
        engine = RuleEngine(
            zone_manager=zone_manager,
            schedule_manager=self.schedule_manager,
            proximity_detector=proximity_detector
        )
        # add_rule() — not the constructor — is what creates each rule's
        # temporal smoother and registers its cooldown, so call it per rule.
        for rule in self._rules_template:
            engine.add_rule(rule)
        return engine

    def _get_camera_runtime(self, camera_id: str):
        """Return ``(zone_manager, rule_engine)`` for a camera, building lazily.

        Each camera gets isolated zone + rule state: tracker IDs are not unique
        across cameras, so a shared RuleEngine would let one camera's cooldowns
        and temporal smoothing leak into another's.
        """
        engine = self.rule_engines.get(camera_id)
        if engine is not None:
            return self.zone_managers[camera_id], engine

        with self._runtime_lock:
            engine = self.rule_engines.get(camera_id)
            if engine is None:
                cam_cfg = self._camera_config_cache.get(camera_id)
                zone_slugs = list(getattr(cam_cfg, 'zones_enabled', []) or []) if cam_cfg else []
                zone_manager = self._build_zone_manager(camera_id, zone_slugs)
                engine = self._build_rule_engine(zone_manager)
                self.zone_managers[camera_id] = zone_manager
                self.rule_engines[camera_id] = engine
                logger.info(
                    f"[RUNTIME] Built per-camera rule runtime for '{camera_id}': "
                    f"{len(zone_manager.zones)} zone(s), {len(engine.rules)} rule(s)"
                )
            else:
                zone_manager = self.zone_managers[camera_id]
        return zone_manager, engine

    def _drop_camera_runtime(self, camera_id: str):
        """Discard a camera's zone manager + rule engine (and its cooldown state).

        Called on camera removal so a later re-add starts with fresh state.
        """
        with self._runtime_lock:
            self.zone_managers.pop(camera_id, None)
            self.rule_engines.pop(camera_id, None)
        self._calibrated_cameras.discard(camera_id)

    @staticmethod
    def _rule_from_data(rule_data: dict):
        """Build a Rule object from a config dict entry.

        Uses the rule's OWN ``zone_ids`` from the config rather than the
        global "all zones in this config" union. This matters when
        ``refresh_config`` merges multiple PAs of the same pipeline_type:
        each rule must stay scoped to its own zones so PA1's rules don't
        start firing inside PA2's zones (or vice versa).

        An empty ``zone_ids`` means "applies everywhere" — the rule engine's
        ``_check_*_condition`` methods skip the zone filter in that case.
        """
        from edge.rules.rule_engine import Rule, RuleCondition, ConditionType, RuleSeverity
        conditions = [
            RuleCondition(
                type=ConditionType(c['type']),
                parameters=c.get('parameters', {})
            )
            for c in rule_data.get('conditions', [])
        ]
        return Rule(
            id=rule_data['id'],
            name=rule_data['name'],
            conditions=conditions,
            severity=RuleSeverity(rule_data.get('severity', 'medium')),
            zone_ids=list(rule_data.get('zone_ids', [])),
            cooldown_seconds=rule_data.get('cooldown_seconds', 300),
            enabled=rule_data.get('enabled', True),
        )

    def refresh_config(self, new_config: Dict):
        """Merge a new pipeline config into the running edge in place.

        Why merge (vs overwrite): /pipeline/initialize fires on every Start.
        If two different PAs of the same pipeline_type run in parallel,
        overwriting ``_zones_config`` with PA2's zones would wipe PA1's
        zones — and Camera 1's per-camera ZoneManager would silently
        become empty on its next rebuild, so its zoned rules would stop
        firing. Merging keeps both PAs' zones/rules alive simultaneously.

        Per-camera runtimes are dropped ONLY for cameras present in the
        incoming config's ``cameras`` list — i.e. the cameras being
        added or restarted. Cameras still streaming under another PA keep
        their runtime (and their cooldown + temporal-smoothing history).
        """
        rules_config = new_config.get('rules', {})
        cameras_config = new_config.get('cameras', [])
        runtime_calibration = new_config.get('generated_runtime', {}).get('calibration', {})

        new_zones = rules_config.get('zones', [])
        new_rules = rules_config.get('rules', [])
        new_calibrations = {
            cc['camera_id']: cc['calibration']
            for cc in cameras_config
            if cc.get('camera_id') and cc.get('calibration')
        }
        incoming_camera_ids = {
            cc['camera_id'] for cc in cameras_config if cc.get('camera_id')
        }

        with self._runtime_lock:
            # Latest PA's top-level settings (backend_url, debug flags, etc.)
            # win. The authoritative zones/rules/calibration state lives in
            # the dedicated attributes below, not in self.config.
            self.config = new_config

            # Merge zones by slug. New polygon definition wins on conflict
            # so updated zone shapes take effect on the next rebuild.
            zones_by_id = {z['id']: z for z in self._zones_config}
            for z in new_zones:
                zones_by_id[z['id']] = z
            self._zones_config = list(zones_by_id.values())

            # Merge rules by id. New definition wins on conflict so edits
            # to an existing rule (severity, cooldown, conditions) take effect.
            rules_by_id = {r.id: r for r in self._rules_template}
            for rd in new_rules:
                rules_by_id[rd['id']] = self._rule_from_data(rd)
            self._rules_template = list(rules_by_id.values())

            # Per-camera calibration is keyed by camera_id, so simple merge.
            self._calibration_configs.update(new_calibrations)

            # Distance rules are global per pipeline instance. Use OR so
            # once any PA enables them they stay on — cameras without
            # calibration simply won't fire proximity rules.
            new_distance_enabled = bool(
                runtime_calibration.get('distance_rules_enabled', True)
            )
            self._distance_rules_enabled = (
                self._distance_rules_enabled or new_distance_enabled
            )
            self._pixels_per_meter = new_config.get(
                'pixels_per_meter', self._pixels_per_meter
            )

            # Drop per-camera runtimes ONLY for the cameras in this refresh.
            # Cameras still running under a different PA keep theirs and so
            # do not lose cooldown / smoothing state on an unrelated Start.
            for cam_id in incoming_camera_ids:
                self.zone_managers.pop(cam_id, None)
                self.rule_engines.pop(cam_id, None)
                self._calibrated_cameras.discard(cam_id)

        logger.info(
            f"[REFRESH] Merged: {len(self._zones_config)} zone(s), "
            f"{len(self._rules_template)} rule(s), "
            f"{len(self._calibration_configs)} calibrated camera(s), "
            f"distance_rules_enabled={self._distance_rules_enabled}; "
            f"runtimes dropped for {len(incoming_camera_ids)} incoming camera(s)"
        )

    def _ensure_calibrator(self, camera_id: str, frame_size: tuple):
        """Build and attach a GroundPlaneCalibrator for a camera on its first frame.

        This is a no-op after the first successful build. Calibration points are
        stored as normalized 0-1 coordinates in the config; we multiply by the
        actual frame_size here because the homography needs real pixel positions.

        World coordinates are assigned from the UI point layout:
          Point 0 (L-start): (0,        0       ) metres
          Point 1 (L-end):   (length_m, 0       ) metres
          Point 2 (W-end):   (length_m, width_m ) metres
          Point 3 (W-start): (0,        width_m ) metres
        where length_m = param_x / 100 and width_m = param_y / 100.
        """
        if camera_id in self._calibrated_cameras:
            return

        cal = self._calibration_configs.get(camera_id)
        if not cal:
            return

        points_norm = cal.get('points', [])
        param_x_cm  = cal.get('param_x')
        param_y_cm  = cal.get('param_y')

        if len(points_norm) < 4 or not param_x_cm or not param_y_cm:
            logger.warning(
                f"[CALIBRATION] Camera '{camera_id}': incomplete calibration data "
                f"(points={len(points_norm)}, param_x={param_x_cm}, param_y={param_y_cm}) — skipping"
            )
            return

        frame_w, frame_h = frame_size
        length_m = param_x_cm / 100.0
        width_m  = param_y_cm / 100.0

        # World corners that correspond to the four UI points in order
        world_coords = [
            (0.0,      0.0),
            (length_m, 0.0),
            (length_m, width_m),
            (0.0,      width_m),
        ]

        try:
            from edge.calibration.homography import GroundPlaneCalibrator, CalibrationPoint

            cal_points = [
                CalibrationPoint(
                    image_x=float(pt['x']) * frame_w,
                    image_y=float(pt['y']) * frame_h,
                    world_x=wx,
                    world_y=wy,
                    label=f'point_{i}'
                )
                for i, (pt, (wx, wy)) in enumerate(zip(points_norm, world_coords))
            ]

            calibrator = GroundPlaneCalibrator(
                camera_id=camera_id,
                calibration_points=cal_points
            )

            if calibrator.config.homography_matrix is None:
                logger.warning(
                    f"[CALIBRATION] Camera '{camera_id}': cv2.findHomography failed "
                    f"— will use pixel-fallback distance"
                )
                return

            # Attach the calibrator to this camera's per-camera DistanceEstimator
            engine = self.rule_engines.get(camera_id)
            if engine and engine.proximity_detector and engine.proximity_detector.distance_estimator:
                engine.proximity_detector.distance_estimator.set_calibrator(calibrator)
                logger.info(
                    f"[CALIBRATION] Camera '{camera_id}': calibrator attached — "
                    f"confidence={calibrator.config.confidence:.2f}, "
                    f"px/m={calibrator.config.pixels_per_meter:.1f}, "
                    f"frame={frame_w}x{frame_h}"
                )
            else:
                logger.warning(
                    f"[CALIBRATION] Camera '{camera_id}': rule engine or proximity "
                    f"detector not ready — calibrator not attached"
                )
                return

            self._calibrated_cameras.add(camera_id)

        except Exception:
            logger.exception(f"[CALIBRATION] Camera '{camera_id}': failed to build calibrator")

    # @profile
    def _initialize_safety_pipeline(self, device: str, detection_config: dict):
        """Initialize safety compliance pipeline components"""
        logger.info("Initializing Safety Compliance Pipeline...")
        
        from edge.detectors.object_detector import ObjectDetector
        from edge.detectors.ppe_detector import PPEDetector
        from edge.detectors.vehicle_detector import VehicleDetector
        from edge.detectors.smoke_fire_detector import SmokeFireDetector
        from edge.detectors.action_recognition_detector import ActionRecognitionDetector
        
        self.object_detector = ObjectDetector(
            model_path=detection_config.get('key_point_det_model', 'yolov8n.pt'),
            device=device,
            confidence_threshold=detection_config.get('confidence_threshold', 0.5)
        )

        if detection_config.get('enable_ppe', True):
            self.ppe_detector = PPEDetector(
                model_path=detection_config.get('ppe_model', 'models/ppe_detector.pt'),
                device=device,
                default_required_ppe=detection_config.get('default_ppe_required', ['hardhat', 'vest']), 
                confidence_threshold=detection_config.get('confidence_threshold', 0.6)
            )

        if detection_config.get('enable_vehicle', True):
            self.vehicle_detector = VehicleDetector(
                model_path=detection_config.get('vehicle_det_model', 'models/ppe_detector.pt'),
                device=device,
                enabled_classes=detection_config.get('vehicle_classes', ['forklift', 'truck'])
            )

        if detection_config.get('enable_smoke_fire', True):
            self.smoke_fire_detector = SmokeFireDetector(
                model_path=detection_config.get('smoke_fire_model', 'models/smoke_fire.pt'),
                device=device,
                temporal_window=detection_config.get('temporal_window', 10), 
                confidence_threshold=detection_config.get('smoke_fire_conf_threshold', 0.7)
            )
        
        if detection_config.get('enable_action_recognition', True) :
            self.action_recognition = ActionRecognitionDetector(
                model_path=detection_config.get('action_recognition_model', 'models/action_recognition.pt'),
                confidence_threshold=detection_config.get('action_recognition_conf_threshold', 0.6)
            )
        
        logger.info("Safety Compliance Pipeline initialized")
    # @profile
    def _initialize_food_inspection_pipeline(self, device: str, detection_config: dict):
        """Initialize food inspection pipeline components"""
        logger.info("Initializing Food Inspection Pipeline...")
        
        from edge.detectors.hand_detector import HandDetector
        from edge.detectors.food_detector import FoodDetector
        from edge.detectors.glove_detector import GloveDetector
        from edge.tracking.bytetrack import MultiObjectTracker
        
        food_config = self.config.get('food_inspection', {})
        
        # Initialize hand detector
        if food_config.get('hand_detection', {}).get('enabled', True):
            hand_config = food_config.get('hand_detection', {})
            hand_config['device'] = device
            self.hand_detector = HandDetector(hand_config)
            logger.info("Hand detector initialized")
        
        # Initialize food detector
        if food_config.get('food_detection', {}).get('enabled', True):
            food_det_config = food_config.get('food_detection', {})
            food_det_config['device'] = device
            self.food_detector = FoodDetector(food_det_config)
            logger.info("Food detector initialized")
        
        # Initialize glove detector
        if food_config.get('glove_detection', {}).get('enabled', True):
            glove_config = food_config.get('glove_detection', {})
            glove_config['device'] = device
            self.glove_detector = GloveDetector(glove_config)
            logger.info("Glove detector initialized")
        
        # Initialize hand tracker
        if food_config.get('hand_tracking', {}).get('enabled', True):
            track_config = food_config.get('hand_tracking', {})
            self.hand_tracker = MultiObjectTracker(
                max_age=track_config.get('max_age', 30),
                min_hits=track_config.get('min_hits', 3)
            )
            logger.info("Hand tracker initialized")
        
        logger.info("Food Inspection Pipeline initialized")
    # @profile
    def _on_frame(self, camera_id: str, frame, timestamp: float):
        """
        Callback for new frames from camera manager

        Args:
            camera_id: Camera identifier
            frame: Frame data
            timestamp: Frame timestamp
        """
        if camera_id in self._stopping_cameras:
            return

        callback_start = time.time()
        # Use a separate counter for callbacks to avoid confusion with processing counter
        if not hasattr(self, '_callback_count'):
            self._callback_count = 0
        self._callback_count += 1
        callback_num = self._callback_count
        
        try:
            # DEBUG: Log callback entry
            if callback_num <= 10 or callback_num % 50 == 0:
                logger.info(f"[CALLBACK] Frame received from {camera_id} (callback #{callback_num})")
            
            # Add to frame buffer
            buffer_start = time.time()
            self.frame_buffer.add_frame(camera_id, frame, timestamp)
            buffer_time = time.time() - buffer_start
            if self._frame_count < 5:
                logger.debug(f"[CALLBACK] Frame buffer updated in {buffer_time*1000:.2f}ms")

            # Queue for batch processing or process immediately
            if self._batch_enabled and self.batch_queue:
                # Add to batch queue for GPU batch processing
                self.batch_queue.add_frame(camera_id, frame, timestamp)
                logger.debug(f"Frame queued from {camera_id} (queue size: {self.batch_queue.get_queue_size(camera_id)}, total: {self.batch_queue.get_queue_size()})")
            else:
                # Process frame in thread pool to avoid blocking capture loop
                if self._frame_executor:
                    submit_start = time.time()
                    future = self._frame_executor.submit(self._process_frame, camera_id, frame, timestamp)
                    submit_time = time.time() - submit_start
                    if callback_num <= 5:
                        logger.info(f"[CALLBACK] Frame {callback_num} submitted to thread pool in {submit_time*1000:.2f}ms")
                    # Store future for monitoring (optional)
                    if not hasattr(self, '_frame_futures'):
                        self._frame_futures = []
                    self._frame_futures.append((camera_id, future, time.time(), callback_num))
                    # Clean old futures (keep last 20)
                    if len(self._frame_futures) > 20:
                        self._frame_futures.pop(0)
                    
                    # Check for stuck futures (older than 5 seconds) - more aggressive monitoring
                    current_time = time.time()
                    stuck_futures = [(cam, cb_num, current_time - submit_time) 
                                   for cam, fut, submit_time, cb_num in self._frame_futures 
                                   if not fut.done() and (current_time - submit_time) > 5.0]
                    if stuck_futures:
                        logger.warning(f"[CALLBACK] WARNING: {len(stuck_futures)} frames appear stuck (>5s): {stuck_futures}")
                        # Log thread pool status
                        if hasattr(self._frame_executor, '_threads'):
                            logger.warning(f"[CALLBACK] Thread pool status: {len(self._frame_executor._threads)} threads, {self._frame_executor._work_queue.qsize()} queued")
                else:
                    # Fallback to synchronous processing if executor not started
                    logger.warning(f"[CALLBACK] Thread pool not available! Processing synchronously (this will block capture loop)")
                    try:
                        frame_start_time = time.time()
                        self._process_frame(camera_id, frame, timestamp)
                        frame_process_time = time.time() - frame_start_time
                        if self._frame_count <= 5 or self._frame_count % 30 == 0:
                            logger.info(f"Frame {self._frame_count} processed in {frame_process_time:.3f}s from {camera_id}")
                    except Exception as e:
                        logger.error(f"Error in frame processing callback: {e}", exc_info=True)
            
            callback_time = time.time() - callback_start
            if callback_num <= 5:
                logger.debug(f"[CALLBACK] Callback #{callback_num} completed in {callback_time*1000:.2f}ms")

        except Exception as e:
            logger.error(f"[CALLBACK] Error processing frame from {camera_id}: {e}", exc_info=True)
    # @profile
    def _process_frame(self, camera_id: str, frame, timestamp: float):
        """Process a single frame through the detection pipeline"""
        if self.pipeline_type == 'food_inspection':
            self._process_frame_food_inspection(camera_id, frame, timestamp)
        else:
            self._process_frame_safety(camera_id, frame, timestamp)
    # @profile
    def _process_frame_safety(self, camera_id: str, frame, timestamp: float):
        """Process frame for safety compliance pipeline (original implementation)"""
        process_start = time.time()
        frame_num = self._frame_count + 1
        self._frame_count = frame_num
        
        thread_name = threading.current_thread().name
        # Log frame start only in debug mode or every 100 frames for progress tracking
        if self.debug_mode or frame_num % 100 == 0:
            logger.info(f"[PROCESS] Starting frame {frame_num} from {camera_id} (thread: {thread_name})")

        try:
            # Start FPS tracking
            # Log STEP 1 (only in debug mode for verbose logging)
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 1 - Calling fps_tracker.start_frame...")
            try:
                frame_token = self.fps_tracker.start_frame(camera_id, frame_num)
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 1 DONE - fps_tracker.start_frame returned: {frame_token}")
            except Exception as e:
                logger.error(f"[PROCESS] Frame {frame_num}: STEP 1 FAILED - fps_tracker.start_frame error: {e}", exc_info=True)
                raise

            # Get camera config (use cache to avoid lock contention)
            # Log STEP 2 (only in debug mode for verbose logging)
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 2 - Getting camera config...")
            try:
                config_start = time.time()
                # Use cached config if available, otherwise try to get from manager
                if hasattr(self, '_camera_config_cache') and camera_id in self._camera_config_cache:
                    camera_config = self._camera_config_cache[camera_id]
                    config_time = time.time() - config_start
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 2 DONE - Camera config from cache (took {config_time*1000:.2f}ms)")
                else:
                    # Fallback to manager (with timeout protection)
                    camera_config = self.camera_manager.get_config(camera_id)
                    config_time = time.time() - config_start
                    if config_time > 0.01:  # Log if it takes more than 10ms
                        logger.warning(f"[PROCESS] Frame {frame_num}: get_config took {config_time*1000:.2f}ms")
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 2 DONE - Camera config retrieved: {camera_config is not None} (took {config_time*1000:.2f}ms)")
            except Exception as e:
                logger.error(f"[PROCESS] Frame {frame_num}: STEP 2 FAILED - get_config error: {e}", exc_info=True)
                raise
            
            # Log STEP 3 start for all frames to track where they might be stuck
            # Log STEP 3 (only in debug mode for verbose logging)
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 3 - Getting frame size...")
            try:
                frame_size = (frame.shape[1], frame.shape[0])
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 3 DONE - size={frame_size}, shape={frame.shape}")
            except Exception as e:
                logger.error(f"[PROCESS] Frame {frame_num}: STEP 3 FAILED - frame size error: {e}", exc_info=True)
                raise

            # Skip processing if this camera is being stopped — it may have been
            # submitted to the executor before stop_camera ran, and rebuilding its
            # runtime here would undo the cleanup done by _drop_camera_runtime.
            if camera_id in self._stopping_cameras:
                return

            # Resolve this camera's isolated zone manager + rule engine so its
            # zones, cooldowns and temporal smoothing never mix with other cameras.
            zone_manager, rule_engine = self._get_camera_runtime(camera_id)
            # Build and attach the GroundPlaneCalibrator on the first frame once
            # frame_size is known. No-op on every subsequent frame.
            self._ensure_calibrator(camera_id, frame_size)

            # Run object detection with timeout protection
            detection_start = time.time()
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 4 - Running object detection...")
            try:
                with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.OBJECT_DETECTION, frame_token):

                    # person detection model
                    detections = self.object_detector.detect(frame)


                    # ppe_detection model on the frame level. PPE detection has persons
                    # detections = self.ppe_detector._detect_ppe_items(frame)


                detection_time = time.time() - detection_start
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: Object detection completed in {detection_time:.3f}s - {len(detections)} detections")
            except Exception as e:
                detection_time = time.time() - detection_start
                logger.error(f"[PROCESS] Frame {frame_num}: Object detection FAILED after {detection_time:.3f}s: {e}", exc_info=True)
                detections = []
                raise  # Re-raise to be caught by outer try-except

            if self.vehicle_detector:
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 7 - Running vehicle detection...")
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.VEHICLE_DETECTION, frame_token):
                        # vehicles = self.vehicle_detector.detect_from_object_detections(detections)
                        vehicle_detection = self.vehicle_detector.detect(frame)
                        # vehicles = self.vehicle_detector.detect_from_object_detections(vehicle_detection)

                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 7 DONE - Found {len(vehicle_detection)} vehicles")
                except Exception as e:
                    logger.error(f"[PROCESS] Frame {frame_num}: STEP 7 FAILED - Vehicle detection error: {e}", exc_info=True)
                    vehicles = []
                    vehicle_detection = []

            if vehicle_detection :
                for det in vehicle_detection :
                    detections.append(det)
            
            # Update tracker
            tracked_objects = []
            if detections :

                import numpy as np
                tracking_start = time.time()
                
                # give only person and vehicle detections to tracker
                person_vehicle_detections = [det for det in detections if det['class_name'].lower() == 'person' or det['class_name'] == 'forklift']  
                # vehicle_detecs = [det for det in vehicle_detection if det['class_name'] == 'forklift']


                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 5 - Updating tracker with {len(detections)} detections...")
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.TRACKING, frame_token):
                        # MulfortiObjectTracker.update() expects list of dicts and returns list of dicts
                        tracked_objects = self.tracker.update(person_vehicle_detections,  camera_id=camera_id)
                    tracking_time = time.time() - tracking_start
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 5 DONE - Tracking completed in {tracking_time:.3f}s - {len(tracked_objects)} tracked objects")
                except Exception as e:
                    tracking_time = time.time() - tracking_start
                    logger.error(f"[PROCESS] Frame {frame_num}: STEP 5 FAILED - Tracking error after {tracking_time:.3f}s: {e}", exc_info=True)
                    tracked_objects = []
                    # Don't raise - continue processing without tracking

                # Update detections with track IDs by matching bboxes
                # The tracker returns tracked objects, we need to match them back to original detections
                if tracked_objects:
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: Matching {len(detections)} detections to {len(tracked_objects)} tracked objects...")
                    for det in detections:

                        # track only the persons as of now
                        if det['class_name'] != 'person' and det['class_name'] != 'forklift':
                            continue

                        det_bbox = det['bbox']
                        # Find matching tracked object by bbox proximity
                        best_match = None
                        min_distance = float('inf')
                        for track in tracked_objects:
                            track_bbox = track['bbox']
                            # Calculate center point distance
                            det_center = ((det_bbox[0] + det_bbox[2]) / 2, (det_bbox[1] + det_bbox[3]) / 2)
                            track_center = ((track_bbox[0] + track_bbox[2]) / 2, (track_bbox[1] + track_bbox[3]) / 2)
                            distance = ((det_center[0] - track_center[0])**2 + (det_center[1] - track_center[1])**2)**0.5
                            if distance < min_distance and distance < 50:  # Threshold of 50 pixels
                                min_distance = distance
                                best_match = track
                        
                        if best_match:
                            det['track_id'] = best_match['track_id']
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: Matched detections to tracked objects")

            # Update active track IDs for this camera
            self._active_track_ids[camera_id] = set(d.get('track_id', -1) for d in detections if d.get('track_id', -1) > 0)


            # Filter persons and vehicles
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 6 - Filtering persons and vehicles...")
            persons = self.object_detector.filter_persons(detections)
            vehicles = []
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 6 DONE - Found {len(persons)} persons")

            

            # Run PPE detection on persons
            detected_ppe = {}
            if self.ppe_detector and persons:
                ppe_start = time.time()
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 8 - Running PPE detection on {len(persons)} persons...")
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.PPE_DETECTION, frame_token):
                        ppe_detections = self.ppe_detector._detect_ppe_items(frame)
                        # for each persons we get related boxes
                        for person in persons:
                            track_id = person.get('track_id', -1)
                            if track_id > -1:
                                # Get zones for this person
                                zones = zone_manager.get_zones_for_bbox(person['bbox'], frame_size)
                                zone_ids = [z.id for z in zones]

                                compliance = self.ppe_detector.check_compliance(
                                    frame=frame,
                                    detections=ppe_detections,
                                    person_bbox=person['bbox'],
                                    zone_ids=zone_ids,
                                    track_id=track_id
                                )
                                detected_ppe[track_id] = set(compliance.get('detected_ppe', []))
                                # --- Metrics: accumulate PPE per track ---
                                with self._metrics_ppe_lock:
                                    if track_id not in self._metrics_ppe_per_track:
                                        self._metrics_ppe_per_track[track_id] = set()
                                    self._metrics_ppe_per_track[track_id].update(
                                        compliance.get('detected_ppe', [])
                                    )
                    ppe_time = time.time() - ppe_start
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 8 DONE - PPE detection completed in {ppe_time:.3f}s")
                except Exception as e:
                    ppe_time = time.time() - ppe_start
                    logger.error(f"[PROCESS] Frame {frame_num}: STEP 8 FAILED - PPE detection error after {ppe_time:.3f}s: {e}", exc_info=True)
                    raise

            # Run smoke/fire detection
            smoke_fire_alerts = []
            if self.smoke_fire_detector:
                smoke_start = time.time()
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 9 - Running smoke/fire detection...")
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.SMOKE_FIRE_DETECTION, frame_token):
                        smoke_fire_alerts = self.smoke_fire_detector.detect(frame)
                    smoke_time = time.time() - smoke_start
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 9 DONE - Smoke/fire detection completed in {smoke_time:.3f}s - {len(smoke_fire_alerts)} alerts")
                except Exception as e:
                    smoke_time = time.time() - smoke_start
                    logger.error(f"[PROCESS] Frame {frame_num}: STEP 9 FAILED - Smoke/fire detection error after {smoke_time:.3f}s: {e}", exc_info=True)
                    smoke_fire_alerts = []

            action_rec_info = []
            # logger.info(f"Action recognition is available self.action_recognition : {self.action_recognition}")
            if self.action_recognition :
                action_start = time.time()
                if self.debug_mode :
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 9 - Running action recognition detection...")
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.ACTION_RECOGNITION, frame_token):
                        action_rec_info = self.action_recognition.detect(frame, detections)
                    action_time = time.time() - action_start
                    if self.debug_mode:
                        logger.info(f"[PROCESS] Frame {frame_num}: STEP 9 DONE - action detection completed in {action_time:.3f}s - {len(action_rec_info)} alerts")
                except Exception as e:
                    smoke_time = time.time() - action_start
                    logger.error(f"[PROCESS] Frame {frame_num}: STEP 9 FAILED - action detection error after {action_time:.3f}s: {e}", exc_info=True)
                    action_rec_info = []


                # print all the detections, actions which were detected.
                # logger.info(f"[PROCESS] Frame {frame_num}: STEP 9.5 - action_info {action_rec_info}")

            # Evaluate rules
            rule_start = time.time()
            if self.debug_mode:
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 10 - Evaluating rules...")
                logger.info(f"[PROCESS] Frame {frame_num}: STEP 10 - About to call rule_engine.evaluate() with {len(detections)} detections, {len(detected_ppe) if detected_ppe else 0} PPE entries")
            try:
                # Call evaluate() directly without PerformanceContext to avoid potential deadlock
                eval_start = time.time()
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 10 - Calling rule_engine.evaluate() NOW...")

                violations = rule_engine.evaluate(
                    detections=detections,
                    frame_size=frame_size,
                    detected_ppe=detected_ppe,
                    smoke_fire_alerts=smoke_fire_alerts,
                    detected_actions=action_rec_info
                )
                eval_time = time.time() - eval_start
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 10 - rule_engine.evaluate() returned in {eval_time:.3f}s with {len(violations)} violations")
                rule_time = time.time() - rule_start
                if self.debug_mode:
                    logger.info(f"[PROCESS] Frame {frame_num}: STEP 10 DONE - Rule evaluation completed in {rule_time:.3f}s - {len(violations)} violations")
            except Exception as e:
                rule_time = time.time() - rule_start
                logger.error(f"[PROCESS] Frame {frame_num}: STEP 10 FAILED - Rule evaluation error after {rule_time:.3f}s: {e}", exc_info=True)
                violations = []
                # Don't raise - continue processing even if rule evaluation fails
                logger.warning(f"[PROCESS] Frame {frame_num}: Continuing without rule evaluation results")

            # Register violations with alarm scheduler for periodic alarms
            if self.alarm_scheduler and violations:
                for violation in violations:
                    for track_id in violation.track_ids:
                        violation_details = {
                            'rule_name': violation.rule_name,
                            'severity': violation.severity.value,
                            'zone_id': violation.zone_id,
                            'details': violation.details
                        }
                        self.alarm_scheduler.register_violation(
                            track_id=track_id,
                            rule_id=violation.rule_id,
                            camera_id=camera_id,
                            violation_details=violation_details
                        )

            # --- Metrics: record unique violations as recent alerts ---
            if violations:
                import datetime as _dt
                for violation in violations:
                    # Use track_ids if available; otherwise use a pseudo sentinel so
                    # violations with no specific track (smoke/fire/action/falling) are still logged.
                    track_id_list = list(violation.track_ids) if violation.track_ids else [-1]
                    for track_id in track_id_list:
                        dedup_key = (track_id, violation.rule_id)
                        with self._metrics_alerts_lock:
                            if dedup_key not in self._metrics_seen_violations:
                                self._metrics_seen_violations.add(dedup_key)
                                self._metrics_alerts.append({
                                    'time': _dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                                    'type': violation.rule_name if violation.rule_name else str(violation.rule_id),
                                    'location': violation.zone_id if violation.zone_id else camera_id,
                                })

            # append smoke and fire detection alerts to the detection list
            if smoke_fire_alerts != [] :
                for det in smoke_fire_alerts :
                    detections.append(det)

            # Store per-frame detections in frame buffer after all detectors have run
            # (persons + vehicles + smoke/fire all present in detections at this point)
            self.frame_buffer.update_frame_metadata(
                camera_id, timestamp, {'detections': detections, 'timestamp': timestamp}
            )
                    
            # Debug visualization: write annotated full-length frame if enabled
            if self.debug_video_enabled:
                try:
                    self._write_debug_frame_safety(
                        camera_id=camera_id,
                        frame=frame,
                        detections=detections,
                        tracked_objects=tracked_objects,
                        violations=violations,
                    )
                except Exception as e:
                    logger.error(f"[DEBUG_VIDEO] Failed to write safety debug frame: {e}", exc_info=True)

            # Generate events for violations
            if violations:
                event_start = time.time()
                logger.info(f"[PROCESS] Frame {frame_num}: Creating {len(violations)} events...")
                with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.EVENT_CREATION, frame_token):
                    for violation in violations:
                        self._create_event(camera_id, violation, current_frame=frame, frame_timestamp=timestamp)
                event_time = time.time() - event_start
                logger.info(f"[PROCESS] Frame {frame_num}: Events created in {event_time:.3f}s")

            # End FPS tracking for this frame
            try:
                self.fps_tracker.end_frame(frame_token, camera_id, frame_num)
            except Exception as e:
                logger.error(f"[PROCESS] Frame {frame_num}: Error in fps_tracker.end_frame: {e}", exc_info=True)
            
            process_time = time.time() - process_start
            # Log completion only in debug mode, or if there are violations, or every 100 frames
            if self.debug_mode or violations or frame_num % 100 == 0:
                logger.info(f"[PROCESS] Frame {frame_num} COMPLETED in {process_time:.3f}s total (detections: {len(detections)}, violations: {len(violations)})")
            
            # Log warning if frame took too long
            if process_time > 1.0:
                logger.warning(f"[PROCESS] Frame {frame_num} took {process_time:.3f}s (slow!)")

            # Periodic cleanup
            if self._frame_count % 100 == 0:
                cam_track_ids = self._active_track_ids.get(camera_id, set())
                rule_engine.cleanup_stale_tracks(cam_track_ids)

                # Cleanup stale violations in alarm scheduler — scoped to this camera only
                if self.alarm_scheduler:
                    self.alarm_scheduler.cleanup_stale_violations(camera_id, cam_track_ids)

                # Purge metrics for tracks that are no longer visible on this camera
                with self._metrics_ppe_lock:
                    for tid in [t for t in self._metrics_ppe_per_track if t not in cam_track_ids]:
                        del self._metrics_ppe_per_track[tid]
                with self._metrics_alerts_lock:
                    stale_seen = [k for k in self._metrics_seen_violations if k[0] not in cam_track_ids]
                    for k in stale_seen:
                        self._metrics_seen_violations.discard(k)
                    if len(self._metrics_alerts) > 1000:
                        self._metrics_alerts = self._metrics_alerts[-1000:]

        except Exception as e:
            process_time = time.time() - process_start
            logger.error(f"[PROCESS] Frame {frame_num} FAILED after {process_time:.3f}s: {e}", exc_info=True)
            # Re-raise to ensure thread pool knows it failed
            raise
    # @profile
    def _process_frame_food_inspection(self, camera_id: str, frame, timestamp: float):
        """Process frame for food inspection pipeline"""
        process_start = time.time()
        frame_num = self._frame_count + 1
        self._frame_count = frame_num
        
        thread_name = threading.current_thread().name
        if self.debug_mode or frame_num % 100 == 0:
            logger.info(f"[FOOD_INSPECTION] Starting frame {frame_num} from {camera_id} (thread: {thread_name})")
        
        try:
            # Start FPS tracking
            frame_token = self.fps_tracker.start_frame(camera_id, frame_num)
            
            # Get camera config
            if hasattr(self, '_camera_config_cache') and camera_id in self._camera_config_cache:
                camera_config = self._camera_config_cache[camera_id]
            else:
                camera_config = self.camera_manager.get_config(camera_id)
            
            frame_size = (frame.shape[1], frame.shape[0])

            if camera_id in self._stopping_cameras:
                return

            # Resolve this camera's isolated rule engine (own cooldown +
            # temporal-smoothing state, since hand track IDs are not unique
            # across cameras).
            _, rule_engine = self._get_camera_runtime(camera_id)
            self._ensure_calibrator(camera_id, frame_size)

            # 1. Detect hands
            hands = []
            if self.hand_detector:
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.OBJECT_DETECTION, frame_token):
                        hands = self.hand_detector.detect(frame)
                    if self.debug_mode:
                        logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Detected {len(hands)} hands")
                except Exception as e:
                    logger.error(f"[FOOD_INSPECTION] Frame {frame_num}: Hand detection error: {e}", exc_info=True)
                    hands = []
            
            # 2. Track hands
            tracked_hands = []
            if self.hand_tracker and hands:
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.TRACKING, frame_token):
                        tracked_hands = self.hand_tracker.update(hands, camera_id=camera_id)
                    if self.debug_mode:
                        logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Tracking {len(tracked_hands)} hands")
                except Exception as e:
                    logger.error(f"[FOOD_INSPECTION] Frame {frame_num}: Hand tracking error: {e}", exc_info=True)
                    tracked_hands = hands  # Use untracked hands as fallback
            
            # Update active track IDs for this camera
            hand_track_ids = set()
            for hand in tracked_hands:
                if 'track_id' in hand and hand['track_id'] > 0:
                    hand_track_ids.add(hand['track_id'])
            self._active_track_ids[camera_id] = hand_track_ids
            
            # 3. Detect food objects
            food_objects = []
            if self.food_detector:
                try:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.OBJECT_DETECTION, frame_token):
                        food_objects = self.food_detector.detect(frame)
                    if self.debug_mode:
                        if food_objects:
                            food_classes = [f.get('class', 'unknown') for f in food_objects]
                            logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Detected {len(food_objects)} food objects: {food_classes}")
                        else:
                            logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: No food objects detected")
                except Exception as e:
                    logger.error(f"[FOOD_INSPECTION] Frame {frame_num}: Food detection error: {e}", exc_info=True)
                    food_objects = []
            
            # 4. Detect gloves on hands (use tracked hands if available, otherwise original hands)
            glove_detections = []
            hands_for_glove_detection = tracked_hands if tracked_hands else hands
            if self.glove_detector and hands_for_glove_detection:
                try:
                    hand_bboxes = [h['bbox'] for h in hands_for_glove_detection]
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.PPE_DETECTION, frame_token):
                        glove_detections = self.glove_detector.detect_gloves(frame, hand_bboxes)
                    
                    # Match glove detections to tracked hands
                    # Since glove_detections are in the same order as hands_for_glove_detection,
                    # we can match by index first, then fall back to IoU if needed
                    for idx, hand in enumerate(tracked_hands):
                        hand_bbox = hand['bbox']
                        best_match = None
                        
                        # First try to match by index (if order is preserved)
                        if idx < len(glove_detections):
                            gd = glove_detections[idx]
                            gd_bbox = gd['bbox']
                            # Verify it's the same hand by checking IoU
                            iou = self._calculate_iou(hand_bbox, gd_bbox)
                            if iou > 0.5:  # High confidence it's the same hand
                                best_match = gd
                        
                        # If index matching failed, try IoU matching
                        if not best_match:
                            best_iou = 0.0
                            for gd in glove_detections:
                                gd_bbox = gd['bbox']
                                iou = self._calculate_iou(hand_bbox, gd_bbox)
                                if iou > best_iou and iou > 0.2:  # Lower threshold for better matching
                                    best_iou = iou
                                    best_match = gd
                        
                        if best_match:
                            hand['has_gloves'] = best_match.get('has_gloves', False)
                            hand['glove_confidence'] = best_match.get('confidence', 0.0)
                            if self.debug_mode and idx < 3:  # Log first few for debugging
                                logger.debug(f"[FOOD_INSPECTION] Hand {hand.get('track_id', idx)}: has_gloves={hand['has_gloves']}, confidence={hand['glove_confidence']:.2f}")
                        else:
                            # If no match found, set to False (no gloves) rather than None
                            # This ensures we show a status rather than unknown
                            hand['has_gloves'] = False
                            hand['glove_confidence'] = 0.0
                            if self.debug_mode:
                                logger.debug(f"[FOOD_INSPECTION] Hand {hand.get('track_id', idx)}: No glove detection match found")
                    
                    if self.debug_mode:
                        gloves_count = sum(1 for h in tracked_hands if h.get('has_gloves') is True)
                        no_gloves_count = sum(1 for h in tracked_hands if h.get('has_gloves') is False)
                        unknown_count = sum(1 for h in tracked_hands if h.get('has_gloves') is None)
                        logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Gloves detected: {gloves_count} yes, {no_gloves_count} no, {unknown_count} unknown")
                except Exception as e:
                    logger.error(f"[FOOD_INSPECTION] Frame {frame_num}: Glove detection error: {e}", exc_info=True)
                    glove_detections = []
                    # Set to False (no gloves) rather than None for all hands if detection failed
                    for hand in tracked_hands:
                        hand['has_gloves'] = False
                        hand['glove_confidence'] = 0.0
            
            # 5. Evaluate food inspection rules
            violations = []
            if rule_engine:
                try:
                    violations = rule_engine.evaluate_food_inspection(
                        hands=tracked_hands,
                        food_objects=food_objects,
                        glove_detections=glove_detections,
                        frame_size=frame_size
                    )
                    if self.debug_mode:
                        logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Found {len(violations)} violations")
                except Exception as e:
                    logger.error(f"[FOOD_INSPECTION] Frame {frame_num}: Rule evaluation error: {e}", exc_info=True)
                    violations = []
            
            # 6. Register violations with alarm scheduler for periodic alarms
            if self.alarm_scheduler and violations:
                for violation in violations:
                    for track_id in violation.track_ids:
                        violation_details = {
                            'rule_name': violation.rule_name,
                            'severity': violation.severity.value,
                            'zone_id': violation.zone_id,
                            'details': violation.details
                        }
                        self.alarm_scheduler.register_violation(
                            track_id=track_id,
                            rule_id=violation.rule_id,
                            camera_id=camera_id,
                            violation_details=violation_details
                        )
            
            # Debug visualization: write annotated full-length frame if enabled
            if self.debug_video_enabled:
                try:
                    self._write_debug_frame_food(
                        camera_id=camera_id,
                        frame=frame,
                        hands=tracked_hands,
                        food_objects=food_objects,
                        glove_detections=glove_detections,
                        violations=violations,
                    )
                except Exception as e:
                    logger.error(f"[DEBUG_VIDEO] Failed to write food inspection debug frame: {e}", exc_info=True)

            # 7. Generate events for violations
            if violations:
                event_start = time.time()
                logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Creating {len(violations)} events...")
                with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.EVENT_CREATION, frame_token):
                    for violation in violations:
                        self._create_event(camera_id, violation, current_frame=frame, frame_timestamp=timestamp)
                event_time = time.time() - event_start
                logger.info(f"[FOOD_INSPECTION] Frame {frame_num}: Events created in {event_time:.3f}s")
            
            # End FPS tracking
            self.fps_tracker.end_frame(frame_token, camera_id, frame_num)
            
            process_time = time.time() - process_start
            if self.debug_mode or violations or frame_num % 100 == 0:
                logger.info(f"[FOOD_INSPECTION] Frame {frame_num} COMPLETED in {process_time:.3f}s (hands: {len(tracked_hands)}, food: {len(food_objects)}, violations: {len(violations)})")
            
            # Periodic cleanup
            if self._frame_count % 100 == 0:
                if self.hand_tracker:
                    # Cleanup stale hand tracks
                    self.hand_tracker.update([])  # Pass empty to trigger cleanup

                # Cleanup stale violations in alarm scheduler — scoped to this camera only
                cam_track_ids = self._active_track_ids.get(camera_id, set())
                if self.alarm_scheduler:
                    self.alarm_scheduler.cleanup_stale_violations(camera_id, cam_track_ids)

                # Purge metrics for tracks that are no longer visible on this camera
                with self._metrics_alerts_lock:
                    stale_seen = [k for k in self._metrics_seen_violations if k[0] not in cam_track_ids]
                    for k in stale_seen:
                        self._metrics_seen_violations.discard(k)
                    if len(self._metrics_alerts) > 1000:
                        self._metrics_alerts = self._metrics_alerts[-1000:]
            
        except Exception as e:
            process_time = time.time() - process_start
            logger.error(f"[FOOD_INSPECTION] Frame {frame_num} FAILED after {process_time:.3f}s: {e}", exc_info=True)
            raise

    def _process_frame_batch(self, batched_frames):
        """
        Process a batch of frames from multiple cameras using GPU batch inference
        
        Args:
            batched_frames: List of BatchedFrame objects from multiple cameras
        """
        if not batched_frames:
            logger.warning("_process_frame_batch called with empty batch")
            return
        
        import numpy as np
        import threading
        
        # Extract frames, camera IDs, and timestamps
        frames = [bf.frame for bf in batched_frames]
        camera_ids = [bf.camera_id for bf in batched_frames]
        timestamps = [bf.timestamp for bf in batched_frames]
        
        logger.debug(f"Processing batch: {len(frames)} frames from cameras {set(camera_ids)}")
        
        # Batch object detection (GPU-optimized)
        batch_detections = None
        try:
            with PerformanceContext(self.fps_tracker, 'batch', ProcessingStage.OBJECT_DETECTION, 'batch_token'):
                batch_detections = self.object_detector.detect_batch(frames)
            logger.debug(f"Batch detection completed: {[len(d) for d in batch_detections]} detections per frame")
        except Exception as e:
            logger.error(f"Error in batch detection: {e}", exc_info=True)
            return
        
        # Process each frame's detections individually (tracking, PPE, rules are per-camera)
        for i, (camera_id, frame, detections, timestamp) in enumerate(zip(camera_ids, frames, batch_detections, timestamps)):
            try:
                self._frame_count += 1
                
                # Start FPS tracking for this frame
                frame_token = self.fps_tracker.start_frame(camera_id, self._frame_count)
                
                # Get camera config
                camera_config = self.camera_manager.get_config(camera_id)
                frame_size = (frame.shape[1], frame.shape[0])

                if camera_id in self._stopping_cameras:
                    continue

                # Resolve this camera's isolated zone manager + rule engine.
                zone_manager, rule_engine = self._get_camera_runtime(camera_id)
                self._ensure_calibrator(camera_id, frame_size)

                # Update tracker
                if detections:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.TRACKING, frame_token):
                        tracked_objects = self.tracker.update(detections, camera_id=camera_id)
                    
                    # Update detections with track IDs by matching bboxes
                    for det in detections:
                        det_bbox = det['bbox']
                        best_match = None
                        min_distance = float('inf')
                        for track in tracked_objects:
                            track_bbox = track['bbox']
                            det_center = ((det_bbox[0] + det_bbox[2]) / 2, (det_bbox[1] + det_bbox[3]) / 2)
                            track_center = ((track_bbox[0] + track_bbox[2]) / 2, (track_bbox[1] + track_bbox[3]) / 2)
                            distance = ((det_center[0] - track_center[0])**2 + (det_center[1] - track_center[1])**2)**0.5
                            if distance < min_distance and distance < 50:
                                min_distance = distance
                                best_match = track
                        
                        if best_match:
                            det['track_id'] = best_match['track_id']
                
                # Update active track IDs for this camera
                self._active_track_ids[camera_id] = set(d.get('track_id', -1) for d in detections if d.get('track_id', -1) > 0)

                # Filter persons and vehicles
                persons = self.object_detector.filter_persons(detections)
                vehicles = []
                
                if self.vehicle_detector:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.VEHICLE_DETECTION, frame_token):
                        vehicles = self.vehicle_detector.detect_from_object_detections(detections)
                
                # Run PPE detection on persons
                detected_ppe = {}
                if self.ppe_detector and persons:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.PPE_DETECTION, frame_token):
                        for person in persons:
                            track_id = person.get('track_id', -1)
                            if track_id > 0:
                                zones = zone_manager.get_zones_for_bbox(person['bbox'], frame_size)
                                zone_ids = [z.id for z in zones]
                                
                                compliance = self.ppe_detector.check_compliance(
                                    frame=frame,
                                    person_bbox=person['bbox'],
                                    zone_ids=zone_ids,
                                    track_id=track_id
                                )
                                detected_ppe[track_id] = set(compliance.get('detected_ppe', []))
                
                # Run smoke/fire detection
                smoke_fire_alerts = []
                if self.smoke_fire_detector:
                    with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.SMOKE_FIRE_DETECTION, frame_token):
                        smoke_fire_alerts = self.smoke_fire_detector.detect(frame)
                
                # Evaluate rules
                with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.RULE_EVALUATION, frame_token):
                    violations = rule_engine.evaluate(
                        detections=detections,
                        frame_size=frame_size,
                        detected_ppe=detected_ppe,
                        smoke_fire_alerts=smoke_fire_alerts
                    )

                # Debug visualization: write annotated full-length frame if enabled
                if self.debug_video_enabled:
                    try:
                        self._write_debug_frame_safety(
                            camera_id=camera_id,
                            frame=frame,
                            detections=detections,
                            tracked_objects=tracked_objects if detections else [],
                            violations=violations,
                        )
                    except Exception as e:
                        logger.error(f"[DEBUG_VIDEO] Failed to write batched safety debug frame: {e}", exc_info=True)

                # Generate events for violations
                with PerformanceContext(self.fps_tracker, camera_id, ProcessingStage.EVENT_CREATION, frame_token):
                    for violation in violations:
                        self._create_event(camera_id, violation, current_frame=frame, frame_timestamp=timestamp)
                
                # End FPS tracking for this frame
                self.fps_tracker.end_frame(frame_token, camera_id, self._frame_count)
                
            except Exception as e:
                logger.error(f"Error processing batched frame from {camera_id}: {e}", exc_info=True)
        
        # Periodic cleanup — scoped per camera so we only remove that camera's stale tracks.
        if self._frame_count % 100 == 0:
            for cam_id, eng in list(self.rule_engines.items()):
                cam_track_ids = self._active_track_ids.get(cam_id, set())
                eng.cleanup_stale_tracks(cam_track_ids)
                if self.alarm_scheduler:
                    self.alarm_scheduler.cleanup_stale_violations(cam_id, cam_track_ids)

        logger.debug(f"Batch processing completed: {len(batched_frames)} frames processed, total frames: {self._frame_count}")

    def _get_debug_video_writer(self, camera_id: str, frame) -> Optional["cv2.VideoWriter"]:
        """
        Lazily create/get a debug visualization VideoWriter for a camera.

        Writes a single full-length debug video per camera for the current run.
        Thread-safe: uses a lock to prevent multiple writers from being created.
        """
        if not self.debug_video_enabled:
            return None

        try:
            import cv2  # type: ignore
        except ImportError:
            logger.error("[DEBUG_VIDEO] OpenCV not available for debug visualization")
            return None

        # Thread-safe check and creation
        with self._debug_video_writers_lock:
            # Check if writer already exists
            if camera_id in self._debug_video_writers:
                writer = self._debug_video_writers[camera_id]
                if writer is not None and writer.isOpened():
                    return writer

            # Initialize writer for this camera (only one thread will do this)
            from pathlib import Path

            h, w = frame.shape[:2]
            output_dir = Path(self.debug_video_output_dir or "output/videos/debug")
            output_dir.mkdir(parents=True, exist_ok=True)

            # Use the current wall-clock time so each recording session gets a
            # unique filename even when the same camera is stopped and restarted
            # within the same pipeline run.
            timestamp_str = time.strftime("%Y%m%d_%H%M%S", time.localtime())
            video_filename = f"debug_{self.pipeline_type}_{camera_id}_{timestamp_str}.mp4"
            video_path = output_dir / video_filename

            # Try H.264 first (browser-compatible), then fall back to mpeg4-based codecs
            # avc1/H264/h264 produce H.264 streams that all browsers can play natively
            codecs_to_try = ['avc1', 'H264', 'h264', 'mp4v', 'XVID', 'MJPG']
            writer = None
            codec_used = None
            
            for codec in codecs_to_try:
                try:
                    fourcc = cv2.VideoWriter_fourcc(*codec)
                    # Use target_fps if available; otherwise default to 15
                    # Get actual camera FPS if available, otherwise use config
                    target_fps = 15.0
                    if self.camera_manager:
                        cam_config = self.camera_manager.get_config(camera_id)
                        if cam_config and hasattr(cam_config, 'target_fps'):
                            target_fps = float(cam_config.target_fps)
                        elif cam_config and 'target_fps' in cam_config.__dict__:
                            target_fps = float(cam_config.__dict__['target_fps'])
                    
                    if target_fps <= 0:
                        target_fps = self.config.get("target_fps", 15.0)
                    
                    try:
                        target_fps = float(target_fps)
                    except (TypeError, ValueError):
                        target_fps = 15.0
                    
                    # Clamp FPS to reasonable range to avoid shake
                    target_fps = max(1.0, min(target_fps, 30.0))
                    
                    writer = cv2.VideoWriter(str(video_path), fourcc, target_fps, (w, h))
                    
                    if writer.isOpened():
                        codec_used = codec
                        break
                    else:
                        if writer:
                            writer.release()
                        writer = None
                except Exception as e:
                    logger.warning(f"[DEBUG_VIDEO] Failed to open writer with codec {codec}: {e}")
                    if writer:
                        writer.release()
                        writer = None

            if not writer or not writer.isOpened():
                logger.error(f"[DEBUG_VIDEO] Failed to open debug video writer for camera {camera_id}: {video_path}")
                self._debug_video_writers[camera_id] = None
                return None

            logger.info(
                f"[DEBUG_VIDEO] Debug video writer opened for camera {camera_id}: {video_path} "
                f"(fps={target_fps}, size={w}x{h}, codec={codec_used})"
            )
            self._debug_video_writers[camera_id] = writer
            # Track the video path so we can save the companion JSON alongside it
            self._metrics_video_paths[camera_id] = str(video_path)
            return writer

    # ------------------------------------------------------------------
    # Metrics JSON helper
    # ------------------------------------------------------------------
    def _save_metrics_json(self):
        """
        Write a companion <video_basename>.json file for each debug video,
        containing PPE compliance percentages and the recorded unique alerts.
        Called once when the pipeline stops, after video writers are released.
        """
        import json
        from pathlib import Path

        # Define the PPE items we care to report on.
        # These keys should match the labels in the frontend PPE_LABELS.
        # The values are lists of class names that might come from the detectors.
        # We include both the standard PascalCase names from PPEDetector and 
        # the lowercase names typically seen in standard YOLO/ObjectDetector output.
        PPE_REPORT_ITEMS = {
            'hardhat':  ['Hardhat', 'hardhat', 'Helmet', 'helmet'],
            'vest':     ['Safety Vest', 'vest', 'Safety_Vest', 'safety_vest'],
            'shoes':    ['machinery', 'boots', 'shoes', 'Boots', 'Shoes', 'shoe', 'Shoe'],
            'goggles':  ['Safety Cone', 'goggles', 'safety_glasses', 'Glasses', 'glasses', 'Goggles'],
            'mask':     ['Mask', 'mask', 'Face_Mask', 'face_mask'],
        }

        # snapshots
        with self._metrics_ppe_lock:
            all_tracks = {tid: set(items) for tid, items in self._metrics_ppe_per_track.items()}
        with self._metrics_alerts_lock:
            all_alerts = list(self._metrics_alerts)

        total_tracks = len(all_tracks)
        ppe_compliance = {}

        for label, aliases in PPE_REPORT_ITEMS.items():
            if total_tracks == 0:
                ppe_compliance[label] = 0.0
            else:
                # Case-insensitive matching against the aliases
                aliases_lower = [a.lower() for a in aliases]
                count = 0
                for track_id, ppe_set in all_tracks.items():
                    ppe_set_lower = {item.lower() for item in ppe_set}
                    if any(alias_l in ppe_set_lower for alias_l in aliases_lower):
                        count += 1
                
                ppe_compliance[label] = round((count / total_tracks) * 100, 1)

        if self.debug_mode and total_tracks > 0:
            logger.info(f"[METRICS] Aggregated PPE data for {total_tracks} tracks: {ppe_compliance}")

        payload = {
            'ppe_compliance': ppe_compliance,
            'recent_alerts': all_alerts,
        }

        # Write one JSON per camera (each camera gets its own debug video)
        if not self._metrics_video_paths:
            logger.warning('[METRICS] No video paths tracked; skipping JSON export.')
            return

        for camera_id, video_path_str in self._metrics_video_paths.items():
            video_path = Path(video_path_str)
            json_path = video_path.with_suffix('.json')
            try:
                with open(json_path, 'w') as f:
                    json.dump(payload, f, indent=2)
                logger.info(f'[METRICS] Saved companion JSON: {json_path}')
            except Exception as e:
                logger.error(f'[METRICS] Failed to save JSON for {camera_id}: {e}', exc_info=True)


    def _annotate_safety_frame(
        self,
        frame,
        detections,
        tracked_objects,
        violations,
    ):
        """
        Annotate a frame for the safety pipeline with detections, tracks, and violations.

        - Draws all detected objects (optionally)
        - Highlights tracked objects
        - Adds violation labels on top of violating tracked objects
        """
        try:
            import cv2  # type: ignore
        except ImportError:
            return frame

        annotated = frame.copy()

        # Build quick lookup of violating track_ids -> list of violation labels
        violating_tracks = {}
        for v in violations or []:
            for tid in getattr(v, "track_ids", []) or []:
                violating_tracks.setdefault(tid, []).append(v.rule_name)

        # Draw detections
        # Chandana. Check detections are empty or not
        if self.debug_video_draw_detections:
            for det in detections or []:
                # print(det, "det-----")
                bbox = det.get("bbox")
                try :
                    label = det.get("class_name")
                except :
                    label = det.get("label", "obj")
                
                # if action_type == "action" :
                #     # color = (255, 255, 0)
                #     cv2.putText(
                #     annotated,
                #     label,
                #     (5, 5 + 5),
                #     cv2.FONT_HERSHEY_SIMPLEX,
                #     0.4,
                #     (255, 255, 255),
                #     1,
                #     )
                # print(bbox)
                if not bbox or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = map(int, bbox)
                # label = det.get("label", "obj")

                # Chandana added code for plotting
                if label == "fire" :
                    color = (0, 255, 255)
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 1)
                if label == "smoke" :
                    color = (255, 0, 255)
                    cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 1)
                
                

                # if label != "person":
                #     continue
                action_label = det.get("action_label")
                conf = det.get("confidence", 0.0)
                track_id = det.get("track_id")

                # Base color for detections (cyan)
                color = (255, 255, 0)

                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 1)

                text = f"{label}:{conf:.2f}"
                if track_id is not None:
                    text += f" id={track_id}"

                (tw, th), baseline = cv2.getTextSize(
                    text, cv2.FONT_HERSHEY_SIMPLEX, 0.4, 1
                )
                cv2.rectangle(
                    annotated,
                    (x1, max(0, y1 - th - 4)),
                    (x1 + tw, y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (x1 + 10 , y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (0, 0, 0),
                    1,
                )

                if (action_label == "fighting"):
                    action_label = "falling"
                
                cv2.putText(
                    annotated,
                    action_label,
                    (x1, y1 + 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1,
                    (255, 255, 255),
                    1,
                    )

                

        # Draw tracked objects (emphasis)
        if self.debug_video_draw_tracks:
            for track in tracked_objects or []:
                bbox = track.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = map(int, bbox)
                track_id = track.get("track_id", -1)

                # Blue box for tracks
                color = (255, 0, 0)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)

                text = f"ID:{track_id}"
                (tw, th), baseline = cv2.getTextSize(
                    text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                )
                cv2.rectangle(
                    annotated,
                    (x1, max(0, y1 - th - 4)),
                    (x1 + tw, y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (x1, y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1,
                )

                # If this track is in violation, add rule labels on top
                if self.debug_video_draw_violations and track_id in violating_tracks:
                    rules_text = "; ".join(violating_tracks[track_id])
                    viol_color = (0, 0, 255)  # Red
                    (vtw, vth), vbase = cv2.getTextSize(
                        rules_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2
                    )
                    y_top = max(0, y1 - vth - th - 10)
                    cv2.rectangle(
                        annotated,
                        (x1, y_top),
                        (x1 + vtw, y_top + vth + 4),
                        viol_color,
                        -1,
                    )
                    cv2.putText(
                        annotated,
                        rules_text,
                        (x1, y_top + vth),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 255, 255),
                        2,
                    )

        # Global overlay with pipeline and any current violations
        if self.debug_video_draw_violations and violations:
            summary = ", ".join(
                {v.rule_name for v in violations if getattr(v, "rule_name", None)}
            )
            try:
                import cv2  # type: ignore
            except ImportError:
                return annotated
            cv2.putText(
                annotated,
                f"Violations: {summary}",
                (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
            )

        return annotated

    def _annotate_food_frame(
        self,
        frame,
        hands,
        food_objects,
        glove_detections,
        violations,
    ):
        """
        Annotate a frame for the food inspection pipeline.

        - Hands (tracked) with IDs
        - Food objects
        - Glove status
        - Violations over offending hands/objects
        """
        try:
            import cv2  # type: ignore
        except ImportError:
            return frame

        annotated = frame.copy()

        # Violation mapping by track id
        violating_tracks = {}
        for v in violations or []:
            for tid in getattr(v, "track_ids", []) or []:
                violating_tracks.setdefault(tid, []).append(v.rule_name)

        # Draw hands
        if self.debug_video_draw_detections or self.debug_video_draw_tracks:
            for idx, hand in enumerate(hands or []):
                bbox = hand.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = map(int, bbox)
                track_id = hand.get("track_id", hand.get("id", -1))

                # Get glove status from hand dict (set during processing)
                has_gloves = hand.get("has_gloves")
                glove_confidence = hand.get("glove_confidence", 0.0)
                
                # Determine glove status text and color
                # has_gloves can be True, False, or None
                if has_gloves is True:
                    glove_text = f"GLOVES ({glove_confidence:.2f})"
                    glove_color = (0, 255, 0)  # Green for gloves detected
                elif has_gloves is False:
                    glove_text = f"NO GLOVES ({glove_confidence:.2f})"
                    glove_color = (0, 0, 255)  # Red for no gloves
                else:  # has_gloves is None (unknown/not detected)
                    glove_text = "GLOVE STATUS: UNKNOWN"
                    glove_color = (128, 128, 128)  # Gray for unknown
                
                # Use glove color for hand bounding box - always show a color based on status
                color = glove_color
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 3)  # Thicker line for visibility
                
                # Get hand pose information
                hand_pose = hand.get("pose", {})
                pose_state = hand_pose.get("state", "unknown") if hand_pose else "unknown"
                handedness = hand.get("handedness", "Unknown")
                
                # Draw hand landmarks and skeleton if available
                # Check both landmark_coords (pixel coords) and landmarks (MediaPipe object)
                landmark_coords = hand.get("landmark_coords")
                if not landmark_coords and hand.get("landmarks"):
                    # Convert MediaPipe landmarks to pixel coordinates if needed
                    try:
                        import cv2  # type: ignore
                        h_frame, w_frame = annotated.shape[:2]
                        mp_landmarks = hand.get("landmarks")
                        if mp_landmarks and hasattr(mp_landmarks, 'landmark'):
                            landmark_coords = []
                            for lm in mp_landmarks.landmark:
                                landmark_coords.append({
                                    'x': lm.x * w_frame,
                                    'y': lm.y * h_frame,
                                    'z': lm.z * w_frame
                                })
                        else:
                            landmark_coords = None
                    except Exception as e:
                        logger.debug(f"Failed to convert MediaPipe landmarks for hand {track_id}: {e}")
                        landmark_coords = None
                
                # Draw landmarks if available and enabled (like the better working project)
                if self.debug_video_draw_detections:
                    # Try to use MediaPipe landmarks directly (like the better project)
                    mp_landmarks = hand.get("landmarks")
                    if mp_landmarks and hasattr(mp_landmarks, 'landmark'):
                        # Draw landmarks as small circles (like the better working project)
                        h_frame, w_frame = annotated.shape[:2]
                        for landmark in mp_landmarks.landmark:
                            x, y = int(landmark.x * w_frame), int(landmark.y * h_frame)
                            cv2.circle(annotated, (x, y), 2, color, -1)
                    elif landmark_coords and len(landmark_coords) >= 21:
                        # Fallback to drawing from landmark_coords
                        h_frame, w_frame = annotated.shape[:2]
                        for lm in landmark_coords:
                            x, y = int(lm.get('x', 0)), int(lm.get('y', 0))
                            if 0 <= x < w_frame and 0 <= y < h_frame:
                                cv2.circle(annotated, (x, y), 2, color, -1)
                    elif self.debug_mode:
                        logger.debug(f"Hand {track_id}: No landmarks available for drawing")

                # Make glove status more prominent
                text = f"Hand ID:{track_id} | {handedness} | {pose_state} | {glove_text}"
                (tw, th), baseline = cv2.getTextSize(
                    text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                )
                cv2.rectangle(
                    annotated,
                    (x1, max(0, y1 - th - 4)),
                    (x1 + tw, y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (x1, y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1,
                )

                # Violations over hands
                if self.debug_video_draw_violations and track_id in violating_tracks:
                    rules_text = "; ".join(violating_tracks[track_id])
                    viol_color = (0, 0, 255)
                    (vtw, vth), vbase = cv2.getTextSize(
                        rules_text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 2
                    )
                    y_top = max(0, y1 - vth - th - 10)
                    cv2.rectangle(
                        annotated,
                        (x1, y_top),
                        (x1 + vtw, y_top + vth + 4),
                        viol_color,
                        -1,
                    )
                    cv2.putText(
                        annotated,
                        rules_text,
                        (x1, y_top + vth),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.5,
                        (255, 255, 255),
                        2,
                    )

        # Draw food objects
        if self.debug_video_draw_detections:
            for fo in food_objects or []:
                bbox = fo.get("bbox")
                if not bbox or len(bbox) != 4:
                    continue
                x1, y1, x2, y2 = map(int, bbox)
                label = fo.get("class", fo.get("label", "food"))  # Use 'class' from food detector
                original_class = fo.get("original_class", label)  # Show original YOLO class for debugging
                conf = fo.get("confidence", 0.0)

                color = (0, 255, 255)  # Cyan for food
                cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)  # Thicker line
                # Show both mapped class and original class if different
                if original_class != label:
                    text = f"{label} ({original_class}):{conf:.2f}"
                else:
                    text = f"{label}:{conf:.2f}"
                (tw, th), baseline = cv2.getTextSize(
                    text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                )
                cv2.rectangle(
                    annotated,
                    (x1, max(0, y1 - th - 4)),
                    (x1 + tw, y1),
                    color,
                    -1,
                )
                cv2.putText(
                    annotated,
                    text,
                    (x1, y1 - 2),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (0, 0, 0),
                    1,
                )

        # Global overlay
        if self.debug_video_draw_violations and violations:
            summary = ", ".join(
                {v.rule_name for v in violations if getattr(v, "rule_name", None)}
            )
            cv2.putText(
                annotated,
                f"Violations: {summary}",
                (10, 25),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
            )

        return annotated
    
    def _calculate_iou(self, bbox1: List[float], bbox2: List[float]) -> float:
        """
        Calculate Intersection over Union (IoU) between two bounding boxes.
        
        Args:
            bbox1: [x1, y1, x2, y2]
            bbox2: [x1, y1, x2, y2]
        
        Returns:
            IoU value between 0.0 and 1.0
        """
        if len(bbox1) < 4 or len(bbox2) < 4:
            return 0.0
        
        x1_min, y1_min, x1_max, y1_max = bbox1[0], bbox1[1], bbox1[2], bbox1[3]
        x2_min, y2_min, x2_max, y2_max = bbox2[0], bbox2[1], bbox2[2], bbox2[3]
        
        # Calculate intersection
        x_left = max(x1_min, x2_min)
        y_top = max(y1_min, y2_min)
        x_right = min(x1_max, x2_max)
        y_bottom = min(y1_max, y2_max)
        
        if x_right < x_left or y_bottom < y_top:
            return 0.0
        
        intersection = (x_right - x_left) * (y_bottom - y_top)
        
        # Calculate union
        area1 = (x1_max - x1_min) * (y1_max - y1_min)
        area2 = (x2_max - x2_min) * (y2_max - y2_min)
        union = area1 + area2 - intersection
        
        return intersection / union if union > 0 else 0.0
    
    def _draw_hand_skeleton(self, frame, landmark_coords: List[Dict]):
        """
        Draw hand skeleton with landmarks and connections.
        MediaPipe hand landmarks structure:
        0: Wrist
        1-4: Thumb (CMC, MCP, IP, Tip)
        5-8: Index (MCP, PIP, DIP, Tip)
        9-12: Middle (MCP, PIP, DIP, Tip)
        13-16: Ring (MCP, PIP, DIP, Tip)
        17-20: Pinky (MCP, PIP, DIP, Tip)
        """
        if not landmark_coords or len(landmark_coords) < 21:
            return
        
        try:
            import cv2  # type: ignore
        except ImportError:
            return
        
        # Define connections between landmarks (MediaPipe hand structure)
        # Each tuple represents a connection between two landmark indices
        connections = [
            # Wrist to finger bases
            (0, 1), (0, 5), (0, 9), (0, 13), (0, 17),
            # Thumb
            (1, 2), (2, 3), (3, 4),
            # Index finger
            (5, 6), (6, 7), (7, 8),
            # Middle finger
            (9, 10), (10, 11), (11, 12),
            # Ring finger
            (13, 14), (14, 15), (15, 16),
            # Pinky finger
            (17, 18), (18, 19), (19, 20),
            # Connections between finger bases
            (5, 9), (9, 13), (13, 17)
        ]
        
        # Draw connections (skeleton)
        for start_idx, end_idx in connections:
            if start_idx < len(landmark_coords) and end_idx < len(landmark_coords):
                start = landmark_coords[start_idx]
                end = landmark_coords[end_idx]
                cv2.line(
                    frame,
                    (int(start['x']), int(start['y'])),
                    (int(end['x']), int(end['y'])),
                    (0, 255, 0),  # Green for skeleton
                    2
                )
        
        # Draw landmarks (joints)
        for idx, lm in enumerate(landmark_coords):
            x, y = int(lm['x']), int(lm['y'])
            
            # Different colors for different parts
            if idx == 0:  # Wrist
                color = (255, 255, 255)  # White
                radius = 5
            elif idx in [4, 8, 12, 16, 20]:  # Finger tips
                color = (0, 255, 255)  # Cyan
                radius = 4
            else:  # Other joints
                color = (255, 0, 255)  # Magenta
                radius = 3
            
            cv2.circle(frame, (x, y), radius, color, -1)
            # Draw a border for better visibility
            cv2.circle(frame, (x, y), radius + 1, (0, 0, 0), 1)

    def _write_debug_frame_safety(
        self,
        camera_id: str,
        frame,
        detections,
        tracked_objects,
        violations,
    ) -> None:
        """Write a single annotated safety frame to the per-camera debug video."""
        writer = self._get_debug_video_writer(camera_id, frame)
        if writer is None:
            return

        annotated = self._annotate_safety_frame(
            frame=frame,
            detections=detections,
            tracked_objects=tracked_objects,
            violations=violations,
        )

        # Ensure frame size matches writer
        try:
            import cv2  # type: ignore
        except ImportError:
            return

        h, w = frame.shape[:2]
        ah, aw = annotated.shape[:2]
        if (aw, ah) != (w, h):
            annotated = cv2.resize(annotated, (w, h))

        # Thread-safe write: only one thread writes at a time per camera
        with self._debug_video_writers_lock:
            if writer.isOpened():
                writer.write(annotated)

    def _write_debug_frame_food(
        self,
        camera_id: str,
        frame,
        hands,
        food_objects,
        glove_detections,
        violations,
    ) -> None:
        """Write a single annotated food inspection frame to the per-camera debug video."""
        writer = self._get_debug_video_writer(camera_id, frame)
        if writer is None:
            return

        annotated = self._annotate_food_frame(
            frame=frame,
            hands=hands,
            food_objects=food_objects,
            glove_detections=glove_detections,
            violations=violations,
        )

        try:
            import cv2  # type: ignore
        except ImportError:
            return

        h, w = frame.shape[:2]
        ah, aw = annotated.shape[:2]
        if (aw, ah) != (w, h):
            annotated = cv2.resize(annotated, (w, h))

        # Thread-safe write: only one thread writes at a time per camera
        with self._debug_video_writers_lock:
            if writer.isOpened():
                writer.write(annotated)
    
    def _batch_processing_worker(self):
        """Worker thread that processes batches of frames"""
        logger.info("Batch processing worker thread started")
        
        consecutive_empty_cycles = 0
        max_empty_cycles = 100  # Log warning after 100 empty cycles (1 second)
        
        while self._running:
            try:
                # Get batch with blocking wait (1 second timeout)
                batch = self.batch_queue.get_batch_blocking(timeout=1.0)
                
                if batch:
                    logger.debug(f"Processing batch of {len(batch)} frames from {len(set(bf.camera_id for bf in batch))} cameras")
                    consecutive_empty_cycles = 0
                    self._process_frame_batch(batch)
                else:
                    # No frames available
                    consecutive_empty_cycles += 1
                    queue_size = self.batch_queue.get_queue_size() if self.batch_queue else 0
                    
                    if consecutive_empty_cycles >= max_empty_cycles:
                        logger.warning(f"Batch worker: No batches for {consecutive_empty_cycles} cycles. "
                                      f"Queue size: {queue_size}, Total frames added: {self.batch_queue.get_stats().get('total_frames_added', 0) if self.batch_queue else 0}")
                        consecutive_empty_cycles = 0  # Reset counter
                    
                    time.sleep(0.01)  # Small sleep to prevent CPU spinning
                    
            except Exception as e:
                logger.error(f"Error in batch processing worker: {e}", exc_info=True)
                time.sleep(0.1)
        
        logger.info("Batch processing worker thread stopped")
    # @profile
    def _create_event(self, camera_id: str, violation, current_frame=None, frame_timestamp=None):
        """Create event from rule violation
        
        Args:
            camera_id: Camera identifier
            violation: Rule violation object
            current_frame: Optional current frame (for video generation)
            frame_timestamp: Optional frame timestamp
        """
        event = self.event_buffer.create_event(
            camera_id=camera_id,
            rule_id=violation.rule_id,
            severity=violation.severity.value,
            track_ids=violation.track_ids,
            bboxes=violation.bboxes,
            zone_id=violation.zone_id,
            details=violation.details,
            frame_timestamp=frame_timestamp,
        )

        # Use frame buffer snapshot; fall back to the live frame if buffer had nothing
        if not event.snapshot_bytes and current_frame is not None:
            try:
                import cv2 as _cv2
                _, _enc = _cv2.imencode('.jpg', current_frame, [_cv2.IMWRITE_JPEG_QUALITY, 85])
                event.snapshot_bytes = _enc.tobytes()
            except Exception as _e:
                logger.warning(f"Failed to encode current_frame as snapshot: {_e}")

        # Upload snapshot to MinIO (non-blocking, returns object name immediately)
        snapshot_url = None
        if self.minio_uploader and event.snapshot_bytes:
            obj_name = self.minio_uploader.upload_snapshot(
                jpeg_bytes=event.snapshot_bytes,
                event_id=event.id,
                camera_id=event.camera_id,
                timestamp=event.timestamp,
            )
            if obj_name:
                snapshot_url = self.minio_uploader.snapshot_url(obj_name)

        # Build payload (include snapshot URL if available)
        event_payload = event.to_dict()
        if snapshot_url:
            event_payload['snapshot_url'] = snapshot_url

        # Queue for upload to Kafka/HTTP backend
        self.upload_queue.enqueue(
            event_id=event.id,
            camera_id=event.camera_id,
            rule_id=event.rule_id,
            timestamp=event.timestamp,
            severity=event.severity,
            payload=event_payload
        )

        # Persist to MongoDB (non-blocking)
        if self.mongo_writer:
            self.mongo_writer.write_event(event_payload, snapshot_url=snapshot_url)

        # Publish to Kafka directly (bypasses store-and-forward queue which is HTTP-only)
        if self.kafka_producer:
            try:
                device_type = self.config.get('detection', {}).get('device', 'cpu')
                self.kafka_producer.publish_event(event_payload, device_type=device_type)
            except Exception as _e:
                logger.warning(f"Kafka publish failed for event {event.id}: {_e}")

        # Publish high/critical alerts to Redis for real-time dashboard (non-blocking)
        if self.redis_publisher:
            self.redis_publisher.publish_alert(event_payload)

        logger.info(f"Event created: {event.id} ({violation.rule_name})")

        # Schedule pre-event and post-event alarms if alarm scheduler is enabled
        if self.alarm_scheduler:
            for track_id in violation.track_ids:
                violation_details = {
                    'rule_name': violation.rule_name,
                    'severity': violation.severity.value,
                    'zone_id': violation.zone_id,
                    'details': violation.details
                }
                
                # Schedule pre-event alarm (if event hasn't already passed)
                if event.timestamp - self.alarm_scheduler.pre_event_seconds > time.time():
                    self.alarm_scheduler.schedule_pre_event_alarm(
                        event_timestamp=event.timestamp,
                        track_id=track_id,
                        rule_id=violation.rule_id,
                        camera_id=camera_id,
                        violation_details=violation_details
                    )
                
                # Schedule post-event alarm
                self.alarm_scheduler.schedule_post_event_alarm(
                    event_timestamp=event.timestamp,
                    track_id=track_id,
                    rule_id=violation.rule_id,
                    camera_id=camera_id,
                    violation_details=violation_details
                )
                
                # Register violation for periodic alarms
                self.alarm_scheduler.register_violation(
                    track_id=track_id,
                    rule_id=violation.rule_id,
                    camera_id=camera_id,
                    violation_details=violation_details
                )

        # Export to JSON if enabled
        if self.events_json_path:
            self._export_event_to_json(event, violation)

        # Video clip generation is now handled entirely by EventBuffer._generate_clip()
        # which runs in its background thread after post_event_seconds have elapsed.
        # on_clip_ready callback (wired in _initialize_components) then writes to disk,
        # uploads to MinIO, and notifies the backend with the clip URL.
    # @profile
    def _send_alarm(self, track_id: int, rule_id: str, camera_id: str, 
                    violation_details: dict, alarm_type: str):
        """
        Callback to send an alarm
        
        Args:
            track_id: Person track ID
            rule_id: Rule ID
            camera_id: Camera identifier
            violation_details: Violation details
            alarm_type: Type of alarm ('periodic', 'pre_event', 'post_event')
        """
        try:
            # Get rule name from violation details
            rule_name = violation_details.get('rule_name', rule_id)
            
            # Create alarm event
            alarm_event = {
                'camera_id': camera_id,
                'rule_id': rule_id,
                'rule_name': rule_name,
                'track_ids': [track_id],
                'severity': violation_details.get('severity', 'medium'),
                'alarm_type': alarm_type,
                'timestamp': time.time(),
                'details': {
                    **violation_details,
                    'alarm_type': alarm_type,
                    'is_periodic_alarm': alarm_type == 'periodic',
                    'is_pre_event_alarm': alarm_type == 'pre_event',
                    'is_post_event_alarm': alarm_type == 'post_event'
                }
            }
            
            alarm_id = f"alarm_{track_id}_{rule_id}_{int(time.time() * 1000)}"
            alarm_event['id'] = alarm_id

            # Queue for upload (same as regular events)
            self.upload_queue.enqueue(
                event_id=alarm_id,
                camera_id=camera_id,
                rule_id=rule_id,
                timestamp=alarm_event['timestamp'],
                severity=alarm_event['severity'],
                payload=alarm_event
            )

            # Persist alarm to MongoDB (non-blocking)
            if self.mongo_writer:
                self.mongo_writer.write_alarm(alarm_event)

            # Publish high/critical alarms to Redis (non-blocking)
            if self.redis_publisher:
                self.redis_publisher.publish_alert(alarm_event)

            logger.info(f"Alarm sent: type={alarm_type}, track_id={track_id}, rule_id={rule_id}, camera_id={camera_id}")
            
        except Exception as e:
            logger.error(f"Error sending alarm: {e}", exc_info=True)
    # @profile
    def _upload_event(self, event) -> bool:
        """
        Upload event to backend SQL DB via HTTP POST to /api/events.
        Kafka publishing is done directly in _create_event to avoid double-publishing.
        """
        try:
            import requests

            backend_url = self.config.get('device', {}).get('backend_url', 'http://host.docker.internal:8000')
            if backend_url == 'disabled':
                return True  # silently skip

            response = requests.post(
                f"{backend_url}/api/events",
                json=event.payload,
                timeout=10
            )

            if response.status_code == 200:
                logger.debug(f"Event uploaded via HTTP: {event.id}")
                return True
            else:
                logger.warning(f"HTTP upload failed for event {event.id}: status={response.status_code}")
                return False

        except Exception as e:
            logger.error(f"Failed to upload event via HTTP: {e}")
            return False

    # Clip uploads to MinIO finish before the event has been flushed from the
    # upload_queue into the backend DB, so the first attempt gets a 404.
    # A short initial delay covers the normal upload latency; exponential
    # backoff handles congested/slow queues without blocking the MinIO thread.
    _CLIP_URL_NOTIFY_ATTEMPTS = 10
    _CLIP_URL_NOTIFY_INITIAL_DELAY = 3   # seconds before first attempt
    _CLIP_URL_NOTIFY_BASE_DELAY = 2      # first retry sleep; doubles each time, capped at 30s

    def _handle_clip_ready(self, event, clip):
        """
        Called by EventBuffer after a clip is encoded.
        Writes the clip bytes to disk, uploads to MinIO, and notifies the backend
        with the resulting URL. Runs inside EventBuffer's background clip thread.
        """
        from pathlib import Path

        if not clip.encoded_bytes:
            logger.warning(f"[CLIP] on_clip_ready: no bytes for event {event.id}, skipping")
            return

        # Write to disk
        output_dir = Path(self.video_output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        video_filename = f"{event.id}_{event.camera_id}_{int(event.timestamp)}.mp4"
        video_path = output_dir / video_filename
        try:
            video_path.write_bytes(clip.encoded_bytes)
            logger.info(f"[CLIP] Written to disk: {video_path} ({len(clip.encoded_bytes)} bytes)")
        except Exception as e:
            logger.error(f"[CLIP] Failed to write clip to disk for event {event.id}: {e}")
            return

        # Upload to MinIO and register URL with backend.
        # _notify_clip_url runs in its own daemon thread so the MinIO upload
        # thread is freed immediately and can handle other clips in parallel.
        if self.minio_uploader:
            try:
                _eid = event.id
                self.minio_uploader.upload_clip(
                    local_path=str(video_path),
                    event_id=_eid,
                    camera_id=event.camera_id,
                    timestamp=event.timestamp,
                    on_success=lambda obj, eid=_eid: threading.Thread(
                        target=self._notify_clip_url,
                        args=(eid, self.minio_uploader.clip_url(obj)),
                        daemon=True,
                        name=f"clip-notify-{eid[:8]}",
                    ).start(),
                )
            except Exception as e:
                logger.error(f"[CLIP] MinIO upload failed for event {event.id}: {e}")

    def _notify_clip_url(self, event_id: str, clip_url: str):
        """
        Register a clip URL with the backend after the MinIO upload completes.
        Runs in its own daemon thread (spawned by _handle_clip_ready) so the
        MinIO upload thread is never blocked by retries.

        Flow:
          1. Wait _CLIP_URL_NOTIFY_INITIAL_DELAY seconds — covers the normal
             upload_queue flush latency so the first attempt almost always hits
             an existing event row instead of a 404.
          2. Retry up to _CLIP_URL_NOTIFY_ATTEMPTS times on 404 (event not yet
             in DB) or network errors using exponential backoff capped at 30 s.
          3. Any non-404 HTTP error is treated as permanent — no retry.
        """
        try:
            import requests
        except Exception as e:
            logger.error(f"[VIDEO] requests unavailable, cannot register clip URL for {event_id}: {e}")
            return

        backend_url = self.config.get('device', {}).get('backend_url', 'http://host.docker.internal:8000')
        if backend_url == 'disabled':
            return

        # Short initial wait so the event row is in the backend DB before the
        # first POST. Eliminates 404s in the common case without needing retries.
        time.sleep(self._CLIP_URL_NOTIFY_INITIAL_DELAY)

        url = f"{backend_url}/api/events/{event_id}/clip"
        delay = self._CLIP_URL_NOTIFY_BASE_DELAY
        for attempt in range(1, self._CLIP_URL_NOTIFY_ATTEMPTS + 1):
            try:
                response = requests.post(url, json={"clip_url": clip_url}, timeout=10)
                if response.status_code == 200:
                    suffix = f" (attempt {attempt})" if attempt > 1 else ""
                    logger.info(f"[VIDEO] Clip URL registered with backend for event {event_id}{suffix}")
                    return
                if response.status_code == 404:
                    # Event not in backend DB yet — wait and retry with backoff.
                    if attempt < self._CLIP_URL_NOTIFY_ATTEMPTS:
                        logger.debug(f"[VIDEO] Event {event_id} not in DB yet (attempt {attempt}), retrying in {delay}s")
                        time.sleep(delay)
                        delay = min(delay * 2, 30)
                        continue
                    logger.warning(
                        f"[VIDEO] Gave up registering clip URL for {event_id}: event never "
                        f"appeared after {self._CLIP_URL_NOTIFY_ATTEMPTS} attempts"
                    )
                    return
                # Any other HTTP status is a permanent error — don't retry.
                logger.warning(
                    f"[VIDEO] Failed to register clip URL for {event_id}: HTTP {response.status_code}"
                )
                return
            except Exception as e:
                if attempt < self._CLIP_URL_NOTIFY_ATTEMPTS:
                    logger.debug(f"[VIDEO] Clip URL notify failed for {event_id} (attempt {attempt}): {e}, retrying in {delay}s")
                    time.sleep(delay)
                    delay = min(delay * 2, 30)
                    continue
                logger.error(f"[VIDEO] Clip URL notify gave up for {event_id} after {attempt} attempts: {e}")
                return

    def start(self):
        """Start the edge application"""
        logger.info("Starting SafetyComplianceEdge...")

        self._running = True
        self._start_time = time.time()
        
        # Start frame processing thread pool (max 4 workers to allow more parallelism)
        # This allows capture loop to continue while frames are being processed
        # Increased from 2 to 4 to prevent blocking when some frames take longer
        self._frame_executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="frame_processor")
        logger.info("Frame processing thread pool started (4 workers)")

        # Start components
        self.event_buffer.start()
        self.upload_queue.start_upload_worker()
        self.connectivity_monitor.start()
        
        # Start alarm scheduler if enabled
        if self.alarm_scheduler:
            self.alarm_scheduler.start()
        
        # Do NOT call start_all() here — cameras are started individually
        # via add_camera() so only explicitly started cameras run.

        # Start batch processing worker thread if batching is enabled
        if self._batch_enabled and self.batch_queue:
            import threading
            self._batch_processing_thread = threading.Thread(
                target=self._batch_processing_worker,
                daemon=True,
                name="batch_processing_worker"
            )
            self._batch_processing_thread.start()
            logger.info("Batch processing worker thread started")

        logger.info("SafetyComplianceEdge started")

    def stop(self):
        """Stop the edge application"""
        logger.info("Stopping SafetyComplianceEdge...")

        self._running = False

        # Stop alarm scheduler
        if self.alarm_scheduler:
            self.alarm_scheduler.stop()

        # Stop batch processing worker thread
        if self._batch_processing_thread:
            self._batch_processing_thread.join(timeout=5.0)
            self._batch_processing_thread = None

        # Wait for video generation threads to complete (with timeout)
        logger.info("[VIDEO] Waiting for video generation threads to complete...")
        with self._video_threads_lock:
            threads_to_wait = list(self._video_threads)
        
        for thread in threads_to_wait:
            if thread.is_alive():
                logger.info(f"[VIDEO] Waiting for video generation thread {thread.name} to complete...")
                thread.join(timeout=10.0)  # Wait up to 10 seconds per thread
                if thread.is_alive():
                    logger.warning(f"[VIDEO] Video generation thread {thread.name} did not complete in time")
        
        logger.info("[VIDEO] Video generation threads handled")

        # Stop components (check if initialized to avoid errors)
        if self.camera_manager:
            self.camera_manager.stop_all()
        if self.event_buffer:
            self.event_buffer.stop()
        if self.upload_queue:
            self.upload_queue.stop_upload_worker()
        if self.connectivity_monitor:
            self.connectivity_monitor.stop()
        
        # Shutdown frame processing thread pool
        if self._frame_executor:
            # shutdown() timeout parameter is only available in Python 3.9+
            # Use wait=True without timeout for compatibility
            try:
                self._frame_executor.shutdown(wait=True, timeout=5.0)
            except TypeError:
                # Fallback for Python < 3.9
                self._frame_executor.shutdown(wait=True)
            self._frame_executor = None
            logger.info("Frame processing thread pool stopped")
        
        # Close Kafka producer
        if self.kafka_producer:
            self.kafka_producer.close()

        # Release debug video writers (thread-safe)
        with self._debug_video_writers_lock:
            if self._debug_video_writers:
                try:
                    for cam_id, writer in self._debug_video_writers.items():
                        if writer is not None:
                            try:
                                writer.release()
                                logger.info(f"[DEBUG_VIDEO] Released debug video writer for camera {cam_id}")
                            except Exception as e:
                                logger.warning(f"[DEBUG_VIDEO] Failed to release writer for {cam_id}: {e}")
                finally:
                    self._debug_video_writers = {}

        # Save companion metrics JSON alongside each debug video
        try:
            self._save_metrics_json()
        except Exception as e:
            logger.error(f'[METRICS] Failed to save metrics JSON: {e}', exc_info=True)

        # Release frame buffer memory explicitly so stop() is safe to call
        # within a long-lived process (e.g. hot-reload or test suite teardown).
        if self.frame_buffer:
            self.frame_buffer.clear_all()
            self.frame_buffer = None

        logger.info("SafetyComplianceEdge stopped")

    # ------------------------------------------------------------------
    # Per-camera hot add / remove (no model reload)
    # ------------------------------------------------------------------

    def add_camera(self, camera_config: dict) -> tuple:
        """
        Add a single camera to an already-running pipeline without reloading models.

        Args:
            camera_config: Camera dict as produced by CPUPipelineConfig / _build_camera_runtime_entry.
                           Expected keys: camera_id, rtsp_url (or stream_path), name, location,
                           enabled, target_fps, ppe_required, zones.

        Returns:
            (success: bool, message: str)
        """
        if self.camera_manager is None:
            return False, "Pipeline not initialised yet"

        from edge.app.camera_manager import CameraConfig

        camera_id = camera_config.get("camera_id", "")
        if not camera_id:
            return False, "camera_config missing camera_id"

        # Clear the stop gate set by remove_camera so frames from this
        # (re-)added camera are allowed through _on_frame again.
        self._stopping_cameras.discard(camera_id)

        # Resolve stream URL – CPUPipelineConfig stores it under 'rtsp_url';
        # the Flask layer may pass 'stream_path' instead.
        rtsp_url = camera_config.get("rtsp_url") or camera_config.get("stream_path", "")
        logger.info(f"{rtsp_url} sai the rtsp url for {camera_id} camera")

        cam = CameraConfig(
            camera_id=camera_id,
            rtsp_url=rtsp_url,
            name=camera_config.get("name", ""),
            location=camera_config.get("location", ""),
            enabled=camera_config.get("enabled", True),
            target_fps=float(camera_config.get("target_fps", 15.0)),
            ppe_required=camera_config.get("ppe_required", []),
            zones_enabled=camera_config.get("zones", []),
        )

        added = self.camera_manager.add_camera(cam, start=True)
        if not added:
            # Camera was pre-registered during initialize() with start=False.
            # start_all() is no longer called, so we must start it explicitly here.
            if camera_id in self._camera_config_cache:
                started = self.camera_manager.start_camera(camera_id)
                # Build (or reuse) this camera's isolated zone/rule runtime.
                self._get_camera_runtime(camera_id)
                logger.info(f"[HOT-ADD] Camera {camera_id} pre-registered — started: {started}")
                return True, f"Camera {camera_id} started"
            return False, f"Camera {camera_id} could not be added (already exists or max cameras reached)"

        # Cache the config so _process_frame can look it up without locking
        self._camera_config_cache[camera_id] = cam
        # Store calibration data (if any) so _ensure_calibrator can use it on
        # the first frame. Always overwrite in case it changed since last add.
        self._calibration_configs[camera_id] = camera_config.get('calibration')
        # Build this camera's isolated zone manager + rule engine now that its
        # config (and zone slugs) is cached.
        self._get_camera_runtime(camera_id)
        logger.info(f"[HOT-ADD] Camera {camera_id} added to running pipeline")

        # Also register the camera with the frame buffer so it gets a buffer slot
        if self.frame_buffer:
            try:
                self.frame_buffer.register_camera(camera_id)
            except Exception:
                pass  # FrameBuffer may create the slot lazily on first frame

        return True, f"Camera {camera_id} added successfully"

    def remove_camera(self, camera_id: str, wait_video_timeout: float = 30.0) -> tuple:  # noqa: ARG002
        """
        Stop a single camera's capture thread and flush its pending video clips.
        The rest of the pipeline (models, other cameras) keep running.

        Args:
            camera_id:           Camera to stop.
            wait_video_timeout:  Kept for API compatibility; no longer used.

        Returns:
            (success: bool, message: str)
        """
        if self.camera_manager is None:
            return False, "Pipeline not initialised yet"

        # Gate _on_frame permanently for this camera. The capture thread may
        # still be alive after the join timeout (cv2.read() can block longer
        # than 5 s), so we must not clear this gate after _remove_camera_inner
        # returns. It is cleared only when the camera is explicitly re-added.
        self._stopping_cameras.add(camera_id)

        return self._remove_camera_inner(camera_id)

    def _remove_camera_inner(self, camera_id: str) -> tuple:
        removed = self.camera_manager.remove_camera(camera_id)

        # Remove from config cache
        self._camera_config_cache.pop(camera_id, None)

        # Clear all per-camera state so a restart begins fresh at frame 1
        # with no leftover clip timestamps, debug counters, or callback state.
        for key in [k for k in self._clip_last_written if k.startswith(f"{camera_id}_")]:
            del self._clip_last_written[key]
        self._debug_frame_counters.pop(camera_id, None)
        self._active_track_ids.pop(camera_id, None)

        # Drain any frames for this camera already submitted to the executor so
        # they cannot register new violations after we clear the alarm state.
        # Use a generous timeout — slow frames (action recognition, large models)
        # can take 3–5 s each, so 2 s was too short and left zombie futures still
        # running when _drop_camera_runtime was called below.
        if hasattr(self, '_frame_futures'):
            pending = [fut for cam, fut, _, _ in self._frame_futures
                       if cam == camera_id and not fut.done()]
            for fut in pending:
                try:
                    fut.result(timeout=10.0)
                except Exception:
                    pass

        # Reset tracker state so stale tracks don't keep triggering rules
        if self.tracker:
            self.tracker.reset(camera_id)

        # Drop this camera's zone manager + rule engine so its cooldown and
        # temporal-smoothing state does not survive into a later re-add.
        self._drop_camera_runtime(camera_id)

        # Cancel all active violations and scheduled alarms for this camera only.
        # Do NOT call alarm_scheduler.stop() here — that would kill alarm threads
        # for every other camera still running.
        if self.alarm_scheduler:
            self.alarm_scheduler.clear_camera(camera_id)

        # Force-generate clips for any events still in the post-capture wait queue
        # BEFORE the frame buffer is deleted. _clip_generation_loop runs in a
        # separate thread and would otherwise try to read from an already-removed
        # buffer, silently producing no video.
        if self.event_buffer:
            self.event_buffer.drain_camera(camera_id)

        # Finalise the debug video writer for this camera so the MP4 gets its
        # MOOV atom and is actually playable. Must happen after drain_camera so
        # no more frames are written concurrently.
        with self._debug_video_writers_lock:
            writer = self._debug_video_writers.pop(camera_id, None)
            if writer is not None:
                try:
                    writer.release()
                    logger.info(f"[DEBUG_VIDEO] Released debug video writer for camera {camera_id}")
                except Exception as e:
                    logger.warning(f"[DEBUG_VIDEO] Failed to release writer for {camera_id}: {e}")

        # Safe to remove the frame buffer now that all pending clips are encoded.
        if self.frame_buffer:
            self.frame_buffer.remove_camera(camera_id)

        if removed:
            logger.info(f"[HOT-REMOVE] Camera {camera_id} removed from pipeline")
            return True, f"Camera {camera_id} stopped and removed"
        else:
            logger.warning(f"[HOT-REMOVE] Camera {camera_id} was not found in camera manager")
            return True, f"Camera {camera_id} was not active (already stopped)"

    def _wait_for_camera_video_threads(self, camera_id: str, timeout: float = 30.0):
        """
        Join any video-generation threads that are writing output for *camera_id*.

        Video threads are stored in self._video_threads (a list of threading.Thread objects).
        We identify relevant threads by their name, which is set to include the camera_id
        when they are started in _create_event / _generate_event_video.
        """
        with self._video_threads_lock:
            threads_to_wait = [
                t for t in self._video_threads
                if t.is_alive() and camera_id in t.name
            ]

        if not threads_to_wait:
            return

        logger.info(
            f"[HOT-REMOVE] Waiting for {len(threads_to_wait)} video thread(s) "
            f"for camera {camera_id} to finish (timeout={timeout}s each)…"
        )
        for thread in threads_to_wait:
            thread.join(timeout=timeout)
            if thread.is_alive():
                logger.warning(
                    f"[HOT-REMOVE] Video thread {thread.name} did not finish within {timeout}s"
                )

    def get_stats(self) -> Dict:
        """Get application statistics"""
        uptime = time.time() - self._start_time if self._start_time else 0

        stats = {
            'uptime_seconds': uptime,
            'total_frames': self._frame_count,
            'fps': self._frame_count / uptime if uptime > 0 else 0,
            'cameras': self.camera_manager.get_stats() if self.camera_manager else {},
            'events_pending': self.upload_queue.get_queue_size() if self.upload_queue else 0,
            'connectivity': self.connectivity_monitor.is_connected if self.connectivity_monitor else False,
            'rules': {cid: eng.get_stats() for cid, eng in self.rule_engines.items()}
        }
        
        # Add FPS tracking statistics
        if self.fps_tracker:
            stats['performance'] = self.fps_tracker.get_all_stats()
        
        # Add batch processing statistics
        if self.batch_queue:
            batch_stats = self.batch_queue.get_stats()
            stats['batching'] = {
                'enabled': self._batch_enabled,
                'batch_size': batch_stats['batch_size'],
                'total_batches': batch_stats['total_batches_created'],
                'total_frames_batched': batch_stats['total_frames_batched'],
                'average_batch_size': batch_stats['average_batch_size'],
                'frames_dropped': batch_stats['frames_dropped'],
                'drop_rate': batch_stats['drop_rate'],
                'current_queue_size': batch_stats['current_queue_size']
            }
        
        # Add Kafka statistics
        if self.kafka_producer:
            stats['kafka'] = self.kafka_producer.get_stats()

        # Add MinIO, MongoDB, Redis statistics
        if self.minio_uploader:
            stats['minio'] = self.minio_uploader.get_stats()
        if self.mongo_writer:
            stats['mongodb'] = self.mongo_writer.get_stats()
        if self.redis_publisher:
            stats['redis'] = self.redis_publisher.get_stats()

        return stats

    def _export_event_to_json(self, event, violation):
        """Export event to JSON file"""
        try:
            import json
            from datetime import datetime

            # Create event data with additional violation info
            event_data = {
                'id': event.id,
                'camera_id': event.camera_id,
                'rule_id': event.rule_id,
                'rule_name': violation.rule_name,
                'severity': event.severity,
                'timestamp': event.timestamp,
                'datetime': datetime.fromtimestamp(event.timestamp).isoformat(),
                'track_ids': event.track_ids,
                'bboxes': event.bboxes,
                'zone_id': event.zone_id,
                'details': event.details,
                'confidence': violation.confidence,
                'frame_id': violation.frame_id
            }

            # Thread-safe append to JSON file
            with self._events_file_lock:
                # Read existing events
                try:
                    with open(self.events_json_path, 'r') as f:
                        events_list = json.load(f)
                except (FileNotFoundError, json.JSONDecodeError):
                    events_list = []

                # Append new event
                events_list.append(event_data)

                # Write back to file
                with open(self.events_json_path, 'w') as f:
                    json.dump(events_list, f, indent=2)

            logger.info(f"Event exported to JSON: {event.id}")
        except Exception as e:
            logger.error(f"Failed to export event to JSON: {e}", exc_info=True)



def main():
    init_csv()

    """Main entry point"""
    parser = argparse.ArgumentParser(description='Safety Compliance Edge Application')
    parser.add_argument('--config', type=str, default="configs/config_Reception_Area_Safety_Compliance.yaml",
                       help='Path to configuration file')
    parser.add_argument('--debug', action='store_true', default=False, 
                       help='Enable debug-level logging for detailed pipeline tracking')
    parser.add_argument('--events-json', type=str, default=None,
                       help='Path to JSON file for event export (optional)')
    parser.add_argument('--video-output-dir', type=str, default=None,
                       help='Directory for annotated event videos (optional)')
    parser.add_argument('--video-clip-duration', type=float, default=1.0,
                       help='Duration in seconds for video clips (default: 1.0)')
    parser.add_argument('--max-frames', type=int, default=1000,
                       help='Stop after processing N frames (optional)')
    parser.add_argument('--duration', type=float, default=None,
                       help='Stop after N seconds (optional)')

    args = parser.parse_args()

    # Check if config exists
    if not Path(args.config).exists():
        logger.error(f"Config file not found: {args.config}")
        sys.exit(1)

    # Create and initialize application
    app = SafetyComplianceEdge(
        config_path=args.config,
        debug=args.debug,
        events_json_path=args.events_json,
        video_output_dir=args.video_output_dir,
        video_clip_duration=args.video_clip_duration
    )

    # Setup shutdown flag
    shutdown_event = threading.Event()
    
    # Setup signal handlers
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal (Ctrl+C)")
        shutdown_event.set()
        # Don't call app.stop() here - let the main loop handle it gracefully

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    try:
        app.initialize()
        app.start()
        # app.camera_manager.start_all() # only for direct debug

        start_time = time.time()
        initial_frame_count = app._frame_count

        # Keep running until limit reached or shutdown signal
        while not shutdown_event.is_set():
            # Check shutdown more frequently (every 0.5 seconds instead of 10)
            if shutdown_event.wait(timeout=0.1):
                logger.info("Shutdown signal received, stopping application...")
                break
            
            # Only print stats every 10 seconds
            elapsed = time.time() - start_time
            if int(elapsed) % 10 == 0 and elapsed > 0:
                stats = app.get_stats()
                logger.info(f"Stats: frames={stats['total_frames']}, "
                           f"fps={stats['fps']:.1f}, "
                           f"pending_events={stats['events_pending']}")


            # Check frame limit
            if args.max_frames is not None:
                frames_processed = app._frame_count - initial_frame_count
                if frames_processed >= args.max_frames:
                    logger.info(f"Reached frame limit: {frames_processed}/{args.max_frames} frames processed")
                    break

            # Check duration limit
            if args.duration is not None:
                if elapsed >= args.duration:
                    logger.info(f"Reached duration limit: {elapsed:.1f}/{args.duration} seconds elapsed")
                    break

    except KeyboardInterrupt:
        logger.info("Interrupted by user (KeyboardInterrupt)")
        shutdown_event.set()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        shutdown_event.set()
        raise
    finally:
        logger.info("Shutting down application...")
        app.stop()
        logger.info("Application stopped")


if __name__ == '__main__':
    main()
