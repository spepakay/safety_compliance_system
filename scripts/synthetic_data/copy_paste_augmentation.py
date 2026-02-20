#!/usr/bin/env python3
"""
Copy-Paste Augmentation for PPE Detection
Paste workers with PPE into industrial backgrounds
"""
import cv2
import numpy as np
import json
from pathlib import Path
from typing import List, Tuple, Dict
import random
from PIL import Image
import albumentations as A


class CopyPasteAugmenter:
    """Copy-paste augmentation for PPE detection"""

    def __init__(self, background_dir: Path, foreground_dir: Path, output_dir: Path):
        """
        Args:
            background_dir: Directory with industrial environment backgrounds
            foreground_dir: Directory with segmented workers in PPE
            output_dir: Output directory for augmented images
        """
        self.background_dir = Path(background_dir)
        self.foreground_dir = Path(foreground_dir)
        self.output_dir = Path(output_dir)

        # Load images
        self.backgrounds = list(self.background_dir.glob("*.jpg")) + list(
            self.background_dir.glob("*.png")
        )
        self.foregrounds = self._load_foregrounds()

        print(f"Loaded {len(self.backgrounds)} backgrounds")
        print(f"Loaded {len(self.foregrounds)} foreground workers")

        # Create output directories
        (self.output_dir / "images").mkdir(parents=True, exist_ok=True)
        (self.output_dir / "labels").mkdir(parents=True, exist_ok=True)

    def _load_foregrounds(self) -> List[Dict]:
        """Load foreground images with masks"""
        foregrounds = []

        # Expect foreground images with corresponding mask files
        for img_path in self.foreground_dir.glob("*.png"):
            mask_path = img_path.parent / f"{img_path.stem}_mask.png"

            if mask_path.exists():
                foregrounds.append({"image": str(img_path), "mask": str(mask_path), "stem": img_path.stem})

        return foregrounds

    def paste_worker(
        self, background: np.ndarray, foreground_data: Dict, position: Tuple[int, int], scale: float = 1.0
    ) -> Tuple[np.ndarray, List[Dict]]:
        """
        Paste worker into background

        Returns:
            Augmented image and list of bounding boxes with PPE annotations
        """
        # Load foreground and mask
        fg_img = cv2.imread(foreground_data["image"], cv2.IMREAD_UNCHANGED)
        fg_mask = cv2.imread(foreground_data["mask"], cv2.IMREAD_GRAYSCALE)

        if fg_img is None or fg_mask is None:
            return background, []

        # Resize if needed
        if scale != 1.0:
            new_size = (int(fg_img.shape[1] * scale), int(fg_img.shape[0] * scale))
            fg_img = cv2.resize(fg_img, new_size)
            fg_mask = cv2.resize(fg_mask, new_size)

        h, w = fg_img.shape[:2]
        bg_h, bg_w = background.shape[:2]

        # Check if position is valid
        x, y = position
        if x + w > bg_w or y + h > bg_h or x < 0 or y < 0:
            return background, []

        # Extract region of interest
        roi = background[y : y + h, x : x + w]

        # Apply mask
        mask_3ch = cv2.cvtColor(fg_mask, cv2.COLOR_GRAY2BGR) / 255.0
        fg_img_float = fg_img.astype(float)
        roi_float = roi.astype(float)

        # Blend using mask
        blended = fg_img_float * mask_3ch + roi_float * (1 - mask_3ch)

        # Color matching (simple version - match mean and std)
        for c in range(3):
            fg_mean = blended[:, :, c].mean()
            fg_std = blended[:, :, c].std()
            bg_mean = roi[:, :, c].mean()
            bg_std = roi[:, :, c].std()

            # Adjust foreground to match background statistics
            blended[:, :, c] = (blended[:, :, c] - fg_mean) * (bg_std / (fg_std + 1e-6)) + bg_mean

        blended = np.clip(blended, 0, 255).astype(np.uint8)

        # Paste back
        background[y : y + h, x : x + w] = blended

        # Generate bounding boxes for PPE items
        # This is a simplified version - you'd extract actual PPE locations from annotations
        annotations = self._generate_annotations(x, y, w, h, foreground_data)

        return background, annotations

    def _generate_annotations(self, x: int, y: int, w: int, h: int, fg_data: Dict) -> List[Dict]:
        """
        Generate YOLO format annotations for PPE items

        In production, you'd load actual PPE locations from annotation files
        """
        annotations = []

        # Person bounding box
        annotations.append(
            {
                "class_id": 11,  # person
                "class_name": "person",
                "bbox": [x, y, w, h],
                "bbox_norm": [x / 1920, y / 1080, w / 1920, h / 1080],  # Normalized
            }
        )

        # Estimate PPE locations (simplified - should be from actual annotations)
        # Hard hat (top 15% of person)
        hat_h = int(h * 0.15)
        annotations.append(
            {
                "class_id": 0,
                "class_name": "hardhat",
                "bbox": [x + int(w * 0.2), y, int(w * 0.6), hat_h],
                "bbox_norm": [
                    (x + int(w * 0.2)) / 1920,
                    y / 1080,
                    int(w * 0.6) / 1920,
                    hat_h / 1080,
                ],
            }
        )

        # Safety vest (middle 40% of person)
        vest_y = y + int(h * 0.2)
        vest_h = int(h * 0.4)
        annotations.append(
            {
                "class_id": 1,
                "class_name": "safety_vest",
                "bbox": [x + int(w * 0.1), vest_y, int(w * 0.8), vest_h],
                "bbox_norm": [
                    (x + int(w * 0.1)) / 1920,
                    vest_y / 1080,
                    int(w * 0.8) / 1920,
                    vest_h / 1080,
                ],
            }
        )

        return annotations

    def generate_scene(self, num_workers: int = 5) -> Tuple[np.ndarray, List[Dict]]:
        """Generate one synthetic scene with multiple workers"""

        # Select random background
        bg_path = random.choice(self.backgrounds)
        background = cv2.imread(str(bg_path))

        if background is None:
            return None, []

        bg_h, bg_w = background.shape[:2]

        # Collect all annotations
        all_annotations = []

        # Add multiple workers
        for i in range(num_workers):
            # Select random worker
            worker = random.choice(self.foregrounds)

            # Random scale (simulating distance from camera)
            # Closer to camera = larger, farther = smaller
            scale = random.uniform(0.3, 1.0)

            # Random position
            # Avoid edges
            margin = int(max(bg_w, bg_h) * 0.1)
            x = random.randint(margin, bg_w - margin - 200)
            y = random.randint(margin, bg_h - margin - 300)

            # Paste worker
            background, annotations = self.paste_worker(background, worker, (x, y), scale=scale)

            all_annotations.extend(annotations)

        # Apply post-processing augmentations
        background = self.apply_augmentations(background)

        return background, all_annotations

    def apply_augmentations(self, image: np.ndarray) -> np.ndarray:
        """Apply realistic augmentations for industrial environments"""

        transform = A.Compose(
            [
                # Lighting variations
                A.RandomBrightnessContrast(brightness_limit=0.3, contrast_limit=0.3, p=0.8),
                # Simulate low-light conditions
                A.RandomGamma(gamma_limit=(50, 150), p=0.5),
                # Color shifts
                A.HueSaturationValue(hue_shift_limit=10, sat_shift_limit=20, val_shift_limit=20, p=0.5),
                # Noise (sensor noise in low light)
                A.GaussNoise(var_limit=(10.0, 50.0), p=0.3),
                # Motion blur (camera or worker movement)
                A.MotionBlur(blur_limit=7, p=0.2),
                # Lens effects
                A.OpticalDistortion(distort_limit=0.05, shift_limit=0.05, p=0.1),
            ]
        )

        augmented = transform(image=image)
        return augmented["image"]

    def generate_dataset(self, num_images: int = 1000, workers_per_image: Tuple[int, int] = (3, 10)):
        """Generate complete dataset"""

        print(f"\nGenerating {num_images} synthetic images...")

        coco_dataset = {"images": [], "annotations": [], "categories": self._get_categories()}

        annotation_id = 0

        for img_id in range(num_images):
            if img_id % 100 == 0:
                print(f"Progress: {img_id}/{num_images}")

            # Random number of workers
            num_workers = random.randint(*workers_per_image)

            # Generate scene
            image, annotations = self.generate_scene(num_workers)

            if image is None:
                continue

            # Save image
            img_filename = f"img_{img_id:06d}.jpg"
            img_path = self.output_dir / "images" / img_filename
            cv2.imwrite(str(img_path), image)

            # Add to COCO dataset
            image_info = {
                "id": img_id,
                "file_name": img_filename,
                "width": image.shape[1],
                "height": image.shape[0],
            }
            coco_dataset["images"].append(image_info)

            # Add annotations
            for ann in annotations:
                x, y, w, h = ann["bbox"]
                coco_ann = {
                    "id": annotation_id,
                    "image_id": img_id,
                    "category_id": ann["class_id"],
                    "bbox": [x, y, w, h],
                    "area": w * h,
                    "iscrowd": 0,
                }
                coco_dataset["annotations"].append(coco_ann)
                annotation_id += 1

                # Save YOLO format label
                yolo_label = self._bbox_to_yolo(ann["bbox"], image.shape[1], image.shape[0])
                label_file = self.output_dir / "labels" / f"img_{img_id:06d}.txt"
                with open(label_file, "a") as f:
                    f.write(f"{ann['class_id']} {yolo_label}\n")

        # Save COCO annotations
        coco_file = self.output_dir / "annotations.json"
        with open(coco_file, "w") as f:
            json.dump(coco_dataset, f, indent=2)

        print(f"\n✅ Dataset generation complete!")
        print(f"   Images: {len(coco_dataset['images'])}")
        print(f"   Annotations: {len(coco_dataset['annotations'])}")
        print(f"   Output: {self.output_dir}")

    def _bbox_to_yolo(self, bbox: List[int], img_w: int, img_h: int) -> str:
        """Convert bbox to YOLO format: x_center y_center width height (normalized)"""
        x, y, w, h = bbox
        x_center = (x + w / 2) / img_w
        y_center = (y + h / 2) / img_h
        width = w / img_w
        height = h / img_h
        return f"{x_center:.6f} {y_center:.6f} {width:.6f} {height:.6f}"

    def _get_categories(self) -> List[Dict]:
        """Get COCO categories for PPE classes"""
        return [
            {"id": 0, "name": "hardhat", "supercategory": "ppe"},
            {"id": 1, "name": "safety_vest", "supercategory": "ppe"},
            {"id": 2, "name": "safety_goggles", "supercategory": "ppe"},
            {"id": 3, "name": "gloves", "supercategory": "ppe"},
            {"id": 4, "name": "safety_boots", "supercategory": "ppe"},
            {"id": 5, "name": "ba_set", "supercategory": "ppe"},
            {"id": 6, "name": "airline_mask", "supercategory": "ppe"},
            {"id": 7, "name": "pvc_suit", "supercategory": "ppe"},
            {"id": 8, "name": "ifr_suit", "supercategory": "ppe"},
            {"id": 9, "name": "arc_suit", "supercategory": "ppe"},
            {"id": 10, "name": "face_shield", "supercategory": "ppe"},
            {"id": 11, "name": "person", "supercategory": "person"},
        ]


