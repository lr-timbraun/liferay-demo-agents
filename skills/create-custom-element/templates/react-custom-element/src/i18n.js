/* global Liferay */

// UI texts per language. The page's language is Liferay.ThemeDisplay.getLanguageId() (for example en_US, de_DE);
// texts fall back to English.

const TEXTS = {
	de_DE: {
		error: 'Die Daten konnten nicht geladen werden.',
		greeting: 'Willkommen,',
		guest: 'Bitte melden Sie sich an.',
		heading: 'Beispielelement',
	},
	en_US: {
		error: 'The data could not be loaded.',
		greeting: 'Welcome,',
		guest: 'Please sign in.',
		heading: 'Sample element',
	},
};

export function t(key) {
	const languageId = Liferay.ThemeDisplay.getLanguageId();

	return (TEXTS[languageId] || TEXTS.en_US)[key] || TEXTS.en_US[key] || key;
}
