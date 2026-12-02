# Changelog

## [0.2.1] - 2026-12-02

Correcção de regressão: a v0.2.0 tinha problemas no telemóvel/Windows real (ecrã que não abria, «refresh» de segundo a segundo,
consumo de memória, moldura do ecrã mal posicionada, botões sobrepostos). Esta versão volta ao caminho provado da v0.1 e
corta o que era pesado ou arriscado.

### Corrigido
- **Ecrã que não abria.** Por omissão o «Abrir ecrã» volta a abrir o **scrcpy na sua própria janela** (opções curtas e simples,
  como na v0.1). A incorporação (`SetParent`) passou a **opcional e experimental** (Definições › Ecrã do telemóvel); se falhar ou
  demorar mais de 5 s, o APKit abre sozinho uma janela normal e avisa. O `adb`/`scrcpy` do sistema (PATH/WinGet) passam à frente
  dos incluídos (evita dois servidores `adb` de versões diferentes a brigar); configurável. O estado do ecrã é sempre visível
  na coluna (a abrir / aberto / falhou, com o motivo), o erro do scrcpy é mostrado num diálogo e guardado em
  `%APPDATA%\APKit\logs\scrcpy.log`.
- **«Refresh» a cada segundo / consumo.** O monitor lançava ~3 processos `adb` por segundo (`ps -A`+`pidof` a cada 1,2 s,
  `dumpsys input`, `devices -l`, bateria/armazenamento/memória/pacotes) e **refazia toda a interface** em cada ciclo (a assinatura
  de estado nunca era gravada). Agora só corre `adb devices` (3 s; 10 s minimizado), o resto só **com o separador visível** e a ritmos
  lentos, e a interface só se actualiza quando algo muda (medido sob Xvfb com adb simulado, parado: 176–212 → 21–27 processos adb/min
  em Apps/Erros e 51 no Dispositivo; CPU da app 3,5–3,7 % → 0,7–0,95 %; CPU dos processos filhos 8–10,7 % → 1–2,2 %). O processo da app passou a ser detectado por evento (`Start proc` no logcat).
  O indicador «A correr» nunca funcionava: corrigido.
- **Memória.** O registo do separador Erros nunca apagava linhas antigas depois de cheio (a caixa de texto crescia sem fim); a lista
  de pausa, o terminal e o histórico passaram a ter limite; o logcat é filtrado na origem (avisos+erros; informação só no separador
  Erros com app escolhida) e a fila é limitada.
- **Layout.** Causas: (1) a linha por baixo de cada separador tinha largura 200 por omissão e alargava a barra de cima, empurrando e
  sobrepondo «Ocultar ecrã», ajuda e definições; (2) todos os botões com texto tinham largura 28 (sobreposição de «Instalar» com
  ▶ ■ ⋯); (3) o tamanho da janela era calculado em píxeis físicos e multiplicado outra vez pela escala do Windows (125/150 %), e o
  tamanho mínimo 1000×640 não cabia em ecrãs de 1366 px a 150 %; (4) a coluna do ecrã tinha largura fixa. Agora: botões com largura
  medida, barra de cima compacta em janelas estreitas (só ícones), cartões de apps que passam os botões para baixo, barras de
  ferramentas que quebram linha, Definições numa coluna quando é estreito, coluna do ecrã a 30 % da janela (262–372),
  janela sempre dentro do ecrã (mínimo 880×560). Verificado por um teste de geometria em 1024/1366/1920 com escalas 100/125/150 %.
- Erros do Tk e das threads passam a ficar no registo rotativo `%APPDATA%\APKit\logs\apkit.log` (o .exe não tem consola).
- Fechar o scrcpy já não bloqueia a interface até 3 s.

