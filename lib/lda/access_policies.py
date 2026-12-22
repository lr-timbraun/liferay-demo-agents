"""Service Access Policy entries: which remote service methods a caller may reach at all.

A visitor who is not signed in reaches a headless API only through a Service Access Policy entry marked *default*;
without one Liferay answers 403 before it checks any permission (verified on 2026.Q4.3 for
headless-admin-list-type, for anonymous calls and guest browser sessions alike). Permissions still decide what the
caller sees: an entry opens the door, it grants nothing.

Liferay has no headless API for these entries, so this module uses JSON-WS (sap.sapentry), the only way to read and
write them remotely.
"""

import json

from lda.rest import error_text

LIST = "sap.sapentry/get-company-sap-entries"
ADD = "sap.sapentry/add-sap-entry"
UPDATE = "sap.sapentry/update-sap-entry"


class PolicyError(Exception):
    """Liferay refused to read or write a policy entry."""


def find(liferay, company_id, name):
    """The policy entry with this name, or None."""
    status, data = liferay.jsonws(LIST, companyId=company_id, start=-1, end=-1)
    if status != 200 or not isinstance(data, list):
        raise PolicyError(f"cannot read the Service Access Policies (HTTP {status}): {error_text(data)}")
    return next((e for e in data if e.get("name") == name), None)


def signatures(entry):
    return {s.strip() for s in (entry.get("allowedServiceSignatures") or "").splitlines() if s.strip()}


def differences(entry, name, wanted):
    """What keeps an entry from letting guests call the wanted signatures (empty when it does)."""
    if entry is None:
        return [f"Service Access Policy '{name}' does not exist"]
    problems = []
    if not entry.get("enabled"):
        problems.append(f"Service Access Policy '{name}' is disabled")
    if not entry.get("defaultSAPEntry"):
        problems.append(f"Service Access Policy '{name}' is not a default policy, so guests do not get it")
    missing = sorted(set(wanted) - signatures(entry))
    if missing:
        problems.append(f"Service Access Policy '{name}' does not allow {', '.join(missing)}")
    return problems


def ensure(liferay, company_id, name, title, wanted):
    """Creates or extends a default, enabled policy entry that allows the wanted signatures.

    Signatures the entry already allows stay. Returns 'created', 'updated' or None (already in place)."""
    entry = find(liferay, company_id, name)
    if entry is not None and not differences(entry, name, wanted):
        return None
    params = {
        "allowedServiceSignatures": "\n".join(sorted(signatures(entry or {}) | set(wanted))),
        "defaultSAPEntry": "true",
        "enabled": "true",
        "name": name,
        "titleMap": json.dumps({"en_US": title}),
    }
    if entry is None:
        status, data = liferay.jsonws(ADD, **params)
    else:
        status, data = liferay.jsonws(UPDATE, sapEntryId=entry["sapEntryId"], **params)
    if status != 200 or not isinstance(data, dict) or "sapEntryId" not in data:
        raise PolicyError(f"Liferay refused Service Access Policy '{name}' (HTTP {status}): {error_text(data)}")
    return "created" if entry is None else "updated"
