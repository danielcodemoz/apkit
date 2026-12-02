# Auditoria do APKit v0.2.0 (Claude) — tudo o que não é espelho/layout

Âmbito: revisão completa do código **fora** de espelho (`mirror.py`, `embed.py`, `ui_mirror.py` — arranque/incorporação),
polling de 1 s e layout/sobreposição de botões (esses estão com o outro engenheiro, no ramo da v0.2.1).
Ramo: `claude/apkit-audit` (sobre `main` = v0.2.0). Nada foi mesclado, nenhuma tag/release mexida.

Como foi feito: leitura de todos os módulos do âmbito, reprodução dos suspeitos com o adb falso (`tests/fake/adb`) e
com a interface real sob Xvfb, e testes novos para os bugs. Confirmei que falham no código antigo os de formulários,
configuração, caminhos, pacotes e interface (`test_ui_dialogs`, `test_audit_misc`, `test_ui_audit`); os de escape/`input text`
testam as funções novas (`q()`, `input_text_chunks`), por isso não correm no código antigo.
**128 testes passam** (antes 75), incluindo o fumo da interface e o `--selfcheck`.

> Limite desta auditoria: não tive o OPPO A40 nem Windows. Tudo o que depende do telemóvel real (ColorOS, Android 16,
> `run-as`, `screenrecord`, `cmd connectivity`...) ou do Windows (Win32, `adb.exe`, caminhos reais) está marcado
> **«não verificado»** em cada ponto e resumido no fim.

---

## Bugs corrigidos (por gravidade)

### Crítico

**1. Todos os formulários devolviam sempre «cancelado»** — `dialogs.py` (`5b123ee`)
- Sintoma: «Adicionar app», «Deep link / Intent», «Abrir Activity», «Idioma da app», «Nova pasta» (Ficheiros), «Colar texto»
  e «Abrir link» no menu do ecrã não faziam nada ao carregar em OK.
- Causa: `Dialog.button()` corria o `command` (que preenche `d.result` no `form()`) e **a seguir** fazia `self.result = value`
  com `value=None`, apagando o resultado.
- Correção: só substitui o resultado se `value is not None`. Teste: `tests/test_ui_dialogs.py` (falha no código antigo) e
  fluxos reais «Adicionar app», deep link e «Nova pasta» em `tests/test_ui_audit.py`.
- Telemóvel real: não é preciso.

### Alto

**2. Argumentos sem escape no shell do telemóvel** — `adbclient.py` (`4607b9f`)
- O `adb shell a b c` junta os argumentos com espaços e o `sh` do telemóvel volta a interpretá-los. Um deep link
  `https://x.com/p?a=1&b=2` perdia tudo depois do `&` (corria em segundo plano); uma Activity interna `Main$Inner`
  perdia o `$Inner`; `;`, `'`, `"` e `?` também.
- Correção: `Adb.shell()` aplica `shlex.quote` a cada argumento; os caminhos remotos de `ls/rm/mkdir/stat` usam o mesmo `q()`
  (antes só escapavam `'` à mão, e `list_dir`, `remove` e `mkdir` repetiam código diferente).
- Teste: `tests/test_audit_adb.py` (comando exacto enviado) e deep link real pela interface (`am_start.txt` do adb falso).
  O adb falso passou a separar comandos de uma só string com `shlex`, como o `sh` real (antes só aceitava `'...'`).
- **Não verificado em telefone:** que o `adb.exe` do Windows entrega a string com aspas intacta ao `sh` do ColorOS (é o
  comportamento documentado do adb, mas só se confirma com um deep link com `&` no OPPO).

**3. `input text` escrevia `%25` em vez de `%`; `%s` literal virava espaço** — `adbclient.text()`, `parsers.input_text_chunks` (`4607b9f`)
- O Android só converte `%s` em espaço; não há escape para `%`. O código trocava `%` por `%25` (aparecia literalmente).
- Correção: `%` fica `%`, e um `%` literal seguido de `s` vai noutro comando. Afecta colar texto, macros `text`, menu do ecrã.
- Teste: `test_input_text_chunks`, `test_text_sends_each_chunk_quoted`.

