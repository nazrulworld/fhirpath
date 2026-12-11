# _*_ coding: utf-8 _*_
# pytest only runs hooks that are defined (or imported by name) in a conftest;
# importing the plugin module alone would not register them.
from tests.conformance.plugin import (
    pytest_configure,
    pytest_sessionfinish,
    pytest_terminal_summary,
)

__all__ = ["pytest_configure", "pytest_sessionfinish", "pytest_terminal_summary"]
