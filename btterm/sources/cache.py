"""Cache local em disco.

Serve a uma regra do terminal: quando uma fonte nao responde, a tela precisa
dizer QUAL falhou e DE QUANDO e o ultimo dado que temos. Guardamos aqui o
ultimo dado bom de cada chave, com o carimbo de quando foi buscado, para que
esse aviso sobreviva ao reinicio do programa.

Nada aqui inventa numero: so devolve o que ja veio da fonte, marcado como
cache e com data.
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CACHE_DIR = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "btterm"
CACHE_FILE = CACHE_DIR / "ultimo_dado.json"


def agora_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


_now_iso = agora_iso  # nome antigo, ainda usado por put()


def load() -> dict[str, Any]:
    try:
        with CACHE_FILE.open(encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(data: dict[str, Any]) -> None:
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CACHE_DIR, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, default=str)
        os.replace(tmp, CACHE_FILE)
    except OSError:
        pass


def put(key: str, payload: dict[str, Any]) -> None:
    data = load()
    data[key] = {"buscado_em": _now_iso(), "dado": payload}
    save(data)


def get(key: str) -> tuple[dict[str, Any] | None, str | None]:
    """Devolve (dado, buscado_em_iso) ou (None, None) se nunca houve dado bom."""
    entry = load().get(key)
    if not isinstance(entry, dict) or "dado" not in entry:
        return None, None
    return entry["dado"], entry.get("buscado_em")
