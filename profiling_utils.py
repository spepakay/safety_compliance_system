"""
Stub for profiling_utils — satisfies the import in edge/app/main.py when the
real profiling module is not present (e.g. inside the Docker container).
All functions are no-ops so the safety pipeline runs normally without profiling.
"""
import functools


def init_csv(*args, **kwargs):
    pass


def profile(func=None, *, label=None):
    """No-op decorator."""
    if func is None:
        return lambda f: f
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)
    return wrapper
