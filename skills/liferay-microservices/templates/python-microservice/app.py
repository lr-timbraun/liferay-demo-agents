"""Backend actions of the ACME claims demo. Replace the example logic with the rules of the spec.

Liferay calls every route below with a JWT; liferay.verify() checks it and returns a client that acts
as the user who triggered the action. Payloads (verified on Liferay 2026.Q4):
- object action: objectActionTriggerKey, classPK (entry id), userId, userName, preferredLanguageId,
  objectEntry.values (field values), objectEntryDTO<ObjectName> (the entry as the REST API returns it).
- workflow action: entryClassPK, entryClassName, entryType, taskName, nextTransitionNames, userId,
  entryDTO (the entry), transitionURL (relative path; POST {"transitionName": ...} to it to complete
  the task - only works when the task is assigned to the triggering user, e.g. <assignments><user/>).
"""

import logging

import liferay
from fastapi import FastAPI, HTTPException, Request

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("acme-claims-actions")
app = FastAPI()
# Custom elements on the instance's own domains may call the routes from the browser (OAUTH2_GUIDE.md).
app.middleware("http")(liferay.cors)


@app.get("/ready")
def ready():
    return {"status": "READY"}


@app.post("/claims/triage")
async def triage_claim(request: Request):
    """Object action (onAfterAdd on ACME_CLAIM): sets the priority from the claimed amount."""
    token, claims, portal = liferay.verify(request)
    payload = await request.json()
    entry_id = payload["classPK"]
    values = payload["objectEntry"]["values"]
    log.info("ACTION triage claim %s by %s", entry_id, payload.get("userName"))
    priority = "high" if float(values.get("claimedAmount") or 0) >= 10000 else "normal"
    try:
        portal.patch(f"/o/c/claims/{entry_id}", {"priority": priority})
    except RuntimeError as error:
        log.error("ACTION triage claim %s failed: %s", entry_id, error)
        raise HTTPException(500, str(error)) from error
    log.info("ACTION triage claim %s done: priority=%s", entry_id, priority)
    return {"priority": priority}


@app.post("/claims/auto-approve")
async def auto_approve(request: Request):
    """Workflow action (onEntry of the 'review' task): approves small claims automatically."""
    token, claims, portal = liferay.verify(request)
    payload = await request.json()
    amount = float(((payload.get("entryDTO") or {}).get("properties") or {}).get("claimedAmount") or 0)
    if amount >= 1000:
        log.info("WORKFLOW claim %s stays in review (amount %s)", payload["entryClassPK"], amount)
        return {"transition": None}
    try:
        portal.post(payload["transitionURL"], {"transitionName": "approve"})
    except ValueError as error:  # a transitionURL outside this Liferay (see liferay.resolve)
        log.error("WORKFLOW claim %s refused: %s", payload["entryClassPK"], error)
        raise HTTPException(400, str(error)) from error
    log.info("WORKFLOW claim %s approved automatically (amount %s)", payload["entryClassPK"], amount)
    return {"transition": "approve"}
