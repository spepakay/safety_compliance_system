"""
ByteTrack Multi-Object Tracker
High-performance tracker with two-tier matching for industrial safety applications
"""
import logging
import numpy as np
from typing import List, Dict, Optional, Tuple, Any
from enum import IntEnum
from dataclasses import dataclass, field
from collections import defaultdict

logger = logging.getLogger(__name__)


class TrackState(IntEnum):
    """Track states"""
    New = 0
    Tracked = 1
    Lost = 2
    Removed = 3


@dataclass
class STrack:
    """Single track representation"""
    track_id: int
    tlbr: np.ndarray  # [x1, y1, x2, y2]
    score: float
    class_id: int
    class_name: str = ''
    state: TrackState = TrackState.New
    is_activated: bool = False
    frame_id: int = 0
    start_frame: int = 0
    end_frame: int = 0
    history: List[np.ndarray] = field(default_factory=list)
    max_history: int = 30

    def update(self, det: np.ndarray, frame_id: int):
        """Update track with new detection"""
        self.tlbr = det[:4].copy()
        self.score = det[4]
        self.frame_id = frame_id
        self.end_frame = frame_id
        self.state = TrackState.Tracked
        self.is_activated = True

        # Update history
        self.history.append(self.tlbr.copy())
        if len(self.history) > self.max_history:
            self.history.pop(0)

    def mark_lost(self):
        """Mark track as lost"""
        self.state = TrackState.Lost

    def mark_removed(self):
        """Mark track as removed"""
        self.state = TrackState.Removed

    def predict(self) -> np.ndarray:
        """Predict next position (simple linear prediction)"""
        if len(self.history) < 2:
            return self.tlbr.copy()

        # Simple velocity estimation
        velocity = self.history[-1] - self.history[-2]
        predicted = self.tlbr + velocity
        return predicted

    @property
    def age(self) -> int:
        """Get track age in frames"""
        return self.end_frame - self.start_frame

    def get_center(self) -> Tuple[float, float]:
        """Get center point of track"""
        return ((self.tlbr[0] + self.tlbr[2]) / 2, (self.tlbr[1] + self.tlbr[3]) / 2)


