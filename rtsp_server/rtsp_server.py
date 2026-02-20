#!/usr/bin/env python3
"""
RTSP Server for Video File Streaming
Streams video files to RTSP clients using FFmpeg

Usage:
    python -m rtsp_server.rtsp_server --port 8554 --mount-path /test
    python -m rtsp_server.rtsp_server --config configs/rtsp_config.yaml
"""

import argparse
import logging
import subprocess
import threading
import time
import signal
import sys
import os
from pathlib import Path
from typing import Optional, Dict
import yaml

logger = logging.getLogger(__name__)


class RTSPStreamer:
    """
    RTSP Streamer using FFmpeg
    Streams a video file to RTSP clients
    """
    
    def __init__(self,
                 video_path: str,
                 rtsp_url: str,
                 loop: bool = True,
                 fps: Optional[float] = None):
        """
        Initialize RTSP streamer
        
        Args:
            video_path: Path to video file to stream
            rtsp_url: RTSP URL (e.g., rtsp://localhost:8554/test)
            loop: Loop video when it ends
            fps: Override video FPS (optional)
        """
        self.video_path = Path(video_path)
        self.rtsp_url = rtsp_url
        self.loop = loop
        self.fps = fps
        self.process: Optional[subprocess.Popen] = None
        self._running = False
        
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
    
    def start(self):
        """Start streaming video to RTSP URL"""
        if self._running:
            logger.warning("Streamer already running")
            return
        
        # Build FFmpeg command for RTSP streaming
        # Note: This requires an RTSP server. For standalone operation,
        # we'll use FFmpeg's RTSP muxer which can work with MediaMTX or similar
        cmd = [
            'ffmpeg',
            '-re',  # Read input at native frame rate
            '-stream_loop', '-1' if self.loop else '0',  # Loop video (0 = no loop, -1 = infinite)
            '-i', str(self.video_path),
            '-c', 'copy',  # Copy codec (no re-encoding) for efficiency
            '-f', 'rtsp',  # Output format RTSP
            '-rtsp_transport', 'tcp',  # Use TCP transport (more reliable)
            self.rtsp_url
        ]
        
        # Override FPS if specified
        if self.fps:
            # Insert -r before output URL
            cmd.insert(-2, str(self.fps))
            cmd.insert(-2, '-r')
        
        logger.info(f"Starting RTSP stream: {self.video_path} -> {self.rtsp_url}")
        logger.debug(f"FFmpeg command: {' '.join(cmd)}")
        logger.warning("Note: RTSP output requires an RTSP server. For testing, you may need to:")
        logger.warning("  1. Install MediaMTX (rtsp-simple-server)")
        logger.warning("  2. Or use HTTP streaming (see alternative implementation)")
        
        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE
            )
            self._running = True
            logger.info("RTSP stream started successfully")
            
            # Start error monitoring thread
            threading.Thread(
                target=self._monitor_process,
                daemon=True
            ).start()
            
        except Exception as e:
            logger.error(f"Failed to start RTSP stream: {e}")
            raise
    
    def _monitor_process(self):
        """Monitor FFmpeg process for errors"""
        if self.process and self.process.stderr:
            try:
                for line in iter(self.process.stderr.readline, b''):
                    if line:
                        line_str = line.decode('utf-8', errors='ignore').strip()
                        if line_str and ('error' in line_str.lower() or 'failed' in line_str.lower()):
                            logger.error(f"FFmpeg: {line_str}")
            except Exception as e:
                logger.debug(f"Error monitoring process: {e}")
    
    def stop(self):
        """Stop streaming"""
        if not self._running:
            return
        
        self._running = False
        
        if self.process:
            try:
                self.process.terminate()
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            except Exception as e:
                logger.error(f"Error stopping stream: {e}")
            finally:
                self.process = None
        
        logger.info("RTSP stream stopped")
    
    def is_running(self) -> bool:
        """Check if stream is running"""
        if self.process:
            return self.process.poll() is None
        return False
    
    def wait(self):
        """Wait for stream to finish"""
        if self.process:
            self.process.wait()


class RTSPFileServer:
    """
    RTSP Server that streams video files
    Supports uploading/selecting files and streaming them via RTSP
    """
    
    def __init__(self,
                 host: str = '0.0.0.0',
                 port: int = 8554,
                 mount_path: str = '/test',
                 rtsp_path: str = '/stream'):
        """
        Initialize RTSP server
        
        Args:
            host: Host to bind to
            port: Port for RTSP server
            mount_path: Path mount point (e.g., /test)
            rtsp_path: RTSP stream path
        """
        self.host = host
        self.port = port
        self.mount_path = mount_path
        self.rtsp_path = rtsp_path
        self.rtsp_url = f"rtsp://{host if host != '0.0.0.0' else 'localhost'}:{port}{rtsp_path}"
        
        self.current_streamer: Optional[RTSPStreamer] = None
        self.current_video_path: Optional[Path] = None
        
        logger.info(f"RTSP Server initialized: {self.rtsp_url}")
    
    def stream_file(self, video_path: str, loop: bool = True, fps: Optional[float] = None):
        """
        Start streaming a video file
        
        Args:
            video_path: Path to video file
            loop: Loop video when it ends
            fps: Override FPS (optional)
        """
        # Stop current stream if running
        if self.current_streamer:
            logger.info("Stopping current stream...")
            self.current_streamer.stop()
            self.current_streamer = None
        
        # Start new stream
        try:
            streamer = RTSPStreamer(
                video_path=video_path,
                rtsp_url=self.rtsp_url,
                loop=loop,
                fps=fps
            )
            streamer.start()
            
            self.current_streamer = streamer
            self.current_video_path = Path(video_path)
            
            logger.info(f"Now streaming: {video_path}")
            logger.info(f"RTSP URL: {self.rtsp_url}")
            
            return True
        except Exception as e:
            logger.error(f"Failed to stream file: {e}")
            return False
    
    def stop_stream(self):
        """Stop current stream"""
        if self.current_streamer:
            self.current_streamer.stop()
            self.current_streamer = None
            self.current_video_path = None
            logger.info("Stream stopped")
    
    def get_status(self) -> Dict:
        """Get server status"""
        return {
            'rtsp_url': self.rtsp_url,
            'streaming': self.current_streamer.is_running() if self.current_streamer else False,
            'current_video': str(self.current_video_path) if self.current_video_path else None,
            'host': self.host,
            'port': self.port,
            'mount_path': self.mount_path
        }


