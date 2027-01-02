# Changelog

## [0.2.11] - 2027-01-02

- O painel conserva a largura ao ocultar e voltar a mostrar, inclusive com escala de 175%. Uma sessão activa é retomada ao reabrir.
- Em Apps, o Histórico regista instalações e reinstalações bem-sucedidas, com pesquisa por aplicação, pacote, versão e modelo.
- A remoção de um registo, dos registos de uma aplicação ou de todo o histórico exige confirmação e preserva os APKs e os dados do telemóvel.

## [0.2.10] - 2027-01-02

- Reutilização dos cartões ao mudar favoritos, adicionar ou remover aplicações.
- Leitura de APK e pesquisa de pastas largadas em segundo plano.
- Listas de ficheiros em lotes com progresso. Pedidos antigos perdem efeito quando muda a pasta ou o dispositivo.
- Renovação dos dados de diagnóstico ao trocar de dispositivo e processamento mais frequente da fila sob carga.

## [0.2.6] - 2026-12-02

Corrige o ícone da janela/barra de tarefas e deixa a interface mais fluida (sem mudar funções).

### Ícone da janela e da barra de tarefas
- **Causa:** o CustomTkinter põe o ícone azul dele («CTk») 200 ms depois de criar cada janela, a não ser que se chame
  `iconbitmap(<ficheiro>)` antes; o APKit só definia o ícone-padrão da classe, que perde para esse. O `.exe` já tinha o ícone
  certo (10 tamanhos); só a janela, a barra de título e o botão da barra de tarefas mostravam o azul.
- **Correcção:** o ícone azul do CustomTkinter foi substituído pelo do APKit em **todas** as janelas (principal, diálogos, guias);
  a janela principal aplica-o logo à cabeça e envia `WM_SETICON` pequeno + grande ao Windows. Mesma caixa amarela no `.exe`, na
  barra de título, na barra de tarefas, no Alt+Tab e no atalho.
- O identificador da aplicação (AppUserModelID) mudou para `APKit.DesktopApp.2`, para o Windows não reutilizar associações antigas.
- A CI verifica que o `.exe` tem embutidos os 10 tamanhos, iguais ao `.ico` (`tools/check_exe_icon.py`).
- **Se o ícone antigo persistir** (o Windows guarda uma cache): fechar o APKit, desafixar e voltar a fixar o atalho, e reiniciar o
  Explorador de ficheiros (Gestor de Tarefas › Explorador do Windows › Reiniciar) ou limpar a cache de ícones (apagar
  `%LOCALAPPDATA%\IconCache.db` e `%LOCALAPPDATA%\Microsoft\Windows\Explorer\iconcache_*.db` com o Explorador fechado, e voltar a abri-lo).
  Convém também extrair o zip para uma pasta nova.

### Interface mais fluida (sem mudar funções)
- O ícone (`.ico` + 20 imagens) deixou de ser regenerado em cada arranque (cache em memória e em disco); o monitor em segundo plano
  já não chama o Tk; o `scrcpy --version` e a procura das ferramentas correm fora da UI e são pré-aquecidos; o espelhamento usa o
  caminho já em cache.
- Páginas pesadas (Telemóvel, Definições) constroem-se por fatias a seguir ao primeiro desenho, e o registo de arrastar-e-largar
  é feito em lotes; qualquer acção que precise dos controlos diferidos completa-os primeiro.
- **Medido só em ambiente simulado** (Linux/Xvfb, adb e scrcpy falsos; não em Windows nem telemóvel reais; mediana de 3), v0.2.5 → v0.2.6:
  construção da janela 0,98 s → 0,32 s; clique→ecrã visível na 1.ª visita: Telemóvel 1,06 s → 0,27 s, Definições 1,13 s → 0,41 s
  (Erros/Ficheiros/Apps sem alteração relevante); maior bloqueio da UI no arranque 1,15 s → 0,50 s; arranque até à janela pronta
  2,7 s → 2,0 s. Chamadas adb por segundo: sem alteração (≈0,3–0,5/s, o mesmo intervalo de polling, por fiabilidade).

