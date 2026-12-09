"""Tests for .github/scripts/fas_renumber.py.

Run from the repository root:  python -m pytest .github/scripts/tests
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fas_renumber as fr  # noqa: E402

REPO_FAS = Path(__file__).resolve().parents[3] / "docs" / "fas"
MAIN = fr.MAIN_NAME

MAIN_TEXT = """\
# Version History

| Date | Notes |
|------|-------|
| 02 JUN | Added [Chapter 3 - Beta](chapters/beta.md#3-beta) and Appendix A. |

# Acknowledgements

Thanks.

# 1. Compliance

## 1.1. Openness

Open.

## 1.2. Efficiency

Efficient.

# 2. Alpha

[Read this chapter →](chapters/alpha.md)

# 3. Beta

[Read this chapter →](chapters/beta.md)

# 4. Gamma

[Read this chapter →](chapters/gamma.md)

# Appendix A - Extra Stuff

[Read this chapter →](chapters/appendix-a-extra-stuff.md)

# Appendix B - More Stuff

[Read this chapter →](chapters/appendix-b-more-stuff.md)
"""

ALPHA = """\
# 2. Alpha

## 2.1. First

Text.

## 2.2. Second

Text.
"""

BETA = """\
# 3. Beta

## 3.1. One

![Figure 3-1: A picture](../media/p.png)

**Figure 3-1: A picture**

## 3.2. Two

See Section 2.1 and [Appendix A - Extra
Stuff](appendix-a-extra-stuff.md#appendix-a---extra-stuff) and Appendix B.
The diagram ([Figure
3-1](beta.md#3-beta)) shows it. Go to [3.2. Two](beta.md#32-two).

```c
# 9. Not a heading
/* Figure 3-1 and Section 2.1 inside code stay as they are */
```
"""

GAMMA = """\
# 4. Gamma

## 4.1. Sub

### 4.1.1. Deep

### 4.1.2. Deeper

## 4.2. Sub two
"""

APP_A = "# Appendix A - Extra Stuff\n\nBody.\n"
APP_B = "# Appendix B - More Stuff\n\nBody.\n"


def put(path: Path, text: str, eol: str = "\n") -> None:
    """Write text with the given line ending, as it would be on disk."""
    path.write_bytes(text.replace("\n", eol).encode("utf-8"))


def write_tree(root: Path, main_text=MAIN_TEXT, eol="\n", **extra) -> Path:
    fas = root / "fas"
    (fas / "chapters").mkdir(parents=True)
    put(fas / MAIN, main_text, eol)
    files = {
        "alpha.md": ALPHA,
        "beta.md": BETA,
        "gamma.md": GAMMA,
        "appendix-a-extra-stuff.md": APP_A,
        "appendix-b-more-stuff.md": APP_B,
    }
    files.update(extra)
    for name, text in files.items():
        put(fas / "chapters" / name, text, eol)
    return fas


def read(fas: Path, name: str = MAIN) -> str:
    path = fas / name if name == MAIN else fas / "chapters" / name
    return path.read_text(encoding="utf-8")


def apply(fas: Path) -> fr.Plan:
    plan = fr.build_plan(fas)
    assert not plan.errors, plan.errors
    fr.write_plan(plan)
    return plan


@pytest.fixture
def tree(tmp_path):
    """A normalised tree: navigation generated, numbering consistent."""
    fas = write_tree(tmp_path)
    apply(fas)
    return fas


def insert_chapter(fas: Path, before: str, heading: str, filename: str, body: str):
    """Add a chapter stub before the main-file heading `before`, plus its file."""
    text = read(fas)
    stub = f"{heading}\n\n[Read this chapter →](chapters/{filename})\n\n"
    marker = f"# {before}\n"
    assert marker in text
    (fas / MAIN).write_text(text.replace(marker, stub + marker, 1), encoding="utf-8")
    (fas / "chapters" / filename).write_text(body, encoding="utf-8")


# --------------------------------------------------------------------------
# Helpers


@pytest.mark.parametrize(
    "heading, slug",
    [
        ("8.1. InitializeSilicon()", "81-initializesilicon"),
        ("5. Introducing - openSFI", "5-introducing---opensfi"),
        (
            "Appendix H- Deprecating SoCID from the openSFI API",
            "appendix-h--deprecating-socid-from-the-opensfi-api",
        ),
        ("9.3.5. OSIP.OSL — OS Launch Phase", "935-osiposl--os-launch-phase"),
        ("Appendix C - Unified Enumerated Stages List",
         "appendix-c---unified-enumerated-stages-list"),
    ],
)
def test_slugify_matches_github(heading, slug):
    assert fr.slugify(heading) == slug


def test_slugs_add_duplicate_suffixes():
    assert fr.slugs(["Notes", "Other", "Notes", "Notes"]) == [
        "notes", "other", "notes-1", "notes-2",
    ]


def test_iter_headings_ignores_code_fences():
    lines = ["# One", "```", "# not a heading", "```", "## Two", "text"]
    assert list(fr.iter_headings(lines)) == [(0, 1, "One"), (4, 2, "Two")]


# --------------------------------------------------------------------------
# No-op and idempotence


def test_real_spec_tree_is_consistent():
    """The checked-in Markdown must already be numbered consistently."""
    plan = fr.build_plan(REPO_FAS)
    assert plan.errors == []
    assert list(plan.changes) == [], [p.name for p in plan.changes]


def test_normalising_is_idempotent(tree):
    plan = fr.build_plan(tree)
    assert plan.errors == [] and plan.changes == {}


def test_navigation_format(tree):
    top = read(tree, "beta.md").split("\n")[0]
    assert top == (
        "[← 2. Alpha](alpha.md) | "
        f"[↑ Back to the specification](../{MAIN}#3-beta) | "
        "[4. Gamma →](gamma.md)"
    )
    # Same line repeated at the bottom, after a rule.
    assert read(tree, "beta.md").rstrip("\n").endswith("---\n\n" + top)


def test_navigation_edges(tree):
    # Chapter 2 points back at chapter 1, which lives in the main file.
    alpha = read(tree, "alpha.md").split("\n")[0]
    assert alpha.startswith(f"[← 1. Compliance](../{MAIN}#1-compliance) | ")
    # The last appendix has no "next" link.
    last = read(tree, "appendix-b-more-stuff.md").split("\n")[0]
    assert last.endswith(f"#appendix-b---more-stuff)")
    assert "→" not in last
    # The first appendix links forward and back.
    first = read(tree, "appendix-a-extra-stuff.md").split("\n")[0]
    assert "[← 4. Gamma](gamma.md)" in first
    assert "[Appendix B - More Stuff →](appendix-b-more-stuff.md)" in first


# --------------------------------------------------------------------------
# Inserting a chapter


@pytest.fixture
def with_new_chapter(tree):
    insert_chapter(
        tree, "3. Beta", "# 99. Brand New", "brand-new.md",
        "# 99. Brand New\n\n## 99.1. Part\n\nSee Section 3.2.\n",
    )
    plan = apply(tree)
    return tree, plan


def test_insert_renumbers_chapter_headings(with_new_chapter):
    fas, _ = with_new_chapter
    main = read(fas)
    for heading in ["# 2. Alpha", "# 3. Brand New", "# 4. Beta", "# 5. Gamma"]:
        assert heading in main
    assert "# 99." not in main
    assert read(fas, "beta.md").startswith("[← 3. Brand New](brand-new.md)")
    assert "# 4. Beta" in read(fas, "beta.md")


def test_insert_recounts_subheadings(with_new_chapter):
    fas, _ = with_new_chapter
    assert "## 4.1. One" in read(fas, "beta.md")
    assert "## 4.2. Two" in read(fas, "beta.md")
    gamma = read(fas, "gamma.md")
    for h in ["## 5.1. Sub", "### 5.1.1. Deep", "### 5.1.2. Deeper", "## 5.2. Sub two"]:
        assert h in gamma
    assert "## 3.1. Part" in read(fas, "brand-new.md")


def test_insert_creates_navigation_for_new_file(with_new_chapter):
    fas, _ = with_new_chapter
    lines = read(fas, "brand-new.md").split("\n")
    expected = (
        "[← 2. Alpha](alpha.md) | "
        f"[↑ Back to the specification](../{MAIN}#3-brand-new) | "
        "[4. Beta →](beta.md)"
    )
    assert lines[0] == expected
    assert lines[-2] == expected and lines[-3] == "" and lines[-4] == "---"


def test_insert_updates_neighbour_navigation(with_new_chapter):
    fas, _ = with_new_chapter
    assert "[3. Brand New →](brand-new.md)" in read(fas, "alpha.md").split("\n")[0]
    assert "[← 3. Brand New](brand-new.md)" in read(fas, "beta.md").split("\n")[0]
    assert "[← 4. Beta](beta.md)" in read(fas, "gamma.md").split("\n")[0]


def test_insert_updates_captions_and_references(with_new_chapter):
    fas, _ = with_new_chapter
    beta = read(fas, "beta.md")
    assert "![Figure 4-1: A picture]" in beta
    assert "**Figure 4-1: A picture**" in beta
    # A link text wrapped across a line is updated too, whitespace kept.
    assert "([Figure\n4-1](beta.md#4-beta))" in beta
    # Section references follow the heading they pointed at.
    assert "See Section 2.1 " in beta
    assert "See Section 4.2." in read(fas, "brand-new.md")


def test_insert_updates_anchors_and_link_text(with_new_chapter):
    fas, _ = with_new_chapter
    beta = read(fas, "beta.md")
    assert "[4.2. Two](beta.md#42-two)" in beta
    assert "(beta.md#4-beta)" in beta


def test_insert_leaves_code_fences_alone(with_new_chapter):
    fas, _ = with_new_chapter
    beta = read(fas, "beta.md")
    assert "# 9. Not a heading" in beta
    assert "Figure 3-1 and Section 2.1 inside code stay as they are" in beta


def test_insert_keeps_table_text_but_fixes_its_anchor(with_new_chapter):
    fas, _ = with_new_chapter
    row = [l for l in read(fas).split("\n") if l.startswith("| 02 JUN")][0]
    # The historical text is untouched; only the link target follows the heading.
    assert row == (
        "| 02 JUN | Added [Chapter 3 - Beta](chapters/beta.md#4-beta) and Appendix A. |"
    )


def test_second_run_after_insert_changes_nothing(with_new_chapter):
    fas, _ = with_new_chapter
    plan = fr.build_plan(fas)
    assert plan.errors == [] and plan.changes == {}


def test_number_typed_by_contributor_does_not_matter(tree):
    insert_chapter(tree, "3. Beta", "# 2. Typed Wrong", "new.md", "# Typed Wrong\n")
    apply(tree)
    assert "# 3. Typed Wrong" in read(tree)
    assert read(tree, "new.md").split("\n")[2] == "# 3. Typed Wrong"


def test_unnumbered_new_chapter_gets_a_number(tree):
    insert_chapter(tree, "3. Beta", "# Shiny", "shiny.md", "# Shiny\n\n## 1. Part\n")
    apply(tree)
    assert "# 3. Shiny" in read(tree)
    assert "## 3.1. Part" in read(tree, "shiny.md")


# --------------------------------------------------------------------------
# Removing and reordering


def test_removing_a_chapter_closes_the_gap(tree):
    text = read(tree).replace("# 3. Beta\n\n[Read this chapter →](chapters/beta.md)\n\n", "")
    (tree / MAIN).write_text(text, encoding="utf-8")
    apply(tree)
    assert "# 3. Gamma" in read(tree)
    assert "## 3.1. Sub" in read(tree, "gamma.md")
    assert "[← 2. Alpha](alpha.md)" in read(tree, "gamma.md").split("\n")[0]


def test_subheading_duplicates_are_recounted(tree):
    (tree / "chapters" / "alpha.md").write_text(
        "# 2. Alpha\n\n## 2.1. A\n\n## 2.1. B\n\n### 2.1.1. C\n\n## 2.7. D\n",
        encoding="utf-8",
    )
    apply(tree)
    alpha = read(tree, "alpha.md")
    for h in ["## 2.1. A", "## 2.2. B", "### 2.2.1. C", "## 2.3. D"]:
        assert h in alpha


def test_unnumbered_subheadings_are_left_alone(tree):
    (tree / "chapters" / "alpha.md").write_text(
        "# 2. Alpha\n\n## Notes\n\n## 2.1. A\n\n## Extra\n\n## 2.2. B\n", encoding="utf-8"
    )
    plan = apply(tree)
    assert plan.warnings == []
    alpha = read(tree, "alpha.md")
    assert "## Notes" in alpha and "## Extra" in alpha
    assert "## 2.1. A" in alpha and "## 2.2. B" in alpha


# --------------------------------------------------------------------------
# Appendices


def test_inserting_an_appendix_shifts_letters(tree):
    text = read(tree).replace(
        "# Appendix B - More Stuff",
        "# Appendix Z - Inserted\n\n[Read this chapter →](chapters/ins.md)\n\n# Appendix B - More Stuff",
    )
    (tree / MAIN).write_text(text, encoding="utf-8")
    (tree / "chapters" / "ins.md").write_text("# Appendix Z - Inserted\n", encoding="utf-8")
    apply(tree)
    assert "# Appendix B - Inserted" in read(tree)
    assert "# Appendix C - More Stuff" in read(tree)
    assert read(tree, "appendix-b-more-stuff.md").startswith("[← Appendix B - Inserted]")
    # Prose and link text follow the appendix they named.
    beta = read(tree, "beta.md")
    assert "[Appendix A - Extra\nStuff](appendix-a-extra-stuff.md" in beta
    assert "and Appendix C." in beta
    # The table row is historical text: untouched.
    assert "and Appendix A. |" in read(tree)


APP_B_SUBS = (
    "# Appendix B - More Stuff\n\n## B.1. First\n\n### B.1.1. Deep\n\n## B.2. Second\n"
)


def with_appendix_subsections(tree):
    put(tree / "chapters" / "appendix-b-more-stuff.md", APP_B_SUBS)
    gamma = tree / "chapters" / "gamma.md"
    gamma.write_text(
        gamma.read_text(encoding="utf-8").replace(
            "## 4.2. Sub two",
            "## 4.2. Sub two\n\nSee Appendix B.2 and [B.2. Second]"
            "(appendix-b-more-stuff.md#b2-second) and Appendix B.",
        ),
        encoding="utf-8",
    )
    apply(tree)


def test_appendix_subsections_follow_a_new_appendix(tree):
    with_appendix_subsections(tree)
    text = read(tree).replace(
        "# Appendix B - More Stuff",
        "# Appendix Z - Inserted\n\n[Read this chapter →](chapters/ins.md)\n\n# Appendix B - More Stuff",
    )
    (tree / MAIN).write_text(text, encoding="utf-8")
    (tree / "chapters" / "ins.md").write_text("# Appendix Z - Inserted\n", encoding="utf-8")
    apply(tree)
    b = read(tree, "appendix-b-more-stuff.md")
    for h in ["# Appendix C - More Stuff", "## C.1. First", "### C.1.1. Deep", "## C.2. Second"]:
        assert h in b
    gamma = read(tree, "gamma.md")
    assert "See Appendix C.2 and" in gamma  # prose reference follows the subsection
    assert "[C.2. Second](appendix-b-more-stuff.md#c2-second)" in gamma  # text and anchor
    assert "and Appendix C." in gamma
    assert fr.build_plan(tree).changes == {}


def test_appendix_subsections_are_recounted(tree):
    with_appendix_subsections(tree)
    put(
        tree / "chapters" / "appendix-b-more-stuff.md",
        "# Appendix B - More Stuff\n\n## B.1. A\n\n## B.1. B\n\n### B.1.1. C\n\n## B.9. D\n",
    )
    apply(tree)
    b = read(tree, "appendix-b-more-stuff.md")
    for h in ["## B.1. A", "## B.2. B", "### B.2.1. C", "## B.3. D"]:
        assert h in b


def test_subsection_reference_follows_recount(tree):
    with_appendix_subsections(tree)
    put(
        tree / "chapters" / "appendix-b-more-stuff.md",
        # A contributor inserted "New" at the top and did not renumber the rest.
        "# Appendix B - More Stuff\n\n## B.1. New\n\n## B.1. First\n\n## B.2. Second\n",
    )
    apply(tree)
    assert "## B.3. Second" in read(tree, "appendix-b-more-stuff.md")
    # "Second" was B.2 and is now B.3; the prose reference, link text and anchor follow.
    gamma = read(tree, "gamma.md")
    assert "See Appendix B.3 and" in gamma
    assert "[B.3. Second](appendix-b-more-stuff.md#b3-second)" in gamma


def test_trailing_dot_is_always_written(tree):
    put(
        tree / "chapters" / "appendix-b-more-stuff.md",
        "# Appendix B - More Stuff\n\n## B.1 No dot\n\n### B.1.1 No dot either\n",
    )
    alpha = tree / "chapters" / "alpha.md"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("## 2.1. First", "## 2.1 First"),
        encoding="utf-8",
    )
    apply(tree)
    assert "## B.1. No dot" in read(tree, "appendix-b-more-stuff.md")
    assert "### B.1.1. No dot either" in read(tree, "appendix-b-more-stuff.md")
    assert "## 2.1. First" in read(tree, "alpha.md")


def test_appendix_headings_are_not_taken_for_chapter_numbers(tree):
    # Appendix subsections are not numbered like chapter sections, and vice versa.
    put(
        tree / "chapters" / "appendix-b-more-stuff.md",
        "# Appendix B - More Stuff\n\n## 1. Digits\n\n## B.1. Letter\n",
    )
    apply(tree)
    b = read(tree, "appendix-b-more-stuff.md")
    assert "## 1. Digits" in b and "## B.1. Letter" in b


def test_appendix_heading_without_letter_gets_one(tree):
    text = read(tree).replace("# Appendix B - More Stuff", "# Appendix - More Stuff")
    (tree / MAIN).write_text(text, encoding="utf-8")
    apply(tree)
    assert "# Appendix B - More Stuff" in read(tree)


# --------------------------------------------------------------------------
# Warnings and errors


def test_caption_takes_the_number_of_its_chapter(tree):
    """A caption written with the wrong chapter number is corrected, not skipped."""
    gamma = tree / "chapters" / "gamma.md"
    gamma.write_text(
        gamma.read_text(encoding="utf-8").replace(
            "## 4.2. Sub two", "## 4.2. Sub two\n\n*Table 9-1: Wrong chapter.*\n\nSee Table 9-1."
        ),
        encoding="utf-8",
    )
    plan = apply(tree)
    assert plan.warnings == []
    assert "*Table 4-1: Wrong chapter.*" in read(tree, "gamma.md")
    assert "See Table 4-1." in read(tree, "gamma.md")


def test_corrected_caption_follows_later_renumbering(tree):
    gamma = tree / "chapters" / "gamma.md"
    text = gamma.read_text(encoding="utf-8").replace(
        "## 4.2. Sub two", "## 4.2. Sub two\n\n*Table 9-1: Wrong chapter.*"
    )
    gamma.write_text(text, encoding="utf-8")
    apply(tree)
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    apply(tree)
    assert "*Table 5-1: Wrong chapter.*" in read(tree, "gamma.md")


def test_reference_from_another_file_follows_the_corrected_caption(tree):
    gamma = tree / "chapters" / "gamma.md"
    gamma.write_text(
        gamma.read_text(encoding="utf-8").replace(
            "## 4.2. Sub two", "## 4.2. Sub two\n\n*Table 9-1: Wrong chapter.*"
        ),
        encoding="utf-8",
    )
    alpha = tree / "chapters" / "alpha.md"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("Text.", "See Table 9-1.", 1),
        encoding="utf-8",
    )
    apply(tree)
    assert "See Table 4-1." in read(tree, "alpha.md")


def test_caption_defined_in_two_chapters_is_ambiguous_from_outside(tree):
    for name, ch in (("alpha.md", "2"), ("gamma.md", "4")):
        path = tree / "chapters" / name
        path.write_text(
            path.read_text(encoding="utf-8") + "\n*Table 7-1: Same key.*\n", encoding="utf-8"
        )
    beta = tree / "chapters" / "beta.md"
    beta.write_text(
        beta.read_text(encoding="utf-8").replace("See Section 2.1", "See Table 7-1 and Section 2.1", 1),
        encoding="utf-8",
    )
    plan = fr.build_plan(tree)
    assert any("Table 7-1" in w and "more than one chapter" in w for w in plan.warnings)
    apply(tree)
    # Each chapter corrects its own caption; the outside reference is left alone.
    assert "*Table 2-1: Same key.*" in read(tree, "alpha.md")
    assert "*Table 4-1: Same key.*" in read(tree, "gamma.md")
    assert "See Table 7-1 and Section 2.1" in read(tree, "beta.md")


def test_captions_in_code_and_tables_are_ignored(tree):
    gamma = tree / "chapters" / "gamma.md"
    gamma.write_text(
        gamma.read_text(encoding="utf-8")
        + "\n```\nFigure 9-1: in code\n```\n\n| Table 9-1: in a table |\n",
        encoding="utf-8",
    )
    apply(tree)
    assert "Figure 9-1: in code" in read(tree, "gamma.md")
    assert "| Table 9-1: in a table |" in read(tree, "gamma.md")


def test_dangling_section_reference_warns(tree):
    alpha = tree / "chapters" / "alpha.md"
    alpha.write_text(
        alpha.read_text(encoding="utf-8").replace("Text.", "See Section 42.7.", 1),
        encoding="utf-8",
    )
    plan = fr.build_plan(tree)
    assert any("Section 42.7" in w for w in plan.warnings)
    assert plan.changes == {}  # nothing to rewrite; the reference is left as written


def test_ambiguous_section_reference_is_left_alone(tree):
    # Two headings both numbered 2.1 (a contributor forgot to renumber).
    insert_chapter(tree, "3. Beta", "# 2. Twin", "twin.md", "# 2. Twin\n\n## 2.1. Dup\n")
    (tree / "chapters" / "gamma.md").write_text(GAMMA + "\nSee Section 2.1.\n", encoding="utf-8")
    plan = fr.build_plan(tree)
    assert any("ambiguous" in w and "Section 2.1" in w for w in plan.warnings)


def test_missing_chapter_file_is_an_error(tree):
    (tree / "chapters" / "gamma.md").unlink()
    plan = fr.build_plan(tree)
    assert any("gamma.md" in e for e in plan.errors)
    assert plan.changes == {}


def test_chapter_after_appendix_is_an_error(tree):
    text = read(tree) + "\n# 5. Late\n\n[Read this chapter →](chapters/alpha.md)\n"
    (tree / MAIN).write_text(text, encoding="utf-8")
    plan = fr.build_plan(tree)
    assert any("after an appendix" in e for e in plan.errors)


def test_same_file_used_twice_is_an_error(tree):
    insert_chapter(tree, "3. Beta", "# Twice", "alpha.md", ALPHA)
    plan = fr.build_plan(tree)
    assert any("same file alpha.md" in e for e in plan.errors)


def test_missing_main_file_is_an_error(tmp_path):
    plan = fr.build_plan(tmp_path)
    assert plan.errors and "Main file not found" in plan.errors[0]


def test_title_mismatch_between_main_and_file_warns(tree):
    (tree / "chapters" / "alpha.md").write_text(
        "# 2. Alpha Renamed\n\n## 2.1. First\n", encoding="utf-8"
    )
    plan = fr.build_plan(tree)
    assert any("Alpha Renamed" in w and "differs" in w for w in plan.warnings)


# --------------------------------------------------------------------------
# Command line


def test_cli_dry_run_prints_diff_and_does_not_write(tree, capsys):
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    before = read(tree, "gamma.md")
    assert fr.main(["--fas-dir", str(tree)]) == 0
    out = capsys.readouterr()
    assert "+# 5. Gamma" in out.out or "+## 5.1. Sub" in out.out
    assert "would change" in out.err
    assert read(tree, "gamma.md") == before


def test_cli_check_exit_codes(tree, capsys):
    assert fr.main(["--fas-dir", str(tree), "--check"]) == 0
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    assert fr.main(["--fas-dir", str(tree), "--check"]) == 1


def test_cli_write_applies_and_then_check_passes(tree, capsys):
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    assert fr.main(["--fas-dir", str(tree), "--write"]) == 0
    assert "# 5. Gamma" in read(tree)
    assert fr.main(["--fas-dir", str(tree), "--check"]) == 0
    assert "Numbering is consistent." in capsys.readouterr().out


def test_cli_error_exits_2_and_writes_nothing(tree, capsys):
    (tree / "chapters" / "gamma.md").unlink()
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    assert fr.main(["--fas-dir", str(tree), "--write"]) == 2
    assert "error:" in capsys.readouterr().err
    assert "# 4. Gamma" in read(tree)


def test_help_explains_usage_output_and_exit_status(capsys):
    with pytest.raises(SystemExit) as e:
        fr.main(["--help"])
    assert e.value.code == 0
    text = capsys.readouterr().out
    for expected in ("--write", "--check", "--fas-dir", "exit status", "standard error",
                     "Numbering is consistent.", ".github/docs/fas-renumber.md"):
        assert expected in text


def test_guide_quotes_the_messages_the_script_prints():
    """The guide shows the script's real output, so it must not drift from it."""
    guide = (Path(__file__).resolve().parents[2] / "docs" / "fas-renumber.md").read_text(
        encoding="utf-8"
    )
    for message in ("Numbering is consistent.", "file(s) would change.", "Updated ", "error: "):
        assert message in guide


def test_write_and_check_are_mutually_exclusive(tree):
    with pytest.raises(SystemExit):
        fr.main(["--fas-dir", str(tree), "--write", "--check"])


# --------------------------------------------------------------------------
# Line endings


def raw(fas: Path, name: str = MAIN) -> bytes:
    path = fas / name if name == MAIN else fas / "chapters" / name
    return path.read_bytes()


def test_crlf_files_are_not_rewritten_when_nothing_changes(tmp_path):
    fas = write_tree(tmp_path, eol="\r\n")
    apply(fas)
    before = {n: raw(fas, n) for n in ("alpha.md", "beta.md", MAIN)}
    plan = fr.build_plan(fas)
    assert plan.changes == {}
    assert {n: raw(fas, n) for n in before} == before


def test_crlf_is_preserved_when_renumbering(tmp_path):
    fas = write_tree(tmp_path, eol="\r\n")
    apply(fas)
    text = (fas / MAIN).read_bytes().decode("utf-8")
    stub = "# New\r\n\r\n[Read this chapter →](chapters/new.md)\r\n\r\n"
    (fas / MAIN).write_bytes(
        text.replace("# 3. Beta\r\n", stub + "# 3. Beta\r\n", 1).encode("utf-8")
    )
    put(fas / "chapters" / "new.md", "# New\n", "\r\n")
    apply(fas)
    for name in ("alpha.md", "beta.md", "gamma.md", "new.md", MAIN):
        data = raw(fas, name)
        assert data.count(b"\n") == data.count(b"\r\n"), f"{name} has a bare LF"
    assert b"# 4. Beta" in raw(fas, "beta.md")
    # Navigation inserted into the new file uses the file's own line ending.
    assert raw(fas, "new.md").startswith("[← 2. Alpha](alpha.md)".encode("utf-8"))


def test_lf_files_stay_lf(tree):
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    apply(tree)
    assert b"\r" not in raw(tree, "beta.md") and b"\r" not in raw(tree)


def test_mixed_line_endings_warn(tmp_path):
    fas = write_tree(tmp_path)
    path = fas / "chapters" / "alpha.md"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n", 3))
    plan = fr.build_plan(fas)
    assert any("alpha.md" in w and "mixed line endings" in w for w in plan.warnings)


# --------------------------------------------------------------------------
# Files outside the spec directory (the check reads untrusted pull requests)


def test_link_to_a_file_outside_the_spec_directory_is_an_error(tmp_path):
    outside = tmp_path / "secret.md"
    outside.write_text("# Secret\n", encoding="utf-8")
    fas = write_tree(tmp_path)
    text = read(fas).replace("chapters/gamma.md", "../secret.md")
    (fas / MAIN).write_text(text, encoding="utf-8")
    plan = fr.build_plan(fas)
    assert any("outside the spec directory" in e for e in plan.errors)
    assert plan.changes == {}


def test_symlink_to_a_file_outside_the_spec_directory_is_an_error(tmp_path):
    outside = tmp_path / "secret.md"
    outside.write_text("# 4. Secret\n", encoding="utf-8")
    fas = write_tree(tmp_path)
    gamma = fas / "chapters" / "gamma.md"
    gamma.unlink()
    gamma.symlink_to(outside)
    plan = fr.build_plan(fas)
    assert any("outside the spec directory" in e for e in plan.errors)
    assert plan.changes == {}


def test_main_file_symlinked_outside_is_an_error(tmp_path):
    outside = tmp_path / "main.md"
    outside.write_text(MAIN_TEXT, encoding="utf-8")
    fas = write_tree(tmp_path)
    (fas / MAIN).unlink()
    (fas / MAIN).symlink_to(outside)
    plan = fr.build_plan(fas)
    assert any("main file" in e for e in plan.errors)


def test_symlink_inside_the_spec_directory_is_allowed(tmp_path):
    fas = write_tree(tmp_path)
    real = fas / "chapters" / "gamma.md"
    moved = fas / "gamma-real.md"
    real.rename(moved)
    real.symlink_to(moved)
    assert fr.build_plan(fas).errors == []


def test_diff_text_matches_the_changes(tree):
    insert_chapter(tree, "3. Beta", "# New", "n.md", "# New\n")
    plan = fr.build_plan(tree)
    diff = fr.diff_text(plan, tree)
    assert "--- a/chapters/gamma.md" in diff and "+++ b/chapters/gamma.md" in diff
    assert "+# 5. Gamma" in diff or "+## 5.1. Sub" in diff
