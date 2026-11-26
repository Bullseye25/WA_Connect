#!/usr/bin/env python3
"""ProjectDB: tiny SQLite tracker for tasks, bugs, features, changes and session summaries."""
import argparse
import os
import sqlite3
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("PDB_PATH", os.path.join(HERE, "project.db"))
REPORT_PATH = os.environ.get("PDB_REPORT", os.path.join(HERE, "PROJECT_LOG.md"))


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def connect(path=None):
    conn = sqlite3.connect(path or DB_PATH)
    conn.row_factory = sqlite3.Row
    with open(os.path.join(HERE, "schema.sql")) as f:
        conn.executescript(f.read())
    return conn


def add_item(conn, type_, title, description="", priority="medium", component=""):
    ts = now()
    cur = conn.execute(
        "INSERT INTO items(type,title,description,priority,component,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
        (type_, title, description, priority, component, ts, ts),
    )
    item_id = cur.lastrowid
    conn.execute("INSERT INTO item_events(item_id,ts,note,old_status,new_status) VALUES(?,?,?,?,?)",
                 (item_id, ts, "created", None, "todo"))
    conn.commit()
    return item_id


def set_status(conn, item_id, status, note=""):
    row = conn.execute("SELECT status FROM items WHERE id=?", (item_id,)).fetchone()
    if row is None:
        raise KeyError("no item %s" % item_id)
    ts = now()
    closed = ts if status in ("done", "wontfix") else None
    conn.execute("UPDATE items SET status=?, updated_at=?, closed_at=? WHERE id=?", (status, ts, closed, item_id))
    conn.execute("INSERT INTO item_events(item_id,ts,note,old_status,new_status) VALUES(?,?,?,?,?)",
                 (item_id, ts, note, row["status"], status))
    conn.commit()


def add_bug(conn, title, steps="", cause="", fix="", files="", component="", status="todo"):
    item_id = add_item(conn, "bug", title, component=component, priority="high")
    conn.execute("INSERT INTO bug_details VALUES(?,?,?,?,?)", (item_id, steps, cause, fix, files))
    conn.commit()
    if status != "todo":
        set_status(conn, item_id, status, "bug logged")
    return item_id


def add_change(conn, summary, files="", item_id=None):
    conn.execute("INSERT INTO changes(ts,summary,files,item_id) VALUES(?,?,?,?)", (now(), summary, files, item_id))
    conn.commit()


def add_session(conn, summary):
    conn.execute("INSERT INTO sessions(ts,summary) VALUES(?,?)", (now(), summary))
    conn.commit()


def report(conn, path=None):
    lines = ["# Project Log", "", "_Generated %s_" % now(), ""]
    counts = conn.execute("SELECT status, COUNT(*) c FROM items GROUP BY status").fetchall()
    lines.append("**Status:** " + (", ".join("%s: %d" % (r["status"], r["c"]) for r in counts) or "no items"))
    lines.append("")
    for title, where in (("Open items", "status IN ('todo','in_progress')"), ("Completed", "status='done'")):
        lines += ["## " + title, ""]
        rows = conn.execute("SELECT * FROM items WHERE %s ORDER BY id" % where).fetchall()
        if not rows:
            lines.append("_none_")
        for r in rows:
            lines.append("- #%d [%s] **%s** (%s, %s) %s" % (r["id"], r["type"], r["title"], r["status"], r["component"] or "-", r["description"]))
        lines.append("")
    lines += ["## Bugs and fixes", ""]
    bugs = conn.execute("SELECT i.id,i.title,i.status,b.* FROM items i JOIN bug_details b ON b.item_id=i.id ORDER BY i.id").fetchall()
    if not bugs:
        lines.append("_none_")
    for b in bugs:
        lines.append("- #%d **%s** [%s]" % (b["id"], b["title"], b["status"]))
        lines.append("  - Steps: %s" % (b["steps_to_reproduce"] or "-"))
        lines.append("  - Cause: %s" % (b["root_cause"] or "-"))
        lines.append("  - Fix: %s" % (b["fix_summary"] or "-"))
    lines += ["", "## Recent changes", ""]
    for c in conn.execute("SELECT * FROM changes ORDER BY id DESC LIMIT 20"):
        lines.append("- %s: %s %s" % (c["ts"], c["summary"], ("(" + c["files"] + ")") if c["files"] else ""))
    lines += ["", "## Session summaries", ""]
    for s in conn.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 10"):
        lines.append("- %s: %s" % (s["ts"], s["summary"]))
    text = "\n".join(lines) + "\n"
    with open(path or REPORT_PATH, "w") as f:
        f.write(text)
    return text


def main(argv=None):
    p = argparse.ArgumentParser(prog="pdb")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("type", choices=["task", "bug", "feature"]); a.add_argument("title")
    a.add_argument("--desc", default=""); a.add_argument("--priority", default="medium"); a.add_argument("--component", default="")
    s = sub.add_parser("status"); s.add_argument("id", type=int); s.add_argument("status", choices=["todo", "in_progress", "done", "wontfix"]); s.add_argument("--note", default="")
    b = sub.add_parser("bug"); b.add_argument("title"); b.add_argument("--steps", default=""); b.add_argument("--cause", default="")
    b.add_argument("--fix", default=""); b.add_argument("--files", default=""); b.add_argument("--component", default=""); b.add_argument("--status", default="todo")
    c = sub.add_parser("change"); c.add_argument("summary"); c.add_argument("--files", default=""); c.add_argument("--item", type=int)
    sm = sub.add_parser("summary"); sm.add_argument("text")
    l = sub.add_parser("list"); l.add_argument("--status")
    sub.add_parser("report")
    args = p.parse_args(argv)
    conn = connect()
    if args.cmd == "add":
        print(add_item(conn, args.type, args.title, args.desc, args.priority, args.component))
    elif args.cmd == "status":
        set_status(conn, args.id, args.status, args.note)
    elif args.cmd == "bug":
        print(add_bug(conn, args.title, args.steps, args.cause, args.fix, args.files, args.component, args.status))
    elif args.cmd == "change":
        add_change(conn, args.summary, args.files, args.item)
    elif args.cmd == "summary":
        add_session(conn, args.text)
    elif args.cmd == "list":
        q = "SELECT * FROM items" + (" WHERE status=?" if args.status else "") + " ORDER BY id"
        for r in conn.execute(q, (args.status,) if args.status else ()):
            print("#%d [%s] %-11s %s" % (r["id"], r["type"], r["status"], r["title"]))
    elif args.cmd == "report":
        report(conn)
        print("wrote", REPORT_PATH)


if __name__ == "__main__":
    main()
