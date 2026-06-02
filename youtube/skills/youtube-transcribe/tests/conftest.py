"""Pytest helpers for the youtube-transcribe skill tests."""
from pathlib import Path

import pytest


@pytest.fixture
def fixtures_dir():
    return Path(__file__).parent / "fixtures"


@pytest.fixture
def dump_json_dir(fixtures_dir):
    return fixtures_dir / "dump_json"


@pytest.fixture
def vtt_dir(fixtures_dir):
    return fixtures_dir / "vtt"