**4. «Reinstalar» podia deixar a app desinstalada** — `ui_apps.reinstall_app` (`debfcce`)
- Fazia `pm uninstall -k` e só depois lia o APK; ficheiro estragado/removido ⇒ app apagada do telemóvel (dados ficam, app não).
- Correção: o APK/pacote é validado primeiro (`_install_work(..., uninstall_first=True, keep_data=True)`).
- Teste: `test_reinstall_with_unreadable_apk_does_not_uninstall` (o estado do telemóvel falso mantém a app).

**5. A fila de eventos parava com qualquer diálogo modal aberto** — `ui._pump` (`c87b133`)
- `_pump` só se reagendava no fim; um callback que abre um diálogo (`wait_window`) corre um loop aninhado e a fila não era
  processada até fechar. Efeitos: o interruptor de permissões só recebia o resultado depois de fechar o diálogo (e o
  revert em caso de erro chegava tarde), o logcat parava durante os diálogos de erro.
- Correção: reagendar **antes** de correr os callbacks. Teste: `test_queue_keeps_running_while_a_modal_dialog_is_open`.
- Nota para o outro engenheiro: é um hunk pequeno no início de `_pump` em `ui.py`; ao resolver conflitos manter «reagendar primeiro».

**6. `config.json` podia rebentar o arranque ou perder-se** — `config.py` (`2daac0a`)
- JSON válido mas que não é um objecto (`[]`, `null`) levantava `AttributeError` (não apanhado) no arranque.
- Ficheiro gravado pelo Bloco de Notas (BOM) era rejeitado como «estragado» e **sobrescrito** pelos valores por omissão no
  save seguinte (apps e definições perdidas).
- Um `config.json` estragado era apagado no save seguinte; agora fica guardado como `config.json.bad`.
- Pacotes duplicados criavam cartões sobrepostos (um `dict` por pacote); `mirror_max_size` negativo ia parar ao scrcpy.
- Testes: `tests/test_audit_misc.py` (BOM, 6 tipos de JSON errado, `.bad`, duplicados).

**7. Captura de reserva criava `Transferências\APKit\_tmp`** — `adbclient.screencap_bytes` (`c3abd61`)
- Quando `exec-out screencap` falhava, usava `screenshot("_tmp")`, que **guarda na pasta do utilizador** e depois apagava o
  ficheiro — deixando sempre uma pasta `_tmp` vazia (contra a regra «pastas só ao guardar»). Afecta copiar ecrã, conta-gotas
  e o ZIP de diagnóstico.
- Correção: reserva com `screencap` + `pull` para a pasta temporária. Teste: `test_screencap_fallback_never_writes_into_downloads`.

### Médio

**8. «Estado da app» (TXT) congelava a interface** — `ui_errors.export_status_txt` (`1dbc212`): corria `dumpsys package`
(até 25 s) na thread da interface. Agora em segundo plano. Teste: `test_status_report_does_not_block_the_ui_thread`.

**9. Processos órfãos ao fechar o APKit** — `ui._on_close`/`DeviceMixin.shutdown_device` (`c87b133`): a gravação em curso
(`screenrecord` no telemóvel, ou `scrcpy --record` no PC) e o `getevent` da gravação de macros continuavam a correr.
Agora são parados (com limite de 8 s). *Limitação:* o vídeo em curso não é copiado ao fechar (fica em `/sdcard` ou no tmp).

**10. Macros** — `ui_device.macros_dialog` (`c87b133`): fechar o diálogo com Esc/X deixava `self.touch_rec` preenchido (o
botão «Gravar» passava a «parar» um gravador já parado); ficheiros de macro com BOM falhavam na 1.ª linha. `Dialog` ganhou
`on_close` (corre com Fechar, Esc ou X).

