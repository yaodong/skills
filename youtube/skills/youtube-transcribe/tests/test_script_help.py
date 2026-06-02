import subprocess
from pathlib import Path


SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"


def test_fetch_audio_help():
    result = subprocess.run(
        [str(SCRIPTS_DIR / "fetch_audio.sh"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Usage: fetch_audio.sh" in result.stdout
    assert "Stdout:" in result.stdout


def test_fetch_metadata_help():
    result = subprocess.run(
        [str(SCRIPTS_DIR / "fetch_metadata.sh"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Usage: fetch_metadata.sh" in result.stdout
    assert "single JSON object" in result.stdout
