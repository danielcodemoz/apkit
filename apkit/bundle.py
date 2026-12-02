"""Instalação de pacotes divididos: .apks (bundletool), .xapk e .apkm."""
from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from .axml import ApkError, ApkInfo, read_apk

BUNDLE_EXTS = (".apks", ".xapk", ".apkm")
ABI_TOKENS = {
    "arm64_v8a": "arm64-v8a", "armeabi_v7a": "armeabi-v7a", "x86_64": "x86_64", "x86": "x86",
}


@dataclass
class InstallPlan:
    package: str = ""
    label: str = ""
    version: str = ""
    apks: list[str] = field(default_factory=list)
    obbs: list[tuple[str, str]] = field(default_factory=list)  # (ficheiro local, destino no telemóvel)
    tmpdir: str = ""
    info: ApkInfo | None = None

    def cleanup(self) -> None:
        if self.tmpdir:
            shutil.rmtree(self.tmpdir, ignore_errors=True)


def is_bundle(path: str) -> bool:
    return str(path).lower().endswith(BUNDLE_EXTS)


def _abi_of_split(name: str) -> str:
    """ABI a que um split pertence (ex.: base-arm64_v8a.apk -> arm64-v8a), ou ''."""
    stem = Path(name).stem.lower()
    for tok, abi in ABI_TOKENS.items():
        if stem.endswith("_" + tok) or stem.endswith("-" + tok) or stem.endswith("config." + tok):
            return abi
    return ""


def choose_splits(names: list[str], abilist: list[str]) -> list[str]:
    """Escolhe os splits a instalar: tudo, excepto ABIs que o telemóvel não suporta."""
    abis = set(abilist or [])
    chosen = []
    for n in names:
        abi = _abi_of_split(n)
        if abi and abis and abi not in abis:
            continue
        chosen.append(n)
    # só a melhor ABI (a primeira da lista do telemóvel) se houver várias compatíveis
    present = {_abi_of_split(n) for n in chosen if _abi_of_split(n)}
    if len(present) > 1 and abilist:
        best = next((a for a in abilist if a in present), "")
        chosen = [n for n in chosen if not _abi_of_split(n) or _abi_of_split(n) == best]
    return chosen


def plan_install(path: str, abilist: list[str] | None = None) -> InstallPlan:
    """Extrai um .apks/.xapk/.apkm para uma pasta temporária e devolve o plano de instalação."""
    abilist = abilist or []
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise ApkError("Ficheiro inválido: %s" % e) from e
    plan = InstallPlan(tmpdir=tempfile.mkdtemp(prefix="apkit_bundle_"))
    try:
        with zf:
            names = zf.namelist()
            manifest = {}
            if "manifest.json" in names:
                try:
                    manifest = json.loads(zf.read("manifest.json").decode("utf-8", "replace"))
                except ValueError:
                    manifest = {}
            apk_names: list[str] = []
            if manifest.get("split_apks"):
                apk_names = [x["file"] for x in manifest["split_apks"] if x.get("file") in names]
            if not apk_names:
                apk_names = [n for n in names if n.lower().endswith(".apk") and n.startswith("splits/")]
            if not apk_names:
                apk_names = [n for n in names if n.lower().endswith(".apk") and "/" not in n]
            if not apk_names:
                apk_names = [n for n in names if n.lower().endswith(".apk")]
            if not apk_names:
                raise ApkError("O pacote não contém ficheiros .apk")
            apk_names = choose_splits(apk_names, abilist)
            for n in apk_names:
                zf.extract(n, plan.tmpdir)
                plan.apks.append(str(Path(plan.tmpdir) / n))
            for e in manifest.get("expansions", []) or []:
                f, dst = e.get("file"), e.get("install_path")
                if f in names and dst:
                    zf.extract(f, plan.tmpdir)
                    plan.obbs.append((str(Path(plan.tmpdir) / f), "/sdcard/" + dst.lstrip("/")))
        # o pacote/versão vêm do APK base (o que tem manifesto com package)
        base = None
        for a in plan.apks:
            try:
                info = read_apk(a)
            except ApkError:
                continue
            if info.package and (base is None or "split" not in Path(a).name.lower() and "config" not in Path(a).name.lower()):
                base = info
                if "base" in Path(a).name.lower() or "master" in Path(a).name.lower():
                    break
        if base is None:
            raise ApkError("Não consegui ler o APK base do pacote")
        plan.info = base
        plan.package = manifest.get("package_name") or base.package
        plan.label = manifest.get("name") or base.label
        plan.version = base.version_name
        # o base primeiro (o adb install-multiple aceita qualquer ordem, mas fica mais legível)
        plan.apks.sort(key=lambda a: 0 if ("master" in Path(a).name.lower() or Path(a).stem.lower() == "base") else 1)
        return plan
    except Exception:
        plan.cleanup()
        raise
