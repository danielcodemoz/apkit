# APKit

**Testar apps Android no telemóvel real, sem linhas de comandos.** O APKit está disponível em ZIP portátil e instalador offline para Windows
(`APKit.exe`, sem direitos de administrador) que usa o `adb` e o `scrcpy` por baixo. A janela abre
directamente na janela principal **maximizada**, com separadores em cima (**Dispositivo · Apps · Erros · Ficheiros**
e a roda das **Definições**) e, à direita, a coluna do **ecrã do telemóvel** (botão «Abrir ecrã», estado visível e barra de botões)
que podes mostrar ou ocultar. Por omissão o ecrã abre na **janela do scrcpy** (o caminho provado da v0.1); o modo incorporado é opcional/experimental.

O separador **Apps** começa vazio. **Abrir lista anterior** recupera as entradas guardadas sem pesquisar em Documentos ou Transferências. Para a versão portátil, extraia a pasta inteira, incluindo `_internal` e `scrcpy`, antes de abrir o executável.

**Apps → Histórico** mostra as instalações concluídas por este APKit desde a versão 0.2.11, por ordem da mais recente. Pesquise pelo nome, pacote, versão ou modelo. No menu ⋯ de um cartão pode consultar as instalações da aplicação. Apagar um registo, limpar os de uma aplicação ou limpar tudo só afecta o histórico local. A lista anterior continua independente.

