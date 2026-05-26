"""
Schedule Rules Module
Time-based rule enforcement with time windows and shifts
"""
import logging
from datetime import datetime, time, timedelta
from typing import List, Dict, Optional, Set
from dataclasses import dataclass, field
from enum import Enum

logger = logging.getLogger(__name__)


class DayOfWeek(int, Enum):
    """Days of the week"""
    MONDAY = 0
    TUESDAY = 1
    WEDNESDAY = 2
    THURSDAY = 3
    FRIDAY = 4
    SATURDAY = 5
    SUNDAY = 6


@dataclass
class TimeWindow:
    """A time window within a day"""
    start_time: time
    end_time: time
    days: List[DayOfWeek] = field(default_factory=lambda: list(DayOfWeek))

    def is_active(self, dt: datetime) -> bool:
        """Check if the time window is active at given datetime"""
        # Check day of week
        if DayOfWeek(dt.weekday()) not in self.days:
            return False

        # Check time
        current_time = dt.time()

        # Handle overnight windows (e.g., 22:00 - 06:00)
        if self.start_time <= self.end_time:
            return self.start_time <= current_time <= self.end_time
        else:
            # Overnight: either after start OR before end
            return current_time >= self.start_time or current_time <= self.end_time


@dataclass
class Schedule:
    """A schedule with multiple time windows"""
    id: str
    name: str
    time_windows: List[TimeWindow] = field(default_factory=list)
    timezone: str = 'UTC'
    enabled: bool = True
    description: Optional[str] = None

    # Exception dates (holidays, special events)
    exception_dates: List[datetime] = field(default_factory=list)
    exception_active: bool = False  # If True, rules ARE active on exception dates

    def is_active(self, dt: Optional[datetime] = None) -> bool:
        """
        Check if schedule is currently active

        Args:
            dt: Datetime to check (defaults to now)

        Returns:
            True if schedule is active
        """
        if not self.enabled:
            return False

        if dt is None:
            dt = datetime.now()

        # Check exception dates
        for exc_date in self.exception_dates:
            if dt.date() == exc_date.date():
                return self.exception_active

        # Check time windows
        for window in self.time_windows:
            if window.is_active(dt):
                return True

        return False


@dataclass
class Shift:
    """A work shift with associated schedules"""
    id: str
    name: str
    schedule: Schedule
    supervisor: Optional[str] = None
    ppe_requirements: List[str] = field(default_factory=list)
    active_zones: List[str] = field(default_factory=list)


