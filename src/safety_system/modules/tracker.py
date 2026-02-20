"""
Multi-Object Tracking Module
Supports ByteTrack, DeepSORT, and other modern trackers
"""
import logging
import numpy as np
from typing import List, Dict, Optional
import cv2

logger = logging.getLogger(__name__)


class MultiObjectTracker:
    """
    Multi-object tracker for maintaining object identities across frames
    """
    
    def __init__(self,
                 tracker_type: str = 'bytetrack',
                 max_age: int = 30,
                 min_hits: int = 3,
                 iou_threshold: float = 0.3):
        """
        Initialize tracker
        
        Args:
            tracker_type: Type of tracker ('bytetrack', 'deepsort', 'sort')
            max_age: Maximum frames to keep track without detection
            min_hits: Minimum hits before track is considered valid
            iou_threshold: IOU threshold for matching
        """
        self.tracker_type = tracker_type
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold
        
        self.tracks = []
        self.next_id = 0
        self.frame_count = 0
        
        logger.info(f"Initialized {tracker_type} tracker")
        
        # Initialize specific tracker
        self.tracker_impl = self._initialize_tracker()
    
    def _initialize_tracker(self):
        """Initialize specific tracker implementation"""
        if self.tracker_type == 'bytetrack':
            return ByteTracker(
                track_thresh=0.5,
                track_buffer=self.max_age,
                match_thresh=self.iou_threshold
            )
        elif self.tracker_type == 'sort':
            return SORTTracker(
                max_age=self.max_age,
                min_hits=self.min_hits,
                iou_threshold=self.iou_threshold
            )
        else:
            logger.warning(f"Unknown tracker type {self.tracker_type}, using SORT")
            return SORTTracker(
                max_age=self.max_age,
                min_hits=self.min_hits,
                iou_threshold=self.iou_threshold
            )
    
    def update(self, 
               detections: List[Dict], 
               frame: Optional[np.ndarray] = None) -> List[Dict]:
        """
        Update tracker with new detections
        
        Args:
            detections: List of detections from detector
            frame: Optional frame for appearance features
            
        Returns:
            List of tracked objects with IDs
        """
        self.frame_count += 1
        
        # Convert detections to tracker format
        dets = []
        for det in detections:
            bbox = det['bbox']
            dets.append([
                bbox[0], bbox[1], bbox[2], bbox[3],
                det['confidence'],
                det['class_id']
            ])
        
        dets = np.array(dets) if dets else np.empty((0, 6))
        
        # Update tracker
        tracks = self.tracker_impl.update(dets)
        
        # Convert back to dict format
        tracked_objects = []
        for track in tracks:
            if len(track) >= 5:
                tracked_objects.append({
                    'id': int(track[4]),
                    'bbox': track[:4].tolist(),
                    'class': detections[0]['class_name'] if detections else 'unknown',
                    'confidence': track[5] if len(track) > 5 else 1.0,
                    'age': self.frame_count
                })
        
        return tracked_objects
    
    def get_track_history(self, track_id: int, n_frames: int = 30) -> List[Dict]:
        """
        Get historical positions for a track
        
        Args:
            track_id: Track ID
            n_frames: Number of frames to retrieve
            
        Returns:
            List of historical positions
        """
        # This would be implemented with a track history buffer
        return []


