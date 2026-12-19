### Fixed
- **Entries with a field the deployed object lacks** (`liferay-objects`): `deploy_entries.py` now stops before sending anything and names each entry and field the object in Liferay doesn't have, with the fields it has. Before, it crashed with a Python traceback (`KeyError`) on the first such field.
