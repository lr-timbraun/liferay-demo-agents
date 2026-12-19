package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.BaseRestController;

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
 * Validation rule on ACME_CLAIM: blocks a claim above the policy limit.
 * Payload: the entry, its fields at the top level (claimedAmount, externalReferenceCode, status).
 * Liferay waits for {"validationCriteriaMet": true|false}; false, an error or no answer blocks
 * the save with the rule's own error message. The token belongs to default-service-account.
 */
@RequestMapping("/claims/validate")
@RestController
public class ClaimValidationRestController extends BaseRestController {

	@PostMapping
	public ResponseEntity<String> post(
		@AuthenticationPrincipal Jwt jwt, @RequestBody String json) {

		JSONObject entry = new JSONObject(json);

		double amount = entry.optDouble("claimedAmount", 0);

		boolean valid = amount <= 50000;

		_log.info(
			"VALIDATE claim " + entry.opt("externalReferenceCode") +
				": amount " + amount + (valid ? " ok" : " blocked"));

		return ResponseEntity.ok(
			new JSONObject(
			).put(
				"validationCriteriaMet", valid
			).toString());
	}

	private static final Log _log = LogFactory.getLog(
		ClaimValidationRestController.class);

}
