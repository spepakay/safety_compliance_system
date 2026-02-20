import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'edge'))

# Removed pytest import
from tracking.bytetrack import MultiObjectTracker

class TestMultiCameraTracking(unittest.TestCase):
    def test_multi_camera_tracking_isolation(self):
        """
        Test that tracks across multiple cameras are isolated.
        A detection at (100,100) on camera A should not affect tracking on camera B.
        """
        tracker = MultiObjectTracker(tracker_type='bytetrack', max_age=30, min_hits=1)
        
        # Camera A detection frame 1
        det_a_1_box = [100.0, 100.0, 200.0, 200.0]
        det_a_1 = [{'bbox': det_a_1_box, 'confidence': 0.9, 'class_id': 0}]
        tracks_a_1 = tracker.update(det_a_1, camera_id='cam_a')
        
        # Check if tracked
        self.assertEqual(len(tracks_a_1), 1)
        track_id_a = tracks_a_1[0]['track_id']
        print(f"Cam A Track ID: {track_id_a}")
        
        # Camera B detection frame 1 (same location)
        det_b_1_box = [100.0, 100.0, 200.0, 200.0]
        det_b_1 = [{'bbox': det_b_1_box, 'confidence': 0.9, 'class_id': 0}]
        tracks_b_1 = tracker.update(det_b_1, camera_id='cam_b')
        
        self.assertEqual(len(tracks_b_1), 1)
        track_id_b = tracks_b_1[0]['track_id']
        print(f"Cam B Track ID: {track_id_b}")
        
        # Camera A detection frame 2 (moved slightly)
        det_a_2_box = [105.0, 105.0, 205.0, 205.0]
        det_a_2 = [{'bbox': det_a_2_box, 'confidence': 0.9, 'class_id': 0}]
        tracks_a_2 = tracker.update(det_a_2, camera_id='cam_a')
        self.assertEqual(len(tracks_a_2), 1)
        self.assertEqual(tracks_a_2[0]['track_id'], track_id_a)
        
        # Camera B detection frame 2 (moved differently)
        det_b_2_box = [90.0, 90.0, 190.0, 190.0]
        det_b_2 = [{'bbox': det_b_2_box, 'confidence': 0.9, 'class_id': 0}]
        tracks_b_2 = tracker.update(det_b_2, camera_id='cam_b')
        self.assertEqual(len(tracks_b_2), 1)
        self.assertEqual(tracks_b_2[0]['track_id'], track_id_b)
        
        # Verify history
        hist_a = tracker.get_track_history(track_id_a, camera_id='cam_a')
        hist_b = tracker.get_track_history(track_id_b, camera_id='cam_b')
        
        print(f"History A len: {len(hist_a)}")
        print(f"History B len: {len(hist_b)}")

        self.assertGreaterEqual(len(hist_a), 1)
        self.assertGreaterEqual(len(hist_b), 1)
        
        print("Multi-camera tracking isolation verified!")

if __name__ == "__main__":
    unittest.main()
