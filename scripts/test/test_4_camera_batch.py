#!/usr/bin/env python3
"""
4-Camera Batch Processing Test
Tests multi-stream batch processing with 4 simulated camera streams
using videos from data/input_videos/1.mp4 to 4.mp4

Each video is streamed as an RTSP-like stream (using HTTP MJPEG for compatibility)
and processed by the edge application with batch processing enabled.

Usage:
    python scripts/test/test_4_camera_batch.py
    python scripts/test/test_4_camera_batch.py --duration 120
    python scripts/test/test_4_camera_batch.py --use-rtsp  # Requires MediaMTX
"""

import argparse
import logging
import sys
import time
import json
import subprocess
import signal
import os
import tempfile
from pathlib import Path
from datetime import datetime
from typing import Dict, Optional, List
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


class MJPEGStreamServer:
    """HTTP MJPEG stream server for a single camera (RTSP-compatible via HTTP)"""
    
    def __init__(self, camera_id: str, video_path: Path, port: int):
        self.camera_id = camera_id
        self.video_path = video_path
        self.port = port
        self.stream_url = f"http://localhost:{port}/stream"
        self.http_server: Optional[HTTPServer] = None
        self.http_thread: Optional[threading.Thread] = None
        
    def start(self):
        """Start MJPEG HTTP stream server"""
        logger.info(f"Starting stream server for {self.camera_id} on port {self.port}...")
        
        video_path_for_handler = self.video_path
        
        class MJPEGStreamHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == '/stream':
                    self.send_response(200)
                    self.send_header('Content-Type', 'multipart/x-mixed-replace; boundary=--jpgboundary')
                    self.send_header('Cache-Control', 'no-cache')
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    
                    ffmpeg_cmd = [
                        'ffmpeg',
                        '-re',
                        '-stream_loop', '-1',
                        '-i', str(video_path_for_handler),
                        '-vf', 'fps=15',
                        '-q:v', '5',
                        '-f', 'image2pipe',
                        '-vcodec', 'mjpeg',
                        '-'
                    ]
                    
                    try:
                        ffmpeg_process = subprocess.Popen(
                            ffmpeg_cmd,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,
                            cwd=project_root
                        )
                        
                        try:
                            boundary = b'--jpgboundary\r\n'
                            content_type = b'Content-Type: image/jpeg\r\n\r\n'
                            
                            buffer = b''
                            while True:
                                chunk = ffmpeg_process.stdout.read(8192)
                                if not chunk:
                                    break
                                
                                buffer += chunk
                                
                                while True:
                                    start = buffer.find(b'\xff\xd8')
                                    if start == -1:
                                        if len(buffer) > 100000:
                                            buffer = buffer[-10000:]
                                        break
                                    
                                    end = buffer.find(b'\xff\xd9', start + 2)
                                    if end == -1:
                                        break
                                    
                                    jpeg_frame = buffer[start:end+2]
                                    buffer = buffer[end+2:]
                                    
                                    self.wfile.write(boundary)
                                    self.wfile.write(content_type)
                                    self.wfile.write(jpeg_frame)
                                    self.wfile.write(b'\r\n')
                                    self.wfile.flush()
                                    
                        except (BrokenPipeError, ConnectionResetError, OSError):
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
                pass
        
        self.http_server = HTTPServer(('0.0.0.0', self.port), MJPEGStreamHandler)
        self.http_thread = threading.Thread(
            target=self.http_server.serve_forever,
            daemon=True
        )
        self.http_thread.start()
        time.sleep(1)  # Wait for server to start
        logger.info(f"✓ Stream server started for {self.camera_id}: {self.stream_url}")
    
    def stop(self):
        """Stop the stream server"""
        if self.http_server:
            self.http_server.shutdown()
            self.http_server.server_close()


