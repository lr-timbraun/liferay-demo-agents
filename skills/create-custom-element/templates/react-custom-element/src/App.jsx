/* global Liferay */

// Example component: shows the signed-in user's name, read with Liferay.Util.fetch (session and CSRF token, the
// user's own permissions). Replace it with the spec's UI; keep the loading, error and empty states.

import ClayLoadingIndicator from '@clayui/loading-indicator';
import React, {useEffect, useState} from 'react';

import {t} from './i18n';

export default function App({heading}) {
	const [state, setState] = useState({status: 'loading'});

	useEffect(() => {
		if (!Liferay.ThemeDisplay.isSignedIn()) {
			setState({status: 'guest'});

			return;
		}

		let active = true;

		Liferay.Util.fetch('/o/headless-admin-user/v1.0/my-user-account')
			.then((response) => {
				if (!response.ok) {
					throw new Error(`HTTP ${response.status}`);
				}

				return response.json();
			})
			.then((user) => active && setState({status: 'done', user}))
			.catch(
				(error) =>
					active && setState({message: error.message, status: 'error'})
			);

		return () => {
			active = false;
		};
	}, []);

	return (
		<div className="custom-element-template card">
			<div className="card-body">
				<h2 className="card-title">{heading || t('heading')}</h2>

				{state.status === 'loading' && <ClayLoadingIndicator size="sm" />}

				{state.status === 'guest' && <p className="card-text">{t('guest')}</p>}

				{state.status === 'error' && (
					<div className="alert alert-danger" role="alert">
						{t('error')} ({state.message})
					</div>
				)}

				{state.status === 'done' && (
					<p className="card-text">
						{t('greeting')} {state.user.givenName}
					</p>
				)}
			</div>
		</div>
	);
}
