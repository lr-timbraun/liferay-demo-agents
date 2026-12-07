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
 * Workflow action (onEntry of the review task): approves small claims automatically.
 * Payload: entryClassPK, entryDTO (the entry, with properties), taskName, nextTransitionNames and
 * transitionURL (a relative path). Taking the transition only works when the task is assigned to
 * the user who triggered the workflow (an empty user assignment in the workflow definition).
 */
@RequestMapping("/claims/auto-approve")
@RestController
public class ClaimAutoApproveRestController extends BaseRestController {

	@PostMapping
	public ResponseEntity<String> post(
		@AuthenticationPrincipal Jwt jwt, @RequestBody String json) {

		JSONObject payload = new JSONObject(json);

		JSONObject entry = payload.optJSONObject("entryDTO", new JSONObject());

		double amount = entry.optJSONObject(
			"properties", new JSONObject()
		).optDouble(
			"claimedAmount", 0
		);

		if (amount >= 1000) {
			_log.info(
				"WORKFLOW claim " + payload.get("entryClassPK") +
					" stays in review");

			return ResponseEntity.ok("{}");
		}

		String transitionURL = payload.getString("transitionURL");

		if (!transitionURL.startsWith("http")) {
			transitionURL =
				lxcDXPServerProtocol + "://" + lxcDXPMainDomain + transitionURL;
		}

		post(
			"Bearer " + jwt.getTokenValue(), "{\"transitionName\": \"approve\"}",
			URI.create(transitionURL));

		_log.info(
			"WORKFLOW claim " + payload.get("entryClassPK") +
				" approved automatically");

		return ResponseEntity.ok("{}");
	}

	private static final Log _log = LogFactory.getLog(
		ClaimAutoApproveRestController.class);

}
