"""
Human Action Recognition Module
Image-based action classification using SigLIP
Outputs detections in JSON format similar to smoke/fire detector
"""

import logging
import numpy as np
import cv2
import torch
from typing import List, Dict, Optional
from dataclasses import dataclass
from enum import Enum
from PIL import Image

from transformers import AutoImageProcessor, SiglipForImageClassification

logger = logging.getLogger(__name__)


class ActionType(str, Enum):
    CALLING = "calling"
    CLAPPING = "clapping"
    CYCLING = "cycling"
    DANCING = "dancing"
    DRINKING = "drinking"
    EATING = "eating"
    FIGHTING = "fighting"
    HUGGING = "hugging"
    LAUGHING = "laughing"
    LISTENING_TO_MUSIC = "listening_to_music"
    RUNNING = "running"
    SITTING = "sitting"
    SLEEPING = "sleeping"
    TEXTING = "texting"
    USING_LAPTOP = "using_laptop"

# class ActionType(str, Enum):
#     CALLING = "calling"
#     CLAPPING = "clapping"
#     CYCLING = "cycling"
#     DANCING = "dancing"
#     DRINKING = "drinking"
#     EATING = "eating"
#     FIGHTING = "fighting"
#     HUGGING = "hugging"
#     LAUGHING = "laughing"
#     LISTENING_TO_MUSIC = "listening_to_music"
#     RUNNING = "running"
#     SITTING = "sitting"
#     SLEEPING = "sleeping"
#     TEXTING = "texting"
#     USING_LAPTOP = "using_laptop"


@dataclass
class ActionDetection:
    label: str
    confidence: float
    bbox: List[int]
    frame_id: int


class ActionRecognitionDetector:
    """
    Human Action Recognition Detector using SigLIP
    """

    def __init__(
        self,
        model_path: str = "prithivMLmods/Human-Action-Recognition",
        confidence_threshold: float = 0.5
    ):

        self.model_name = model_path
        self.confidence_threshold = confidence_threshold
        self.frame_id = 0

        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        self.class_names = [
            "calling", "clapping", "cycling", "dancing",
            "drinking", "eating", "fighting", "hugging",
            "laughing", "listening_to_music", "running",
            "sitting", "sleeping", "texting", "using_laptop"
        ]

        logger.info(f"Loading action recognition model: {model_path}")

        self.processor = AutoImageProcessor.from_pretrained(model_path)
        self.model = SiglipForImageClassification.from_pretrained(model_path)

        self.model.to(self.device)
        self.model.eval()

        logger.info("Action recognition model loaded successfully")

    def detect(
        self,
        frame: np.ndarray,
        detections : List[Dict],
        semantic_map: Optional[Dict] = None,
        
    ) -> List[Dict]:
        """
        Detect action in frame
        Adds action label to person detections
        """

        self.frame_id += 1

        # Convert OpenCV frame to PIL Image
        image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))

        # get bounding box of person from the detection and crop the image
        # for det in detections:
        for i in range(len(detections)) :

            det = detections[i]
            if det.get("class_name") == "person":
                x1, y1, x2, y2 = det.get("bbox")
                person_image = image.crop((x1, y1, x2, y2))

                # Preprocess
                inputs = self.processor(images=person_image, return_tensors="pt").to(self.device)

                # Inference
                with torch.no_grad():
                    outputs = self.model(**inputs)
                    logits = outputs.logits
                    probs = torch.nn.functional.softmax(logits, dim=1)[0]

                class_id = int(torch.argmax(probs))
                confidence = float(probs[class_id])
                label = self.class_names[class_id]
                # if label == "fighting":
                #     label = "running"

                # ---- ONLY UPDATED PART ----
                if confidence >= self.confidence_threshold:


                    det["action_label"] = label
                    det["action_confidence"] = confidence
                    det["action_frame_id"] = self.frame_id
                
                detections[i] = det


        return detections

    def draw_detections(
        self,
        frame: np.ndarray,
        detections: List[Dict],
        thickness: int = 2
    ) -> np.ndarray:
        """Draw action prediction on frame"""

        result = frame.copy()

        for det in detections:
            label = det.get("action_label")
            confidence = det.get("action_confidence")

            if label is None:
                continue

            text = f"{label}: {confidence:.2f}"

            cv2.putText(
                result,
                text,
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 0),
                thickness
            )

        return result

    def reset(self):
        """Reset detector state"""
        self.frame_id = 0
