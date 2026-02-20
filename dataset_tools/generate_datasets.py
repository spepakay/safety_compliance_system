#!/usr/bin/env python3
"""
Dataset Generator for Safety Compliance System
Creates synthetic and augmented datasets for:
- PPE (helmets, vests, gloves, glasses)
- Smoke and fire scenarios
- Industrial actions
"""
import argparse
import logging
from pathlib import Path
import random

import cv2
import numpy as np
from tqdm import tqdm
import albumentations as A

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class PPEDatasetGenerator:
    """
    Generate PPE detection datasets
    """
    
    def __init__(self, output_dir: str):
        """
        Initialize dataset generator
        
        Args:
            output_dir: Output directory for dataset
        """
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        (self.output_dir / 'images').mkdir(exist_ok=True)
        (self.output_dir / 'labels').mkdir(exist_ok=True)
        
        # Augmentation pipeline
        self.augmentation = A.Compose([
            A.RandomBrightnessContrast(p=0.5),
            A.HueSaturationValue(p=0.3),
            A.GaussianBlur(blur_limit=3, p=0.3),
            A.GaussNoise(p=0.2),
            A.RandomRotate90(p=0.2),
            A.HorizontalFlip(p=0.5)
        ], bbox_params=A.BboxParams(format='yolo', label_fields=['class_labels']))
        
        logger.info(f"Dataset generator initialized. Output: {output_dir}")
    
    def generate_synthetic_ppe_images(self, num_samples: int = 1000):
        """
        Generate synthetic PPE images
        
        Args:
            num_samples: Number of samples to generate
        """
        logger.info(f"Generating {num_samples} synthetic PPE images...")
        
        # PPE class mapping
        ppe_classes = {
            0: 'helmet',
            1: 'safety_vest',
            2: 'gloves',
            3: 'safety_glasses',
            4: 'no_ppe'
        }
        
        for i in tqdm(range(num_samples)):
            # Create synthetic image (placeholder)
            image = self._create_synthetic_worker_image()
            
            # Generate random PPE configuration
            has_helmet = random.random() > 0.3
            has_vest = random.random() > 0.4
            has_glasses = random.random() > 0.5
            
            # Create bounding boxes
            bboxes = []
            labels = []
            
            if has_helmet:
                # Helmet is in top 20% of image
                bboxes.append([0.5, 0.1, 0.3, 0.15])  # [x_center, y_center, width, height]
                labels.append(0)
            
            if has_vest:
                # Vest is in middle section
                bboxes.append([0.5, 0.5, 0.4, 0.3])
                labels.append(1)
            
            if has_glasses:
                # Glasses near top
                bboxes.append([0.5, 0.15, 0.2, 0.05])
                labels.append(3)
            
            # Apply augmentation
            augmented = self.augmentation(
                image=image,
                bboxes=bboxes,
                class_labels=labels
            )
            
            # Save image
            image_path = self.output_dir / 'images' / f'ppe_{i:06d}.jpg'
            cv2.imwrite(str(image_path), augmented['image'])
            
            # Save labels in YOLO format
            label_path = self.output_dir / 'labels' / f'ppe_{i:06d}.txt'
            with open(label_path, 'w') as f:
                for bbox, label in zip(augmented['bboxes'], augmented['class_labels']):
                    x_center, y_center, width, height = bbox
                    f.write(f"{label} {x_center} {y_center} {width} {height}\n")
        
        # Create dataset.yaml for YOLO training
        yaml_content = f"""
# PPE Detection Dataset
path: {self.output_dir}
train: images
val: images

# Classes
nc: {len(ppe_classes)}
names: {list(ppe_classes.values())}
"""
        with open(self.output_dir / 'dataset.yaml', 'w') as f:
            f.write(yaml_content)
        
        logger.info(f"Dataset generation complete. Files saved to {self.output_dir}")
    
    def _create_synthetic_worker_image(self) -> np.ndarray:
        """
        Create synthetic worker image
        
        Returns:
            Synthetic image
        """
        # Create base image (industrial background)
        height, width = 640, 640
        image = np.random.randint(80, 120, (height, width, 3), dtype=np.uint8)
        
        # Add simple worker silhouette (placeholder)
        # In production, would use 3D models or template images
        
        # Body (rectangle)
        cv2.rectangle(image, (200, 250), (440, 550), (100, 100, 150), -1)
        
        # Head (circle)
        cv2.circle(image, (320, 150), 70, (200, 180, 160), -1)
        
        # Arms
        cv2.rectangle(image, (150, 300), (200, 500), (100, 100, 150), -1)
        cv2.rectangle(image, (440, 300), (490, 500), (100, 100, 150), -1)
        
        return image


