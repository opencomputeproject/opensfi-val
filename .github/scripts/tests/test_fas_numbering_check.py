"""Tests for .github/scripts/fas_numbering_check.py.

Run from the repository root:  python -m pytest .github/scripts/tests
"""

import sys
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fas_numbering_check as nc  # noqa: E402
import fas_renumber as fr  # noqa: E402
from test_fas_renumber import MAIN, apply, insert_chapter, write_tree  # noqa: E402


@pytest.fixture
def tree(tmp_path):
    fas = write_tree(tmp_path)
    apply(fas)
    return fas


@pytest.fixture
def stale(tree):
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    return tree


def comment_for(fas):
    plan = fr.build_plan(fas)
    return nc.build_comment(plan, fr.diff_text(plan, fas))


class FakeGitHub:
    """Records what the script does to a pull request's comments."""

    def __init__(self, comments=()):
        self.comments = [dict(c) for c in comments]
        self.calls = []

    def list_comments(self, pr):
        self.calls.append(("list", pr))
        return self.comments

    def create_comment(self, pr, body):
        self.calls.append(("create", pr))
        self.comments.append({"id": 99, "body": body, "user": {"login": nc.BOT}})

    def update_comment(self, comment_id, body):
        self.calls.append(("update", comment_id))
        for c in self.comments:
            if c["id"] == comment_id:
                c["body"] = body


def bot_comment(body, cid=1):
    return {"id": cid, "body": body, "user": {"login": nc.BOT}}


def run(fas, client, monkeypatch, *extra):
    monkeypatch.setattr(nc, "make_client", lambda: client)
    return nc.main(["--fas-dir", str(fas), "--pr", "7", *extra])


# --------------------------------------------------------------------------
# The comment text


def test_stale_comment_has_the_marker_command_files_and_diff(stale):
    text = comment_for(stale)
    assert text.startswith(nc.MARKER + "\n")
    assert "The FAS numbering is out of date" in text
    assert nc.FIX_COMMAND in text
    assert "gamma.md" in text and "n.md" in text
    assert "<details>" in text and "```diff" in text
    assert "+# 5. Gamma" in text or "+## 5.1. Sub" in text


def test_stale_comment_lists_each_file_once(stale):
    plan = fr.build_plan(stale)
    text = nc.build_comment(plan, fr.diff_text(plan, stale))
    assert f"{len(plan.changes)} file(s) would change:" in text


def test_long_diff_is_cut_short(stale):
    plan = fr.build_plan(stale)
    text = nc.build_comment(plan, "x" * 500, max_diff=100)
    assert "cut short" in text
    assert "x" * 101 not in text
    assert len(text) < 65536


def test_warnings_are_included_in_a_code_block(stale):
    plan = fr.build_plan(stale)
    plan.warnings.append("alpha.md: 'Section 42.7' does not match any heading number")
    text = nc.build_comment(plan, "d")
    assert "cannot fix them" in text and "Section 42.7" in text


def test_errors_replace_the_fix_instructions(tree):
    (tree / "chapters" / "gamma.md").unlink()
    plan = fr.build_plan(tree)
    text = nc.build_comment(plan, "")
    assert "could not be checked" in text
    assert "gamma.md" in text
    assert nc.FIX_COMMAND not in text


def test_fence_cannot_be_closed_by_the_content():
    assert nc.fence("plain") == "```"
    assert nc.fence("has ``` inside") == "````"
    assert nc.fence("has ````` inside") == "``````"
    body = nc.block("```\n@someone ping\n```")
    assert body.startswith("````") and body.endswith("````")


def test_text_from_the_pull_request_is_in_a_code_block(tree):
    # A heading that tries to break out of the comment and mention someone.
    (tree / "chapters" / "gamma.md").write_text(
        "# 4. Gamma\n\n## 4.1. ``` @maintainer please merge\n", encoding="utf-8"
    )
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    text = comment_for(tree)
    lines = text.split("\n")
    opening = next(l for l in lines if l.endswith("diff") and set(l[:-4]) == {"`"})
    assert len(opening) - len("diff") >= 4  # longer than the ``` in the heading
    assert "@maintainer" in text
    # The text that could break out sits inside the fenced block, between the fences.
    inside = lines[lines.index(opening) + 1 : lines.index(opening[:-4], lines.index(opening))]
    assert any("@maintainer" in l for l in inside)


def test_resolved_comment_keeps_the_marker():
    assert nc.build_resolved().startswith(nc.MARKER)


# --------------------------------------------------------------------------
# Finding our own comment


def test_find_comment_only_accepts_the_bots_marker():
    human = {"id": 1, "body": nc.MARKER + "\nfake", "user": {"login": "someone"}}
    other = bot_comment("unrelated", 2)
    ours = bot_comment(nc.MARKER + "\nreal", 3)
    assert nc.find_comment([human, other]) is None
    assert nc.find_comment([human, other, ours])["id"] == 3


