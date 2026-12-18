### Fixed
- **Users deploy checks CMS content per Space** (`user-permission-management`): `deploy_users.py` no longer fails with "reads HTTP 409" for personas whose roles may view a CMS content structure. It now checks those structures in each Space that holds items, and when the administrator's own read fails it prints that the check could not run instead of failing the deploy.
