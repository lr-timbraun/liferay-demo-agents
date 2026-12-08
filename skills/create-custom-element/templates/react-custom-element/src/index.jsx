/* global Liferay */

// Registers the custom element and mounts the React app into it. Keep this file's structure: the element name
// must equal htmlElementName in client-extension.yaml, and the root must be unmounted when the element is removed.

import React from 'react';
import {createRoot} from 'react-dom/client';

import App from './App';
import './index.css';

const ELEMENT_NAME = 'custom-element-template';

// The extension's properties (client-extension.yaml) and each widget's own properties arrive as attributes.
const ATTRIBUTES = ['heading'];

class CustomElementTemplate extends HTMLElement {
	static get observedAttributes() {
		return ATTRIBUTES;
	}

	connectedCallback() {
		if (!this.root) {
			// Light DOM, so the theme's and Clay's CSS apply inside the element
			this.root = createRoot(this);
		}
		this.render();
	}

	attributeChangedCallback() {
		if (this.root) {
			this.render();
		}
	}

	disconnectedCallback() {
		if (this.root) {
			this.root.unmount();
			this.root = null;
		}
	}

	render() {
		const props = Object.fromEntries(
			ATTRIBUTES.map((name) => [name, this.getAttribute(name)])
		);

		this.root.render(<App {...props} />);
	}
}

if (!customElements.get(ELEMENT_NAME)) {
	customElements.define(ELEMENT_NAME, CustomElementTemplate);
}