class ByteTracker:
    """
    ByteTrack implementation for multi-object tracking
    Features two-tier matching for high and low confidence detections
    """

    def __init__(self,
                 track_thresh: float = 0.5,
                 track_buffer: int = 30,
                 match_thresh: float = 0.8,
                 low_thresh: float = 0.1,
                 frame_rate: int = 30):
        """
        Initialize ByteTracker

        Args:
            track_thresh: Threshold for high confidence detections
            track_buffer: Number of frames to keep lost tracks
            match_thresh: IoU threshold for matching
            low_thresh: Threshold for low confidence detections
            frame_rate: Frame rate of video
        """
        self.track_thresh = track_thresh
        self.track_buffer = track_buffer
        self.match_thresh = match_thresh
        self.low_thresh = low_thresh
        self.frame_rate = frame_rate

        self.tracked_stracks: List[STrack] = []
        self.lost_stracks: List[STrack] = []
        self.removed_stracks: List[STrack] = []

        self.frame_id = 0
        self.track_id_count = 0

        # Track history for each track ID
        self.track_histories: Dict[int, List[Dict]] = defaultdict(list)

    def update(self, detections: np.ndarray, class_names: Optional[Dict] = None) -> np.ndarray:
        """
        Update tracks with new detections

        Args:
            detections: Nx6 array [x1, y1, x2, y2, score, class_id]
            class_names: Optional mapping of class_id to class_name

        Returns:
            Tracked objects as Nx7 array [x1, y1, x2, y2, track_id, score, class_id]
        """
        self.frame_id += 1

        activated_stracks = []
        refind_stracks = []
        lost_stracks = []
        removed_stracks = []

        if len(detections) == 0:
            # No detections - mark all as lost
            for track in self.tracked_stracks:
                if track.state != TrackState.Lost:
                    track.mark_lost()
                    lost_stracks.append(track)

            self.tracked_stracks = [t for t in self.tracked_stracks if t.state == TrackState.Tracked]
            self.lost_stracks = self._filter_lost_tracks(self.lost_stracks + lost_stracks)

            return np.empty((0, 7))

        # Split detections by confidence
        high_dets_mask = detections[:, 4] >= self.track_thresh
        low_dets_mask = (detections[:, 4] >= self.low_thresh) & ~high_dets_mask

        high_dets = detections[high_dets_mask]
        low_dets = detections[low_dets_mask]

        # Separate unconfirmed and tracked tracks
        unconfirmed = []
        tracked_stracks = []
        for track in self.tracked_stracks:
            if not track.is_activated:
                unconfirmed.append(track)
            else:
                tracked_stracks.append(track)

        # First association: high confidence detections with tracked tracks
        strack_pool = tracked_stracks + self.lost_stracks

        if len(high_dets) > 0 and len(strack_pool) > 0:
            matches, u_track, u_detection = self._associate(
                strack_pool, high_dets, self.match_thresh
            )

            for itracked, idet in matches:
                track = strack_pool[itracked]
                det = high_dets[idet]
                if track.state == TrackState.Tracked:
                    track.update(det, self.frame_id)
                    activated_stracks.append(track)
                else:
                    # Re-found lost track
                    track.update(det, self.frame_id)
                    refind_stracks.append(track)

            # Update unmatched tracked tracks pool
            r_tracked_stracks = [strack_pool[i] for i in u_track if strack_pool[i].state == TrackState.Tracked]
        else:
            u_detection = np.arange(len(high_dets))
            r_tracked_stracks = tracked_stracks

        # Second association: low confidence detections with remaining tracked tracks
        if len(low_dets) > 0 and len(r_tracked_stracks) > 0:
            matches, u_track_2, _ = self._associate(
                r_tracked_stracks, low_dets, 0.5  # Lower IoU threshold
            )

            for itracked, idet in matches:
                track = r_tracked_stracks[itracked]
                det = low_dets[idet]
                track.update(det, self.frame_id)
                activated_stracks.append(track)

            for it in u_track_2:
                track = r_tracked_stracks[it]
                if track.state != TrackState.Lost:
                    track.mark_lost()
                    lost_stracks.append(track)
        else:
            for track in r_tracked_stracks:
                if track.state != TrackState.Lost:
                    track.mark_lost()
                    lost_stracks.append(track)

        # Handle unconfirmed tracks
        if len(high_dets) > 0:
            u_dets = high_dets[u_detection]
            if len(unconfirmed) > 0 and len(u_dets) > 0:
                matches, u_unconfirmed, u_det = self._associate(
                    unconfirmed, u_dets, 0.7
                )

                for itracked, idet in matches:
                    track = unconfirmed[itracked]
                    det = u_dets[idet]
                    track.update(det, self.frame_id)
                    activated_stracks.append(track)

                for it in u_unconfirmed:
                    track = unconfirmed[it]
                    track.mark_removed()
                    removed_stracks.append(track)
            else:
                u_det = np.arange(len(u_dets))

            # Create new tracks from unmatched high confidence detections
            for idet in u_det:
                det = u_dets[idet]
                if det[4] >= self.track_thresh:
                    track = self._create_track(det, class_names)
                    activated_stracks.append(track)

        # Update track lists
        self.tracked_stracks = [t for t in self.tracked_stracks if t.state == TrackState.Tracked]
        self.tracked_stracks = self._merge_tracks(self.tracked_stracks, activated_stracks)
        self.tracked_stracks = self._merge_tracks(self.tracked_stracks, refind_stracks)
        self.lost_stracks = self._filter_lost_tracks(
            [t for t in self.lost_stracks if t not in refind_stracks] + lost_stracks
        )
        self.removed_stracks.extend(removed_stracks)

        # Free track history for removed tracks and cap the removed list
        for track in removed_stracks:
            self.track_histories.pop(track.track_id, None)
        if len(self.removed_stracks) > 500:
            self.removed_stracks = self.removed_stracks[-250:]

        # Build output
        output_stracks = [track for track in self.tracked_stracks if track.is_activated]

        results = []
        for track in output_stracks:
            results.append(np.concatenate([
                track.tlbr,
                [track.track_id, track.score, track.class_id]
            ]))

            # Update track history
            self.track_histories[track.track_id].append({
                'frame_id': self.frame_id,
                'bbox': track.tlbr.tolist(),
                'score': track.score,
                'class_id': track.class_id
            })

        return np.array(results) if results else np.empty((0, 7))

    def _create_track(self, det: np.ndarray, class_names: Optional[Dict] = None) -> STrack:
        """Create a new track from detection"""
        track = STrack(
            track_id=self.track_id_count,
            tlbr=det[:4].copy(),
            score=det[4],
            class_id=int(det[5]) if len(det) > 5 else 0,
            class_name=class_names.get(int(det[5]), '') if class_names else '',
            frame_id=self.frame_id,
            start_frame=self.frame_id,
            end_frame=self.frame_id
        )
        track.is_activated = True
        track.state = TrackState.Tracked
        self.track_id_count += 1
        return track

    def _associate(self,
                  tracks: List[STrack],
                  detections: np.ndarray,
                  iou_thresh: float) -> Tuple[List[Tuple[int, int]], np.ndarray, np.ndarray]:
        """
        Associate tracks with detections using IoU

        Returns:
            matches: List of (track_idx, detection_idx) pairs
            unmatched_tracks: Indices of unmatched tracks
            unmatched_detections: Indices of unmatched detections
        """
        if len(tracks) == 0 or len(detections) == 0:
            return [], np.arange(len(tracks)), np.arange(len(detections))

        # Calculate IoU matrix
        track_boxes = np.array([t.tlbr for t in tracks])
        det_boxes = detections[:, :4]
        iou_matrix = self._iou_batch(track_boxes, det_boxes)

        # Hungarian matching
        try:
            from scipy.optimize import linear_sum_assignment
            row_indices, col_indices = linear_sum_assignment(-iou_matrix)
            matched_indices = np.stack([row_indices, col_indices], axis=1)
        except ImportError:
            # Fallback: greedy matching
            matched_indices = self._greedy_match(iou_matrix)

        # Filter matches by IoU threshold
        matches = []
        unmatched_tracks = set(range(len(tracks)))
        unmatched_detections = set(range(len(detections)))

        for m in matched_indices:
            if iou_matrix[m[0], m[1]] >= iou_thresh:
                matches.append((m[0], m[1]))
                unmatched_tracks.discard(m[0])
                unmatched_detections.discard(m[1])

        return matches, np.array(list(unmatched_tracks), dtype=np.int64), np.array(list(unmatched_detections), dtype=np.int64)

    def _greedy_match(self, iou_matrix: np.ndarray) -> np.ndarray:
        """Greedy matching fallback"""
        matched = []
        used_rows = set()
        used_cols = set()

        # Sort by IoU descending
        indices = np.unravel_index(np.argsort(-iou_matrix.ravel()), iou_matrix.shape)

        for row, col in zip(indices[0], indices[1]):
            if row not in used_rows and col not in used_cols:
                matched.append([row, col])
                used_rows.add(row)
                used_cols.add(col)

        return np.array(matched) if matched else np.empty((0, 2), dtype=int)

    def _iou_batch(self, bboxes1: np.ndarray, bboxes2: np.ndarray) -> np.ndarray:
        """Calculate IoU between two sets of bboxes"""
        area1 = (bboxes1[:, 2] - bboxes1[:, 0]) * (bboxes1[:, 3] - bboxes1[:, 1])
        area2 = (bboxes2[:, 2] - bboxes2[:, 0]) * (bboxes2[:, 3] - bboxes2[:, 1])

        lt = np.maximum(bboxes1[:, None, :2], bboxes2[:, :2])
        rb = np.minimum(bboxes1[:, None, 2:], bboxes2[:, 2:])

        wh = np.maximum(rb - lt, 0)
        inter = wh[:, :, 0] * wh[:, :, 1]

        union = area1[:, None] + area2 - inter

        return inter / np.maximum(union, 1e-6)

    def _filter_lost_tracks(self, tracks: List[STrack]) -> List[STrack]:
        """Remove tracks that have been lost too long"""
        return [t for t in tracks if self.frame_id - t.end_frame < self.track_buffer]

    def _merge_tracks(self, tracks_a: List[STrack], tracks_b: List[STrack]) -> List[STrack]:
        """Merge two track lists, avoiding duplicates"""
        ids_a = {t.track_id for t in tracks_a}
        merged = tracks_a.copy()
        for t in tracks_b:
            if t.track_id not in ids_a:
                merged.append(t)
        return merged

    def get_track_history(self, track_id: int, n_frames: int = 30) -> List[Dict]:
        """
        Get historical positions for a track

        Args:
            track_id: Track ID
            n_frames: Number of frames to retrieve

        Returns:
            List of historical positions
        """
        history = self.track_histories.get(track_id, [])
        return history[-n_frames:] if history else []

    def reset(self):
        """Reset tracker state"""
        self.tracked_stracks = []
        self.lost_stracks = []
        self.removed_stracks = []
        self.frame_id = 0
        self.track_id_count = 0
        self.track_histories.clear()


