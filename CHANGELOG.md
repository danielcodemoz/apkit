# Changelog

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
