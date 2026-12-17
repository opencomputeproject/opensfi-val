#!/usr/bin/env python3
"""Check the numbering of the FAS Markdown on a pull request, and comment if it is stale.

Runs .github/scripts/fas_renumber.py's check on the pull request's docs/fas
files. If the numbering is stale, or the files cannot be checked, it exits 1
and posts one comment on the pull request that says what would change and how
to fix it. The comment is edited on later runs, not repeated, and is marked as
resolved once the numbering is right.

Run by .github/workflows/docs-fas-numbering.yml. The workflow runs this script
from the base branch and passes the pull request's files as data with
--fas-dir. It needs these environment variables, which GitHub Actions sets:
GITHUB_EVENT_PATH, GITHUB_REPOSITORY, GITHUB_TOKEN, and optionally
GITHUB_API_URL and GITHUB_STEP_SUMMARY.

To preview the comment without calling GitHub, use --print.

Exit status: 0 if the numbering is consistent, 1 if it is stale or could not
be checked.
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

import fas_renumber

MARKER = "<!-- fas-numbering -->"
BOT = "github-actions[bot]"
FIX_COMMAND = "python3 .github/scripts/fas_renumber.py --write"
GUIDE = ".github/docs/fas-renumber.md"
MAX_DIFF = 30000  # characters; a comment is limited to 65536


def fence(text):
    """A code fence longer than any run of backticks in text, so text cannot close it."""
    longest = max((len(m) for m in re.findall(r"`+", text)), default=0)
    return "`" * max(3, longest + 1)


def block(text, info=""):
    f = fence(text)
    return f"{f}{info}\n{text.rstrip(chr(10))}\n{f}"


def is_stale(plan):
    return bool(plan.errors or plan.changes)


def build_comment(plan, diff, max_diff=MAX_DIFF):
    """The comment to post when the numbering is stale or cannot be checked."""
    parts = [MARKER]
    if plan.errors:
        parts += [
            "### The FAS numbering could not be checked",
            "",
            "These problems have to be fixed by hand before the numbering can be checked:",
            "",
            block("\n".join(plan.errors)),
        ]
    else:
        names = sorted(p.name for p in plan.changes)
        shown = diff
        if len(shown) > max_diff:
            shown = shown[:max_diff] + "\n... (cut short; run the script to see everything)\n"
        parts += [
            "### The FAS numbering is out of date",
            "",
            "The chapter, section, or appendix numbers in `docs/fas` do not match the "
            "order of the chapters in the main file. To fix it, run this from the "
            "repository root and commit the result:",
            "",
            block(FIX_COMMAND),
            "",
            f"{len(names)} file(s) would change:",
            "",
            block("\n".join(names)),
            "",
            "<details><summary>Show the changes</summary>",
            "",
            block(shown, "diff"),
            "",
            "</details>",
        ]
    if plan.warnings:
        parts += [
            "",
            "The script also reported these. It cannot fix them, so check them by hand:",
            "",
            block("\n".join(plan.warnings)),
        ]
    parts += ["", f"This comment is updated when you push. See `{GUIDE}`."]
    return "\n".join(parts) + "\n"


def build_resolved():
    return f"{MARKER}\n### The FAS numbering is now consistent\n"


def find_comment(comments):
    """The comment this script posted earlier, or None. Only the bot's own counts."""
    for c in comments:
        if MARKER in (c.get("body") or "") and (c.get("user") or {}).get("login") == BOT:
            return c
    return None


class GitHub:
    """Minimal GitHub REST API client for one pull request's comments."""

    def __init__(self, token, repo, api_url="https://api.github.com"):
        self.token = token
        self.base = f"{api_url}/repos/{repo}"

    def request(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "fas-numbering-check",
            },
        )
        with urllib.request.urlopen(req) as resp:
            return json.load(resp)

    def list_comments(self, pr):
        comments, page = [], 1
        while True:
            batch = self.request("GET", f"/issues/{pr}/comments?per_page=100&page={page}")
            comments += batch
            if len(batch) < 100:
                return comments
            page += 1

    def create_comment(self, pr, body):
        self.request("POST", f"/issues/{pr}/comments", {"body": body})

    def update_comment(self, comment_id, body):
        self.request("PATCH", f"/issues/comments/{comment_id}", {"body": body})


def make_client():
    return GitHub(
        os.environ["GITHUB_TOKEN"],
        os.environ["GITHUB_REPOSITORY"],
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )


def pull_request_number(override):
    if override is not None:
        return override
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        return json.load(f)["pull_request"]["number"]


def write_summary(text):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def sync_comment(client, pr, stale, body):
    """Create, edit, or resolve the comment so it matches the current result."""
    existing = find_comment(client.list_comments(pr))
    if stale:
        if existing is None:
            client.create_comment(pr, body)
        elif existing["body"] != body:
            client.update_comment(existing["id"], body)
    elif existing is not None and existing["body"] != build_resolved():
        client.update_comment(existing["id"], build_resolved())


def main(argv=None):
    default_dir = Path(__file__).resolve().parents[2] / "docs" / "fas"
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fas-dir", type=Path, default=default_dir, help="docs/fas directory")
    ap.add_argument("--print", action="store_true", help="print the comment; do not call GitHub")
    ap.add_argument("--pr", type=int, help="pull request number (default: from the event)")
    args = ap.parse_args(argv)

    plan = fas_renumber.build_plan(args.fas_dir)
    stale = is_stale(plan)
    diff = fas_renumber.diff_text(plan, args.fas_dir) if plan.changes else ""
    body = build_comment(plan, diff) if stale else build_resolved()

    summary = body if stale else "Numbering is consistent."
    if not stale and plan.warnings:
        summary += "\n\nWarnings:\n\n" + block("\n".join(plan.warnings))
    write_summary(summary)

    if args.print:
        print(body if stale else "Numbering is consistent.")
        return 1 if stale else 0

    try:
        sync_comment(make_client(), pull_request_number(args.pr), stale, body)
    except (urllib.error.URLError, KeyError, OSError) as e:
        # The result of the check does not depend on being able to comment.
        print(f"warning: could not update the pull request comment: {e}", file=sys.stderr)
    if stale:
        print("The FAS numbering is out of date or could not be checked.", file=sys.stderr)
        print(f"Run: {FIX_COMMAND}", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
