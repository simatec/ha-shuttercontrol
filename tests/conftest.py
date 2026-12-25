"""Common fixtures of all tests."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True, scope="session")
def mock_bluetooth_adapters() -> None:
    """Replace the bluetooth mocks of the test plugin, which only fit to one version of habluetooth."""
