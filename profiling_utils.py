import time
import threading
import tracemalloc
import csv
import os
import psutil
import atexit
from collections import defaultdict
from functools import wraps

process = psutil.Process(os.getpid())
LOCK = threading.Lock()
CSV_FILE = "profiling_results.csv"

# Global dictionary to store profiling stats
# Key: function_name, Value: List of tuples (wall_time, py_current, py_peak, rss_delta)
_PROFILE_STATS = defaultdict(list)


def init_csv():
    # Only write header if we are starting fresh/overwriting? 
    # For averages, we write at the end. 
    # But checking if file exists is good practice if we want to support append mode.
    # However, the requirement is to "write only average entries".
    pass


def format_size(size_bytes):
    kb = size_bytes / 1024
    if abs(kb) > 1024:
        return f"{kb / 1024:.2f} MB"
    return f"{kb:.2f} KB"


def format_time(seconds):
    if seconds >= 1.0:
        return f"{seconds:.4f} s"
    if seconds >= 0.001:
        return f"{seconds * 1000:.2f} ms"
    return f"{seconds * 1000 * 1000:.2f} µs"


def save_profiling_averages():
    """Calculate averages and save to CSV at exit"""
    with LOCK:
        # Check if file exists to determine if we need a header
        file_exists = os.path.exists(CSV_FILE)
        
        with open(CSV_FILE, "a", newline="") as f:
            writer = csv.writer(f)
            
            # Write header if file is new
            # If we are appending to an existing file from a previous run (without averages),
            # the columns will mismatch. 
            # Ideally, the user should clear the file, but let's be robust.
            if not file_exists or os.path.getsize(CSV_FILE) == 0:
                writer.writerow([
                    "function",
                    "call_count",
                    "avg_wall_time",
                    "avg_py_current",
                    "avg_py_peak",
                    "avg_rss_delta"
                ])
            
            for func_name, stats in _PROFILE_STATS.items():
                if not stats:
                    continue
                
                count = len(stats)
                total_wall = sum(s[0] for s in stats)
                total_py_current = sum(s[1] for s in stats)
                total_py_peak = sum(s[2] for s in stats)
                total_rss = sum(s[3] for s in stats)
                
                avg_wall = total_wall / count
                avg_py_current = total_py_current / count
                avg_py_peak = total_py_peak / count
                avg_rss = total_rss / count
                
                writer.writerow([
                    func_name,
                    count,
                    format_time(avg_wall),
                    format_size(avg_py_current),
                    format_size(avg_py_peak),
                    format_size(avg_rss)
                ])

# Register the exit handler
atexit.register(save_profiling_averages)


def profile(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        tid = threading.get_ident()

        rss_before = process.memory_info().rss
        tracemalloc.start()
        start = time.perf_counter()

        result = func(*args, **kwargs)

        end = time.perf_counter()
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        rss_after = process.memory_info().rss
        
        # Store raw stats in memory
        with LOCK:
            _PROFILE_STATS[func.__name__].append((
                end - start,
                current,
                peak,
                rss_after - rss_before
            ))

        return result

    return wrapper
