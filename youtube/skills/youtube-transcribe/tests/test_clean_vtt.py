import subprocess
import sys
from pathlib import Path


SCRIPT = Path(__file__).parent.parent / "scripts" / "clean_vtt.py"


def copy_fixture(tmp_path, fixture_path):
    target = tmp_path / fixture_path.name
    target.write_text(fixture_path.read_text())
    return target


def run_clean(tmp_path, vtt_path, *, kind, lang=None, metadata=None):
    copied_vtt = copy_fixture(tmp_path, vtt_path)
    cmd = [sys.executable, str(SCRIPT), str(copied_vtt), "--kind", kind]
    if lang:
        cmd.extend(["--lang", lang])
    if metadata:
        cmd.extend(["--metadata", str(metadata)])

    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    out_path = Path(result.stdout.strip())
    assert out_path == (tmp_path / "cleaned.txt").resolve()
    return out_path.read_text().strip()


def test_clean_vtt_help():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "WebVTT" in result.stdout


def test_parser_strips_tags_and_decodes_entities(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "parser-basic.vtt", kind="manual", lang="en")
    assert cleaned == "Hello & welcome to this talk"


def test_manual_repeated_word_is_preserved(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "manual-repeated-word.vtt", kind="manual", lang="en")
    assert cleaned == "we need to act now now is the time"


def test_progressive_overlap_dedups(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "progressive-overlap.vtt", kind="auto", lang="en")
    assert cleaned == "hello world today"


def test_auto_disjoint_boundary_repeat_is_preserved(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "auto-boundary-repeat.vtt", kind="auto", lang="en")
    assert cleaned == "act now now is the time"


def test_auto_overlap_repeat_documents_known_loss(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "auto-overlap-repeat.vtt", kind="auto", lang="en")
    assert cleaned == "act now is the time"


def test_auto_adjacent_rolling_cues_dedup(tmp_path, vtt_dir):
    # Mirrors real YouTube auto-caption structure: adjacent cues (cue.start ==
    # prev.end) where each caption line repeats across the rolling two-line
    # display plus tiny confirmation cues. A strict `<` overlap gate would leave
    # this 2-3x duplicated; the `<=` gate must collapse it to clean text.
    cleaned = run_clean(tmp_path, vtt_dir / "auto-adjacent-rolling.vtt", kind="auto", lang="en")
    assert cleaned == "hello there how are you"


def test_chinese_progressive_char_mode(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "chinese-progressive.vtt", kind="auto", lang="zh-Hans")
    assert cleaned == "我们需要现在行动"


def test_chinese_content_detection_without_lang(tmp_path, vtt_dir):
    cleaned = run_clean(tmp_path, vtt_dir / "content-detect-chinese-no-lang.vtt", kind="auto")
    assert cleaned == "我们需要现在行动"


def test_chapter_markers_on_boundaries(tmp_path, vtt_dir):
    cleaned = run_clean(
        tmp_path,
        vtt_dir / "chapters-basic.vtt",
        kind="manual",
        lang="en",
        metadata=vtt_dir / "chapters-basic.metadata.json",
    )
    assert cleaned == "[[CHAPTER:1]] intro words [[CHAPTER:2]] next words"


def test_chapter_marker_survives_subsumed_cue(tmp_path, vtt_dir):
    cleaned = run_clean(
        tmp_path,
        vtt_dir / "chapters-subsumed-cue.vtt",
        kind="auto",
        lang="en",
        metadata=vtt_dir / "chapters-subsumed-cue.metadata.json",
    )
    assert cleaned == "hello world [[CHAPTER:1]] today"


def test_tricky_chapter_title_stays_opaque_marker(tmp_path, vtt_dir):
    cleaned = run_clean(
        tmp_path,
        vtt_dir / "chapters-tricky-title.vtt",
        kind="manual",
        lang="en",
        metadata=vtt_dir / "chapters-tricky-title.metadata.json",
    )
    assert cleaned == "[[CHAPTER:1]] title text"


def test_chapter_markers_do_not_break_overlap_state(tmp_path, vtt_dir):
    cleaned = run_clean(
        tmp_path,
        vtt_dir / "chapters-between-overlapping-cues.vtt",
        kind="auto",
        lang="en",
        metadata=vtt_dir / "chapters-between-overlapping-cues.metadata.json",
    )
    assert cleaned == "hello [[CHAPTER:1]] world today"
