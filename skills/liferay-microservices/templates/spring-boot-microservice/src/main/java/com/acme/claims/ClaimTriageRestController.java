package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.BaseRestController;

import java.net.URI;

import java.util.Set;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;

import org.json.JSONObject;

import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * Object action (onAfterAdd or onAfterUpdate on ACME_CLAIM): sets the priority from the claimed
 * amount. Callback rules (MICROSERVICE_GUIDE.md): the work runs on ActionWorkers, the update its
 * own write caused is skipped, and only a changed value is written.
 * Payload: objectActionTriggerKey, classPK (entry id), userId, userName, objectEntry.values (field
 * values) and objectEntryDTO[ObjectName] (the entry as the REST API returns it). Liferay does not
 * wait for the answer and shows the action as successful anyway: log the outcome. The token
 * belongs to the user who triggered the action.
 */
@RequestMapping("/claims/triage")
@RestController
public class ClaimTriageRestController extends BaseRestController {

	public ClaimTriageRestController(ActionWorkers actionWorkers) {
		_actionWorkers = actionWorkers;
	}

	@PostMapping
	public ResponseEntity<String> post(
		@AuthenticationPrincipal Jwt jwt, @RequestBody String json) {

		JSONObject payload = new JSONObject(json);

		long entryId = payload.getLong("classPK");

		if (LoopGuard.ownUpdate(payload, _WRITES)) {
			_log.info(
				"ACTION triage claim " + entryId +
					" skipped: the update only changed " + _WRITES);

			return ResponseEntity.ok("{\"status\": \"skipped\"}");
		}

		JSONObject values = payload.getJSONObject(
			"objectEntry"
		).getJSONObject(
			"values"
		);

		_actionWorkers.run(
			"ACTION triage claim " + entryId,
			() -> _triage(jwt.getTokenValue(), entryId, values));

		return ResponseEntity.ok("{\"status\": \"accepted\"}");
	}

	private void _triage(String token, long entryId, JSONObject values) {
		String priority =
			(values.optDouble("claimedAmount", 0) >= 10000) ? "high" : "normal";

		JSONObject changes = LoopGuard.changes(
			values, new JSONObject().put("priority", priority));

		if (changes.isEmpty()) {
			_log.info(
				"ACTION triage claim " + entryId + " done: priority already " +
					priority);

			return;
		}

		// Calls back as the user who triggered the action, with the caller's token. With several
		// entries to write, write this one, the parent, last.

		patch(
			"Bearer " + token, changes.toString(),
			URI.create(_portalURL() + "/o/c/claims/" + entryId));

		_log.info("ACTION triage claim " + entryId + " done: priority=" + priority);
	}

	private String _portalURL() {
		return lxcDXPServerProtocol + "://" + lxcDXPMainDomain;
	}

	// The fields this handler writes: its loop guard ignores updates of only these

	private static final Set<String> _WRITES = Set.of("priority");

	private static final Log _log = LogFactory.getLog(
		ClaimTriageRestController.class);

	private final ActionWorkers _actionWorkers;

}
