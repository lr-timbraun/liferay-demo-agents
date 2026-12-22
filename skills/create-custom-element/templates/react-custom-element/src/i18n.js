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

// A value of a headless _i18n map (for example a picklist entry's name_i18n) in the page's language. The maps are
// keyed by BCP 47 tags (en-US, de-DE, zh-Hans-CN), not by language IDs (zh_CN), so replacing _ with - misses
// languages such as Chinese. Matches the BCP 47 tag, then language and country, then the language alone; falls back
// to en-US and then to the plain value (for example the entry's name).

export function localized(i18n, fallback = '') {
	if (!i18n) {
		return fallback;
	}

	const tag = Liferay.ThemeDisplay.getBCP47LanguageId?.();

	if (tag && i18n[tag]) {
		return i18n[tag];
	}

	const [language, country] = Liferay.ThemeDisplay.getLanguageId().split('_');
	const keys = Object.keys(i18n).filter((key) => i18n[key]);
	const key =
		keys.find((key) => {
			const parts = key.split('-');

			return parts[0] === language && parts[parts.length - 1] === country;
		}) || keys.find((key) => key.split('-')[0] === language);

	return (key && i18n[key]) || i18n['en-US'] || fallback;
}
