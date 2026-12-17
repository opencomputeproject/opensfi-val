#!/usr/bin/env python3
"""Keep the numbering of the openSFI FAS Markdown consistent.

The order of the top-level headings in the main file
(docs/fas/open_silicon_firmware_interface_openSFI_specification.md) is the
single source of truth. Each chapter has a heading in the main file, followed
by a "Read this chapter" link to its file in docs/fas/chapters/. Chapter 1 has
its body in the main file. From that order this script derives:

  - chapter numbers (1, 2, ...) and appendix letters (A, B, ...) in the
    top-level headings of the main file and of each chapter file
  - the hierarchical numbers of numbered subheadings (8.1., 8.4.2., ...)
  - the "previous | up | next" navigation line at the top and bottom of each
    chapter file (inserted if missing)
  - the anchors of links to renumbered headings, in every file
  - the number at the start of link text that repeats a heading
  - Figure and Table captions (Figure 9-1), and references to them
  - "Chapter N" / "Section N.M" / "Appendix X" references in prose

To add a chapter, add its heading and "Read this chapter" link to the main
file, create its file, and run this script with --write. The number you type
in the heading does not matter; the position does.

Lines that start with "|" (Markdown tables, such as the version history) and
fenced code blocks are not edited, except that link anchors in tables are kept
valid. Problems that cannot be fixed automatically are reported as warnings.

Usage:
  fas_renumber.py             show a diff of what would change (dry run)
  fas_renumber.py --write     apply the changes
  fas_renumber.py --check     exit 1 if anything would change (for CI)

Uses only the standard library.
"""

from __future__ import annotations

import argparse
import difflib
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

MAIN_NAME = "open_silicon_firmware_interface_openSFI_specification.md"

FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
# Numbered headings: number, optional trailing dot, rest (with its leading space).
NUM_RE = re.compile(r"^(\d+(?:\.\d+)*)(\.?)(\s.*|)$")  # "8.4.2. Title"
SUBNUM_RE = re.compile(r"^([A-Z](?:\.\d+)+)(\.?)(\s.*|)$")  # "G.3.1. Title"
ANY_NUM_RE = re.compile(r"^((?:\d+|[A-Z](?=\.\d))(?:\.\d+)*)(\.?)(\s.*|)$")
LABEL_RE = re.compile(r"(?:\d+|[A-Z](?=\.\d))(?:\.\d+)*")  # a number inside link text
APPX_RE = re.compile(r"^Appendix\b(?:\s+([A-Z])\b)?")
FILE_LINK_RE = re.compile(r"\]\((?P<path>[^)#\s]+\.md)(?:#[^)\s]*)?\)")
LINK_RE = re.compile(r"\[(?P<text>[^\[\]]*)\]\((?P<target>[^)\s]+)\)")
CAPTION_DEF_RE = re.compile(r"(?:^|[\s*_>])(Figure|Table)\s+(\d+)-(\d+)\s*:")
CAPTION_REF_RE = re.compile(r"\b(Figure|Table)(\s+)(\d+)-(\d+)\b")
SECTION_REF_RE = re.compile(r"\b((?:Chapter|Section)s?\s+)(\d+(?:\.\d+)*|[A-Z](?:\.\d+)+)\b")
APPX_REF_RE = re.compile(r"\b(Appendix\s+)([A-Z])((?:\.\d+)+)?\b")
NAV_START = ("[←", "[↑")


# --------------------------------------------------------------------------
# Data


@dataclass
class Entry:
    """A top-level chapter or appendix, in the order of the main file."""

    kind: str  # "chapter" or "appendix"
    label: str  # new label: "9" or "E"
    old_label: str  # label as written today ("" if none)
    main_old: str  # heading text in the main file, as written
    main_new: str  # heading text in the main file, renumbered
    path: Path | None  # chapter file; None if the body is in the main file
    main_idx: int  # line of the heading in the main file


@dataclass
class Heading:
    idx: int
    level: int
    old: str
    new: str


@dataclass
class Plan:
    changes: dict = field(default_factory=dict)  # Path -> (old text, new text), LF newlines
    eols: dict = field(default_factory=dict)  # Path -> "\n" or "\r\n", as found on disk
    warnings: list = field(default_factory=list)
    errors: list = field(default_factory=list)


# --------------------------------------------------------------------------
# Helpers


def slugify(text: str) -> str:
    """GitHub's heading anchor: lowercase, drop punctuation, spaces to hyphens."""
    s = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return s.replace(" ", "-")


