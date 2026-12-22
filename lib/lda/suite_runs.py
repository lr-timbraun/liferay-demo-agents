"""The "Suite runs" table of COMPATIBILITY.md: the latest run of each test suite on each supported Liferay version (#189).

The version test suite (#78, "Scripts") and the agent test suite (#467, "Agents") run on the maintainer's machine, not
in CI. Each run records itself here with record(); the release check (scripts/release-notes.py) refuses a vX.Y.Z tag
unless gate_problems() finds a current, passing run of both suites on every supported version; the audit keeps the
table in step with SUPPORTED_VERSIONS through problems().

    | Liferay DXP | Suite | Date | LDA | Result |
    | --- | --- | --- | --- | --- |
    | 2026.Q4.3 | Scripts | 2027-01-10 | 1.0.0-dev.540 (`abc1234`) | Pass |
    | 2026.Q4.3 | Agents | | | Not run yet |

Result is Pass, Fail or Not run yet. A skill that is not available on a version is reported as such by the suite and
in "Results per skill"; it is not a failure.
"""

import datetime
import re

SECTION = "Suite runs"
HEADER = ["Liferay DXP", "Suite", "Date", "LDA", "Result"]
SUITES = ["Scripts", "Agents"]
PASS, FAIL, NOT_RUN = "Pass", "Fail", "Not run yet"
MAX_AGE_DAYS = 7  # Liferay patches and LDM releases change under a run, even when the code does not
# What may change between a tested commit and the release tag (#553): the suites' results and the release's version and
# changelog. Any other file changed after a run is code the suites did not test.
RELEASE_FILES = (
    "COMPATIBILITY.md",
    "CHANGELOG.md",
    "gemini-extension.json",
    ".claude-plugin/plugin.json",
    "tests/agents/RESULTS.md",
)
RELEASE_FOLDERS = ("changelog.d/", "tests/versions/results/", "tests/agents/results/")

_DATE = re.compile(r"^\d{4}-\d\d-\d\d$")
_LDA = re.compile(r"^(?P<version>\d+\.\d+\.\d+(?:-[0-9A-Za-z.]+)?) \(`(?P<commit>[0-9a-f]{7,40})`\)$")


