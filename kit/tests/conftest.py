import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def pytest_configure(config):
    config.addinivalue_line("markers", "integration: runs a real tool or a whole flow")


@pytest.fixture(autouse=True)
def state_dir(tmp_path_factory, monkeypatch):
    """No test reads or writes the real state folder of the machine."""
    folder = tmp_path_factory.mktemp("aok-state")
    monkeypatch.setenv("AOK_STATE_DIR", str(folder))
    return folder
