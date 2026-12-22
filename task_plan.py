"""Compatibility entry point for orbit.planning.task_plan."""
import sys

from orbit.planning import task_plan as _impl
sys.modules[__name__] = _impl
