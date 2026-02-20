#!/usr/bin/env python3
"""
Test Script: Run Pipeline and Read Alarms
Tests the pipeline with one camera feed and reads generated alarms from database
"""
import sys
import os
import time
import signal
import threading
import yaml
from pathlib import Path
from datetime import datetime, timedelta

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Import pipeline and database components
from edge.app.main import SafetyComplianceEdge
from gradio_app.database.mongo_client import AlarmMongoClient

# Configure logging
import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def create_test_config(camera_path: str, output_path: str = "configs/test_pipeline_single_camera.yaml"):
    """
    Create a test configuration with one camera
    
    Args:
        camera_path: Path to video file or stream URL
        output_path: Path to save config file
    """
    # Load base config if exists
    base_config_path = "configs/edge/example_edge_config.yaml"
    if os.path.exists(base_config_path):
        with open(base_config_path, 'r') as f:
            config = yaml.safe_load(f)
    else:
        # Create minimal config
        config = {
            'detection': {
                'device': 'cpu',
                'model_path': 'models/yolov8n.pt'
            },
            'device': {
                'device_id': 'test_device',
                'name': 'Test Device',
                'site_id': 'test_site',
                'backend_url': 'http://localhost:8001'
            },
            'database': {
                'host': 'localhost',
                'port': 27017,
                'db_name': 'safety_compliance'
            }
        }
    
    # Ensure device is a dict
    if not isinstance(config.get('device'), dict):
        config['device'] = {
            'device_id': 'test_device',
            'name': 'Test Device',
            'site_id': 'test_site',
            'backend_url': 'http://localhost:8001'
        }
    
    # Set detection device to CPU
    if 'detection' not in config:
        config['detection'] = {}
    config['detection']['device'] = 'cpu'
    
    # Add single camera
    config['cameras'] = [{
        'camera_id': 'test_camera_1',
        'rtsp_url': camera_path,  # Edge pipeline uses rtsp_url for all stream types
        'name': 'Test Camera',
        'location': 'Test Site',
        'enabled': True,
        'target_fps': 15.0
    }]
    
    # Disable Kafka (use HTTP only)
    config['kafka'] = {'enabled': False}
    
    # Save config
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, 'w') as f:
        yaml.dump(config, f, default_flow_style=False)
    
    logger.info(f"Test config created: {output_path}")
    return output_path