class MultiObjectTracker:
    """
    High-level multi-object tracker wrapper
    Supports ByteTrack and SORT algorithms
    """

    def __init__(self,
                 tracker_type: str = 'bytetrack',
                 max_age: int = 30,
                 min_hits: int = 3,
                 iou_threshold: float = 0.3):
        """
        Initialize tracker

        Args:
            tracker_type: Type of tracker ('bytetrack' or 'sort')
            max_age: Maximum frames to keep track without detection
            min_hits: Minimum hits before track is considered valid
            iou_threshold: IOU threshold for matching
        """
        self.tracker_type = tracker_type
        self.max_age = max_age
        self.min_hits = min_hits
        self.iou_threshold = iou_threshold

        # Dictionary to store trackers for each camera
        self.trackers: Dict[str, Any] = {}
        # Dictionary to store frame counts for each camera
        self.frame_counts: Dict[str, int] = defaultdict(int)

        logger.info(f"Initialized {tracker_type} multi-camera tracker manager")

    def _get_tracker(self, camera_id: str):
        """Get or create tracker for a specific camera"""
        if camera_id not in self.trackers:
            if self.tracker_type == 'bytetrack':
                self.trackers[camera_id] = ByteTracker(
                    track_thresh=0.5,
                    track_buffer=self.max_age,
                    match_thresh=self.iou_threshold
                )
            else:
                logger.warning(f"Unknown tracker type {self.tracker_type}, using ByteTrack")
                self.trackers[camera_id] = ByteTracker(
                    track_thresh=0.5,
                    track_buffer=self.max_age,
                    match_thresh=self.iou_threshold
                )
            logger.info(f"Created new tracker for camera {camera_id}")
        
        return self.trackers[camera_id]

    def update(self,
               detections: List[Dict],
               camera_id: str,
               frame: Optional[np.ndarray] = None) -> List[Dict]:
        """
        Update tracker with new detections for a specific camera

        Args:
            detections: List of detections from detector
            camera_id: Identifier for the camera source
            frame: Optional frame for appearance features

        Returns:
            List of tracked objects with IDs
        """
        self.frame_counts[camera_id] += 1
        tracker = self._get_tracker(camera_id)

        # Convert detections to array format
        dets = []
        for det in detections:

            bbox = det['bbox']
            dets.append([
                bbox[0], bbox[1], bbox[2], bbox[3],
                det['confidence'],
                det.get('class_id', 0)
            ])

        dets_array = np.array(dets) if dets else np.empty((0, 6))

        # Build class names mapping
        class_names = {}
        for det in detections:
            class_id = det.get('class_id', 0)
            class_names[class_id] = det.get('class_name', 'unknown')

        # Update tracker
        tracks = tracker.update(dets_array, class_names)

        # Convert back to dict format, preserving original detection data
        tracked_objects = []
        # Create a mapping from bbox to original detection for preserving extra data
        detection_map = {}
        for det in detections:
            bbox_key = tuple(det['bbox'])
            detection_map[bbox_key] = det
        
        for track in tracks:
            if len(track) >= 5:
                track_bbox = track[:4].tolist()
                # Find matching original detection to preserve extra fields (landmarks, pose, etc.)
                matched_det = None
                for bbox_key, det in detection_map.items():
                    # Check if bboxes are close enough (within 10 pixels)
                    if (abs(bbox_key[0] - track_bbox[0]) < 10 and
                        abs(bbox_key[1] - track_bbox[1]) < 10 and
                        abs(bbox_key[2] - track_bbox[2]) < 10 and
                        abs(bbox_key[3] - track_bbox[3]) < 10):
                        matched_det = det
                        break
                
                tracked_obj = {
                    'id': int(track[4]),
                    'track_id': int(track[4]),
                    'bbox': track_bbox,
                    'class_id': int(track[6]) if len(track) > 6 else 0,
                    'class_name': class_names.get(int(track[6]), 'unknown') if len(track) > 6 else 'unknown',
                    'confidence': float(track[5]) if len(track) > 5 else 1.0,
                    'age': self.frame_counts[camera_id],
                    'camera_id': camera_id
                }
                
                # Preserve hand-specific data if available
                if matched_det:
                    if 'landmark_coords' in matched_det:
                        tracked_obj['landmark_coords'] = matched_det['landmark_coords']
                    if 'landmarks' in matched_det:
                        tracked_obj['landmarks'] = matched_det['landmarks']
                    if 'pose' in matched_det:
                        tracked_obj['pose'] = matched_det['pose']
                    if 'handedness' in matched_det:
                        tracked_obj['handedness'] = matched_det['handedness']
                    if 'class' in matched_det:
                        tracked_obj['class'] = matched_det['class']
                
                tracked_objects.append(tracked_obj)

        return tracked_objects

    def get_track_history(self, track_id: int, camera_id: str, n_frames: int = 30) -> List[Dict]:
        """Get historical positions for a track"""
        tracker = self._get_tracker(camera_id)
        return tracker.get_track_history(track_id, n_frames)

    def reset(self, camera_id: Optional[str] = None):
        """Reset tracker state"""
        if camera_id:
            if camera_id in self.trackers:
                self.trackers[camera_id].reset()
                self.frame_counts[camera_id] = 0
        else:
            for tracker in self.trackers.values():
                tracker.reset()
            self.frame_counts.clear()
