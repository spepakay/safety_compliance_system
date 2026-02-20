#!/usr/bin/env python3
"""
Simple Video Streaming Server
Streams video files via HTTP - works immediately without RTSP server setup
"""

import argparse
import logging
import subprocess
import threading
import time
import signal
import sys
import os
import socket
import errno
from pathlib import Path
from typing import Optional
from http.server import HTTPServer, BaseHTTPRequestHandler
import socketserver

logger = logging.getLogger(__name__)


class StreamHandler(BaseHTTPRequestHandler):
    """HTTP request handler for video streaming"""
    
    def do_GET(self):
        """Handle GET requests"""
        if self.path == '/stream':
            self.send_response(200)
            self.send_header('Content-Type', 'video/mp4')
            self.send_header('Cache-Control', 'no-cache')
            self.send_header('Connection', 'close')
            self.end_headers()
            
            # Stream video file
            try:
                with open(self.server.video_path, 'rb') as f:
                    while True:
                        chunk = f.read(8192)
                        if not chunk:
                            if self.server.loop:
                                f.seek(0)  # Loop back to beginning
                                continue
                            break
                        self.wfile.write(chunk)
            except Exception as e:
                logger.error(f"Error streaming video: {e}")
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, format, *args):
        """Suppress default logging"""
        pass


class SimpleStreamServer:
    """
    Simple HTTP video streaming server
    Works immediately without any external dependencies (except FFmpeg for conversion)
    """
    
    def __init__(self,
                 video_path: str,
                 port: int = 8080,
                 loop: bool = True):
        """
        Initialize streaming server
        
        Args:
            video_path: Path to video file
            port: HTTP port
            loop: Loop video when it ends
        """
        self.video_path = Path(video_path)
        self.port = port
        self.loop = loop
        self.http_server: Optional[HTTPServer] = None
        self.server_thread: Optional[threading.Thread] = None
        self._running = False
        
        if not self.video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")
    
    def _is_port_in_use(self, port: int) -> bool:
        """Check if a port is already in use"""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(('0.0.0.0', port))
                return False
            except OSError:
                return True
    
    def _get_process_using_port(self, port: int) -> Optional[str]:
        """Try to get information about the process using the port"""
        try:
            # Try to find process using the port (Linux)
            result = subprocess.run(
                ['lsof', '-i', f':{port}'],
                capture_output=True,
                text=True,
                timeout=2
            )
            if result.returncode == 0 and result.stdout.strip():
                lines = result.stdout.strip().split('\n')
                if len(lines) > 1:  # Skip header
                    return lines[1]  # Return first process line
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            pass
        
        try:
            # Alternative: try netstat
            result = subprocess.run(
                ['netstat', '-tlnp'],
                capture_output=True,
                text=True,
                timeout=2
            )
            if result.returncode == 0:
                for line in result.stdout.split('\n'):
                    if f':{port}' in line and 'LISTEN' in line:
                        return line.strip()
        except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError):
            pass
        
        return None
    
    def start(self):
        """Start HTTP streaming server"""
        if self._running:
            logger.warning("Server already running")
            return
        
        # Check if port is available
        if self._is_port_in_use(self.port):
            process_info = self._get_process_using_port(self.port)
            error_msg = f"Port {self.port} is already in use."
            if process_info:
                error_msg += f"\nProcess using port: {process_info}"
            error_msg += f"\n\nTo fix this, you can:"
            error_msg += f"\n  1. Use a different port: --port 8081"
            error_msg += f"\n  2. Stop the process using port {self.port}"
            error_msg += f"\n  3. Find and kill the process: lsof -ti:{self.port} | xargs kill -9"
            raise OSError(errno.EADDRINUSE, error_msg)
        
        # Create HTTP server
        try:
            handler = StreamHandler
            self.http_server = HTTPServer(('0.0.0.0', self.port), handler)
            self.http_server.video_path = str(self.video_path)
            self.http_server.loop = self.loop
        except OSError as e:
            if e.errno == errno.EADDRINUSE:
                process_info = self._get_process_using_port(self.port)
                error_msg = f"Port {self.port} is already in use."
                if process_info:
                    error_msg += f"\nProcess using port: {process_info}"
                error_msg += f"\n\nTo fix this, you can:"
                error_msg += f"\n  1. Use a different port: --port 8081"
                error_msg += f"\n  2. Stop the process using port {self.port}"
                error_msg += f"\n  3. Find and kill the process: lsof -ti:{self.port} | xargs kill -9"
                raise OSError(errno.EADDRINUSE, error_msg) from e
            raise
        
        # Start server in thread
        self.server_thread = threading.Thread(
            target=self._run_server,
            daemon=True
        )
        self.server_thread.start()
        self._running = True
        
        logger.info(f"HTTP streaming server started on port {self.port}")
        logger.info(f"Stream URL: http://localhost:{self.port}/stream")
    
    def _run_server(self):
        """Run HTTP server"""
        try:
            self.http_server.serve_forever()
        except Exception as e:
            logger.error(f"Server error: {e}")
    
    def stop(self):
        """Stop streaming server"""
        if not self._running:
            return
        
        self._running = False
        
        if self.http_server:
            self.http_server.shutdown()
            self.http_server.server_close()
        
        logger.info("Streaming server stopped")
    
    def wait(self):
        """Wait for server"""
        if self.server_thread:
            self.server_thread.join()


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(description='Simple HTTP Video Streaming Server')
    parser.add_argument('--video', '-v', type=str, required=True,
                       help='Video file to stream')
    parser.add_argument('--port', type=int, default=8080,
                       help='HTTP port (default: 8080)')
    parser.add_argument('--loop', action='store_true', default=True,
                       help='Loop video (default: True)')
    parser.add_argument('--no-loop', dest='loop', action='store_false',
                       help='Do not loop video')
    parser.add_argument('--debug', action='store_true',
                       help='Enable debug logging')
    
    args = parser.parse_args()
    
    # Configure logging
    log_level = logging.DEBUG if args.debug else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Create and start server
    server = SimpleStreamServer(
        video_path=args.video,
        port=args.port,
        loop=args.loop
    )
    
    def signal_handler(signum, frame):
        logger.info("Received shutdown signal")
        server.stop()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        server.start()
    except OSError as e:
        if e.errno == errno.EADDRINUSE:
            logger.error(str(e))
            sys.exit(1)
        raise
    
    print("\n" + "="*60)
    print("Simple HTTP Video Streaming Server")
    print("="*60)
    print(f"Video: {args.video}")
    print(f"Stream URL: http://localhost:{args.port}/stream")
    print(f"Loop: {args.loop}")
    print("\nView stream with:")
    print(f"  VLC: http://localhost:{args.port}/stream")
    print(f"  Browser: http://localhost:{args.port}/stream")
    print(f"  OpenCV: cv2.VideoCapture('http://localhost:{args.port}/stream')")
    print("\nPress Ctrl+C to stop")
    print("="*60)
    
    try:
        server.wait()
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        server.stop()


if __name__ == '__main__':
    main()

