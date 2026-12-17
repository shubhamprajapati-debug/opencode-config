"""Argument parsing and the process entry point."""
import argparse
import os
import sys
from .checklist import cmd_checklist
from .commands import _local_pr, cmd_local, cmd_prepare, cmd_reset, cmd_show, cmd_status, cmd_threads, cmd_verify, cmd_wait
from .common import Err, repo_root, sh
from .findings import parse_findings
from .publish import publish
from .refs import resolve_ref

PR_HELP = "PR link, owner/repo#N, PR number or branch name (default: current branch)"
SIMPLE_COMMANDS = {
    "prepare": cmd_prepare,
    "status": cmd_status,
    "reset": cmd_reset,
    "threads": cmd_threads,
}


def _cmd_publish(pr, args):
    publish(
        pr,
        parse_findings(sys.stdin.read()),
        dry_run=args.dry_run or not args.confirm,
        force=args.force,
        show_body=args.show_body,
        skip_checklist=args.skip_checklist,
    )


def _cmd_checklist(pr, args):
    cmd_checklist(pr, sys.stdin.read() if args.stdin else None, args.full)


def _cmd_wait(pr, args):
    sys.exit(cmd_wait(pr, args.timeout, args.interval))


def _cmd_verify(pr, args):
    cmd_verify(pr, parse_findings(sys.stdin.read()))


def _cmd_show(pr, args):
    cmd_show(pr, args.path)


def _simple(fn):
    return lambda pr, args: fn(pr)


def _build_parser():
    ap = argparse.ArgumentParser(description="Standards review backend (never approves or merges).")
    ap.add_argument("--local", action="store_true", help="review local working tree and uncommitted changes without a PR")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in SIMPLE_COMMANDS.items():
        p = sub.add_parser(name)
        p.add_argument("pr", nargs="?", default="", help=PR_HELP)
        p.set_defaults(fn=_simple(fn))
    p = sub.add_parser("publish")
    p.add_argument("pr", nargs="?", default="", help=PR_HELP)
    p.add_argument("--stdin", action="store_true", help="read findings from stdin (this is what always happens)")
    p.add_argument("--dry-run", action="store_true", help="preview only (this is already the default)")
    p.add_argument("--confirm", action="store_true", help="actually post — only accepted after these exact findings were previewed")
    p.add_argument("--show-body", action="store_true", help="print the full review body in the preview")
    p.add_argument("--force", action="store_true", help="allow a stale prepare / identical repost")
    p.add_argument("--skip-checklist", action="store_true", help="publish without the standards checklist gate")
    p.set_defaults(fn=_cmd_publish)
    p = sub.add_parser("checklist")
    p.add_argument("pr", nargs="?", default="", help=PR_HELP)
    p.add_argument("--stdin", action="store_true", help="read `<ID|PREFIX*|ALL> MET|NOT_MET|NA [-- note]` lines from stdin")
    p.add_argument("--full", action="store_true", help="print every unassessed rule with its requirement")
    p.set_defaults(fn=_cmd_checklist)
    p = sub.add_parser("wait")
    p.add_argument("pr", nargs="?", default="", help=PR_HELP)
    p.add_argument("--timeout", type=int, default=900, help="seconds to wait (max 3600)")
    p.add_argument("--interval", type=int, default=5, help="seconds between cheap single-call polls (min 5)")
    p.set_defaults(fn=_cmd_wait)
    p = sub.add_parser("verify")
    p.add_argument("pr", nargs="?", default="", help=PR_HELP)
    p.add_argument("--stdin", action="store_true", help="read findings from stdin (this is what always happens)")
    p.set_defaults(fn=_cmd_verify)
    p = sub.add_parser("show")
    p.add_argument("pr")
    p.add_argument("path")
    p.set_defaults(fn=_cmd_show)
    return ap


def main():
    args = _build_parser().parse_args()
    os.chdir(repo_root())
    if args.local:
        pr = _local_pr()
        if args.cmd == "prepare":
            cmd_local()
        elif args.cmd in ("publish", "checklist", "verify", "reset"):
            args.fn(pr, args)
        elif args.cmd == "show":
            cmd_show(pr, args.path or args.pr)
        else:
            raise Err("--local supports prepare, checklist, verify, publish, show, and reset")
        return

    pr = resolve_ref(args.pr)
    if sh(["gh", "auth", "status"], check=False).returncode:
        raise Err("gh is not authenticated; run `gh auth login`")
    args.fn(pr, args)