class ScheduleManager:
    """
    Manages schedules and time-based rule enforcement
    """

    def __init__(self,
                 schedules: Optional[List[Schedule]] = None,
                 shifts: Optional[List[Shift]] = None,
                 default_timezone: str = 'UTC'):
        """
        Initialize schedule manager

        Args:
            schedules: List of schedule definitions
            shifts: List of shift definitions
            default_timezone: Default timezone for schedules
        """
        self.schedules: Dict[str, Schedule] = {}
        self.shifts: Dict[str, Shift] = {}
        self.default_timezone = default_timezone

        if schedules:
            for schedule in schedules:
                self.schedules[schedule.id] = schedule

        if shifts:
            for shift in shifts:
                self.shifts[shift.id] = shift

        logger.info(f"Schedule manager initialized ({len(self.schedules)} schedules, {len(self.shifts)} shifts)")

    def add_schedule(self, schedule: Schedule):
        """Add or update a schedule"""
        self.schedules[schedule.id] = schedule
        logger.info(f"Schedule added/updated: {schedule.id}")

    def remove_schedule(self, schedule_id: str):
        """Remove a schedule"""
        if schedule_id in self.schedules:
            del self.schedules[schedule_id]
            logger.info(f"Schedule removed: {schedule_id}")

    def add_shift(self, shift: Shift):
        """Add or update a shift"""
        self.shifts[shift.id] = shift
        logger.info(f"Shift added/updated: {shift.id}")

    def is_schedule_active(self,
                          schedule_id: str,
                          dt: Optional[datetime] = None) -> bool:
        """Check if a schedule is currently active"""
        schedule = self.schedules.get(schedule_id)
        if schedule is None:
            logger.warning(f"Schedule not found: {schedule_id}")
            return True  # Default to active if schedule not found

        return schedule.is_active(dt)

    def get_active_schedules(self, dt: Optional[datetime] = None) -> List[Schedule]:
        """Get all currently active schedules"""
        return [s for s in self.schedules.values() if s.is_active(dt)]

    def get_active_shifts(self, dt: Optional[datetime] = None) -> List[Shift]:
        """Get all currently active shifts"""
        return [s for s in self.shifts.values() if s.schedule.is_active(dt)]

    def get_current_shift(self, dt: Optional[datetime] = None) -> Optional[Shift]:
        """Get the primary current shift (first active)"""
        active_shifts = self.get_active_shifts(dt)
        return active_shifts[0] if active_shifts else None

    def get_shift_ppe_requirements(self, dt: Optional[datetime] = None) -> Set[str]:
        """Get PPE requirements for current shift"""
        shift = self.get_current_shift(dt)
        if shift:
            return set(shift.ppe_requirements)
        return set()

    def get_active_zones_for_shift(self, dt: Optional[datetime] = None) -> List[str]:
        """Get active zone IDs for current shift"""
        shift = self.get_current_shift(dt)
        if shift:
            return shift.active_zones
        return []

    def should_enforce_rule(self,
                           rule_schedule_id: Optional[str],
                           dt: Optional[datetime] = None) -> bool:
        """
        Check if a rule should be enforced based on its schedule

        Args:
            rule_schedule_id: Schedule ID associated with the rule (None = always active)
            dt: Datetime to check

        Returns:
            True if rule should be enforced
        """
        if rule_schedule_id is None:
            return True  # No schedule means always active

        return self.is_schedule_active(rule_schedule_id, dt)

    def add_exception_date(self, schedule_id: str, date: datetime, active: bool = False):
        """
        Add an exception date to a schedule

        Args:
            schedule_id: Schedule to modify
            date: Exception date
            active: If True, rules ARE active on this date; if False, rules are NOT active
        """
        schedule = self.schedules.get(schedule_id)
        if schedule:
            schedule.exception_dates.append(date)
            schedule.exception_active = active
            logger.info(f"Exception date added to {schedule_id}: {date.date()}")

    def get_next_schedule_change(self,
                                schedule_id: str,
                                from_dt: Optional[datetime] = None,
                                max_hours: int = 24) -> Optional[datetime]:
        """
        Find next time the schedule changes state

        Args:
            schedule_id: Schedule to check
            from_dt: Starting datetime
            max_hours: Maximum hours to look ahead

        Returns:
            Datetime of next state change, or None if not found
        """
        schedule = self.schedules.get(schedule_id)
        if schedule is None:
            return None

        if from_dt is None:
            from_dt = datetime.now()

        current_state = schedule.is_active(from_dt)
        check_dt = from_dt

        # Check every 15 minutes for next 24 hours
        for _ in range(max_hours * 4):
            check_dt += timedelta(minutes=15)
            if schedule.is_active(check_dt) != current_state:
                return check_dt

        return None

    def to_dict(self) -> Dict:
        """Export to dictionary"""
        return {
            'default_timezone': self.default_timezone,
            'schedules': {
                sid: {
                    'id': s.id,
                    'name': s.name,
                    'time_windows': [
                        {
                            'start_time': tw.start_time.isoformat(),
                            'end_time': tw.end_time.isoformat(),
                            'days': [d.value for d in tw.days]
                        }
                        for tw in s.time_windows
                    ],
                    'timezone': s.timezone,
                    'enabled': s.enabled,
                    'description': s.description,
                    'exception_dates': [d.isoformat() for d in s.exception_dates],
                    'exception_active': s.exception_active
                }
                for sid, s in self.schedules.items()
            },
            'shifts': {
                sid: {
                    'id': s.id,
                    'name': s.name,
                    'schedule_id': s.schedule.id,
                    'supervisor': s.supervisor,
                    'ppe_requirements': s.ppe_requirements,
                    'active_zones': s.active_zones
                }
                for sid, s in self.shifts.items()
            }
        }

    @classmethod
    def from_dict(cls, data: Dict) -> 'ScheduleManager':
        """Create from dictionary"""
        schedules = []
        for sid, sdata in data.get('schedules', {}).items():
            time_windows = []
            for tw in sdata.get('time_windows', []):
                time_windows.append(TimeWindow(
                    start_time=time.fromisoformat(tw['start_time']),
                    end_time=time.fromisoformat(tw['end_time']),
                    days=[DayOfWeek(d) for d in tw.get('days', list(range(7)))]
                ))

            exception_dates = []
            for exc in sdata.get('exception_dates', []):
                if isinstance(exc, str):
                    exception_dates.append(datetime.fromisoformat(exc))

            schedules.append(Schedule(
                id=sdata['id'],
                name=sdata['name'],
                time_windows=time_windows,
                timezone=sdata.get('timezone', 'UTC'),
                enabled=sdata.get('enabled', True),
                description=sdata.get('description'),
                exception_dates=exception_dates,
                exception_active=sdata.get('exception_active', False)
            ))

        # Build schedule lookup
        schedule_map = {s.id: s for s in schedules}

        shifts = []
        for sid, sdata in data.get('shifts', {}).items():
            schedule_id = sdata.get('schedule_id')
            schedule = schedule_map.get(schedule_id)
            if schedule:
                shifts.append(Shift(
                    id=sdata['id'],
                    name=sdata['name'],
                    schedule=schedule,
                    supervisor=sdata.get('supervisor'),
                    ppe_requirements=sdata.get('ppe_requirements', []),
                    active_zones=sdata.get('active_zones', [])
                ))

        return cls(
            schedules=schedules,
            shifts=shifts,
            default_timezone=data.get('default_timezone', 'UTC')
        )