class SmokeFire Dataset Generator:
    """
    Generate smoke and fire detection datasets
    """
    
    def __init__(self, output_dir: str):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def generate_smoke_fire_samples(self, num_samples: int = 500):
        """
        Generate synthetic smoke/fire images
        
        Args:
            num_samples: Number of samples
        """
        logger.info(f"Generating {num_samples} smoke/fire samples...")
        
        for i in tqdm(range(num_samples)):
            # Create base industrial scene
            image = self._create_industrial_scene()
            
            # Randomly add smoke or fire
            if random.random() > 0.5:
                image = self._add_smoke_effect(image)
                label = "smoke"
            else:
                image = self._add_fire_effect(image)
                label = "fire"
            
            # Save
            cv2.imwrite(str(self.output_dir / f'{label}_{i:06d}.jpg'), image)
        
        logger.info("Smoke/fire dataset generation complete")
    
    def _create_industrial_scene(self) -> np.ndarray:
        """Create base industrial scene"""
        return np.random.randint(50, 150, (480, 640, 3), dtype=np.uint8)
    
    def _add_smoke_effect(self, image: np.ndarray) -> np.ndarray:
        """Add smoke effect to image"""
        # Add gray/white regions to simulate smoke
        h, w = image.shape[:2]
        smoke_region = np.random.randint(180, 230, (h//3, w//2, 3), dtype=np.uint8)
        
        # Blend smoke into image
        y, x = h//4, w//4
        alpha = 0.6
        image[y:y+h//3, x:x+w//2] = cv2.addWeighted(
            image[y:y+h//3, x:x+w//2], 1-alpha,
            smoke_region, alpha, 0
        )
        
        return image
    
    def _add_fire_effect(self, image: np.ndarray) -> np.ndarray:
        """Add fire effect to image"""
        # Add orange/red regions to simulate fire
        h, w = image.shape[:2]
        fire_region = np.zeros((h//4, w//3, 3), dtype=np.uint8)
        fire_region[:, :, 2] = np.random.randint(200, 255, (h//4, w//3))  # Red
        fire_region[:, :, 1] = np.random.randint(100, 180, (h//4, w//3))  # Green
        
        # Blend into image
        y, x = h//2, w//3
        alpha = 0.7
        image[y:y+h//4, x:x+w//3] = cv2.addWeighted(
            image[y:y+h//4, x:x+w//3], 1-alpha,
            fire_region, alpha, 0
        )
        
        return image


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='Dataset Generator for Safety Compliance')
    parser.add_argument('--type', choices=['ppe', 'smoke_fire', 'all'], default='all')
    parser.add_argument('--output-dir', default='data/datasets')
    parser.add_argument('--num-samples', type=int, default=1000)
    
    args = parser.parse_args()
    
    if args.type in ['ppe', 'all']:
        logger.info("Generating PPE dataset...")
        ppe_gen = PPEDatasetGenerator(f"{args.output_dir}/ppe")
        ppe_gen.generate_synthetic_ppe_images(args.num_samples)
    
    if args.type in ['smoke_fire', 'all']:
        logger.info("Generating smoke/fire dataset...")
        sf_gen = SmokeFireDatasetGenerator(f"{args.output_dir}/smoke_fire")
        sf_gen.generate_smoke_fire_samples(args.num_samples // 2)
    
    logger.info("Dataset generation complete!")


if __name__ == '__main__':
    main()
