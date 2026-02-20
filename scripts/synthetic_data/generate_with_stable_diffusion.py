#!/usr/bin/env python3
"""
Generate Synthetic PPE Training Data using Stable Diffusion
Requires: diffusers, transformers, accelerate
"""
import os
import json
from pathlib import Path
from typing import List, Dict
import torch
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler
from PIL import Image
import random

# Configuration
OUTPUT_DIR = Path("./datasets/synthetic_ppe_sd")
NUM_IMAGES_PER_PROMPT = 100
SEED = 42


class PPEImageGenerator:
    """Generate synthetic PPE images using Stable Diffusion"""

    def __init__(self, model_id="runwayml/stable-diffusion-v1-5", device="cuda"):
        """Initialize Stable Diffusion pipeline"""
        print(f"Loading Stable Diffusion model: {model_id}")

        self.pipe = StableDiffusionPipeline.from_pretrained(
            model_id,
            torch_dtype=torch.float16 if device == "cuda" else torch.float32,
            safety_checker=None,  # Disable for industrial images
        )

        # Use faster scheduler
        self.pipe.scheduler = DPMSolverMultistepScheduler.from_config(
            self.pipe.scheduler.config
        )

        self.pipe = self.pipe.to(device)
        self.device = device

        # Enable memory optimizations
        if device == "cuda":
            self.pipe.enable_attention_slicing()
            # self.pipe.enable_xformers_memory_efficient_attention()  # If xformers installed

    def generate_prompts(self) -> List[Dict[str, str]]:
        """Generate diverse prompts for PPE scenarios"""

        # PPE types
        ppe_combinations = [
            "yellow PVC chemical suit, hard hat, breathing apparatus",
            "blue IFR flame retardant suit, safety goggles, heat-resistant gloves",
            "gray arc flash suit, face shield, insulated gloves",
            "orange high-visibility vest, white hard hat, safety glasses",
            "green coveralls, hard hat, work gloves, safety boots",
            "full-face respirator, safety vest, hard hat",
            "BA set breathing apparatus, chemical gloves, PVC suit",
            "airline mask, yellow vest, safety helmet",
        ]

        # Missing PPE (violations)
        violation_scenarios = [
            "worker without hard hat wearing safety vest",
            "worker without safety goggles in industrial area",
            "worker without gloves handling equipment",
            "worker without high-visibility vest",
        ]

        # Environments
        environments = [
            "chemical plant with pipes and valves",
            "manufacturing facility with assembly lines",
            "industrial warehouse with metal grating",
            "refinery with tanks and towers",
            "factory floor with machinery",
            "petrochemical facility with complex piping",
        ]

        # Lighting conditions
        lighting = [
            "low ambient lighting",
            "dim overhead lights",
            "yellow safety lights",
            "harsh shadows",
            "backlit scene",
            "fluorescent lighting",
            "low-light industrial environment",
        ]

        # Camera angles
        camera_angles = [
            "overhead camera view from 3 meters",
            "ceiling-mounted camera at 4 meters height",
            "high angle security camera view from 5 meters",
            "elevated camera perspective at 2.5 meters",
            "downward angle from ceiling camera",
        ]

        # Clutter elements
        clutter = [
            "lots of pipes and equipment clutter",
            "industrial machinery in background",
            "metal structures and grating",
            "storage racks and pallets",
            "electrical panels and conduits",
            "complex pipe network overhead",
        ]

        # Generate diverse prompts
        prompts = []

        # Standard PPE scenarios
        for i in range(50):
            ppe = random.choice(ppe_combinations)
            env = random.choice(environments)
            light = random.choice(lighting)
            angle = random.choice(camera_angles)
            clut = random.choice(clutter)

            prompt = f"industrial worker wearing {ppe} in {env}, {light}, {angle}, {clut}, photorealistic, industrial safety, high quality"

            prompts.append(
                {
                    "prompt": prompt,
                    "negative_prompt": "cartoon, anime, drawing, sketch, low quality, blurry, distorted",
                    "category": "ppe_complete",
                }
            )

        # Violation scenarios (missing PPE)
        for i in range(15):
            violation = random.choice(violation_scenarios)
            env = random.choice(environments)
            light = random.choice(lighting)
            angle = random.choice(camera_angles)

            prompt = f"{violation} in {env}, {light}, {angle}, photorealistic, industrial scene"

            prompts.append(
                {
                    "prompt": prompt,
                    "negative_prompt": "cartoon, anime, drawing, low quality",
                    "category": "ppe_violation",
                }
            )

        # Multiple workers
        for i in range(20):
            num_workers = random.choice(["three", "four", "five", "multiple"])
            ppe = random.choice(ppe_combinations)
            env = random.choice(environments)
            light = random.choice(lighting)
            angle = random.choice(camera_angles)

            prompt = f"{num_workers} industrial workers wearing {ppe} in {env}, {light}, {angle}, group of workers, photorealistic"

            prompts.append(
                {
                    "prompt": prompt,
                    "negative_prompt": "cartoon, anime, low quality",
                    "category": "multiple_workers",
                }
            )

        # Specific PPE focus
        specific_ppe = [
            ("yellow PVC chemical protection suit", "pvc_suit"),
            ("blue IFR flame retardant suit", "ifr_suit"),
            ("gray arc flash protective suit", "arc_suit"),
            ("breathing apparatus BA set with mask", "ba_set"),
            ("airline respiratory mask", "airline_mask"),
            ("orange high-visibility safety vest", "safety_vest"),
            ("white industrial hard hat", "hardhat"),
            ("safety goggles and face shield", "eye_protection"),
        ]

        for ppe_desc, category in specific_ppe:
            for i in range(10):
                env = random.choice(environments)
                light = random.choice(lighting)
                angle = random.choice(camera_angles)

                prompt = f"close-up of industrial worker wearing {ppe_desc} in {env}, {light}, {angle}, detailed PPE, photorealistic"

                prompts.append(
                    {"prompt": prompt, "negative_prompt": "cartoon, anime, low quality", "category": category}
                )

        return prompts

    def generate_images(self, prompts: List[Dict], images_per_prompt: int = 4):
        """Generate images from prompts"""

        output_dir = OUTPUT_DIR / "images"
        output_dir.mkdir(parents=True, exist_ok=True)

        metadata = []
        image_counter = 0

        generator = torch.Generator(device=self.device).manual_seed(SEED)

        for prompt_idx, prompt_data in enumerate(prompts):
            print(f"\nGenerating images for prompt {prompt_idx + 1}/{len(prompts)}")
            print(f"Prompt: {prompt_data['prompt'][:100]}...")

            try:
                # Generate multiple variations
                images = self.pipe(
                    prompt_data["prompt"],
                    negative_prompt=prompt_data["negative_prompt"],
                    num_inference_steps=30,
                    guidance_scale=7.5,
                    num_images_per_prompt=images_per_prompt,
                    generator=generator,
                    height=1080,  # Industrial camera resolution
                    width=1920,
                ).images

                # Save images
                for img_idx, image in enumerate(images):
                    filename = f"img_{image_counter:06d}.png"
                    filepath = output_dir / filename
                    image.save(filepath)

                    # Store metadata
                    metadata.append(
                        {
                            "image_id": image_counter,
                            "file_name": filename,
                            "prompt": prompt_data["prompt"],
                            "category": prompt_data["category"],
                            "width": 1920,
                            "height": 1080,
                        }
                    )

                    image_counter += 1

                print(f"  Generated {len(images)} images (total: {image_counter})")

            except Exception as e:
                print(f"  Error generating images: {e}")
                continue

        # Save metadata
        metadata_file = OUTPUT_DIR / "metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        print(f"\n✅ Generation complete!")
        print(f"   Total images: {image_counter}")
        print(f"   Output directory: {output_dir}")
        print(f"   Metadata: {metadata_file}")

        return metadata


