"""LDA's settings: one registry of what a workspace is configured with, where each value lives, and how it is read.

Four homes, each with its own owner:
  .env                        connection values and API keys (read through lda.env, never printed when secret);
  files/, osgi/configs/       the Liferay settings the scaffold writes (feature flags, OSGi configurations);
  lda-settings.properties     choices the user makes for this workspace, such as the image provider. Owned by the
                              user: the scaffold creates it once and never overwrites it.
  ~/.lda/settings.properties  the user's choices and image API keys for every workspace on this machine ($LDA_HOME
                              moves the folder). Owned by the user: only `settings.py set --global` creates it.
  .claude/settings.local.json Claude Code's local settings of the workspace, owned by the user. LDA owns one key in
                              it, autoCompactWindow, which it writes from orchestrator.compact_window (lda.claude_settings).

Choices and image API keys cascade, highest first: the workspace (lda-settings.properties, .env), the global file,
then the system environment (keys only) or the built-in default (choices). The Liferay connection comes only from .env.

scripts/settings.py shows, checks and changes them (/lda:settings); the preflight and the image script read them here.
"""

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from lda import env
from lda.requirements import OSGI_CONFIGS, required_flags

WORKSPACE_FILE = Path("lda-settings.properties")
GLOBAL_NAME = "settings.properties"
PROPERTIES = Path("files/portal-ext.properties")
OSGI_DIR = Path("osgi/configs")

WORKSPACE_HEADER = """# LDA workspace settings
#
# Owned by you: LDA creates this file once and never overwrites it. Change a value with /lda:settings, or edit it
# here as key=value; /lda:settings lists every key. API keys and passwords never go here: they go into .env.
"""

GLOBAL_HEADER = """# LDA global settings, for every workspace on this machine
#
# Owned by you: LDA creates this file only through `settings.py set --global` and never overwrites it. Edit it here as
# key=value, or change choices with /lda:settings. A workspace's lda-settings.properties and .env override this file;
# this file overrides system environment variables. Image API keys may go here (for example GEMINI_API_KEY=...);
# the Liferay login never does.
"""


def global_file():
    """The global settings file: ~/.lda/settings.properties, or settings.properties in $LDA_HOME when it is set."""
    home = os.environ.get("LDA_HOME", "").strip()
    return (Path(home) if home else Path.home() / ".lda") / GLOBAL_NAME


IMAGE_PROVIDERS = ["gemini", "openai", "pixabay", "openverse"]


@dataclass
class Setting:
    key: str
    group: str  # connection | liferay | images | orchestrator
    label: str
    home: str  # env | workspace | liferay
    variable: str = ""  # the .env variable, for home "env"
    secret: bool = False
    read_only: bool = False
    person_only: bool = False  # only the person sets it, in .env: never through LDA, so no agent can (#475)
    choices: list = field(default_factory=list)
    default: str = ""
    help: str = ""
    machine_wide: bool = False  # an API key also read from the global file and the system environment


REGISTRY = [
    Setting(
        "liferay.host",
        "connection",
        "Liferay URL",
        "env",
        "LIFERAY_HOST",
        read_only=True,
        help="written by /lda:init from the URL you chose",
    ),
    Setting(
        "liferay.admin",
        "connection",
        "Admin login",
        "env",
        "LIFERAY_ADMIN_EMAIL_ADDRESS",
        read_only=True,
        help="the agent admin account /lda:init provisions",
    ),
    Setting(
        "liferay.password",
        "connection",
        "Admin password",
        "env",
        "LIFERAY_ADMIN_PASSWORD",
        secret=True,
        read_only=True,
        help="the agent admin account /lda:init provisions",
    ),
    Setting(
        "liferay.remote",
        "connection",
        "Non-local Liferay host allowed",
        "env",
        "LDA_ALLOW_REMOTE_HOST",
        person_only=True,
        help=(
            "LDA works only on the LDM project's local instance; true lets scripts and the API proxy use another "
            "LIFERAY_HOST with the admin account"
        ),
    ),
    Setting(
        "liferay.flags",
        "liferay",
        "Required feature flags",
        "liferay",
        read_only=True,
        help="written into files/portal-ext.properties by the scaffold (/lda:resume refreshes them)",
    ),
    Setting(
        "liferay.osgi",
        "liferay",
        "Required OSGi configurations",
        "liferay",
        read_only=True,
        help="written into osgi/configs/ by the scaffold (/lda:resume refreshes them)",
    ),
    Setting(
        "images.provider",
        "images",
        "Image provider",
        "workspace",
        choices=IMAGE_PROVIDERS,
        help="where images come from: gemini or openai generate them, pixabay or openverse find stock photos",
    ),
    Setting(
        "images.gemini-model",
        "images",
        "Gemini image model",
        "workspace",
        default="gemini-3.1-flash-image",
        help="model the gemini provider uses",
    ),
    Setting(
        "images.openai-model",
        "images",
        "OpenAI image model",
        "workspace",
        default="gpt-image-2.5-sunburst",
        help="model the openai provider uses",
    ),
    Setting(
        "images.gemini-key",
        "images",
        "Gemini API key",
        "env",
        "GEMINI_API_KEY",
        secret=True,
        machine_wide=True,
        help="from Google AI Studio; enables the gemini provider",
    ),
    Setting(
        "images.openai-key",
        "images",
        "OpenAI API key",
        "env",
        "OPENAI_API_KEY",
        secret=True,
        machine_wide=True,
        help="from the OpenAI platform; enables the openai provider",
    ),
    Setting(
        "images.pixabay-key",
        "images",
        "Pixabay API key",
        "env",
        "PIXABAY_API_KEY",
        secret=True,
        machine_wide=True,
        help="free with a Pixabay account; enables the pixabay provider (openverse needs no key)",
    ),
    Setting(
        "orchestrator.compact_window",
        "orchestrator",
        "Compaction threshold",
        "workspace",
        default="250000",
        help="tokens of context at which Claude Code compacts the orchestrator's session (at least 150000), or "
        "auto for Claude Code's default; written into .claude/settings.local.json as autoCompactWindow",
    ),
]

