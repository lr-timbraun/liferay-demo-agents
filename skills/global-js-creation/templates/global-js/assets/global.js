/*
 * Global JS Template: site-wide behavior that pages, fragments and master pages opt into with CSS classes.
 *
 * - One IIFE: nothing leaks into the page's global scope.
 * - Loaded once per browser tab (data-senna-track: permanent in client-extension.yaml). init() runs on the first
 *   page and again after every single-page navigation (Liferay's 'endNavigate' event).
 * - init() is idempotent: it marks what it has handled, so running it twice changes nothing.
 * - Liferay's APIs: Liferay.Util.fetch('/o/...') (the user's session), never plain fetch or /api/jsonws.
 */
(function () {
	'use strict';

	var root = document.documentElement;

	if (root.dataset.gjtLoaded) {
		return;
	}

	root.dataset.gjtLoaded = 'true';

	var reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

	// Elements with the class "gjt-reveal" fade in when they scroll into view
	function revealOnScroll() {
		var elements = document.querySelectorAll('.gjt-reveal:not([data-gjt-ready])');

		if (!elements.length) {
			return;
		}

		if (reducedMotion || !('IntersectionObserver' in window)) {
			elements.forEach(function (element) {
				element.dataset.gjtReady = 'shown';
			});

			return;
		}

		var observer = new IntersectionObserver(
			function (entries) {
				entries.forEach(function (entry) {
					if (entry.isIntersecting) {
						entry.target.dataset.gjtReady = 'shown';
						observer.unobserve(entry.target);
					}
				});
			},
			{threshold: 0.15}
		);

		elements.forEach(function (element) {
			element.dataset.gjtReady = 'waiting';
			observer.observe(element);
		});
	}

	function init() {
		revealOnScroll();
	}

	if (document.readyState === 'loading') {
		document.addEventListener('DOMContentLoaded', init);
	}
	else {
		init();
	}

	if (window.Liferay && Liferay.on) {
		Liferay.on('endNavigate', init);
	}
})();
