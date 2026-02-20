"""
Safety Compliance System - Main Orchestrator
Multi-camera industrial safety monitoring with PPE detection, smoke/fire detection, and action recognition
"""
import logging
import asyncio
from typing import Dict, List, Optional
import yaml
from pathlib import Path
import numpy as np
import cv2

from ..modules.detector import ObjectDetector
from ..modules.tracker import MultiObjectTracker
from ..modules.ppe_detector import PPEDetector
from ..modules.smoke_fire_detector import SmokeFireDetector
from ..modules.action_recognizer import ActionRecognizer
from ..streaming.rtsp_handler import RTSPStreamHandler
from ..database.mongo_client import MongoDBClient
from ..agents.alert_manager import AlertManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SafetyComplianceSystem:
    """
    Main system orchestrator for industrial safety compliance monitoring
    """
    
    def __init__(self, config_path: str):
        """
        Initialize Safety Compliance System
        
        Args:
            config_path: Path to system configuration file
        """
        self.config = self._load_config(config_path)
        self.cameras: Dict[str, dict] = {}
        self.pipelines: Dict[str, 'CameraPipeline'] = {}
        
        # Initialize core components
        logger.info("Initializing Safety Compliance System...")
        self._initialize_components()
        
        # Initialize database
        self.db_client = MongoDBClient(
            host=self.config['database']['host'],
            port=self.config['database']['port'],
            db_name=self.config['database']['db_name']
        )
        
        # Initialize alert manager
        self.alert_manager = AlertManager(
            db_client=self.db_client,
            config=self.config['alerts']
        )
        
        logger.info("Safety Compliance System initialized successfully")
    
    def _load_config(self, config_path: str) -> Dict:
        """Load system configuration"""
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        return config
    
    def _initialize_components(self):
        """Initialize all system components"""
        # Object detector
        self.object_detector = ObjectDetector(
            model_path=self.config['models']['object_detector'],
            device=self.config['device'],
            confidence_threshold=self.config['detection']['confidence_threshold']
        )
        
        # Multi-object tracker
        self.tracker = MultiObjectTracker(
            tracker_type=self.config['tracking']['type'],
            max_age=self.config['tracking']['max_age']
        )
        
        # PPE detector
        self.ppe_detector = PPEDetector(
            model_path=self.config['models']['ppe_detector'],
            device=self.config['device']
        )
        
        # Smoke/Fire detector
        self.smoke_fire_detector = SmokeFireDetector(
            model_path=self.config['models']['smoke_fire_detector'],
            device=self.config['device'],
            temporal_window=self.config['detection']['temporal_window']
        )
        
        # Action recognizer
        self.action_recognizer = ActionRecognizer(
            model_path=self.config['models']['action_recognizer'],
            device=self.config['device']
        )
    
    def add_camera(self, camera_id: str, camera_config: Dict):
        """
        Add camera to monitoring system
        
        Args:
            camera_id: Unique camera identifier
            camera_config: Camera configuration dict
        """
        logger.info(f"Adding camera: {camera_id}")
        
        # Create RTSP stream handler
        stream_handler = RTSPStreamHandler(
            stream_url=camera_config['rtsp_url'],
            camera_id=camera_id,
            config=camera_config.get('stream_config', {})
        )
        
        # Create camera pipeline
        pipeline = CameraPipeline(
            camera_id=camera_id,
            stream_handler=stream_handler,
            object_detector=self.object_detector,
            tracker=self.tracker,
            ppe_detector=self.ppe_detector,
            smoke_fire_detector=self.smoke_fire_detector,
            action_recognizer=self.action_recognizer,
            alert_manager=self.alert_manager,
            config=camera_config
        )
        
        self.cameras[camera_id] = camera_config
        self.pipelines[camera_id] = pipeline
        
        logger.info(f"Camera {camera_id} added successfully")
    
    def remove_camera(self, camera_id: str):
        """Remove camera from monitoring"""
        if camera_id in self.pipelines:
            self.pipelines[camera_id].stop()
            del self.pipelines[camera_id]
            del self.cameras[camera_id]
            logger.info(f"Camera {camera_id} removed")
    
    async def start_monitoring(self, camera_ids: Optional[List[str]] = None):
        """
        Start monitoring cameras
        
        Args:
            camera_ids: List of camera IDs to monitor (None for all)
        """
        if camera_ids is None:
            camera_ids = list(self.cameras.keys())
        
        logger.info(f"Starting monitoring for {len(camera_ids)} cameras...")
        
        # Start all pipelines
        tasks = []
        for camera_id in camera_ids:
            if camera_id in self.pipelines:
                task = asyncio.create_task(
                    self.pipelines[camera_id].run()
                )
                tasks.append(task)
        
        # Wait for all pipelines
        await asyncio.gather(*tasks)
    
    def stop_monitoring(self, camera_ids: Optional[List[str]] = None):
        """Stop monitoring cameras"""
        if camera_ids is None:
            camera_ids = list(self.cameras.keys())
        
        logger.info(f"Stopping monitoring for {len(camera_ids)} cameras...")
        
        for camera_id in camera_ids:
            if camera_id in self.pipelines:
                self.pipelines[camera_id].stop()
    
    def get_system_status(self) -> Dict:
        """Get current system status"""
        status = {
            'total_cameras': len(self.cameras),
            'active_cameras': sum(1 for p in self.pipelines.values() if p.is_running),
            'cameras': {}
        }
        
        for camera_id, pipeline in self.pipelines.items():
            status['cameras'][camera_id] = pipeline.get_status()
        
        return status
    
    def update_camera_config(self, camera_id: str, new_config: Dict):
        """Update camera configuration from control plane"""
        if camera_id in self.pipelines:
            self.pipelines[camera_id].update_config(new_config)
            logger.info(f"Camera {camera_id} configuration updated")


