"""
Main Gradio Application
Safety Compliance Analysis Dashboard
"""
import logging
import yaml
import os
import gradio as gr
from typing import Optional, Tuple
from datetime import datetime, timedelta
from pathlib import Path

# Import modules
from .database.mongo_client import AlarmMongoClient
from .config.storage import ConfigStorage
from .config.camera_manager import CameraManager
from .pipeline.controller import PipelineController
from .pipeline.kafka_client import KafkaEventMonitor
from .pipeline.cpu_pipeline import CPUPipelineConfig
from .analysis.dashboard import DashboardAnalyzer
from .monitoring.realtime import RealtimeMonitor
from .monitoring.pipeline_status import PipelineStatusMonitor
from .admin.camera_admin import CameraAdmin
from .streaming.frame_streamer import FrameStreamer
from .ui.camera_feed import create_camera_feed_ui
from .ui.pipeline_selector import create_pipeline_selector_ui
from .utils.helpers import parse_datetime, get_default_time_range

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SafetyComplianceApp:
    """
    Main Gradio application for safety compliance analysis
    """
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize application
        
        Args:
            config_path: Path to configuration file
        """
        # Load configuration
        if config_path is None:
            config_path = os.path.join(
                os.path.dirname(__file__),
                'config', 'app_config.yaml'
            )
        
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        
        # Initialize components
        self._init_components()
        
        # Application state
        self.refresh_interval = self.config['app'].get('refresh_interval', 5)
    
    def _init_components(self):
        """Initialize all application components"""
        # MongoDB client (optional - app works without it)
        mongo_config = self.config['mongodb']
        try:
            self.mongo_client = AlarmMongoClient(
                host=mongo_config['host'],
                port=mongo_config['port'],
                db_name=mongo_config['db_name'],
                collection=mongo_config['collection']
            )
            if self.mongo_client and not self.mongo_client.is_connected():
                logger.warning("MongoDB not connected. Dashboard and alarm features will be limited.")
        except Exception as e:
            logger.warning(f"MongoDB connection failed: {e}. App will work in limited mode.")
            # Create a dummy client that won't crash
            self.mongo_client = None
        
        # Camera storage and manager
        storage_config = self.config['camera_storage']
        if storage_config['type'] == 'mongodb' and self.mongo_client and self.mongo_client.is_connected():
            storage = ConfigStorage(
                storage_type='mongodb',
                mongo_client=self.mongo_client
            )
        else:
            # Fallback to file storage if MongoDB not available
            if storage_config['type'] == 'mongodb':
                logger.warning("MongoDB not available, using file storage for cameras")
            storage = ConfigStorage(
                storage_type='file',
                file_path=storage_config.get('file_path')
            )
        
        self.camera_manager = CameraManager(storage)
        self.camera_admin = CameraAdmin(self.camera_manager)
        
        # Pipeline controller
        pipeline_config = self.config['pipeline']
        self.pipeline_controller = PipelineController(
            working_dir=pipeline_config.get('working_dir', '.')
        )
        
        # Kafka monitor
        kafka_config = self.config['kafka']
        self.kafka_monitor = KafkaEventMonitor(
            bootstrap_servers=kafka_config['bootstrap_servers'],
            topic=kafka_config['topic'],
            enabled=kafka_config.get('enabled', True)
        )
        
        # Analysis components (handle None mongo_client gracefully)
        self.dashboard_analyzer = DashboardAnalyzer(self.mongo_client)
        self.realtime_monitor = RealtimeMonitor(self.mongo_client)
        
        # Streaming components
        streaming_config = self.config.get('streaming', {})
        self.frame_streamer = FrameStreamer(
            update_interval=streaming_config.get('update_interval', 0.1),
            max_fps=streaming_config.get('max_fps', 10.0)
        )
        
        # Pipeline status monitor
        self.pipeline_status_monitor = PipelineStatusMonitor(self.pipeline_controller)
        
        # Load existing cameras into streamer
        self._load_cameras_to_streamer()
    
    def _load_cameras_to_streamer(self):
        """Load existing enabled cameras into frame streamer"""
        cameras = self.camera_manager.get_all_cameras()
        for camera in cameras:
            if camera.get('enabled', True):
                self.frame_streamer.add_camera(
                    camera_id=camera['camera_id'],
                    stream_type=camera['stream_type'],
                    stream_path=camera['stream_path']
                )
    
    def create_dashboard_tab(self):
        """Create dashboard tab with charts and statistics"""
        with gr.Tab("Dashboard"):
            # Filters
            with gr.Row():
                camera_filter = gr.Dropdown(
                    label="Camera",
                    choices=["All"] + [c['camera_id'] for c in self.camera_manager.get_all_cameras()],
                    value="All"
                )
                date_from = gr.Textbox(
                    label="From Date",
                    placeholder="YYYY-MM-DD",
                    value=(datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
                )
                date_to = gr.Textbox(
                    label="To Date",
                    placeholder="YYYY-MM-DD",
                    value=datetime.now().strftime("%Y-%m-%d")
                )
                refresh_btn = gr.Button("Refresh", variant="primary")
            
            # Summary statistics
            with gr.Row():
                total_alarms = gr.Number(label="Total Alarms", value=0, interactive=False)
                critical_alarms = gr.Number(label="Critical", value=0, interactive=False)
                high_alarms = gr.Number(label="High", value=0, interactive=False)
                medium_alarms = gr.Number(label="Medium", value=0, interactive=False)
                pending_alarms = gr.Number(label="Pending", value=0, interactive=False)
            
            # Charts
            with gr.Row():
                severity_chart = gr.Plot(label="Severity Distribution")
                type_chart = gr.Plot(label="Alarms by Type")
            
            with gr.Row():
                camera_chart = gr.Plot(label="Alarms by Camera")
                time_series_chart = gr.Plot(label="Alarms Over Time")
            
            # Export buttons
            with gr.Row():
                export_csv_btn = gr.Button("Export to CSV")
                export_json_btn = gr.Button("Export to JSON")
                export_status = gr.Textbox(label="Export Status", interactive=False)
        
        # Event handlers
        def refresh_dashboard(camera, from_date, to_date):
            """Refresh dashboard with filters"""
            try:
                camera_id = None if camera == "All" else camera
                from_dt = parse_datetime(from_date)
                to_dt = parse_datetime(to_date)
                
                # Get statistics
                stats = self.dashboard_analyzer.get_summary_stats(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                
                # Update charts
                severity_fig = self.dashboard_analyzer.create_severity_chart(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                type_fig = self.dashboard_analyzer.create_type_chart(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                camera_fig = self.dashboard_analyzer.create_camera_chart(
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                time_fig = self.dashboard_analyzer.create_time_series_chart(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                
                return (
                    stats['total_alarms'],
                    stats['critical'],
                    stats['high'],
                    stats['medium'],
                    stats['pending'],
                    severity_fig,
                    type_fig,
                    camera_fig,
                    time_fig,
                    "Dashboard refreshed"
                )
            except Exception as e:
                logger.error(f"Error refreshing dashboard: {e}")
                return (None, None, None, None, None, None, None, None, None, f"Error: {e}")
        
        def export_csv(camera, from_date, to_date):
            """Export to CSV"""
            try:
                camera_id = None if camera == "All" else camera
                from_dt = parse_datetime(from_date)
                to_dt = parse_datetime(to_date)
                
                output_path = self.dashboard_analyzer.export_to_csv(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                return f"Exported to: {output_path}"
            except Exception as e:
                return f"Export error: {e}"
        
        def export_json(camera, from_date, to_date):
            """Export to JSON"""
            try:
                camera_id = None if camera == "All" else camera
                from_dt = parse_datetime(from_date)
                to_dt = parse_datetime(to_date)
                
                output_path = self.dashboard_analyzer.export_to_json(
                    camera_id=camera_id,
                    from_timestamp=from_dt,
                    to_timestamp=to_dt
                )
                return f"Exported to: {output_path}"
            except Exception as e:
                return f"Export error: {e}"
        
        refresh_btn.click(
            fn=refresh_dashboard,
            inputs=[camera_filter, date_from, date_to],
            outputs=[total_alarms, critical_alarms, high_alarms, medium_alarms, 
                    pending_alarms, severity_chart, type_chart, camera_chart, 
                    time_series_chart, export_status]
        )
        
        export_csv_btn.click(
            fn=export_csv,
            inputs=[camera_filter, date_from, date_to],
            outputs=[export_status]
        )
        
        export_json_btn.click(
            fn=export_json,
            inputs=[camera_filter, date_from, date_to],
            outputs=[export_status]
        )
    
    def create_realtime_tab(self):
        """Create real-time monitoring tab"""
        with gr.Tab("Real-time Monitor"):
            # Filters
            with gr.Row():
                rt_camera_filter = gr.Dropdown(
                    label="Camera",
                    choices=["All"] + [c['camera_id'] for c in self.camera_manager.get_all_cameras()],
                    value="All"
                )
                rt_severity_filter = gr.Dropdown(
                    label="Severity",
                    choices=["All", "critical", "high", "medium", "low"],
                    value="All"
                )
                rt_type_filter = gr.Dropdown(
                    label="Type",
                    choices=["All", "ppe_violation", "smoke_fire", "unsafe_action"],
                    value="All"
                )
                rt_refresh_btn = gr.Button("Refresh", variant="primary")
                auto_refresh = gr.Checkbox(label="Auto-refresh", value=True)
            
            # Alarm table
            alarm_table = gr.Dataframe(
                label="Recent Alarms",
                headers=["Timestamp", "Camera", "Type", "Severity", "Status", "Summary"],
                interactive=False,
                wrap=True
            )
            
            # Alarm details
            with gr.Row():
                alarm_details = gr.JSON(label="Alarm Details")
                update_status_btn = gr.Button("Update Status")
        
        def refresh_realtime(camera, severity, alert_type):
            """Refresh real-time alarm feed"""
            try:
                camera_id = None if camera == "All" else camera
                severity_filter = None if severity == "All" else severity
                type_filter = None if alert_type == "All" else alert_type
                
                alarms = self.realtime_monitor.get_recent_alarms(
                    limit=100,
                    camera_id=camera_id,
                    severity=severity_filter,
                    alert_type=type_filter
                )
                
                # Format for table
                table_data = []
                for alarm in alarms:
                    table_data.append([
                        alarm['timestamp'],
                        alarm['camera_id'],
                        alarm['alert_type'],
                        alarm['severity'],
                        alarm['status'],
                        alarm['summary']
                    ])
                
                return gr.update(value=table_data)
            except Exception as e:
                logger.error(f"Error refreshing real-time feed: {e}")
                return gr.update(value=[])
        
        rt_refresh_btn.click(
            fn=refresh_realtime,
            inputs=[rt_camera_filter, rt_severity_filter, rt_type_filter],
            outputs=[alarm_table]
        )
    
    def create_admin_tab(self):
        """Create admin tab for camera management"""
        with gr.Tab("Admin"):
            gr.Markdown("## Add New Camera")
            
            # Split into two columns: form on left, video player on right
            with gr.Row():
                with gr.Column(scale=1):
                    with gr.Row():
                        site_name = gr.Textbox(label="Site Name", placeholder="e.g., Warehouse A")
                        camera_name = gr.Textbox(label="Camera Name", placeholder="e.g., Main Entrance")
                    
                    stream_type = gr.Dropdown(
                        label="Stream Type",
                        choices=["local_file", "directory", "rtsp", "http"],
                        value="local_file"
                    )
                    
                    stream_path = gr.Textbox(
                        label="Stream Path/URL",
                        placeholder="Enter file path, directory, or URL"
                    )
                    
                    file_upload = gr.File(
                        label="Upload Video File (for local_file type)",
                        file_types=["video"]
                    )
                    
                    enabled = gr.Checkbox(label="Enabled", value=True)
                    
                    add_camera_btn = gr.Button("Add Camera", variant="primary")
                    add_status = gr.Textbox(label="Status", interactive=False)
                
                # Video player panel on the right
                with gr.Column(scale=1):
                    gr.Markdown("### Video Preview")
                    video_player = gr.Video(
                        label="Uploaded Video",
                        height=400
                    )
                    preview_status = gr.Textbox(
                        label="Preview Status",
                        value="Upload a video file to preview",
                        interactive=False
                    )
            
            gr.Markdown("## Camera List")
            
            camera_list = gr.Dataframe(
                label="Cameras",
                headers=["Camera ID", "Site", "Name", "Type", "Path", "Enabled"],
                interactive=False
            )
            
            with gr.Row():
                delete_camera_id = gr.Textbox(label="Camera ID to Delete")
                delete_btn = gr.Button("Delete Camera", variant="stop")
                delete_status = gr.Textbox(label="Delete Status", interactive=False)
        
        def preview_video(upload_file, s_type, path):
            """Preview uploaded video or video from path"""
            try:
                # Determine video source
                if s_type == 'local_file':
                    video_path = None
                    
                    # Handle uploaded file (can be file object or string path)
                    if upload_file:
                        if hasattr(upload_file, 'name'):
                            video_path = upload_file.name
                        elif isinstance(upload_file, str):
                            video_path = upload_file
                        elif isinstance(upload_file, dict) and 'name' in upload_file:
                            video_path = upload_file['name']
                    
                    # Check uploaded file first
                    if video_path and os.path.exists(video_path) and os.path.isfile(video_path):
                        # Verify it's a video file
                        video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.m4v']
                        if any(video_path.lower().endswith(ext) for ext in video_extensions):
                            return gr.update(value=video_path), "Video loaded successfully"
                        else:
                            return gr.update(value=None), "Uploaded file is not a video file"
                    
                    # Fallback to path if provided
                    elif path and os.path.exists(path) and os.path.isfile(path):
                        # Check if it's a video file
                        video_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.flv', '.wmv', '.m4v']
                        if any(path.lower().endswith(ext) for ext in video_extensions):
                            return gr.update(value=path), "Video loaded from path"
                        else:
                            return gr.update(value=None), "Path is not a video file"
                    else:
                        return gr.update(value=None), "Please upload a file or provide a valid path"
                else:
                    # For other stream types, we can't preview in a video player
                    return gr.update(value=None), f"Preview not available for {s_type} streams"
            except Exception as e:
                logger.error(f"Error previewing video: {e}")
                return gr.update(value=None), f"Preview error: {e}"
        
        def add_camera(site, name, s_type, path, upload, en):
            """Add new camera"""
            try:
                uploaded_path = upload.name if upload else None
                success, message = self.camera_admin.add_camera_from_form(
                    site_name=site,
                    camera_name=name,
                    stream_type=s_type,
                    stream_path=path,
                    uploaded_file=uploaded_path,
                    enabled=en
                )
                
                if success:
                    # Add camera to streamer if enabled
                    if en:
                        camera = self.camera_manager.get_camera(
                            self.camera_manager.get_all_cameras()[-1]['camera_id']
                        )
                        if camera:
                            self.frame_streamer.add_camera(
                                camera_id=camera['camera_id'],
                                stream_type=camera['stream_type'],
                                stream_path=camera['stream_path']
                            )
                
                # Refresh camera list
                cameras = self.camera_admin.get_camera_list()
                camera_data = [[
                    c['camera_id'], c['site_name'], c['camera_name'],
                    c['stream_type'], c['stream_path'], c['enabled']
                ] for c in cameras]
                
                return message, gr.update(value=camera_data)
            except Exception as e:
                logger.error(f"Error adding camera: {e}")
                return f"Error: {e}", gr.update()
        
        def delete_camera(cam_id):
            """Delete camera"""
            try:
                # Remove from streamer first
                self.frame_streamer.remove_camera(cam_id)
                
                success, message = self.camera_admin.delete_camera(cam_id)
                
                # Refresh camera list
                cameras = self.camera_admin.get_camera_list()
                camera_data = [[
                    c['camera_id'], c['site_name'], c['camera_name'],
                    c['stream_type'], c['stream_path'], c['enabled']
                ] for c in cameras]
                
                return message, gr.update(value=camera_data)
            except Exception as e:
                logger.error(f"Error deleting camera: {e}")
                return f"Error: {e}", gr.update()
        
        def load_camera_list():
            """Load camera list"""
            cameras = self.camera_admin.get_camera_list()
            camera_data = [[
                c['camera_id'], c['site_name'], c['camera_name'],
                c['stream_type'], c['stream_path'], c['enabled']
            ] for c in cameras]
            return gr.update(value=camera_data)
        
        # Add event handlers for video preview
        file_upload.change(
            fn=preview_video,
            inputs=[file_upload, stream_type, stream_path],
            outputs=[video_player, preview_status]
        )
        
        stream_path.change(
            fn=preview_video,
            inputs=[file_upload, stream_type, stream_path],
            outputs=[video_player, preview_status]
        )
        
        stream_type.change(
            fn=preview_video,
            inputs=[file_upload, stream_type, stream_path],
            outputs=[video_player, preview_status]
        )
        
        add_camera_btn.click(
            fn=add_camera,
            inputs=[site_name, camera_name, stream_type, stream_path, file_upload, enabled],
            outputs=[add_status, camera_list]
        )
        
        delete_btn.click(
            fn=delete_camera,
            inputs=[delete_camera_id],
            outputs=[delete_status, camera_list]
        )
    
    def create_pipeline_tab(self):
        """Create pipeline control tab"""
        with gr.Tab("Pipeline Control"):
            gr.Markdown("## Pipeline Control")
            
            with gr.Row():
                pipeline_status = gr.Textbox(
                    label="Status",
                    value="Stopped",
                    interactive=False
                )
                start_btn = gr.Button("Start Pipeline", variant="primary")
                stop_btn = gr.Button("Stop Pipeline", variant="stop")
            
            gr.Markdown("## Active Cameras")
            # Initialize with current enabled cameras
            initial_cameras = self.camera_manager.get_cameras_for_pipeline()
            initial_camera_data = [[
                c['camera_id'], c.get('location', ''), c.get('name', ''), c.get('stream_type', 'unknown')
            ] for c in initial_cameras] if initial_cameras else []
            
            active_cameras = gr.Dataframe(
                label="Cameras",
                headers=["Camera ID", "Site", "Name", "Stream Type"],
                interactive=False,
                value=initial_camera_data
            )
            
            gr.Markdown("## Pipeline Logs")
            with gr.Row():
                refresh_logs_btn = gr.Button("Refresh Status & Logs", variant="secondary")
                pipeline_logs = gr.Textbox(
                    label="Recent Logs",
                    lines=15,
                    interactive=False
                )
            
            gr.Markdown("## Kafka Event Statistics")
            kafka_stats = gr.JSON(label="Kafka Stats")
            refresh_kafka_btn = gr.Button("Refresh Kafka Stats")
        
        def start_pipeline():
            """Start pipeline"""
            try:
                # Get enabled cameras
                cameras = self.camera_manager.get_cameras_for_pipeline()
                
                if not cameras:
                    return "No enabled cameras configured", gr.update(), gr.update()
                
                # Generate pipeline config
                config_path = self.config['pipeline']['generated_config_path']
                base_config = self.config['pipeline']['config_path']
                
                CPUPipelineConfig.create_config(
                    base_config_path=base_config,
                    cameras=cameras,
                    output_path=config_path,
                    kafka_enabled=self.config['kafka']['enabled'],
                    kafka_servers=self.config['kafka']['bootstrap_servers'],
                    kafka_topic=self.config['kafka']['topic']
                )
                
                # Start pipeline
                success, message = self.pipeline_controller.start(config_path)
                
                if success:
                    # Start Kafka monitor (will handle errors gracefully)
                    try:
                        self.kafka_monitor.start()
                    except Exception as e:
                        logger.warning(f"Kafka monitor start failed (non-critical): {e}")
                
                # Get status
                status = self.pipeline_controller.get_status()
                status_text = f"Status: {status['status']}"
                
                # Get active cameras
                camera_data = [[
                    c['camera_id'], c.get('location', ''), c.get('name', ''), c['stream_type']
                ] for c in cameras]
                
                return message, status_text, gr.update(value=camera_data)
            except Exception as e:
                logger.error(f"Error starting pipeline: {e}")
                return f"Error: {e}", gr.update(), gr.update()
        
        def stop_pipeline():
            """Stop pipeline"""
            try:
                success, message = self.pipeline_controller.stop()
                
                # Stop Kafka monitor
                self.kafka_monitor.stop()
                
                status = self.pipeline_controller.get_status()
                status_text = f"Status: {status['status']}"
                
                # Get active cameras (even when stopped, show configured cameras)
                cameras = self.camera_manager.get_cameras_for_pipeline()
                camera_data = [[
                    c['camera_id'], c.get('location', ''), c.get('name', ''), c.get('stream_type', 'unknown')
                ] for c in cameras] if cameras else []
                
                return message, status_text, gr.update(value=camera_data)
            except Exception as e:
                logger.error(f"Error stopping pipeline: {e}")
                return f"Error: {e}", gr.update(), gr.update()
        
        def get_pipeline_status():
            """Get pipeline status"""
            status = self.pipeline_controller.get_status()
            logs = self.pipeline_controller.get_logs(last_n=100)
            kafka_stats_data = self.kafka_monitor.get_stats()
            
            status_text = f"Status: {status['status']}"
            if status['status'] == 'error' or status['status'] == 'stopped':
                # Show recent errors
                error_logs = [log for log in logs if 'ERROR' in log or 'Fatal' in log or 'STDERR' in log]
                if error_logs:
                    status_text += f"\n\nRecent Errors:\n" + "\n".join(error_logs[-5:])
            
            logs_text = "\n".join(logs[-30:]) if logs else "No logs available"
            
            return status_text, logs_text, kafka_stats_data
        
        def refresh_kafka():
            """Refresh Kafka statistics"""
            stats = self.kafka_monitor.get_stats()
            return stats
        
        start_btn.click(
            fn=start_pipeline,
            outputs=[pipeline_status, pipeline_status, active_cameras]
        )
        
        stop_btn.click(
            fn=stop_pipeline,
            outputs=[pipeline_status, pipeline_status, active_cameras]
        )
        
        refresh_kafka_btn.click(
            fn=refresh_kafka,
            outputs=[kafka_stats]
        )
        
        refresh_logs_btn.click(
            fn=get_pipeline_status,
            outputs=[pipeline_status, pipeline_logs, kafka_stats]
        )
    
    def create_pipeline_config_tab(self):
        """Create pipeline configuration tab with pipeline selector"""
        with gr.Tab("Pipeline Config"):
            pipeline_selector_ui = create_pipeline_selector_ui(
                self.pipeline_controller,
                None  # config_storage not needed for this UI
            )
    
    def create_camera_feeds_tab(self):
        """Create camera feeds tab"""
        with gr.Tab("Camera Feeds"):
            # Pipeline status
            pipeline_status_display = gr.Textbox(
                label="Pipeline Status",
                value="Pipeline: Stopped",
                interactive=False
            )
            
            # Refresh button
            refresh_btn = gr.Button("Refresh Feeds", variant="primary")
            
            gr.Markdown("## Camera Feeds")
            
            # Camera feeds gallery
            feed_images_output = gr.Gallery(
                label="Camera Feeds",
                show_label=True,
                elem_id="camera_feeds",
                columns=2,
                rows=2,
                height="auto"
            )
            
            # Camera status info
            feed_info_output = gr.Textbox(
                label="Camera Status",
                lines=10,
                interactive=False
            )
        
        def get_camera_feeds():
            """Get all camera feeds as images"""
            cameras = self.camera_manager.get_all_cameras()
            enabled_cameras = [c for c in cameras if c.get('enabled', True)]
            
            if not enabled_cameras:
                return [], "No cameras enabled", "Pipeline: Stopped"
            
            # Get frames from streamer
            frames = self.frame_streamer.get_all_frames(width=640, height=480)
            pipeline_status = self.pipeline_status_monitor.get_status()
            processing_indicator = self.pipeline_status_monitor.get_processing_indicator()
            
            feed_images = []
            feed_info_lines = []
            
            for camera in enabled_cameras:
                camera_id = camera['camera_id']
                camera_name = camera.get('camera_name', camera_id)
                site_name = camera.get('site_name', '')
                
                # Get frame
                frame_bytes = frames.get(camera_id)
                
                if frame_bytes:
                    feed_images.append(frame_bytes)
                else:
                    # Placeholder
                    import io
                    from PIL import Image, ImageDraw
                    img = Image.new('RGB', (640, 480), color='black')
                    draw = ImageDraw.Draw(img)
                    text = f"{camera_name}\nNo feed available"
                    bbox = draw.textbbox((0, 0), text)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    draw.text(((640-text_width)/2, (480-text_height)/2), text, fill='white')
                    buf = io.BytesIO()
                    img.save(buf, format='JPEG')
                    feed_images.append(buf.getvalue())
                
                # Get status
                cam_status = self.frame_streamer.get_camera_status(camera_id)
                
                # Check if this specific camera is being processed by pipeline
                # (This is a simplified check - in reality, you'd need to track per-camera)
                processing_marker = '✓' if pipeline_status['processing'] else '✗'
                if pipeline_status.get('fps', 0) > 0:
                    processing_marker = '✓'  # Pipeline is actively processing
                
                status_line = f"{camera_name} ({site_name}): "
                status_line += f"Status={cam_status['status']}, "
                status_line += f"FPS={cam_status['fps']:.1f}, "
                status_line += f"Pipeline={processing_marker}"
                feed_info_lines.append(status_line)
            
            # Pipeline status message
            pipeline_msg = f"Pipeline: {processing_indicator['message']} ({processing_indicator['color']})"
            if pipeline_status.get('fps', 0) > 0:
                pipeline_msg += f" | FPS: {pipeline_status['fps']:.1f}"
            
            feed_info_text = "\n".join(feed_info_lines) if feed_info_lines else "No cameras"
            
            return feed_images, feed_info_text, pipeline_msg
        
        refresh_btn.click(
            fn=get_camera_feeds,
            outputs=[feed_images_output, feed_info_output, pipeline_status_display]
        )
    
    def launch(self):
        """Launch Gradio application"""
        app_title = self.config['app'].get('title', 'Safety Compliance Analysis Dashboard')
        
        with gr.Blocks(title=app_title, theme=gr.themes.Soft()) as app:
            gr.Markdown(f"# {app_title}")
            gr.Markdown("Comprehensive alarm analysis, real-time monitoring, and camera management")
            
            with gr.Tabs():
                self.create_dashboard_tab()
                self.create_realtime_tab()
                self.create_admin_tab()
                self.create_pipeline_tab()
                self.create_pipeline_config_tab()
                self.create_camera_feeds_tab()
        
        port = self.config['app'].get('port', 7860)
        app.launch(server_name="0.0.0.0", server_port=port, share=False)


def main():
    """Main entry point"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Safety Compliance Gradio App")
    parser.add_argument(
        '--config',
        type=str,
        default=None,
        help='Path to configuration file'
    )
    
    args = parser.parse_args()
    
    app = SafetyComplianceApp(config_path=args.config)
    app.launch()


if __name__ == "__main__":
    main()
