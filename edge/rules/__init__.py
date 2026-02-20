"""
Rules Module
Zone, schedule, proximity rules and the core rule engine
"""

from .zone_rules import Zone, ZoneType, ZoneManager, ZoneViolation
from .schedule_rules import (
    Schedule, TimeWindow, Shift, DayOfWeek, ScheduleManager,
    create_work_hours_schedule, create_24_7_schedule, create_shift_schedule
)
from .proximity_rules import (
    ProximityDetector, ProximityEvent, ProximityAlertLevel,
    ProximityThreshold, ProximityZoneConfig
)
from .cooldown_manager import CooldownManager, CooldownEntry, HierarchicalCooldownManager
from .rule_engine import (
    RuleEngine, Rule, RuleCondition, RuleViolation,
    RuleSeverity, ConditionType, TemporalSmoother
)

__all__ = [
    # Zone rules
    'Zone', 'ZoneType', 'ZoneManager', 'ZoneViolation',
    # Schedule rules
    'Schedule', 'TimeWindow', 'Shift', 'DayOfWeek', 'ScheduleManager',
    'create_work_hours_schedule', 'create_24_7_schedule', 'create_shift_schedule',
    # Proximity rules
    'ProximityDetector', 'ProximityEvent', 'ProximityAlertLevel',
    'ProximityThreshold', 'ProximityZoneConfig',
    # Cooldown manager
    'CooldownManager', 'CooldownEntry', 'HierarchicalCooldownManager',
    # Rule engine
    'RuleEngine', 'Rule', 'RuleCondition', 'RuleViolation',
    'RuleSeverity', 'ConditionType', 'TemporalSmoother'
]
