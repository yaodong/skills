#!/usr/bin/env python3
"""Fetch a Hacker News item and its full comment tree, write a cleaned thread file.

Usage: fetch_thread.py <item-id-or-url>

Primary source is the Algolia items API, which returns the entire nested comment
tree in ONE request. Firebase is used only as a fallback when Algolia returns
HTTP 404 or a non-JSON body (Firebase needs one request per node + recursion).

On success: prints a single JSON object on stdout (the script contract) and leaves
the temp dir in place for the caller. On failure: prints a diagnostic to stderr,
removes its own temp dir, and exits non-zero. Diagnostics never go to stdout.

Stdlib only — no third-party packages, no auto-install.
"""

import html
import json
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from html.parser import HTMLParser

ALGOLIA = "https://hn.algolia.com/api/v1/items/{id}"
FIREBASE = "https://hacker-news.firebaseio.com/v0/item/{id}.json"
PERMALINK = "https://news.ycombinator.com/item?id={id}"
UA = "hackernews-digest/0.1 (Claude Code skill)"
TIMEOUT = 30


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    raise SystemExit(1)


def parse_item_id(arg):
    """Accept a bare id or any HN/Algolia URL containing item?id= / items/<id>."""
    arg = arg.strip()
    if arg.isdigit():
        return arg
    m = re.search(r"[?&]id=(\d+)", arg) or re.search(r"/items?/(\d+)", arg)
    if m:
        return m.group(1)
    die(f"could not find an item id in {arg!r}")


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return resp.status, resp.read()


# ---------- HTML -> plain text ----------

class _TextExtractor(HTMLParser):
    """Flatten HN comment HTML to plain text: <p> -> blank line, <a> -> 'text (url)'."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self._href = None
        self._anchor = ""

    def handle_starttag(self, tag, attrs):
        if tag == "p":
            self.parts.append("\n\n")
        elif tag == "a":
            self._href = dict(attrs).get("href")
            self._anchor = ""

    def handle_endtag(self, tag):
        if tag == "a":
            # Append the href only when it adds info beyond the anchor text
            # (HN often sets anchor text == href, which would otherwise double).
            if self._href and self._href not in self._anchor:
                self.parts.append(f" ({self._href})")
            self._href = None

    def handle_data(self, data):
        if self._href is not None:
            self._anchor += data
        self.parts.append(data)

    def text(self):
        out = html.unescape("".join(self.parts))
        out = re.sub(r"[ \t]+\n", "\n", out)
        out = re.sub(r"\n{3,}", "\n\n", out)
        return out.strip()


def to_text(raw):
    if not raw:
        return ""
    p = _TextExtractor()
    p.feed(raw)
    return p.text()


# ---------- thread rendering ----------

def render(node, depth, lines, counter):
    """Render one node and its children; count kept comment nodes via counter[0]."""
    ntype = node.get("type")
    text = to_text(node.get("text"))
    author = node.get("author")
    children = node.get("children") or []

    if ntype == "comment":
        if not text and not children:
            return  # deleted/dead leaf — drop entirely
        indent = "    " * depth
        if text:
            counter[0] += 1
            header = f"{indent}- {author or '[unknown]'}:"
            lines.append(header)
            for para in text.split("\n\n"):
                for ln in para.splitlines():
                    lines.append(f"{indent}  {ln}")
                lines.append("")
        else:
            lines.append(f"{indent}- [deleted]")

    for child in children:
        render(child, depth + (1 if ntype == "comment" else 0), lines, counter)


def build_thread_file(story, tmp_dir):
    counter = [0]
    lines = []
    body = to_text(story.get("text"))
    if body:
        lines.append("## Post body")
        lines.append("")
        lines.append(body)
        lines.append("")
    lines.append("## Comments")
    lines.append("")
    for child in story.get("children") or []:
        render(child, 0, lines, counter)

    thread_path = f"{tmp_dir}/thread.md"
    with open(thread_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines).rstrip() + "\n")
    return thread_path, counter[0]


# ---------- Firebase fallback ----------

def firebase_node(item_id, depth=0, max_depth=40):
    status, raw = get(FIREBASE.format(id=item_id))
    node = json.loads(raw)
    if node is None:
        return None
    # Normalize Firebase shape into the Algolia shape we render.
    kids = node.get("kids") or []
    children = []
    if depth < max_depth:
        for kid in kids:
            try:
                child = firebase_node(kid, depth + 1, max_depth)
            except (urllib.error.URLError, ValueError):
                child = None
            if child:
                children.append(child)
    return {
        "type": node.get("type"),
        "author": node.get("by"),
        "text": None if (node.get("deleted") or node.get("dead")) else node.get("text"),
        "title": node.get("title"),
        "url": node.get("url"),
        "points": node.get("score"),
        "created_at": None,
        "id": node.get("id"),
        "children": children,
    }


def _firebase_fallback(item_id):
    try:
        return firebase_node(item_id)
    except urllib.error.URLError as e:
        die(f"network error reaching Firebase fallback: {e.reason}")
    except (ValueError, json.JSONDecodeError) as e:
        die(f"Firebase fallback returned invalid data: {e}")


def fetch_story(item_id):
    """Return the story node (Algolia shape). Firebase fallback on 404 / non-JSON."""
    try:
        status, raw = get(ALGOLIA.format(id=item_id))
        return json.loads(raw)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return _firebase_fallback(item_id)
        die(f"Algolia request failed: HTTP {e.code}")
    except json.JSONDecodeError:
        return _firebase_fallback(item_id)
    except urllib.error.URLError as e:
        die(f"network error reaching Algolia: {e.reason}")


def main():
    if len(sys.argv) != 2:
        die("usage: fetch_thread.py <item-id-or-url>")
    item_id = parse_item_id(sys.argv[1])

    tmp_dir = tempfile.mkdtemp(prefix="hn-digest-")
    try:
        story = fetch_story(item_id)
        if not story:
            die(f"item {item_id} not found")
        if story.get("type") not in ("story", "poll", "job", "comment", None):
            die(f"item {item_id} is type {story.get('type')!r}, not a discussion")

        thread_path, comment_count = build_thread_file(story, tmp_dir)
        result = {
            "title": story.get("title") or "(untitled)",
            "author": story.get("author"),
            "points": story.get("points"),
            "comment_count": comment_count,
            "story_url": story.get("url"),
            "hn_permalink": PERMALINK.format(id=item_id),
            "tmp_dir": tmp_dir,
            "thread_path": thread_path,
        }
        print(json.dumps(result))
    except SystemExit:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        raise
    except Exception as e:  # noqa: BLE001 — surface anything, clean up, fail
        shutil.rmtree(tmp_dir, ignore_errors=True)
        die(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