def check_ffmpeg():
    """Check if FFmpeg is available"""
    try:
        result = subprocess.run(['ffmpeg', '-version'], 
                              capture_output=True, 
                              timeout=5)
        if result.returncode == 0:
            version_line = result.stdout.decode().split('\n')[0]
            logger.info(f"FFmpeg found: {version_line}")
            return True
    except (subprocess.TimeoutExpired, FileNotFoundError, Exception) as e:
        logger.error(f"FFmpeg not found: {e}")
        logger.error("Please install FFmpeg: sudo apt-get install ffmpeg (Ubuntu/Debian)")
        return False
    return False


def main():
    """Main entry point for RTSP server"""
    parser = argparse.ArgumentParser(description='RTSP Video Streaming Server')
    parser.add_argument('--host', type=str, default='0.0.0.0',
                       help='Host to bind to (default: 0.0.0.0)')
    parser.add_argument('--port', type=int, default=8554,
                       help='RTSP port (default: 8554)')
    parser.add_argument('--mount-path', type=str, default='/test',
                       help='RTSP mount path (default: /test)')
    parser.add_argument('--video', '-v', type=str, default=None,
                       help='Video file to stream immediately')
    parser.add_argument('--loop', action='store_true', default=True,
                       help='Loop video when it ends (default: True)')
    parser.add_argument('--no-loop', dest='loop', action='store_false',
                       help='Do not loop video')
    parser.add_argument('--fps', type=float, default=None,
                       help='Override video FPS')
    parser.add_argument('--config', type=str, default=None,
                       help='Configuration YAML file')
    parser.add_argument('--interactive', '-i', action='store_true',
                       help='Run in interactive mode (upload files)')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug logging')
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Check FFmpeg
    if not check_ffmpeg():
        logger.error("FFmpeg is required for RTSP streaming")
        sys.exit(1)
    
    # Load config if provided
    if args.config and Path(args.config).exists():
        with open(args.config, 'r') as f:
            config = yaml.safe_load(f)
        args.host = config.get('host', args.host)
        args.port = config.get('port', args.port)
        args.mount_path = config.get('mount_path', args.mount_path)
    
    # Create server
    server = RTSPFileServer(
        host=args.host,
        port=args.port,
        mount_path=args.mount_path,
        rtsp_path=args.mount_path
    )
    
    # Handle signals
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal")
        server.stop_stream()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Stream video if provided
    if args.video:
        if not server.stream_file(args.video, loop=args.loop, fps=args.fps):
            sys.exit(1)
        
        # Wait for stream
        try:
            if server.current_streamer:
                server.current_streamer.wait()
        except KeyboardInterrupt:
            logger.info("Interrupted by user")
            server.stop_stream()
    
    # Interactive mode
    elif args.interactive:
        print("\n" + "="*60)
        print("RTSP Video Streaming Server")
        print("="*60)
        print(f"RTSP URL: {server.rtsp_url}")
        print(f"Host: {server.host}, Port: {server.port}")
        print("="*60)
        print("\nCommands:")
        print("  upload <file_path>  - Upload and stream a video file")
        print("  stop                - Stop current stream")
        print("  status              - Show server status")
        print("  quit/exit           - Exit server")
        print()
        
        try:
            while True:
                try:
                    command = input("RTSP> ").strip()
                    
                    if not command:
                        continue
                    
                    parts = command.split(maxsplit=1)
                    cmd = parts[0].lower()
                    
                    if cmd in ['quit', 'exit', 'q']:
                        break
                    elif cmd == 'upload':
                        if len(parts) < 2:
                            print("Usage: upload <file_path>")
                            continue
                        file_path = parts[1]
                        if server.stream_file(file_path, loop=args.loop, fps=args.fps):
                            print(f"✓ Streaming: {file_path}")
                            print(f"  RTSP URL: {server.rtsp_url}")
                        else:
                            print(f"✗ Failed to stream: {file_path}")
                    elif cmd == 'stop':
                        server.stop_stream()
                        print("✓ Stream stopped")
                    elif cmd == 'status':
                        status = server.get_status()
                        print(f"\nStatus:")
                        print(f"  RTSP URL: {status['rtsp_url']}")
                        print(f"  Streaming: {status['streaming']}")
                        print(f"  Current Video: {status['current_video']}")
                    else:
                        print(f"Unknown command: {cmd}")
                
                except EOFError:
                    break
                except Exception as e:
                    logger.error(f"Error: {e}")
        
        except KeyboardInterrupt:
            pass
        finally:
            server.stop_stream()
    
    else:
        print("\n" + "="*60)
        print("RTSP Video Streaming Server")
        print("="*60)
        print(f"RTSP URL: {server.rtsp_url}")
        print("\nUsage:")
        print("  --video <file>    : Stream a video file immediately")
        print("  --interactive     : Run in interactive mode")
        print("\nExample:")
        print(f"  python -m rtsp_server.rtsp_server --video data/input_videos/1.mp4")
        print(f"  python -m rtsp_server.rtsp_server --interactive")
        print("="*60)


if __name__ == '__main__':
    main()

