"""Detecção do ambiente hospedeiro.

Usado SOMENTE para avisos na interface. Nenhum dado do hospedeiro entra na
pesquisa, no ranking ou nos comandos: o sistema-alvo é sempre o Arch Linux.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class HostInfo:
    os_id: str
    name: str
    version: str
    immutable: bool
    is_arch: bool

    @property
    def display(self) -> str:
        return f"{self.name} {self.version}".strip()


def _read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    data: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return data
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        data[key.strip()] = value.strip().strip('"').strip("'")
    return data


def detect_host() -> HostInfo:
    env = _read_os_release()
    os_id = env.get("ID", "linux").lower()
    name = env.get("NAME") or os_id
    version = env.get("VERSION") or env.get("VERSION_ID") or ""
    immutable = (
        os_id in {"bazzite", "fedora", "silverblue", "kinoite", "bluefin", "aurora"}
        and Path("/run/ostree-booted").exists()
    ) or Path("/run/ostree-booted").exists()
    return HostInfo(
        os_id=os_id,
        name=name,
        version=version,
        immutable=immutable,
        is_arch=os_id in {"arch", "archlinux", "endeavouros", "cachyos", "manjaro"},
    )


def target_notice(host: HostInfo) -> str:
    """Aviso exibido na interface quando o hospedeiro não é Arch."""
    if host.is_arch:
        return "Sistema-alvo: Arch Linux (hospedeiro compatível)."
    return (
        f"Executando em {host.display} — os pacotes e comandos abaixo são para "
        "Arch Linux e não devem ser executados neste sistema."
    )


def cache_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(Path.home(), ".cache")
    return Path(base) / "arch-reference"
