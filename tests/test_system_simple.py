import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'edge'))

from tracking.bytetrack import MultiObjectTracker

class TestSystemSimple(unittest.TestCase):
    def test_tracker_initialization(self):
        """Test tracker init"""
        tracker = MultiObjectTracker(tracker_type='bytetrack')
        self.assertIsNotNone(tracker)
    
    def test_track_update(self):
        """Test track updates"""
        tracker = MultiObjectTracker()
        detections = []
        # Test new API with camera_id
        tracks = tracker.update(detections, camera_id='cam_01')
        self.assertIsInstance(tracks, list)

if __name__ == "__main__":
    unittest.main()