**Actualização no Windows** — Execute o instalador 0.2.11 por cima da instalação anterior, sem desinstalar. No fim pode activar a consulta automática ao GitHub ao abrir a aplicação. Em Definições também pode verificar manualmente. O APKit só aceita o instalador x64 de uma versão estável mais recente de [apkit-site](https://github.com/danielcodemoz/apkit-site/releases), com nome, tamanho e SHA-256 validados. Termine gravações e transferências antes de confirmar a instalação. Os ficheiros extra da pasta anterior ficam na cópia de segurança. O ZIP portátil continua disponível em separado.

> v0.2.11 · [CHANGELOG](CHANGELOG.md) · scrcpy 5.0.1 (Genymobile, Apache-2.0) e adb vêm **incluídos** no zip.

## Como usar (português)

1. **Telemóvel (uma só vez):** Definições → Sobre o telemóvel → toca 7× em «Número de compilação»; depois Opções de
   programador → **Depuração USB**. Em OPPO/ColorOS liga também **«Instalar via USB»**.
2. **Abrir o APKit:** extrai `APKit-windows-x64.zip` (deixa a pasta `scrcpy` ao lado do `.exe`) e faz duplo clique em `APKit.exe`.
   Não precisa do scrcpy instalado; se a pasta faltar, o APKit procura `adb`/`scrcpy` no PATH e na pasta do WinGet
   (`winget install Genymobile.scrcpy`).
3. **Ligar por USB.** O chip no topo diz «OPPO A40 ligado» (ou «por autorizar» / «sem telemóvel» com uma dica).
4. **Apps:** arrasta `.apk`, `.apks`, `.xapk` ou `.apkm` (um ou vários) para a janela ou para o ecrã do telemóvel. Cada cartão
   tem Instalar, Abrir, Parar e **⋯ Mais**: forçar paragem, limpar cache/dados, informação (versão, permissões, tamanho,
   data de instalação, SDK alvo), gerir permissões, abrir link/deep link ou uma Activity, idioma da app, bloquear/permitir rede,
   exportar APK, copiar/restaurar dados (apps de depuração), memória usada, desinstalar mantendo dados, reinstalar e favoritos.
5. **Erros:** erros e falhas em directo da app escolhida, com pesquisa, filtro por etiqueta/nível, copiar linhas, N linhas
   guardadas, **Exportar** (TXT, PNG, ZIP completo) e **Lista de verificação** por app e versão.
6. **Dispositivo:** informação do telemóvel, bateria/armazenamento/RAM/CPU em directo (gráficos), atalhos rápidos (Wi-Fi, dados,
   modo avião, modo escuro, mostrar toques, manter acordado, rotação), testes de letra/densidade e predefinições, abrir link,
   escrever texto, macros de toques, terminal (`adb shell`), emparelhamento **Wi-Fi** e relatório de erros em ZIP.
7. **Ficheiros:** navegador do armazenamento do telemóvel com enviar/guardar/apagar/nova pasta e arrastar e largar.
8. **Ecrã do telemóvel (coluna da direita):** «Abrir ecrã» abre o scrcpy na sua janela (se falhar, vês o motivo na coluna e podes
   exportar o **Diagnóstico**); em Definições podes escolher «Incorporado (experimental)». Na janela do scrcpy: rato = toque (clique, arrastar, deslizar, toque longo, roda), **botão do meio =
   Início**, teclado e **área de transferência** sincronizados, largar `.apk` instala e outros ficheiros vão para `/sdcard/Download`.
   **Botão direito = menu** (Voltar, Início, Recentes, Captura, Gravar, Copiar ecrã, Rodar, Ligar/desligar ecrã, Bloquear,
   Notificações, Definições rápidas, Colar texto, Abrir link, Inspeccionar elemento, Copiar cor/coordenadas, Mostrar toques,
   volume, Fixar por cima, Ecrã inteiro). Por baixo há a barra de botões (voltar/início/recentes, volume, ligar, rodar, ecrã,
   notificações, captura, gravar, ecrã inteiro, mais).
9. **Capturas, vídeos e relatórios** vão para `%USERPROFILE%\Downloads\APKit\<nome da app>\`. As pastas só são criadas quando
   guardas o primeiro ficheiro; há botões «Abrir pasta». A pasta de base muda-se nas Definições.
10. **Definições** (guardadas em `%APPDATA%\APKit`): **8 temas** com pré-visualização em directo (Seguir o Windows, Escuro,
    Claro, Pastel, Azul-nocturno, Grafite, Sépia/Papel, Alto contraste) e cor de destaque por tema; idioma PT/EN; janela;
    opções do ecrã (resolução, bit rate, ecrã desligado, mostrar toques, áudio, abrir ao ligar, botão direito, método de
    gravação); pasta de saída; registo de erros; actualizações (opcional, com confirmação); repor predefinições; **Sobre**
    (créditos e licenças do scrcpy); **Diagnóstico (ZIP)** com registos (`%APPDATA%\APKit\logs`), versões do adb/scrcpy e o último erro do scrcpy.

### Atalhos
`Ctrl+1…4` separadores · `Ctrl+,` definições · `F5` actualizar · `Ctrl+M` mostrar/ocultar o ecrã · `Ctrl+Shift+S` captura ·
`Ctrl+Shift+R` gravar · `F11` ecrã inteiro · `Ctrl+Shift+B/H/A` voltar/início/recentes · `Ctrl+Shift+N` notificações ·
`Ctrl+F` procurar no registo · `Ctrl+L` limpar · `Ctrl+T` por cima · `F1` ajuda. Dentro do ecrã (scrcpy): `Alt+F` ecrã
inteiro, `Alt+R` rodar, `Alt+O`/`Alt+Shift+O` ecrã desligar/ligar, `Alt+B/H/S` voltar/início/recentes, `Alt+↑/↓` volume,
`Alt+P` ligar, `Alt+N` notificações, `Alt+C/V` copiar/colar, `Ctrl`+clique pinça. A lista completa está em **Ajuda (F1)**.

### Gravação de vídeo (correcção da v0.1)
O erro `failed to stat remote object /sdcard/apkit_rec_….mp4` vinha do `screenrecord` terminar logo (por exemplo o
codificador recusar o tamanho nativo) e o APKit tentar copiar um ficheiro que nunca existiu. Agora: a saída/erro do
`screenrecord` é lida, confirma-se que o processo está vivo e que o ficheiro existe, repete-se com tamanhos menores e outras
pastas (`/sdcard/Download`, `/data/local/tmp`), pára-se com SIGINT esperando que o tamanho estabilize, grava-se em segmentos
de 3 minutos e, se tudo falhar, grava com o **scrcpy** (`--record`, .mkv). As mensagens de erro dizem o que fazer.

### Ferramentas incluídas e licenças
O zip traz `scrcpy/` (scrcpy 5.0.1 + adb + DLLs, **sem modificações**), `NOTICE`, `THIRD-PARTY-NOTICES.md` e `LICENSES/`.
- **scrcpy** © Genymobile / Romain Vimont, licença **Apache-2.0**: <https://github.com/Genymobile/scrcpy>
- **adb** faz parte das **Android SDK Platform-Tools** (Google) e é usado ao abrigo dos termos do Android SDK.
- FFmpeg (LGPL), SDL3 (zlib), libusb (LGPL), customtkinter (MIT), tkinterdnd2 (MIT), Pillow (HPND): ver `THIRD-PARTY-NOTICES.md`.
O CI descarrega a versão fixada em `third_party/scrcpy.json` e **verifica o SHA-256**; nenhum binário está no repositório.

### O que ainda não foi testado num telemóvel/Windows real
(v0.2.5: perfis de fluidez (Rápido/Equilibrado/Qualidade), ecrã inteiro nativo, assistente de ligação sem fios, guia de primeira ligação, primeiro arranque vazio e ícone novo. v0.2.4: ecrã maior com divisor arrastável, ecrã inteiro real (F11/Esc), ecrã sempre de volta ao regressar de outras páginas e aviso «já instalado» ao instalar APKs. v0.2.3: o ecrã **incorporado** é o modo por omissão e tem 4 métodos — SetParent no frame, SetParent na janela principal, sobreposição seguida e captura de imagens —, tentados por ordem; só se os 4 falharem abre uma janela separada. O método usado e os erros do Windows ficam no Diagnóstico, em `incorporacao.txt`.)
Foi tudo validado com testes unitários, um `adb`/`scrcpy` simulados e capturas em Xvfb; **falta confirmar no Windows e num
OPPO com Android 16**: a incorporação do scrcpy (`SetParent`), o seguimento do tamanho e o ecrã inteiro com re-incorporação, a
detecção do botão direito sobre a janela do scrcpy, o `screenrecord` real, bloqueio de rede por app, idioma por app, modo avião
via `cmd`, copiar imagem para a área de transferência, gravação de macros (`getevent`), cópia/restauro de dados e a
inspecção por `uiautomator`. Limites conhecidos: sem simulação real de rede lenta; as cópias de dados só em apps de depuração.

## English (short)

APKit is a portable Windows app (`APKit.exe`, no installer, no admin) wrapping **adb** and **scrcpy** to test Android apps on a
real phone. It opens directly in a **maximized** window and has a top tab bar (Device · Apps · Errors · Files +
Settings gear) and a fixed right column with the **embedded phone screen** (show/hide). The mirror gives scrcpy's powers
(mouse as touch, middle-click Home, keyboard and clipboard sync, drag-and-drop APK install / file push) plus a rich
**right-click menu** (back/home/recents, screenshot, record, copy screen, rotate, screen off, notifications, quick settings,
paste text, open link, inspect element via uiautomator, pick colour/coordinates, show touches, volume, always on top,
fullscreen) and a toolbar. Each app has a **⋯ More** menu (force stop, clear cache/data, info, permissions, deep link/activity,
app language, network block, export APK, data backup/restore for debuggable apps, uninstall keeping data, reinstall, favourites).
Screenshots, recordings and reports are saved to `%USERPROFILE%\Downloads\APKit\<app name>\` (folders created lazily).
**Settings** (stored in `%APPDATA%\APKit`) offer 8 themes with live preview and a per-theme accent, PT/EN, window, mirror,
recording, storage and log options, an optional update check and a reset. The zip bundles scrcpy 5.0.1 (Apache-2.0,
Genymobile) and adb (Android SDK Platform-Tools) with licences and notices (`LICENSES/`, `NOTICE`, `THIRD-PARTY-NOTICES.md`).
Anything that needs the real phone or Windows (embedding, right-click polling, real screenrecord on Android 16, per-app
network/locale, macro recording, backup/restore, uiautomator inspect) is listed above as **not yet verified on hardware**.

## Desenvolvimento / Development

```
python -m venv .venv && .venv\Scripts\activate    # Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
python main.py                                    # abre a aplicação
python main.py --selfcheck out.json               # verifica ferramentas, licenças e arranque da UI
pytest                                            # testes (a UI usa o adb/scrcpy falsos em tests/fake; precisa de xvfb no Linux)
python tools/fetch_scrcpy.py                      # descarrega o scrcpy fixado + verifica o SHA-256
```
Variáveis úteis: `APKIT_ADB`, `APKIT_SCRCPY`, `APKIT_BUNDLE`, `APKIT_DOWNLOADS`, `APKIT_APPDATA`, `APKIT_HOME`.
