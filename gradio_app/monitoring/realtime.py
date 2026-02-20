"""
Real-time Monitoring Module
Provides live alarm feed and monitoring
"""
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta

from ..database.mongo_client import AlarmMongoClient
from typing import Optional

logger = logging.getLogger(__name__)


class RealtimeMonitor:
    """
    Real-time alarm monitoring
    """
    
    def __init__(self, mongo_client: Optional[AlarmMongoClient]):
        """
        Initialize real-time monitor
        
        Args:
            mongo_client: MongoDB client instance (can be None)
        """
        self.mongo_client = mongo_client
        self._last_timestamp: Optional[datetime] = None
    
    def get_recent_alarms(self,
                         limit: int = 50,
                         camera_id: Optional[str] = None,
                         severity: Optional[str] = None,
                         alert_type: Optional[str] = None,
                         status: Optional[str] = None) -> List[Dict]:
        """
        Get recent alarms for real-time feed
        
        Args:
            limit: Maximum number of alarms
            camera_id: Filter by camera
            severity: Filter by severity
            alert_type: Filter by type
            status: Filter by status
        
        Returns:
            List of recent alarms
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            return []
        
        alarms = self.mongo_client.get_alarms(
            camera_id=camera_id,
            alert_type=alert_type,
            severity=severity,
            status=status,
            limit=limit,
            sort_by='timestamp',
            sort_order=-1
        )
        
        # Format for display
        formatted = []
        for alarm in alarms:
            formatted.append(self._format_alarm(alarm))
        
        return formatted
    
    def get_new_alarms_since(self,
                            since_timestamp: datetime,
                            camera_id: Optional[str] = None,
                            severity: Optional[str] = None,
                            alert_type: Optional[str] = None) -> List[Dict]:
        """
        Get new alarms since given timestamp
        
        Args:
            since_timestamp: Timestamp to check from
            camera_id: Filter by camera
            severity: Filter by severity
            alert_type: Filter by type
        
        Returns:
            List of new alarms
        """
        alarms = self.mongo_client.get_alarms(
            camera_id=camera_id,
            alert_type=alert_type,
            severity=severity,
            from_timestamp=since_timestamp,
            limit=100,
            sort_by='timestamp',
            sort_order=-1
        )
        
        formatted = []
        for alarm in alarms:
            formatted.append(self._format_alarm(alarm))
        
        return formatted
    
    def get_alarm_count_since(self,
                             since_timestamp: datetime,
                             camera_id: Optional[str] = None,
                             severity: Optional[str] = None) -> int:
        """
        Get count of alarms since timestamp
        
        Returns:
            Alarm count
        """
        alarms = self.mongo_client.get_alarms(
            camera_id=camera_id,
            severity=severity,
            from_timestamp=since_timestamp,
            limit=10000  # Large limit to count all
        )
        
        return len(alarms)
    
    def _format_alarm(self, alarm: Dict) -> Dict:
        """
        Format alarm for display
        
        Args:
            alarm: Raw alarm dictionary
        
        Returns:
            Formatted alarm dictionary
        """
        # Format timestamp
        timestamp = alarm.get('timestamp')
        if isinstance(timestamp, (int, float)):
            dt = datetime.fromtimestamp(timestamp)
            timestamp_str = dt.strftime('%Y-%m-%d %H:%M:%S')
        elif isinstance(timestamp, datetime):
            timestamp_str = timestamp.strftime('%Y-%m-%d %H:%M:%S')
        else:
            timestamp_str = str(timestamp)
        
        # Extract details
        details = alarm.get('details', {})
        
        formatted = {
            'id': alarm.get('_id', ''),
            'timestamp': timestamp_str,
            'camera_id': alarm.get('camera_id', 'N/A'),
            'alert_type': alarm.get('alert_type', 'unknown'),
            'severity': alarm.get('severity', 'medium'),
            'status': alarm.get('status', 'pending'),
            'confidence': alarm.get('confidence', 0.0),
            'notes': alarm.get('notes', ''),
            'details': details
        }
        
        # Add summary
        summary_parts = []
        if formatted['alert_type']:
            summary_parts.append(formatted['alert_type'].replace('_', ' ').title())
        if formatted['camera_id']:
            summary_parts.append(f"Camera: {formatted['camera_id']}")
        formatted['summary'] = ' | '.join(summary_parts)
        
        return formatted
    
    def update_alarm_status(self, alarm_id: str, status: str, notes: Optional[str] = None) -> bool:
        """
        Update alarm status
        
        Args:
            alarm_id: Alarm ID
            status: New status
            notes: Optional notes
        
        Returns:
            Success status
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            return False
        
        return self.mongo_client.update_alarm_status(alarm_id, status, notes)

