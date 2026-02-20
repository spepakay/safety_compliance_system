#!/usr/bin/env python3
"""
Safety Compliance System - Main Entry Point
Command-line interface for starting the safety monitoring system
"""
import argparse
import asyncio
import logging
import sys
from pathlib import Path

from safety_system.core.system import SafetyComplianceSystem

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def parse_args():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description='Safety Compliance System - Industrial Safety Monitoring'
    )

    parser.add_argument(
        '--config',
        type=str,
        default='configs/system_config.yaml',
        help='Path to system configuration file (default: configs/system_config.yaml)'
    )

    parser.add_argument(
        '--cameras',
        type=int,
        default=None,
        help='Number of cameras to monitor (overrides config)'
    )

    parser.add_argument(
        '--mode',
        type=str,
        choices=['edge', 'cloud', 'hybrid'],
        default=None,
        help='Deployment mode (overrides config)'
    )

    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )

    return parser.parse_args()


async def main():
    """Main entry point"""
    args = parse_args()

    # Set logging level
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.debug("Debug logging enabled")

    # Check if config file exists
    config_path = Path(args.config)
    if not config_path.exists():
        logger.error(f"Configuration file not found: {args.config}")
        logger.info("Please create a configuration file or use the default at configs/system_config.yaml")
        sys.exit(1)

    try:
        logger.info("=" * 60)
        logger.info("Safety Compliance System Starting")
        logger.info("=" * 60)
        logger.info(f"Configuration: {args.config}")

        # Initialize the system
        system = SafetyComplianceSystem(str(config_path))

        # Check if there are any cameras configured
        if not hasattr(system, 'cameras') or len(system.cameras) == 0:
            logger.warning("No cameras configured in the system")
            logger.info("Please add cameras to your configuration file or use the API")
            logger.info("Example: system.add_camera('camera1', camera_config)")
            logger.info("\nSystem initialized but not monitoring any cameras")
            logger.info("Add cameras to configs/system_config.yaml to start monitoring")
            return

        # Start the monitoring system
        logger.info(f"Starting monitoring for {len(system.cameras)} camera(s)...")
        await system.start_monitoring()

        logger.info("=" * 60)
        logger.info("System started successfully")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)

    except KeyboardInterrupt:
        logger.info("\nShutdown signal received")

    except FileNotFoundError as e:
        logger.error(f"File not found: {e}")
        logger.error("Please ensure all required files and models are present")
        logger.error("Run: python scripts/download_models.py")
        sys.exit(1)

    except Exception as e:
        logger.error(f"Error starting system: {e}", exc_info=True)
        sys.exit(1)

    finally:
        # Cleanup
        logger.info("Shutting down system...")
        try:
            if 'system' in locals():
                system.stop_monitoring()
                logger.info("System stopped successfully")
        except Exception as e:
            logger.error(f"Error during shutdown: {e}")


def run():
    """Run the async main function"""
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)


if __name__ == '__main__':
    run()
