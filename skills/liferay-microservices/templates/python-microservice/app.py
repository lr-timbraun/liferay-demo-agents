"""Backend actions of the ACME claims demo. Replace the example logic with the rules of the spec.

Liferay calls every route below with a JWT; liferay.verify() checks it and returns a client that acts as the token's
user. Payloads and answers (MICROSERVICE_GUIDE.md, checked against Liferay's source and on Liferay 2026.Q4):
- object action: classPK (entry id), objectActionTriggerKey, objectEntry.values (field values), userId, userName,
  preferredLanguageId. Liferay does not wait for the answer; the token is the triggering user's.
- workflow action: entryClassPK, taskName, nextTransitionNames, transitionURL, entryDTO with the entry's fields at its
  top level (entryDTO["claimedAmount"], not under "properties"). Liferay does not wait for the answer; the token is the
  task's first assignee's when that is a user (assign the task to <user/>), else default-service-account's.
- validation rule: the entry with its fields at the top level. Liferay waits for {"validationCriteriaMet": true|false}:
  false, an error or no answer blocks the save with the rule's error message. The token is default-service-account's.
"""

import logging
from typing import Annotated

import liferay
from fastapi import Body, FastAPI, HTTPException, Request

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("acme-claims-actions")
app = FastAPI()
# Routes are plain `def`, not `async def`: FastAPI then runs each call in its thread pool. The calls back to Liferay
# block, and Liferay may call this service again while one is running (a write-back triggers this service's
# validation rule); in an `async def` route that second call would wait for the first and both would time out.
# Callback rules (MICROSERVICE_GUIDE.md): actions check the token, then do their work with liferay.run_later() and
# answer at once; a handler skips the update its own write caused (liferay.own_update) and writes only what changes
# (liferay.changes); when it writes several entries, it writes the parent entry last.
# Custom elements on the instance's own domains may call the routes from the browser (OAUTH2_GUIDE.md).
app.middleware("http")(liferay.cors)


@app.get("/ready")
def ready():
    return {"status": "READY"}


TRIAGE_WRITES = {"priority"}  # the fields triage_claim writes: its loop guard ignores updates of only these


@app.post("/claims/triage")
def triage_claim(request: Request, payload: Annotated[dict, Body()]):
    """Object action (onAfterAdd or onAfterUpdate on ACME_CLAIM): sets the priority from the claimed amount."""
    token, claims, portal = liferay.verify(request)
    entry_id = payload["classPK"]
    if liferay.own_update(payload, TRIAGE_WRITES):
        log.info("ACTION triage claim %s skipped: the update only changed %s", entry_id, sorted(TRIAGE_WRITES))
        return {"status": "skipped"}
    log.info("ACTION triage claim %s by %s", entry_id, payload.get("userName"))
    liferay.run_later(f"ACTION triage claim {entry_id}", triage, portal, entry_id, payload["objectEntry"]["values"])
    return {"status": "accepted"}


def triage(portal, entry_id, values):
    priority = "high" if float(values.get("claimedAmount") or 0) >= 10000 else "normal"
    update = liferay.changes(values, {"priority": priority})
    if not update:
        log.info("ACTION triage claim %s done: priority already %s", entry_id, priority)
        return
    portal.patch(f"/o/c/claims/{entry_id}", update)  # with several entries to write: this one, the parent, last
    log.info("ACTION triage claim %s done: priority=%s", entry_id, priority)


@app.post("/claims/auto-approve")
def auto_approve(request: Request, payload: Annotated[dict, Body()]):
    """Workflow action (onEntry of the 'review' task): approves small claims automatically."""
    token, claims, portal = liferay.verify(request)
    # The entry's fields are at the top level of entryDTO (Liferay flattens its properties)
    amount = float((payload.get("entryDTO") or {}).get("claimedAmount") or 0)
    if amount >= 1000:
        log.info("WORKFLOW claim %s stays in review (amount %s)", payload["entryClassPK"], amount)
        return {"transition": None}
    try:
        liferay.resolve(portal.url, payload["transitionURL"])
    except ValueError as error:  # a transitionURL outside this Liferay
        log.error("WORKFLOW claim %s refused: %s", payload["entryClassPK"], error)
        raise HTTPException(400, str(error)) from error
    liferay.run_later(f"WORKFLOW claim {payload['entryClassPK']}", approve, portal, payload, amount)
    return {"transition": "approve"}


def approve(portal, payload, amount):
    portal.post(payload["transitionURL"], {"transitionName": "approve"})
    log.info("WORKFLOW claim %s approved automatically (amount %s)", payload["entryClassPK"], amount)


@app.get("/claims/estimate")
def estimate_claim(request: Request, amount: float, deductible: float = 500):
    """Custom route: a custom element calls it from the browser with the signed-in user's token
    (FromUserAgentApplication; MICROSERVICE_GUIDE.md, "Custom routes"). The answer is shown, not stored: anything that
    changes a record belongs in an object or workflow action instead."""
    token, claims, portal = liferay.verify(request)
    if amount < 0 or deductible < 0:
        raise HTTPException(400, "amount and deductible must not be negative")
    payout = round(max(0.0, amount - deductible) * 0.8, 2)
    log.info("ROUTE estimate for user %s: amount %s -> payout %s", claims.get("sub"), amount, payout)
    return {"amount": amount, "deductible": deductible, "estimatedPayout": payout}


@app.post("/claims/validate")
def validate_claim(request: Request, entry: Annotated[dict, Body()]):
    """Validation rule on ACME_CLAIM: blocks a claim above the policy limit. Liferay shows the rule's error message."""
    liferay.verify(request)
    amount = float(entry.get("claimedAmount") or 0)
    valid = amount <= 50000
    log.info(
        "VALIDATE claim %s: amount %s %s", entry.get("externalReferenceCode"), amount, "ok" if valid else "blocked"
    )
    return {"validationCriteriaMet": valid}
