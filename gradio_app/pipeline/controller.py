"""
Pipeline Controller
Controls the CPU-based realtime pipeline process
"""
import logging
import subprocess
import threading
import time
import os
import signal
import select
from typing import Dict, Optional, List
from pathlib import Path

logger = logging.getLogger(__name__)


class PipelineController:
    """
    Controls the safety compliance pipeline process
    """
    
    def __init__(self, working_dir: Optional[str] = None):
        """
        Initialize pipeline controller
        
        Args:
            working_dir: Working directory for pipeline process
        """
        self.working_dir = working_dir or os.getcwd()
        self.process: Optional[subprocess.Popen] = None
        self.status = 'stopped'  # stopped, starting, running, stopping, error
        self.config_path: Optional[str] = None
        self.logs: List[str] = []
        self._log_lock = threading.Lock()
        self._monitor_thread: Optional[threading.Thread] = None
        self._monitoring = False
    
    def start(self, config_path: str) -> tuple[bool, str]:
        """
        Start the pipeline
        
        Args:
            config_path: Path to pipeline configuration file
        
        Returns:
            (success, message)
        """
        if self.status == 'running':
            return False, "Pipeline is already running"
        
        if not os.path.exists(config_path):
            return False, f"Config file not found: {config_path}"
        
        self.config_path = config_path
        self.status = 'starting'
        
        try:
            # Find the main entry point
            main_module = 'edge.app.main'
            
            # Build command
            cmd = [
                'python', '-m', main_module,
                '--config', config_path
            ]
            
            # Start process
            self.process = subprocess.Popen(
                cmd,
                cwd=self.working_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,  # Capture stderr separately
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            # Start monitoring thread
            self._monitoring = True
            self._monitor_thread = threading.Thread(
                target=self._monitor_process,
                daemon=True,
                name="pipeline-monitor"
            )
            self._monitor_thread.start()
            
            # Wait a bit to check if process started successfully
            time.sleep(2)
            if self.process.poll() is None:
                self.status = 'running'
                logger.info(f"Pipeline started with config: {config_path}")
                return True, "Pipeline started successfully"
            else:
                self.status = 'error'
                # Get error output from logs (monitor thread may have captured some)
                error_output = []
                with self._log_lock:
                    error_output = self.logs[-10:]  # Last 10 log lines
                
                # Also try to read remaining output
                remaining_output = []
                try:
                    if self.process.stdout:
                        # Read any remaining output
                        import select
                        if select.select([self.process.stdout], [], [], 0.1)[0]:
                            remaining = self.process.stdout.read(1000)  # Read up to 1000 chars
                            if remaining:
                                remaining_output = remaining.split('\n')[-5:]
                except:
                    pass
                
                error_msg = "Pipeline process exited immediately"
                if error_output or remaining_output:
                    all_errors = error_output + remaining_output
                    last_errors = '\n'.join(all_errors[-10:])  # Last 10 lines
                    error_msg += f"\n\nLast output:\n{last_errors}"
                
                # Get return code
                return_code = self.process.returncode
                if return_code is not None:
                    error_msg += f"\n\nExit code: {return_code}"
                
                logger.error(error_msg)
                return False, error_msg
                
        except Exception as e:
            self.status = 'error'
            error_msg = f"Failed to start pipeline: {e}"
            logger.error(error_msg)
            return False, error_msg
    
    def stop(self, timeout: int = 10) -> tuple[bool, str]:
        """
        Stop the pipeline
        
        Args:
            timeout: Timeout in seconds
        
        Returns:
            (success, message)
        """
        if self.status == 'stopped':
            return True, "Pipeline is already stopped"
        
        if self.process is None:
            self.status = 'stopped'
            return True, "Pipeline stopped"
        
        self.status = 'stopping'
        
        try:
            # Try graceful shutdown
            self.process.terminate()
            
            # Wait for process to terminate
            try:
                self.process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                # Force kill
                logger.warning("Pipeline did not terminate gracefully, forcing kill")
                self.process.kill()
                self.process.wait()
            
            self.process = None
            self.status = 'stopped'
            self._monitoring = False
            
            if self._monitor_thread:
                self._monitor_thread.join(timeout=2)
            
            logger.info("Pipeline stopped")
            return True, "Pipeline stopped successfully"
            
        except Exception as e:
            error_msg = f"Error stopping pipeline: {e}"
            logger.error(error_msg)
            return False, error_msg
    
    def _monitor_process(self):
        """Monitor pipeline process output and status"""
        if self.process is None:
            return
        
        try:
            while self._monitoring and self.process:
                if self.process.poll() is not None:
                    # Process has terminated
                    self.status = 'stopped'
                    self._monitoring = False
                    logger.warning("Pipeline process terminated unexpectedly")
                    break
                
                # Read output from stdout
                if self.process.stdout:
                    line = self.process.stdout.readline()
                    if line:
                        with self._log_lock:
                            self.logs.append(f"[STDOUT] {line.strip()}")
                            # Keep only last 1000 lines
                            if len(self.logs) > 1000:
                                self.logs.pop(0)
                
                # Read output from stderr (non-blocking)
                if self.process.stderr:
                    try:
                        # Check if stderr has data available
                        ready, _, _ = select.select([self.process.stderr], [], [], 0)
                        if ready:
                            line = self.process.stderr.readline()
                            if line:
                                with self._log_lock:
                                    self.logs.append(f"[STDERR] {line.strip()}")
                                    # Keep only last 1000 lines
                                    if len(self.logs) > 1000:
                                        self.logs.pop(0)
                    except (OSError, ValueError):
                        # stderr might be closed or select might fail
                        pass
                    except Exception:
                        # Other errors - ignore
                        pass
                
                time.sleep(0.1)
        except Exception as e:
            logger.error(f"Error in monitor thread: {e}")
            self.status = 'error'
    
    def get_status(self) -> Dict:
        """
        Get pipeline status
        
        Returns:
            Status dictionary
        """
        status_info = {
            'status': self.status,
            'config_path': self.config_path,
            'pid': self.process.pid if self.process else None,
            'is_running': self.status == 'running',
            'log_count': len(self.logs)
        }
        
        return status_info
    
    def get_logs(self, last_n: int = 100) -> List[str]:
        """
        Get recent logs
        
        Args:
            last_n: Number of recent log lines to return
        
        Returns:
            List of log lines
        """
        with self._log_lock:
            return self.logs[-last_n:]
    
    def clear_logs(self):
        """Clear log buffer"""
        with self._log_lock:
            self.logs.clear()