**11. Colisões de destino e nomes do Windows** — `paths.py`, `adbclient.pull_remote` (`707bf8e`)
- `store()` evitava colisões com `microsecond` (aleatório, podia sobrepor); agora `nome_1`, `nome_2`...
- `safe_dirname` aceitava `CON`, `NUL`, `COM1`... e nomes enormes (limite 100). Nomes Android com `:`/`?` falhavam ao
  mover para o Windows em «Ficheiros → Guardar no PC».

**12. Pacotes divididos: caminho extraído** — `bundle.plan_install` (`1f98fdb`): usava o nome da entrada do zip e não o
caminho devolvido por `extract()` (que remove `..` e caracteres inválidos no Windows): `..\` saía da pasta temporária e nomes
com `:` apontavam para ficheiros inexistentes. Teste com entrada `splits/../../escape.apk`.

**13. Cartão de um `.apks/.xapk/.apkm` dizia «APK: ficheiro ilegível»** (`debfcce`): o `apk_info` não existe para pacotes.
Agora mostra «pacote dividido (nome)».

**14. Ficheiros: ligações simbólicas** — `ui_files.files_dbl` (`8703ade`): duplo clique em `sdcard -> /storage/self/primary`
(ou outro link para pasta) tentava «descarregar». Agora testa com `[ -d ... ]` e entra na pasta.

**15. O gráfico de CPU nunca desenhava** — `adbclient.live_status` (`4607b9f`): `on_live_sample` lê `live["cpu_stat"]`, que
nunca era preenchido. Agora é lido (`/proc/stat`). *Nota:* uma leitura extra a cada amostra «ao vivo»; se o outro engenheiro
mexer na frequência do polling, é o mesmo `live_status()`.

**16. «Idioma da app: (sistema)» enviava um argumento vazio** — `set_app_locale` (`4607b9f`): o `--locales ''` perdia-se no adb.
Agora omite `--locales` (volta ao idioma do sistema). **Não verificado em telefone** (`cmd locale` precisa de Android 13+).

**17. Memória** — `ui_errors` (`700c991`, `a6cdc44`), `exports` (`6d43f49`)
- `self.pending` (logcat em pausa) crescia sem fim; agora limitado a `log_max_lines`.
- PNG do registo: 160 linhas de 5000 caracteres geravam uma imagem de ~110 000 px (centenas de MB); agora ≤ 400 linhas.
- Registo de menus flutuantes (`_menus`) crescia a cada abertura; agora `deque(maxlen=16)`.

**18. Gravação: dois cantos raros** — `adbclient.Recorder` (`ed6365e`, `d15a157`): `tick()` podia criar um segmento novo
a meio de `finish()` (um `screenrecord` que ninguém parava, até 3 min); uma tentativa falhada deixava o processo `adb` vivo
porque `abort()` não o via. Teste do lock em `test_audit_fake.py`.

**19. Pasta de saída relativa** — `ui_settings.apply_storage` (`e4ac77c`): um caminho relativo dependia da pasta de arranque
do `.exe`. Agora exige caminho completo (aceita `%USERPROFILE%` e `~`).

### Baixo

- **`am start` «Warning: Activity not started, its current task has been brought to the front»** era tratado como erro
  (é sucesso: a app já estava aberta) — `start_activity` (`992c5d9`).
- **Permissões pedidas com sufixo** (`android.permission.X: restricted=true`, Android 13+) eram ignoradas em
  `parse_package_details` (`d15a157`). Formato inferido do AOSP, **não verificado** com um dumpsys real do A40.
- **Registo (`apkit.log`)** sem rotação (um erro a cada 2 s do monitor enchia o disco) e as excepções de callbacks do Tk /
  threads perdiam-se (o `.exe` sem consola não tem stderr). Agora `RotatingFileHandler` 1 MB×3, `sys/threading.excepthook`
  e `report_callback_exception` escrevem no log (`53d7bbf`).
- **Handles/ficheiros**: `LogStream` fecha o pipe e recolhe o `adb logcat` (um handle por reinício no Windows); `bug_bundle`
  apaga o ZIP parcial se falhar e guarda o vídeo sem recomprimir; `Recorder.finish` fecha o ficheiro; `ScrcpyRecorder` apaga
  o `.mkv` vazio; `backup_data` apaga o `.tar` parcial e converte `TimeoutExpired` em `AdbError`; `clip.copy_image` liberta o
  bloco global se o portapapeis falhar.
- **`tools.run`** normaliza `\r\r\n` (adb antigo) e não só `\r\n`.

### Funcionalidade pequena que a auditoria pediu

- **APKs `testOnly`** (builds lançadas pelo Android Studio): o erro dizia para usar `adb install -t` no terminal. A app agora
  pergunta e repete com `-t` (`6b1a409`). Novas mensagens PT para `DEPRECATED_SDK_VERSION` (Android 14+ recusa targetSdk < 24),
  `ABORTED`, `VERIFICATION_FAILURE`, `INVALID_APK`, `PARSE_FAILED_NOT_APK`.

---

## Encontrado e **não** alterado (para decidir)

| Tema | Porquê não mexi |
|---|---|
| `restore_data` envia o `.tar` para `/data/local/tmp` e corre `run-as pkg tar xf`: a app pode não conseguir ler essa pasta (SELinux/ColorOS). Alternativa: `adb exec-in run-as pkg tar xf -`. | Não consigo testar `run-as` sem uma app debuggable no A40. |
| `backup/restore` só funciona com apps debuggable (já avisado no diálogo). | Limitação do Android. |
| Largar um ficheiro que não é APK no separador Apps envia-o para `/sdcard/Download` sem confirmar (só mostra um aviso). | Decisão de UX; está no README. |
| `export_window_png` usa `ImageGrab` (capta o que está no ecrã, incluindo outras janelas por cima). | Comportamento esperado; documentar. |
| Ficheiros TXT são UTF-8 sem BOM: o Bloco de Notas antigo (Windows < 1903) pode mostrar mal os acentos. | Mudar para `utf-8-sig` afecta quem lê os ficheiros noutras ferramentas. |
| Caminho temporário do `scrcpy --record` está em `%APPDATA%\APKit\tmp`; se o utilizador do Windows tiver acentos no nome, a codificação do argumento pelo scrcpy não foi verificada. | Precisa de Windows + nome com acentos. |
| `INSTALL_FAILED_DEPRECATED_SDK_VERSION`: o APKit só explica; não oferece `--bypass-low-target-sdk-block`. | Pode ser acrescentado como o `-t` se Daniel testar apps antigas. |

Ficheiros tocados que o outro engenheiro também pode tocar (para antecipar conflitos): `ui.py` (`_pump`, `_on_close`,
`setup_logging`, `report_callback_exception`), `adbclient.py` (`live_status`, `Recorder.tick`), `ui_apps.py` (`__init__` de
`_menus`, reinstalar, `_install_work`). Nenhum hunk toca no espelho, polling (`_monitor_loop`/`_poll_once`) ou layout.

## O que não foi possível verificar sem o telemóvel real / Windows

1. Escape de argumentos via `adb.exe` (Windows) → `sh` do ColorOS: deep link com `&`, Activity com `$`, texto com `'`/`"`.
2. `input text` com `%`/`%s` (comportamento do `input` do Android 16).
3. `cmd locale set-app-locales` sem `--locales`; `cmd connectivity set-package-networking-enabled`; `cmd connectivity airplane-mode`.
4. `run-as` (backup/restore), `pm clear --cache-only`, `pm uninstall -k` em Android 16.
5. `screenrecord` e o fallback `scrcpy --record` com 3 min de limite; paragem ao fechar o APKit.
6. Formato real de `dumpsys package` (permissões pedidas com sufixo) e de `ls -la` para links.
7. `tkinterdnd2` (arrastar e largar) no Windows com caminhos com espaços/acentos (o código usa `tk.splitlist`, que trata `{...}`).
8. Nada disto foi corrido em Windows aqui; o CI (Windows + Ubuntu) é o juiz: os testes novos que dependem do adb falso
   ou de X11 estão marcados para saltar no Windows, tal como os existentes.
