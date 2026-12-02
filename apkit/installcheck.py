"""Verificação antes de instalar: compara o pacote/versão do APK com o que está no telemóvel e classifica cada ficheiro.

kind: new (não instalada) | same (mesma versão) | upgrade (o APK é mais recente) | downgrade (o APK é mais antigo) | error
Funções puras (testadas) + `inspect()` que corre numa thread (lê o APK e pergunta ao telemóvel)."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from . import bundle
from .axml import ApkError, read_apk

log = logging.getLogger("apkit")


@dataclass
class Item:
    path: str
    name: str = ""
    package: str = ""
    label: str = ""
    vname: str = ""
    vcode: int = 0
    installed: bool = False
    inst_vname: str = ""
    inst_vcode: int = 0
    kind: str = "new"
    error: str = ""

    @property
    def title(self) -> str:
        return self.label or self.package or self.name

    @property
    def apk_ver(self) -> str:
        return self.vname or (str(self.vcode) if self.vcode else "?")

    @property
    def inst_ver(self) -> str:
        return self.inst_vname or (str(self.inst_vcode) if self.inst_vcode else "?")


def classify(vcode: int, vname: str, inst_vcode: int | None, inst_vname: str = "") -> str:
    """Compara o APK com a versão instalada (inst_vcode None = não instalada). O versionCode manda; sem ele, o nome."""
    if inst_vcode is None:
        return "new"
    if vcode and inst_vcode:
        return "same" if vcode == inst_vcode else ("upgrade" if vcode > inst_vcode else "downgrade")
    if vname and inst_vname:
        if vname == inst_vname:
            return "same"
        return "upgrade"  # sem códigos não dá para saber a ordem: trata-se como actualização
    return "upgrade"


def inspect(files: list[str], abilist: list[str] | None, installed_lookup) -> list[Item]:
    """Lê cada ficheiro (APK ou pacote dividido) e pergunta ao telemóvel a versão instalada. `installed_lookup(pkg)` devolve
    um objecto com version_name/version_code ou None. Nunca lança: um ficheiro ilegível fica com kind='error'."""
    out: list[Item] = []
    cache: dict = {}
    for f in files:
        it = Item(path=f, name=Path(f).name)
        try:
            if bundle.is_bundle(f):
                plan = bundle.plan_install(f, abilist)
                try:
                    info = plan.info
                finally:
                    plan.cleanup()
            else:
                info = read_apk(f)
            it.package, it.label, it.vname, it.vcode = info.package, info.label, info.version_name, info.version_code
        except (ApkError, Exception) as ex:  # noqa: BLE001
            it.kind, it.error = "error", str(ex)
            out.append(it)
            continue
        if it.package not in cache:
            try:
                cache[it.package] = installed_lookup(it.package)
            except Exception:
                log.exception("verificação da versão instalada")
                cache[it.package] = None
        cur = cache[it.package]
        if cur is not None:
            it.installed, it.inst_vname, it.inst_vcode = True, getattr(cur, "version_name", "") or "", int(getattr(cur, "version_code", 0) or 0)
        it.kind = classify(it.vcode, it.vname, it.inst_vcode if it.installed else None, it.inst_vname)
        out.append(it)
    return out


def needs_prompt(items: list[Item]) -> bool:
    """Há alguma coisa a avisar? (tudo «novo» instala-se sem perguntar)"""
    return any(i.kind in ("same", "upgrade", "downgrade") for i in items)
