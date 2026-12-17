package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.client.LiferayOAuth2AccessTokenManager;
import com.liferay.client.extension.util.spring.boot3.service.BaseService;

import java.net.URI;

import java.util.HashSet;
import java.util.Set;

import org.json.JSONArray;
import org.json.JSONObject;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.stereotype.Component;

/**
 * Privileged steps (MICROSERVICE_GUIDE.md, "Whose token for which step"). A step the caller may do
 * runs with the caller's token ("Bearer " + jwt.getTokenValue()). A step the caller may trigger but
 * not do runs with the service's own token, after callerRoles() showed that the caller may trigger
 * it: serviceAuthorization() returns it, from the headless server application named in
 * liferay.service.application.external.reference.code (also listed in
 * liferay.oauth.application.external.reference.codes, so that Liferay's library registers it).
 */
@Component
public class ServiceAccess extends BaseService {

	/**
	 * The names of the calling user's roles, read with the caller's own token. Needs the scope
	 * Liferay.Headless.Admin.User.everything.read on the user agent application.
	 */
	public Set<String> callerRoles(Jwt jwt) {
		JSONObject account = new JSONObject(
			get(
				"Bearer " + jwt.getTokenValue(),
				URI.create(
					"/o/headless-admin-user/v1.0/my-user-account" +
						"?fields=roleBriefs")));

		Set<String> names = new HashSet<>();

		JSONArray roles = account.optJSONArray("roleBriefs");

		for (int i = 0; (roles != null) && (i < roles.length()); i++) {
			names.add(roles.getJSONObject(i).optString("name"));
		}

		return names;
	}

	/**
	 * "Bearer <token>" of the service's own user (client credentials, refreshed by Liferay's
	 * library before it expires).
	 */
	public String serviceAuthorization() {
		if (_serviceApplicationExternalReferenceCode.isEmpty()) {
			throw new IllegalStateException(
				"liferay.service.application.external.reference.code is not " +
					"set: declare an oAuthApplicationHeadlessServer first");
		}

		String authorization = _liferayOAuth2AccessTokenManager.getAuthorization(
			_serviceApplicationExternalReferenceCode);

		if (authorization == null) {
			throw new IllegalStateException(
				"no token for " + _serviceApplicationExternalReferenceCode +
					"; see the log of LiferayOAuth2AccessTokenManager");
		}

		return authorization;
	}

	@Autowired
	private LiferayOAuth2AccessTokenManager _liferayOAuth2AccessTokenManager;

	@Value("${liferay.service.application.external.reference.code:}")
	private String _serviceApplicationExternalReferenceCode;

}