def main():
    """Main execution"""
    print("=" * 60)
    print("Synthetic PPE Data Generation with Stable Diffusion")
    print("=" * 60)

    # Check CUDA availability
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"\nUsing device: {device}")

    if device == "cpu":
        print("⚠️  Warning: Running on CPU will be very slow!")
        print("   Consider using a GPU for faster generation.")

    # Initialize generator
    generator = PPEImageGenerator(device=device)

    # Generate prompts
    print("\nGenerating prompts...")
    prompts = generator.generate_prompts()
    print(f"Created {len(prompts)} unique prompts")

    # Show sample prompts
    print("\nSample prompts:")
    for i, p in enumerate(prompts[:3]):
        print(f"  {i+1}. {p['prompt'][:80]}...")

    # Generate images
    print(f"\nGenerating {NUM_IMAGES_PER_PROMPT} images per prompt...")
    print(f"Total images to generate: {len(prompts) * NUM_IMAGES_PER_PROMPT}")

    metadata = generator.generate_images(prompts, images_per_prompt=NUM_IMAGES_PER_PROMPT)

    # Summary
    print("\n" + "=" * 60)
    print("Summary:")
    print(f"  Prompts: {len(prompts)}")
    print(f"  Images per prompt: {NUM_IMAGES_PER_PROMPT}")
    print(f"  Total images generated: {len(metadata)}")
    print(f"  Output: {OUTPUT_DIR}")
    print("=" * 60)

    print("\nNext steps:")
    print("  1. Review generated images for quality")
    print("  2. Annotate images with PPE bounding boxes")
    print("  3. Use tools like LabelImg or CVAT for annotation")
    print("  4. Train YOLOv8 model on annotated data")


if __name__ == "__main__":
    main()