def slugs(texts):
    """Slugs for a file's headings in order, with GitHub's -1, -2 duplicate suffixes."""
    seen: dict[str, int] = {}
    out = []
    for t in texts:
        s = slugify(t)
        n = seen.get(s, 0)
        seen[s] = n + 1
        out.append(s if n == 0 else f"{s}-{n}")
    return out


def iter_headings(lines):
    """Yield (line index, level, text) for ATX headings outside code fences."""
    fenced = False
    for i, line in enumerate(lines):
        if FENCE_RE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        m = HEADING_RE.match(line)
        if m:
            yield i, len(m.group(1)), m.group(2)


def map_prose(text: str, fn) -> str:
    """Apply fn to each run of lines that is outside fenced code blocks."""
    result, run, fenced = [], [], False

    def flush():
        if run:
            joined = "\n".join(run)
            result.append(joined if fenced else fn(joined))
            run.clear()

    for line in text.split("\n"):
        if FENCE_RE.match(line):
            flush()
            result.append(line)
            fenced = not fenced
        else:
            run.append(line)
    flush()
    return "\n".join(result)


def line_is_skipped(text: str, pos: int) -> bool:
    """True if the line containing pos is a table row or a heading."""
    start = text.rfind("\n", 0, pos) + 1
    return text[start : start + 1] in ("|", "#")


def read_file(path: Path, warnings: list) -> tuple[str, str]:
    """Read a file as LF text and report its line ending ("\\n" or "\\r\\n")."""
    raw = path.read_bytes().decode("utf-8")
    crlf = raw.count("\r\n")
    lf = raw.count("\n") - crlf
    if crlf and lf:
        warnings.append(f"{path.name}: mixed line endings; a rewrite will use only one")
    return raw.replace("\r\n", "\n"), ("\r\n" if crlf >= lf and crlf else "\n")


def write_plan(plan: "Plan") -> None:
    """Write the changed files, keeping each file's original line ending."""
    for path, (_, new) in plan.changes.items():
        path.write_bytes(new.replace("\n", plan.eols[path]).encode("utf-8"))


def relpath(target: Path, from_file: Path) -> str:
    return Path(os.path.relpath(target, from_file.parent)).as_posix()


def norm(text: str) -> str:
    """Link text with arrows and emphasis removed and whitespace collapsed."""
    return " ".join(re.sub(r"[←→↑*]", " ", text).split())


# --------------------------------------------------------------------------
# Reading the main file


def parse_main(lines, fas_dir: Path, errors: list) -> list[Entry]:
    tops = [(i, t) for i, level, t in iter_headings(lines) if level == 1]
    first = next((k for k, (_, t) in enumerate(tops) if NUM_RE.match(t)), None)
    if first is None:
        errors.append("No numbered chapter heading found in the main file")
        return []
    all_headings = [i for i, _, _ in iter_headings(lines)]
    entries: list[Entry] = []
    chapter_no, appendix_no, seen_appendix = 0, 0, False
    for i, text in tops[first:]:
        nxt = next((h for h in all_headings if h > i), len(lines))
        link = next(
            (m for j in range(i + 1, nxt) if (m := FILE_LINK_RE.search(lines[j]))), None
        )
        path = (fas_dir / link.group("path")).resolve() if link else None
        if APPX_RE.match(text):
            seen_appendix = True
            appendix_no += 1
            if appendix_no > 26:
                errors.append("More than 26 appendices; letters would run out")
                break
            label = chr(ord("A") + appendix_no - 1)
            m = APPX_RE.match(text)
            kind, old_label = "appendix", m.group(1) or ""
            new = APPX_RE.sub(f"Appendix {label}", text, count=1)
        else:
            if seen_appendix:
                errors.append(f"Chapter '{text}' comes after an appendix; move it up")
            chapter_no += 1
            label = str(chapter_no)
            m = NUM_RE.match(text)
            kind, old_label = "chapter", (m.group(1) if m else "")
            new = relabel_chapter(text, label)
        entries.append(Entry(kind, label, old_label, text, new, path, i))
    return entries


def relabel_chapter(text: str, label: str) -> str:
    m = NUM_RE.match(text)
    if m:
        return f"{label}.{m.group(3)}"
    return f"{label}. {text}"


# --------------------------------------------------------------------------
# Renumbering headings


