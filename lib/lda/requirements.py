"""
What an LDA workspace needs from Liferay: one list for the scaffold (which writes the settings before Liferay
starts) and the preflight (which checks the running instance), and the Liferay versions LDA supports.
"""

# The Liferay DXP versions LDA supports and tests (policy and test results: COMPATIBILITY.md, whose table must list
# exactly these; the audit checks it). Newest quarterly first, then the previous quarterly, then the LTS release.
# /lda:init recommends them, the preflight warns on any other version, /lda:resume recommends an upgrade to one of
# them, and the upgrade skill moves a workspace to one (lib/lda/liferay_version.py).
SUPPORTED_VERSIONS = [
    {"version": "2026.Q4.2", "tag": "2026.q4.2", "why": "Latest quarterly release"},
    {"version": "2026.Q3.10", "tag": "2026.q3.10", "why": "Previous quarterly release"},
    {"version": "2026.Q1.15 LTS", "tag": "2026.q1.15-lts", "why": "Latest LTS release"},
]

# Feature flags every LDA workspace needs. The scaffold adds them to files/portal-ext.properties; the preflight
# reads their state from the page's Liferay.FeatureFlags.
REQUIRED_FLAGS = {
    "LPD-35443": "Page Management API (page-creation)",
    "LPD-39244": "Fragment Management API",
    "LPD-57283": "Design Libraries",
    "LPD-10622": "Content Page Versioning",
    "LPD-63311": "MCP Server",
}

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
