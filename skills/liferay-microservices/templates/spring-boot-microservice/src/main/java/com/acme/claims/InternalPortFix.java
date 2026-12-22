package com.acme.claims;

import java.util.HashMap;
import java.util.Map;

import org.springframework.boot.context.event.ApplicationEnvironmentPreparedEvent;
import org.springframework.context.ApplicationListener;
import org.springframework.core.Ordered;
import org.springframework.core.env.ConfigurableEnvironment;
import org.springframework.core.env.MapPropertySource;

/**
 * Workaround for an LDM bug (LDA #158, #554): the routes publish Liferay's internal port, so the
 * domain reads host:8080 under https, which this container cannot reach. Liferay writes the routes
 * again every two minutes, so they cannot be repaired on disk for good. This listener runs after
 * the routes are read into the environment and before any bean uses them, and drops the port from
 * an https domain, so the token check (Liferay's signing keys) and every call back to Liferay go to
 * the public address. Remove it once LDM publishes the public domain.
 */
public class InternalPortFix
	implements ApplicationListener<ApplicationEnvironmentPreparedEvent>, Ordered {

	@Override
	public int getOrder() {
		return Ordered.LOWEST_PRECEDENCE;
	}

	@Override
	public void onApplicationEvent(ApplicationEnvironmentPreparedEvent event) {
		ConfigurableEnvironment environment = event.getEnvironment();

		String protocol = environment.getProperty(
			"com.liferay.lxc.dxp.server.protocol", "https");

		if (!protocol.equalsIgnoreCase("https")) {
			return;
		}

		Map<String, Object> fixed = new HashMap<>();

		for (String key : _KEYS) {
			String value = environment.getProperty(key);

			if (value != null) {
				String publicValue = value.replaceAll(":8080(?=\\s|$)", "");

				if (!publicValue.equals(value)) {
					fixed.put(key, publicValue);
				}
			}
		}

		if (!fixed.isEmpty()) {
			environment.getPropertySources(
			).addFirst(
				new MapPropertySource("ldaInternalPortFix", fixed)
			);
		}
	}

	private static final String[] _KEYS = {
		"com.liferay.lxc.dxp.domains", "com.liferay.lxc.dxp.main.domain",
		"com.liferay.lxc.dxp.mainDomain"
	};

}
