"""Keep the original unittest target for CI and local scripts."""
from tests.transport_cases import TransportTest, reply

if __name__ == "__main__":
    import unittest
    unittest.main()
