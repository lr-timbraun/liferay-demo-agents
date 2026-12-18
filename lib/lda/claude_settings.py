"""The one key LDA owns in a workspace's .claude/settings.local.json: autoCompactWindow (#404).

Claude Code auto-compacts the orchestrator's session when its context reaches autoCompactWindow tokens. A plugin
cannot set it (#403: Claude Code ignores it in a plugin's settings.json), so the scaffold and `settings.py set` write
the setting orchestrator.compact_window into the workspace's .claude/settings.local.json.

That file belongs to the user: Claude Code writes the permissions they approve there. LDA therefore merges only its
one key, leaves every other entry as it is (same keys, values and order), writes nothing when the value is already
there, and refuses a file that is not a JSON object instead of replacing it. It never touches permissions.
"""

import json
from pathlib import Path

LOCAL_SETTINGS = Path(".claude/settings.local.json")
KEY = "autoCompactWindow"


class SettingsFileError(ValueError):
    """The file is not valid JSON or not a JSON object; it stays unchanged."""


def load(path=LOCAL_SETTINGS):
    """The file's settings as an ordered dict, {} when it is missing or empty. Raises SettingsFileError."""
    path = Path(path)
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8-sig")
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise SettingsFileError(  # builder-only
            f"{path.as_posix()} is not valid JSON ({error.msg}, line {error.lineno}); fix or delete the file, then "
            "run this again"
        ) from error
    if not isinstance(data, dict):
        raise SettingsFileError(
            f"{path.as_posix()} does not hold a JSON object; fix or delete the file"
        )  # builder-only
    return data


def read_compact_window(path=LOCAL_SETTINGS):
    """The autoCompactWindow value in the file, or None. Raises SettingsFileError."""
    return load(path).get(KEY)


def apply_compact_window(value, path=LOCAL_SETTINGS):
    """Writes autoCompactWindow=<value> (an int) into the file, or removes the key when value is None (the setting
    is `auto`). Returns "added", "changed", "removed" or "unchanged". Raises SettingsFileError and leaves the file
    as it is when it is not a JSON object."""
    path = Path(path)
    data = load(path)
    current = data.get(KEY)
    if value is None:
        if KEY not in data:
            return "unchanged"
        del data[KEY]
        result = "removed"
    else:
        if current == value:
            return "unchanged"
        result = "changed" if KEY in data else "added"
        data[KEY] = value
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result
