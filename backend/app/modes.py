"""Server modes (DECISIONS.md D104).

full     one server does everything (the hackathon site; the default)
library  the hosted Library: reads, sharing, sign-in, blog; never simulates
engine   `nimbotics-engine` on the user's computer: simulates, keeps its data local, answers the hosted site
"""

from __future__ import annotations

import re
from typing import Literal

Mode = Literal["full", "library", "engine"]
MODES: tuple[Mode, ...] = ("full", "library", "engine")
LOCAL_ORIGINS = r"http://(localhost|127\.0\.0\.1)(:\d+)?"
ENGINE_OFFLINE = ("This site does not run simulations. Runs happen in the Nimbotics engine on your computer: "
                  "start it (the /engine page says how), then try again.")


def parse_mode(value: str | None) -> Mode:
    mode = (value or "full").strip().lower()
    if mode not in MODES:
        raise ValueError(f"NIMBOTICS_MODE must be one of {', '.join(MODES)}; got {value!r}")
    return mode  # type: ignore[return-value]


def simulates(mode: Mode) -> bool:
    return mode != "library"


def cors_origin_regex(mode: Mode, override: str | None, site_origin: str) -> str:
    """Origins that may call this API with cookies. Only an engine opens itself to the hosted site."""
    if override:
        return override
    if mode == "engine":
        return f"{LOCAL_ORIGINS}|{re.escape(site_origin.rstrip('/'))}"
    return LOCAL_ORIGINS
