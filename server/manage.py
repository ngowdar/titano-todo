#!/usr/bin/env python3
"""CLI for managing Titano todos (talks to the API server)."""

import argparse
import json
import os
import sys

import urllib.request
import urllib.error

BASE_URL = os.environ.get("TITANO_URL", "http://localhost:7844")
API_KEY = os.environ.get("TITANO_API_KEY", "titano-dev-key")

COLORS = ["green", "cyan", "orange", "yellow", "magenta", "red", "white", "blue"]


def _req(method, path, data=None):
    url = f"{BASE_URL}{path}"
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("X-API-Key", API_KEY)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        print(f"Error {e.code}: {e.read().decode()}", file=sys.stderr)
        sys.exit(1)


def cmd_ls(args):
    todos = _req("GET", "/api/todos")
    if not todos:
        print("  (empty)")
        return
    for t in todos:
        check = "✓" if t["done"] else " "
        color = t.get("color", "green")
        print(f"  [{check}] #{t['id']:>2}  {t['text']}  ({color})")


def cmd_add(args):
    todo = _req("POST", "/api/todos", {"text": args.text, "color": args.color})
    print(f"  Added #{todo['id']}: {todo['text']} ({todo['color']})")


def cmd_done(args):
    todo = _req("POST", f"/api/todos/{args.id}/toggle")
    state = "done" if todo["done"] else "undone"
    print(f"  #{todo['id']} → {state}")


def cmd_rm(args):
    _req("DELETE", f"/api/todos/{args.id}")
    print(f"  Removed #{args.id}")


def cmd_clear_done(args):
    result = _req("POST", "/api/todos/clear-done")
    print(f"  Cleared done items. {result['remaining']} remaining.")


def cmd_edit(args):
    patch = {}
    if args.text:
        patch["text"] = args.text
    if args.color:
        patch["color"] = args.color
    if not patch:
        print("Nothing to update. Use --text or --color.", file=sys.stderr)
        return
    todo = _req("PATCH", f"/api/todos/{args.id}", patch)
    print(f"  Updated #{todo['id']}: {todo['text']} ({todo['color']})")


def main():
    parser = argparse.ArgumentParser(description="Manage Titano todos")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("ls", help="List all todos")

    p_add = sub.add_parser("add", help="Add a todo")
    p_add.add_argument("text", help="Todo text")
    p_add.add_argument("-c", "--color", default="green", choices=COLORS)

    p_done = sub.add_parser("done", help="Toggle done/undone")
    p_done.add_argument("id", type=int)

    p_rm = sub.add_parser("rm", help="Remove a todo")
    p_rm.add_argument("id", type=int)

    sub.add_parser("clear-done", help="Remove all completed todos")

    p_edit = sub.add_parser("edit", help="Edit a todo")
    p_edit.add_argument("id", type=int)
    p_edit.add_argument("--text", help="New text")
    p_edit.add_argument("--color", choices=COLORS)

    args = parser.parse_args()
    if not args.cmd:
        parser.print_help()
        return

    {
        "ls": cmd_ls,
        "add": cmd_add,
        "done": cmd_done,
        "rm": cmd_rm,
        "clear-done": cmd_clear_done,
        "edit": cmd_edit,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
