# Workflows

Each workflow is independent. They run in parallel on a pull request, and
none depends on another. Logic lives in `.github/scripts/`, not in the YAML.

| Workflow | File | Runs on | Purpose |
|---|---|---|---|
| PR checks | `pr-checks.yml` | every pull request | Branch, title, and linked issue follow the conventions |
| Docs: FAS numbering | `docs-fas-numbering.yml` | every pull request | The FAS chapter and section numbers are correct |
| Docs: FAS numbering (nightly) | `docs-fas-numbering-nightly.yml` | every night, or by hand | `main` still has correct FAS numbers |
| Script tests | `script-tests.yml` | every pull request, pushes to `main` | The pytest suite for the scripts passes |

A `docs-` prefix means the workflow is only about documentation.

## PR checks

Checks the pull request against [`CONTRIBUTING.md`](../docs/CONTRIBUTING.md)
and labels it by branch prefix.

- **Fails when:** the branch is not `<type>/<issue>-<description>`, the title
  is not `<issue>: <title>`, the description does not link an open issue with
  `Closes #N`, or the three issue numbers differ.
- **Fix:** rename the branch, or edit the title or description. It re-runs
  when you edit them.
- **Script:** `.github/scripts/pr_checks.py`

## Docs: FAS numbering

Checks that the chapter, section, and appendix numbers in `docs/fas/` match
the order of the chapters in the main file.

- **Fails when:** the numbering is stale, or the files cannot be checked
  (for example, a chapter file is missing).
- **On failure:** posts one comment with the files that would change, the
  diff, and the fix. The comment is edited on each push, and marked resolved
  once the numbering is right.
- **Fix:** run `python3 .github/scripts/fas_renumber.py --write` and commit
  the result. See [`fas-renumber.md`](../docs/fas-renumber.md).
- **Scripts:** `.github/scripts/fas_numbering_check.py`, which uses
  `.github/scripts/fas_renumber.py`.
- **Preview locally:** `python3 .github/scripts/fas_numbering_check.py --print`
- **Trust:** it uses `pull_request_target` to comment on fork pull requests.
  It runs the script from `main` and reads the pull request's `docs/fas/`
  files only as data. The script refuses to read anything outside that
  directory.

## Docs: FAS numbering (nightly)

Runs `fas_renumber.py --check` on `main` at about 05:17 UTC each night. It
catches drift that got onto `main` without the PR check. It posts nothing.

- **Fails when:** the numbering on `main` is stale.
- **Fix:** run `python3 .github/scripts/fas_renumber.py --write` and open a
  PR. A failed run emails whoever last edited the cron line.
- **Run by hand:** Actions tab, then Run workflow. This works only once the
  file is on `main`.
- **Limits:** GitHub disables scheduled workflows after 60 days without
  repository activity, and runs can start late.

## Script tests

Runs `python -m pytest .github/scripts/tests`. One test also checks that the
checked-in `docs/fas/` needs no renumbering.

- **Fails when:** a test fails.
- **Run locally:** `python -m pytest .github/scripts/tests`
- **Trust:** it uses `pull_request`, not `pull_request_target`, because it
  runs the pull request's code. Fork pull requests get a read-only token.

## Adding a workflow

- Put the logic in `.github/scripts/` and call it from the YAML.
- Use `pull_request_target` only if the workflow needs a write token, and
  then never run code from the pull request.
- Add a section here.
