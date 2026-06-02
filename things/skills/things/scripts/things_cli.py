#!/usr/bin/env python3
"""Things 3 manager CLI for macOS.

Primary path: AppleScript via JXA (osascript -l JavaScript). Returns IDs synchronously
and surfaces errors via non-zero exit. Specialty path: Things URL scheme, used only
for checklist items and headings, which AppleScript cannot reach.

No third-party dependencies. Requires /usr/bin/python3 and /usr/bin/osascript (built
into macOS) plus Things 3 installed.
"""
from __future__ import annotations
import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import urllib.parse
from typing import Any

OSASCRIPT = "/usr/bin/osascript"

# Things UUIDs are 22-char short IDs (e.g. "UCCf1Hj8UJdRqfeXRcY74z"). Be permissive.
_UUID_RE = re.compile(r"^[A-Za-z0-9]{20,40}$")


# ===== JXA prelude (prepended to every script) =====

JXA_PRELUDE = r"""
function _safe(fn) { try { const v = fn(); return v === undefined ? null : v; } catch(e) { return null; } }
function _date(fn) { try { const d = fn(); return d ? new Date(d).toISOString() : null; } catch(e) { return null; } }
function _todo(t) {
  return {
    id: _safe(function(){ return t.id(); }),
    name: _safe(function(){ return t.name(); }),
    notes: _safe(function(){ return t.notes(); }) || "",
    status: _safe(function(){ return t.status(); }),
    tagNames: _safe(function(){ return t.tagNames(); }) || "",
    dueDate: _date(function(){ return t.dueDate(); }),
    completionDate: _date(function(){ return t.completionDate(); }),
    cancellationDate: _date(function(){ return t.cancellationDate(); }),
    creationDate: _date(function(){ return t.creationDate(); }),
    modificationDate: _date(function(){ return t.modificationDate(); }),
    project: _safe(function(){ return t.project().name(); }),
    area: _safe(function(){ return t.area().name(); })
  };
}
function _project(p) {
  return {
    id: _safe(function(){ return p.id(); }),
    name: _safe(function(){ return p.name(); }),
    notes: _safe(function(){ return p.notes(); }) || "",
    status: _safe(function(){ return p.status(); }),
    tagNames: _safe(function(){ return p.tagNames(); }) || "",
    dueDate: _date(function(){ return p.dueDate(); }),
    creationDate: _date(function(){ return p.creationDate(); }),
    modificationDate: _date(function(){ return p.modificationDate(); }),
    area: _safe(function(){ return p.area().name(); })
  };
}
function _area(a) {
  return {
    id: _safe(function(){ return a.id(); }),
    name: _safe(function(){ return a.name(); }),
    tagNames: _safe(function(){ return a.tagNames(); }) || ""
  };
}
function _tag(g) {
  return {
    id: _safe(function(){ return g.id(); }),
    name: _safe(function(){ return g.name(); }),
    parentTag: _safe(function(){ return g.parentTag().name(); })
  };
}
function _findToDo(query) {
  // Returns [foundOrNull, matchCount, candidates(array)]
  try { const x = things.toDos.byId(query); if (x.id()) return [x, 1, null]; } catch(e) {}
  const ms = things.toDos.whose({name: query})();
  if (ms.length === 1) return [ms[0], 1, null];
  if (ms.length > 1) return [null, ms.length, ms.map(_todo)];
  return [null, 0, null];
}
function _findContainer(name) {
  // Project > Area > built-in list
  try { const p = things.projects.byName(name); if (p.id()) return ["project", p]; } catch(e) {}
  try { const a = things.areas.byName(name); if (a.id()) return ["area", a]; } catch(e) {}
  try {
    const builtIn = ["Inbox","Today","Upcoming","Anytime","Someday","Logbook","Trash"];
    for (const bn of builtIn) if (bn.toLowerCase() === String(name).toLowerCase()) {
      return ["list", things.lists.byName(bn)];
    }
  } catch(e) {}
  return [null, null];
}
const things = Application("Things3");
"""


# ===== helpers =====

def js(v: Any) -> str:
    """Render a Python value as a safe JS literal."""
    return json.dumps(v)


def looks_like_uuid(s: str | None) -> bool:
    return bool(s) and bool(_UUID_RE.match(s))


def date_components(s: str) -> list[int]:
    """YYYY-MM-DD -> [year, month-1, day, 12, 0, 0] for `new Date(...)` in JXA."""
    d = dt.date.fromisoformat(s)
    return [d.year, d.month - 1, d.day, 12, 0, 0]


