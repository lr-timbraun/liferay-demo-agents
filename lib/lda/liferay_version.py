"""Liferay DXP versions: parsing, the supported list (lda.requirements.SUPPORTED_VERSIONS) and upgrade targets.

The same release has several spellings: Blade writes `dxp-2026.q4.2`, LDM and Docker `2026.q4.2` (LTS releases
`2026.q1.15-lts`), Liferay and COMPATIBILITY.md `2026.Q4.2` (`2026.Q1.15 LTS`). parse() reads all of them; a Version
writes each one back. Releases compare by year, quarter and patch.

  python "<extension_root>/lib/lda/liferay_version.py"            List the supported versions (for /lda:init).
  python "<extension_root>/lib/lda/liferay_version.py" <version>  Say whether a version is supported (exit 1 if not).
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

if not __package__:  # run as a script: make the lda package importable
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lda.requirements import SUPPORTED_VERSIONS  # noqa: E402

_PATTERN = re.compile(r"(?:dxp-)?(\d{4})\.q([1-4])\.(\d+)(?:[- ]?(lts))?", re.IGNORECASE)


class Version(NamedTuple):
    year: int
    quarter: int
    patch: int
    lts: bool = False

    @property
    def key(self):
        return (self.year, self.quarter, self.patch)

    @property
    def quarterly(self):
        return (self.year, self.quarter)

    @property
    def tag(self):
        """The LDM and Docker image tag, e.g. 2026.q4.2 or 2026.q1.15-lts."""
        return f"{self.year}.q{self.quarter}.{self.patch}" + ("-lts" if self.lts else "")

    @property
    def blade(self):
        """The Blade product version (liferay.workspace.product), e.g. dxp-2026.q4.2."""
        return f"dxp-{self.tag}"

    @property
    def label(self):
        """The name Liferay uses, e.g. 2026.Q4.2 or 2026.Q1.15 LTS."""
        return f"{self.year}.Q{self.quarter}.{self.patch}" + (" LTS" if self.lts else "")


def parse(text):
    """The Version in a tag, image name or label (e.g. liferay/dxp:2026.q4.2), or None."""
    match = _PATTERN.search(str(text or ""))
    if not match:
        return None
    year, quarter, patch, lts = match.groups()
    return Version(int(year), int(quarter), int(patch), bool(lts))


def supported():
    """The supported versions, in the order of SUPPORTED_VERSIONS (newest quarterly first)."""
    return [parse(item["tag"]) for item in SUPPORTED_VERSIONS]


def supported_labels():
    return ", ".join(version.label for version in supported())


def is_supported(version):
    return version is not None and any(version.key == item.key for item in supported())


def upgrade_target(current):
    """The supported version to recommend for a workspace on `current`, or None when no upgrade is due.

    A newer patch of the same quarterly comes first. Otherwise, for an unsupported version: an LTS workspace moves to
    the newest supported LTS release when that is newer, every other workspace to the newest supported release.
    Never a downgrade: a version newer than every supported one gets no target.
    """
    if current is None:
        return None
    newer = [item for item in supported() if item.key > current.key]
    same_quarterly = [item for item in newer if item.quarterly == current.quarterly]
    if same_quarterly:
        return max(same_quarterly, key=lambda item: item.key)
    if is_supported(current) or not newer:
        return None
    if current.lts or current.quarter == 1:
        lts = [item for item in newer if item.lts]
        if lts:
            return max(lts, key=lambda item: item.key)
    return max(newer, key=lambda item: item.key)


_RELEASE_TAG = re.compile(r"\d{4}\.q[1-4]\.\d+(-lts)?")


def supported_from_tags(tags):
    """The versions the policy in COMPATIBILITY.md supports, given the liferay/dxp image tags: the newest patch of
    the latest two quarterly releases, plus the newest patch of the latest LTS release if it isn't one of them.
    Entries are shaped like SUPPORTED_VERSIONS; other tags (nightlies, -slim, dated builds) are ignored (#80)."""
    newest = {}
    for tag in tags:
        if not _RELEASE_TAG.fullmatch(tag):
            continue
        version = parse(tag)
        known = newest.get(version.quarterly)
        if known is None or version.patch > known.patch or (version.patch == known.patch and version.lts):
            newest[version.quarterly] = version
    quarterlies = sorted(newest.values(), key=lambda v: v.key, reverse=True)
    # strict=False: fewer than two quarterly releases leaves fewer entries
    roles = ("Latest quarterly release", "Previous quarterly release")
    chosen = list(zip(quarterlies, roles, strict=False))
    lts = next((v for v in quarterlies if v.lts), None)
    if lts is not None and all(v.quarterly != lts.quarterly for v, _ in chosen):
        chosen.append((lts, "Latest LTS release"))
    return [{"version": v.label, "tag": v.tag, "why": why} for v, why in chosen]


def _read_meta(root):
    path = Path(root) / "meta"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        meta = {}
        for line in text.splitlines():
            key, sep, value = line.partition("=")
            if sep:
                meta[key.strip()] = value.strip().strip("\"'")
        return meta


def running_image(container):
    """The image of a running container, e.g. liferay/dxp:2026.q4.2, or None."""
    try:
        result = subprocess.run(
            ["docker", "inspect", container, "--format", "{{.State.Running}} {{.Config.Image}}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    running, _, image = result.stdout.strip().partition(" ")
    return image if result.returncode == 0 and running == "true" else None


def workspace_version(root="."):
    """(Version, where it was read) for the LDM project in `root`: the running Liferay container's image first, then
    the project metadata's tag. (None, reason) when neither tells."""
    meta = _read_meta(root)
    container = meta.get("liferay_container_name") or meta.get("container_name") or meta.get("project_name")
    if container:
        image = running_image(container)
        if parse(image):
            return parse(image), f"running container {container} ({image})"
    for key in ("tag", "last_run_liferay_version"):
        if parse(meta.get(key)):
            return parse(meta.get(key)), f"LDM project metadata ({key})"
    if not meta:
        return None, "no LDM meta file in this folder"
    return None, "neither the running container nor the LDM project metadata names a Liferay version"


def compatibility_problems(text):
    """Where the 'Supported versions' table of COMPATIBILITY.md differs from SUPPORTED_VERSIONS (version and Docker
    image, in order). An empty list when they match."""
    section = re.search(r"^## Supported versions\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not section:
        return ["no '## Supported versions' section"]
    rows = []
    for line in section.group(1).splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and line.strip().startswith("|") and parse(cells[0]):
            rows.append((cells[0], cells[1].strip("`")))
    expected = [(item["version"], f"liferay/dxp:{item['tag']}") for item in SUPPORTED_VERSIONS]
    problems = []
    for index in range(max(len(rows), len(expected))):
        found = rows[index] if index < len(rows) else None
        wanted = expected[index] if index < len(expected) else None
        if found != wanted:
            problems.append(
                f"row {index + 1}: the table has {' / '.join(found) if found else 'nothing'}, "
                f"lib/lda/requirements.py SUPPORTED_VERSIONS has {' / '.join(wanted) if wanted else 'nothing'}"
            )
    return problems


def bug_template_problems(text):
    """Where the Liferay version choices of the bug report form (.github/ISSUE_TEMPLATE/1-bug.yml) differ from
    SUPPORTED_VERSIONS. The form lists the supported versions first, in order, then its other choices. An empty list
    when they match."""
    block = re.search(r"id: liferay-version\n(?:.*\n)*?\s*options:\n((?:\s+- .*\n)+)", text)
    if not block:
        return ["no 'liferay-version' dropdown with options"]
    options = [line.strip()[2:].strip() for line in block.group(1).splitlines()]
    found = [option for option in options if parse(option)]
    expected = [item["version"] for item in SUPPORTED_VERSIONS]
    if found != expected:
        return [f"the Liferay version choices are {found}, lib/lda/requirements.py SUPPORTED_VERSIONS has {expected}"]
    return []


def agent_results_problems(text):
    """Where the version columns of the agent test suite's table (tests/agents/RESULTS.md, '| Agent | ...') differ from
    SUPPORTED_VERSIONS, in order (#624): a run on a version without its column fails after all its cases. An empty
    list when they match."""
    header = next((line for line in text.splitlines() if line.startswith("| Agent |")), None)
    if header is None:
        return ["no '| Agent |' table"]
    found = [cell.strip() for cell in header.strip().strip("|").split("|")][1:]
    expected = [item["version"] for item in SUPPORTED_VERSIONS]
    if found != expected:
        return [f"the version columns are {found}, lib/lda/requirements.py SUPPORTED_VERSIONS has {expected}"]
    return []


#: Skills whose scripts don't call Liferay, so they get no row in "Results per skill".
LOCAL_SKILLS = {"demo-planning", "spec-creation"}


def results_problems(text, skills):
    """Where the 'Results per skill' table of COMPATIBILITY.md is incomplete: its version columns must be the
    supported versions, in order, and it must have one row for each of `skills` (the skills with scripts that call
    Liferay) and none for other names. An empty list when it matches."""
    section = re.search(r"^## Results per skill\s*$(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if not section:
        return ["no '## Results per skill' section"]
    table = [line.strip() for line in section.group(1).splitlines() if line.strip().startswith("|")]
    if len(table) < 2:
        return ["'Results per skill' has no table"]
    header = [cell.strip() for cell in table[0].strip("|").split("|")]
    problems = []
    expected_header = ["Skill", *(item["version"] for item in SUPPORTED_VERSIONS), "Known limits"]
    if header != expected_header:
        problems.append(f"'Results per skill' columns are {' / '.join(header)}, expected {' / '.join(expected_header)}")
    rows = [cell.strip() for line in table[2:] for cell in [line.strip("|").split("|")[0]]]
    names = [row.strip("`") for row in rows]
    for name in sorted(set(skills) - set(names)):
        problems.append(f"'Results per skill' has no row for the skill '{name}'")
    for name in sorted(set(names) - set(skills)):
        problems.append(f"'Results per skill' has a row for '{name}', which is not a skill with scripts")
    for line in table[2:]:
        cells = line.strip("|").split("|")
        if len(cells) != len(expected_header):
            problems.append(f"'Results per skill' row '{cells[0].strip()}' has {len(cells)} cells")
    return problems


def main(argv):
    if not argv:
        print("Liferay versions LDA supports (COMPATIBILITY.md), recommended first:")
        for index, (item, version) in enumerate(zip(SUPPORTED_VERSIONS, supported(), strict=True)):
            note = ", recommended" if index == 0 else ""
            print(f"  {version.label:<16} tag {version.blade:<22} ({item['why']}{note})")
        return 0
    version = parse(argv[0])
    if version is None:
        print(
            f"'{argv[0]}' is not a Liferay DXP quarterly version (e.g. dxp-2026.q4.2). Supported: {supported_labels()}"
        )
        return 1
    if is_supported(version):
        print(f"{version.label} is supported.")
        return 0
    print(f"{version.label} is not a version LDA supports: it is untested. Supported: {supported_labels()}.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