def main():
    """Main execution"""
    print("=" * 60)
    print("Copy-Paste Augmentation for PPE Detection")
    print("=" * 60)

    # Paths (update these to your actual paths)
    background_dir = Path("./datasets/industrial_backgrounds")
    foreground_dir = Path("./datasets/ppe_workers_segmented")
    output_dir = Path("./datasets/synthetic_ppe_copypaste")

    # Check if directories exist
    if not background_dir.exists():
        print(f"\n⚠️  Warning: Background directory not found: {background_dir}")
        print("   Please create this directory and add industrial environment images")
        background_dir.mkdir(parents=True, exist_ok=True)
        print(f"   Created: {background_dir}")

    if not foreground_dir.exists():
        print(f"\n⚠️  Warning: Foreground directory not found: {foreground_dir}")
        print("   Please create this directory and add segmented worker images")
        print("   Each image should have a corresponding mask file (*_mask.png)")
        foreground_dir.mkdir(parents=True, exist_ok=True)
        print(f"   Created: {foreground_dir}")

    # Initialize augmenter
    augmenter = CopyPasteAugmenter(background_dir, foreground_dir, output_dir)

    # Generate dataset
    num_images = 1000
    print(f"\nGenerating {num_images} synthetic images...")

    augmenter.generate_dataset(num_images=num_images, workers_per_image=(3, 10))

    print("\nNext steps:")
    print("  1. Review generated images in:", output_dir / "images")
    print("  2. Verify annotations in:", output_dir / "annotations.json")
    print("  3. Use for training YOLOv8 PPE detector")


if __name__ == "__main__":
    main()
