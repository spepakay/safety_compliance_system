#!/usr/bin/env python3
"""
Multi-Stream Performance Test Script
Tests the safety compliance system with multiple simultaneous camera streams
to measure batch processing performance on RTX 4090 hardware.

Usage:
    python scripts/test/test_multi_stream_performance.py --video data/input_videos/1.mp4 --num-cameras 8
    python scripts/test/test_multi_stream_performance.py --video data/input_videos/1.mp4 --num-cameras 16 --duration 120
    python scripts/test/test_multi_stream_performance.py --video data/input_videos/1.mp4 --num-cameras 32 --config configs/rtx4090_multi_stream.yaml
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
from typing import Dict, Optional, List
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


class MultiStreamServer:
    """HTTP MJPEG stream server for a single camera"""
    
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


class MultiStreamPerformanceTest:
    """Test multi-stream performance with batch processing"""
    
    def __init__(self, video_path: str, num_cameras: int = 8, test_duration: int = 60,
                 config_path: Optional[str] = None, base_port: int = 8080):
        """
        Initialize test
        
        Args:
            video_path: Path to video file to stream
            num_cameras: Number of simultaneous camera streams
            test_duration: Test duration in seconds
            config_path: Path to edge config file (creates temp if None)
            base_port: Base port for stream servers (each camera gets base_port + camera_index)
        """
        self.video_path = Path(video_path)
        self.num_cameras = num_cameras
        self.test_duration = test_duration
        self.base_port = base_port
        
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
        
        # Stream servers
        self.stream_servers: List[MultiStreamServer] = []
        
        # Edge application
        self.edge_app = None
        self.config_path = config_path
        
        # Test results
        self.results = {
            'start_time': None,
            'end_time': None,
            'duration': 0,
            'num_cameras': num_cameras,
            'total_frames_processed': 0,
            'events_detected': 0,
            'average_fps': 0.0,
            'average_fps_per_camera': 0.0,
            'batch_stats': {},
            'performance_stats': {}
        }
    
    def create_test_config(self) -> str:
        """Create temporary test configuration file"""
        # Load base config if provided, otherwise use defaults
        if self.config_path and Path(self.config_path).exists():
            with open(self.config_path, 'r') as f:
                config = yaml.safe_load(f)
        else:
            # Default config
            config = {
                'device': {
                    'device_id': 'test_multi_stream',
                    'backend_url': 'disabled',
                    'disable_backend_upload': True
                },
                'max_cameras': self.num_cameras,
                'target_fps': 15,
                'frame_buffer_seconds': 30,
                'detection': {
                    'device': 'cuda',
                    'confidence_threshold': 0.5,
                    'object_model': 'models/yolov8n.pt',
                    'enable_ppe': False,
                    'enable_vehicle': False,
                    'enable_smoke_fire': False
                },
                'batching': {
                    'enabled': True,
                    'batch_size': 16,
                    'max_wait_time_ms': 100,
                    'max_queue_size': 10
                },
                'cameras': [],
                'rules': {
                    'zones': [],
                    'rules': []
                }
            }
        
        # Add camera configurations
        config['cameras'] = []
        for i in range(self.num_cameras):
            camera_id = f"test_camera_{i+1:02d}"
            port = self.base_port + i
            stream_url = f"http://localhost:{port}/stream"
            
            config['cameras'].append({
                'camera_id': camera_id,
                'rtsp_url': stream_url,
                'name': f"Test Camera {i+1}",
                'location': f"Test Location {i+1}",
                'enabled': True,
                'target_fps': 15,
                'ppe_required': [],
                'zones': []
            })
        
        # Save to temp file
        temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False)
        yaml.dump(config, temp_file)
        temp_file.close()
        
        logger.info(f"Created test config: {temp_file.name}")
        return temp_file.name
    
    def start_stream_servers(self):
        """Start all stream servers"""
        logger.info(f"Starting {self.num_cameras} stream servers...")
        
        for i in range(self.num_cameras):
            camera_id = f"test_camera_{i+1:02d}"
            port = self.base_port + i
            server = MultiStreamServer(camera_id, self.video_path, port)
            server.start()
            self.stream_servers.append(server)
            time.sleep(0.5)  # Stagger server starts
        
        logger.info(f"✓ All {self.num_cameras} stream servers started")
    
    def stop_stream_servers(self):
        """Stop all stream servers"""
        logger.info("Stopping stream servers...")
        for server in self.stream_servers:
            server.stop()
        logger.info("✓ All stream servers stopped")
    
    def run_test(self):
        """Run the multi-stream performance test"""
        logger.info("=" * 80)
        logger.info(f"Multi-Stream Performance Test")
        logger.info(f"  Cameras: {self.num_cameras}")
        logger.info(f"  Duration: {self.test_duration}s")
        logger.info(f"  Video: {self.video_path}")
        logger.info("=" * 80)
        
        try:
            # Start stream servers
            self.start_stream_servers()
            time.sleep(2)  # Wait for all servers to be ready
            
            # Create test config
            config_file = self.create_test_config()
            
            # Initialize edge application
            from edge.app.main import SafetyComplianceEdge
            self.edge_app = SafetyComplianceEdge(config_file)
            self.edge_app.initialize()
            
            # Start edge application
            logger.info("Starting edge application...")
            self.edge_app.start()
            
            # Run test
            self.results['start_time'] = datetime.now().isoformat()
            start_time = time.time()
            
            logger.info(f"Running test for {self.test_duration} seconds...")
            
            # Monitor performance
            last_stats_time = time.time()
            stats_interval = 5.0  # Report stats every 5 seconds
            
            while time.time() - start_time < self.test_duration:
                time.sleep(1)
                
                # Periodic stats reporting
                if time.time() - last_stats_time >= stats_interval:
                    stats = self.edge_app.get_stats()
                    fps = stats.get('fps', 0)
                    total_frames = stats.get('total_frames', 0)
                    batch_stats = stats.get('batching', {})
                    
                    logger.info(f"  FPS: {fps:.1f} | Frames: {total_frames} | "
                              f"Batches: {batch_stats.get('total_batches', 0)} | "
                              f"Avg Batch Size: {batch_stats.get('average_batch_size', 0):.1f}")
                    
                    last_stats_time = time.time()
            
            # Collect final stats
            end_time = time.time()
            self.results['end_time'] = datetime.now().isoformat()
            self.results['duration'] = end_time - start_time
            
            final_stats = self.edge_app.get_stats()
            self.results['total_frames_processed'] = final_stats.get('total_frames', 0)
            self.results['average_fps'] = final_stats.get('fps', 0)
            self.results['average_fps_per_camera'] = self.results['average_fps'] / self.num_cameras if self.num_cameras > 0 else 0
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
            logger.info("Batch Processing Stats:")
            logger.info(f"  Total Batches: {batch_stats.get('total_batches', 0)}")
            logger.info(f"  Average Batch Size: {batch_stats.get('average_batch_size', 0):.2f}")
            logger.info(f"  Frames Dropped: {batch_stats.get('frames_dropped', 0)}")
            logger.info(f"  Drop Rate: {batch_stats.get('drop_rate', 0):.2%}")
        
        logger.info("=" * 80)
    
    def save_results(self, output_file: str):
        """Save results to JSON file"""
        output_path = Path(output_file)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(output_path, 'w') as f:
            json.dump(self.results, f, indent=2)
        
        logger.info(f"Results saved to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description='Multi-Stream Performance Test')
    parser.add_argument('--video', type=str, required=True,
                       help='Path to video file to stream')
    parser.add_argument('--num-cameras', type=int, default=8,
                       help='Number of simultaneous camera streams (default: 8)')
    parser.add_argument('--duration', type=int, default=60,
                       help='Test duration in seconds (default: 60)')
    parser.add_argument('--config', type=str, default=None,
                       help='Path to edge config file (optional)')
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
    
    # Run test
    test = MultiStreamPerformanceTest(
        video_path=args.video,
        num_cameras=args.num_cameras,
        test_duration=args.duration,
        config_path=args.config,
        base_port=args.base_port
    )
    
    try:
        test.run_test()
        test.print_results()
        
        if args.output:
            test.save_results(args.output)
            
    except KeyboardInterrupt:
        logger.info("Test interrupted")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Test failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == '__main__':
    main()