class CameraPipeline:
    """
    Processing pipeline for individual camera
    """
    
    def __init__(self,
                 camera_id: str,
                 stream_handler: RTSPStreamHandler,
                 object_detector: ObjectDetector,
                 tracker: MultiObjectTracker,
                 ppe_detector: PPEDetector,
                 smoke_fire_detector: SmokeFireDetector,
                 action_recognizer: ActionRecognizer,
                 alert_manager: AlertManager,
                 config: Dict):
        """Initialize camera pipeline"""
        self.camera_id = camera_id
        self.stream_handler = stream_handler
        self.object_detector = object_detector
        self.tracker = tracker
        self.ppe_detector = ppe_detector
        self.smoke_fire_detector = smoke_fire_detector
        self.action_recognizer = action_recognizer
        self.alert_manager = alert_manager
        self.config = config
        
        self.is_running = False
        self.frame_buffer = []
        self.frame_count = 0
        
        # Semantic information for static camera
        self.semantic_map = self._load_semantic_map()
        self.calibration_info = config.get('calibration', {})
    
    def _load_semantic_map(self) -> Optional[Dict]:
        """Load semantic annotation for static camera"""
        semantic_path = self.config.get('semantic_map_path')
        if semantic_path and Path(semantic_path).exists():
            with open(semantic_path, 'r') as f:
                return yaml.safe_load(f)
        return None
    
    async def run(self):
        """Run camera processing pipeline"""
        self.is_running = True
        logger.info(f"Starting pipeline for camera {self.camera_id}")
        
        try:
            await self.stream_handler.connect()
            
            while self.is_running:
                # Get frame from stream
                frame = await self.stream_handler.get_frame()
                
                if frame is None:
                    await asyncio.sleep(0.1)
                    continue
                
                # Process frame
                await self._process_frame(frame)
                
                self.frame_count += 1
                
        except Exception as e:
            logger.error(f"Pipeline error for camera {self.camera_id}: {e}")
        finally:
            await self.stream_handler.disconnect()
            self.is_running = False
    
    async def _process_frame(self, frame: np.ndarray):
        """Process single frame through pipeline"""
        
        # 1. Object detection
        detections = self.object_detector.detect(frame)
        
        # 2. Multi-object tracking
        tracks = self.tracker.update(detections, frame)
        
        # 3. Check for smoke/fire (uses temporal context)
        self.frame_buffer.append(frame)
        if len(self.frame_buffer) > self.config.get('temporal_window', 10):
            self.frame_buffer.pop(0)
        
        smoke_fire_alerts = self.smoke_fire_detector.detect(
            self.frame_buffer,
            semantic_map=self.semantic_map
        )
        
        # 4. PPE detection for human tracks
        ppe_violations = []
        for track in tracks:
            if track['class'] == 'person':
                # Check PPE compliance
                ppe_status = self.ppe_detector.check_compliance(
                    frame,
                    track['bbox']
                )
                
                if not ppe_status['compliant']:
                    ppe_violations.append({
                        'track_id': track['id'],
                        'bbox': track['bbox'],
                        'violations': ppe_status['violations']
                    })
        
        # 5. Action recognition (if enabled)
        if self.config.get('enable_action_recognition', False):
            actions = self.action_recognizer.recognize(
                self.frame_buffer,
                tracks
            )
            
            # Check for unsafe actions
            unsafe_actions = [a for a in actions if a['is_unsafe']]
        else:
            unsafe_actions = []
        
        # 6. Generate alerts
        await self._handle_alerts(
            frame,
            smoke_fire_alerts,
            ppe_violations,
            unsafe_actions
        )
    
    async def _handle_alerts(self,
                            frame: np.ndarray,
                            smoke_fire_alerts: List[Dict],
                            ppe_violations: List[Dict],
                            unsafe_actions: List[Dict]):
        """Handle and send alerts"""
        
        all_alerts = []
        
        # Smoke/fire alerts
        for alert in smoke_fire_alerts:
            all_alerts.append({
                'camera_id': self.camera_id,
                'type': 'smoke_fire',
                'severity': 'critical',
                'details': alert,
                'frame_number': self.frame_count
            })
        
        # PPE violations
        for violation in ppe_violations:
            all_alerts.append({
                'camera_id': self.camera_id,
                'type': 'ppe_violation',
                'severity': 'high',
                'details': violation,
                'frame_number': self.frame_count
            })
        
        # Unsafe actions
        for action in unsafe_actions:
            all_alerts.append({
                'camera_id': self.camera_id,
                'type': 'unsafe_action',
                'severity': 'medium',
                'details': action,
                'frame_number': self.frame_count
            })
        
        # Send alerts with video clips
        if all_alerts:
            await self.alert_manager.send_alerts(
                alerts=all_alerts,
                video_frames=self.frame_buffer[-30:],  # Last 30 frames
                camera_id=self.camera_id
            )
    
    def stop(self):
        """Stop pipeline"""
        self.is_running = False
        logger.info(f"Stopping pipeline for camera {self.camera_id}")
    
    def get_status(self) -> Dict:
        """Get pipeline status"""
        return {
            'is_running': self.is_running,
            'frame_count': self.frame_count,
            'buffer_size': len(self.frame_buffer)
        }
    
    def update_config(self, new_config: Dict):
        """Update pipeline configuration"""
        self.config.update(new_config)
        logger.info(f"Configuration updated for camera {self.camera_id}")