### Novo
- **Diagnóstico (ZIP)** (Definições e diálogo de erro do ecrã): registos, versões e origem do adb/scrcpy, `adb devices`, definições
  e o último erro do scrcpy, em `Downloads\APKit\Diagnóstico\`.
- Inspecção de elemento, cor do pixel e coordenadas funcionam também com a janela do scrcpy (pedem o ponto X/Y quando não vêm de um clique).
- Definições › Ecrã do telemóvel › «Incorporado (experimental)»: opcional, com recuo automático para a janela normal. Nenhuma função foi removida ou escondida.
- O CI corre o **scrcpy real** com as opções que o APKit gera (e um número de série falso) e falha se alguma opção for rejeitada.
- Testes de regressão dos fluxos essenciais (detectar telemóvel, instalar APK, abrir o ecrã pelo caminho por omissão, falha visível),
  auditoria que carrega em todos os botões e itens de menu, limites de memória, migração de definições e geometria.

### Auditoria completa (restantes bugs corrigidos)
- **Todos os formulários devolviam «cancelado»** (Adicionar app, Deep link/Intent, Abrir Activity, Idioma da app, Nova pasta, Colar texto,
  Abrir link): o resultado era apagado ao carregar em OK. Corrigido.
- **Argumentos sem escape no shell do telemóvel:** um deep link com `&`, uma Activity com `$`, `;`, aspas ou `?` perdiam-se. Agora todos os
  argumentos e caminhos remotos são escapados.
- `input text`: `%` escrevia `%25`; `%s` literal virava espaço. Corrigido.
- **«Reinstalar» podia deixar a app desinstalada** se o APK estivesse ilegível: agora valida primeiro.
- A fila de eventos parava enquanto um diálogo modal estava aberto (interruptor de permissões, logcat). Corrigido.
- `config.json`: JSON que não é objecto, ficheiro com BOM (Bloco de Notas) ou estragado já não rebenta o arranque nem apaga as
  definições (fica `config.json.bad`); apps duplicadas e `mirror_max_size` inválido tratados.
- A captura de reserva já não cria `Transferências\APKit\_tmp`; «Estado da app» (TXT) já não congela a interface; ao fechar o APKit
  páramos a gravação e o `getevent` das macros (processos órfãos); macros (Esc/X, BOM); colisões de nomes e nomes reservados do Windows
  (`CON`, `NUL`…); caminho extraído em pacotes `.apks/.xapk/.apkm`; ligações simbólicas em Ficheiros; o gráfico de CPU nunca desenhava;
  «Idioma da app: (sistema)» enviava argumento vazio; instalar APKs `testOnly` (`-t`) com mensagens claras para erros comuns do
  Android 14+/OPPO; «task brought to the front» do `am start` conta como sucesso; PNG do registo com linhas gigantes (memória);
  menus flutuantes e fila de pausa com limite; `apkit.log` com rotação e excepções registadas; pipes do logcat libertados.
- Logcat: ao mudar de separador o fluxo recomeça de imediato (antes havia uma janela de até 3 s em que se perdiam linhas, p. ex. um crash).
- Detalhe completo: `docs/AUDIT-CLAUDE.md`.

### Não testado no telemóvel real (OPPO A40 / Windows)
Tudo acima foi verificado só com um adb/scrcpy simulado (Ubuntu + Xvfb) e o CI (Ubuntu e Windows, incl. a compilação do .exe). **Não** foi
testado no telemóvel real nem num Windows com ecrã:
- Abrir o scrcpy real na janela própria no teu portátil e telemóvel (as opções são validadas contra o scrcpy real no CI, mas sem telemóvel ligado).
- O modo «Incorporado (experimental)» com `SetParent` (Win32) e o recuo automático ao fim de 5 s.
- Moldura/colunas e botões em ecrãs reais a 125/150 % (só simulado com escalas Xvfb 100/125/150 %).
- Consumo real de CPU/RAM no Windows (números acima são de Xvfb com adb simulado).
- Escape de argumentos pelo `adb.exe` → `sh` do ColorOS (deep link com `&`, Activity com `$`), `input text` com `%`, `cmd locale`, `cmd connectivity`,
  `run-as` (cópia/restauro de dados), `pm clear --cache-only`, `pm uninstall -k`, `screenrecord` e o recuo `scrcpy --record`, formato real do
  `dumpsys package`/`ls -la`, arrastar e largar (`tkinterdnd2`) com caminhos com acentos.
Se algo falhar, usa **Definições › Diagnóstico** e envia o ZIP.

## [0.2.0] - 2026-12-02

### Novo
- **Arranque:** ecrã inicial animado (~2 s) e janela principal **maximizada** por omissão (configurável).
- **Layout C:** separadores Dispositivo · Apps · Erros · Ficheiros + Definições, e coluna fixa à direita com o **ecrã do telemóvel
  incorporado** (scrcpy re-parentado com Win32 `SetParent`, acompanha o tamanho mantendo a proporção, fecha com o APKit, limpa
  ao desligar o cabo; mostrar/ocultar devolve o espaço). Se a incorporação falhar, o scrcpy abre à parte.
- **Menu de contexto no ecrã** (botão direito) e barra de botões; atalhos de teclado listados na Ajuda.
- **Temas:** Seguir o Windows, Escuro, Claro, Pastel, Azul-nocturno, Grafite, Sépia/Papel, Alto contraste, com pré-visualização em
  directo e cor de destaque por tema (um acento sóbrio; amarelo só em avisos/pormenores). Consistentes em todos os separadores,
  diálogos, painel de erros e moldura do ecrã.
- **Ícones desenhados em código** nos botões (sem ficheiros de imagem).
- **Menu «⋯ Mais» por app:** forçar paragem, limpar cache/dados, informação (versão, permissões, tamanho, data, SDK alvo),
  permissões, deep link/Activity, idioma da app, rede por app, exportar APK, copiar/restaurar dados, memória, desinstalar mantendo
  dados, reinstalar, favoritos, relatório TXT/PNG/ZIP.
- **Dispositivo:** info, bateria/armazenamento/RAM/CPU em directo, atalhos rápidos, testes de letra/densidade, predefinições,
  macros de toques, terminal, Wi-Fi (emparelhar/ligar), relatório de erros em ZIP.
- **Ficheiros:** navegador do telemóvel (enviar, guardar, apagar, nova pasta, arrastar e largar).
- **Definições** em `%APPDATA%\APKit` (tema, idioma, janela, ecrã, pasta, registo, actualizações opcionais, repor).
- **Exportar** estado/erros como TXT e PNG (painel de erros e por app).
- Instalação de `.apks`, `.xapk` e `.apkm` (split APKs), instalação em lote.
- **scrcpy 5.0.1 + adb incluídos** no zip, com `NOTICE`, `THIRD-PARTY-NOTICES.md`, licença Apache-2.0 e diálogo Sobre. O CI descarrega
  o scrcpy fixado e verifica o SHA-256; `APKit.exe --selfcheck` corre no CI.

### Corrigido
- **Gravação de vídeo** («failed to stat remote object /sdcard/apkit_rec_….mp4»): diagnóstico do screenrecord (stderr), verificação
  do processo/ficheiro, tentativas com tamanhos menores e outras pastas, paragem com SIGINT, segmentos de 3 min, alternativa
  com `scrcpy --record` e mensagens accionáveis; coberto por testes com saídas simuladas.
- Ficheiros de saída passam a `%USERPROFILE%\Downloads\APKit\<app>\`, criados só ao guardar.
- Segurança de threads no cliente adb, logcat longo limitado a N linhas, paragem limpa ao desligar o cabo, vários dispositivos.

### Não verificado em hardware real
Ver README («O que ainda não foi testado»).

## [0.1.0] - 2026-11
- Primeira versão: GUI para instalar APKs, ver erros, capturas e vídeos, com adb e scrcpy do sistema.
