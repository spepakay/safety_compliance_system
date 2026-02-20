"""
Pipeline Status Monitor
Monitors pipeline processing status and metrics
"""
import logging
import time
from typing import Dict, Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class PipelineStatusMonitor:
    """
    Monitors pipeline processing status
    """
    
    def __init__(self, pipeline_controller):
        """
        Initialize pipeline status monitor
        
        Args:
            pipeline_controller: PipelineController instance
        """
        self.pipeline_controller = pipeline_controller
        self._last_status_check = 0
        self._status_cache: Optional[Dict] = None
        self._cache_ttl = 1.0  # Cache for 1 second
    
    def get_status(self) -> Dict:
        """
        Get current pipeline status
        
        Returns:
            Status dictionary with:
            - is_running: bool
            - status: str
            - processing: bool (whether actively processing frames)
            - active_cameras: int
            - fps: float (if available)
            - frame_count: int (if available)
        """
        current_time = time.time()
        
        # Use cache if recent
        if (self._status_cache and 
            current_time - self._last_status_check < self._cache_ttl):
            return self._status_cache
        
        try:
            pipeline_status = self.pipeline_controller.get_status()
            
            status = {
                'is_running': pipeline_status.get('status') == 'running',
                'status': pipeline_status.get('status', 'stopped'),
                'processing': pipeline_status.get('status') == 'running',
                'active_cameras': 0,
                'fps': 0.0,
                'frame_count': 0,
                'last_update': datetime.now().isoformat()
            }
            
            # Try to get additional metrics from pipeline logs
            logs = self.pipeline_controller.get_logs(last_n=100)
            if logs:
                # Check if pipeline is actually processing
                recent_logs = logs[-20:]  # Check last 20 logs
                
                # Look for processing indicators
                processing_indicators = [
                    'frame', 'detection', 'processing', 'event', 'camera',
                    'ppe', 'tracking', 'rule'
                ]
                
                has_processing = any(
                    any(indicator in log.lower() for indicator in processing_indicators)
                    for log in recent_logs
                )
                
                if has_processing:
                    status['processing'] = True
                
                # Parse logs for metrics
                for log in recent_logs:
                    # Extract FPS
                    if 'fps' in log.lower():
                        try:
                            import re
                            fps_match = re.search(r'fps[:\s=]+([\d.]+)', log.lower())
                            if fps_match:
                                status['fps'] = float(fps_match.group(1))
                        except:
                            pass
                    
                    # Extract frame count
                    if 'frame' in log.lower():
                        try:
                            import re
                            frame_match = re.search(r'frame[#\s:]+(\d+)', log.lower())
                            if frame_match:
                                status['frame_count'] = int(frame_match.group(1))
                        except:
                            pass
            
            self._status_cache = status
            self._last_status_check = current_time
            
            return status
            
        except Exception as e:
            logger.error(f"Error getting pipeline status: {e}")
            return {
                'is_running': False,
                'status': 'error',
                'processing': False,
                'active_cameras': 0,
                'fps': 0.0,
                'frame_count': 0,
                'error': str(e)
            }
    
    def is_processing(self) -> bool:
        """Check if pipeline is actively processing"""
        status = self.get_status()
        return status.get('processing', False)
    
    def get_processing_indicator(self) -> Dict:
        """
        Get processing indicator status
        
        Returns:
            Dictionary with:
            - active: bool
            - color: str ('green', 'yellow', 'red')
            - message: str
        """
        status = self.get_status()
        
        if status['is_running'] and status['processing']:
            return {
                'active': True,
                'color': 'green',
                'message': 'Processing'
            }
        elif status['is_running']:
            return {
                'active': False,
                'color': 'yellow',
                'message': 'Running (Idle)'
            }
        else:
            return {
                'active': False,
                'color': 'red',
                'message': 'Stopped'
            }

