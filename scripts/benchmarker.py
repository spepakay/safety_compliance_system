#!/usr/bin/env python3
"""
Benchmarker Script
Runs the Safety Compliance System edge node with Scalene profiling enabled.
"""
import os
import sys
import argparse
import subprocess
import signal
import time
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.append(str(PROJECT_ROOT))
venv_python = PROJECT_ROOT / ".venv" / "bin" / "python3"
if not venv_python.exists():
    venv_python = sys.executable

def run_scalene(args, cmd_args):
    """Run with Scalene"""
    print(f"Starting Scalene with duration {args.duration}s...")
    
    # Construct command
    # We use --cli to get text output as well for immediate verification
    # We profile specific files if possible, but default to all for full context.
    # To focus on specific components as requested:
    # edge/detectors/*, edge/tracking/*
    
    cmd = [
        str(venv_python),
        "-m", "scalene", "run",
        "--outfile", "scalene_profile.json",
        "-m", "edge.app.main",
    ] + cmd_args
    
    print(f"Executing: {' '.join(cmd)}")
    
    try:
        # Start process
        process = subprocess.Popen(cmd, cwd=PROJECT_ROOT)
        
        # Wait for duration
        if args.duration > 0:
            time.sleep(args.duration)
            print(f"Duration {args.duration}s reached. Stopping...")
            process.send_signal(signal.SIGINT)
        
        process.wait()
        print(f"Profiling complete.")
        
        # View results in CLI
        view_cmd = [str(venv_python), "-m", "scalene", "view", "--cli", "scalene_profile.json"]
        print(f"Viewing results: {' '.join(view_cmd)}")
        subprocess.run(view_cmd, cwd=PROJECT_ROOT)
        
    except KeyboardInterrupt:
        print("Interrupted by user. Stopping...")
        process.send_signal(signal.SIGINT)
        process.wait()

def main():
    parser = argparse.ArgumentParser(description="Run Safety Compliance System with Scalene")
    parser.add_argument("--tool", choices=["scalene"], default="scalene",
                        help="Profiler to use")
    parser.add_argument("--duration", type=float, default=20.0,
                        help="Duration to run in seconds (default: 20)")
    parser.add_argument("--config", default="configs/edge/example_edge_config.yaml",
                        help="Path to config file")
    
    # Parse known args, pass the rest to the application
    args, unknown = parser.parse_known_args()
    
    # Prepare app arguments
    app_args = ["--config", args.config] + unknown
    
    if args.tool == "scalene":
        run_scalene(args, app_args)

if __name__ == "__main__":
    main()