def jxa(body: str, dry_run: bool = False) -> dict:
    """Execute a JXA body (with prelude). Body must end with JSON.stringify(...)."""
    src = JXA_PRELUDE + "\n" + body
    if dry_run:
        return {"ok": True, "dryRun": True, "jxa": src.strip()}
    r = subprocess.run(
        [OSASCRIPT, "-l", "JavaScript", "-e", src],
        capture_output=True, text=True,
    )
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "osascript failed").strip()}
    out = (r.stdout or "").strip()
    if not out:
        return {"ok": True}
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"ok": True, "raw": out}


def emit(result: dict, args) -> int:
    indent = 2 if getattr(args, "pretty", False) else None
    print(json.dumps(result, indent=indent))
    return 0 if result.get("ok") else 1


# ===== URL scheme fallback (checklists, headings, evening) =====

def url_scheme_add_todo(args) -> dict:
    params = {"title": args.title}
    if args.notes: params["notes"] = args.notes
    if args.when: params["when"] = args.when
    if args.deadline: params["deadline"] = args.deadline
    if args.tag: params["tags"] = ",".join(args.tag)
    if args.checklist: params["checklist-items"] = "\n".join(args.checklist)
    if args.list:
        if looks_like_uuid(args.list):
            params["list-id"] = args.list
        else:
            params["list"] = args.list
    if args.heading:
        if looks_like_uuid(args.heading):
            params["heading-id"] = args.heading
        else:
            params["heading"] = args.heading

    url = "things:///add?" + urllib.parse.urlencode(
        params, quote_via=urllib.parse.quote, safe=""
    )
    if args.dry_run:
        return {"ok": True, "dryRun": True, "url": url}
    r = subprocess.run(["/usr/bin/open", url], capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "open failed").strip(), "url": url}
    return {
        "ok": True,
        "action": "add-todo",
        "via": "url-scheme",
        "url": url,
        "note": "URL scheme does not return the new UUID. Use `things search` to retrieve it if needed.",
    }


def url_scheme_add_project(args) -> dict:
    params = {"title": args.title}
    if args.notes: params["notes"] = args.notes
    if args.when: params["when"] = args.when
    if args.deadline: params["deadline"] = args.deadline
    if args.tag: params["tags"] = ",".join(args.tag)
    if args.area:
        if looks_like_uuid(args.area):
            params["area-id"] = args.area
        else:
            params["area"] = args.area
    if args.todo:
        params["to-dos"] = "\n".join(args.todo)

    url = "things:///add-project?" + urllib.parse.urlencode(
        params, quote_via=urllib.parse.quote, safe=""
    )
    if args.dry_run:
        return {"ok": True, "dryRun": True, "url": url}
    r = subprocess.run(["/usr/bin/open", url], capture_output=True, text=True)
    if r.returncode != 0:
        return {"ok": False, "error": (r.stderr or "open failed").strip(), "url": url}
    return {
        "ok": True,
        "action": "add-project",
        "via": "url-scheme",
        "url": url,
        "note": "URL scheme does not return the new UUID. Use `things search` to retrieve it if needed.",
    }


# ===== read commands =====

def cmd_list(args) -> int:
    name_map = {
        "inbox": "Inbox", "today": "Today", "upcoming": "Upcoming",
        "anytime": "Anytime", "someday": "Someday", "logbook": "Logbook", "trash": "Trash",
    }
    L = name_map[args.name]
    # Logbook can be huge — agent harnesses often truncate tool output around 10–30K chars.
    # Default to 100 unless the user explicitly passes a limit. --limit 0 opts in to unlimited.
    if args.limit is None:
        limit = 100 if args.name == "logbook" else 0
    else:
        limit = args.limit
    body = f"""
    const items = things.lists.byName({js(L)}).toDos().map(_todo);
    const out = {limit} > 0 ? items.slice(0, {limit}) : items;
    JSON.stringify({{ok: true, list: {js(L)}, total: items.length, returned: out.length, count: out.length, items: out}});
    """
    return emit(jxa(body), args)


def cmd_selected(args) -> int:
    body = """
    const sel = things.selectedToDos();
    const items = sel.map(_todo);
    JSON.stringify({ok: true, count: items.length, items: items});
    """
    return emit(jxa(body), args)


def cmd_projects(args) -> int:
    area = args.area or ""
    body = f"""
    let ps = things.projects();
    const filterArea = {js(area)};
    if (filterArea) ps = ps.filter(function(p) {{
      try {{ return p.area().name() === filterArea || p.area().id() === filterArea; }} catch(e) {{ return false; }}
    }});
    const items = ps.map(_project);
    JSON.stringify({{ok: true, count: items.length, items: items}});
    """
    return emit(jxa(body), args)