def plan_headings(lines, entry_at: dict[int, Entry], warnings: list, name: str):
    """Return a Heading for every heading in lines, with its renumbered text.

    Numbered subheadings are recounted under their chapter ("8.1.") or
    appendix ("G.1."). The number always gets a trailing dot.
    """
    result: list[Heading] = []
    prefix = None  # new chapter number or appendix letter, while inside one
    sub_re = NUM_RE  # how a numbered subheading looks in this chapter or appendix
    counters = [0] * 8
    for idx, level, text in iter_headings(lines):
        new = text
        if level == 1:
            entry = entry_at.get(idx)
            prefix = None
            counters = [0] * 8
            if entry is not None:
                new = entry.main_new if name == "main" else retitle(text, entry)
                prefix = entry.label
                sub_re = NUM_RE if entry.kind == "chapter" else SUBNUM_RE
        elif prefix is not None:
            m = sub_re.match(text)
            if m:
                counters[level] += 1
                for deeper in range(level + 1, 8):
                    counters[deeper] = 0
                counts = [str(counters[lv]) for lv in range(2, level + 1)]
                if "0" in counts:
                    warnings.append(
                        f"{name}: line {idx + 1}: heading level skipped before '{text}'"
                    )
                new = f"{'.'.join([prefix] + counts)}.{m.group(3)}"
        result.append(Heading(idx, level, text, new))
    return result


def retitle(text: str, entry: Entry) -> str:
    """Renumber a chapter file's own top-level heading."""
    if entry.kind == "appendix":
        return APPX_RE.sub(f"Appendix {entry.label}", text, count=1)
    return relabel_chapter(text, entry.label)


# --------------------------------------------------------------------------
# The plan


def build_plan(fas_dir: Path) -> Plan:
    plan = Plan()
    fas_dir = fas_dir.resolve()
    main_path = fas_dir / MAIN_NAME
    if not main_path.is_file():
        plan.errors.append(f"Main file not found: {main_path}")
        return plan
    if not main_path.resolve().is_relative_to(fas_dir):
        plan.errors.append("The main file is a link to a file outside the spec directory")
        return plan

    texts: dict[Path, str] = {}
    texts[main_path], plan.eols[main_path] = read_file(main_path, plan.warnings)
    main_lines = texts[main_path].split("\n")
    entries = parse_main(main_lines, fas_dir, plan.errors)

    seen_files: dict[Path, str] = {}
    for e in entries:
        if e.path is None:
            continue
        if not e.path.is_relative_to(fas_dir):
            # The check reads files from pull requests, so never follow a link
            # or a symlink out of the spec directory.
            plan.errors.append(
                f"Chapter file for '{e.main_old}' is outside the spec directory: {e.path.name}"
            )
        elif not e.path.is_file():
            plan.errors.append(f"Chapter file not found for '{e.main_old}': {e.path}")
        elif e.path in seen_files:
            plan.errors.append(
                f"'{e.main_old}' and '{seen_files[e.path]}' use the same file {e.path.name}"
            )
        else:
            seen_files[e.path] = e.main_old
            texts[e.path], plan.eols[e.path] = read_file(e.path, plan.warnings)
    if plan.errors:
        return plan

    # Headings, old and new, for every file.
    main_entry_at = {e.main_idx: e for e in entries}
    # Chapters before the first numbered one (front matter) have no entry.
    headings: dict[Path, list[Heading]] = {
        main_path: plan_headings(main_lines, main_entry_at, plan.warnings, "main")
    }
    for e in entries:
        if e.path is None:
            continue
        lines = texts[e.path].split("\n")
        first_h1 = next((i for i, lv, _ in iter_headings(lines) if lv == 1), None)
        entry_at = {first_h1: e} if first_h1 is not None else {}
        headings[e.path] = plan_headings(lines, entry_at, plan.warnings, e.path.name)
        if first_h1 is None:
            plan.warnings.append(f"{e.path.name}: no top-level heading")
        elif e.kind == "chapter":
            old_title = NUM_RE.sub(r"\3", e.main_old).strip()
            file_title = NUM_RE.sub(r"\3", headings[e.path][0].old).strip()
            if old_title != file_title:
                plan.warnings.append(
                    f"{e.path.name}: heading '{file_title}' differs from the main "
                    f"file heading '{old_title}'"
                )

    # Anchor maps (old slug -> new slug) and old slug -> Heading, per file.
    anchor_map: dict[Path, dict[str, str]] = {}
    by_old_slug: dict[Path, dict[str, Heading]] = {}
    for path, hs in headings.items():
        old_s = slugs([h.old for h in hs])
        new_s = slugs([h.new for h in hs])
        anchor_map[path] = {o: n for o, n in zip(old_s, new_s) if o != n}
        by_old_slug[path] = dict(zip(old_s, hs))

    # Number maps for references in prose and captions.
    num_map: dict[str, set[str]] = {}
    for path, hs in headings.items():
        for h in hs:
            mo, mn = ANY_NUM_RE.match(h.old), ANY_NUM_RE.match(h.new)
            if mo and mn:
                num_map.setdefault(mo.group(1), set()).add(mn.group(1))
    appx_map: dict[str, set[str]] = {}
    for e in entries:
        if e.kind == "appendix" and e.old_label:
            appx_map.setdefault(e.old_label, set()).add(e.label)
    caption_maps = build_caption_maps(entries, texts)

    # Rewrite every file.
    for path, text in texts.items():
        new_text = rewrite_file(
            path, text, headings[path], entries, texts, headings, anchor_map,
            by_old_slug, num_map, appx_map, caption_maps, main_path, plan.warnings,
        )
        if new_text != text:
            plan.changes[path] = (text, new_text)
    return plan


