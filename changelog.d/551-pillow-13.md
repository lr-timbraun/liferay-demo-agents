### Changed
- **Python 3.11 for contributors** (`repo`): developing LDA now needs Python 3.11 or newer, because the pinned development tools moved to Pillow 13, which no longer supports Python 3.10 (end of life since October 2026). `python scripts/dev-setup.py` says so on an older Python. Demo users are not affected: LDA still runs on Python 3.10, where pip installs a Pillow that supports it.