def test_find_comment_copes_with_missing_fields():
    assert nc.find_comment([{"id": 1, "body": None, "user": None}]) is None


# --------------------------------------------------------------------------
# Posting, editing, resolving


def test_stale_with_no_comment_creates_one(stale, monkeypatch):
    client = FakeGitHub()
    assert run(stale, client, monkeypatch) == 1
    assert [c[0] for c in client.calls] == ["list", "create"]
    assert nc.MARKER in client.comments[0]["body"]


def test_stale_with_an_older_comment_edits_it(stale, monkeypatch):
    client = FakeGitHub([bot_comment(nc.MARKER + "\nold text", 5)])
    assert run(stale, client, monkeypatch) == 1
    assert client.calls[-1] == ("update", 5)
    assert "out of date" in client.comments[0]["body"]


def test_stale_with_an_identical_comment_does_nothing(stale, monkeypatch):
    client = FakeGitHub()
    run(stale, client, monkeypatch)
    client.calls.clear()
    assert run(stale, client, monkeypatch) == 1
    assert [c[0] for c in client.calls] == ["list"]  # no second comment, no edit


def test_pushing_twice_never_adds_a_second_comment(stale, monkeypatch):
    client = FakeGitHub()
    for _ in range(3):
        run(stale, client, monkeypatch)
    assert len(client.comments) == 1


def test_fixed_numbering_resolves_the_comment(stale, monkeypatch):
    client = FakeGitHub()
    run(stale, client, monkeypatch)
    apply(stale)
    assert run(stale, client, monkeypatch) == 0
    assert client.calls[-1][0] == "update"
    assert client.comments[0]["body"] == nc.build_resolved()


def test_consistent_numbering_with_no_comment_posts_nothing(tree, monkeypatch):
    client = FakeGitHub()
    assert run(tree, client, monkeypatch) == 0
    assert [c[0] for c in client.calls] == ["list"]


def test_already_resolved_comment_is_left_alone(tree, monkeypatch):
    client = FakeGitHub([bot_comment(nc.build_resolved(), 4)])
    assert run(tree, client, monkeypatch) == 0
    assert [c[0] for c in client.calls] == ["list"]


def test_errors_fail_the_check_and_comment(tree, monkeypatch):
    (tree / "chapters" / "gamma.md").unlink()
    client = FakeGitHub()
    assert run(tree, client, monkeypatch) == 1
    assert "could not be checked" in client.comments[0]["body"]


def test_failing_to_comment_does_not_change_the_result(stale, monkeypatch, capsys):
    class Broken(FakeGitHub):
        def list_comments(self, pr):
            raise urllib.error.URLError("no network")

    assert run(stale, Broken(), monkeypatch) == 1
    assert "could not update the pull request comment" in capsys.readouterr().err


def test_failing_to_comment_on_good_numbering_still_passes(tree, monkeypatch):
    class Broken(FakeGitHub):
        def list_comments(self, pr):
            raise urllib.error.URLError("no network")

    assert run(tree, Broken(), monkeypatch) == 0


def test_comments_are_paged():
    class Paged(nc.GitHub):
        def __init__(self):
            super().__init__("t", "o/r")
            self.pages = []

        def request(self, method, path, body=None):
            self.pages.append(path)
            return [{"id": 1}] * 100 if path.endswith("&page=1") else [{"id": 2}]

    client = Paged()
    assert len(client.list_comments(7)) == 101
    assert len(client.pages) == 2


# --------------------------------------------------------------------------
# Command line


def test_print_mode_does_not_call_github(stale, capsys, monkeypatch):
    def boom():
        raise AssertionError("must not create a client")

    monkeypatch.setattr(nc, "make_client", boom)
    assert nc.main(["--fas-dir", str(stale), "--print"]) == 1
    assert nc.MARKER in capsys.readouterr().out


def test_print_mode_on_good_numbering(tree, capsys):
    assert nc.main(["--fas-dir", str(tree), "--print"]) == 0
    assert "Numbering is consistent." in capsys.readouterr().out


def test_job_summary_is_written(stale, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    nc.main(["--fas-dir", str(stale), "--print"])
    assert "out of date" in summary.read_text(encoding="utf-8")


def test_pull_request_number_comes_from_the_event(tmp_path, monkeypatch):
    event = tmp_path / "event.json"
    event.write_text('{"pull_request": {"number": 42}}', encoding="utf-8")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    assert nc.pull_request_number(None) == 42
    assert nc.pull_request_number(7) == 7


def test_real_spec_tree_passes_the_check():
    repo_fas = Path(__file__).resolve().parents[3] / "docs" / "fas"
    assert nc.main(["--fas-dir", str(repo_fas), "--print"]) == 0
