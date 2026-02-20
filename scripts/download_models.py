#!/usr/bin/env python3
"""
Download pre-trained models for Safety Compliance System
"""
import os
import sys
from pathlib import Path
import urllib.request
import hashlib

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root / 'src'))

# Model URLs and checksums (example - replace with actual URLs)
MODELS = {
    'yolov8n.pt': {
        'url': 'https://github.com/ultralytics/assets/releases/download/v0.0.0/yolov8n.pt',
        'checksum': None,  # Add MD5 checksum for verification
        'description': 'YOLOv8 Nano - Object Detection'
    },
    'yolov8s.pt': {
        'url': 'https://github.com/ultralytics/assets/releases/download/v0.0.0/yolov8s.pt',
        'checksum': None,
        'description': 'YOLOv8 Small - Object Detection'
    },
    # Note: PPE, smoke/fire, and action models would need to be trained
    # These are placeholders
}

def download_file(url: str, dest_path: Path, description: str = ""):
    """Download file with progress bar"""
    print(f"Downloading {description}...")
    print(f"  URL: {url}")
    print(f"  Destination: {dest_path}")

    try:
        def progress_hook(count, block_size, total_size):
            percent = int(count * block_size * 100 / total_size)
            sys.stdout.write(f"\r  Progress: {percent}%")
            sys.stdout.flush()

        urllib.request.urlretrieve(url, dest_path, progress_hook)
        print("\n  ✓ Download complete")
        return True
    except Exception as e:
        print(f"\n  ✗ Error: {e}")
        return False

def verify_checksum(file_path: Path, expected_checksum: str) -> bool:
    """Verify file MD5 checksum"""
    if not expected_checksum:
        return True

    print(f"  Verifying checksum...")
    md5 = hashlib.md5()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b""):
            md5.update(chunk)

    actual_checksum = md5.hexdigest()
    if actual_checksum == expected_checksum:
        print(f"  ✓ Checksum verified")
        return True
    else:
        print(f"  ✗ Checksum mismatch!")
        print(f"    Expected: {expected_checksum}")
        print(f"    Got: {actual_checksum}")
        return False

def main():
    print("=" * 60)
    print("Safety Compliance System - Model Download")
    print("=" * 60)
    print()

    # Create models directory
    models_dir = project_root / 'models' / 'checkpoints'
    models_dir.mkdir(parents=True, exist_ok=True)

    print(f"Models directory: {models_dir}")
    print()

    # Download models
    for model_name, model_info in MODELS.items():
        dest_path = models_dir / model_name

        # Skip if already exists
        if dest_path.exists():
            print(f"Model '{model_name}' already exists. Skipping.")
            print()
            continue

        # Download
        success = download_file(
            model_info['url'],
            dest_path,
            model_info['description']
        )

        if not success:
            print(f"Failed to download {model_name}")
            continue

        # Verify checksum
        if model_info['checksum']:
            if not verify_checksum(dest_path, model_info['checksum']):
                print(f"Checksum verification failed for {model_name}")
                dest_path.unlink()  # Remove corrupted file
                continue

        print()

    # Print instructions for custom models
    print("=" * 60)
    print("Note: Custom Models")
    print("=" * 60)
    print()
    print("The following models need to be trained or obtained separately:")
    print("  - ppe_detector.pt (PPE detection model)")
    print("  - smoke_fire_detector.pt (Smoke/fire detection model)")
    print("  - action_recognizer.pt (Action recognition model)")
    print()
    print("To train these models:")
    print("  1. Prepare datasets in datasets/ directory")
    print("  2. Run: python scripts/train_models.py")
    print()
    print("Or place pre-trained models in:", models_dir)
    print()
    print("=" * 60)
    print("Download Complete!")
    print("=" * 60)

if __name__ == '__main__':
    main()
