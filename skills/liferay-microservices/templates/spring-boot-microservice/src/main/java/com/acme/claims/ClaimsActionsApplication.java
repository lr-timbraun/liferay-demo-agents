package com.acme.claims;

import com.liferay.client.extension.util.spring.boot3.ClientExtensionUtilSpringBootComponentScan;

import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.annotation.Import;

/**
 * Liferay's client extension library verifies every call: the JWT must be signed by Liferay and
 * issued for the OAuth2 application in application-default.properties.
 */
@Import(ClientExtensionUtilSpringBootComponentScan.class)
@SpringBootApplication
public class ClaimsActionsApplication {

	public static void main(String[] args) {
		SpringApplication.run(ClaimsActionsApplication.class, args);
	}

}