GROUPS = ["connection", "liferay", "images", "orchestrator"]

# orchestrator.compact_window: Claude Code compacts the orchestrator's session at this many tokens of context
COMPACT_WINDOW = "orchestrator.compact_window"
COMPACT_WINDOW_MIN = 150000  # #403: at 100k Claude Code stops with "Autocompact is thrashing" after one large read
COMPACT_WINDOW_MAX = 1000000  # the largest context window of a Claude model


def compact_window_value(value):
    """The autoCompactWindow an orchestrator.compact_window value stands for: an int, or None for `auto` (Claude
    Code's own default applies). Raises ValueError with the reason for any other value."""
    text = str(value).strip().lower().replace("_", "")
    if text == "auto":
        return None
    if not text.isdigit():
        raise ValueError(f"'{value}' is not a number of tokens or 'auto'")  # builder-only
    number = int(text)
    if number < COMPACT_WINDOW_MIN:
        raise ValueError(  # builder-only
            f'{number} is below {COMPACT_WINDOW_MIN}: lower values make Claude Code stop with "Autocompact is '
            'thrashing" as soon as one large read refills the context'
        )
    if number > COMPACT_WINDOW_MAX:
        raise ValueError(  # builder-only
            f"{number} is above {COMPACT_WINDOW_MAX}, the largest context window of a Claude model"
        )
    return number


def find(key):
    return next((s for s in REGISTRY if s.key == key), None)


# --- the workspace settings file -------------------------------------------------------------------------------


def _parse(text):
    values = {}
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key, value = stripped.split("=", 1)
            values[key.strip()] = value.strip()
    return values


def read_file(path):
    """The key=value pairs of a settings file, {} when it does not exist."""
    path = Path(path)
    return _parse(path.read_text(encoding="utf-8")) if path.exists() else {}


def ensure_file(path, header):
    """Creates a settings file (and its folder) with its ownership header when it is missing. True when created."""
    path = Path(path)
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(header, encoding="utf-8")
    return True


