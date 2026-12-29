from apkit.config import AppEntry, Config


def test_launch_preserves_history_without_loading_it():
    cfg = Config()
    cfg.apps = [AppEntry("Anterior", "demo.one", "original.apk", True)]
    cfg.selected = "demo.one"
    cfg.begin_session()
    assert not cfg.apps and not cfg.selected
    saved = Config.from_json(cfg.to_json())
    assert saved.find("demo.one").fav
    saved.begin_session()
    saved.restore_previous()
    assert saved.find("demo.one").apk == "original.apk"


def test_resume_keeps_newer_files_and_never_duplicates_packages():
    cfg = Config()
    cfg.apps = [AppEntry("Antigo", "demo.one", "old.apk"), AppEntry("Dois", "demo.two")]
    cfg.begin_session()
    cfg.apps.append(AppEntry("Novo", "demo.one", "new.apk"))
    assert len(cfg.to_json()["apps"]) == 2
    cfg.restore_previous()
    cfg.restore_previous()
    assert len(cfg.apps) == 2
    assert cfg.find("demo.one").apk == "new.apk"