def build_caption_maps(entries, texts):
    """Find the Figure and Table captions defined in each numbered chapter file.

    A caption takes the number of the chapter that contains it, whatever
    number it is written with. Returns:
      per_file: {file: {(kind, written chapter, seq): new chapter}}
      shared:   the same map across all files, for references from other files
      ambiguous: keys that are defined in more than one file
    """
    per_file: dict[Path, dict[tuple, str]] = {}
    definers: dict[tuple, set[Path]] = {}
    for e in entries:
        if e.path is None or e.kind != "chapter":
            continue
        fenced = False
        for line in texts[e.path].split("\n"):
            if FENCE_RE.match(line):
                fenced = not fenced
            if fenced or line.startswith("|"):
                continue
            for m in CAPTION_DEF_RE.finditer(line):
                key = (m.group(1), m.group(2), m.group(3))
                per_file.setdefault(e.path, {})[key] = e.label
                definers.setdefault(key, set()).add(e.path)
    ambiguous = {k for k, files in definers.items() if len(files) > 1}
    shared = {k: v for files in per_file.values() for k, v in files.items() if k not in ambiguous}
    return per_file, shared, ambiguous


def rewrite_file(path, text, hs, entries, texts, headings, anchor_map, by_old_slug,
                 num_map, appx_map, caption_maps, main_path, warnings):
    per_file, shared, ambiguous = caption_maps
    lines = text.split("\n")
    for h in hs:
        if h.new != h.old:
            lines[h.idx] = f"{'#' * h.level} {h.new}"
    body = "\n".join(lines)
    name = path.name

    def fix_links(chunk: str) -> str:
        def sub(m):
            target = m.group("target")
            if "://" in target or target.startswith("mailto:"):
                return m.group(0)
            tpath, _, anchor = target.partition("#")
            tfile = (path.parent / tpath).resolve() if tpath else path
            if tfile not in headings:
                return m.group(0)
            new_target, text_out = target, m.group("text")
            if anchor and anchor in anchor_map[tfile]:
                new_target = f"{tpath}#{anchor_map[tfile][anchor]}"
            if not line_is_skipped(chunk, m.start()):
                h = linked_heading(tfile, anchor)
                if h and h.old != h.new and not APPX_RE.match(h.old):
                    newnum = ANY_NUM_RE.match(h.new)
                    if newnum and norm(m.group("text")) == norm(h.old):
                        text_out = LABEL_RE.sub(newnum.group(1), m.group("text"), count=1)
            return f"[{text_out}]({new_target})"

        return LINK_RE.sub(sub, chunk)

    def linked_heading(tfile, anchor):
        if anchor:
            return by_old_slug[tfile].get(anchor)
        if tfile != main_path:
            return next((h for h in headings[tfile] if h.level == 1), None)
        return None

    def fix_prose(chunk: str) -> str:
        def skip(m):
            return line_is_skipped(chunk, m.start())

        def cap(m):
            if skip(m):
                return m.group(0)
            key = (m.group(1), m.group(3), m.group(4))
            new = per_file.get(path, {}).get(key)
            if new is None and key in ambiguous:
                warnings.append(
                    f"{name}: '{m.group(1)} {m.group(3)}-{m.group(4)}' is defined in "
                    f"more than one chapter; left unchanged"
                )
                return m.group(0)
            if new is None:
                new = shared.get(key)
            return f"{m.group(1)}{m.group(2)}{new}-{m.group(4)}" if new else m.group(0)

        def sec(m):
            if skip(m):
                return m.group(0)
            targets = num_map.get(m.group(2))
            if targets is None:
                warnings.append(
                    f"{name}: '{m.group(0)}' does not match any heading number"
                )
                return m.group(0)
            if len(targets) > 1:
                warnings.append(
                    f"{name}: '{m.group(0)}' is ambiguous (several headings use "
                    f"that number); left unchanged"
                )
                return m.group(0)
            return f"{m.group(1)}{next(iter(targets))}"

        def app(m):
            if skip(m):
                return m.group(0)
            if m.group(3):  # "Appendix G.2": follow the subsection
                targets = num_map.get(m.group(2) + m.group(3))
                if targets and len(targets) == 1:
                    return f"{m.group(1)}{next(iter(targets))}"
            targets = appx_map.get(m.group(2))
            if targets and len(targets) == 1:
                return f"{m.group(1)}{next(iter(targets))}{m.group(3) or ''}"
            return m.group(0)

        chunk = CAPTION_REF_RE.sub(cap, chunk)
        chunk = SECTION_REF_RE.sub(sec, chunk)
        return APPX_REF_RE.sub(app, chunk)

    body = map_prose(body, fix_links)
    body = map_prose(body, fix_prose)

    entry = next((e for e in entries if e.path == path), None)
    if entry is not None:
        body = set_navigation(body, path, entry, entries, main_path)
    return body


