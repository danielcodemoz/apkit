"""Textos da interface: português (Moçambique) por omissão, com inglês."""
from __future__ import annotations

_lang = "pt"

S: dict[str, dict[str, str]] = {
    "apps.resume": {"pt": "Abrir lista anterior", "en": "Open previous list"},
    # ---- estado do telemóvel
    "st.connected": {"pt": "{name} ligado", "en": "{name} connected"},
    "st.none": {"pt": "Sem telemóvel", "en": "No phone"},
    "st.none_hint": {
        "pt": "Liga o cabo USB, desbloqueia o telemóvel e activa a Depuração USB (Opções de programador).",
        "en": "Plug in the USB cable, unlock the phone and turn on USB debugging (Developer options).",
    },
    "st.unauthorized": {"pt": "Telemóvel por autorizar", "en": "Phone not authorised"},
    "st.unauthorized_hint": {
        "pt": "Olha para o ecrã do telemóvel e carrega em «Permitir depuração USB» (marca «Permitir sempre»).",
        "en": "Look at the phone screen and tap “Allow USB debugging” (tick “Always allow”).",
    },
    "st.offline": {"pt": "Telemóvel offline", "en": "Phone offline"},
    "st.offline_hint": {
        "pt": "Tira o cabo e volta a ligar. Se continuar, desactiva e activa a Depuração USB.",
        "en": "Unplug and replug the cable. If it persists, toggle USB debugging off and on.",
    },
    "st.other": {"pt": "Telemóvel em estado «{state}»", "en": "Phone in state “{state}”"},
    "st.other_hint": {
        "pt": "Desbloqueia o telemóvel e liga o cabo outra vez. Abre a Ajuda para mais pistas.",
        "en": "Unlock the phone and reconnect the cable. Open Help for more tips.",
    },
    "st.adb_missing": {"pt": "adb não encontrado", "en": "adb not found"},
    "st.adb_missing_hint": {
        "pt": "Instala com: winget install Genymobile.scrcpy (traz o adb), depois reabre o APKit.",
        "en": "Install with: winget install Genymobile.scrcpy (includes adb), then reopen APKit.",
    },
    "st.adb_timeout": {"pt": "adb sem resposta", "en": "adb not responding"},
    "st.adb_timeout_hint": {
        "pt": "Na Ajuda vê como reiniciar o adb (adb kill-server).",
        "en": "See Help for how to restart adb (adb kill-server).",
    },
    # ---- botões
    "btn.mirror": {"pt": "Ver ecrã", "en": "Show screen"},
    "btn.mirror_close": {"pt": "Fechar ecrã", "en": "Close screen"},
    "btn.help": {"pt": "Ajuda", "en": "Help"},
    "btn.ok": {"pt": "OK", "en": "OK"},
    "btn.cancel": {"pt": "Cancelar", "en": "Cancel"},
    "btn.close": {"pt": "Fechar", "en": "Close"},
    "btn.add": {"pt": "Adicionar", "en": "Add"},
    "btn.remove": {"pt": "Remover", "en": "Remove"},
    "btn.browse": {"pt": "Escolher…", "en": "Browse…"},
    "btn.add_app": {"pt": "+ Adicionar app", "en": "+ Add app"},
    "btn.pick_apk": {"pt": "Escolher APK…", "en": "Pick APK…"},
    "btn.refresh": {"pt": "Actualizar", "en": "Refresh"},
    "btn.choose_apk": {"pt": "Escolher APK", "en": "Choose APK"},
    "btn.install": {"pt": "Instalar", "en": "Install"},
    "btn.open": {"pt": "Abrir", "en": "Open"},
    "btn.stop": {"pt": "Parar", "en": "Stop"},
    "btn.clear_data": {"pt": "Limpar dados", "en": "Clear data"},
    "btn.uninstall": {"pt": "Desinstalar", "en": "Uninstall"},
    "btn.uninstall_install": {"pt": "Desinstalar e instalar", "en": "Uninstall and install"},
    "btn.install_downgrade": {"pt": "Instalar versão antiga", "en": "Install older version"},
    "btn.clear": {"pt": "Limpar", "en": "Clear"},
    "btn.pause": {"pt": "Pausar", "en": "Pause"},
    "btn.resume": {"pt": "Continuar", "en": "Resume"},
    "btn.save_report": {"pt": "Guardar relatório", "en": "Save report"},
    "btn.screenshot": {"pt": "Captura de ecrã", "en": "Screenshot"},
    "btn.rec_start": {"pt": "● Gravar vídeo", "en": "● Record video"},
    "btn.rec_stop": {"pt": "■ Parar ({t})", "en": "■ Stop ({t})"},
    "btn.rec_saving": {"pt": "A guardar…", "en": "Saving…"},
    "btn.open_shots": {"pt": "Pasta capturas", "en": "Screenshots"},
    "btn.open_videos": {"pt": "Pasta vídeos", "en": "Videos"},
    "btn.open_folder": {"pt": "Abrir pasta", "en": "Open folder"},
    "btn.add_item": {"pt": "Acrescentar", "en": "Add"},
    # ---- espelho
    "mirror.options": {"pt": "Ecrã espelhado:", "en": "Mirrored screen:"},
    "mirror.small": {"pt": "Janela pequena", "en": "Small window"},
    "mirror.awake": {"pt": "Manter telemóvel acordado", "en": "Keep phone awake"},
    "mirror.off": {"pt": "Desligar o ecrã do telemóvel", "en": "Turn phone screen off"},
    # ---- lista de apps
    "apps.title": {"pt": "As tuas apps", "en": "Your apps"},
    "apps.empty": {"pt": "Sem apps. Carrega em «Adicionar app» ou larga um .apk aqui.",
                   "en": "No apps. Press “Add app” or drop an .apk here."},
    "drop.hint": {"pt": "Larga aqui ficheiros .apk (vários de uma vez) para os instalar", "en": "Drop .apk files here (several at once) to install them"},
    "drop.sub": {"pt": "Funciona com vários ficheiros de uma vez.", "en": "Works with several files at once."},
    "drop.not_apk": {"pt": "Só ficheiros .apk podem ser instalados.", "en": "Only .apk files can be installed."},
    "opt.downgrade": {"pt": "Permitir instalar versão mais antiga (-d)", "en": "Allow installing an older version (-d)"},
    "opt.warnings": {"pt": "+ Avisos", "en": "+ Warnings"},
    "card.phone_unknown": {"pt": "No telemóvel: —", "en": "On phone: —"},
    "card.phone_ver": {"pt": "No telemóvel: versão {v} ({c})", "en": "On phone: version {v} ({c})"},
    "card.not_installed": {"pt": "No telemóvel: não instalada", "en": "On phone: not installed"},
    "card.apk_ver": {"pt": "APK: versão {v} ({c})", "en": "APK: version {v} ({c})"},
    "card.apk_missing": {"pt": "APK: ficheiro não encontrado", "en": "APK: file not found"},
    "card.apk_unreadable": {"pt": "APK: ficheiro ilegível", "en": "APK: unreadable file"},
    "card.apk_bundle": {"pt": "APK: pacote dividido ({name})", "en": "APK: split package ({name})"},
    "card.apk_none": {"pt": "APK: nenhum escolhido", "en": "APK: none chosen"},
    "badge.offline": {"pt": "sem telemóvel", "en": "no phone"},
    "badge.not_installed": {"pt": "não instalada", "en": "not installed"},
    "badge.update": {"pt": "actualização", "en": "update"},
    "badge.same": {"pt": "igual ao APK", "en": "same as APK"},
    "badge.newer_on_phone": {"pt": "telemóvel mais recente", "en": "phone is newer"},
    "badge.installed": {"pt": "instalada", "en": "installed"},
    "busy.installing": {"pt": "a instalar…", "en": "installing…"},
    "busy.opening": {"pt": "a abrir…", "en": "opening…"},
    "busy.stopping": {"pt": "a parar…", "en": "stopping…"},
    "busy.clearing": {"pt": "a limpar…", "en": "clearing…"},
    "busy.uninstalling": {"pt": "a desinstalar…", "en": "uninstalling…"},
    # ---- erros / logcat
    "tab.errors": {"pt": "Erros", "en": "Errors"},
    "tab.checklist": {"pt": "Lista de verificação", "en": "Checklist"},
    "log.title": {"pt": "Erros de {name}", "en": "Errors of {name}"},
    "log.title_all": {"pt": "Erros do telemóvel", "en": "Phone errors"},
    "log.counts": {"pt": "Falhas: {c} · Erros: {e}", "en": "Crashes: {c} · Errors: {e}"},
    "log.empty": {"pt": "Tudo calmo por aqui.\nAbre a app e os erros aparecem sozinhos.",
                  "en": "All quiet here.\nOpen the app and errors will show up by themselves."},
    "log.no_phone": {"pt": "Liga o telemóvel para ver os erros.", "en": "Connect the phone to see errors."},
    "log.disconnected": {"pt": "O telemóvel foi desligado.", "en": "The phone was disconnected."},
    # ---- lista de verificação
    "chk.title": {"pt": "{name} · versão {v}", "en": "{name} · version {v}"},
    "chk.no_version": {"pt": "?", "en": "?"},
    "chk.none": {"pt": "Escolhe uma app.", "en": "Pick an app."},
    "chk.opens": {"pt": "Abre sem falhar", "en": "Opens without crashing"},
    "chk.texts": {"pt": "Textos em PT e EN", "en": "Texts in PT and EN"},
    "chk.rotate": {"pt": "Rodar o ecrã", "en": "Rotate the screen"},
    "chk.offline": {"pt": "Sem rede (modo avião)", "en": "No network (airplane mode)"},
    "chk.back": {"pt": "Botão voltar", "en": "Back button"},
    "chk.perms": {"pt": "Permissões", "en": "Permissions"},
    # ---- mensagens
    "msg.need_phone": {"pt": "Liga o telemóvel primeiro (cabo USB e Depuração USB).",
                       "en": "Connect the phone first (USB cable and USB debugging)."},
    "msg.refreshing": {"pt": "A actualizar…", "en": "Refreshing…"},
    "msg.installed": {"pt": "Instalado com sucesso: {name} {v}", "en": "Installed successfully: {name} {v}"},
    "msg.opened": {"pt": "{name} aberta.", "en": "{name} opened."},
    "msg.stopped": {"pt": "{name} parada.", "en": "{name} stopped."},
    "msg.cleared": {"pt": "Dados de {name} limpos.", "en": "{name} data cleared."},
    "msg.uninstalled": {"pt": "{name} desinstalada.", "en": "{name} uninstalled."},
    "msg.open_failed": {"pt": "Não consegui abrir {name}. Está instalada?", "en": "Could not open {name}. Is it installed?"},
    "msg.stop_failed": {"pt": "Não consegui parar {name}.", "en": "Could not stop {name}."},
    "msg.clear_failed": {"pt": "Não consegui limpar os dados de {name}.", "en": "Could not clear {name} data."},
    "msg.uninstall_failed": {"pt": "Não consegui desinstalar {name}.", "en": "Could not uninstall {name}."},
    "msg.scrcpy_missing": {
        "pt": "O scrcpy não foi encontrado. Instala com: winget install Genymobile.scrcpy e reabre o APKit.",
        "en": "scrcpy was not found. Install it with: winget install Genymobile.scrcpy and reopen APKit.",
    },
    "msg.mirror_failed": {"pt": "O ecrã espelhado fechou com um erro:\n\n{out}", "en": "The mirrored screen closed with an error:\n\n{out}"},
    "msg.shot_taking": {"pt": "A tirar captura de ecrã…", "en": "Taking screenshot…"},
    "msg.shot_saved": {"pt": "Captura guardada: {name}", "en": "Screenshot saved: {name}"},
    "msg.shot_failed": {"pt": "Não consegui tirar a captura.\n\n{err}", "en": "Could not take the screenshot.\n\n{err}"},
    "msg.rec_saved": {"pt": "Vídeo guardado em:\n{path}", "en": "Video saved to:\n{path}"},
    "msg.rec_failed": {"pt": "Não consegui guardar o vídeo.\n\n{err}", "en": "Could not save the video.\n\n{err}"},
    "msg.report_saved": {"pt": "Relatório guardado em:\n{path}", "en": "Report saved to:\n{path}"},
    "err.generic": {"pt": "A instalação falhou. Resposta do adb:\n{raw}", "en": "Install failed. adb said:\n{raw}"},
    # ---- diálogos
    "dlg.error": {"pt": "Atenção", "en": "Heads up"},
    "dlg.install_failed": {"pt": "A instalação falhou", "en": "Install failed"},
    "dlg.mirror_failed": {"pt": "Ecrã espelhado", "en": "Mirrored screen"},
    "dlg.report_saved": {"pt": "Relatório guardado", "en": "Report saved"},
    "dlg.video_saved": {"pt": "Vídeo guardado", "en": "Video saved"},
    "dlg.pick_apk": {"pt": "Escolher ficheiro APK", "en": "Choose APK file"},
    "dlg.add_app": {"pt": "Adicionar app", "en": "Add app"},
    "field.name": {"pt": "Nome", "en": "Name"},
    "field.package": {"pt": "Pacote (ex.: com.empresa.app)", "en": "Package (e.g. com.company.app)"},
    "field.apk": {"pt": "Ficheiro APK (opcional)", "en": "APK file (optional)"},
    "dlg.bad_package": {"pt": "O nome do pacote não parece válido. Exemplo: com.empresa.app",
                        "en": "The package name does not look valid. Example: com.company.app"},
    "dlg.dup_package": {"pt": "Essa app já está na lista.", "en": "That app is already in the list."},
    "dlg.bad_apk": {"pt": "Não consegui ler este APK.\n\n{err}", "en": "Could not read this APK.\n\n{err}"},
    "dlg.wrong_pkg": {"pt": "Este APK é de outra app ({got}), e este cartão é de {want}.",
                      "en": "This APK belongs to another app ({got}); this card is for {want}."},
    "dlg.remove_title": {"pt": "Remover da lista?", "en": "Remove from list?"},
    "dlg.remove_msg": {"pt": "«{name}» sai da lista do APKit. A app no telemóvel não é apagada.",
                       "en": "“{name}” leaves the APKit list. The app on the phone is not deleted."},
    "dlg.clear_title": {"pt": "Limpar dados?", "en": "Clear data?"},
    "dlg.clear_msg": {"pt": "Isto apaga os dados e as definições de «{name}» no telemóvel (como se fosse recém-instalada).",
                      "en": "This erases “{name}” data and settings on the phone (like a fresh install)."},
    "dlg.uninstall_title": {"pt": "Desinstalar?", "en": "Uninstall?"},
    "dlg.uninstall_msg": {"pt": "«{name}» e os seus dados vão ser removidos do telemóvel.",
                          "en": "“{name}” and its data will be removed from the phone."},
    "dlg.reinstall_q": {
        "pt": "Queres desinstalar a versão que está no telemóvel e instalar esta? Os dados da app são apagados.",
        "en": "Do you want to uninstall the version on the phone and install this one? App data will be erased.",
    },
    "dlg.downgrade_q": {"pt": "Queres instalar na mesma, como versão mais antiga?",
                        "en": "Do you want to install it anyway, as an older version?"},
    "help.title": {"pt": "Ajuda: erros e soluções", "en": "Help: errors and fixes"},
}

