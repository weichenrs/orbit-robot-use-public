"""Compatibility entry point for orbit.simulation.engine."""
import sys

from orbit.simulation import engine as _impl
sys.modules[__name__] = _impl
