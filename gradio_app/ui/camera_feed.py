"""
Camera Feed UI Components
Gradio components for displaying camera feeds
"""
import logging
import gradio as gr
from typing import Dict, Optional, List
import time

logger = logging.getLogger(__name__)


def create_camera_feed_ui(frame_streamer, pipeline_status_monitor, camera_manager):
    """
    Create camera feed UI components
    
    Args:
        frame_streamer: FrameStreamer instance
        pipeline_status_monitor: PipelineStatusMonitor instance
        camera_manager: CameraManager instance
    
    Returns:
        Gradio components
    """
    
    def get_camera_feeds():
        """Get all camera feeds as images"""
        cameras = camera_manager.get_all_cameras()
        enabled_cameras = [c for c in cameras if c.get('enabled', True)]
        
        if not enabled_cameras:
            return [], "No cameras enabled"
        
        # Get frames from streamer
        frames = frame_streamer.get_all_frames(width=640, height=480)
        pipeline_status = pipeline_status_monitor.get_status()
        processing_indicator = pipeline_status_monitor.get_processing_indicator()
        
        feed_images = []
        feed_info = []
        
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
                from PIL import Image, ImageDraw, ImageFont
                img = Image.new('RGB', (640, 480), color='black')
                draw = ImageDraw.Draw(img)
                text = f"{camera_name}\nNo feed available"
                draw.text((320, 240), text, fill='white', anchor='mm')
                buf = io.BytesIO()
                img.save(buf, format='JPEG')
                feed_images.append(buf.getvalue())
            
            # Get status
            cam_status = frame_streamer.get_camera_status(camera_id)
            status_text = f"{camera_name} ({site_name})\n"
            status_text += f"Status: {cam_status['status']}\n"
            status_text += f"FPS: {cam_status['fps']:.1f}\n"
            status_text += f"Processing: {'✓' if pipeline_status['processing'] else '✗'}"
            
            feed_info.append(status_text)
        
        # Pipeline status message
        pipeline_msg = f"Pipeline: {processing_indicator['message']} ({processing_indicator['color']})"
        if pipeline_status.get('fps', 0) > 0:
            pipeline_msg += f" | FPS: {pipeline_status['fps']:.1f}"
        
        return feed_images, feed_info, pipeline_msg
    
    def refresh_feeds():
        """Refresh camera feeds"""
        return get_camera_feeds()
    
    # UI Components
    with gr.Column():
        # Pipeline status
        pipeline_status_display = gr.Textbox(
            label="Pipeline Status",
            value="Pipeline: Stopped",
            interactive=False
        )
        
        # Refresh button
        refresh_btn = gr.Button("Refresh Feeds", variant="primary")
        
        # Camera feeds grid
        gr.Markdown("## Camera Feeds")
        
        # Dynamic feed display
        feed_images_output = gr.Gallery(
            label="Camera Feeds",
            show_label=True,
            elem_id="camera_feeds",
            columns=2,
            rows=2,
            height="auto"
        )
        
        feed_info_output = gr.Textbox(
            label="Camera Status",
            lines=10,
            interactive=False
        )
    
    # Event handlers
    refresh_btn.click(
        fn=refresh_feeds,
        outputs=[feed_images_output, feed_info_output, pipeline_status_display]
    )
    
    # Auto-refresh (using timer would be better, but Gradio 4.x supports this)
    return {
        'refresh_fn': refresh_feeds,
        'components': {
            'feed_images': feed_images_output,
            'feed_info': feed_info_output,
            'pipeline_status': pipeline_status_display,
            'refresh_btn': refresh_btn
        }
    }

