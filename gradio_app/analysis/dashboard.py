"""
Dashboard Analysis Module
Generates charts and statistics for alarm analysis
"""
import logging
from typing import Dict, List, Optional
from datetime import datetime, timedelta
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px

from ..database.mongo_client import AlarmMongoClient
from typing import Optional

logger = logging.getLogger(__name__)


class DashboardAnalyzer:
    """
    Generates dashboard statistics and charts
    """
    
    def __init__(self, mongo_client: Optional[AlarmMongoClient]):
        """
        Initialize dashboard analyzer
        
        Args:
            mongo_client: MongoDB client instance (can be None)
        """
        self.mongo_client = mongo_client
    
    def get_summary_stats(self,
                          camera_id: Optional[str] = None,
                          from_timestamp: Optional[datetime] = None,
                          to_timestamp: Optional[datetime] = None) -> Dict:
        """
        Get summary statistics
        
        Returns:
            Dictionary with summary statistics
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            return {
                'total_alarms': 0,
                'critical': 0,
                'high': 0,
                'medium': 0,
                'low': 0,
                'pending': 0,
                'confirmed': 0,
                'false_alarms': 0
            }
        
        stats = self.mongo_client.get_statistics(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        
        # Calculate additional metrics
        total = stats.get('total', 0)
        by_severity = stats.get('by_severity', {})
        by_status = stats.get('by_status', {})
        
        summary = {
            'total_alarms': total,
            'critical': by_severity.get('critical', 0),
            'high': by_severity.get('high', 0),
            'medium': by_severity.get('medium', 0),
            'low': by_severity.get('low', 0),
            'pending': by_status.get('pending', 0),
            'confirmed': by_status.get('confirmed', 0),
            'false_alarms': by_status.get('false_alarm', 0)
        }
        
        return summary
    
    def create_severity_chart(self,
                              camera_id: Optional[str] = None,
                              from_timestamp: Optional[datetime] = None,
                              to_timestamp: Optional[datetime] = None) -> go.Figure:
        """
        Create pie chart for alarm severity distribution
        
        Returns:
            Plotly figure
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            fig = go.Figure()
            fig.add_annotation(
                text="MongoDB not connected\nNo data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        stats = self.mongo_client.get_statistics(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        
        by_severity = stats.get('by_severity', {})
        
        if not by_severity:
            # Empty chart
            fig = go.Figure()
            fig.add_annotation(
                text="No data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        labels = list(by_severity.keys())
        values = list(by_severity.values())
        
        # Color mapping
        color_map = {
            'critical': '#dc3545',
            'high': '#fd7e14',
            'medium': '#ffc107',
            'low': '#28a745',
            'info': '#17a2b8'
        }
        colors = [color_map.get(label.lower(), '#6c757d') for label in labels]
        
        fig = go.Figure(data=[go.Pie(
            labels=labels,
            values=values,
            hole=0.3,
            marker=dict(colors=colors)
        )])
        
        fig.update_layout(
            title="Alarm Severity Distribution",
            showlegend=True,
            height=400
        )
        
        return fig
    
    def create_type_chart(self,
                         camera_id: Optional[str] = None,
                         from_timestamp: Optional[datetime] = None,
                         to_timestamp: Optional[datetime] = None) -> go.Figure:
        """
        Create bar chart for alarm types
        
        Returns:
            Plotly figure
        """
        stats = self.mongo_client.get_statistics(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        
        by_type = stats.get('by_type', {})
        
        if not by_type:
            fig = go.Figure()
            fig.add_annotation(
                text="No data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        # Sort by count
        sorted_types = sorted(by_type.items(), key=lambda x: x[1], reverse=True)
        types = [t[0] for t in sorted_types]
        counts = [t[1] for t in sorted_types]
        
        fig = go.Figure(data=[go.Bar(
            x=types,
            y=counts,
            marker_color='#007bff'
        )])
        
        fig.update_layout(
            title="Alarms by Type",
            xaxis_title="Alarm Type",
            yaxis_title="Count",
            height=400
        )
        
        return fig
    
    def create_camera_chart(self,
                           from_timestamp: Optional[datetime] = None,
                           to_timestamp: Optional[datetime] = None) -> go.Figure:
        """
        Create bar chart for alarms by camera
        
        Returns:
            Plotly figure
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            fig = go.Figure()
            fig.add_annotation(
                text="MongoDB not connected\nNo data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        stats = self.mongo_client.get_statistics(
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        
        by_camera = stats.get('by_camera', {})
        
        if not by_camera:
            fig = go.Figure()
            fig.add_annotation(
                text="No data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        # Sort by count
        sorted_cameras = sorted(by_camera.items(), key=lambda x: x[1], reverse=True)
        cameras = [c[0] for c in sorted_cameras]
        counts = [c[1] for c in sorted_cameras]
        
        fig = go.Figure(data=[go.Bar(
            x=cameras,
            y=counts,
            marker_color='#28a745'
        )])
        
        fig.update_layout(
            title="Alarms by Camera",
            xaxis_title="Camera ID",
            yaxis_title="Count",
            height=400
        )
        
        return fig
    
    def create_time_series_chart(self,
                                camera_id: Optional[str] = None,
                                from_timestamp: Optional[datetime] = None,
                                to_timestamp: Optional[datetime] = None) -> go.Figure:
        """
        Create time series chart for alarms over time
        
        Returns:
            Plotly figure
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            fig = go.Figure()
            fig.add_annotation(
                text="MongoDB not connected\nNo data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        stats = self.mongo_client.get_statistics(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp
        )
        
        time_series = stats.get('time_series', [])
        
        if not time_series:
            fig = go.Figure()
            fig.add_annotation(
                text="No data available",
                xref="paper", yref="paper",
                x=0.5, y=0.5, showarrow=False
            )
            return fig
        
        # Extract timestamps and counts
        timestamps = []
        counts = []
        
        for item in time_series:
            ts = item.get('_id')
            if isinstance(ts, datetime):
                timestamps.append(ts)
            elif isinstance(ts, str):
                timestamps.append(datetime.fromisoformat(ts))
            else:
                continue
            counts.append(item.get('count', 0))
        
        fig = go.Figure(data=[go.Scatter(
            x=timestamps,
            y=counts,
            mode='lines+markers',
            line=dict(color='#dc3545', width=2),
            marker=dict(size=6)
        )])
        
        fig.update_layout(
            title="Alarms Over Time",
            xaxis_title="Time",
            yaxis_title="Alarm Count",
            height=400,
            hovermode='x unified'
        )
        
        return fig
    
    def export_to_csv(self,
                     camera_id: Optional[str] = None,
                     from_timestamp: Optional[datetime] = None,
                     to_timestamp: Optional[datetime] = None,
                     output_path: Optional[str] = None) -> str:
        """
        Export alarms to CSV
        
        Returns:
            Path to exported CSV file
        """
        if not self.mongo_client or not self.mongo_client.is_connected():
            raise ValueError("MongoDB not connected. Cannot export alarms.")
        
        alarms = self.mongo_client.get_alarms(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
            limit=10000  # Large limit for export
        )
        
        if not alarms:
            raise ValueError("No alarms to export")
        
        # Convert to DataFrame
        df = pd.DataFrame(alarms)
        
        # Format timestamps
        if 'timestamp' in df.columns:
            df['timestamp'] = pd.to_datetime(df['timestamp'], unit='s', errors='coerce')
        
        if output_path is None:
            import tempfile
            output_path = tempfile.mktemp(suffix='.csv')
        
        df.to_csv(output_path, index=False)
        logger.info(f"Exported {len(alarms)} alarms to {output_path}")
        
        return output_path
    
    def export_to_json(self,
                      camera_id: Optional[str] = None,
                      from_timestamp: Optional[datetime] = None,
                      to_timestamp: Optional[datetime] = None,
                      output_path: Optional[str] = None) -> str:
        """
        Export alarms to JSON
        
        Returns:
            Path to exported JSON file
        """
        import json
        
        if not self.mongo_client or not self.mongo_client.is_connected():
            raise ValueError("MongoDB not connected. Cannot export alarms.")
        
        alarms = self.mongo_client.get_alarms(
            camera_id=camera_id,
            from_timestamp=from_timestamp,
            to_timestamp=to_timestamp,
            limit=10000
        )
        
        if not alarms:
            raise ValueError("No alarms to export")
        
        if output_path is None:
            import tempfile
            output_path = tempfile.mktemp(suffix='.json')
        
        with open(output_path, 'w') as f:
            json.dump(alarms, f, indent=2, default=str)
        
        logger.info(f"Exported {len(alarms)} alarms to {output_path}")
        
        return output_path