## [0.2.5] - 2026-12-02

Resposta ao teste da v0.2.4 no OPPO A40 real: o ecrã aparece e o painel funciona; faltava fluidez, ecrã inteiro com vídeo
e uma ligação sem fios simples. **Nenhuma função foi removida ou escondida.**

### 1. Fluidez
- **Perfis do ecrã** em Definições › Ecrã do telemóvel: **Rápido** (720 px, 4 Mbps), **Equilibrado** (1024 px, 8 Mbps, o novo
  padrão) e **Qualidade** (resolução original, 16 Mbps), todos a 60 fps, H.264, sem áudio extra, buffer de vídeo mínimo
  (`--video-buffer=0`) e sem movimento do rato por cima (`--no-mouse-hover`). Mudar fps, débito ou resolução à mão passa a
  «Personalizado»; fica tudo guardado.
- Menos trabalho do APKit enquanto o ecrã está aberto: o seguimento da janela do scrcpy corre a ≤ 3 vezes por segundo,
  o layout é limitado, o pré-carregamento das páginas espera, e os temporizadores de dados abrandam. Um medidor de
  atrasos da interface escreve em `incorporacao.txt` («fluidez: …») para vermos se o APKit trava o vídeo.

### 2. Ecrã inteiro com vídeo
- Já não se tapa o vídeo com uma janela opaca: o APKit reabre o scrcpy com o **ecrã inteiro nativo** (`--fullscreen`) no
  monitor onde está, mantendo a proporção (barras pretas só nas laterais). Sai com **Esc** ou **F11** ou com o botão discreto
  «Sair do ecrã inteiro» (canto superior direito); a coluna volta ao normal.

### 3. Ligação sem fios, mais simples
- **Assistente de 3 passos** (com o cabo ligado): activa o modo sem fios, descobre sozinho o IP do telemóvel, liga-se e
  confirma. Não se escreve IP nem porta.
- **Emparelhamento Android 11+** (código de 6 dígitos) com procura automática por mDNS; guarda o último telemóvel e tem o
  botão **Reconectar sem fios**; avisa com clareza se o computador e o telemóvel estão em redes diferentes; **Desligar** o
  modo sem fios (e voltar ao USB).

### 4. Guia de primeira ligação
- Janelas passo a passo (Seguinte / Voltar / Fechar, progresso) no mesmo estilo do APKit, em português: liga o cabo →
  activar a depuração USB **por marca** (OPPO/Realme/OnePlus, Samsung, Xiaomi/Redmi, Tecno/Infinix, genérico) → «Permitir
  neste computador» → preparação automática (ecrã sempre ligado, atalho para as Opções de programador) → sem fios (opcional) →
  «Tudo pronto, já podes retirar o cabo».
- Detecta o telemóvel por USB **mesmo com a depuração desligada** (Windows: PnP; outros: `lsusb`) e dá o passo certo
  sozinho. «Não mostrar mais este guia»; reabre em Definições.

### 5. Primeiro arranque limpo e privacidade
- O APKit arranca **com a lista de apps vazia** e um ecrã de boas-vindas («Arrasta um APK para aqui»); sem apps, pastas ou
  dispositivos de ninguém. Configuração e estado só em `%APPDATA%\APKit`; as saídas em `Downloads\APKit` (criada só quando
  é preciso). O ZIP não traz nenhum `.apk`; a CI corre `tools/privacy_check.py` sobre o código e o ZIP.

### 6. Ícone novo
- Caixa amarela em formas grandes sobre quadrado verde-azulado, com contraste forte e sem detalhes finos; cada tamanho é
  desenhado à parte (16 a 256 px, 10 tamanhos reais no `.ico`, 256 em PNG). Usado no `.exe`, na janela, no cabeçalho e no
  atalho (Definições › Criar atalho). A barra de tarefas mostra o APKit e não o Python (AppUserModelID).

