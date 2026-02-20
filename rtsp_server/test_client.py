#!/usr/bin/env python3
"""
RTSP/HTTP Streaming Test Client
Tests end-to-end streaming from RTSP/HTTP servers

Usage:
    # Test HTTP stream
    python -m rtsp_server.test_client --url http://localhost:8080/stream
    
    # Test RTSP stream
    python -m rtsp_server.test_client --url rtsp://localhost:8554/test
    
    # Test with display
    python -m rtsp_server.test_client --url http://localhost:8080/stream --display
    
    # Test for specific duration
    python -m rtsp_server.test_client --url http://localhost:8080/stream --duration 30
"""

import argparse
import logging
import sys
import time
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Dict
from collections import deque

logger = logging.getLogger(__name__)


class StreamTestClient:
    """
    Test client for RTSP/HTTP video streams
    Connects to stream and validates functionality
    """
    
    def __init__(self, stream_url: str):
        """
        Initialize test client
        
        Args:
            stream_url: RTSP or HTTP stream URL
        """
        self.stream_url = stream_url
        self.cap: Optional[cv2.VideoCapture] = None
        self.frame_count = 0
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
        self.frame_times: deque = deque(maxlen=100)
        self.errors = []
        self.last_frame_time = None
        
    def connect(self, timeout: float = 10.0) -> bool:
        """
        Connect to stream
        
        Args:
            timeout: Connection timeout in seconds
            
        Returns:
            True if connected successfully
        """
        logger.info(f"Connecting to stream: {self.stream_url}")
        
        try:
            # Create VideoCapture with appropriate backend
            if self.stream_url.startswith('rtsp://'):
                self.cap = cv2.VideoCapture(self.stream_url, cv2.CAP_FFMPEG)
            else:
                self.cap = cv2.VideoCapture(self.stream_url)
            
            # Set buffer size to minimize latency
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            
            # Try to read first frame with timeout
            start = time.time()
            while time.time() - start < timeout:
                ret, frame = self.cap.read()
                if ret and frame is not None:
                    logger.info(f"✓ Connected successfully")
                    logger.info(f"  Frame shape: {frame.shape}")
                    logger.info(f"  Frame type: {frame.dtype}")
                    return True
                time.sleep(0.1)
            
            logger.error("✗ Connection timeout - could not read frames")
            return False
            
        except Exception as e:
            logger.error(f"✗ Connection failed: {e}")
            self.errors.append(f"Connection error: {e}")
            return False
    
    def get_frame(self) -> Optional[np.ndarray]:
        """
        Get next frame from stream
        
        Returns:
            Frame as numpy array or None if error
        """
        if not self.cap or not self.cap.isOpened():
            return None
        
        try:
            ret, frame = self.cap.read()
            if ret and frame is not None:
                return frame
            else:
                return None
        except Exception as e:
            logger.debug(f"Error reading frame: {e}")
            self.errors.append(f"Frame read error: {e}")
            return None
    
    def test_stream(self,
                   duration: Optional[float] = None,
                   max_frames: Optional[int] = None,
                   display: bool = False,
                   save_frames: bool = False,
                   output_dir: Optional[str] = None) -> Dict:
        """
        Test stream for specified duration or frames
        
        Args:
            duration: Test duration in seconds (None = test indefinitely)
            max_frames: Maximum frames to test (None = unlimited)
            display: Display frames in window
            save_frames: Save frames to disk
            output_dir: Directory to save frames
            
        Returns:
            Test results dictionary
        """
        if not self.cap or not self.cap.isOpened():
            return {'success': False, 'error': 'Not connected to stream'}
        
        self.start_time = time.time()
        self.frame_count = 0
        self.frame_times.clear()
        self.errors.clear()
        
        # Create output directory if needed
        if save_frames and output_dir:
            Path(output_dir).mkdir(parents=True, exist_ok=True)
        
        logger.info("Starting stream test...")
        logger.info(f"  Duration: {duration}s" if duration else "  Duration: unlimited")
        logger.info(f"  Max frames: {max_frames}" if max_frames else "  Max frames: unlimited")
        logger.info(f"  Display: {display}")
        logger.info(f"  Save frames: {save_frames}")
        
        last_stats_time = time.time()
        stats_interval = 5.0  # Print stats every 5 seconds
        
        try:
            while True:
                # Check duration limit
                if duration and (time.time() - self.start_time) >= duration:
                    break
                
                # Check frame limit
                if max_frames and self.frame_count >= max_frames:
                    break
                
                # Read frame
                frame_start = time.time()
                frame = self.get_frame()
                
                if frame is None:
                    logger.warning("Failed to read frame")
                    time.sleep(0.1)
                    continue
                
                # Calculate frame time
                frame_time = time.time() - frame_start
                self.frame_times.append(frame_time)
                self.frame_count += 1
                self.last_frame_time = time.time()
                
                # Save frame if requested
                if save_frames and output_dir:
                    frame_path = Path(output_dir) / f"frame_{self.frame_count:06d}.jpg"
                    cv2.imwrite(str(frame_path), frame)
                
                # Display frame if requested
                if display:
                    # Add overlay with stats
                    overlay = self._add_overlay(frame.copy())
                    cv2.imshow('Stream Test', overlay)
                    
                    # Check for quit key
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        logger.info("Quit requested by user")
                        break
                
                # Print periodic stats
                current_time = time.time()
                if current_time - last_stats_time >= stats_interval:
                    self._print_stats()
                    last_stats_time = current_time
                
                # Small delay to prevent CPU spinning
                time.sleep(0.001)
        
        except KeyboardInterrupt:
            logger.info("Test interrupted by user")
        finally:
            self.end_time = time.time()
            if display:
                cv2.destroyAllWindows()
        
        # Generate final report
        return self._generate_report()
    
    def _add_overlay(self, frame: np.ndarray) -> np.ndarray:
        """Add statistics overlay to frame"""
        elapsed = time.time() - self.start_time if self.start_time else 0
        fps = self.frame_count / elapsed if elapsed > 0 else 0
        
        # Create overlay text
        overlay_lines = [
            f"Frames: {self.frame_count}",
            f"FPS: {fps:.2f}",
            f"Time: {elapsed:.1f}s",
            f"Avg Frame Time: {np.mean(self.frame_times)*1000:.2f}ms" if self.frame_times else "N/A",
        ]
        
        # Draw overlay
        y_offset = 30
        for i, line in enumerate(overlay_lines):
            cv2.putText(frame, line, (10, y_offset + i * 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        
        return frame
    
    def _print_stats(self):
        """Print current statistics"""
        elapsed = time.time() - self.start_time if self.start_time else 0
        fps = self.frame_count / elapsed if elapsed > 0 else 0
        avg_frame_time = np.mean(self.frame_times) * 1000 if self.frame_times else 0
        
        logger.info(f"Stats: Frames={self.frame_count}, FPS={fps:.2f}, "
                   f"AvgFrameTime={avg_frame_time:.2f}ms, Errors={len(self.errors)}")
    
    def _generate_report(self) -> Dict:
        """Generate test report"""
        elapsed = self.end_time - self.start_time if self.end_time and self.start_time else 0
        fps = self.frame_count / elapsed if elapsed > 0 else 0
        
        # Calculate frame time statistics
        if self.frame_times:
            frame_times_ms = [t * 1000 for t in self.frame_times]
            avg_frame_time = np.mean(frame_times_ms)
            min_frame_time = np.min(frame_times_ms)
            max_frame_time = np.max(frame_times_ms)
            std_frame_time = np.std(frame_times_ms)
        else:
            avg_frame_time = min_frame_time = max_frame_time = std_frame_time = 0
        
        report = {
            'success': len(self.errors) == 0 and self.frame_count > 0,
            'stream_url': self.stream_url,
            'frames_received': self.frame_count,
            'duration_seconds': elapsed,
            'average_fps': fps,
            'frame_time_ms': {
                'average': avg_frame_time,
                'min': min_frame_time,
                'max': max_frame_time,
                'std': std_frame_time
            },
            'errors': self.errors,
            'error_count': len(self.errors)
        }
        
        return report
    
    def disconnect(self):
        """Disconnect from stream"""
        if self.cap:
            self.cap.release()
            self.cap = None
        logger.info("Disconnected from stream")
    
    def __enter__(self):
        """Context manager entry"""
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit"""
        self.disconnect()
        return False


def print_report(report: Dict):
    """Print formatted test report"""
    print("\n" + "="*60)
    print("STREAM TEST REPORT")
    print("="*60)
    print(f"Stream URL: {report['stream_url']}")
    print(f"Success: {'✓ YES' if report['success'] else '✗ NO'}")
    print(f"\nStatistics:")
    print(f"  Frames Received: {report['frames_received']}")
    print(f"  Duration: {report['duration_seconds']:.2f} seconds")
    print(f"  Average FPS: {report['average_fps']:.2f}")
    print(f"\nFrame Timing:")
    print(f"  Average: {report['frame_time_ms']['average']:.2f} ms")
    print(f"  Min: {report['frame_time_ms']['min']:.2f} ms")
    print(f"  Max: {report['frame_time_ms']['max']:.2f} ms")
    print(f"  Std Dev: {report['frame_time_ms']['std']:.2f} ms")
    print(f"\nErrors: {report['error_count']}")
    if report['errors']:
        for error in report['errors']:
            print(f"  - {error}")
    print("="*60)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='RTSP/HTTP Stream Test Client')
    parser.add_argument('--url', '-u', type=str, required=True,
                       help='Stream URL (rtsp:// or http://)')
    parser.add_argument('--duration', '-d', type=float, default=None,
                       help='Test duration in seconds (default: 10)')
    parser.add_argument('--frames', '-f', type=int, default=None,
                       help='Maximum frames to test')
    parser.add_argument('--display', action='store_true',
                       help='Display frames in window (press Q to quit)')
    parser.add_argument('--save-frames', action='store_true',
                       help='Save frames to disk')
    parser.add_argument('--output-dir', type=str, default='test_frames',
                       help='Directory to save frames (default: test_frames)')
    parser.add_argument('--timeout', type=float, default=10.0,
                       help='Connection timeout in seconds (default: 10)')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug logging')
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Validate URL
    if not (args.url.startswith('http://') or args.url.startswith('rtsp://')):
        logger.error("URL must start with http:// or rtsp://")
        sys.exit(1)
    
    # Default duration if not specified
    if args.duration is None and args.frames is None:
        args.duration = 10.0
    
    # Test stream
    with StreamTestClient(args.url) as client:
        # Connect
        if not client.connect(timeout=args.timeout):
            logger.error("Failed to connect to stream")
            sys.exit(1)
        
        # Run test
        report = client.test_stream(
            duration=args.duration,
            max_frames=args.frames,
            display=args.display,
            save_frames=args.save_frames,
            output_dir=args.output_dir
        )
        
        # Print report
        print_report(report)
        
        # Exit with error code if test failed
        sys.exit(0 if report['success'] else 1)


if __name__ == '__main__':
    main()

