"""A tiny JSON-backed address book so you can type ``wol send nas``.

File layout::

    {
      "nas":    {"mac": "aa:bb:cc:dd:ee:ff", "address": "192.168.1.255", "port": 9},
      "gaming": {"mac": "11:22:33:44:55:66"}
    }

Writes go to a temp file and are atomically renamed into place so a crash
mid-write never leaves a half-written book.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .mac import normalize_mac

_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def default_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "wol" / "hosts.json"


@dataclass
class Host:
    mac: str
    address: str | None = None
    port: int | None = None

    def to_json(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


class HostBook:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else default_path()
        self._hosts: dict[str, Host] = {}
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError(f"{self.path}: expected a JSON object")
        for name, entry in raw.items():
            self._hosts[name] = Host(
                mac=normalize_mac(entry["mac"]),
                address=entry.get("address"),
                port=entry.get("port"),
            )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {n: h.to_json() for n, h in sorted(self._hosts.items())}
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".hosts-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            os.replace(tmp, self.path)
        except BaseException:
            os.unlink(tmp)
            raise

    def add(self, name: str, mac: str, address: str | None = None, port: int | None = None) -> Host:
        if not _NAME.match(name):
            raise ValueError(f"invalid host name: {name!r}")
        host = Host(mac=normalize_mac(mac), address=address, port=port)
        self._hosts[name] = host
        return host

    def remove(self, name: str) -> None:
        if name not in self._hosts:
            raise KeyError(name)
        del self._hosts[name]

    def get(self, name: str) -> Host | None:
        return self._hosts.get(name)

    def items(self) -> list[tuple[str, Host]]:
        return sorted(self._hosts.items())

    def __len__(self) -> int:
        return len(self._hosts)

    def __contains__(self, name: object) -> bool:
        return name in self._hosts
