"""Compatibility entry point for the component-owned behavioral suites."""
import unittest
from tests.test_understanding import UnderstandingTests
from tests.test_actions import ActionsTests
from tests.test_memory import MemoryTests
from tests.test_integration import IntegrationTests

if __name__=='__main__':
    unittest.main(verbosity=2)
