"""Geração de comandos destinados ao Arch Linux.

Nada aqui é executado: os comandos são apenas texto para consulta e cópia.
"""

from __future__ import annotations

from ..models import InstallCommand, Origin, Package


def install_commands(packages: list[Package]) -> list[InstallCommand]:
    official = sorted({p.name for p in packages if p.origin is Origin.OFFICIAL})
    aur = sorted({p.name for p in packages if p.origin is Origin.AUR})
    commands: list[InstallCommand] = []

    if official:
        notes = []
        if any(p.is_multilib for p in packages if p.origin is Origin.OFFICIAL):
            notes.append(
                "Inclui pacotes do repositório multilib: habilite-o em /etc/pacman.conf antes."
            )
        commands.append(
            InstallCommand(
                label="Arch Linux — repositório oficial",
                command="sudo pacman -S --needed " + " ".join(official),
                note=" ".join(notes),
            )
        )

    if aur:
        commands.append(
            InstallCommand(
                label="Arch Linux — AUR (com helper)",
                command="paru -S --needed " + " ".join(aur),
                note="Requer um helper de AUR instalado. Revise o PKGBUILD antes de compilar.",
            )
        )
        if len(aur) == 1:
            name = aur[0]
            commands.append(
                InstallCommand(
                    label="Arch Linux — AUR (build manual)",
                    command=(
                        f"git clone https://aur.archlinux.org/{name}.git && "
                        f"cd {name} && makepkg -si"
                    ),
                    note="Alternativa sem helper. Revise o PKGBUILD antes de compilar.",
                )
            )

    return commands
