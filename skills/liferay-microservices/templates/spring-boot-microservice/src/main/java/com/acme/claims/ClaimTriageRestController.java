package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.BaseRestController;

import java.net.URI;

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
 * Object action (onAfterAdd on ACME_CLAIM): sets the priority from the claimed amount.
 * Payload: objectActionTriggerKey, classPK (entry id), userId, userName, objectEntry.values (field
 * values) and objectEntryDTO[ObjectName] (the entry as the REST API returns it). Liferay does not
 * wait for the answer and shows the action as successful anyway: log the outcome. The token
 * belongs to the user who triggered the action.
 */
@RequestMapping("/claims/triage")
@RestController
public class ClaimTriageRestController extends BaseRestController {

	@PostMapping
	public ResponseEntity<String> post(
		@AuthenticationPrincipal Jwt jwt, @RequestBody String json) {

		JSONObject payload = new JSONObject(json);

		long entryId = payload.getLong("classPK");
		JSONObject values = payload.getJSONObject(
			"objectEntry"
		).getJSONObject(
			"values"
		);

		String priority =
			(values.optDouble("claimedAmount", 0) >= 10000) ? "high" : "normal";

		// Calls back as the user who triggered the action, with the caller's token.

		patch(
			"Bearer " + jwt.getTokenValue(),
			new JSONObject().put("priority", priority).toString(),
			URI.create(_portalURL() + "/o/c/claims/" + entryId));

		_log.info("ACTION triage claim " + entryId + " done: priority=" + priority);

		return ResponseEntity.ok(
			new JSONObject().put("priority", priority).toString());
	}

	private String _portalURL() {
		return lxcDXPServerProtocol + "://" + lxcDXPMainDomain;
	}

	private static final Log _log = LogFactory.getLog(
		ClaimTriageRestController.class);

}