def set_navigation(body, path, entry, entries, main_path):
    """Write the previous | up | next line at the top and bottom of a chapter file."""
    i = entries.index(entry)
    main_slug = [slugify(e.main_new) for e in entries]

    def target(e: Entry) -> str:
        if e.path is not None:
            return relpath(e.path, path)
        return f"{relpath(main_path, path)}#{main_slug[entries.index(e)]}"

    parts = []
    if i > 0:
        parts.append(f"[← {entries[i - 1].main_new}]({target(entries[i - 1])})")
    parts.append(
        f"[↑ Back to the specification]({relpath(main_path, path)}#{main_slug[i]})"
    )
    if i + 1 < len(entries):
        parts.append(f"[{entries[i + 1].main_new} →]({target(entries[i + 1])})")
    nav = " | ".join(parts)

    lines = body.split("\n")
    nonblank = [k for k, l in enumerate(lines) if l.strip()]
    top = nonblank[0] if nonblank else None
    if top is not None and lines[top].startswith(NAV_START):
        lines[top] = nav
    else:
        lines[0:0] = [nav, ""]
    nonblank = [k for k, l in enumerate(lines) if l.strip()]
    bottom = nonblank[-1]
    if bottom != nonblank[0] and lines[bottom].startswith(NAV_START):
        lines[bottom] = nav
    else:
        while lines and lines[-1] == "":
            lines.pop()
        lines += ["", "---", "", nav, ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Command line


def diff_text(plan: Plan, fas_dir: Path) -> str:
    """The changes in the plan as a unified diff, with paths relative to fas_dir."""
    out = []
    for path, (old, new) in plan.changes.items():
        rel = path.relative_to(fas_dir.resolve()).as_posix()
        out.extend(
            difflib.unified_diff(
                old.splitlines(keepends=True),
                new.splitlines(keepends=True),
                f"a/{rel}",
                f"b/{rel}",
            )
        )
    return "".join(out)


def show_diff(plan: Plan, fas_dir: Path) -> None:
    sys.stdout.write(diff_text(plan, fas_dir))


HELP_EPILOG = """\
examples (run from the repository root):
  python3 .github/scripts/fas_renumber.py            show a diff, change nothing
  python3 .github/scripts/fas_renumber.py --write    apply the changes
  python3 .github/scripts/fas_renumber.py --check    exit 1 if anything would change

output:
  The diff goes to standard output. Warnings, errors, and the
  "N file(s) would change." summary go to standard error.
  "Numbering is consistent." means there is nothing to do.

exit status:
  0  nothing to do, or the changes were shown or written
  1  --check found changes that would be made
  2  an error was found; nothing was written

See .github/docs/fas-renumber.md for the full guide.
"""


def main(argv=None) -> int:
    default_dir = Path(__file__).resolve().parents[2] / "docs" / "fas"
    ap = argparse.ArgumentParser(
        description=__doc__.split("\n")[0],
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--fas-dir", type=Path, default=default_dir, help="docs/fas directory")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true", help="apply the changes")
    mode.add_argument("--check", action="store_true", help="exit 1 if anything would change")
    args = ap.parse_args(argv)

    plan = build_plan(args.fas_dir)
    for e in plan.errors:
        print(f"error: {e}", file=sys.stderr)
    for w in plan.warnings:
        print(f"warning: {w}", file=sys.stderr)
    if plan.errors:
        return 2

    if args.write:
        write_plan(plan)
        print(f"Updated {len(plan.changes)} file(s).")
        return 0
    show_diff(plan, args.fas_dir)
    if plan.changes:
        print(f"{len(plan.changes)} file(s) would change.", file=sys.stderr)
        return 1 if args.check else 0
    print("Numbering is consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
