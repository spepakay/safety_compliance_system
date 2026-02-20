"""
Test script for both Safety and Food Inspection pipelines
"""
import logging
import sys
import time
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from edge.app.main import SafetyComplianceEdge

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_safety_pipeline(config_path: str = "configs/edge/example_edge_config.yaml", duration: int = 30):
    """Test safety compliance pipeline"""
    logger.info("=" * 60)
    logger.info("Testing Safety Compliance Pipeline")
    logger.info("=" * 60)
    
    # Ensure config is set to safety
    import yaml
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    if config.get('pipeline', {}).get('type') != 'safety':
        logger.warning(f"Config pipeline type is not 'safety', updating...")
        config.setdefault('pipeline', {})['type'] = 'safety'
        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        logger.info("Config updated to safety pipeline")
    
    try:
        app = SafetyComplianceEdge(
            config_path=config_path,
            debug=False
        )
        
        app.initialize()
        
        # Verify pipeline type
        if app.pipeline_type != 'safety':
            logger.error(f"Pipeline type mismatch! Expected 'safety', got '{app.pipeline_type}'")
            return False
        
        logger.info("✅ Safety pipeline initialized successfully")
        logger.info(f"  - Object Detector: {app.object_detector is not None}")
        logger.info(f"  - PPE Detector: {app.ppe_detector is not None}")
        logger.info(f"  - Vehicle Detector: {app.vehicle_detector is not None}")
        logger.info(f"  - Tracker: {app.tracker is not None}")
        logger.info(f"  - Rule Engine: {app.rule_engine is not None}")
        
        app.start()
        logger.info(f"Pipeline started. Running for {duration} seconds...")
        
        start_time = time.time()
        while time.time() - start_time < duration:
            time.sleep(5)
            stats = app.get_stats()
            logger.info(f"Stats: frames={stats['total_frames']}, fps={stats['fps']:.1f}")
        
        app.stop()
        logger.info("✅ Safety pipeline test completed successfully")
        return True
        
    except Exception as e:
        logger.error(f"❌ Safety pipeline test failed: {e}", exc_info=True)
        return False


def test_food_inspection_pipeline(config_path: str = "configs/edge/food_inspection_config.yaml", duration: int = 30):
    """Test food inspection pipeline"""
    logger.info("=" * 60)
    logger.info("Testing Food Inspection Pipeline")
    logger.info("=" * 60)
    
    # Ensure config exists and is set to food_inspection
    import yaml
    config_file = Path(config_path)
    
    if not config_file.exists():
        logger.error(f"Config file not found: {config_path}")
        logger.info("Creating default food inspection config...")
        # Use the example config as base
        with open("configs/edge/example_edge_config.yaml", 'r') as f:
            config = yaml.safe_load(f)
        
        config['pipeline'] = {'type': 'food_inspection'}
        config['food_inspection'] = {
            'enabled': True,
            'hand_detection': {
                'enabled': True,
                'model_type': 'mediapipe',
                'max_hands': 2,
                'min_detection_confidence': 0.5,
                'min_tracking_confidence': 0.5,
                'use_landmarks': True
            },
            'food_detection': {
                'enabled': True,
                'model_type': 'yolov8_food',
                'model_path': 'yolov8n.pt',
                'confidence_threshold': 0.5,
                'food_classes': []
            },
            'glove_detection': {
                'enabled': True,
                'model_type': 'mobilenet',
                'model_path': 'models/glove_mobilenet.pt',
                'confidence_threshold': 0.6,
                'input_size': 224
            },
            'hand_tracking': {
                'enabled': True,
                'tracker_type': 'bytetrack',
                'max_age': 30,
                'min_hits': 3
            }
        }
        
        config_file.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False)
        logger.info(f"Created config file: {config_path}")
    
    try:
        app = SafetyComplianceEdge(
            config_path=config_path,
            debug=False
        )
        
        app.initialize()
        
        # Verify pipeline type
        if app.pipeline_type != 'food_inspection':
            logger.error(f"Pipeline type mismatch! Expected 'food_inspection', got '{app.pipeline_type}'")
            return False
        
        logger.info("✅ Food inspection pipeline initialized successfully")
        logger.info(f"  - Hand Detector: {app.hand_detector is not None}")
        logger.info(f"  - Food Detector: {app.food_detector is not None}")
        logger.info(f"  - Glove Detector: {app.glove_detector is not None}")
        logger.info(f"  - Hand Tracker: {app.hand_tracker is not None}")
        logger.info(f"  - Rule Engine: {app.rule_engine is not None}")
        
        app.start()
        logger.info(f"Pipeline started. Running for {duration} seconds...")
        
        start_time = time.time()
        while time.time() - start_time < duration:
            time.sleep(5)
            stats = app.get_stats()
            logger.info(f"Stats: frames={stats['total_frames']}, fps={stats['fps']:.1f}")
        
        app.stop()
        logger.info("✅ Food inspection pipeline test completed successfully")
        return True
        
    except Exception as e:
        logger.error(f"❌ Food inspection pipeline test failed: {e}", exc_info=True)
        return False


def main():
    """Run tests for both pipelines"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Test Safety and Food Inspection Pipelines')
    parser.add_argument('--safety-config', type=str, default='configs/edge/example_edge_config.yaml',
                       help='Path to safety pipeline config')
    parser.add_argument('--food-config', type=str, default='configs/edge/food_inspection_config.yaml',
                       help='Path to food inspection pipeline config')
    parser.add_argument('--duration', type=int, default=30,
                       help='Test duration in seconds')
    parser.add_argument('--pipeline', type=str, choices=['safety', 'food', 'both'], default='both',
                       help='Which pipeline(s) to test')
    
    args = parser.parse_args()
    
    results = {}
    
    if args.pipeline in ['safety', 'both']:
        results['safety'] = test_safety_pipeline(args.safety_config, args.duration)
    
    if args.pipeline in ['food', 'both']:
        results['food'] = test_food_inspection_pipeline(args.food_config, args.duration)
    
    # Summary
    logger.info("=" * 60)
    logger.info("Test Summary")
    logger.info("=" * 60)
    for pipeline, success in results.items():
        status = "✅ PASSED" if success else "❌ FAILED"
        logger.info(f"{pipeline.upper()} Pipeline: {status}")
    
    all_passed = all(results.values())
    return 0 if all_passed else 1


if __name__ == '__main__':
    sys.exit(main())

