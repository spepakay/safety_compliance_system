#!/usr/bin/env python3
"""
Launcher script for Gradio Safety Compliance Application
"""
import sys
import os

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gradio_app.app import main

if __name__ == "__main__":
    main()

