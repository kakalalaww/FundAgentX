from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class XalphaStatus:
    available: bool
    version: str | None
    message: str


def detect_xalpha() -> XalphaStatus:
    try:
        import xalpha  # type: ignore

        version = getattr(xalpha, "__version__", None)
        return XalphaStatus(True, str(version) if version else None, "xalpha is available")
    except Exception as exc:
        return XalphaStatus(False, None, f"xalpha unavailable: {exc}")
