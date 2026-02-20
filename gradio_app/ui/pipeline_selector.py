"""
Pipeline Selector UI Component
Allows users to select between safety and food inspection pipelines
"""
import logging
import yaml
import gradio as gr
from pathlib import Path
from typing import Tuple, Optional

logger = logging.getLogger(__name__)


def create_pipeline_selector_ui(pipeline_controller, config_storage):
    """Create UI for pipeline type selection"""
    
    def update_pipeline_type(pipeline_type: str, config_path: str) -> Tuple[str, str]:
        """Update pipeline type in config"""
        try:
            if not config_path or not Path(config_path).exists():
                return f"Error: Config file not found: {config_path}", config_path
            
            # Load config
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            # Update pipeline type
            if 'pipeline' not in config:
                config['pipeline'] = {}
            config['pipeline']['type'] = pipeline_type
            
            # Save config
            with open(config_path, 'w') as f:
                yaml.dump(config, f, default_flow_style=False, sort_keys=False)
            
            logger.info(f"Pipeline type updated to: {pipeline_type} in {config_path}")
            return f"✅ Pipeline type updated to: {pipeline_type}", config_path
        except Exception as e:
            error_msg = f"Error updating pipeline type: {e}"
            logger.error(error_msg)
            return f"❌ {error_msg}", config_path
    
    def get_current_pipeline_type(config_path: str) -> str:
        """Get current pipeline type from config"""
        try:
            if not config_path or not Path(config_path).exists():
                return 'safety'
            
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            return config.get('pipeline', {}).get('type', 'safety')
        except Exception as e:
            logger.error(f"Error reading pipeline type: {e}")
            return 'safety'
    
    def load_config_info(config_path: str) -> Tuple[str, str, str]:
        """Load and display config information"""
        try:
            if not config_path or not Path(config_path).exists():
                return 'safety', f"Config file not found: {config_path}", ""
            
            with open(config_path, 'r') as f:
                config = yaml.safe_load(f)
            
            current_type = config.get('pipeline', {}).get('type', 'safety')
            
            # Get pipeline-specific info
            info_lines = [f"Current Pipeline: {current_type.upper()}"]
            
            if current_type == 'food_inspection':
                food_config = config.get('food_inspection', {})
                info_lines.append(f"Hand Detection: {'Enabled' if food_config.get('hand_detection', {}).get('enabled') else 'Disabled'}")
                info_lines.append(f"Food Detection: {'Enabled' if food_config.get('food_detection', {}).get('enabled') else 'Disabled'}")
                info_lines.append(f"Glove Detection: {'Enabled' if food_config.get('glove_detection', {}).get('enabled') else 'Disabled'}")
            else:
                det_config = config.get('detection', {})
                info_lines.append(f"PPE Detection: {'Enabled' if det_config.get('enable_ppe') else 'Disabled'}")
                info_lines.append(f"Vehicle Detection: {'Enabled' if det_config.get('enable_vehicle') else 'Disabled'}")
                info_lines.append(f"Smoke/Fire Detection: {'Enabled' if det_config.get('enable_smoke_fire') else 'Disabled'}")
            
            info_text = "\n".join(info_lines)
            return current_type, info_text, config_path
        except Exception as e:
            error_msg = f"Error loading config: {e}"
            logger.error(error_msg)
            return 'safety', error_msg, config_path
    
    with gr.Blocks() as pipeline_ui:
        gr.Markdown("## Pipeline Configuration")
        gr.Markdown("Select the pipeline type: **Safety Compliance** or **Food Inspection**")
        
        with gr.Row():
            with gr.Column(scale=2):
                config_path_input = gr.Textbox(
                    label="Config File Path",
                    value="configs/edge/example_edge_config.yaml",
                    interactive=True,
                    placeholder="Path to edge configuration YAML file"
                )
                
                pipeline_type_dropdown = gr.Dropdown(
                    choices=["safety", "food_inspection"],
                    label="Pipeline Type",
                    value="safety",
                    interactive=True,
                    info="Select 'safety' for safety compliance or 'food_inspection' for food process inspection"
                )
                
                update_btn = gr.Button("Update Pipeline Type", variant="primary", size="lg")
                
            with gr.Column(scale=1):
                refresh_btn = gr.Button("Refresh Config Info", variant="secondary")
                config_info_output = gr.Textbox(
                    label="Current Configuration",
                    lines=10,
                    interactive=False
                )
        
        status_output = gr.Textbox(
            label="Status",
            interactive=False,
            lines=2
        )
        
        # Load initial config info
        initial_type, initial_info, _ = load_config_info("configs/edge/example_edge_config.yaml")
        pipeline_type_dropdown.value = initial_type
        config_info_output.value = initial_info
        
        # Event handlers
        update_btn.click(
            fn=update_pipeline_type,
            inputs=[pipeline_type_dropdown, config_path_input],
            outputs=[status_output, config_path_input]
        ).then(
            fn=load_config_info,
            inputs=[config_path_input],
            outputs=[pipeline_type_dropdown, config_info_output, config_path_input]
        )
        
        refresh_btn.click(
            fn=load_config_info,
            inputs=[config_path_input],
            outputs=[pipeline_type_dropdown, config_info_output, config_path_input]
        )
        
        config_path_input.change(
            fn=load_config_info,
            inputs=[config_path_input],
            outputs=[pipeline_type_dropdown, config_info_output, config_path_input]
        )
    
    return pipeline_ui

