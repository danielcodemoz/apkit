# APKit

**Testar APKs Android no telemóvel real, sem linhas de comandos.** O APKit é uma aplicação portátil para Windows
(um único `.exe`, sem instalador e sem direitos de administrador) que usa o `adb` e o `scrcpy` por baixo e mostra tudo
numa janela simples: estado do telemóvel, as tuas apps em cartões, erros em directo, capturas e vídeos.

## Como usar (português)

1. **Pré-requisitos (uma só vez)**
   - Instala o scrcpy, que já traz o adb: abre o PowerShell e corre `winget install Genymobile.scrcpy`.
   - No telemóvel, activa a **Depuração USB** (Definições → Sobre o dispositivo → toca 7 vezes em «Número de compilação»;
     depois Definições adicionais → Opções de programador → Depuração USB).
   - Em telemóveis OPPO/ColorOS, liga também **«Instalar via USB»** nas Opções de programador.
2. **Abrir o APKit**: descarrega `APKit-windows-x64.zip` (separador *Releases* ou o artefacto do GitHub Actions), extrai e
   faz **duplo clique** em `APKit.exe`. Abre-o como utilizador normal, **não** como administrador.
3. **Ligar o telemóvel** por USB. A barra de cima fica **verde** («OPPO A40 ligado»). Se estiver **vermelha** («Sem
   telemóvel») ou **laranja** («por autorizar»), lê a dica que aparece por baixo ou carrega em **Ajuda**.
4. **Instalar um APK**: arrasta um ficheiro `.apk` para a janela (funciona com vários de uma vez), ou usa **Escolher APK…**,
   ou o botão **Instalar** do cartão da app. O APKit lê o pacote e a versão do próprio APK e adiciona a app à lista se for nova.
   - Se aparecer `INSTALL_FAILED_UPDATE_INCOMPATIBLE`, o APKit oferece «Desinstalar e instalar» (apaga os dados da app).
   - Para instalar uma versão mais antiga marca «Permitir instalar versão mais antiga (-d)».
5. **Cartões das apps**: mostram a versão no telemóvel e a do APK, com os botões **Instalar**, **Abrir**, **Parar**,
   **Limpar dados** e **Desinstalar**. Clica num cartão para o seleccionar (contorno amarelo). **+ Adicionar app** e **✕**
   mudam a lista (nome + pacote + caminho do APK opcional).
6. **Erros em directo** (painel da direita): mostra só os erros e as falhas (`FATAL EXCEPTION`, ANR) da app seleccionada.
   **Limpar**, **Pausar** e **Guardar relatório** (texto UTF-8 com dados do telemóvel, versão da app, hora e o log) em
   `%USERPROFILE%\APK-teste\relatorios`.
7. **Ver ecrã**: abre o telemóvel numa janela do scrcpy (janela pequena, manter acordado, desligar o ecrã: opções por baixo da barra).
8. **Captura de ecrã** e **Gravar vídeo**: guardam em `%USERPROFILE%\APK-teste\capturas` e `...\videos` (vídeo até 3 minutos;
   carrega em «Parar» para guardar mais cedo).
9. **Lista de verificação**: separador ao lado de *Erros*. Uma lista por app **e versão** (abre sem falhar, textos PT/EN,
   rodar o ecrã, sem rede, botão voltar, permissões), guardada em `%APPDATA%\APKit`. Podes acrescentar os teus itens.
10. **PT | EN**: troca o idioma da interface a qualquer momento. **Ajuda** explica os erros mais comuns.

Pastas: APKs em `%USERPROFILE%\APK-teste` (por omissão `MeuPredio.apk`, `CleanDays.apk`, `StatusGo.apk`).
Configuração em `%APPDATA%\APKit\config.json`. O APKit procura o `adb` e o `scrcpy` primeiro no PATH e depois na pasta do WinGet.

## English (short)

APKit is a portable Windows GUI (single `.exe`, no installer, no admin rights) wrapping **adb** and **scrcpy** to test
Android APKs on a real phone.

1. Install scrcpy (it ships adb): `winget install Genymobile.scrcpy`. Enable **USB debugging** on the phone
   (on OPPO/ColorOS also **“Install via USB”**).
2. Download `APKit-windows-x64.zip` from Releases, extract it and double-click `APKit.exe` as a normal user.
3. Plug in the phone: the top bar turns green. Drag `.apk` files onto the window to install them; use the app cards to
   Open / Stop / Clear data / Uninstall.
4. The *Errors* panel shows only errors and crashes of the selected app (save a report with one click). The bottom bar takes
   screenshots and records video into `%USERPROFILE%\APK-teste`. A per-app, per-version checklist is saved in `%APPDATA%\APKit`.
5. Use the **PT | EN** toggle to switch language; **Help** lists common errors and fixes.

## Desenvolvimento / Development

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest -q                            # testes unitários (parsers, AXML, config, i18n, adb falso)
python main.py                                 # arrancar a app
pyinstaller --onefile --windowed --name APKit --collect-all customtkinter --collect-all tkinterdnd2 main.py
```

- `apkit/parsers.py`: saída do adb (devices, dumpsys, install, logcat) em funções puras.
- `apkit/axml.py`: leitor de `AndroidManifest.xml` binário (sem SDK).
- `tests/fake/adb`: um adb falso (OPPO A40) usado nos testes e em `tools/qa.sh` (QA visual com Xvfb).
- Variáveis de teste: `APKIT_ADB`, `APKIT_SCRCPY`, `APKIT_HOME`, `APKIT_APPDATA`.
- O GitHub Actions (`.github/workflows/build.yml`) corre os testes, compila o `.exe`, testa o arranque e publica o artefacto
  `APKit-windows-x64`; ao enviar uma tag `v*` cria a release com o zip.
