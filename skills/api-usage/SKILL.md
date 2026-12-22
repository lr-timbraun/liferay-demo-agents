---
name: api-usage
description: How to call Liferay REST APIs from custom elements (Liferay.Util.fetch), FreeMarker templates (restClient) and microservices, and the shared OAuth2 guide for client extensions (user agent and headless server applications, OAuth2Client, token verification, scopes).
---

# Skill: API Usage (Headless Integration)

## Description
Authentication, headers and endpoints for calling Liferay's headless REST APIs, and the OAuth2 rules every client extension shares.

## STRICT EXECUTION PROTOCOL (MANDATORY READS)

Never call Liferay's APIs from memory. Before writing code that calls them, read:
- **[references/API_USAGE_GUIDE.md](references/API_USAGE_GUIDE.md)**: authentication per caller, headers, endpoint paths, finding one object entry, uploading documents, CMS items in widgets (edit link, Recycle Bin, images for guests) and checking `/documents/...` links.
- **[references/OAUTH2_GUIDE.md](references/OAUTH2_GUIDE.md)**, whenever a custom element calls a microservice, a microservice receives calls from Liferay or a browser, or a microservice calls Liferay. It covers which authentication applies, the user agent and headless server applications, `OAuth2Client`, token verification, scopes, routes and the scope grant check.

## Available Resources
- API Usage Guide: `references/API_USAGE_GUIDE.md`
- OAuth2 Guide: `references/OAUTH2_GUIDE.md`
