# APKit para Windows x64

Após validar o ZIP portátil da mesma versão, execute `./build.ps1 -Archive caminho\APKit-windows-x64.zip` no Windows com .NET Framework 4.8. O assistente 0.2.10 inclui o pacote e confirma o SHA-256 na instalação e na remoção. Não requer rede. A capa é desenhada no próprio painel à resolução do ecrã.

`./test.ps1` valida a extracção, integridade, protecção contra sobreposição e a preservação dos ficheiros alterados numa pasta de teste, sem escrever no registo do Windows. Uma instalação nova usa uma pasta nova. Para actualizar uma instalação registada (0.2.6 ou posterior), feche o APKit e execute o novo instalador. O instalador prepara o pacote completo na mesma unidade, troca as pastas, mantém o caminho e os atalhos e guarda a versão anterior numa pasta .previous-… . Se falhar o registo da versão, repõe a pasta original. Configurações, relatórios e APKs no perfil ficam intactos. Uma cópia portátil não registada fica separada da versão instalada.
