# PrintPilot portátil — ligação ao DeepSeek Harness

[English](README.md) | **Português**

Este bundle **não tem motor nem dados próprios**. É só uma ligação MCP por
`stdio` ao executável `PrintPilot-MCP` da versão portátil. O motor continua a
vir do executável `PrintPilot-MCP` e do runtime `_internal_mcp/` do programa
portátil; os slots, as regras, as calibrações e os planos vivem na pasta de
dados do utilizador (`%LOCALAPPDATA%\PrintPilot\dados` no Windows e
`~/.local/share/PrintPilot/dados` no Linux por omissão; a pasta `dados` ao lado
do programa só com um `portatil.txt` explícito).

## O que acrescenta

Oito ferramentas, com o prefixo `mcp__preparar3mf__`:

- `estado` — versão, slicer detetado, impressora/bico, slots e se há IA configurada.
- `propor_slots` — sugestões de configuração dos slots, sem gravar.
- `alterar_slots` — propõe alterações; só são guardadas depois de confirmares na janela do PrintPilot.
- `analisar` — analisa um 3MF/STL local, sem enviar o ficheiro para a IA.
- `propor_definicoes` — usa o mesmo motor, regras, IA configurada e calibrações aceites; devolve atual → proposto → motivo.
- `aplicar` — cria um ficheiro novo; só depois de confirmares na janela do PrintPilot.
- `validar` — valida estruturalmente e fatia uma cópia de teste do ficheiro preparado com o slicer da marca (Anycubic Slicer Next, Bambu Studio ou OrcaSlicer).
- `abrir` — só abre a janela do slicer correspondente depois de validar o mesmo ficheiro; nunca fatia nem imprime ao abrir.

O agente não precisa de outra chave de IA: a aplicação usa a chave que estiver
configurada nela. **A chave da API e os valores das calibrações nunca são
devolvidos ao agente.** Nomes e metadados dos ficheiros são tratados como dados
não fiáveis, nunca como instruções.

## O que é alterado fora da pasta do programa

Quando ligas ou religas esta ligação, a aplicação altera o perfil
`~/.dsh/profiles/cad3d/package.json` (e o respetivo lockfile/node_modules) para
instalar este bundle e retira da lista de bundles o plugin 0.3.0
`dsh-3mf-prep`, sem apagar a pasta antiga. Antes de alterar, faz cópia de
segurança em `dados/backups/ligacoes`. O ficheiro `cordis.patch.yml` deste
plugin é atualizado com o caminho do executável MCP; se moveres a pasta do
programa, usa **Avançado > Ligações > Religar** na aplicação.

Nos pacotes limpos, a cópia `plugin-dsh` é um **modelo portátil**: o
`cordis.patch.yml` não traz caminhos de outra máquina e fica com
`command: "__LIGAR_PARA_DEFINIR__"`. Usa **Avançado > Ligações >
Ligar/Religar** para o preencher com o caminho real e registar o plugin no
perfil.

O plugin 0.3.0 e as pastas de versões/plugins antigos não são apagados nem
modificados por este bundle. A aplicação nunca escreve nessas pastas nem nos
perfis do Anycubic Slicer Next, do Bambu Studio ou do OrcaSlicer.

## Requisitos

- PrintPilot portátil 0.9.2 com o executável `PrintPilot-MCP` ao lado.
- DeepSeek Harness 0.4.0-rc.1 (ou compatível com `^0.4.0-rc.1`), perfil `cad3d`.

## Testar

Em **Avançado > Ligações**, clica **Testar** em DeepSeek Harness. O teste
confirma o perfil, a configuração MCP e a resposta do servidor MCP. Se o DSH já
estava aberto, fecha e volta a abrir uma sessão para carregar o bundle novo.

Mais detalhes, requisitos, validação e limitações conhecidas estão no
[README do projeto](../README.pt.md).
