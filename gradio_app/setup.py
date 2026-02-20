#!/usr/bin/env python3
"""
Setup script for Gradio Safety Compliance Application
Installs dependencies and verifies configuration
"""
import subprocess
import sys
import os
from pathlib import Path

def install_dependencies():
    """Install required dependencies"""
    print("Installing Gradio application dependencies...")
    
    requirements_file = Path(__file__).parent.parent / "requirements_gradio.txt"
    
    if not requirements_file.exists():
        print(f"Error: {requirements_file} not found")
        return False
    
    try:
        subprocess.check_call([
            sys.executable, "-m", "pip", "install", "-q",
            "-r", str(requirements_file)
        ])
        print("✓ Gradio dependencies installed")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error installing dependencies: {e}")
        return False

def install_pymongo():
    """Install pymongo if not available"""
    try:
        import pymongo
        print("✓ pymongo already installed")
        return True
    except ImportError:
        print("Installing pymongo...")
        try:
            subprocess.check_call([
                sys.executable, "-m", "pip", "install", "-q", "pymongo"
            ])
            print("✓ pymongo installed")
            return True
        except subprocess.CalledProcessError as e:
            print(f"Error installing pymongo: {e}")
            return False

def verify_imports():
    """Verify all modules can be imported"""
    print("\nVerifying module imports...")
    
    modules = [
        ("gradio", "Gradio"),
        ("plotly", "Plotly"),
        ("pandas", "Pandas"),
        ("psutil", "psutil"),
        ("pymongo", "PyMongo"),
        ("kafka", "kafka-python"),
    ]
    
    all_ok = True
    for module_name, display_name in modules:
        try:
            if module_name == "kafka":
                import kafka
            else:
                __import__(module_name)
            print(f"✓ {display_name} import OK")
        except ImportError:
            print(f"✗ {display_name} import FAILED")
            all_ok = False
    
    return all_ok

def verify_config():
    """Verify configuration file exists"""
    print("\nVerifying configuration...")
    
    config_file = Path(__file__).parent / "config" / "app_config.yaml"
    
    if config_file.exists():
        print(f"✓ Configuration file found: {config_file}")
        return True
    else:
        print(f"✗ Configuration file not found: {config_file}")
        return False

def create_directories():
    """Create necessary directories"""
    print("\nCreating necessary directories...")
    
    # Camera storage directory
    camera_dir = Path.home() / ".safety_compliance"
    camera_dir.mkdir(parents=True, exist_ok=True)
    print(f"✓ Camera storage directory: {camera_dir}")
    
    # Pipeline config directory
    pipeline_config_dir = Path(__file__).parent.parent / "configs"
    pipeline_config_dir.mkdir(parents=True, exist_ok=True)
    print(f"✓ Pipeline config directory: {pipeline_config_dir}")
    
    return True

def main():
    """Main setup function"""
    print("=" * 60)
    print("Gradio Safety Compliance Application Setup")
    print("=" * 60)
    
    success = True
    
    # Install dependencies
    if not install_dependencies():
        success = False
    
    # Install pymongo
    if not install_pymongo():
        success = False
    
    # Verify imports
    if not verify_imports():
        success = False
    
    # Verify config
    if not verify_config():
        success = False
    
    # Create directories
    if not create_directories():
        success = False
    
    print("\n" + "=" * 60)
    if success:
        print("✓ Setup completed successfully!")
        print("\nYou can now run the application with:")
        print("  python -m gradio_app.run_app")
    else:
        print("✗ Setup completed with errors. Please review above messages.")
    print("=" * 60)
    
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())