INSTALL_ERRORS: dict[str, dict[str, str]] = {
    "INSTALL_FAILED_USER_RESTRICTED": {
        "pt": "O telemóvel bloqueou a instalação por USB (comum nos OPPO / ColorOS).\n"
              "Solução: Definições → Definições adicionais → Opções de programador → liga «Instalar via USB» "
              "(e «Depuração USB (definições de segurança)», se existir). Pode pedir a conta OPPO. "
              "Depois tenta outra vez e, se aparecer um aviso no ecrã, carrega em Instalar.",
        "en": "The phone blocked USB installs (common on OPPO / ColorOS).\n"
              "Fix: Settings → Additional settings → Developer options → turn on “Install via USB” "
              "(and “USB debugging (Security settings)” if shown). It may ask for an OPPO account. "
              "Then retry and tap Install if a prompt appears on the phone.",
    },
    "INSTALL_FAILED_UPDATE_INCOMPATIBLE": {
        "pt": "A versão que está no telemóvel foi assinada com outra chave (INSTALL_FAILED_UPDATE_INCOMPATIBLE), por isso o APK não pode ser instalado por cima dela.",
        "en": "The version on the phone was signed with a different key, so it cannot be updated in place.",
    },
    "INSTALL_FAILED_VERSION_DOWNGRADE": {
        "pt": "O telemóvel já tem uma versão mais recente desta app.",
        "en": "The phone already has a newer version of this app.",
    },
    "INSTALL_FAILED_INSUFFICIENT_STORAGE": {
        "pt": "O telemóvel não tem espaço livre suficiente. Apaga ficheiros ou apps e tenta de novo.",
        "en": "The phone does not have enough free storage. Delete files or apps and try again.",
    },
    "INSTALL_FAILED_NO_MATCHING_ABIS": {
        "pt": "Este APK não tem código para o processador do telemóvel (o OPPO A40 é arm64). Usa o APK arm64.",
        "en": "This APK has no code for the phone's processor (the OPPO A40 is arm64). Use the arm64 APK.",
    },
    "INSTALL_FAILED_OLDER_SDK": {
        "pt": "Este APK precisa de uma versão do Android mais recente do que a do telemóvel.",
        "en": "This APK needs a newer Android version than the phone has.",
    },
    "INSTALL_FAILED_TEST_ONLY": {
        "pt": "O APK está marcado como «só para teste». Compila-o como debug normal ou instala com adb install -t.",
        "en": "The APK is marked test-only. Build it as a normal debug build or install with adb install -t.",
    },
    "INSTALL_PARSE_FAILED_NO_CERTIFICATES": {
        "pt": "O APK não está assinado. Assina-o (mesmo que com a chave de debug) e tenta de novo.",
        "en": "The APK is not signed. Sign it (even with the debug key) and try again.",
    },
    "INSTALL_FAILED_DEPRECATED_SDK_VERSION": {
        "pt": "O Android 14 ou mais recente recusa apps feitas para uma versão muito antiga do Android (targetSdk abaixo de 24). "
              "Compila a app com um targetSdk mais recente ou, só para testes, instala pelo terminal com "
              "«adb install --bypass-low-target-sdk-block ficheiro.apk».",
        "en": "Android 14 or newer refuses apps built for a very old Android version (targetSdk below 24). "
              "Rebuild with a newer targetSdk or, for testing only, install from a terminal with "
              "“adb install --bypass-low-target-sdk-block file.apk”.",
    },
    "INSTALL_FAILED_ABORTED": {
        "pt": "A instalação foi cancelada. Olha para o ecrã do telemóvel: o OPPO pode ter pedido confirmação "
              "(ou a verificação de segurança recusou). Tenta de novo e aceita no telemóvel.",
        "en": "The install was cancelled. Look at the phone screen: OPPO may have asked for confirmation "
              "(or the security scan refused). Try again and accept on the phone.",
    },
    "INSTALL_FAILED_VERIFICATION_FAILURE": {
        "pt": "A verificação de segurança do telemóvel (Play Protect / OPPO) recusou o APK. No telemóvel escolhe "
              "«Instalar mesmo assim» ou desliga a verificação de apps por USB nas Opções de programador.",
        "en": "The phone's security check (Play Protect / OPPO) refused the APK. On the phone choose "
              "“Install anyway” or turn off app verification over USB in Developer options.",
    },
    "INSTALL_FAILED_INVALID_APK": {
        "pt": "O APK está inválido ou incompleto. Compila-o outra vez e confirma que o ficheiro não ficou cortado.",
        "en": "The APK is invalid or incomplete. Rebuild it and check the file was not truncated.",
    },
    "INSTALL_PARSE_FAILED_NOT_APK": {
        "pt": "O ficheiro não é um APK válido. Se for um .aab, usa o bundletool para gerar um .apks.",
        "en": "The file is not a valid APK. If it is an .aab, use bundletool to build an .apks.",
    },
    "INSTALL_FAILED_ALREADY_EXISTS": {
        "pt": "A app já existe no telemóvel. Tenta desinstalar primeiro.",
        "en": "The app already exists on the phone. Try uninstalling it first.",
    },
    "UNAUTHORIZED": {
        "pt": "O telemóvel ainda não autorizou este computador. Aceita «Permitir depuração USB» no ecrã do telemóvel.",
        "en": "The phone has not authorised this computer yet. Accept “Allow USB debugging” on the phone.",
    },
    "NO_DEVICE": {
        "pt": "O telemóvel desapareceu a meio. Verifica o cabo e tenta de novo.",
        "en": "The phone disappeared midway. Check the cable and try again.",
    },
    "TIMEOUT": {
        "pt": "A instalação demorou demasiado. Olha para o ecrã do telemóvel: pode estar à espera da tua confirmação.",
        "en": "The install took too long. Look at the phone screen: it may be waiting for your confirmation.",
    },
}

