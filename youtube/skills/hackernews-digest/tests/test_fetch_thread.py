"""Unit tests for fetch_thread.py pure helpers (no network)."""
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "fetch_thread.py"


def _load():
    spec = importlib.util.spec_from_file_location("fetch_thread", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ft = _load()


# ---- parse_item_id ----

def test_parse_bare_id():
    assert ft.parse_item_id("8863") == "8863"


def test_parse_bare_id_strips_whitespace():
    assert ft.parse_item_id("  8863  ") == "8863"


def test_parse_item_url():
    assert ft.parse_item_id("https://news.ycombinator.com/item?id=8863") == "8863"


def test_parse_item_url_extra_params():
    assert ft.parse_item_id("https://news.ycombinator.com/item?id=8863&ref=x") == "8863"


def test_parse_algolia_items_url():
    assert ft.parse_item_id("https://hn.algolia.com/api/v1/items/12345") == "12345"


def test_parse_news_item_path():
    assert ft.parse_item_id("https://news.ycombinator.com/item/777") == "777"


def test_parse_invalid_raises():
    with pytest.raises(SystemExit):
        ft.parse_item_id("https://example.com/no-id-here")


# ---- to_text ----

def test_to_text_empty():
    assert ft.to_text("") == ""
    assert ft.to_text(None) == ""


def test_to_text_unescapes_entities():
    assert ft.to_text("a &amp; b &lt;tag&gt;") == "a & b <tag>"


def test_to_text_paragraph_break():
    out = ft.to_text("first<p>second")
    assert "first" in out and "second" in out
    assert "\n\n" in out


def test_to_text_anchor_appends_href():
    out = ft.to_text('see <a href="https://example.com/x">this</a>')
    assert "this (https://example.com/x)" in out


def test_to_text_anchor_no_double_when_text_is_url():
    out = ft.to_text('<a href="https://example.com">https://example.com</a>')
    assert out.count("https://example.com") == 1


# ---- render ----

def test_render_basic_comment():
    node = {"type": "comment", "author": "alice", "text": "Hello world", "children": []}
    lines, counter = [], [0]
    ft.render(node, 0, lines, counter)
    joined = "\n".join(lines)
    assert counter[0] == 1
    assert "- alice:" in joined
    assert "Hello world" in joined


def test_render_nested_indentation():
    node = {
        "type": "comment", "author": "a", "text": "parent",
        "children": [{"type": "comment", "author": "b", "text": "child", "children": []}],
    }
    lines, counter = [], [0]
    ft.render(node, 0, lines, counter)
    joined = "\n".join(lines)
    assert counter[0] == 2
    assert "- a:" in joined
    assert "    - b:" in joined  # child is one level deeper


def test_render_drops_empty_leaf():
    node = {"type": "comment", "author": "x", "text": "", "children": []}
    lines, counter = [], [0]
    ft.render(node, 0, lines, counter)
    assert counter[0] == 0
    assert lines == []


def test_render_deleted_with_children():
    node = {
        "type": "comment", "author": None, "text": "",
        "children": [{"type": "comment", "author": "c", "text": "kid", "children": []}],
    }
    lines, counter = [], [0]
    ft.render(node, 0, lines, counter)
    joined = "\n".join(lines)
    assert "[deleted]" in joined
    assert "- c:" in joined
    assert counter[0] == 1


# ---- build_thread_file ----

def test_build_thread_file_with_body(tmp_path):
    story = {
        "text": "the post body",
        "children": [{"type": "comment", "author": "alice", "text": "nice", "children": []}],
    }
    path, count = ft.build_thread_file(story, str(tmp_path))
    content = Path(path).read_text()
    assert count == 1
    assert "## Post body" in content
    assert "the post body" in content
    assert "## Comments" in content
    assert "- alice:" in content


def test_build_thread_file_no_body(tmp_path):
    story = {"children": []}
    path, count = ft.build_thread_file(story, str(tmp_path))
    content = Path(path).read_text()
    assert count == 0
    assert "## Post body" not in content
    assert "## Comments" in content
