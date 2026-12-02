"""Exemplos prontos para o Terminal e para as Macros: (texto, descrição PT, descrição EN).

Cada exemplo de macro tem de passar em `macros.parse_macro` (há um teste); os do terminal correm com `adb shell`."""
from __future__ import annotations

from .i18n import get_lang

TERMINAL: list[tuple[str, str, str]] = [
    ("getprop ro.build.version.release", "Mostra a versão do Android.", "Shows the Android version."),
    ("getprop ro.product.model", "Mostra o modelo do telemóvel.", "Shows the phone model."),
    ("getprop ro.product.manufacturer", "Mostra o fabricante do telemóvel.", "Shows the phone maker."),
    ("pm list packages -3", "Lista as apps que instalaste (de terceiros).", "Lists the apps you installed (third-party)."),
    ("pm list packages | grep google", "Procura apps pelo nome (aqui: as que têm «google»).", "Finds apps by name (here: those with 'google')."),
    ("dumpsys battery", "Estado da bateria: nível, temperatura e carregador.", "Battery status: level, temperature and charger."),
    ("df -h /sdcard", "Espaço usado e livre no armazenamento.", "Used and free storage space."),
    ("ls /sdcard/Download", "Lista os ficheiros da pasta Transferências.", "Lists the files in the Downloads folder."),
    ("input keyevent 3", "Carrega no botão Início (Home).", "Presses the Home button."),
    ("input keyevent 4", "Carrega no botão Voltar.", "Presses the Back button."),
    ("am start -a android.intent.action.VIEW -d https://exemplo.com", "Abre um link no navegador do telemóvel.", "Opens a link in the phone's browser."),
    ("screencap -p /sdcard/s.png", "Tira uma captura de ecrã e guarda-a no telemóvel (/sdcard/s.png).", "Takes a screenshot and saves it on the phone (/sdcard/s.png)."),
    ("logcat -d -t 50", "Mostra as últimas 50 linhas do registo do sistema.", "Shows the last 50 lines of the system log."),
    ("wm size", "Mostra a resolução do ecrã.", "Shows the screen resolution."),
    ("wm density", "Mostra a densidade (dpi) do ecrã.", "Shows the screen density (dpi)."),
    ("settings get global airplane_mode_on", "Modo avião: 0 = desligado, 1 = ligado.", "Airplane mode: 0 = off, 1 = on."),
    ("dumpsys activity activities | grep mResumedActivity", "Diz que app está aberta neste momento.", "Tells which app is open right now."),
    ("am force-stop com.exemplo.app", "Para uma app (troca pelo nome do pacote).", "Stops an app (replace with the package name)."),
    ("pm clear com.exemplo.app", "Apaga os dados de uma app (troca pelo nome do pacote).", "Clears an app's data (replace with the package name)."),
    ("ip addr show wlan0", "Mostra o endereço IP do Wi-Fi.", "Shows the Wi-Fi IP address."),
    ("uptime", "Há quanto tempo o telemóvel está ligado.", "How long the phone has been on."),
]

MACRO_FULL = (
    "# Exemplo completo: abre as Definições, desliza para baixo e volta ao início\n"
    "key home\n"
    "wait 1\n"
    "launch com.android.settings\n"
    "wait 2\n"
    "swipe 540 1600 540 600 400\n"
    "wait 1\n"
    "tap 540 800\n"
    "wait 1\n"
    "key back\n"
    "key home\n"
)

MACRO: list[tuple[str, str, str]] = [
    ("tap 360 800", "Toca no ponto x=360, y=800 (coordenadas do ecrã do telemóvel).", "Taps the point x=360, y=800 (phone screen coordinates)."),
    ("swipe 360 1200 360 400 300", "Desliza de baixo para cima em 300 ms (rolar a página).", "Swipes bottom to top in 300 ms (scrolls the page)."),
    ("swipe 900 800 100 800 250", "Desliza da direita para a esquerda (passar de ecrã).", "Swipes right to left (next screen)."),
    ("wait 1.5", "Espera 1,5 segundos antes do passo seguinte.", "Waits 1.5 seconds before the next step."),
    ("key home", "Carrega no botão Início.", "Presses Home."),
    ("key back", "Carrega no botão Voltar.", "Presses Back."),
    ("key recents", "Abre as apps recentes.", "Opens recent apps."),
    ("key enter", "Carrega em Enter.", "Presses Enter."),
    ("key vol_up", "Sobe o volume (também: vol_down, power, menu, mute).", "Volume up (also: vol_down, power, menu, mute)."),
    ("text ola mundo", "Escreve texto no campo em foco (usa só letras sem acentos).", "Types text into the focused field (use unaccented letters)."),
    ("launch com.android.settings", "Abre uma app pelo nome do pacote (aqui: Definições).", "Opens an app by package name (here: Settings)."),
    ("# isto é um comentário", "Linha que o APKit ignora: serve para explicar a macro.", "A line APKit ignores: use it to explain the macro."),
]


def lang_desc(item: tuple[str, str, str]) -> str:
    return item[1] if get_lang() == "pt" else item[2]
