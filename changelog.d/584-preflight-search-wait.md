### Fixed
- **Preflight right after a start or restore** (`workspace-snapshots`, `/lda:resume`): the preflight waits up to two minutes for search to find the admin user before it reports search as broken, so a restore or a restart no longer ends in a false "search does not answer" while Liferay is still filling its index.
