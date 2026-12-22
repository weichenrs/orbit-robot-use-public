"""Keep the original unittest target for CI and local scripts."""
from tests.joint_control_cases import JointControlTest

if __name__ == "__main__":
    import unittest
    unittest.main()