def run_pipeline_test(camera_path: str, duration_seconds: int = 60):
    """
    Run pipeline test with one camera and read alarms
    
    Args:
        camera_path: Path to video file or stream URL
        duration_seconds: How long to run the pipeline
    """
    logger.info("=" * 60)
    logger.info("Starting Pipeline Test")
    logger.info("=" * 60)
    
    # Create test config
    config_path = create_test_config(camera_path)
    
    # Initialize MongoDB client
    logger.info("Connecting to MongoDB...")
    mongo_client = AlarmMongoClient(
        host='localhost',
        port=27017,
        db_name='safety_compliance',
        collection='alerts'
    )
    
    if not mongo_client.is_connected():
        logger.warning("MongoDB not connected. Alarms will be generated but not readable from DB.")
        logger.warning("Start MongoDB: docker run -d -p 27017:27017 --name safety_mongodb mongo:5.0")
        logger.warning("Or continue - alarms will be uploaded via HTTP to backend service")
    
    # Get initial alarm count
    initial_time = datetime.utcnow()
    initial_alarms = mongo_client.get_alarms(limit=1000) if mongo_client.is_connected() else []
    initial_count = len(initial_alarms)
    logger.info(f"Initial alarm count in database: {initial_count}")
    
    # Create and initialize pipeline
    logger.info(f"Initializing pipeline with config: {config_path}")
    app = SafetyComplianceEdge(config_path)
    
    # Setup signal handler with timeout protection
    shutdown_state = {'requested': False}
    
    def signal_handler(signum, frame):
        if shutdown_state['requested']:
            # Already shutting down, force exit
            logger.warning("Force exit - shutdown taking too long")
            os._exit(1)
        
        shutdown_state['requested'] = True
        logger.info("Received shutdown signal - stopping pipeline...")
        
        # Stop pipeline with timeout protection
        stop_complete = threading.Event()
        
        def stop_pipeline():
            try:
                app.stop()
                stop_complete.set()
            except Exception as e:
                logger.error(f"Error stopping pipeline: {e}")
                stop_complete.set()
        
        stop_thread = threading.Thread(target=stop_pipeline, daemon=True)
        stop_thread.start()
        
        # Wait for stop with timeout
        if stop_complete.wait(timeout=10.0):
            logger.info("Pipeline stopped successfully")
        else:
            logger.warning("Pipeline stop timeout - forcing exit")
        
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # Initialize and start
        logger.info("Initializing pipeline components...")
        app.initialize()
        
        logger.info("Starting pipeline...")
        app.start()
        
        logger.info(f"Pipeline running. Processing for {duration_seconds} seconds...")
        logger.info("Press Ctrl+C to stop early")
        
        # Monitor for specified duration
        start_time = time.time()
        last_stats_time = start_time
        last_frame_count = 0
        
        while time.time() - start_time < duration_seconds:
            elapsed = int(time.time() - start_time)
            remaining = duration_seconds - elapsed
            
            # Get stats every 5 seconds
            try:
                stats = app.get_stats()
                current_frame_count = stats.get('total_frames', 0)
                fps = stats.get('fps', 0.0)
                events_pending = stats.get('events_pending', 0)
                frames_processed = current_frame_count - last_frame_count
                
                # Check camera stats
                camera_stats = stats.get('cameras', {})
                active_cameras = camera_stats.get('active_cameras', 0)
                camera_fps = camera_stats.get('total_fps', 0.0)
                
                # Check thread pool status if available
                executor_info = ""
                if hasattr(app, '_frame_executor') and app._frame_executor:
                    if hasattr(app, '_frame_futures'):
                        # _frame_futures contains (camera_id, future, timestamp, callback_num)
                        pending = sum(1 for _, f, *_ in app._frame_futures if not f.done())
                        executor_info = f", Thread pool: {pending} pending"
                
                # Print progress every 5 seconds
                logger.info(f"[{elapsed}s/{duration_seconds}s] "
                          f"Frames: {current_frame_count} (+{frames_processed} in last 5s), "
                          f"FPS: {fps:.1f} (camera: {camera_fps:.1f}), "
                          f"Active cameras: {active_cameras}, "
                          f"Events pending: {events_pending}"
                          f"{executor_info}, "
                          f"Remaining: {remaining}s")
                
                last_frame_count = current_frame_count
            except Exception as e:
                logger.error(f"Error getting stats: {e}", exc_info=True)
            
            time.sleep(5)  # Check every 5 seconds
        
        # Print final stats before stopping
        final_stats = app.get_stats()
        logger.info(f"\nFinal stats before stopping:")
        logger.info(f"  Total frames processed: {final_stats.get('total_frames', 0)}")
        logger.info(f"  Average FPS: {final_stats.get('fps', 0):.1f}")
        logger.info(f"  Events pending upload: {final_stats.get('events_pending', 0)}")
        
        logger.info("\nStopping pipeline...")
        app.stop()
        
        # Wait a bit for events to be uploaded
        logger.info("Waiting 5 seconds for events to be uploaded...")
        time.sleep(5)
        
        # Read alarms from database
        logger.info("=" * 60)
        logger.info("Reading Alarms from Database")
        logger.info("=" * 60)
        
        if mongo_client.is_connected():
            # Get alarms generated during test
            end_time = datetime.utcnow()
            new_alarms = mongo_client.get_alarms(
                from_timestamp=initial_time,
                to_timestamp=end_time,
                limit=1000
            )
            
            logger.info(f"\nTotal alarms generated: {len(new_alarms)}")
            logger.info(f"Time range: {initial_time} to {end_time}")
            
            if new_alarms:
                logger.info("\n" + "=" * 60)
                logger.info("ALARM DETAILS")
                logger.info("=" * 60)
                
                for i, alarm in enumerate(new_alarms, 1):
                    logger.info(f"\n--- Alarm {i} ---")
                    logger.info(f"ID: {alarm.get('_id', alarm.get('id', 'N/A'))}")
                    logger.info(f"Camera: {alarm.get('camera_id', 'N/A')}")
                    logger.info(f"Type: {alarm.get('alert_type', 'N/A')}")
                    logger.info(f"Severity: {alarm.get('severity', 'N/A')}")
                    logger.info(f"Status: {alarm.get('status', 'N/A')}")
                    logger.info(f"Timestamp: {alarm.get('timestamp', 'N/A')}")
                    logger.info(f"Rule: {alarm.get('rule_name', 'N/A')}")
                    
                    # Print details if available
                    if 'details' in alarm:
                        logger.info(f"Details: {alarm['details']}")
                    if 'description' in alarm:
                        logger.info(f"Description: {alarm['description']}")
            else:
                logger.warning("No alarms found in database.")
                logger.warning("Possible reasons:")
                logger.warning("  1. No violations detected in video")
                logger.warning("  2. Backend service not running (events uploaded via HTTP)")
                logger.warning("  3. MongoDB not connected")
                logger.warning("  4. Events not yet uploaded (wait longer)")
        else:
            logger.warning("MongoDB not connected - cannot read alarms from database")
            logger.info("Check backend service logs or MongoDB directly")
            logger.info("Or start MongoDB: docker run -d -p 27017:27017 --name safety_mongodb mongo:5.0")
        
        # Print final stats
        logger.info("\n" + "=" * 60)
        logger.info("FINAL STATISTICS")
        logger.info("=" * 60)
        final_stats = app.get_stats()
        logger.info(f"Total frames processed: {final_stats.get('total_frames', 0)}")
        logger.info(f"Average FPS: {final_stats.get('fps', 0):.1f}")
        logger.info(f"Events pending upload: {final_stats.get('events_pending', 0)}")
        
        if mongo_client.is_connected():
            logger.info(f"Alarms in database: {len(new_alarms) if 'new_alarms' in locals() else 0}")
        
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        app.stop()
    except Exception as e:
        logger.error(f"Error during test: {e}", exc_info=True)
        app.stop()
        raise
    finally:
        logger.info("Test completed")


if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Test pipeline with one camera and read alarms')
    parser.add_argument('--camera', type=str, required=True,
                       help='Path to video file or stream URL')
    parser.add_argument('--duration', type=int, default=60,
                       help='Duration to run pipeline in seconds (default: 60)')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.camera) and not args.camera.startswith(('http://', 'https://', 'rtsp://')):
        logger.error(f"Camera path/URL not found: {args.camera}")
        logger.error("Provide a valid video file path or stream URL")
        sys.exit(1)
    
    run_pipeline_test(args.camera, args.duration)