class ByteTracker:
    """
    ByteTrack implementation
    High-performance multi-object tracker
    """
    
    def __init__(self,
                 track_thresh: float = 0.5,
                 track_buffer: int = 30,
                 match_thresh: float = 0.8,
                 frame_rate: int = 30):
        """Initialize ByteTracker"""
        self.track_thresh = track_thresh
        self.track_buffer = track_buffer
        self.match_thresh = match_thresh
        self.frame_rate = frame_rate
        
        self.tracked_stracks = []
        self.lost_stracks = []
        self.removed_stracks = []
        
        self.frame_id = 0
        self.track_id_count = 0
    
    def update(self, detections: np.ndarray) -> np.ndarray:
        """
        Update tracks with new detections
        
        Args:
            detections: Nx6 array [x1, y1, x2, y2, score, class]
            
        Returns:
            Tracked objects as Nx7 array [x1, y1, x2, y2, track_id, score, class]
        """
        self.frame_id += 1
        
        activated_starcks = []
        refind_stracks = []
        lost_stracks = []
        removed_stracks = []
        
        if len(detections) > 0:
            # Split detections by score
            high_dets = detections[detections[:, 4] >= self.track_thresh]
            low_dets = detections[detections[:, 4] < self.track_thresh]
            
            # First association with high score detections
            unconfirmed = []
            tracked_stracks = []
            for track in self.tracked_stracks:
                if not track.is_activated:
                    unconfirmed.append(track)
                else:
                    tracked_stracks.append(track)
            
            # Associate high confidence detections
            if len(high_dets) > 0:
                matches, u_track, u_detection = self._match(
                    tracked_stracks, high_dets
                )
                
                for itracked, idet in matches:
                    track = tracked_stracks[itracked]
                    det = high_dets[idet]
                    track.update(det, self.frame_id)
                    activated_starcks.append(track)
                
                # New tracks from unmatched high detections
                for idet in u_detection:
                    det = high_dets[idet]
                    track = STrack(det, self.frame_id)
                    track.track_id = self.track_id_count
                    self.track_id_count += 1
                    activated_starcks.append(track)
                
                # Lost tracks
                for it in u_track:
                    track = tracked_stracks[it]
                    track.mark_lost()
                    lost_stracks.append(track)
        
        # Update state
        self.tracked_stracks = [t for t in self.tracked_stracks if t.state == TrackState.Tracked]
        self.tracked_stracks.extend(activated_starcks)
        self.lost_stracks = [t for t in self.lost_stracks if self.frame_id - t.end_frame < self.track_buffer]
        
        # Output
        output_stracks = [track for track in self.tracked_stracks if track.is_activated]
        
        # Convert to output format
        results = []
        for track in output_stracks:
            results.append(np.concatenate([
                track.tlbr,
                [track.track_id, track.score, track.class_id]
            ]))
        
        return np.array(results) if results else np.empty((0, 7))
    
    def _match(self, tracks, detections):
        """Match tracks to detections using IoU"""
        if len(tracks) == 0 or len(detections) == 0:
            return np.empty((0, 2), dtype=int), \
                   np.arange(len(tracks)), \
                   np.arange(len(detections))
        
        # Calculate IoU matrix
        iou_matrix = self._iou_batch(
            [t.tlbr for t in tracks],
            detections[:, :4]
        )
        
        # Hungarian matching
        from scipy.optimize import linear_sum_assignment
        matched_indices = linear_sum_assignment(-iou_matrix)
        matched_indices = np.asarray(matched_indices).T
        
        # Filter matches by threshold
        matches = []
        unmatched_tracks = []
        unmatched_detections = []
        
        for m in matched_indices:
            if iou_matrix[m[0], m[1]] < self.match_thresh:
                unmatched_tracks.append(m[0])
                unmatched_detections.append(m[1])
            else:
                matches.append(m)
        
        # Find completely unmatched
        matched_track_ids = [m[0] for m in matches]
        matched_det_ids = [m[1] for m in matches]
        
        for i in range(len(tracks)):
            if i not in matched_track_ids:
                unmatched_tracks.append(i)
        
        for i in range(len(detections)):
            if i not in matched_det_ids:
                unmatched_detections.append(i)
        
        return np.array(matches), \
               np.array(unmatched_tracks), \
               np.array(unmatched_detections)
    
    def _iou_batch(self, bboxes1, bboxes2):
        """Calculate IoU between two sets of bboxes"""
        bboxes1 = np.array(bboxes1)
        bboxes2 = np.array(bboxes2)
        
        area1 = (bboxes1[:, 2] - bboxes1[:, 0]) * (bboxes1[:, 3] - bboxes1[:, 1])
        area2 = (bboxes2[:, 2] - bboxes2[:, 0]) * (bboxes2[:, 3] - bboxes2[:, 1])
        
        lt = np.maximum(bboxes1[:, None, :2], bboxes2[:, :2])
        rb = np.minimum(bboxes1[:, None, 2:], bboxes2[:, 2:])
        
        wh = np.maximum(rb - lt, 0)
        inter = wh[:, :, 0] * wh[:, :, 1]
        
        union = area1[:, None] + area2 - inter
        
        return inter / np.maximum(union, 1e-6)


class SORTTracker:
    """
    Simple Online and Realtime Tracking (SORT)
    """
    
    def __init__(self,
                 max_age: int = 30,
                 min_hits: int = 3,
                 iou_threshold: float = 0.3):
        """Initialize SORT tracker"""
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold
        
        self.trackers = []
        self.frame_count = 0
        self.track_id_count = 0
    
    def update(self, detections: np.ndarray) -> np.ndarray:
        """Update SORT with detections"""
        self.frame_count += 1
        
        # Simplified SORT implementation
        # In production, use full Kalman filter
        
        results = []
        for i, det in enumerate(detections):
            track_id = self.track_id_count
            self.track_id_count += 1
            
            results.append(np.concatenate([
                det[:4],  # bbox
                [track_id, det[4], det[5]]  # id, score, class
            ]))
        
        return np.array(results) if results else np.empty((0, 7))


class TrackState:
    """Track states"""
    New = 0
    Tracked = 1
    Lost = 2
    Removed = 3


class STrack:
    """Single track"""
    
    def __init__(self, det, frame_id):
        """Initialize track"""
        self.tlbr = det[:4]
        self.score = det[4]
        self.class_id = int(det[5]) if len(det) > 5 else 0
        
        self.track_id = -1
        self.state = TrackState.New
        self.is_activated = False
        
        self.frame_id = frame_id
        self.start_frame = frame_id
        self.end_frame = frame_id
    
    def update(self, det, frame_id):
        """Update track"""
        self.tlbr = det[:4]
        self.score = det[4]
        self.frame_id = frame_id
        self.end_frame = frame_id
        
        self.state = TrackState.Tracked
        self.is_activated = True
    
    def mark_lost(self):
        """Mark track as lost"""
        self.state = TrackState.Lost
    
    def mark_removed(self):
        """Mark track as removed"""
        self.state = TrackState.Removed
