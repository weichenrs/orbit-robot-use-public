"""Compatibility entry point for orbit.perception.can_pose."""
import sys

from orbit.perception import can_pose as _impl
sys.modules[__name__] = _impl