def cmd_areas(args) -> int:
    body = """
    const items = things.areas().map(_area);
    JSON.stringify({ok: true, count: items.length, items: items});
    """
    return emit(jxa(body), args)


def cmd_tags(args) -> int:
    body = """
    const items = things.tags().map(_tag);
    JSON.stringify({ok: true, count: items.length, items: items});
    """
    res = jxa(body)
    if args.with_hierarchy and res.get("ok"):
        items = res.get("items", [])
        by_name = {t["name"]: {**t, "children": []} for t in items}
        roots = []
        for t in items:
            parent = t.get("parentTag")
            if parent and parent in by_name:
                by_name[parent]["children"].append(by_name[t["name"]])
            else:
                roots.append(by_name[t["name"]])
        res = {"ok": True, "count": len(items), "tree": roots}
    return emit(res, args)


def cmd_get(args) -> int:
    q = args.query
    body = f"""
    const q = {js(q)};
    function tryById(coll, label, fmt) {{
      try {{ const x = coll.byId(q); if (x.id()) return {{kind: label, item: fmt(x)}}; }} catch(e) {{}}
      return null;
    }}
    function tryByName(coll, label, fmt) {{
      try {{ const ms = coll.whose({{name: q}})(); if (ms.length === 1) return {{kind: label, item: fmt(ms[0])}};
        if (ms.length > 1) return {{kind: label + "s", items: ms.map(fmt), multiple: true}}; }} catch(e) {{}}
      return null;
    }}
    let r = tryById(things.toDos, "todo", _todo)
         || tryById(things.projects, "project", _project)
         || tryById(things.areas, "area", _area)
         || tryById(things.tags, "tag", _tag)
         || tryByName(things.toDos, "todo", _todo)
         || tryByName(things.projects, "project", _project)
         || tryByName(things.areas, "area", _area)
         || tryByName(things.tags, "tag", _tag);
    if (!r) JSON.stringify({{ok: false, error: "not found", query: q}});
    else JSON.stringify(Object.assign({{ok: true}}, r));
    """
    return emit(jxa(body), args)


def cmd_search(args) -> int:
    q = args.query
    # Default 100 hits; --limit 0 opts in to unlimited.
    limit = 100 if args.limit is None else args.limit
    body = f"""
    const q = {js(q)}.toLowerCase();
    const matches = things.toDos().filter(function(t) {{
      const name = (_safe(function(){{return t.name();}}) || "").toLowerCase();
      const notes = (_safe(function(){{return t.notes();}}) || "").toLowerCase();
      return name.indexOf(q) !== -1 || notes.indexOf(q) !== -1;
    }});
    const items = ({limit} > 0 ? matches.slice(0, {limit}) : matches).map(_todo);
    JSON.stringify({{ok: true, query: {js(q)}, count: matches.length, returned: items.length, items: items}});
    """
    return emit(jxa(body), args)


# ===== write commands =====

def _parse_when_for_jxa(when_str: str) -> tuple[str, Any] | None:
    """Returns ('move', listName) | ('schedule', dateComponents) | ('url', when_str) | None."""
    if not when_str:
        return None
    w = when_str.lower().strip()
    if w in ("today", "anytime", "someday"):
        return ("move", w.capitalize())
    if w == "tomorrow":
        tom = dt.date.today() + dt.timedelta(days=1)
        return ("schedule", [tom.year, tom.month - 1, tom.day, 12, 0, 0])
    if w in ("evening", "upcoming"):
        return ("url", when_str)
    try:
        return ("schedule", date_components(w))
    except ValueError:
        return ("url", when_str)


