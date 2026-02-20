#!/usr/bin/env python3
"""
HTTP Video Streaming Server (Alternative to RTSP)
Simple HTTP server that streams video files without requiring RTSP server
"""

import argparse
import logging
import subprocess
import threading
import time
import signal
import sys
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class HTTPVideoStreamer:
    """
    HTTP Video Streamer using FFmpeg
    Streams video files via HTTP without requiring RTSP server
    """
    
    def __init__(self,
                 video_path: str,
                 port: int = 8080,
                 path: str = '/stream',
                 loop: bool = True,
                 fps: Optional[float] = None):
        """
        Initialize HTTP streamer
        
        Args:
            video_path: Path to video file to stream
            port: HTTP port
            path: HTTP path (e.g., /stream)
            loop: Loop video when it ends
            fps: Override video FPS (optional)
        """
        self.video_path = Path(video_path)
        self.port = port
        self.path = path
        self.loop = loop
        self.fps = fps
        self.process: Optional[subprocess.Popen] = None
        self._running = False
        self.http_url = f"http://localhost:{port}{path}"
        
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
    
    def start(self):
        """Start streaming video via HTTP"""
        if self._running:
            logger.warning("Streamer already running")
            return
        
        # Build FFmpeg command for HTTP streaming
        cmd = [
            'ffmpeg',
            '-re',  # Read input at native frame rate
            '-stream_loop', '-1' if self.loop else '0',  # Loop video
            '-i', str(self.video_path),
            '-c', 'copy',  # Copy codec (no re-encoding)
            '-f', 'mpegts',  # MPEG-TS format for HTTP streaming
            f"http://localhost:{self.port}{self.path}"
        ]
        
        # Override FPS if specified
        if self.fps:
            cmd.insert(-2, str(self.fps))
            cmd.insert(-2, '-r')
        
        logger.info(f"Starting HTTP stream: {self.video_path} -> {self.http_url}")
        logger.debug(f"FFmpeg command: {' '.join(cmd)}")
        
        try:
            self.process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                stdin=subprocess.PIPE
            )
            self._running = True
            logger.info(f"HTTP stream started: {self.http_url}")
            
            # Start error monitoring
            threading.Thread(
                target=self._monitor_process,
                daemon=True
            ).start()
            
        except Exception as e:
            logger.error(f"Failed to start HTTP stream: {e}")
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
            except Exception:
                pass
    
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
            finally:
                self.process = None
        
        logger.info("HTTP stream stopped")
    
    def is_running(self) -> bool:
        """Check if stream is running"""
        if self.process:
            return self.process.poll() is None
        return False
    
    def wait(self):
        """Wait for stream to finish"""
        if self.process:
            self.process.wait()


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='HTTP Video Streaming Server')
    parser.add_argument('--video', '-v', type=str, required=True,
                       help='Video file to stream')
    parser.add_argument('--port', type=int, default=8080,
                       help='HTTP port (default: 8080)')
    parser.add_argument('--path', type=str, default='/stream',
                       help='HTTP path (default: /stream)')
    parser.add_argument('--loop', action='store_true', default=True,
                       help='Loop video (default: True)')
    parser.add_argument('--no-loop', dest='loop', action='store_false',
                       help='Do not loop video')
    parser.add_argument('--fps', type=float, default=None,
                       help='Override video FPS')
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
    try:
        subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=5, check=True)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        logger.error("FFmpeg not found. Please install FFmpeg.")
        sys.exit(1)
    
    # Create streamer
    streamer = HTTPVideoStreamer(
        video_path=args.video,
        port=args.port,
        path=args.path,
        loop=args.loop,
        fps=args.fps
    )
    
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal")
        streamer.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Start streaming
    streamer.start()
    
    print("\n" + "="*60)
    print("HTTP Video Streaming Server")
    print("="*60)
    print(f"Stream URL: {streamer.http_url}")
    print(f"Video: {args.video}")
    print("\nYou can view the stream with:")
    print(f"  VLC: {streamer.http_url}")
    print(f"  ffplay: ffplay {streamer.http_url}")
    print(f"  Browser: {streamer.http_url} (if browser supports MPEG-TS)")
    print("\nPress Ctrl+C to stop")
    print("="*60)
    
    try:
        streamer.wait() if hasattr(streamer, 'wait') else time.sleep(3600)
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        streamer.stop()


if __name__ == '__main__':
    main()

