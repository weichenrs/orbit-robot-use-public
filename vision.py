"""Compatibility entry point for orbit.perception.vision."""
import sys

if __name__ == "__main__":
    from runpy import run_module
    run_module("orbit.perception.vision", run_name="__main__", alter_sys=True)
else:
    from orbit.perception import vision as _impl
    sys.modules[__name__] = _impl
