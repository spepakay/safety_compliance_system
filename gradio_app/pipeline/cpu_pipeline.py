"""
CPU Pipeline Wrapper
Wrapper for running the safety compliance pipeline on CPU
"""
import logging
import yaml
import os
from typing import Dict, List, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class CPUPipelineConfig:
    """
    Creates CPU-specific pipeline configuration
    """
    
    @staticmethod
    def create_config(base_config_path: str, 
                     cameras: List[Dict],
                     output_path: str,
                     kafka_enabled: bool = True,
                     kafka_servers: str = 'localhost:9092',
                     kafka_topic: str = 'safety-events') -> Dict:
        """
        Create CPU pipeline configuration
        
        Args:
            base_config_path: Path to base edge config
            cameras: List of camera configurations
            output_path: Path to save generated config
            kafka_enabled: Enable Kafka event publishing
            kafka_servers: Kafka bootstrap servers
            kafka_topic: Kafka topic name
        
        Returns:
            Configuration dictionary
        """
        # Load base config
        if os.path.exists(base_config_path):
            with open(base_config_path, 'r') as f:
                config = yaml.safe_load(f)
        else:
            # Default config
            config = {
                'device': 'cpu',
                'deployment_mode': 'edge',
                'models': {},
                'database': {
                    'host': 'localhost',
                    'port': 27017,
                    'db_name': 'safety_compliance'
                }
            }
        
        # Override for CPU - set detection device to CPU
        if 'detection' not in config:
            config['detection'] = {}
        config['detection']['device'] = 'cpu'
        config['deployment_mode'] = 'edge'
        
        # Ensure device section exists as a dict (edge pipeline expects this)
        # Don't override if it's already a dict, but ensure it exists
        if 'device' not in config or not isinstance(config.get('device'), dict):
            config['device'] = {
                'device_id': 'gradio_pipeline',
                'name': 'Gradio Pipeline',
                'site_id': 'gradio_site',
                'backend_url': 'http://localhost:8001'
            }
        
        # Remove any string 'device' key that might conflict
        # (The device type should be in detection.device, not top-level device)
        if isinstance(config.get('device'), str):
            # This shouldn't happen, but handle it
            device_type = config.pop('device')
            if 'detection' not in config:
                config['detection'] = {}
            config['detection']['device'] = device_type
            config['device'] = {
                'device_id': 'gradio_pipeline',
                'name': 'Gradio Pipeline',
                'site_id': 'gradio_site',
                'backend_url': 'http://localhost:8001'
            }
        
        # Convert cameras to format expected by edge pipeline
        # Edge pipeline expects: camera_id, rtsp_url, name, location, enabled, etc.
        formatted_cameras = []
        for cam in cameras:
            # Map stream_path to rtsp_url (edge pipeline uses rtsp_url for all stream types)
            formatted_cam = {
                'camera_id': cam.get('camera_id', ''),
                'rtsp_url': cam.get('stream_path', ''),  # Edge pipeline uses rtsp_url for all streams
                'name': cam.get('name', cam.get('camera_name', '')),
                'location': cam.get('location', cam.get('site_name', '')),
                'enabled': cam.get('enabled', True),
                'target_fps': 15.0
            }
            # Add stream_type as metadata (for future use)
            if 'stream_type' in cam:
                formatted_cam['stream_type'] = cam['stream_type']
            formatted_cameras.append(formatted_cam)
        
        # Add cameras
        config['cameras'] = formatted_cameras
        
        # Enable Kafka
        if kafka_enabled:
            config['kafka'] = {
                'enabled': True,
                'bootstrap_servers': kafka_servers,
                'topic': kafka_topic,
                'acks': 'all',
                'retries': 3
            }
        else:
            config['kafka'] = {'enabled': False}
        
        # Save config
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        
        logger.info(f"CPU pipeline config created: {output_path}")
        return config