## [0.2.4] - 2026-12-02

Resposta ao teste da v0.2.3 no OPPO A40 real (Windows, scrcpy 5.0.1): a incorporação funcionou, mas havia 4 problemas.
**Nenhuma função foi removida ou escondida.**

### 1. Primeira abertura sem erro
- O APKit só mexe na janela do scrcpy (reparentar/redimensionar) depois de o scrcpy ter **desenhado o 1.º vídeo**
  (linha `texture: LxA` do registo) e a janela ter estabilizado (máx. 3 s) — antes mexia assim que a janela existia, em
  plena inicialização do descodificador.
- A abertura automática ao ligar o telemóvel espera 1 s depois de o adb estar pronto.
- **Repetição silenciosa**: se o scrcpy sair nos primeiros segundos com erro, o APKit tenta de novo **2 vezes** (700 ms
  entre tentativas) sem mostrar nada. Só depois aparece o aviso.
- O aviso **nunca** mostra o registo cru do scrcpy: só as linhas de erro reais, ou «saiu com o código N». Código 0 ou
  fechado pelo utilizador **não é erro**.
- O Diagnóstico regista código de saída, tempo e método de cada tentativa.

### 2. Ecrã maior
- A coluna do ecrã é mais larga (automática: o que o telemóvel precisa para ocupar a altura toda, máx. 45 % da janela),
  com **divisor arrastável** (25–65 %; duplo clique repõe o automático; a escolha fica guardada).
- Moldura mínima à volta do ecrã; o vídeo preenche a área mantendo a proporção do telemóvel (a janela do scrcpy ajusta-se
  à proporção real lida do registo, também ao rodar); os botões passam para uma **tira vertical** de 2 colunas (38 px,
  não ficam pequenos) e libertam altura para o telemóvel. Acompanha o redimensionar da janela sem atraso.

### 3. Ecrã inteiro a sério
- O botão (ou **F11**) cobre o **monitor onde o APKit está** com uma janela sem moldura e o telemóvel centrado a ocupar a
  altura; **Esc/F11** saem e o ecrã volta à coluna sem erro. Se não for possível, a coluna fica como estava e aparece um
  aviso curto. A máquina de estados tem testes.

### 4. Ecrã de volta nas outras páginas
- Definições, «Sobre» e diálogos já não deixam a coluna em branco: a janela do scrcpy é cortada correctamente pelas
  janelas-mãe (`WS_CLIPCHILDREN`), repintada (`RedrawWindow`) ao mudar de página/tema, ao mostrar a janela e ao fechar
  diálogos; nos métodos em que a janela é «irmã» (sobreposição) aparece uma nota «em pausa» em vez do vazio.

### 5. Instalar APK: aviso de «já instalado»
- Antes de instalar compara-se o `packageName` e `versionCode/versionName` do APK com o instalado no telemóvel:
  - **mesma versão** → «Esta versão já está instalada no telemóvel»: *Reinstalar mesmo assim (mantém os dados)* /
    *Desinstalar e instalar de novo (apaga dados)* / *Cancelar*;
  - **versão diferente** → «Vai substituir a versão X pela Y»; **inferior** → aviso de downgrade (pode falhar) com a opção
    de usar `-d`.
- Vale para arrastar e largar, vários APKs de uma vez (**um só resumo**: instalar tudo / ignorar os já instalados /
  cancelar) e o botão da linha.
- `INSTALL_FAILED_UPDATE_INCOMPATIBLE` (assinatura diferente) tem mensagem em português e a opção de desinstalar e instalar.

### Verificação
Testes unitários novos (repetição, gate do 1.º vídeo, ecrã inteiro, já instalado, largura da coluna) e a matriz de layout.
**Só se valida no telemóvel/Windows real:** o método de incorporação usado, a causa real da saída na 1.ª abertura, o ecrã
inteiro no monitor e o repintar nas páginas.

