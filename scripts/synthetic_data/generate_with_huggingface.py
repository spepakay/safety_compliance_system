#!/usr/bin/env python3
"""
Generate Synthetic PPE Training Data using Hugging Face Inference API
Free tier available with rate limits
No credit management needed
"""
import os
import json
from pathlib import Path
from typing import List, Dict
import time
from datetime import datetime
import requests
from PIL import Image
from io import BytesIO

# Configuration
OUTPUT_DIR = Path("./datasets/synthetic_ppe_huggingface")
NUM_IMAGES_PER_PROMPT = 4
SEED = 42

# Hugging Face Model Options:
# - "stabilityai/stable-diffusion-xl-base-1.0" - SDXL, high quality
# - "black-forest-labs/FLUX.1-schnell" - Fast, good quality
# - "runwayml/stable-diffusion-v1-5" - Classic SD
# - "stabilityai/stable-diffusion-2-1" - SD 2.1

MODEL = "black-forest-labs/FLUX.1-schnell"  # Fast and free!


class HuggingFacePPEGenerator:
    """Generate synthetic PPE images using Hugging Face Inference API"""

    def __init__(self, api_token: str = None):
        """
        Initialize Hugging Face client

        Args:
            api_token: HF API token. If None, reads from HF_TOKEN or HUGGING_FACE_TOKEN env variable
        """
        self.api_token = api_token or os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_TOKEN")

        if not self.api_token:
            raise ValueError(
                "Hugging Face API token required. Set HF_TOKEN environment variable or pass api_token parameter.\n"
                "Get your token from: https://huggingface.co/settings/tokens\n"
                "Sign up is free with generous free tier!"
            )

        self.api_url = f"https://api-inference.huggingface.co/models/{MODEL}"
        self.headers = {"Authorization": f"Bearer {self.api_token}"}
        print("✅ Hugging Face client initialized")

    def generate_prompts(self) -> List[Dict[str, str]]:
        """Generate diverse prompts for PPE scenarios"""

        # Same prompts as other scripts
        ppe_scenarios = [
            # Generic PPE
            {
                "prompt": "Industrial worker wearing orange high-visibility safety vest, white hard hat, and safety glasses in chemical plant, viewed from overhead security camera at 3 meters height, lots of metal pipes and valves in background, dim lighting, photorealistic industrial photography",
                "category": "generic_ppe_vest_hardhat"
            },
            {
                "prompt": "Factory worker with yellow hard hat, transparent safety goggles, and work gloves operating machinery, ceiling-mounted camera view from 4 meters, manufacturing facility with assembly lines, fluorescent lighting, industrial safety scene",
                "category": "generic_ppe_hardhat_goggles"
            },
            {
                "prompt": "Construction worker wearing green coveralls, white safety helmet, and steel-toe boots in industrial warehouse, high angle camera at 5 meters, metal grating floor, storage racks in background, low ambient lighting, realistic industrial environment",
                "category": "generic_ppe_coveralls"
            },

            # PVC Chemical Suit
            {
                "prompt": "Worker in bright yellow PVC chemical protection suit with integrated hood and boots, wearing breathing apparatus BA set with face mask, viewed from overhead camera at 3 meters in chemical plant, surrounded by pipes and valves, low lighting conditions, photorealistic industrial safety",
                "category": "pvc_suit_ba_set"
            },
            {
                "prompt": "Hazmat technician wearing orange PVC chemical suit, hard hat, and full-face respirator mask in petrochemical facility, camera mounted at 4 meters height looking down, complex pipe network overhead, yellow safety lights, industrial realism",
                "category": "pvc_suit_respirator"
            },
            {
                "prompt": "Two workers in yellow PVC chemical suits with airline respiratory masks handling chemicals, overhead security camera view from 5 meters, chemical storage area with tanks, dim industrial lighting, photorealistic safety scene",
                "category": "pvc_suit_airline_mask_multiple"
            },

            # IFR Flame Retardant Suit
            {
                "prompt": "Welder wearing dark blue IFR flame retardant suit, welding helmet with face shield, and heat-resistant gloves in manufacturing plant, viewed from ceiling camera at 3.5 meters, welding equipment and metal structures, harsh shadows, industrial photography",
                "category": "ifr_suit_welding"
            },
            {
                "prompt": "Industrial worker in navy blue IFR suit with hard hat and safety goggles performing hot work, high angle camera at 4 meters, factory floor with machinery, orange safety lights, realistic industrial setting",
                "category": "ifr_suit_hot_work"
            },
            {
                "prompt": "Three workers in blue flame retardant IFR suits with hard hats in refinery, overhead camera perspective from 5 meters, industrial towers and piping in background, low-light conditions, photorealistic",
                "category": "ifr_suit_multiple_workers"
            },

            # Arc Flash Suit
            {
                "prompt": "Electrician wearing gray arc flash protective suit with integrated face shield and insulated gloves working on electrical panel, camera mounted at 3 meters above, electrical room with conduits and panels, fluorescent lighting, industrial safety photography",
                "category": "arc_suit_electrical_work"
            },
            {
                "prompt": "Worker in silver-gray arc flash suit rated 40 cal/cm2 with full face shield and safety boots, viewed from overhead camera at 4 meters, high-voltage equipment area, warning signs visible, dim lighting, photorealistic industrial scene",
                "category": "arc_suit_high_voltage"
            },
            {
                "prompt": "Electrical maintenance worker wearing blue-gray arc flash protective suit with hard hat, face shield, and insulated gloves, ceiling camera at 5 meters height, electrical substation with transformers, low ambient light, industrial realism",
                "category": "arc_suit_maintenance"
            },

            # Breathing Apparatus (BA Set)
            {
                "prompt": "Firefighter wearing BA set breathing apparatus with full face mask, hard hat, and high-vis vest in industrial facility, overhead camera view at 3 meters, emergency response scene with smoke or vapor, yellow emergency lights, photorealistic",
                "category": "ba_set_emergency"
            },
            {
                "prompt": "Worker with self-contained breathing apparatus SCBA, safety vest, and hard hat in confined space, camera at 4 meters height, industrial environment with limited ventilation, dim lighting, realistic safety equipment",
                "category": "ba_set_confined_space"
            },

            # Airline Mask
            {
                "prompt": "Painter wearing airline respiratory mask with yellow safety vest and coveralls, overhead camera at 3.5 meters, spray painting area in manufacturing plant, industrial ventilation visible, realistic industrial scene",
                "category": "airline_mask_painting"
            },
            {
                "prompt": "Worker with airline mask respiratory protection, hard hat, and chemical-resistant gloves in chemical processing area, high angle camera at 4 meters, pipes and equipment in background, low lighting, photorealistic",
                "category": "airline_mask_chemical"
            },

            # Multiple Workers Scenarios
            {
                "prompt": "Four industrial workers wearing various PPE (hard hats, safety vests, goggles, gloves) in chemical plant, overhead security camera at 5 meters height, workers at different distances from camera, surrounded by industrial piping and equipment, dim lighting, realistic industrial safety scene",
                "category": "multiple_workers_generic"
            },
            {
                "prompt": "Five factory workers in manufacturing facility, some wearing PVC suits, others in regular coveralls with hard hats and vests, ceiling-mounted camera view from 4 meters, assembly line and machinery visible, mixed lighting conditions, photorealistic industrial environment",
                "category": "multiple_workers_mixed_ppe"
            },
            {
                "prompt": "Three workers in bright orange high-vis vests, white hard hats, and safety glasses in warehouse, viewed from overhead camera at 3 meters, surrounded by storage racks and pallets, forklift in background, industrial lighting, realistic photography",
                "category": "multiple_workers_warehouse"
            },

            # PPE Violations (Missing Equipment)
            {
                "prompt": "Industrial worker WITHOUT hard hat wearing only safety vest and gloves in factory, overhead camera at 3 meters, machinery and equipment visible, worker's head clearly visible without helmet, safety violation scene, photorealistic industrial setting",
                "category": "violation_no_hardhat"
            },
            {
                "prompt": "Factory worker WITHOUT safety goggles performing maintenance work, wearing hard hat and vest, camera view from 4 meters above, industrial equipment in background, worker's eyes clearly visible, dim lighting, realistic safety violation",
                "category": "violation_no_goggles"
            },
            {
                "prompt": "Worker WITHOUT high-visibility vest in industrial area, wearing only hard hat and regular clothes, overhead camera at 3.5 meters, chemical plant with pipes and valves, low lighting, photorealistic safety violation scene",
                "category": "violation_no_vest"
            },

            # Low-Light and Challenging Conditions
            {
                "prompt": "Night shift workers in yellow PVC suits with BA sets in chemical plant, overhead camera at 4 meters, very low ambient lighting (50-100 lux), yellow safety lights only, heavy shadows, industrial night scene, photorealistic",
                "category": "low_light_chemical"
            },
            {
                "prompt": "Workers in dark blue IFR suits with hard hats in dimly lit refinery, ceiling camera at 5 meters, backlit by emergency lights, lots of shadows and silhouettes, metal structures and pipes creating complex shadows, realistic low-light industrial photography",
                "category": "low_light_refinery"
            },
            {
                "prompt": "Maintenance worker in arc flash suit partially occluded by industrial pipes and equipment, overhead camera at 3 meters, challenging visibility, cluttered environment with valves and conduits, dim fluorescent lighting, photorealistic occlusion scenario",
                "category": "occluded_worker"
            },

            # Close-up PPE Details
            {
                "prompt": "Close-up view of worker wearing yellow PVC chemical suit, focusing on suit details, hood, gloves, and BA set mask, viewed from slightly elevated angle at 2.5 meters, chemical plant background out of focus, detailed PPE photography, photorealistic",
                "category": "closeup_pvc_detail"
            },
            {
                "prompt": "Detailed view of electrician's arc flash suit face shield and insulated gloves, camera at 3 meters, electrical equipment in soft focus background, emphasis on PPE details and quality, industrial safety close-up, realistic photography",
                "category": "closeup_arc_detail"
            },
        ]

        return ppe_scenarios

    def generate_image(self, prompt: str) -> Dict:
        """
        Generate single image using Hugging Face Inference API

        Returns:
            Dictionary with image data or error
        """
        try:
            # Prepare payload
            payload = {
                "inputs": prompt,
                "parameters": {
                    "width": 1792 if "FLUX" in MODEL else 1024,
                    "height": 1024,
                    "num_inference_steps": 20,
                    "guidance_scale": 7.5,
                }
            }

            # Make request
            response = requests.post(
                self.api_url,
                headers=self.headers,
                json=payload,
                timeout=120  # Longer timeout for model loading
            )

            # Check for errors
            if response.status_code == 503:
                # Model is loading
                return {
                    "success": False,
                    "error": "Model is loading, please wait and retry",
                    "retry": True
                }
            elif response.status_code == 429:
                # Rate limited
                return {
                    "success": False,
                    "error": "Rate limited, waiting before retry",
                    "retry": True
                }
            elif response.status_code != 200:
                return {
                    "success": False,
                    "error": f"HTTP {response.status_code}: {response.text}",
                    "retry": False
                }

            # Success - response contains image bytes
            return {
                "image_data": response.content,
                "success": True
            }

        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "retry": False
            }

    def save_image(self, image_data: bytes, filepath: Path) -> bool:
        """Save image data to file"""
        try:
            img = Image.open(BytesIO(image_data))
            img.save(filepath)
            return True

        except Exception as e:
            print(f"❌ Error saving image: {e}")
            return False

    def generate_dataset(self, prompts: List[Dict], images_per_prompt: int = 4):
        """Generate complete dataset"""

        output_dir = OUTPUT_DIR / "images"
        output_dir.mkdir(parents=True, exist_ok=True)

        metadata = []
        image_counter = 0
        total_prompts = len(prompts)
        total_images_target = total_prompts * images_per_prompt

        print(f"\n💰 Cost: FREE (with rate limits)")
        print(f"   Model: {MODEL}")
        print(f"   Images to generate: {total_images_target}")
        print(f"   Free tier limits: ~100 requests/hour")
        print(f"   ⏱️  This will take approximately {total_images_target/100:.1f} hours due to rate limits")

        input("\nPress Enter to continue or Ctrl+C to cancel...")

        start_time = time.time()
        success_count = 0
        error_count = 0

        print(f"\n🚀 Starting generation of {total_images_target} images...\n")

        for prompt_idx, prompt_data in enumerate(prompts):
            print(f"\n{'='*80}")
            print(f"Prompt {prompt_idx + 1}/{total_prompts}")
            print(f"Category: {prompt_data['category']}")
            print(f"Prompt: {prompt_data['prompt'][:100]}...")
            print(f"{'='*80}\n")

            # Generate multiple images for this prompt
            for img_idx in range(images_per_prompt):
                max_retries = 5
                retry_count = 0
                success = False

                while retry_count < max_retries and not success:
                    try:
                        print(f"  Generating image {img_idx + 1}/{images_per_prompt}... (attempt {retry_count + 1})")

                        # Generate image
                        result = self.generate_image(prompt_data['prompt'])

                        if not result['success']:
                            print(f"  ⚠️  {result['error']}")
                            if result.get('retry', False):
                                retry_count += 1
                                wait_time = 30 * retry_count  # Exponential backoff
                                print(f"  ⏳ Waiting {wait_time}s before retry...")
                                time.sleep(wait_time)
                                continue
                            else:
                                error_count += 1
                                break

                        # Save image
                        filename = f"img_{image_counter:06d}.png"
                        filepath = output_dir / filename

                        if self.save_image(result['image_data'], filepath):
                            print(f"  ✅ Saved: {filename}")

                            # Store metadata
                            metadata.append({
                                "image_id": image_counter,
                                "file_name": filename,
                                "prompt": prompt_data['prompt'],
                                "category": prompt_data['category'],
                                "width": 1792 if "FLUX" in MODEL else 1024,
                                "height": 1024,
                                "model": MODEL,
                                "generated_at": datetime.now().isoformat()
                            })

                            image_counter += 1
                            success_count += 1
                            success = True
                        else:
                            print(f"  ❌ Failed to save image")
                            error_count += 1
                            break

                        # Rate limiting - be nice to free tier
                        time.sleep(5)  # 5 seconds between requests

                    except KeyboardInterrupt:
                        print("\n\n⚠️  Generation interrupted by user!")
                        break

                    except Exception as e:
                        print(f"  ❌ Error: {e}")
                        retry_count += 1
                        if retry_count < max_retries:
                            time.sleep(10)

                if not success and retry_count >= max_retries:
                    print(f"  ❌ Failed after {max_retries} attempts")
                    error_count += 1

            # Progress update
            elapsed = time.time() - start_time
            rate = success_count / elapsed if elapsed > 0 else 0
            eta = (total_images_target - success_count) / rate if rate > 0 else 0

            print(f"\n📊 Progress Summary:")
            print(f"   Generated: {success_count}/{total_images_target} ({100*success_count/total_images_target:.1f}%)")
            print(f"   Errors: {error_count}")
            print(f"   Rate: {rate*60:.1f} images/minute")
            print(f"   ETA: {eta/60:.1f} minutes ({eta/3600:.1f} hours)")

            # Save metadata periodically
            if (prompt_idx + 1) % 10 == 0:
                metadata_file = OUTPUT_DIR / "metadata.json"
                with open(metadata_file, "w") as f:
                    json.dump(metadata, f, indent=2)
                print(f"  💾 Metadata saved (checkpoint)")

        # Save final metadata
        metadata_file = OUTPUT_DIR / "metadata.json"
        with open(metadata_file, "w") as f:
            json.dump(metadata, f, indent=2)

        elapsed = time.time() - start_time

        print(f"\n{'='*80}")
        print("✅ Generation Complete!")
        print(f"{'='*80}")
        print(f"   Total images: {success_count}")
        print(f"   Errors: {error_count}")
        print(f"   Time elapsed: {elapsed/60:.1f} minutes ({elapsed/3600:.1f} hours)")
        print(f"   Output directory: {output_dir}")
        print(f"   Metadata: {metadata_file}")
        print(f"{'='*80}\n")

        return metadata


