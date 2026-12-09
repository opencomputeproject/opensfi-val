# Keeping the FAS numbering consistent

`.github/scripts/fas_renumber.py` keeps the chapter, section, and appendix
numbers in the openSFI FAS Markdown (`docs/fas/`) consistent. Use it whenever
you add, remove, or reorder a chapter or appendix.

## Quick start

From the repository root. You need Python 3 and nothing else.

```bash
python3 .github/scripts/fas_renumber.py          # 1. see what would change
python3 .github/scripts/fas_renumber.py --write  # 2. apply it
python3 .github/scripts/fas_renumber.py --check  # 3. confirm: prints "Numbering is consistent."
```

Then review `git diff` and commit. If step 3 prints anything else, see
[Expected output](#expected-output).

## Why it exists

The FAS is split into a main file and one file per chapter. The numbers are
written into the text itself, in several places:

- the headings (`# 8. API Definition`, `## 8.4.2. …`)
- the navigation line at the top and bottom of every chapter file
- the anchors of links (`#8-api-definition`), which include the number
- the text of links that repeat a heading (`[7. SoC Support… →]`)
- figure and table captions (`Figure 9-1`)
- references in prose (`Section 8.2`, `Appendix E`)

Adding a chapter shifts every later number, so every one of those places
would have to be edited by hand, in many files. The script does it for you.

## What it does

The order of the top-level headings in the main file
(`docs/fas/open_silicon_firmware_interface_openSFI_specification.md`) is the
single source of truth. The script reads that order and rewrites everything
that depends on it. **The number you type in a heading does not matter; its
position does.**

| It rewrites | Example |
|---|---|
| Chapter numbers and appendix letters, in the main file and in each chapter file | `# 8. API Definition` → `# 9. API Definition` |
| Subheading numbers, recounted hierarchically under their chapter or appendix. Unnumbered subheadings are left alone. | `### 8.4.2. Foo` → `### 9.4.2. Foo`; `## G.2. Boot Modes` → `## H.2. Boot Modes` |
| The `previous \| up \| next` navigation line at the top and bottom of each chapter file, inserted if missing | `[← 8. API…](api-definition.md) \| [↑ Back to the specification](…) \| [10. …→](…)` |
| Link anchors, in every file | `#8-api-definition` → `#9-api-definition` |
| Link text that repeats a heading | `[8.2. Foo](…#82-foo)` → `[9.2. Foo](…#92-foo)` |
| Figure and Table captions and references to them, including alt text and link text wrapped across lines. A caption always takes the number of the chapter that contains it, whatever number it is written with. | `Figure 9-1` → `Figure 10-1`; `Table 10-1` in chapter 9 → `Table 9-1` |
| `Chapter N`, `Section N.M`, `Appendix X`, and `Appendix X.N` references in prose | `Section 8.2` → `Section 9.2`; `Appendix G.2` → `Appendix H.2` |

### What it leaves alone

- **Markdown table rows**, such as the version history. The historical wording
  is not changed. Link *anchors* inside table rows are still updated so the
  links keep working.
- **Fenced code blocks.**
- **Unnumbered headings**, such as Acknowledgements and the other front matter.
- **The wording of headings and titles.** Only numbers and letters change.
- **Anything it cannot fix safely.** These are reported as warnings (see
  [Warnings and errors](#warnings-and-errors)).

## Numbering style

- A numbered heading always ends its number with a dot: `## 8.1. Title`,
  `### G.3.1. Title`. The script adds the dot if it is missing.
- Chapter headings use digits (`8.1.`). Subheadings inside an appendix use
  the appendix letter (`G.1.`, `G.1.1.`). Top-level appendix headings carry a
  letter but no number: `# Appendix G - Title`.
- Number the subheadings however you like when you add one; the script
  recounts them from their position.

## Usage

Run it from the repository root. It needs Python 3 and nothing else.

```bash
python3 .github/scripts/fas_renumber.py            # dry run: print a diff
python3 .github/scripts/fas_renumber.py --write    # apply the changes
python3 .github/scripts/fas_renumber.py --check    # exit 1 if anything would change
```

| Option | Meaning |
|---|---|
| *(none)* | Dry run. Prints a unified diff and a count of files that would change. Writes nothing. |
| `--write` | Applies the changes to the files. |
| `--check` | Prints the diff and exits with status 1 if anything would change. Intended for CI. |
| `--fas-dir DIR` | The `docs/fas` directory to use. Defaults to the one in this repository. |

`--write` and `--check` cannot be combined.

**Exit status:** `0` when it succeeded (or, with `--check`, nothing would
change), `1` with `--check` when something would change, `2` when it found an
error and wrote nothing.

### Expected output

The diff goes to standard output. Warnings, errors, and the
`N file(s) would change.` summary go to standard error.

**Nothing to do.** Exit status 0.

```text
$ python3 .github/scripts/fas_renumber.py
Numbering is consistent.
```

**Dry run after adding a chapter.** It prints a unified diff, then the
summary. Exit status 0. With `--check` the output is the same but the exit
status is 1.

```text
$ python3 .github/scripts/fas_renumber.py
--- a/open_silicon_firmware_interface_openSFI_specification.md
+++ b/open_silicon_firmware_interface_openSFI_specification.md
@@ -132,31 +132,31 @@
-# Data Classification
+# 8. Data Classification
 
 [Read this chapter →](chapters/data-classification.md)
 
-# 8. API Definition
+# 9. API Definition
...
10 file(s) would change.
```

The diff covers every file that changes. Adding one chapter in the middle of
the current spec changes 10 files: the main file, and the navigation, headings,
anchors, and captions of the later chapters.

**Applying it.** Exit status 0. Run `--check` afterwards to confirm.

```text
$ python3 .github/scripts/fas_renumber.py --write
Updated 10 file(s).
$ python3 .github/scripts/fas_renumber.py --check
Numbering is consistent.
```

**A warning.** The script still runs and shows the diff. It lists what it
cannot fix, so fix it by hand.

```text
warning: new.md: 'Section 99.1' does not match any heading number
```

**An error.** Nothing is written. Exit status 2.

```text
error: Chapter file not found for 'New Chapter': /path/to/docs/fas/chapters/new.md
```

In the version history table the script changes link anchors only, never the
wording. For example `[Section 8.2](…#82-…)` keeps its text and gets the new
anchor, so the link still works. That is expected.

### Adding a chapter

1. In the main file, add the chapter heading and a "Read this chapter" link at
   the position you want. The number in the heading can be anything, or
   omitted.

   ```markdown
   # New Chapter Title

   [Read this chapter →](chapters/new-chapter.md)
   ```

2. Create `docs/fas/chapters/new-chapter.md` with a top-level heading and your
   content. You do not need to write the navigation lines.
3. Run `python3 .github/scripts/fas_renumber.py` and read the diff.
4. Run it again with `--write`.
5. Fix any warnings it printed by hand, then commit.

Removing or reordering a chapter works the same way: change the main file, then
run the script.

Appendices work the same way. A heading that starts with `Appendix` is an
appendix and gets the next letter. Chapters must come before appendices.

### Running the tests

```bash
python -m pytest .github/scripts/tests
```

One test checks that the Markdown checked in under `docs/fas/` needs no
changes, so the tests fail if the tree has fallen out of step.

## How it works

### Processing steps

```mermaid
flowchart TD
    A[Read the main file] --> B[Find the top-level headings<br/>in order]
    B --> C[Number them: chapters 1, 2, 3...<br/>then appendices A, B, C...<br/>using position only]
    C --> D{Errors?<br/>missing file, chapter after<br/>an appendix, file used twice}
    D -- yes --> X[Print errors, exit 2,<br/>write nothing]
    D -- no --> E[Read each chapter file]
    E --> F[Compute the new text of every heading<br/>and recount numbered subheadings]
    F --> G[Build maps from the old to the new:<br/>anchors, section numbers,<br/>appendix letters, caption chapters]
    G --> H[Rewrite each file]
    H --> H1[Headings]
    H1 --> H2[Link anchors and link text]
    H2 --> H3[Captions, Section/Chapter and<br/>Appendix references]
    H3 --> H4[Navigation lines]
    H4 --> I{Any file changed?}
    I -- no --> J[Print: Numbering is consistent]
    I -- yes --> K{Mode}
    K -- dry run --> L[Print diff]
    K -- --check --> M[Print diff, exit 1]
    K -- --write --> N[Write the files]
```

Every rewrite works from the headings as they are written today and the
numbers they should have. A link anchor that matches an old heading is
replaced with the anchor of the renumbered heading, so links keep resolving
wherever they are. Anchors are computed the way GitHub does it: lowercase,
punctuation removed, spaces turned into hyphens, with `-1`, `-2` added to
duplicates.

### A contributor adds a chapter

```mermaid
sequenceDiagram
    actor C as Contributor
    participant M as Main file
    participant F as Chapter files
    participant S as fas_renumber.py

    C->>M: Add heading + "Read this chapter" link
    C->>F: Create the new chapter file
    C->>S: Run (dry run)
    S->>M: Read chapter order
    S->>F: Read every chapter file
    S-->>C: Diff and warnings
    C->>S: Run with --write
    S->>M: Renumber headings, fix anchors
    S->>F: Renumber headings and captions,<br/>fix anchors, write navigation
    S-->>C: Updated N file(s)
    C->>S: Run with --check
    S-->>C: Numbering is consistent (exit 0)
    C->>C: Fix any warnings by hand, then commit
```

## Warnings and errors

Warnings are printed to standard error and do not stop the script. They mark
things a person has to look at.

| Warning | What to do |
|---|---|
| A caption defined in two chapters is referenced from a third file | Fix the reference by hand. The script corrects each caption in its own chapter but cannot tell which one the outside reference means. |
| A `Section N.M` or `Chapter N` reference does not match any heading | The reference is already wrong. Fix it by hand. |
| A `Section N.M` reference is ambiguous because two headings use the same number | Two headings share a number, so the script cannot tell which one is meant. Run `--write` to make the numbers unique, then fix the reference by hand. |
| A chapter file's title differs from its heading in the main file | Make them match. The navigation uses the main file's heading. |
| A heading level is skipped (for example `###` directly under `#`) | Fix the heading levels. |

Errors are printed and the script exits with status 2 without writing anything:

- the main file or a chapter file linked from it does not exist
- a chapter heading comes after an appendix
- two headings link to the same chapter file
- more than 26 appendices

## Limitations

- Only `#`-style headings are recognised, not underlined ones.
- Chapter 1 has its body in the main file, so it has no navigation line.
- The navigation line must be the first and last non-blank line of a chapter
  file. If you add text after the bottom navigation line, the script adds a
  second one instead of replacing it.
- A reference to a number in prose is rewritten only if it uses the words
  `Chapter`, `Section`, `Figure`, `Table`, or `Appendix`, followed by the
  number.
- Pull requests are checked by the `Docs: FAS numbering` workflow (see the
  [workflows overview](../workflows/README.md)). It fails and comments if the
  numbering is stale, but it does not fix anything. You run the script.
- `main` is also checked every night by `Docs: FAS numbering (nightly)`. It
  runs `--check` and fails if the numbering has drifted. Fix it the same way.