## [0.2.3] - 2026-12-02

Resposta ao teste da v0.2.2 no portátil Windows com o OPPO A40 real (o ecrã abria numa janela separada; o ecrã inicial
demorava; botões e pastas pequenos; faltavam exemplos no Terminal e nas Macros; a troca de tema era lenta).
**Nenhuma função foi removida ou escondida.**

### 1. O ecrã dentro do APKit — agora com 4 métodos, sem depender de um só
- Em vez de uma única técnica, o APKit tenta **por ordem** (o escolhido nas Definições vai primeiro, os outros ficam de recuo):
  1. **SetParent no frame** da coluna (a técnica da v0.2.2, agora com tipos ctypes correctos — `HWND` como `c_void_p`,
     `SetWindowLongPtrW` — com `use_last_error` para ler o **erro real do Windows**, e com os estilos certos: tira
     `WS_POPUP/WS_CAPTION/WS_THICKFRAME`, põe `WS_CHILD|WS_VISIBLE|WS_CLIPSIBLINGS` **antes** do `SetParent`).
  2. **SetParent na janela principal** (`GetAncestor(GA_ROOT)`) com as coordenadas da coluna, para o caso de o frame do Tk
     não aceitar filhos de outro processo.
  3. **Sobreposição seguida**: a janela do scrcpy fica **sem moldura, sem botão na barra de tarefas**, com o APKit como
     *dono* (`GWLP_HWNDPARENT`), posicionada **exactamente** sobre a coluna (30 vezes por segundo e a cada `<Configure>`), e
     segue mover/redimensionar/minimizar/focar; esconde-se atrás de diálogos e quando outra página está aberta. Parece
     incorporada e não cobre outras apps.
  4. **Captura de imagens** (`adb exec-out screencap`, poucas imagens por segundo) desenhada num canvas da própria coluna,
     com cliques/deslizes enviados por `adb input` — último recurso, mas **o ecrã aparece sempre dentro da coluna**.
- Cada método é **verificado durante ~1 s** e vigiado depois (se o SDL repõe o estilo da janela, passa-se ao seguinte).
- O aviso «não consegui incorporar» só aparece se **os 4 métodos falharem**; e diz porquê.
- **Diagnóstico**: o ZIP inclui `incorporacao.txt` com o método usado, as tentativas e os **códigos de erro do Windows**
  (`GetLastError` + texto), o estado da janela (estilos, pai, dono, DPI) e a razão de cada recuo. Definições → Ecrã tem a
  nova opção **Método de incorporação** (Automático / SetParent / SetParent na janela principal / Sobreposição / Captura).
- Testes: Linux (cadeia completa com um Win32 simulado: ordem, método forçado, SDL a desfazer o estilo, tudo recusado →
  captura) e **Windows no CI com a janela SDL3 real** da `SDL3.dll` do scrcpy 5.0.1, para cada método e para o caso em que a
  janela repõe o estilo (cai para a sobreposição, posicionada ao pixel e a seguir o APKit).

### 2. Coluna do ecrã bem aproveitada
- **Telemóvel a ocupar a altura da coluna** (proporção mantida, centrado), com os controlos logo por baixo. O cartão de estado
  grande saiu: o estado vive no próprio telemóvel.
- **Estado vazio útil** quando fechado: ícone, título, explicação, botão grande **«Abrir ecrã»** (ou «Tentar de novo» +
  Diagnóstico se falhou) e 3 dicas. Abre sozinho quando o telemóvel liga (Definições; ligado por omissão).
- Botão **«Fechar ecrã»** no cabeçalho enquanto está aberto. Redimensionar a janela recalcula o ecrã uma só vez por ciclo.

### 3. Arranque rápido e ecrã inicial centrado
- O ecrã inicial **abre no centro do monitor onde está o rato** (Win32 `MonitorFromPoint`, ppp desse monitor, posição verificada
  e corrigida com `SetWindowPos`) e escala com o ecrã.
