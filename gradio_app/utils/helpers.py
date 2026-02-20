"""
Utility Helper Functions
"""
import logging
from typing import Optional
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


def parse_datetime(date_str: Optional[str], time_str: Optional[str] = None) -> Optional[datetime]:
    """
    Parse date and time strings to datetime
    
    Args:
        date_str: Date string (YYYY-MM-DD)
        time_str: Time string (HH:MM:SS) - optional
    
    Returns:
        Datetime object or None
    """
    if not date_str:
        return None
    
    try:
        if time_str:
            dt_str = f"{date_str} {time_str}"
            return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
        else:
            return datetime.strptime(date_str, "%Y-%m-%d")
    except Exception as e:
        logger.error(f"Error parsing datetime: {e}")
        return None


def format_timestamp(timestamp) -> str:
    """
    Format timestamp for display
    
    Args:
        timestamp: Timestamp (datetime, float, or int)
    
    Returns:
        Formatted string
    """
    if isinstance(timestamp, datetime):
        return timestamp.strftime("%Y-%m-%d %H:%M:%S")
    elif isinstance(timestamp, (int, float)):
        return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S")
    else:
        return str(timestamp)


def get_default_time_range(days: int = 7) -> tuple[datetime, datetime]:
    """
    Get default time range
    
    Args:
        days: Number of days back
    
    Returns:
        (start_datetime, end_datetime)
    """
    end = datetime.utcnow()
    start = end - timedelta(days=days)
    return start, end

