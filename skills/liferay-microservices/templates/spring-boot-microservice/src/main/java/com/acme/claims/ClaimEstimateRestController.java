package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.BaseRestController;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;

import org.json.JSONObject;

import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/**
 * Custom route: a custom element calls it from the browser with the signed-in user's token
 * (FromUserAgentApplication; MICROSERVICE_GUIDE.md, "Custom routes"). Liferay's library checks
 * the token as for every other route, and answers the browser's CORS preflight for the instance's
 * domains. The answer is shown, not stored: anything that changes a record belongs in an object
 * or workflow action instead.
 */
@RequestMapping("/claims/estimate")
@RestController
public class ClaimEstimateRestController extends BaseRestController {

	@GetMapping(produces = MediaType.APPLICATION_JSON_VALUE)
	public ResponseEntity<String> get(
		@AuthenticationPrincipal Jwt jwt, @RequestParam double amount,
		@RequestParam(defaultValue = "500") double deductible) {

		if ((amount < 0) || (deductible < 0)) {
			return ResponseEntity.badRequest(
			).body(
				"{\"error\": \"amount and deductible must not be negative\"}"
			);
		}

		double payout =
			Math.round(Math.max(0, amount - deductible) * 0.8 * 100) / 100.0;

		_log.info(
			"ROUTE estimate for user " + jwt.getSubject() + ": amount " +
				amount + " -> payout " + payout);

		return ResponseEntity.ok(
			new JSONObject(
			).put(
				"amount", amount
			).put(
				"deductible", deductible
			).put(
				"estimatedPayout", payout
			).toString());
	}

	private static final Log _log = LogFactory.getLog(
		ClaimEstimateRestController.class);

}
