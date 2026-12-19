### Changed
- **CMS structures keep versions** (`liferay-content`): the deploy script turns versioning on for every content structure it creates or updates, as the CMS structure builder does, so editors see an item's version history and can compare and restore versions. Existing structures get it on their next deploy; their items stay approved and guest-visible.
