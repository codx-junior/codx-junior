"""
Engine package for codx-junior.
Exposes CODXJuniorSession as the main entry point.

The session is resolved lazily on first access. Importing a leaf module of this
package (``codx.junior.engine.progress_callback``, ``...git_engine``...) must not
execute the whole engine: doing so closes the cycle
``engine -> session -> context -> knowledge_manager -> engine`` and breaks
``import codx.junior.tools`` / ``import codx.junior.ai.smol``.

Made with ❤️ by codx-junior
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only, never executed
    from codx.junior.engine.session import CODXJuniorSession

__all__ = ["CODXJuniorSession"]


def __getattr__(name: str):
    """Resolve the public session class on first use (PEP 562)."""
    if name == "CODXJuniorSession":
        from codx.junior.engine.session import CODXJuniorSession

        globals()[name] = CODXJuniorSession
        return CODXJuniorSession
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