def create_work_hours_schedule(
    schedule_id: str = 'work_hours',
    name: str = 'Standard Work Hours',
    start_hour: int = 8,
    end_hour: int = 17,
    work_days: List[DayOfWeek] = None
) -> Schedule:
    """
    Convenience function to create standard work hours schedule

    Args:
        schedule_id: Schedule identifier
        name: Display name
        start_hour: Work start hour (24h)
        end_hour: Work end hour (24h)
        work_days: Working days (default: Mon-Fri)

    Returns:
        Schedule object
    """
    if work_days is None:
        work_days = [DayOfWeek.MONDAY, DayOfWeek.TUESDAY, DayOfWeek.WEDNESDAY,
                    DayOfWeek.THURSDAY, DayOfWeek.FRIDAY]

    return Schedule(
        id=schedule_id,
        name=name,
        time_windows=[
            TimeWindow(
                start_time=time(start_hour, 0),
                end_time=time(end_hour, 0),
                days=work_days
            )
        ],
        enabled=True
    )


def create_24_7_schedule(schedule_id: str = 'always', name: str = '24/7 Schedule') -> Schedule:
    """Create a schedule that is always active"""
    return Schedule(
        id=schedule_id,
        name=name,
        time_windows=[
            TimeWindow(
                start_time=time(0, 0),
                end_time=time(23, 59, 59),
                days=list(DayOfWeek)
            )
        ],
        enabled=True
    )


def create_shift_schedule(
    schedule_id: str,
    name: str,
    shift_start: time,
    shift_end: time,
    days: List[DayOfWeek] = None
) -> Schedule:
    """
    Create a shift schedule

    Args:
        schedule_id: Schedule identifier
        name: Shift name
        shift_start: Shift start time
        shift_end: Shift end time
        days: Days the shift operates

    Returns:
        Schedule object
    """
    if days is None:
        days = list(DayOfWeek)

    return Schedule(
        id=schedule_id,
        name=name,
        time_windows=[
            TimeWindow(
                start_time=shift_start,
                end_time=shift_end,
                days=days
            )
        ],
        enabled=True
    )