def _section(text, name):
    """(start, end) of the body of '## name' in text; None if there is no such section."""
    match = re.search(rf"^## {re.escape(name)}[ \t]*\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    return (match.start(1), match.end(1)) if match else None


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _row(cells):
    return "| " + " | ".join(cells) + " |"


def rows(text):
    """The table's rows as dicts (version, suite, date, lda, result, and the LDA cell's version and commit when it
    parses); None when COMPATIBILITY.md has no Suite runs table."""
    span = _section(text, SECTION)
    if not span:
        return None
    table = [line for line in text[span[0] : span[1]].splitlines() if line.strip().startswith("|")]
    if len(table) < 2 or _cells(table[0]) != HEADER:
        return None
    found = []
    for line in table[2:]:
        cells = _cells(line) + [""] * len(HEADER)
        row = dict(zip(["version", "suite", "date", "lda", "result"], cells[: len(HEADER)], strict=True))
        lda = _LDA.match(row["lda"])
        row["lda_version"], row["commit"] = (lda["version"], lda["commit"]) if lda else (None, None)
        found.append(row)
    return found


def problems(text, supported):
    """Where the Suite runs table doesn't match the supported versions (labels such as '2026.Q4.3', in order): one row
    per version and suite, in that order, and cells that parse. An empty list when it matches."""
    span = _section(text, SECTION)
    if not span:
        return [f"no '## {SECTION}' section"]
    table = [line for line in text[span[0] : span[1]].splitlines() if line.strip().startswith("|")]
    if len(table) < 2:
        return [f"'{SECTION}' has no table"]
    if _cells(table[0]) != HEADER:
        return [f"'{SECTION}' columns are {' / '.join(_cells(table[0]))}, expected {' / '.join(HEADER)}"]
    found = rows(text)
    expected = [(version, suite) for version in supported for suite in SUITES]
    keys = [(row["version"], row["suite"]) for row in found]
    if keys != expected:
        return [
            f"'{SECTION}' rows are {', '.join(' '.join(k) for k in keys) or 'none'}; expected one per supported "
            f"version and suite, in this order: {', '.join(' '.join(k) for k in expected)}"
        ]
    issues = []
    for row in found:
        where = f"'{SECTION}' row {row['version']} {row['suite']}"
        if row["result"] == NOT_RUN:
            if row["date"] or row["lda"]:
                issues.append(f"{where} is '{NOT_RUN}' but has a date or an LDA version")
        elif row["result"] in (PASS, FAIL):
            if not _DATE.match(row["date"]):
                issues.append(f"{where} has the date {row['date']!r}; expected YYYY-MM-DD")
            if not row["commit"]:
                issues.append(f"{where} has the LDA cell {row['lda']!r}; expected <version> (`<commit>`)")
        else:
            issues.append(f"{where} has the result {row['result']!r}; expected {PASS}, {FAIL} or {NOT_RUN}")
    return issues


def record(text, version, suite, date, lda_version, commit, result):
    """COMPATIBILITY.md with one suite run recorded: version is the label in SUPPORTED_VERSIONS, suite 'Scripts' or
    'Agents', date YYYY-MM-DD, lda_version the manifest version, commit the tested commit, result Pass or Fail.
    Raises ValueError when the table has no row for the version and suite."""
    if suite not in SUITES or result not in (PASS, FAIL) or not _DATE.match(date):
        raise ValueError(f"not a suite run: {suite!r}, {result!r}, {date!r}")  # builder-only
    span = _section(text, SECTION)
    if not span:
        raise ValueError(f"COMPATIBILITY.md has no '## {SECTION}' section")  # builder-only
    lines = text[span[0] : span[1]].splitlines(keepends=True)
    for index, line in enumerate(lines):
        cells = _cells(line)
        if line.strip().startswith("|") and cells[:2] == [version, suite]:
            ending = "\n" if line.endswith("\n") else ""
            lines[index] = _row([version, suite, date, f"{lda_version} (`{commit[:12]}`)", result]) + ending
            return text[: span[0]] + "".join(lines) + text[span[1] :]
    raise ValueError(f"'{SECTION}' has no row for {version} {suite}")  # builder-only


def failed_skills(text, supported):
    """[(skill, version)] whose cell in 'Results per skill' says Fail, for the supported versions. A skill marked
    'Not available' on a version is not a failure."""
    span = _section(text, "Results per skill")
    if not span:
        return []
    table = [line for line in text[span[0] : span[1]].splitlines() if line.strip().startswith("|")]
    if len(table) < 3:
        return []
    header = _cells(table[0])
    failed = []
    for line in table[2:]:
        cells = _cells(line)
        for version in supported:
            if version in header and header.index(version) < len(cells):
                if cells[header.index(version)].lower().startswith("fail"):
                    failed.append((cells[0].strip("`"), version))
    return failed


def untested_changes(paths):
    """The changed paths that are not results or release files: code a suite run on the older commit did not test."""
    return [path for path in paths if path not in RELEASE_FILES and not path.startswith(RELEASE_FOLDERS)]


def gate_problems(text, supported, tag_date, in_release, changed_since=None):
    """Why a release tagged on tag_date (a date) may not be published: every supported version needs a Pass of every
    suite, at most MAX_AGE_DAYS older than the tag, on a commit in_release(commit) accepts (the tested code is part of
    the release) and after which changed_since(commit) (the paths that differ between it and the tag) lists nothing
    but results and release files (#553), and no skill may have failed on it. An empty list when the release may go
    out."""
    found = rows(text)
    if found is None:
        return [f"COMPATIBILITY.md has no '## {SECTION}' table: no suite run is recorded"]
    by_key = {(row["version"], row["suite"]): row for row in found}
    oldest = tag_date - datetime.timedelta(days=MAX_AGE_DAYS)
    issues = []
    for version in supported:
        for suite in SUITES:
            row = by_key.get((version, suite))
            what = f"{suite} suite on {version}"
            if not row or row["result"] == NOT_RUN or not row["date"]:
                issues.append(f"no recorded run of the {what}")
                continue
            if row["result"] != PASS:
                issues.append(f"the last run of the {what} ({row['date']}) did not pass: {row['result']}")
                continue
            try:
                run_date = datetime.date.fromisoformat(row["date"])
            except ValueError:
                issues.append(f"the run of the {what} has no valid date: {row['date']!r}")
                continue
            if run_date < oldest:
                issues.append(
                    f"the run of the {what} is from {row['date']}, more than {MAX_AGE_DAYS} days before the tag "
                    f"({tag_date.isoformat()}): run it again"
                )
            if not row["commit"]:
                issues.append(f"the run of the {what} names no commit: {row['lda']!r}")
            elif not in_release(row["commit"]):
                issues.append(f"the run of the {what} tested commit {row['commit']}, which is not part of the release")
            elif changed_since is not None:
                untested = untested_changes(changed_since(row["commit"]))
                if untested:
                    shown = ", ".join(untested[:5]) + (f" and {len(untested) - 5} more" if len(untested) > 5 else "")
                    issues.append(
                        f"the run of the {what} tested commit {row['commit']}, but the release changes code after it "
                        f"({shown}): run the suite again on the release's code"
                    )
    for skill, version in failed_skills(text, supported):
        issues.append(f"'Results per skill' says {skill} failed on {version}: fix it, or document it as not available")
    return issues
