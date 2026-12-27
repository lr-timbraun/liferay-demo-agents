"""
What an LDA workspace needs from Liferay: one list for the scaffold (which writes the settings before Liferay
starts) and the preflight (which checks the running instance), and the Liferay and LDM versions LDA supports.
"""

# The Liferay DXP versions LDA supports and tests (policy and test results: COMPATIBILITY.md, whose table must list
# exactly these; the audit checks it). Newest quarterly first, then the previous quarterly, then the LTS release.
# /lda:init recommends them, the preflight warns on any other version, /lda:resume recommends an upgrade to one of
# them, and the upgrade skill moves a workspace to one (lib/lda/liferay_version.py).
SUPPORTED_VERSIONS = [
    {"version": "2026.Q4.4", "tag": "2026.q4.4", "why": "Latest quarterly release"},
    {"version": "2026.Q3.11", "tag": "2026.q3.11", "why": "Previous quarterly release"},
    {"version": "2026.Q1.16 LTS", "tag": "2026.q1.16-lts", "why": "Latest LTS release"},
]

# The LDM versions LDA works with (policy: COMPATIBILITY.md, "Supported LDM versions", which must name the same two;
# the audit checks it). MIN_LDM_VERSION is the oldest release whose behavior LDA relies on: the preflight fails below
# it. TESTED_LDM_VERSION is the newest release a test run passed on: the preflight warns above it, and the weekly
# check (scripts/check-ldm-releases.py) opens an issue when LDM releases a newer one (lib/lda/ldm_version.py).
# 2.28.0: the installer that needs no admin rights (the fix the setup check offers, #501), a self-contained install
# that needs no system Python, `ldm.cmd` on Windows (#516); from 2.27.6: `ldm deploy` writes OAuth addresses,
# `ldm undeploy`, consistent snapshots (#402). Every suite run for LDA 1.0.0 passed on it.
# 2.28.1: every suite run for LDA 1.0.1 passed on it (#620).
MIN_LDM_VERSION = "2.28.0"
TESTED_LDM_VERSION = "2.28.1"

# The other tools a workspace needs (lib/lda/setup_check.py checks them before /lda:init creates anything; README,
# Prerequisites, lists them). Java: the JDK releases Liferay supports, which the Liferay Workspace's Gradle builds run
# on (Blade, client extensions, microservices). Node runs the Liferay API proxy (index.js).
MIN_PYTHON_VERSION = (3, 10)
JAVA_VERSIONS = (17, 21)
MIN_NODE_VERSION = (18, 0, 0)
MIN_BLADE_VERSION = (8, 0, 1)
# Docker memory in GB: LDM refuses below 4 and warns below 7.5 (its doctor's "Docker Memory" check); one Liferay
# needs about 8.
MIN_DOCKER_MEMORY_GB = 4.0
RECOMMENDED_DOCKER_MEMORY_GB = 7.5
# Python libraries of the browser scripts, PDF reading and image preparation: import name -> pip package.
PYTHON_PACKAGES = {"playwright": "playwright", "pypdf": "pypdf", "PIL": "Pillow"}

# Feature flags every LDA workspace needs. The scaffold adds them to files/portal-ext.properties; the preflight
# reads their state from the page's Liferay.FeatureFlags.
REQUIRED_FLAGS = {
    "LPD-35443": "Page Management API (page-creation)",
    "LPD-39244": "Fragment Management API",
    "LPD-57283": "Design Libraries",
    "LPD-10622": "Content Page Versioning",
    "LPD-63311": "MCP Server",
}

# Flags only older releases need: flag -> (label, the first quarterly that no longer needs it). The scaffold writes them
# and the preflight checks them only on a release before that quarterly (required_flags). Data sets need LPS-164563
# up to 2026.Q3 (a release flag, off by default, in the 2026.Q3.11 image; 2026.Q4.3 has none, #533); on the 2026.Q1 LTS
# it needs LPD-34594, which 2026.Q3 no longer has (#507). The new CMS with Spaces needs LPD-17564 and LPD-11235 on the
# 2026.Q1 LTS only; the 2026.Q3 images have neither as a flag that is off (#524). LPD-17564 needs LPD-34594 and
# LPD-11235. A label is also the comment the scaffold writes above its flag; the scaffold also removes a comment with an
# earlier label of the same name (the text before " (").
RELEASE_FLAGS = {
    "LPS-164563": ("Data Set Manager (data sets before 2026.Q4)", (2026, 4)),
    "LPD-34594": ("Root Object Definitions (needed by the Data Set Manager before 2026.Q3)", (2026, 3)),
    "LPD-17564": ("CMS (Spaces and CMS content before 2026.Q3)", (2026, 3)),
    "LPD-11235": ("Enhanced Rich Text Editor (needed by the CMS before 2026.Q3)", (2026, 3)),
}


def required_flags(version=None):
    """{flag: label} of every flag a workspace on `version` (a liferay_version.Version) needs. Without a version only
    the flags every release needs: a release flag's effect on another release is unknown, so it is never guessed."""
    flags = dict(REQUIRED_FLAGS)
    if version is not None:
        for flag, (label, until) in RELEASE_FLAGS.items():
            if version.quarterly < until:
                flags[flag] = label
    return flags


# Flags only some demos use: the preflight reports them, the scaffold does not add them.
OPTIONAL_FLAGS = {
    "LPS-178642": "API Builder",
    "LPS-135430": "Proxy Objects",
}

# OSGi configuration files in the LDM project's osgi/configs/: file name -> {key: value as written in the file}.
OSGI_CONFIGS = {
    "com.liferay.fragment.configuration.FragmentServiceConfiguration.config": {
        "propagateChanges": 'B"true"',  # fragment changes reach the pages that use them
    },
    # Liferay's MCP server at /o/mcp, which the Liferay API proxy (index.js) forwards to; needs LPD-63311 (#492).
    # Liferay reads the file at run time: no restart.
    "com.liferay.mcp.server.rest.internal.configuration.MCPServerConfiguration.config": {
        "enabled": 'B"true"',
    },
}

# APIs the builder scripts call: (label, path that answers 200 when the API is available).
REQUIRED_APIS = [
    ("Headless sites, Spaces and pages", "/o/headless-admin-site/v1.0/openapi.json"),
    ("Fragment Management", "/o/headless-admin-fragment/v1.0/openapi.json"),
    ("Asset libraries (Spaces, design libraries)", "/o/headless-asset-library/v1.0/openapi.json"),
    ("Object admin", "/o/object-admin/v1.0/openapi.json"),
    ("Data sets", "/o/data-set-admin/data-sets?pageSize=1"),
    ("Taxonomy", "/o/headless-admin-taxonomy/v1.0/openapi.json"),
    ("Users and roles", "/o/headless-admin-user/v1.0/openapi.json"),
    ("Delivery", "/o/headless-delivery/v1.0/openapi.json"),
    ("Workflow", "/o/headless-admin-workflow/v1.0/openapi.json"),
    ("Commerce catalog", "/o/headless-commerce-admin-catalog/v1.0/openapi.json"),
]

# APIs that only a Liferay with design libraries has. Without design libraries (the 2026.Q1 LTS) the scripts use
# the Global site and the fragment services instead (#506), so the preflight does not count them as missing there.
DESIGN_LIBRARY_APIS = {"Fragment Management"}