def main():
    """Main execution"""
    print("=" * 80)
    print("Synthetic PPE Data Generation with Hugging Face Inference API")
    print("=" * 80)

    # Check for API token
    api_token = os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_TOKEN")

    if not api_token:
        print("\n❌ Error: HF_TOKEN environment variable not set")
        print("\n📝 To set your API token:")
        print("   1. Sign up at: https://huggingface.co")
        print("   2. Get your token from: https://huggingface.co/settings/tokens")
        print("   3. Set environment variable:")
        print("      Linux/Mac: export HF_TOKEN='your-token-here'")
        print("      Windows: set HF_TOKEN=your-token-here")
        print("   4. Or add to your shell profile (~/.bashrc or ~/.zshrc):")
        print("      echo 'export HF_TOKEN=\"your-token-here\"' >> ~/.bashrc")
        return

    print(f"✅ API token found: {api_token[:8]}...{api_token[-4:]}")

    try:
        # Initialize generator
        generator = HuggingFacePPEGenerator()

        # Generate prompts
        print("\n📝 Generating prompts...")
        prompts = generator.generate_prompts()
        print(f"✅ Created {len(prompts)} unique prompts")

        # Show sample prompts
        print("\n📋 Sample prompts:")
        for i, p in enumerate(prompts[:3]):
            print(f"\n{i+1}. Category: {p['category']}")
            print(f"   Prompt: {p['prompt'][:120]}...")

        # Show plan
        total_images = len(prompts) * NUM_IMAGES_PER_PROMPT
        print(f"\n📊 Generation Plan:")
        print(f"   Total prompts: {len(prompts)}")
        print(f"   Images per prompt: {NUM_IMAGES_PER_PROMPT}")
        print(f"   Total images: {total_images}")
        print(f"   Model: {MODEL}")

        # Generate dataset
        metadata = generator.generate_dataset(prompts, images_per_prompt=NUM_IMAGES_PER_PROMPT)

        # Final summary
        print("\n✅ Next steps:")
        print(f"  1. Review images: cd {OUTPUT_DIR / 'images'} && python -m http.server 8000")
        print("  2. Annotate with LabelImg, CVAT, or Roboflow")
        print("  3. Train YOLOv8: python scripts/train_ppe_detector.py")

    except KeyboardInterrupt:
        print("\n\n⚠️  Generation cancelled by user")
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
