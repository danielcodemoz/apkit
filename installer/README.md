# APKit para Windows x64

Após validar o ZIP portátil da mesma versão, execute `./build.ps1 -Archive caminho\APKit-windows-x64.zip` no Windows com .NET Framework 4.8. O assistente 0.2.8 inclui o pacote e confirma o SHA-256 na instalação e na remoção. Não requer rede. A capa é desenhada no próprio painel à resolução do ecrã.

`./test.ps1` valida a extracção, integridade, protecção contra sobreposição e a preservação dos ficheiros alterados numa pasta de teste, sem escrever no registo do Windows. O assistente exige uma pasta nova. Para experimentar sem remover uma instalação anterior, use o ZIP portátil noutra pasta.
