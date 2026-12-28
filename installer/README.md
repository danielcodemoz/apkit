# APKit para Windows x64

Execute `./build.ps1` com PowerShell no Windows com .NET Framework 4.8. O EXE resultante é um instalador por utilizador. Publique-o em /downloads/APKit-0.2.6-Setup-x64.exe apenas após validar a instalação numa máquina de teste. O assistente procura APKit-windows-x64.zip ao lado do EXE e, se não existir, obtém o ZIP oficial via HTTPS. Só aceita o SHA-256 da versão 0.2.6.

`./test.ps1` testa o motor com um ZIP sintético numa pasta temporária de teste. Não altera o registo do Windows. O ZIP serve para comparar os ficheiros durante a remoção. A desinstalação conserva os dados do utilizador, os ficheiros alterados e o próprio desinstalador. Uma versão futura exige actualizar a versão, o URL e o resumo SHA-256 em conjunto.