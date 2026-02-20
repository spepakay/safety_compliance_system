#!/usr/bin/env python3
"""
Generate Synthetic PPE Training Data using Stable Diffusion with Multi-GPU Support
Optimized for 2x RTX 4090 GPUs
"""
import os
import json
from pathlib import Path
from typing import List, Dict
import torch
import torch.multiprocessing as mp
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler
from PIL import Image
import random
from queue import Queue
from threading import Thread
import time

# Configuration
OUTPUT_DIR = Path("./datasets/synthetic_ppe_sd")
NUM_IMAGES_PER_PROMPT = 100
BATCH_SIZE = 1  # Images per GPU call
SEED = 42

# Multi-GPU Configuration
NUM_GPUS = 2  # Number of GPUs to use
IMAGES_PER_GPU_BATCH = 2  # Generate 2 images per GPU at a time


class MultiGPUPPEGenerator:
    """Multi-GPU PPE Image Generator"""

    def __init__(self, model_id="runwayml/stable-diffusion-v1-5", num_gpus=2):
        """Initialize multi-GPU setup"""
        self.model_id = model_id
        self.num_gpus = min(num_gpus, torch.cuda.device_count())

        print(f"🚀 Multi-GPU Setup:")
        print(f"   Available GPUs: {torch.cuda.device_count()}")
        print(f"   Using GPUs: {self.num_gpus}")

        for i in range(self.num_gpus):
            props = torch.cuda.get_device_properties(i)
            mem_gb = props.total_memory / 1024**3
            print(f"   GPU {i}: {props.name} ({mem_gb:.1f} GB)")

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

            prompts.append({
                "prompt": prompt,
                "negative_prompt": "cartoon, anime, drawing, sketch, low quality, blurry, distorted",
                "category": "ppe_complete"
            })

        # Violation scenarios (missing PPE)
        for i in range(15):
            violation = random.choice(violation_scenarios)
            env = random.choice(environments)
            light = random.choice(lighting)
            angle = random.choice(camera_angles)

            prompt = f"{violation} in {env}, {light}, {angle}, photorealistic, industrial scene"

            prompts.append({
                "prompt": prompt,
                "negative_prompt": "cartoon, anime, drawing, low quality",
                "category": "ppe_violation"
            })

        # Multiple workers
        for i in range(20):
            num_workers = random.choice(["three", "four", "five", "multiple"])
            ppe = random.choice(ppe_combinations)
            env = random.choice(environments)
            light = random.choice(lighting)
            angle = random.choice(camera_angles)

            prompt = f"{num_workers} industrial workers wearing {ppe} in {env}, {light}, {angle}, group of workers, photorealistic"

            prompts.append({
                "prompt": prompt,
                "negative_prompt": "cartoon, anime, low quality",
                "category": "multiple_workers"
            })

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

                prompts.append({
                    "prompt": prompt,
                    "negative_prompt": "cartoon, anime, low quality",
                    "category": category
                })

        return prompts

    def worker_process(self, gpu_id: int, prompt_queue: mp.Queue, result_queue: mp.Queue, total_prompts: int):
        """Worker process for each GPU"""

        # Set CUDA device for this process
        torch.cuda.set_device(gpu_id)
        device = f"cuda:{gpu_id}"

        print(f"🔧 GPU {gpu_id}: Initializing pipeline...")

        # Load pipeline on this GPU
        pipe = StableDiffusionPipeline.from_pretrained(
            self.model_id,
            torch_dtype=torch.float16,
            safety_checker=None,
        )

        pipe.scheduler = DPMSolverMultistepScheduler.from_config(
            pipe.scheduler.config
        )

        pipe = pipe.to(device)

        # Memory optimizations
        pipe.enable_attention_slicing()
        pipe.enable_vae_slicing()

        # Try to enable xformers if available
        try:
            pipe.enable_xformers_memory_efficient_attention()
            print(f"✅ GPU {gpu_id}: xformers enabled for memory efficiency")
        except:
            print(f"⚠️  GPU {gpu_id}: xformers not available, using standard attention")

        print(f"✅ GPU {gpu_id}: Pipeline ready!")

        generator = torch.Generator(device=device).manual_seed(SEED + gpu_id)
        processed = 0

        while True:
            try:
                # Get work from queue (non-blocking with timeout)
                try:
                    work_item = prompt_queue.get(timeout=1)
                except:
                    # Check if queue is empty and we're done
                    if prompt_queue.empty():
                        break
                    continue

                if work_item is None:  # Sentinel value to stop
                    break

                prompt_idx, prompt_data, images_to_generate = work_item

                # Generate images in smaller batches to avoid OOM
                images_generated = 0
                while images_generated < images_to_generate:
                    batch_size = min(IMAGES_PER_GPU_BATCH, images_to_generate - images_generated)

                    try:
                        # Generate batch
                        result = pipe(
                            prompt_data["prompt"],
                            negative_prompt=prompt_data["negative_prompt"],
                            num_inference_steps=30,
                            guidance_scale=7.5,
                            num_images_per_prompt=batch_size,
                            generator=generator,
                            height=1080,
                            width=1920,
                        )

                        images = result.images

                        # Send results back
                        for img in images:
                            result_queue.put({
                                "prompt_idx": prompt_idx,
                                "image": img,
                                "prompt_data": prompt_data,
                                "gpu_id": gpu_id
                            })

                        images_generated += len(images)
                        processed += len(images)

                        # Clear CUDA cache periodically
                        if processed % 10 == 0:
                            torch.cuda.empty_cache()

                    except RuntimeError as e:
                        if "out of memory" in str(e):
                            print(f"⚠️  GPU {gpu_id}: OOM, reducing batch size")
                            torch.cuda.empty_cache()
                            # Retry with smaller batch
                            continue
                        else:
                            print(f"❌ GPU {gpu_id}: Error - {e}")
                            break

                # Progress update
                if processed % 10 == 0:
                    print(f"📊 GPU {gpu_id}: Generated {processed} images")

            except Exception as e:
                print(f"❌ GPU {gpu_id}: Worker error - {e}")
                break

        print(f"✅ GPU {gpu_id}: Completed! Total images: {processed}")

    def generate_images_parallel(self, prompts: List[Dict], images_per_prompt: int = 100):
        """Generate images using multiple GPUs in parallel"""

        output_dir = OUTPUT_DIR / "images"
        output_dir.mkdir(parents=True, exist_ok=True)

        # Create queues for inter-process communication
        mp.set_start_method('spawn', force=True)
        prompt_queue = mp.Queue()
        result_queue = mp.Queue()

        # Distribute prompts across GPUs
        print(f"\n📋 Distributing {len(prompts)} prompts across {self.num_gpus} GPUs...")

        for prompt_idx, prompt_data in enumerate(prompts):
            # Each prompt generates multiple images, distribute evenly
            images_per_gpu = images_per_prompt // self.num_gpus
            remainder = images_per_prompt % self.num_gpus

            for gpu_id in range(self.num_gpus):
                images_to_generate = images_per_gpu + (1 if gpu_id < remainder else 0)
                if images_to_generate > 0:
                    prompt_queue.put((prompt_idx, prompt_data, images_to_generate))

        # Add sentinel values to stop workers
        for _ in range(self.num_gpus):
            prompt_queue.put(None)

        print(f"✅ Work queue created: {prompt_queue.qsize()} work items")

        # Start worker processes
        print(f"\n🚀 Starting {self.num_gpus} GPU workers...\n")
        workers = []
        for gpu_id in range(self.num_gpus):
            p = mp.Process(
                target=self.worker_process,
                args=(gpu_id, prompt_queue, result_queue, len(prompts))
            )
            p.start()
            workers.append(p)
            time.sleep(2)  # Stagger startup to avoid memory spikes

        # Collect results
        print("\n💾 Collecting and saving results...\n")
        metadata = []
        image_counter = 0
        total_expected = len(prompts) * images_per_prompt

        start_time = time.time()
        last_update = start_time

        while image_counter < total_expected:
            if not result_queue.empty():
                result = result_queue.get()

                # Save image
                filename = f"img_{image_counter:06d}.png"
                filepath = output_dir / filename
                result["image"].save(filepath)

                # Store metadata
                metadata.append({
                    "image_id": image_counter,
                    "file_name": filename,
                    "prompt": result["prompt_data"]["prompt"],
                    "category": result["prompt_data"]["category"],
                    "width": 1920,
                    "height": 1080,
                    "gpu_id": result["gpu_id"]
                })

                image_counter += 1

                # Progress update every 5 seconds
                current_time = time.time()
                if current_time - last_update >= 5:
                    elapsed = current_time - start_time
                    rate = image_counter / elapsed
                    eta = (total_expected - image_counter) / rate if rate > 0 else 0

                    print(f"📊 Progress: {image_counter}/{total_expected} ({100*image_counter/total_expected:.1f}%) "
                          f"| Rate: {rate:.1f} img/s | ETA: {eta/60:.1f} min")
                    last_update = current_time

            # Check if all workers are done
            all_done = all(not p.is_alive() for p in workers)
            if all_done and result_queue.empty():
                break

            time.sleep(0.1)

        # Wait for all workers to finish
        for p in workers:
            p.join()

        # Save metadata
        metadata_file = OUTPUT_DIR / "metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        elapsed = time.time() - start_time
        print(f"\n✅ Generation complete!")
        print(f"   Total images: {image_counter}")
        print(f"   Time elapsed: {elapsed/60:.1f} minutes")
        print(f"   Average rate: {image_counter/elapsed:.1f} images/second")
        print(f"   Output directory: {output_dir}")
        print(f"   Metadata: {metadata_file}")

        return metadata


