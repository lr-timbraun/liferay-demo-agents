package com.acme.claims;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import org.apache.commons.logging.Log;
import org.apache.commons.logging.LogFactory;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Runs object and workflow actions off Liferay's request (MICROSERVICE_GUIDE.md, "Callback
 * rules"). Liferay does not use the answer of either, so the controller checks the token, hands
 * the work to this pool and answers at once. A call back to Liferay that makes Liferay call this
 * service again (a validation rule, a new workflow run) then never waits for the request that
 * started it. Liferay's library waits for Liferay's answer without a time limit, which is why
 * the calls back belong here and not on the request thread. Failures are logged.
 */
@Component
public class ActionWorkers {

	public ActionWorkers(@Value("${liferay.action.workers:8}") int workers) {
		_executorService = Executors.newFixedThreadPool(workers);
	}

	public void run(String what, Runnable runnable) {
		_executorService.submit(
			() -> {
				try {
					runnable.run();
				}
				catch (Exception exception) {
					_log.error(what + " failed", exception);
				}
			});
	}

	private static final Log _log = LogFactory.getLog(ActionWorkers.class);

	private final ExecutorService _executorService;

}
