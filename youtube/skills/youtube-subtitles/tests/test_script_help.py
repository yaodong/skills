import subprocess
from pathlib import Path


SCRIPTS_DIR = Path(__file__).parent.parent / "scripts"


def test_fetch_transcript_help():
    result = subprocess.run(
        [str(SCRIPTS_DIR / "fetch_transcript.sh"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Usage: fetch_transcript.sh" in result.stdout
    assert "single JSON object" in result.stdout
