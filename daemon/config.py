# ==============================================================================
#  Zoth Cursorz & Sovereign Computer-Use Daemon
#  Engineered by Neal Frazier Tech (@1nc0gn30) • NullAI Platform
# ==============================================================================

import os as _os

DAEMON_HOST = _os.environ.get("ZOTH_CURSORZ_HOST", "127.0.0.1")
DAEMON_PORT = int(_os.environ.get("ZOTH_CURSORZ_PORT", "9990"))
WS_PORT = int(_os.environ.get("ZOTH_CURSORZ_WS_PORT", "9991"))
TOKEN_FILE = _os.path.join(_os.path.expanduser("~"), ".config", "zoth", "cursorz-token")
TOKEN_ENV_NAMES = ("ZOTH_CURSORZ_TOKEN", "CURSORZ_API_TOKEN")
SHARED_MEM_PATH = "/dev/shm/zoth_cursorz.json"
MAX_CURSORS = 16
# Modest request cap: cursor/move payloads are tiny JSON; anything larger is
# refused before reading (413) instead of being buffered unboundedly.
MAX_BODY_BYTES = 1024 * 1024

DEFAULT_AGENT_STYLES = {
    "1nc0gn30": {
        "color": "#39d353",
        "label": "1nc0gn30",
        "symbol": "⣿",
        "icon": "reticle",
        "glow": "rgba(57, 211, 83, 0.45)"
    },
    "zoth": {
        "color": "#f5b82e",
        "label": "Zoth",
        "symbol": "⬡",
        "icon": "arrow",
        "glow": "rgba(245, 184, 46, 0.45)"
    },
    "sentinel": {
        "color": "#ef4444",
        "label": "Sentinel",
        "symbol": "◈",
        "icon": "target",
        "glow": "rgba(239, 68, 68, 0.45)"
    },
    "foundry": {
        "color": "#38bdf8",
        "label": "Foundry",
        "symbol": "⚙",
        "icon": "crosshair",
        "glow": "rgba(56, 189, 248, 0.45)"
    },
    "default": {
        "color": "#d4af37",
        "label": "Agent",
        "symbol": "✦",
        "icon": "arrow",
        "glow": "rgba(212, 175, 55, 0.45)"
    }
}
