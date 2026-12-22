"""Compatibility entry point for orbit.planning.planner."""
import sys

from orbit.planning import planner as _impl
sys.modules[__name__] = _impl