HELP: dict[str, list[tuple[str, str]]] = {
    "pt": [
        ("Sem telemóvel / lista de dispositivos vazia",
         "1. Liga o cabo USB e desbloqueia o telemóvel.\n"
         "2. No telemóvel: Definições → Sobre o dispositivo → toca 7 vezes em «Número de compilação»; depois "
         "Definições adicionais → Opções de programador → liga «Depuração USB».\n"
         "3. No ecrã do telemóvel escolhe o modo «Transferência de ficheiros» (alguns cabos só carregam: experimenta outro cabo ou outra porta).\n"
         "4. Se continuar vazio, abre o PowerShell e corre: adb kill-server  e depois  adb devices."),
        ("«Telemóvel por autorizar» (unauthorized)",
         "O telemóvel ainda não confia neste computador. Olha para o ecrã do telemóvel e carrega em "
         "«Permitir depuração USB», marcando «Permitir sempre». Se o aviso não aparecer, tira o cabo, volta a ligar, "
         "ou em Opções de programador usa «Revogar autorizações de depuração USB» e liga outra vez."),
        ("INSTALL_FAILED_USER_RESTRICTED (OPPO)",
         "O ColorOS bloqueia instalações por USB. Em Opções de programador liga «Instalar via USB» e, se existir, "
         "«Depuração USB (definições de segurança)». Pode pedir para iniciares sessão com a conta OPPO. "
         "Depois tenta outra vez e confirma o aviso no ecrã do telemóvel."),
        ("INSTALL_FAILED_UPDATE_INCOMPATIBLE",
         "A versão instalada foi assinada com outra chave. O APKit oferece «Desinstalar e instalar». "
         "Atenção: isso apaga os dados da app no telemóvel."),
        ("INSTALL_FAILED_VERSION_DOWNGRADE",
         "Estás a instalar uma versão mais antiga do que a do telemóvel. Marca «Permitir instalar versão mais antiga (-d)»."),
        ("Não consigo arrastar o APK",
         "O Windows não deixa arrastar ficheiros de uma janela normal para um programa que corra como "
         "Administrador. O APKit deve ser aberto com duplo clique normal (sem «Executar como administrador»). "
         "Também podes usar o botão «Escolher APK…»."),
        ("Ecrã espelhado não abre",
         "O APKit usa o scrcpy. Instala-o com: winget install Genymobile.scrcpy. Teclas úteis na janela do scrcpy: "
         "Alt esquerdo + F (ecrã inteiro), Alt esquerdo + R (rodar), Alt esquerdo + H (início)."),
        ("O Play Protect pergunta se quero instalar",
         "É normal em apps de teste. No telemóvel escolhe «Instalar mesmo assim»."),
        ("Os erros não aparecem",
         "Escolhe a app (clica no cartão: fica com contorno amarelo) e abre-a. O APKit mostra só erros dessa app. "
         "Marca «+ Avisos» para ver mais detalhe."),
    ],
    "en": [
        ("No phone / empty device list",
         "1. Plug in the USB cable and unlock the phone.\n"
         "2. On the phone: Settings → About device → tap “Build number” 7 times; then Additional settings → "
         "Developer options → turn on “USB debugging”.\n"
         "3. Choose “File transfer” USB mode (some cables only charge: try another cable or port).\n"
         "4. If still empty, open PowerShell and run: adb kill-server  then  adb devices."),
        ("“Phone not authorised” (unauthorized)",
         "The phone does not trust this computer yet. Look at the phone screen and tap “Allow USB debugging”, "
         "ticking “Always allow”. If no prompt shows, replug the cable, or use “Revoke USB debugging authorisations” "
         "in Developer options and reconnect."),
        ("INSTALL_FAILED_USER_RESTRICTED (OPPO)",
         "ColorOS blocks USB installs. In Developer options turn on “Install via USB” and, if present, "
         "“USB debugging (Security settings)”. It may ask you to sign in with an OPPO account. Then retry and "
         "confirm the prompt on the phone."),
        ("INSTALL_FAILED_UPDATE_INCOMPATIBLE",
         "The installed version was signed with another key. APKit offers “Uninstall and install”. "
         "Note: this erases the app data on the phone."),
        ("INSTALL_FAILED_VERSION_DOWNGRADE",
         "You are installing an older version than the one on the phone. Tick “Allow installing an older version (-d)”."),
        ("I cannot drag the APK",
         "Windows does not allow dragging files from a normal window into a program running as Administrator. "
         "Open APKit with a normal double-click (not “Run as administrator”). You can also use “Pick APK…”."),
        ("Mirrored screen does not open",
         "APKit uses scrcpy. Install it with: winget install Genymobile.scrcpy. Handy keys in the scrcpy window: "
         "left Alt + F (fullscreen), left Alt + R (rotate), left Alt + H (home)."),
        ("Play Protect asks whether to install",
         "Normal for test apps. On the phone choose “Install anyway”."),
        ("Errors do not show up",
         "Pick the app (click its card: it gets a yellow outline) and open it. APKit only shows that app's errors. "
         "Tick “+ Warnings” for more detail."),
    ],
}


from .i18n2 import HELP_EXTRA as _HE, N as _N  # noqa: E402

for _l, _items in _HE.items():
    HELP[_l].extend(_items)

for _k, (_pt, _en) in _N.items():
    S.setdefault(_k, {"pt": _pt, "en": _en})

from .i18n3 import N3 as _N3  # noqa: E402

for _k, (_pt, _en) in _N3.items():
    S[_k] = {"pt": _pt, "en": _en}


def set_lang(lang: str) -> None:
    global _lang
    _lang = lang if lang in ("pt", "en") else "pt"


def get_lang() -> str:
    return _lang


def T(key: str, **kw) -> str:
    entry = S.get(key)
    if not entry:
        return key
    txt = entry.get(_lang) or entry.get("pt") or key
    try:
        return txt.format(**kw) if kw else txt
    except (KeyError, IndexError):
        return txt


def install_error_text(code: str) -> str:
    e = INSTALL_ERRORS.get(code)
    return (e.get(_lang) or e["pt"]) if e else ""


def help_items() -> list[tuple[str, str]]:
    return HELP[_lang]