def main():
    """Main execution"""
    print("=" * 80)
    print("Multi-GPU Synthetic PPE Data Generation with Stable Diffusion")
    print("=" * 80)

    # Check CUDA availability
    if not torch.cuda.is_available():
        print("❌ Error: CUDA not available. This script requires GPU.")
        return

    num_gpus = torch.cuda.device_count()
    print(f"\n🔍 Detected {num_gpus} GPU(s)")

    if num_gpus < 2:
        print("⚠️  Warning: Only 1 GPU detected. Consider using single-GPU version.")
        print("   Continuing with 1 GPU...")

    # Initialize generator
    generator = MultiGPUPPEGenerator(num_gpus=min(num_gpus, NUM_GPUS))

    # Generate prompts
    print("\n📝 Generating prompts...")
    prompts = generator.generate_prompts()
    print(f"✅ Created {len(prompts)} unique prompts")

    # Show sample prompts
    print("\n📋 Sample prompts:")
    for i, p in enumerate(prompts[:3]):
        print(f"   {i+1}. {p['prompt'][:80]}...")

    # Calculate totals
    total_images = len(prompts) * NUM_IMAGES_PER_PROMPT
    print(f"\n📊 Generation plan:")
    print(f"   Prompts: {len(prompts)}")
    print(f"   Images per prompt: {NUM_IMAGES_PER_PROMPT}")
    print(f"   Total images: {total_images}")
    print(f"   GPUs: {generator.num_gpus}")
    print(f"   Images per GPU: ~{total_images // generator.num_gpus}")

    # Estimate time
    estimated_time = total_images * 2 / generator.num_gpus / 60  # ~2 seconds per image per GPU
    print(f"   Estimated time: {estimated_time:.1f} minutes ({estimated_time/60:.1f} hours)")

    # Generate images
    print(f"\n🚀 Starting multi-GPU generation...\n")
    metadata = generator.generate_images_parallel(prompts, images_per_prompt=NUM_IMAGES_PER_PROMPT)

    # Summary
    print("\n" + "=" * 80)
    print("📊 Generation Summary:")
    print(f"   Prompts: {len(prompts)}")
    print(f"   Images per prompt: {NUM_IMAGES_PER_PROMPT}")
    print(f"   Total images generated: {len(metadata)}")
    print(f"   Output: {OUTPUT_DIR}")
    print(f"   GPUs used: {generator.num_gpus}")
    print("=" * 80)

    print("\n✅ Next steps:")
    print("  1. Review generated images for quality")
    print(f"     cd {OUTPUT_DIR / 'images'} && python -m http.server 8000")
    print("  2. Annotate images with PPE bounding boxes")
    print("     Use LabelImg, CVAT, or Roboflow")
    print("  3. Train YOLOv8 model on annotated data")
    print("     python scripts/train_ppe_detector.py")


if __name__ == "__main__":
    main()