- Fica visível **só o mínimo (1 s)** e sai logo que a primeira página está pronta; as outras páginas constroem-se depois, **com a
  janela já aberta e só quando o utilizador está parado**. A animação continua durante a construção.
- Medido (Xvfb + adb falso, 3 corridas): ecrã inicial visível **4,06 s → 1,52 s**; arranque total
  **4,43 s → 1,85 s** (`tools/measure_startup.py`).

### 4. Botões de controlo, dicas e Ficheiros legíveis
- Botões do ecrã: **40 px de altura, ícones de 22 px**, 14 botões em 2 filas de 7 (novo: «Definições rápidas»).
- **Dicas (tooltips) a 14 px em negrito**, com folga, que aparecem mais depressa e mostram o atalho («Voltar (Ctrl+Shift+B)»).
- **Ficheiros:** letra de **15 px**, cabeçalho de 14 px, ícones de **26 px**, linhas de **44 px**; colunas e margens escalam com
  o Windows (125/150 %). A fila de envios mantém um estilo mais compacto (13 px).

### 5. «Exemplos» no Terminal e nas Macros
- **Terminal:** botão **Exemplos** ao lado de «Executar» com 21 comandos prontos e descrição (versão do Android, modelo, apps
  de terceiros, bateria, espaço livre, ficheiros em Transferências, Início/Voltar, abrir um link, captura de ecrã, últimas 50
  linhas do registo, resolução, modo avião, app aberta, parar/limpar uma app, IP do Wi-Fi…). Um clique mete o comando na linha.
- **Macros:** botão **Exemplos** no editor com `tap`, `swipe`, `wait`, `key`, `text`, `launch`, comentários e uma **macro
  completa**. Todos os exemplos passam no analisador de macros (teste).

### 6. Troca de tema instantânea e sem artefactos
- Antes, trocar de tema **reconstruía toda a interface** (2,4–5,1 s medidos; as Definições apareciam com blocos vazios).
  Agora as cores dos widgets são **objectos vivos** (`theme.Col`) alterados no mesmo sítio, os ícones são repintados a partir
  de máscaras, e só se redesenham os widgets visíveis (as outras páginas repintam-se quando se abrem). **Nada é reconstruído.**
- Medido nos 8 temas, página Definições (Xvfb): **mediana 140 ms** (máx. 155 ms) contra 3 508 ms (2,4–5,1 s)
  (`tools/measure_theme.py`). `tools/theme_check.py` compara pixel a pixel a interface recolorida com uma construída de raiz em
  cada tema: **0 píxeis de cor diferentes** em 35 capturas (5 páginas × 7 temas); só restam ~500 px (0,05 %) nos
  gráficos ao vivo da página Dispositivo, que são dados do telemóvel e não cores.

### Auditoria de funções (contra o adb falso; adb sempre em threads)
Ver o ecrã, instalar/desinstalar, abrir/parar, limpar dados/cache, Ficheiros (listar/enviar/receber), Terminal, Macros,
capturas, gravação, Erros/registos, Definições, Diagnóstico: cada uma é exercitada de ponta a ponta nos testes
(`tests/test_audit_*.py`, `tests/test_audit_v23.py`, `tests/test_ui_audit.py`), que também garantem que os callbacks da interface
não geram erros e que a chamada de uma acção devolve logo (o adb corre noutra thread).

### O que continua por confirmar no telemóvel/Windows real
- **Qual dos 4 métodos** o scrcpy 5.0.1 aceita no OPPO A40 com o Windows do Daniel (o CI Windows prova que cada método
  funciona com uma janela SDL3 real, não com o scrcpy a falar com o telemóvel). O `incorporacao.txt` do Diagnóstico diz.
