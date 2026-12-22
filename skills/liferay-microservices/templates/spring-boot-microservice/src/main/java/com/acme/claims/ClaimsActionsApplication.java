package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.ClientExtensionUtilSpringBootComponentScan;
import com.liferay.client.extension.util.spring.boot3.client.ClientExtensionUtilSpringBootClientComponentScan;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Import;

/**
 * Liferay's client extension library verifies every call: the JWT must be signed by Liferay and
 * issued for an OAuth2 application in application-default.properties. Its client part provides the
 * service's own token for privileged steps (ServiceAccess).
 */
@Import(
	{
		ClientExtensionUtilSpringBootClientComponentScan.class,
		ClientExtensionUtilSpringBootComponentScan.class
	}
)
@SpringBootApplication
public class ClaimsActionsApplication {

	public static void main(String[] args) {
		SpringApplication application = new SpringApplication(
			ClaimsActionsApplication.class);

		// LDM workaround (#554): see InternalPortFix

		application.addListeners(new InternalPortFix());

		application.run(args);
	}

}