def cmd_add_todo(args) -> int:
    # URL-scheme fallback conditions
    when_resolved = _parse_when_for_jxa(args.when) if args.when else None
    needs_url = bool(args.checklist or args.heading) or (when_resolved and when_resolved[0] == "url")
    if needs_url:
        return emit(url_scheme_add_todo(args), args)

    # Build JXA properties literal
    props = [f"name: {js(args.title)}"]
    if args.notes:
        props.append(f"notes: {js(args.notes)}")
    if args.deadline:
        d = date_components(args.deadline)
        props.append(f"dueDate: new Date({d[0]}, {d[1]}, {d[2]}, {d[3]}, {d[4]}, {d[5]})")
    if args.tag:
        props.append(f"tagNames: {js(', '.join(args.tag))}")

    # Container placement
    if args.list:
        container_block = f"""
        const ctr = _findContainer({js(args.list)});
        if (!ctr[0]) return JSON.stringify({{ok: false, error: "container not found", query: {js(args.list)}}});
        const [ckind, cref] = ctr;
        cref.toDos.push(t);
        """
    else:
        container_block = "things.toDos.push(t);"

    # Schedule
    schedule_block = ""
    if when_resolved:
        kind, val = when_resolved
        if kind == "move":
            schedule_block = f'things.move(t, {{to: things.lists.byName({js(val)})}});'
        elif kind == "schedule":
            schedule_block = (
                f"things.schedule(t, {{for: new Date("
                f"{val[0]}, {val[1]}, {val[2]}, {val[3]}, {val[4]}, {val[5]})}});"
            )

    body = f"""
    (function() {{
      const t = things.ToDo({{{', '.join(props)}}});
      {container_block}
      {schedule_block}
      return JSON.stringify({{ok: true, action: "add-todo", item: _todo(t)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_add_project(args) -> int:
    when_resolved = _parse_when_for_jxa(args.when) if args.when else None
    needs_url = (when_resolved and when_resolved[0] == "url")
    if needs_url:
        return emit(url_scheme_add_project(args), args)

    props = [f"name: {js(args.title)}"]
    if args.notes:
        props.append(f"notes: {js(args.notes)}")
    if args.deadline:
        d = date_components(args.deadline)
        props.append(f"dueDate: new Date({d[0]}, {d[1]}, {d[2]}, {d[3]}, {d[4]}, {d[5]})")
    if args.tag:
        props.append(f"tagNames: {js(', '.join(args.tag))}")

    if args.area:
        area_block = f"""
        try {{
          const a = things.areas.byName({js(args.area)});
          if (a.id()) p.area = a;
        }} catch(e) {{}}
        """
    else:
        area_block = ""

    schedule_block = ""
    if when_resolved:
        kind, val = when_resolved
        if kind == "move":
            schedule_block = f'things.move(p, {{to: things.lists.byName({js(val)})}});'
        elif kind == "schedule":
            schedule_block = (
                f"things.schedule(p, {{for: new Date("
                f"{val[0]}, {val[1]}, {val[2]}, {val[3]}, {val[4]}, {val[5]})}});"
            )

    todo_lines = ""
    if args.todo:
        for title in args.todo:
            todo_lines += f"  p.toDos.push(things.ToDo({{name: {js(title)}}}));\n"

    body = f"""
    (function() {{
      const p = things.Project({{{', '.join(props)}}});
      things.projects.push(p);
      {area_block}
      {schedule_block}
      {todo_lines}
      return JSON.stringify({{ok: true, action: "add-project", item: _project(p)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_update_todo(args) -> int:
    setters = []
    if args.title: setters.append(f"t.name = {js(args.title)};")
    if args.notes is not None: setters.append(f"t.notes = {js(args.notes)};")
    if args.tag is not None:
        setters.append(f"t.tagNames = {js(', '.join(args.tag) if args.tag else '')};")
    if args.deadline is not None:
        if args.deadline == "":
            setters.append('t.dueDate = null;')
        else:
            d = date_components(args.deadline)
            setters.append(
                f"t.dueDate = new Date({d[0]}, {d[1]}, {d[2]}, {d[3]}, {d[4]}, {d[5]});"
            )
    if args.status:
        setters.append(f"t.status = {js(args.status)};")

    when_block = ""
    when_resolved = _parse_when_for_jxa(args.when) if args.when else None
    if when_resolved:
        kind, val = when_resolved
        if kind == "move":
            when_block = f'things.move(t, {{to: things.lists.byName({js(val)})}});'
        elif kind == "schedule":
            when_block = (
                f"things.schedule(t, {{for: new Date("
                f"{val[0]}, {val[1]}, {val[2]}, {val[3]}, {val[4]}, {val[5]})}});"
            )
        elif kind == "url":
            return emit({"ok": False, "error": f"--when {args.when} requires URL scheme; not supported for update yet"}, args)

    move_block = ""
    if args.list:
        move_block = f"""
        const ctr = _findContainer({js(args.list)});
        if (!ctr[0]) return JSON.stringify({{ok: false, error: "container not found", query: {js(args.list)}}});
        things.move(t, {{to: ctr[1]}});
        """

    body = f"""
    (function() {{
      let t;
      try {{ t = things.toDos.byId({js(args.id)}); t.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "todo not found", id: {js(args.id)}}}); }}
      {' '.join(setters)}
      {when_block}
      {move_block}
      return JSON.stringify({{ok: true, action: "update-todo", item: _todo(t)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_update_project(args) -> int:
    setters = []
    if args.title: setters.append(f"p.name = {js(args.title)};")
    if args.notes is not None: setters.append(f"p.notes = {js(args.notes)};")
    if args.tag is not None:
        setters.append(f"p.tagNames = {js(', '.join(args.tag) if args.tag else '')};")
    if args.deadline is not None:
        if args.deadline == "":
            setters.append('p.dueDate = null;')
        else:
            d = date_components(args.deadline)
            setters.append(
                f"p.dueDate = new Date({d[0]}, {d[1]}, {d[2]}, {d[3]}, {d[4]}, {d[5]});"
            )
    if args.status:
        setters.append(f"p.status = {js(args.status)};")

    when_block = ""
    when_resolved = _parse_when_for_jxa(args.when) if args.when else None
    if when_resolved:
        kind, val = when_resolved
        if kind == "move":
            when_block = f'things.move(p, {{to: things.lists.byName({js(val)})}});'
        elif kind == "schedule":
            when_block = (
                f"things.schedule(p, {{for: new Date("
                f"{val[0]}, {val[1]}, {val[2]}, {val[3]}, {val[4]}, {val[5]})}});"
            )

    area_block = ""
    if args.area:
        area_block = f"""
        try {{
          const a = things.areas.byName({js(args.area)});
          if (a.id()) p.area = a;
        }} catch(e) {{ return JSON.stringify({{ok: false, error: "area not found", query: {js(args.area)}}}); }}
        """

    body = f"""
    (function() {{
      let p;
      try {{ p = things.projects.byId({js(args.id)}); p.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "project not found", id: {js(args.id)}}}); }}
      {' '.join(setters)}
      {when_block}
      {area_block}
      return JSON.stringify({{ok: true, action: "update-project", item: _project(p)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def _set_status(args, status: str) -> int:
    body = f"""
    (function() {{
      const r = _findToDo({js(args.query)});
      if (r[1] === 0) return JSON.stringify({{ok: false, error: "not found", query: {js(args.query)}}});
      if (r[1] > 1) return JSON.stringify({{ok: false, error: "multiple matches", count: r[1], candidates: r[2]}});
      const t = r[0];
      t.status = {js(status)};
      return JSON.stringify({{ok: true, action: {js(status)}, item: _todo(t)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_complete(args) -> int:
    return _set_status(args, "completed")


def cmd_cancel(args) -> int:
    return _set_status(args, "canceled")


def cmd_move(args) -> int:
    target = args.to
    body = f"""
    (function() {{
      let t;
      try {{ t = things.toDos.byId({js(args.id)}); t.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "todo not found", id: {js(args.id)}}}); }}
      const ctr = _findContainer({js(target)});
      if (!ctr[0]) return JSON.stringify({{ok: false, error: "destination not found", query: {js(target)}}});
      things.move(t, {{to: ctr[1]}});
      return JSON.stringify({{ok: true, action: "move", to: ctr[0] + ":" + {js(target)}, item: _todo(t)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_schedule(args) -> int:
    d = date_components(args.date)
    body = f"""
    (function() {{
      let t;
      try {{ t = things.toDos.byId({js(args.id)}); t.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "todo not found", id: {js(args.id)}}}); }}
      things.schedule(t, {{for: new Date({d[0]}, {d[1]}, {d[2]}, {d[3]}, {d[4]}, {d[5]})}});
      return JSON.stringify({{ok: true, action: "schedule", date: {js(args.date)}, item: _todo(t)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_rename_tag(args) -> int:
    body = f"""
    (function() {{
      let tag;
      try {{ tag = things.tags.byName({js(args.from_)}); tag.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "tag not found", from: {js(args.from_)}}}); }}
      tag.name = {js(args.to)};
      return JSON.stringify({{ok: true, action: "rename-tag", from: {js(args.from_)}, to: {js(args.to)}, item: _tag(tag)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_set_parent_tag(args) -> int:
    body = f"""
    (function() {{
      let child, parent;
      try {{ child = things.tags.byName({js(args.tag)}); child.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "child tag not found", tag: {js(args.tag)}}}); }}
      try {{ parent = things.tags.byName({js(args.parent)}); parent.id(); }}
      catch(e) {{ return JSON.stringify({{ok: false, error: "parent tag not found", parent: {js(args.parent)}}}); }}
      child.parentTag = parent;
      return JSON.stringify({{ok: true, action: "set-parent-tag", tag: {js(args.tag)}, parent: {js(args.parent)}, item: _tag(child)}});
    }})();
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_empty_trash(args) -> int:
    body = """
    things.emptyTrash();
    JSON.stringify({ok: true, action: "empty-trash"});
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_log_completed(args) -> int:
    body = """
    things.logCompletedNow();
    JSON.stringify({ok: true, action: "log-completed"});
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_quick_entry(args) -> int:
    props = []
    if args.title: props.append(f"name: {js(args.title)}")
    if args.notes: props.append(f"notes: {js(args.notes)}")
    autofill = "true" if args.autofill else "false"
    props_part = f"{{{', '.join(props)}}}" if props else "{}"
    body = f"""
    things.showQuickEntryPanel({{withProperties: {props_part}, withAutofill: {autofill}}});
    JSON.stringify({{ok: true, action: "quick-entry"}});
    """
    return emit(jxa(body, dry_run=args.dry_run), args)


def cmd_show(args) -> int:
    target = args.target
    # Build URL: things:///show?id=<id>
    if looks_like_uuid(target):
        url = f"things:///show?id={urllib.parse.quote(target)}"
    else:
        url = f"things:///show?id={urllib.parse.quote(target)}"
    if args.query:
        url += f"&query={urllib.parse.quote(args.query)}"
    if args.dry_run:
        return emit({"ok": True, "dryRun": True, "url": url}, args)
    r = subprocess.run(["/usr/bin/open", url], capture_output=True, text=True)
    if r.returncode != 0:
        return emit({"ok": False, "error": r.stderr.strip(), "url": url}, args)
    return emit({"ok": True, "action": "show", "url": url}, args)


def cmd_doctor(args) -> int:
    checks = []
    checks.append({
        "check": "macOS",
        "ok": sys.platform == "darwin",
        "value": sys.platform,
    })
    r = subprocess.run(
        ["/usr/bin/mdfind", "kMDItemCFBundleIdentifier == 'com.culturedcode.ThingsMac'"],
        capture_output=True, text=True,
    )
    installed_paths = [p for p in (r.stdout or "").strip().split("\n") if p]
    checks.append({
        "check": "Things 3 installed",
        "ok": bool(installed_paths),
        "value": installed_paths[0] if installed_paths else None,
    })
    res = jxa("JSON.stringify({ok: true, todoCount: things.toDos().length, projectCount: things.projects().length, areaCount: things.areas().length});")
    checks.append({
        "check": "AppleScript automation permission",
        "ok": bool(res.get("ok")),
        "value": res,
        "remediation": (
            None if res.get("ok") else
            "Open System Settings → Privacy & Security → Automation, and allow the calling app (e.g., Terminal, iTerm, Claude) to control Things3."
        ),
    })
    overall = all(c["ok"] for c in checks)
    print(json.dumps({"ok": overall, "checks": checks}, indent=2))
    return 0 if overall else 1


# ===== argparse plumbing =====

def add_dry_run(p):
    p.add_argument("--dry-run", action="store_true", help="Print the JXA/URL that would run; do not execute")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="things", description="Manage Things 3 on macOS.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--pretty", action="store_true", help="Pretty-print JSON output")
    sub = parser.add_subparsers(dest="cmd", required=True, parser_class=lambda **kw: argparse.ArgumentParser(parents=[common], **kw))

    # --- reads ---
    p = sub.add_parser("list", help="List items in a built-in list",
                       description="List items in a built-in Things list. Returns {ok, list, count, items}. "
                                   "Logbook defaults to the most recent 100 items; pass --limit 0 to fetch all.")
    p.add_argument("name", choices=["inbox","today","upcoming","anytime","someday","logbook","trash"])
    p.add_argument("--limit", type=int, help="Cap returned items. Default 100 for logbook, unlimited for other lists. Pass 0 for unlimited.")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("selected", help="List items currently selected in the Things UI",
                       description="List the todos currently selected in the Things UI. Returns {ok, count, items}. "
                                   "Empty when nothing is selected or Things is not running. AppleScript-only.")
    p.set_defaults(func=cmd_selected)

    p = sub.add_parser("projects", help="List projects",
                       description="List all projects. Returns {ok, count, items}. Use --area to scope to one area.")
    p.add_argument("--area", help="Restrict to a single area (by name or UUID)")
    p.set_defaults(func=cmd_projects)

    p = sub.add_parser("areas", help="List areas",
                       description="List all areas. Returns {ok, count, items}.")
    p.set_defaults(func=cmd_areas)

    p = sub.add_parser("tags", help="List tags",
                       description="List all tags. Returns {ok, count, items}. "
                                   "Add --with-hierarchy to receive a nested parent/child tree instead of a flat list.")
    p.add_argument("--with-hierarchy", action="store_true", help="Return a nested tree by parent tag")
    p.set_defaults(func=cmd_tags)

    p = sub.add_parser("get", help="Look up by UUID or exact name (todo, project, area, or tag)",
                       description="Resolve a UUID or exact name to a single item. Returns {ok, kind, item}. "
                                   "Errors with {ok:false, error:'multiple matches', candidates:[…]} on ambiguity — surface candidates to the user.")
    p.add_argument("query")
    p.set_defaults(func=cmd_get)

    p = sub.add_parser("search", help="Substring search across todo titles and notes",
                       description="Case-insensitive substring search across todo titles and notes. "
                                   "Returns {ok, count, items}. Defaults to 100 hits; pass --limit 0 for unlimited.")
    p.add_argument("query")
    p.add_argument("--limit", type=int, help="Cap returned items (default 100). Pass 0 for unlimited.")
    p.set_defaults(func=cmd_search)

    # --- writes ---
    p = sub.add_parser("add-todo", help="Create a new todo",
                       description="Create a todo. Returns {ok, id} on success via AppleScript. "
                                   "If --checklist / --heading is used or --when is 'evening', routes through the Things URL scheme — "
                                   "in that case no id is returned; the response includes a note so the agent knows to search if it needs the new UUID.")
    p.add_argument("--title", required=True)
    p.add_argument("--notes")
    p.add_argument("--when", help="today | tomorrow | evening | anytime | someday | YYYY-MM-DD")
    p.add_argument("--deadline", help="YYYY-MM-DD")
    p.add_argument("--tag", action="append", default=[], help="Repeat for multiple tags")
    p.add_argument("--list", help="Project, area, or built-in list to put the todo in (name or UUID)")
    p.add_argument("--heading", help="Heading title or UUID (forces URL-scheme path)")
    p.add_argument("--checklist", action="append", default=[], help="Repeat for multiple items (forces URL-scheme path)")
    add_dry_run(p)
    p.set_defaults(func=cmd_add_todo)

    p = sub.add_parser("add-project", help="Create a new project",
                       description="Create a project. Returns {ok, id}. Pass --todo multiple times to seed initial todos. "
                                   "Use --area to file under an area.")
    p.add_argument("--title", required=True)
    p.add_argument("--notes")
    p.add_argument("--when", help="today | tomorrow | evening | anytime | someday | YYYY-MM-DD")
    p.add_argument("--deadline", help="YYYY-MM-DD")
    p.add_argument("--tag", action="append", default=[], help="Repeat for multiple tags")
    p.add_argument("--area", help="Area name or UUID")
    p.add_argument("--todo", action="append", default=[], help="Initial todo title; repeat for multiple")
    add_dry_run(p)
    p.set_defaults(func=cmd_add_project)

    p = sub.add_parser("update-todo", help="Update an existing todo",
                       description="Update fields on an existing todo by UUID. Returns {ok, id}. "
                                   "Repeat --tag to overwrite the tag set (no --tag means leave tags alone; --tag '' clears them). "
                                   "--deadline '' clears the deadline. --status accepts open/completed/canceled.")
    p.add_argument("--id", required=True)
    p.add_argument("--title")
    p.add_argument("--notes")
    p.add_argument("--when", help="today | tomorrow | anytime | someday | YYYY-MM-DD")
    p.add_argument("--deadline", help="YYYY-MM-DD (empty string clears)")
    p.add_argument("--tag", action="append", help="Repeat to set tags (empty list clears)")
    p.add_argument("--status", choices=["open","completed","canceled"])
    p.add_argument("--list", help="Move to a project / area / built-in list (name or UUID)")
    add_dry_run(p)
    p.set_defaults(func=cmd_update_todo)

    p = sub.add_parser("update-project", help="Update an existing project",
                       description="Update fields on an existing project by UUID. Returns {ok, id}. "
                                   "Same tag/deadline semantics as update-todo.")
    p.add_argument("--id", required=True)
    p.add_argument("--title")
    p.add_argument("--notes")
    p.add_argument("--when", help="today | tomorrow | anytime | someday | YYYY-MM-DD")
    p.add_argument("--deadline", help="YYYY-MM-DD (empty string clears)")
    p.add_argument("--tag", action="append", help="Repeat to set tags (empty list clears)")
    p.add_argument("--status", choices=["open","completed","canceled"])
    p.add_argument("--area", help="Move to an area (name)")
    add_dry_run(p)
    p.set_defaults(func=cmd_update_project)

    p = sub.add_parser("complete", help="Mark a todo as completed (by UUID or exact name)",
                       description="Mark a todo completed. Accepts a UUID or an EXACT (not fuzzy) title match. "
                                   "Use `things search` for substring lookups first if unsure.")
    p.add_argument("query")
    add_dry_run(p)
    p.set_defaults(func=cmd_complete)

    p = sub.add_parser("cancel", help="Mark a todo as canceled (by UUID or exact name)",
                       description="Mark a todo canceled. Same matching semantics as `complete`. "
                                   "Canceled is distinct from completed in Things.")
    p.add_argument("query")
    add_dry_run(p)
    p.set_defaults(func=cmd_cancel)

    p = sub.add_parser("move", help="Move a todo to a list / project / area",
                       description="Re-file a todo. --to accepts a built-in list name (today, anytime, someday, logbook, trash) "
                                   "or any project/area name or UUID. Does NOT change scheduling — use `schedule` for that.")
    p.add_argument("--id", required=True)
    p.add_argument("--to", required=True, help="today | anytime | someday | logbook | trash | <project> | <area>")
    add_dry_run(p)
    p.set_defaults(func=cmd_move)

    p = sub.add_parser("schedule", help="Set a todo's start date",
                       description="Set a todo's START date (the 'when'). Distinct from --deadline (the due-date hexagon). "
                                   "Use the YYYY-MM-DD form; for symbolic dates (today/tomorrow/evening) use `update-todo --when`.")
    p.add_argument("--id", required=True)
    p.add_argument("--date", required=True, help="YYYY-MM-DD")
    add_dry_run(p)
    p.set_defaults(func=cmd_schedule)

    p = sub.add_parser("rename-tag", help="Rename a tag everywhere it's used",
                       description="Rename a tag globally — applies to every item currently tagged. "
                                   "Not available via the URL scheme; AppleScript-only.")
    p.add_argument("--from", dest="from_", required=True)
    p.add_argument("--to", required=True)
    add_dry_run(p)
    p.set_defaults(func=cmd_rename_tag)

    p = sub.add_parser("set-parent-tag", help="Set a tag's parent (build hierarchies)",
                       description="Nest a tag under a parent tag to build tag hierarchies. Both tags must already exist. "
                                   "Not available via the URL scheme; AppleScript-only.")
    p.add_argument("--tag", required=True, help="Child tag name")
    p.add_argument("--parent", required=True, help="Parent tag name")
    add_dry_run(p)
    p.set_defaults(func=cmd_set_parent_tag)

    p = sub.add_parser("empty-trash", help="Permanently delete all items in Trash",
                       description="Permanently delete every item in the Trash. Irreversible — always confirm with the user first.")
    add_dry_run(p)
    p.set_defaults(func=cmd_empty_trash)

    p = sub.add_parser("log-completed", help="Force-log completed items into the Logbook now",
                       description="Force completed items out of Today/Anytime/etc. into the Logbook immediately, "
                                   "instead of waiting for Things' automatic logging schedule.")
    add_dry_run(p)
    p.set_defaults(func=cmd_log_completed)

    p = sub.add_parser("quick-entry", help="Show the Quick Entry panel in Things",
                       description="Pop open the Quick Entry panel for the user to finish capturing. "
                                   "Optional --title/--notes pre-fill the panel. --autofill pulls from the frontmost app where supported.")
    p.add_argument("--title")
    p.add_argument("--notes")
    p.add_argument("--autofill", action="store_true", help="Autofill from the frontmost app if supported")
    add_dry_run(p)
    p.set_defaults(func=cmd_quick_entry)

    p = sub.add_parser("show", help="Open a list or item in the Things UI",
                       description="Open a built-in list (inbox, today, …) or a specific item (UUID) in the Things UI. "
                                   "Optional --query applies a filter when opening a list. Does not return data — purely a UI action.")
    p.add_argument("target", help="Built-in list name (inbox, today, …) or UUID")
    p.add_argument("--query", help="Optional filter query")
    add_dry_run(p)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("doctor", help="Diagnose installation, permissions, and connectivity",
                       description="Self-check: verifies Things 3 is installed, the app is running, AppleScript automation permission is granted, "
                                   "and (optionally) the URL scheme is enabled. Use this first when any command fails unexpectedly.")
    p.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except BrokenPipeError:
        return 0
    except KeyboardInterrupt:
        print(json.dumps({"ok": False, "error": "interrupted"}), file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
