from apkit import paths


def test_lazy_folders_and_names(tmp_path, monkeypatch):
    monkeypatch.setenv("APKIT_DOWNLOADS", str(tmp_path / "Downloads"))
    paths.set_storage_root("")
    assert paths.storage_root() == tmp_path / "Downloads" / "APKit"
    f = paths.out_file("StatusGo", "captura", "png")
    assert f.parent == tmp_path / "Downloads" / "APKit" / "StatusGo" and f.name.startswith("captura_")
    assert not (tmp_path / "Downloads").exists()  # calcular o caminho não cria pastas
    src = tmp_path / "x.png"
    src.write_bytes(b"1")
    final = paths.store(src, f)
    assert final.exists() and final.read_bytes() == b"1"
    # nome repetido não sobrescreve
    src.write_bytes(b"2")
    other = paths.store(src, f)
    assert other != final and final.read_bytes() == b"1"


def test_safe_dirname_and_override(tmp_path):
    assert paths.safe_dirname('A/B:C*') == "A_B_C_"
    assert paths.safe_dirname("  ") == "Dispositivo"
    assert paths.safe_dirname("Meu Prédio") == "Meu Prédio"
    paths.set_storage_root(str(tmp_path / "custom"))
    assert paths.app_dir("X") == tmp_path / "custom" / "X"
    paths.set_storage_root("")