def write_file(path, key, value, header):
    """Sets one key in a settings file, keeping every other line and comment."""
    path = Path(path)
    ensure_file(path, header)
    lines = path.read_text(encoding="utf-8").splitlines()
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    for index, line in enumerate(lines):
        if pattern.match(line):
            lines[index] = f"{key}={value}"
            break
    else:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def remove_from_file(path, key):
    """Removes one key from a settings file, keeping every other line."""
    path = Path(path)
    if not path.exists():
        return
    pattern = re.compile(rf"^\s*{re.escape(key)}\s*=")
    lines = [line for line in path.read_text(encoding="utf-8").splitlines() if not pattern.match(line)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_workspace(path=WORKSPACE_FILE):
    """The values in the workspace settings file, {} when it does not exist."""
    return read_file(path)


def read_global():
    """The values in the global settings file, {} when it does not exist."""
    return read_file(global_file())


def ensure_workspace_file(path=WORKSPACE_FILE):
    """Creates the workspace settings file with its ownership header when it is missing. Returns True when created."""
    return ensure_file(path, WORKSPACE_HEADER)


def write_workspace(key, value, path=WORKSPACE_FILE):
    """Sets one key in the workspace settings file, keeping every other line and comment."""
    write_file(path, key, value, WORKSPACE_HEADER)


def remove_workspace(key, path=WORKSPACE_FILE):
    """Removes one key from the workspace settings file (the global value or the default applies again)."""
    remove_from_file(path, key)


def choice(key, path=WORKSPACE_FILE):
    """(value, origin) of a choice: the workspace file, then the global file, then the default. Origin is
    "workspace", "global", "default" or ""."""
    value = read_file(path).get(key)
    if value:
        return value, "workspace"
    value = read_global().get(key)
    if value:
        return value, "global"
    setting = find(key)
    if setting and setting.default:
        return setting.default, "default"
    return "", ""


def workspace_value(key, path=WORKSPACE_FILE):
    """A choice's resolved value: workspace, global, then default (see choice)."""
    return choice(key, path)[0]


def env_value(variable):
    """A .env value, or "" when .env or the variable is missing. Never print it when the setting is secret."""
    if not env.get_env_path():
        return ""
    return env.read_env_variable(variable, default_value="") or ""


def secret_value(setting):
    """(value, origin) of an env setting. Every setting: the workspace's .env. Machine-wide API keys then the global
    file and then the system environment, so a key set once works in every workspace and .env overrides it. Origin
    is ".env", "global", "system environment" or "". Never print the value."""
    value = env_value(setting.variable)
    if value:
        return value, ".env"
    if setting.machine_wide:
        value = read_global().get(setting.variable, "")
        if value:
            return value, "global"
        value = os.environ.get(setting.variable, "").strip()
        if value:
            return value, "system environment"
    return "", ""


def sync_compact_window(path=WORKSPACE_FILE, target=None):
    """Writes the resolved orchestrator.compact_window into the workspace's .claude/settings.local.json (the key is
    removed for `auto`). Returns (setting value, origin, result) with result as claude_settings.apply_compact_window
    returns it. Raises ValueError for a value that is not valid (set by hand in a settings file) and
    claude_settings.SettingsFileError when the JSON file cannot be read; the file is then unchanged."""
    from lda import claude_settings

    value, origin = choice(COMPACT_WINDOW, path)
    window = compact_window_value(value)
    result = claude_settings.apply_compact_window(window, target or claude_settings.LOCAL_SETTINGS)
    return value, origin, result


# --- Liferay settings the scaffold writes ------------------------------------------------------------------------


def written_flags(path=PROPERTIES):
    """The feature flags written in files/portal-ext.properties: {"LPD-1": "true", ...}."""
    flags = {}
    path = Path(path)
    if path.exists():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            match = re.match(r"\s*feature\.flag\.([A-Z]+-\d+)\s*=\s*(\S+)", line)
            if match:
                flags[match.group(1)] = match.group(2).lower()
    return flags


def osgi_value(path, key):
    """A key's value in an OSGi .config file, or None."""
    for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip().startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    return None


def workspace_flags(root="."):
    """{flag: label} of every flag the workspace's Liferay release needs: the running container's image or the LDM
    project's tag decides about the flags only older releases need (requirements.RELEASE_FLAGS)."""
    from lda import liferay_version

    return required_flags(liferay_version.workspace_version(root)[0])


def missing_flags(path=PROPERTIES):
    written = written_flags(path)
    return [flag for flag in workspace_flags() if written.get(flag) != "true"]


def wrong_osgi(directory=OSGI_DIR):
    """[(file, key, expected, current)] for every required OSGi value that is not written as LDA needs it."""
    wrong = []
    for name, values in OSGI_CONFIGS.items():
        path = Path(directory) / name
        for key, value in values.items():
            current = osgi_value(path, key) if path.exists() else None
            if current != value:
                wrong.append((name, key, value, current))
    return wrong


# --- show -------------------------------------------------------------------------------------------------------


def display_value(setting):
    """(value as shown, where it lives). Secret values are only ever shown as set / not set."""
    if setting.home == "env":
        value, origin = secret_value(setting)
        if setting.secret:
            shown = f"set ({origin})" if value else "not set"
        else:
            shown = value or "not set"
        home = f".env {setting.variable}" + (", global file or system environment" if setting.machine_wide else "")
        return shown, home
    if setting.home == "workspace":
        value, origin = choice(setting.key)
        return (f"{value} ({origin})" if value else "not set"), f"{WORKSPACE_FILE} or global file"
    if setting.key == "liferay.flags":
        missing, total = missing_flags(), len(workspace_flags())
        return f"{total - len(missing)} of {total} written", str(PROPERTIES)
    if setting.key == "liferay.osgi":
        wrong = wrong_osgi()
        total = sum(len(values) for values in OSGI_CONFIGS.values())
        return f"{total - len(wrong)} of {total} written", str(OSGI_DIR)
    return "", ""


# --- set --------------------------------------------------------------------------------------------------------


def validate_set(key, value):
    """The reason a value cannot be set, or "" when it can."""
    setting = find(key)
    if setting is None:
        return f"unknown setting '{key}'; `settings.py show` lists them"
    if setting.secret:
        return (
            f"'{key}' is secret and is never set through LDA, so it does not pass through the chat: add "
            f"{setting.variable}=<value> to the .env file in the workspace root yourself"
            + (
                f" (or, for every workspace, to {global_file()} or as a system environment variable)"
                if setting.machine_wide
                else ""
            )
            + f", then run `settings.py check {setting.group}`"
        )
    if setting.person_only:
        return (
            f"'{key}' is never set through LDA, so no agent can switch it on: add {setting.variable}=true to the "
            f".env file in the workspace root yourself, and only if you mean it ({setting.help})"
        )
    if setting.read_only:
        return f"'{key}' is managed by LDA ({setting.help})"
    if not value.strip() or "\n" in value:
        return "the value must be one non-empty line"
    if setting.choices and value not in setting.choices:
        return f"'{value}' is not one of: {', '.join(setting.choices)}"
    if key == COMPACT_WINDOW:
        try:
            compact_window_value(value)
        except ValueError as error:
            return str(error)
    return ""
