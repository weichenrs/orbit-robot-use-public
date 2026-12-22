"""Compatibility entry point for experiments.twin_probe."""
import sys

if __name__ == "__main__":
    from runpy import run_module
    run_module("experiments.twin_probe", run_name="__main__", alter_sys=True)
else:
    from experiments import twin_probe as _impl
    sys.modules[__name__] = _impl
