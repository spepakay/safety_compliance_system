#!/usr/bin/env python3
"""
Test script to verify Gradio application setup
"""
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_imports():
    """Test all module imports"""
    print("Testing module imports...")
    
    tests = [
        ("gradio_app.database.mongo_client", "AlarmMongoClient"),
        ("gradio_app.config.storage", "ConfigStorage"),
        ("gradio_app.config.camera_manager", "CameraManager"),
        ("gradio_app.pipeline.controller", "PipelineController"),
        ("gradio_app.pipeline.kafka_client", "KafkaEventMonitor"),
        ("gradio_app.analysis.dashboard", "DashboardAnalyzer"),
        ("gradio_app.monitoring.realtime", "RealtimeMonitor"),
        ("gradio_app.admin.camera_admin", "CameraAdmin"),
    ]
    
    all_ok = True
    for module_name, class_name in tests:
        try:
            module = __import__(module_name, fromlist=[class_name])
            getattr(module, class_name)
            print(f"✓ {module_name}.{class_name}")
        except Exception as e:
            print(f"✗ {module_name}.{class_name}: {e}")
            all_ok = False
    
    return all_ok

def test_config_loading():
    """Test configuration loading"""
    print("\nTesting configuration loading...")
    
    try:
        from gradio_app.app import SafetyComplianceApp
        
        # Try to initialize (will fail if config is missing, but that's OK)
        config_path = Path(__file__).parent / "config" / "app_config.yaml"
        if config_path.exists():
            try:
                app = SafetyComplianceApp(config_path=str(config_path))
                print("✓ Configuration loaded successfully")
                return True
            except Exception as e:
                print(f"✗ Configuration loading failed: {e}")
                return False
        else:
            print(f"✗ Configuration file not found: {config_path}")
            return False
    except Exception as e:
        print(f"✗ Error testing config: {e}")
        return False

def test_mongodb_connection():
    """Test MongoDB connection (optional)"""
    print("\nTesting MongoDB connection (optional)...")
    
    try:
        from gradio_app.database.mongo_client import AlarmMongoClient
        
        # Try to connect (will fail if MongoDB is not running)
        try:
            client = AlarmMongoClient()
            print("✓ MongoDB connection successful")
            client.close()
            return True
        except Exception as e:
            print(f"⚠ MongoDB connection failed (this is OK if MongoDB is not running): {e}")
            return True  # Not a critical failure
    except Exception as e:
        print(f"✗ Error testing MongoDB: {e}")
        return False

def main():
    """Main test function"""
    print("=" * 60)
    print("Gradio Application Setup Test")
    print("=" * 60)
    
    results = []
    
    results.append(("Module Imports", test_imports()))
    results.append(("Configuration Loading", test_config_loading()))
    results.append(("MongoDB Connection", test_mongodb_connection()))
    
    print("\n" + "=" * 60)
    print("Test Results:")
    print("=" * 60)
    
    all_passed = True
    for test_name, passed in results:
        status = "✓ PASS" if passed else "✗ FAIL"
        print(f"{status}: {test_name}")
        if not passed:
            all_passed = False
    
    print("=" * 60)
    
    if all_passed:
        print("✓ All tests passed!")
        return 0
    else:
        print("✗ Some tests failed")
        return 1

if __name__ == "__main__":
    sys.exit(main())