- Cliques reais do rato dentro da janela incorporada, ecrã inteiro com re-incorporação, posição/escala do ecrã inicial em
  vários monitores, e tudo o que já constava na lista da v0.2.2 (`screenrecord` real, rede por app, macros por `getevent`, …).

## [0.2.2] - 2026-12-02

Resposta ao teste da v0.2.1 num OPPO A40 / Windows com scrcpy 5.0.1. O que já funcionava (abrir/espelhar, instalar, separador
Erros, refresh) fica como estava; esta versão trata do que faltava. **Nenhuma função foi removida ou escondida.**

### O ecrã agora vive dentro do APKit (por omissão)
- **«A tela deve estar embutida no app».** O modo **Incorporado** é o por omissão (e passa a ser o modo de quem actualiza das
  versões anteriores). O APKit abre o scrcpy com `--window-borderless`, encontra a janela SDL pelo pid/título (`EnumWindows`),
  põe-lhe `WS_CHILD` e tira `WS_CAPTION/WS_THICKFRAME` **antes** do `SetParent` (na v0.2.0 era feito depois, que é o que o Windows
  não aceita), verifica com `GetParent` e ajusta com `SetWindowPos`. Ajusta-se à coluna **mantendo a proporção** e centrada, segue
  mudanças de tamanho/DPI e a rotação, **volta a incorporar depois de reconectar o telemóvel**, fecha com a app (Job Object: sem
  processos órfãos) e o rato/teclado funcionam dentro da coluna (clique direito = menu ou «voltar», conforme as Definições).
- Cada passo fica em `%APPDATA%\APKit\logs\apkit.log` (janelas encontradas, estilos antes/depois, `GetParent`, DPI, erro do
  Win32). O limite de espera passou de 5 s para 25 s (a primeira ligação pede autorização no telemóvel).
- **«Janela separada»** continua como opção em Definições e como **recuo automático com aviso visível** e o motivo, se a
  incorporação falhar. Todos os textos que diziam «abre numa janela própria» foram actualizados.
- Teste de geometria (caixa com proporção) e **teste no Windows do CI com uma janela SDL3 real** (a `SDL3.dll` do scrcpy 5.0.1):
  incorpora, redimensiona, detecta rotação, entrega cliques e fecha.

### Harmonia visual
- Grelha única: espaçamento 8 px, alturas de botão 24/30/36/40, margens 20 px e ícones 18 px em **todos** os separadores; um
  cabeçalho de página partilhado (título + subtítulo + acções) que **quebra para baixo em vez de sobrepor**.
- **Ficheiros:** o botão «Enviar para o telemóvel» já não se sobrepõe ao subtítulo em janelas estreitas.
- Coluna do telemóvel: cartão de estado compacto, telemóvel centrado, 12 botões numa grelha de 6 colunas iguais e alinhada com o
  cartão, «Abrir pasta» alinhado à esquerda.
- Linhas de controlos (interruptores, campos, botões) centradas na vertical e com folgas iguais.
- O verificador de geometria passou a medir **alinhamento, folgas iguais, margens da página e sobreposições em linhas que quebram**
  (o antigo não via estas últimas, por isso é que a sobreposição de Ficheiros lhe escapava). Verificado em 1024/1366/1920 com
  100/125/150 % nos temas escuro e claro.
- Corrigido: o menu «Locais» dos Ficheiros mostrava os nomes internos (`places.root`…) em vez de «Armazenamento», «Transferências»…

### Sinal de que algo está a acontecer
- **Instalar/desinstalar/abrir/parar/limpar dados:** o botão mostra «⠋ A instalar…», o cartão mostra um emblema com tempo,
  a barra de baixo mostra a actividade (com o nome do APK) e no fim fica uma linha **«✓ Instalado com sucesso: …»** ou
  **«✗ Falhou a instalação de …: motivo»**, além do aviso; o emblema (instalada / igual ao APK / actualização) actualiza logo.
  Instalar vários APKs mostra «A instalar 2/5: nome.apk».