class FourCameraBatchTest:
    """Test batch processing with 4 camera streams"""
    
    def __init__(self, test_duration: int = 60, base_port: int = 8080):
        """
        Initialize test
        
        Args:
            test_duration: Test duration in seconds
            base_port: Base port for stream servers
        """
        self.test_duration = test_duration
        self.base_port = base_port
        
        # Video files
        self.video_dir = project_root / "data" / "input_videos"
        self.video_files = [
            self.video_dir / "1.mp4",
            self.video_dir / "2.mp4",
            self.video_dir / "3.mp4",
            self.video_dir / "4.mp4"
        ]
        
        # Verify all video files exist
        for video_file in self.video_files:
            if not video_file.exists():
                raise FileNotFoundError(f"Video file not found: {video_file}")
        
        # Stream servers
        self.stream_servers: List[MJPEGStreamServer] = []
        
        # Edge application
        self.edge_app = None
        self.config_path = None
        
        # Test results
        self.results = {
            'start_time': None,
            'end_time': None,
            'duration': 0,
            'num_cameras': 4,
            'total_frames_processed': 0,
            'events_detected': 0,
            'average_fps': 0.0,
            'average_fps_per_camera': 0.0,
            'batch_stats': {},
            'performance_stats': {},
            'cameras': []
        }
    
    def create_test_config(self) -> str:
        """Create test configuration file with 4 cameras"""
        config = {
            'device': {
                'device_id': 'test_4_camera_batch',
                'backend_url': 'disabled',
                'disable_backend_upload': True
            },
            'max_cameras': 4,
            'target_fps': 15,
            'frame_buffer_seconds': 30,
            'detection': {
                'device': 'cuda',  # Use GPU for batch processing
                'confidence_threshold': 0.5,
                'object_model': 'models/yolov8n.pt',
                'enable_ppe': False,  # Disable for faster testing
                'enable_vehicle': True,
                'enable_smoke_fire': False
            },
            'batching': {
                'enabled': True,  # Enable batch processing
                'batch_size': 4,  # Process 4 frames together (one per camera)
                'max_wait_time_ms': 100,
                'max_queue_size': 10
            },
            'cameras': [],
            'rules': {
                'zones': [],
                'rules': []
            },
            'fps_tracking': {
                'window_size': 30,
                'report_interval_seconds': 5.0
            }
        }
        
        # Add 4 camera configurations
        camera_names = ["Camera 1", "Camera 2", "Camera 3", "Camera 4"]
        camera_locations = ["Location A", "Location B", "Location C", "Location D"]
        
        for i in range(4):
            camera_id = f"cam_{i+1:02d}"
            port = self.base_port + i
            stream_url = f"http://localhost:{port}/stream"
            
            config['cameras'].append({
                'camera_id': camera_id,
                'rtsp_url': stream_url,  # OpenCV can handle HTTP URLs
                'name': camera_names[i],
                'location': camera_locations[i],
                'enabled': True,
                'target_fps': 15,
                'ppe_required': [],
                'zones': []
            })
            
            self.results['cameras'].append({
                'camera_id': camera_id,
                'video_file': str(self.video_files[i]),
                'stream_url': stream_url,
                'port': port
            })
        
        # Save to temp file
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(config, temp_file)
        temp_file.close()
        
        self.config_path = temp_file.name
        logger.info(f"Created test config: {temp_file.name}")
        return temp_file.name
    
    def start_stream_servers(self):
        """Start all 4 stream servers"""
        logger.info("Starting 4 stream servers...")
        
        camera_ids = [f"cam_{i+1:02d}" for i in range(4)]
        
        for i, (camera_id, video_file) in enumerate(zip(camera_ids, self.video_files)):
            port = self.base_port + i
            server = MJPEGStreamServer(camera_id, video_file, port)
            server.start()
            self.stream_servers.append(server)
            time.sleep(0.5)  # Stagger server starts
        
        logger.info("✓ All 4 stream servers started")
        logger.info(f"  Camera 1: http://localhost:{self.base_port}/stream (from {self.video_files[0].name})")
        logger.info(f"  Camera 2: http://localhost:{self.base_port + 1}/stream (from {self.video_files[1].name})")
        logger.info(f"  Camera 3: http://localhost:{self.base_port + 2}/stream (from {self.video_files[2].name})")
        logger.info(f"  Camera 4: http://localhost:{self.base_port + 3}/stream (from {self.video_files[3].name})")
    
    def stop_stream_servers(self):
        """Stop all stream servers"""
        logger.info("Stopping stream servers...")
        for server in self.stream_servers:
            server.stop()
        logger.info("✓ All stream servers stopped")
    
    def run_test(self):
        """Run the 4-camera batch processing test"""
        logger.info("=" * 80)
        logger.info("4-Camera Batch Processing Test")
        logger.info("=" * 80)
        logger.info(f"  Videos: {[f.name for f in self.video_files]}")
        logger.info(f"  Duration: {self.test_duration}s")
        logger.info(f"  Batch Processing: ENABLED")
        logger.info("=" * 80)
        
        try:
            # Start stream servers
            self.start_stream_servers()
            time.sleep(3)  # Wait for all servers to be ready
            
            # Create test config
            config_file = self.create_test_config()
            
            # Initialize edge application
            from edge.app.main import SafetyComplianceEdge
            self.edge_app = SafetyComplianceEdge(config_file)
            self.edge_app.initialize()
            
            # Start edge application
            logger.info("Starting edge application with batch processing...")
            self.edge_app.start()
            
            # Run test
            self.results['start_time'] = datetime.now().isoformat()
            start_time = time.time()
            
            logger.info(f"Running test for {self.test_duration} seconds...")
            logger.info("Monitoring performance (stats every 5 seconds)...")
            
            # Monitor performance
            last_stats_time = time.time()
            stats_interval = 5.0
            
            while time.time() - start_time < self.test_duration:
                time.sleep(1)
                
                # Periodic stats reporting
                if time.time() - last_stats_time >= stats_interval:
                    stats = self.edge_app.get_stats()
                    fps = stats.get('fps', 0)
                    total_frames = stats.get('total_frames', 0)
                    batch_stats = stats.get('batching', {})
                    camera_stats = stats.get('cameras', {})
                    
                    logger.info("")
                    logger.info("  Performance Stats:")
                    logger.info(f"    Total FPS: {fps:.1f}")
                    logger.info(f"    Total Frames: {total_frames}")
                    logger.info(f"    Batches Created: {batch_stats.get('total_batches', 0)}")
                    logger.info(f"    Avg Batch Size: {batch_stats.get('average_batch_size', 0):.2f}")
                    logger.info(f"    Drop Rate: {batch_stats.get('drop_rate', 0):.2%}")
                    
                    # Per-camera stats
                    if camera_stats:
                        logger.info("    Per-Camera FPS:")
                        for cam_id, cam_stats in camera_stats.items():
                            cam_fps = cam_stats.get('fps', 0) if isinstance(cam_stats, dict) else 0
                            logger.info(f"      {cam_id}: {cam_fps:.1f} FPS")
                    
                    last_stats_time = time.time()
            
            # Collect final stats
            end_time = time.time()
            self.results['end_time'] = datetime.now().isoformat()
            self.results['duration'] = end_time - start_time
            
            final_stats = self.edge_app.get_stats()
            self.results['total_frames_processed'] = final_stats.get('total_frames', 0)
            self.results['average_fps'] = final_stats.get('fps', 0)
            self.results['average_fps_per_camera'] = self.results['average_fps'] / 4 if self.results['average_fps'] > 0 else 0
            self.results['batch_stats'] = final_stats.get('batching', {})
            self.results['performance_stats'] = final_stats.get('performance', {})
            
            # Stop edge application
            logger.info("Stopping edge application...")
            self.edge_app.stop()
            
            # Cleanup config file
            try:
                os.unlink(config_file)
            except:
                pass
            
        except KeyboardInterrupt:
            logger.info("Test interrupted by user")
        except Exception as e:
            logger.error(f"Test error: {e}", exc_info=True)
        finally:
            self.stop_stream_servers()
    
    def print_results(self):
        """Print test results"""
        logger.info("")
        logger.info("=" * 80)
        logger.info("Test Results")
        logger.info("=" * 80)
        logger.info(f"Duration: {self.results['duration']:.1f}s")
        logger.info(f"Cameras: {self.results['num_cameras']}")
        logger.info(f"Total Frames Processed: {self.results['total_frames_processed']}")
        logger.info(f"Average FPS (Total): {self.results['average_fps']:.2f}")
        logger.info(f"Average FPS (Per Camera): {self.results['average_fps_per_camera']:.2f}")
        
        batch_stats = self.results.get('batch_stats', {})
        if batch_stats:
            logger.info("")
            logger.info("Batch Processing Stats:")
            logger.info(f"  Enabled: {batch_stats.get('enabled', False)}")
            logger.info(f"  Total Batches: {batch_stats.get('total_batches', 0)}")
            logger.info(f"  Total Frames Batched: {batch_stats.get('total_frames_batched', 0)}")
            logger.info(f"  Average Batch Size: {batch_stats.get('average_batch_size', 0):.2f}")
            logger.info(f"  Frames Dropped: {batch_stats.get('frames_dropped', 0)}")
            logger.info(f"  Drop Rate: {batch_stats.get('drop_rate', 0):.2%}")
            logger.info(f"  Current Queue Size: {batch_stats.get('current_queue_size', 0)}")
        
        logger.info("")
        logger.info("Camera Details:")
        for cam in self.results['cameras']:
            logger.info(f"  {cam['camera_id']}: {cam['video_file']} -> {cam['stream_url']}")
        
        logger.info("=" * 80)
    
    def save_results(self, output_file: str):
        """Save results to JSON file"""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        logger.info(f"Results saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='4-Camera Batch Processing Test')
    parser.add_argument('--duration', type=int, default=60,
                       help='Test duration in seconds (default: 60)')
    parser.add_argument('--base-port', type=int, default=8080,
                       help='Base port for stream servers (default: 8080)')
    parser.add_argument('--output', type=str, default=None,
                       help='Output JSON file for results (optional)')
    
    args = parser.parse_args()
    
    # Check FFmpeg availability
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=2, check=True)
    except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.CalledProcessError):
        logger.error("FFmpeg not found. Please install FFmpeg: sudo apt-get install ffmpeg")
        sys.exit(1)
    
    # Verify video files exist
    video_dir = project_root / "data" / "input_videos"
    required_videos = [video_dir / f"{i}.mp4" for i in range(1, 5)]
    missing = [v for v in required_videos if not v.exists()]
    
    if missing:
        logger.error(f"Missing video files: {[str(v) for v in missing]}")
        logger.error(f"Please ensure all files exist in {video_dir}")
        sys.exit(1)
    
    # Run test
    test = FourCameraBatchTest(
        test_duration=args.duration,
        base_port=args.base_port
    )
    
    try:
        test.run_test()
        test.print_results()
        
        if args.output:
            test.save_results(args.output)
        else:
            # Auto-save with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = project_root / "logs" / f"4_camera_batch_test_{timestamp}.json"
            test.save_results(str(output_file))
            
    except KeyboardInterrupt:
        logger.info("Test interrupted")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

