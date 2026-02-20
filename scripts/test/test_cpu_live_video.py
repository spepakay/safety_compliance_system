#!/usr/bin/env python3
"""
CPU Live Video Test Script
Tests the safety compliance system in CPU mode with live video streaming via HTTP MJPEG.

Uses FFmpeg to convert video files to MJPEG format and serves via HTTP,
which is compatible with OpenCV's VideoCapture for streaming.

Usage:
    python scripts/test/test_cpu_live_video.py --video data/input_videos/1.mp4
    python scripts/test/test_cpu_live_video.py --video data/input_videos/1.mp4 --duration 60
    python scripts/test/test_cpu_live_video.py --video data/input_videos/1.mp4 --port 8080
"""

import argparse
import logging
import sys
import time
import json
import subprocess
import signal
import os
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional
import tempfile
import yaml
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler

# Add project root to path
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class CPULiveVideoTest:
    """
    Test the safety compliance system in CPU mode with live video from simple_stream_server.
    """

    def __init__(self, video_path: str, stream_port: int = 8080, test_duration: int = 60):
        """
        Initialize test.

        Args:
            video_path: Path to video file to stream
            stream_port: HTTP port for simple_stream_server
            test_duration: Test duration in seconds
        """
        self.video_path = Path(video_path)
        self.stream_port = stream_port
        self.test_duration = test_duration
        self.stream_url = f"http://localhost:{stream_port}/stream"
        
        # Server processes
        self.server_process: Optional[subprocess.Popen] = None
        self.http_server: Optional[HTTPServer] = None
        self.http_thread: Optional[threading.Thread] = None
        
        # Edge application
        self.edge_app = None
        
        # Test results
        self.results = {
            'start_time': None,
            'end_time': None,
            'duration': 0,
            'frames_processed': 0,
            'events_detected': 0,
            'average_fps': 0.0,
            'cpu_mode': True,
            'stream_url': self.stream_url,
            'video_file': str(self.video_path)
        }

        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

    def start_stream_server(self):
        """Start HTTP stream server using FFmpeg + HTTP server (MJPEG format for OpenCV)"""
        logger.info(f"Starting MJPEG HTTP stream server on port {self.stream_port}...")
        
        try:
            # Check if FFmpeg is available
            try:
                subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=2, check=True)
            except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.CalledProcessError):
                logger.error("FFmpeg not found. Please install FFmpeg: sudo apt-get install ffmpeg")
                raise RuntimeError("FFmpeg is required for streaming")
            
            # Store video_path in closure for handler access
            video_path_for_handler = self.video_path
            
            # Create MJPEG stream handler class
            class MJPEGStreamHandler(BaseHTTPRequestHandler):
                def do_GET(self):
                    if self.path == '/stream':
                        self.send_response(200)
                        self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=--jpgboundary')
                        self.send_header('Cache-Control', 'no-cache')
                        self.send_header('Connection', 'close')
                        self.end_headers()
                        
                        # Start FFmpeg to convert video to individual JPEG frames
                        # Using image2 format to get individual JPEG frames
                        ffmpeg_cmd = [
                            'ffmpeg',
                            '-re',
                            '-stream_loop', '-1',
                            '-i', str(video_path_for_handler),
                            '-vf', 'fps=15',  # Limit to 15 FPS
                            '-q:v', '5',  # Quality
                            '-f', 'image2pipe',  # Output as image stream
                            '-vcodec', 'mjpeg',  # MJPEG codec
                            '-'  # Output to stdout
                        ]
                        
                        try:
                            ffmpeg_process = subprocess.Popen(
                                ffmpeg_cmd,
                                stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,  # Suppress FFmpeg output
                                cwd=project_root
                            )
                            
                            # Stream MJPEG frames
                            try:
                                boundary = b'--jpgboundary\r\n'
                                content_type = b'Content-Type: image/jpeg\r\n\r\n'
                                
                                # Read JPEG frames from FFmpeg
                                # JPEG frames start with 0xFF 0xD8 and end with 0xFF 0xD9
                                buffer = b''
                                while True:
                                    chunk = ffmpeg_process.stdout.read(8192)
                                    if not chunk:
                                        break
                                    
                                    buffer += chunk
                                    
                                    # Find JPEG boundaries (0xFF 0xD8 ... 0xFF 0xD9)
                                    while True:
                                        start = buffer.find(b'\xff\xd8')
                                        if start == -1:
                                            # No JPEG start found, keep buffer
                                            if len(buffer) > 100000:  # Prevent memory issues
                                                buffer = buffer[-10000:]
                                            break
                                        
                                        # Find JPEG end
                                        end = buffer.find(b'\xff\xd9', start + 2)
                                        if end == -1:
                                            # End not found yet, need more data
                                            break
                                        
                                        # Extract complete JPEG frame
                                        jpeg_frame = buffer[start:end+2]
                                        buffer = buffer[end+2:]
                                        
                                        # Send frame with multipart boundary
                                        self.wfile.write(boundary)
                                        self.wfile.write(content_type)
                                        self.wfile.write(jpeg_frame)
                                        self.wfile.write(b'\r\n')
                                        self.wfile.flush()
                                        
                            except (BrokenPipeError, ConnectionResetError, OSError):
                                # Client disconnected
                                pass
                            finally:
                                ffmpeg_process.terminate()
                                try:
                                    ffmpeg_process.wait(timeout=2)
                                except subprocess.TimeoutExpired:
                                    ffmpeg_process.kill()
                                    
                        except Exception as e:
                            logger.error(f"Error streaming frame: {e}")
                    else:
                        self.send_response(404)
                        self.end_headers()
                
                def log_message(self, format, *args):
                    # Suppress default logging
                    pass
            
            # Create HTTP server
            self.http_server = HTTPServer(('0.0.0.0', self.stream_port), MJPEGStreamHandler)
            
            # Start server in thread
            self.http_thread = threading.Thread(
                target=self.http_server.serve_forever,
                daemon=True
            )
            self.http_thread.start()
            
            # Wait a bit for server to start
            time.sleep(2)
            
            logger.info(f"✓ MJPEG HTTP stream server started: {self.stream_url}")
            logger.info(f"  Format: MJPEG (OpenCV-compatible)")
            return True
            
        except RuntimeError:
            raise
        except Exception as e:
            logger.error(f"Error starting stream server: {e}")
            return False

    def stop_stream_server(self):
        """Stop the stream server"""
        if self.http_server:
            logger.info("Stopping HTTP stream server...")
            try:
                self.http_server.shutdown()
                self.http_server.server_close()
            except Exception as e:
                logger.warning(f"Error stopping HTTP server: {e}")
            self.http_server = None
        
        if self.http_thread:
            self.http_thread.join(timeout=2)
            self.http_thread = None
        
        if self.server_process:
            logger.info("Stopping FFmpeg process...")
            try:
                self.server_process.terminate()
                self.server_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.server_process.kill()
            except Exception as e:
                logger.warning(f"Error stopping FFmpeg: {e}")
            self.server_process = None
        
        logger.info("✓ Stream server stopped")

    def create_test_config(self) -> Path:
        """Create temporary test configuration for CPU mode"""
        logger.info("Creating CPU test configuration...")
        
        # Create temp config file
        config_file = tempfile.NamedTemporaryFile(
            mode='w',
            suffix='.yaml',
            delete=False
        )
        config_path = Path(config_file.name)
        
        # Base config for CPU testing
        config = {
            'device': {
                'device_id': 'cpu_test_device',
                'name': 'CPU Test Device',
                'site_id': 'test_site',
                'backend_url': 'disabled',  # Disable backend uploads for testing
                'disable_backend_upload': True  # Use dummy upload handler
            },
            'max_cameras': 1,
            'target_fps': 15,
            'frame_buffer_seconds': 30,
            'pixels_per_meter': 50,
            'enable_video_clips': False,  # Disable for testing
            'pre_event_seconds': 5,
            'post_event_seconds': 5,
            'clip_output_dir': '/tmp/test_event_clips',
            'queue_db_path': '/tmp/test_event_queue.db',
            'max_queue_size': 1000,
            'tracker_max_age': 30,
            'tracker_min_hits': 3,
            'detection': {
                'device': 'cpu',  # Force CPU mode
                'confidence_threshold': 0.5,
                'object_model': 'models/checkpoints/yolov8n.pt',
                'ppe_model': 'models/checkpoints/ppe_detector.pt',
                'smoke_fire_model': 'models/checkpoints/smoke_fire_detector.pt',
                'enable_ppe': True,
                'enable_vehicle': True,
                'enable_smoke_fire': True,
                'vehicle_classes': ['forklift', 'truck'],
                'default_ppe_required': ['hardhat', 'vest'],
                'temporal_window': 10
            },
            'cameras': [
                {
                    'camera_id': 'test_camera_1',
                    'rtsp_url': self.stream_url,  # HTTP stream from simple_stream_server
                    'name': 'CPU Test Camera',
                    'location': 'Test Environment',
                    'enabled': True,
                    'target_fps': 15,
                    'ppe_required': ['hardhat', 'vest'],
                    'zones': []
                }
            ],
            'rules': {
                'zones': [],
                'rules': [
                    {
                        'id': 'test_ppe_hardhat',
                        'name': 'Hardhat Required',
                        'conditions': [
                            {
                                'type': 'ppe_missing',
                                'parameters': {
                                    'items': ['hardhat']
                                }
                            }
                        ],
                        'severity': 'high',
                        'cooldown_seconds': 300,
                        'enabled': True
                    }
                ]
            },
            'fps_tracking': {
                'window_size': 30,
                'report_interval_seconds': 5.0
            }
        }
        
        yaml.dump(config, config_file, default_flow_style=False)
        config_file.close()
        
        logger.info(f"✓ Test configuration created: {config_path}")
        return config_path

    def run_test(self):
        """Run the CPU live video test"""
        logger.info("="*60)
        logger.info("CPU Live Video Test")
        logger.info("="*60)
        logger.info(f"Video: {self.video_path}")
        logger.info(f"Stream URL: {self.stream_url}")
        logger.info(f"Test Duration: {self.test_duration}s")
        logger.info(f"Device Mode: CPU")
        logger.info("="*60)
        
        config_path = None
        try:
            # Start stream server
            if not self.start_stream_server():
                raise RuntimeError("Failed to start stream server")
            
            # Create test config
            config_path = self.create_test_config()
            
            # Import and initialize edge application
            from edge.app.main import SafetyComplianceEdge
            
            logger.info("Initializing edge application in CPU mode...")
            self.edge_app = SafetyComplianceEdge(str(config_path))
            self.edge_app.initialize()
            
            logger.info("Starting edge application...")
            self.edge_app.start()
            
            # Run test for specified duration
            logger.info(f"Running test for {self.test_duration} seconds...")
            self.results['start_time'] = time.time()
            start_time = time.time()
            
            while (time.time() - start_time) < self.test_duration:
                time.sleep(5)
                stats = self.edge_app.get_stats()
                elapsed = time.time() - start_time
                
                logger.info(
                    f"[{elapsed:.1f}s] Frames: {stats.get('total_frames', 0)}, "
                    f"FPS: {stats.get('fps', 0):.2f}, "
                    f"Pending Events: {stats.get('events_pending', 0)}"
                )
                
                # Update results
                self.results['frames_processed'] = stats.get('total_frames', 0)
                self.results['average_fps'] = stats.get('fps', 0.0)
                if 'performance' in stats:
                    perf = stats['performance']
                    if 'overall' in perf:
                        self.results['average_fps'] = perf['overall'].get('fps', 0.0)
            
            self.results['end_time'] = time.time()
            self.results['duration'] = self.results['end_time'] - self.results['start_time']
            
            # Get final stats
            final_stats = self.edge_app.get_stats()
            self.results['frames_processed'] = final_stats.get('total_frames', 0)
            self.results['average_fps'] = final_stats.get('fps', 0.0)
            
            # Estimate events (would need to track this properly)
            self.results['events_detected'] = final_stats.get('events_pending', 0)
            
            logger.info("Test completed successfully")
            
        except KeyboardInterrupt:
            logger.info("Test interrupted by user")
        except Exception as e:
            logger.error(f"Test failed: {e}", exc_info=True)
            raise
        finally:
            # Cleanup
            if self.edge_app:
                logger.info("Stopping edge application...")
                self.edge_app.stop()
            
            self.stop_stream_server()
            
            if config_path:
                try:
                    os.unlink(config_path)
                except Exception:
                    pass

    def print_results(self):
        """Print test results"""
        print("\n" + "="*60)
        print("CPU LIVE VIDEO TEST RESULTS")
        print("="*60)
        print(f"Video File: {self.results['video_file']}")
        print(f"Stream URL: {self.results['stream_url']}")
        print(f"Device Mode: {'CPU' if self.results['cpu_mode'] else 'CUDA'}")
        print(f"Test Duration: {self.results['duration']:.2f} seconds")
        print(f"Frames Processed: {self.results['frames_processed']}")
        print(f"Average FPS: {self.results['average_fps']:.2f}")
        print(f"Events Detected: {self.results['events_detected']}")
        print("="*60)
        
        # Performance assessment
        if self.results['average_fps'] > 10:
            print("✓ Performance: GOOD (FPS > 10)")
        elif self.results['average_fps'] > 5:
            print("⚠ Performance: ACCEPTABLE (FPS 5-10)")
        else:
            print("✗ Performance: POOR (FPS < 5)")
        
        print("="*60)

    def save_results(self, output_file: Optional[str] = None):
        """Save test results to JSON file"""
        if output_file is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = f"cpu_live_video_test_{timestamp}.json"
        
        output_path = Path(output_file)
        with open(output_path, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        logger.info(f"Results saved to: {output_path}")


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description='Test CPU version with live video from simple_stream_server'
    )
    parser.add_argument(
        '--video', '-v',
        type=str,
        required=True,
        help='Video file to stream'
    )
    parser.add_argument(
        '--port', '-p',
        type=int,
        default=8080,
        help='HTTP port for stream server (default: 8080)'
    )
    parser.add_argument(
        '--duration', '-d',
        type=int,
        default=60,
        help='Test duration in seconds (default: 60)'
    )
    parser.add_argument(
        '--output', '-o',
        type=str,
        help='Output JSON file for results'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    
    args = parser.parse_args()
    
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Run test
    test = CPULiveVideoTest(
        video_path=args.video,
        stream_port=args.port,
        test_duration=args.duration
    )
    
    try:
        test.run_test()
        test.print_results()
        test.save_results(args.output)
    except Exception as e:
        logger.error(f"Test failed: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()