### Acerca compacto
- Diálogo pequeno e de tamanho fixo (460 px), com os avisos de licenças atrás de botões; os diálogos já não ficam 25–50 % maiores
  em 125/150 % (a altura física era multiplicada outra vez pela escala).

### Transições entre separadores
- As páginas são construídas **uma só vez** (durante o ecrã de arranque) e ficam em cache; nada de `adb` na thread da interface.
  Medido sob Xvfb: primeira visita do Dispositivo 1016 → 102 ms, Definições 1037 → 127 ms, Erros 300 → 96 ms, Ficheiros 215 → 67 ms;
  visitas seguintes 33–53 ms (iguais).

### Largar ficheiros e envio rápido
- **Largar APKs** na lista (vários, pastas, caminhos com acentos e espaços): a zona fica **realçada** ao passar com o rato e a
  instalação mostra o mesmo sinal de progresso/resultado.
- **Largar ficheiros e pastas** na página Ficheiros **ou na coluna do telemóvel**: envio **recursivo**, por uma fila em segundo
  plano (a interface nunca bloqueia) com progresso por ficheiro e total, velocidade, tempo restante, **Cancelar** (apaga o
  ficheiro a meio), resultado ✓/✗ **por ficheiro** com o motivo (sem espaço, sem permissão, telemóvel desligado…) e a lista
  actualiza no fim. Se o ficheiro já existe: **Substituir / Manter os dois / Ignorar / Cancelar**.
- Faixa «Destino»: pasta actual, Transferências, DCIM, Documentos, Imagens, Vídeos; botões «Ficheiros…» (selecção múltipla) e «Pasta…».
- Sem reinícios do `adb`: 1 chamada para criar as pastas, 1 `adb push` por ficheiro (pastas com mais de 400 ficheiros vão num
  único `adb push`) e, em ficheiros grandes, 1 leitura leve do tamanho por segundo. Com o `adb` simulado, 300 MB: 0,34 s directo vs 0,25 s pela fila.

### Separador Erros sem ruído
- Por omissão **esconde o ruído do sistema** (SatelliteAppTracker, AppCache, HealthPackageChangesMonitor, NotificationPrefHelper,
  MidiService, OplusAppQuickStart, GmscoreIpa, WorkSourceUtil, Icing, Finsky, OplusQConfigSetting, HCPackageInfoUtils, PackageUtils,
  PackageManagerServiceUtilsExtImpl, OplusDexoptUtils, QosSceneRecognizer, OplusThermalStats, SchedAssist, ashmem,
  OplusPredictiveBackController, OplusBracketLog, IJankManager, UAH_CLIENT, runtime_flags e `NameNotFoundException`). Mostra só as
  linhas do pid/pacote da app escolhida e crashes verdadeiros. Interruptor **«Mostrar ruído do sistema»**, contagem de linhas
  escondidas, contadores do que está a ver e **Exportar** que leva tudo.

### O que NÃO foi testado num telemóvel/Windows real (pelo programador)
- A incorporação do scrcpy no portátil do Daniel (a prova é o teste do CI com uma janela SDL3 real, não o OPPO A40): foco do
  teclado, rato, rotação, 125/150 % reais, vários monitores e voltar a incorporar depois de desligar o cabo.
- Atalhos do scrcpy com a tecla Windows (`--shortcut-mod=lsuper`) e o ecrã inteiro (Alt+F está desligado no modo incorporado).
- Envio de ficheiros grandes (velocidade real do cabo), progresso por leitura do tamanho no Android 16 e destinos protegidos.
- Largar ficheiros do Explorador do Windows com nomes acentuados (testado com o formato do tkdnd, não com o Explorador).
- CPU/RAM no Windows (a pré-construção das páginas foi medida só em Linux/Xvfb).
- Capturas de ecrã e diagnósticos que o Daniel anexou ao pedido: **não consegui ler esses anexos**; a análise baseou-se na descrição.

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
