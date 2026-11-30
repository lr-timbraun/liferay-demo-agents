"""Shared Python library for Liferay Demo Agents scripts.

Scripts inside the extension import it with the standard header:

    from pathlib import Path
    sys.path.insert(0, str(next(p / "lib" for p in Path(__file__).resolve().parents if (p / "lib" / "lda").is_dir())))
    from lda import env
"""
