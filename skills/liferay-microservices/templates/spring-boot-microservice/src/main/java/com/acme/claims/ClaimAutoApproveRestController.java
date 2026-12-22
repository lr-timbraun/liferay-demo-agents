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
 * Payload: entryClassPK, entryDTO (the entry, its fields at the top level), taskName,
 * nextTransitionNames and transitionURL (a relative path). Liferay does not wait for the answer.
 * The token belongs to the task's first assignee when that is a user (an empty user assignment
 * in the workflow definition assigns the creator), otherwise to default-service-account.
 * Only this Liferay's own origin is ever called: a transitionURL pointing anywhere else is refused.
 * The transition runs on ActionWorkers, off Liferay's request (MICROSERVICE_GUIDE.md, "Callback
 * rules").
 */
@RequestMapping("/claims/auto-approve")
@RestController
public class ClaimAutoApproveRestController extends BaseRestController {

	public ClaimAutoApproveRestController(ActionWorkers actionWorkers) {
		_actionWorkers = actionWorkers;
	}

	@PostMapping
	public ResponseEntity<String> post(
		@AuthenticationPrincipal Jwt jwt, @RequestBody String json) {

		JSONObject payload = new JSONObject(json);

		JSONObject entry = payload.optJSONObject("entryDTO", new JSONObject());

		// The entry's fields are at the top level of entryDTO (Liferay flattens its properties)

		double amount = entry.optDouble("claimedAmount", 0);

		if (amount >= 1000) {
			_log.info(
				"WORKFLOW claim " + payload.get("entryClassPK") +
					" stays in review");

			return ResponseEntity.ok("{}");
		}

		URI transitionURI = _resolve(payload.getString("transitionURL"));

		if (transitionURI == null) {
			_log.error(
				"WORKFLOW claim " + payload.get("entryClassPK") +
					" refused: transitionURL is not on this microservice's " +
						"Liferay");

			return ResponseEntity.badRequest(
			).body(
				"{\"error\": \"transitionURL is not on this Liferay\"}"
			);
		}

		Object entryClassPK = payload.get("entryClassPK");
		String token = jwt.getTokenValue();

		_actionWorkers.run(
			"WORKFLOW claim " + entryClassPK,
			() -> {
				post(
					"Bearer " + token, "{\"transitionName\": \"approve\"}",
					transitionURI);

				_log.info(
					"WORKFLOW claim " + entryClassPK + " approved automatically");
			});

		return ResponseEntity.ok("{}");
	}

	/**
	 * Returns the URI for a path on this microservice's Liferay, or null when the value points
	 * anywhere else: the caller's token must never be sent to another host. The result always
	 * starts with Liferay's configured address; only path, query and fragment come from the value.
	 */
	private URI _resolve(String value) {
		URI base = URI.create(lxcDXPServerProtocol + "://" + lxcDXPMainDomain);

		try {
			if (value.startsWith("/") && !value.startsWith("//")) {
				return base.resolve(value);
			}

			URI uri = new URI(value);

			if ((uri.getHost() != null) &&
				uri.getScheme().equalsIgnoreCase(base.getScheme()) &&
				uri.getHost().equalsIgnoreCase(base.getHost()) &&
				(_port(uri) == _port(base))) {

				// Build the URI from Liferay's configured address, never from the payload's host

				return new URI(
					base.getScheme(), base.getAuthority(),
					(uri.getPath() == null) || uri.getPath().isEmpty() ? "/" : uri.getPath(),
					uri.getQuery(), uri.getFragment());
			}
		}
		catch (Exception exception) {
			_log.warn("Invalid transitionURL: " + exception.getMessage());
		}

		return null;
	}

	private int _port(URI uri) {
		if (uri.getPort() != -1) {
			return uri.getPort();
		}

		return "http".equalsIgnoreCase(uri.getScheme()) ? 80 : 443;
	}

	private static final Log _log = LogFactory.getLog(
		ClaimAutoApproveRestController.class);

	private final ActionWorkers _actionWorkers;

}
