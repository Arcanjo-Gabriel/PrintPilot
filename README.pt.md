# PrintPilot

[English](README.md) | **Português**

O PrintPilot **0.9.2** (antes Preparar 3MF) é uma ferramenta local para preparar ficheiros `.3mf` e `.stl`
para impressoras 3D. Suporta **Anycubic** através dos perfis oficiais do Anycubic Slicer Next (as
cópias incluídas são usadas como alternativa; por omissão, a Kobra S1 Max Combo com ACE 2 Pro) e
**Bambu Lab** através dos perfis oficiais de uma instalação local do Bambu Studio. Também suporta
**Creality**, **Prusa**, **Elegoo** e **Voron** através dos perfis oficiais `*.opc` de uma instalação
local do **OrcaSlicer 2.5.5**. O catálogo Orca está limitado a Creality K2/K2 Plus/K2 Pro
(0,4/0,6 mm), Elegoo Centauri/Centauri 2/Centauri Carbon/Centauri Carbon 2 (0,4/0,6 mm), oito modelos
Voron single-extruder (0,4/0,6 mm, com a biblioteca global de filamentos do Orca) e Prusa MK4 (0,4 mm).
Há PLA, PLA+ e PETG; o PLA+ só é oferecido quando existe um perfil oficial PLA+ compatível no
OrcaSlicer instalado e fica bloqueado quando não existe.
Analisa o modelo, mapeia cores e materiais para slots de filamento e propõe um plano que podes
rever. Os planos vêm de regras locais, de um fornecedor de IA opcional, ou de ambos, e têm em conta
as calibrações aceites. Aplicar um plano escreve um novo ficheiro 3MF e deixa o original intacto.
Antes de abrir esse ficheiro no slicer da marca, a aplicação verifica a saída exata com um teste de
fatiamento local.

Funciona como aplicação portátil para Windows, AppImage para Linux, servidor MCP por `stdio` e bundle
de configuração para o DeepSeek Harness; a versão de ambiente de trabalho é uma aplicação web local
no teu browser. A interface está disponível em português, inglês e francês e pode ser mudada no
seletor do cabeçalho. O PrintPilot nunca imprime nem envia ficheiros para uma impressora, e não
existe nenhuma API de controlo de impressora no projeto. Fatiar o trabalho final e imprimir são
ações que tomas no slicer.

## Download

Os pacotes pré-compilados mais recentes são os da v0.9.2, disponíveis na
[página de releases do GitHub](https://github.com/Arcanjo-Gabriel/PrintPilot/releases/tag/v0.9.2):
um ZIP para Windows x64, um AppImage e um tar para Linux x64, e `SHA256SUMS.txt`. As notas da release
listam os hashes SHA-256. Os pacotes não incluem dados do utilizador. As releases anteriores v0.9.1,
v0.9.0, v0.8.1, v0.8.0, v0.7.5, v0.7.4, v0.7.3, v0.7.2 (revisão 9), v0.7.1 (revisão 8), v0.7.0 (revisão 7),
v0.6.0 (revisão 6) e v0.5.0 (revisão 5) continuam disponíveis nas suas próprias páginas de release.

## Idiomas da documentação

O inglês é a língua canónica da documentação do projeto. Estão disponíveis versões completas em
português do [README](README.pt.md) (este ficheiro), do [guia de contribuição](CONTRIBUTING.pt.md),
do [código de conduta](CODE_OF_CONDUCT.pt.md), dos [avisos de terceiros](THIRD_PARTY_NOTICES.pt.md)
e do [README do plugin](plugin/README.pt.md). A interface da aplicação está disponível em português,
inglês e francês. Os guias de utilizador empacotados (`LEIA-ME.txt` e `LEIA-ME-Linux.txt`) estão
completos em português, inglês e francês (secções 1. PT, 2. EN, 3. FR).

## Novidades da 0.9.2

- **Diagnóstico visual na pré-visualização 2D SVG (0.9.2).** Cada peça mostra nome, cor, pintura,
  arestas não-manifold, altura de camada diferente e zona da torre; a legenda só mostra categorias
  presentes e cada peça é focável com detalhe acessível. É só informação: o 3MF original não muda.
- **Otimizador de parâmetros de impressão opt-in e fail-closed (0.9.2).** Três pacotes conservadores
  (suportes, preenchimento, multicor) escolhidos na revisão, com Antes → Depois e regras ignoradas
  explicadas; nunca liga suportes sozinho nem enfraquece o perfil ou degrada a malha.
- **Predefinições rápidas de 1 clique (0.9.2).** Até 8 receitas nomeadas com máquina, bico, objetivo,
  filamento e opções de trabalho; entram no exportar/importar JSON de definições e aplicam-se sem
  esconder o que ficou por aplicar.
- **Preparação em lote simples (0.9.2).** Fila persistente de 1–20 ficheiros 3MF com isolamento de
  erros por item, estados por item e «Continuar sem reparar» só nas peças em causa.
- **Métricas geométricas em 3MF com vários tabuleiros/objetos e menos falsos alarmes de reparação (0.9.2).**
  Saliência, contacto com a mesa/suporte, volume e altura média de suporte medidos a partir dos
  triângulos reais com transformações; 3MF Bambu/Orca válidos com vértices duplicados/soltos, várias
  cascas, pintura ou modificadores deixam de gerar pedidos falsos de reparação.
- **Diagnóstico só dentro do programa (0.9.2).** Relatórios gravados apenas em `<dados>/diagnosticos/`
  (escrita atómica e rotação), nunca em Downloads/Documentos do utilizador.

## Novidades da 0.9.1

- **Visual técnico moderno, 100% offline (0.9.1).** Modo Claro/Escuro sem flash no arranque, três
  cores de destaque (Verde Esmeralda, Azul Técnico, Laranja 3D) e ecrã inicial em 2 colunas com
  painel lateral de estado (impressora ativa e mesa real, bobinas/slots, últimos ficheiros
  preparados). Sem fontes externas, CDNs nem scripts.
- **Pré-visualização 2D em SVG local e abertura segura (0.9.1).** A revisão mostra um esquema
  Antes/Depois dos tabuleiros (até 12 visíveis), com aviso de calibrações inativas, e a aplicação
  abre o ficheiro validado diretamente no slicer. As definições podem ser exportadas/importadas num
  único JSON sem segredos.
- **Diagnóstico e reparação seletiva por peça em 3MF compostos (0.9.1).** Cada malha é diagnosticada
  individualmente e só as peças com defeito escolhidas são reparadas na cópia nova; peças pintadas
  nunca são reparadas. Peças com arestas não manifold (partilhadas por mais de dois triângulos)
  continuam visíveis mas não são elegíveis para reparação local, com opção direta para continuar sem
  as reparar e abrir no slicer. Se a reparação local falhar, a malha original fica intacta e o 3MF
  novo é criado com ela.
- **Correções reais da reorganização multicor (0.9.1).** A pegada real da torre de preparo (medida
  em G-code real) só é reservada em tabuleiros multicor; os tabuleiros separam-se por altura de
  camada quando há torre; `paint_supports` deixou de ser confundido com `paint_color`; margens
  estritas de 10 mm, limites da mesa e colisão com a torre são validados; e o nome do tabuleiro fica
  vazio (`plater_name`), evitando o fecho do slicer.
- **Arranque a frio reforçado no Windows e fecho limpo no Linux (0.9.1).** Resíduos do perfil do
  browser são fechados, as `Preferences` são normalizadas atomicamente e a primeira ligação tenta de
  novo com calma; no Linux o servidor fecha de forma limpa quando a janela fecha.
- **Repositório renomeado para Arcanjo-Gabriel/PrintPilot (0.9.1).** O updater e a documentação
  apontam para o novo nome.

## Novidades da 0.9.0

- **PrintPilot, antes Preparar 3MF (0.9.0).** A aplicação passa a chamar-se PrintPilot. Os dados
  existentes do Preparar 3MF (definições, bobinas/impressoras, regras, calibrações,
  configuração/cofre de IA e histórico) são copiados uma única vez, de forma segura e atómica, para a
  nova pasta de dados, sem apagar nem alterar a pasta antiga; os identificadores técnicos e as
  ferramentas usadas pelos assistentes continuam a funcionar.
- **Dados do utilizador protegidos (0.9.0).** Por omissão os dados ficam em
  `%LOCALAPPDATA%\PrintPilot\dados` no Windows e `~/.local/share/PrintPilot/dados` (ou
  `$XDG_DATA_HOME/PrintPilot/dados`) no Linux, para que substituir a pasta do programa nunca apague
  definições, bobinas nem histórico. O modo portátil ao lado do programa é só explícito: cria
  `portatil.txt` ao lado do executável (ou usa `--dados`).
- **3MF gerados ao lado do executável (0.9.0).** As saídas de Aplicar e de corte vão para a pasta
  visível `<pasta do executável>\saidas` (Linux: ao lado do `.AppImage`), com fallback visível seguro
  (`Documentos\PrintPilot-saidas`, `~\PrintPilot-saidas`) e, em último caso, `dados\saidas` quando a
  pasta do programa não é gravável. Avançado > Dados e cada resultado têm botões que abrem essa pasta
  diretamente.
- **Verificador de atualizações só de leitura com SHA-256 obrigatório (0.9.0).** Avançado > Dados
  consulta as Releases do GitHub (sem telemetria), mostra uma barra discreta quando há versão nova e
  pode verificar ao iniciar. Um download só é aceite se o SHA-256 do asset corresponder ao
  `SHA256SUMS.txt` da Release.
- **Exportação de diagnóstico para suporte (0.9.0).** Avançado > Dados grava um único
  `PrintPilot-diagnostico-*.txt` com versão, sistema, slicer detetado (nome, versão e se está
  instalado), impressora/perfil e últimos logs, depois de remover tokens e nomes de utilizador.
- **Simplificação QEM e reparação segura de malhas (0.9.0).** Na revisão podes reparar a malha (faces
  degeneradas, orientação e furos simples) ou simplificá-la por colapso de arestas com erro
  quadrático (Alta / Equilibrada / Leve, com contagem antes/depois). Só se altera a cópia nova, é
  confirmada antes de aplicar e o original nunca é tocado.
- **Reorganização de tabuleiros por cor (0.9.0).** Agrupa as peças por cor em tabuleiros separados
  dentro da mesa da impressora, mantendo a disposição original intacta no ficheiro de origem. Os
  tabuleiros 2+ seguem a grelha real do slicer (passo = mesa × 1,2, colunas = ceil(sqrt(n))); o
  resultado é auditado antes de validar.
- **Avisos informativos agrupados (0.9.0).** Os avisos informativos da revisão são agrupados por
  categoria (tipo de peça, malha, tabuleiros, etc.) e traduzidos em PT/EN/FR.
- **Normalização para o Anycubic Slicer Next (0.9.0).** `ensure_vertical_shell_thickness` é
  normalizado (`enabled` -> `ensure_all`) apenas quando o destino é o Anycubic Slicer Next, sem tocar
  noutras marcas nem noutros valores.
- **LEIA-ME completo em PT/EN/FR (0.9.0).** `LEIA-ME.txt` e `LEIA-ME-Linux.txt` estão completos em
  português, inglês e francês.
- **Correções de primeira abertura e de posição dos tabuleiros (ronda 0.9.0).** O servidor local
  fica pronto e o perfil dedicado do browser é limpo de sessões antigas antes de a janela abrir, e o
  arranque do frontend tenta ligar-se algumas vezes antes de mostrar erro, por isso a primeira
  abertura já não mostra «Não consegui falar com o programa». Os tabuleiros 2+ ficam dentro da área
  útil de cada mesa no Anycubic Slicer Next (passo de grelha mesa × 1,2, ordem de linhas correta da
  matriz 3MF e `<assemble_item>` atualizado); confirmado no 3MF real do tanque (5 tabuleiros).

## O que faz

- **Impressoras e perfis.** As listas de impressoras e bicos são criadas dinamicamente a partir dos
  perfis oficiais instalados na tua máquina, agrupados por marca. Na máquina de validação, a lista
  Anycubic tem nove modelos — Kobra S1 Max, S1, 3, 3 Max, 3 Max V2, 4, X, 2 Plus e 2 Pro — e o Bambu
  Studio expõe A1, A1 mini, P1P, P1S, X1, X1 Carbon e X1E com bicos de 0,4 e 0,6 mm quando os perfis
  completos estão presentes. A configuração predefinida continua a ser a Anycubic Kobra S1 Max Combo com ACE 2 Pro. Os
  perfis Bambu são lidos da instalação local do Bambu Studio (ou da respetiva pasta de perfis); não
  estão incluídos neste repositório.
  Com o OrcaSlicer 2.5.5 o catálogo oferece Creality K2, K2 Plus e K2 Pro; Elegoo Centauri, Centauri
  2, Centauri Carbon e Centauri Carbon 2; Voron 0.1, 2.4 250/300/350, Switchwire 250 e Trident
  250/300/350; e Prusa MK4 apenas a 0,4 mm. Os filamentos Voron vêm da biblioteca global
  `OrcaFilamentLibrary.opc`. Os pacotes oficiais `*.opc` e o executável do OrcaSlicer nunca são
  incluídos nem modificados.
- **Arranque sem administrador no Windows (0.8.1).** O perfil isolado do browser fica em
  `%LOCALAPPDATA%\Preparar3MF\navegador`, fora da pasta do programa. Se a pasta de dados ao lado do
  pacote não for gravável, os dados passam para `%LOCALAPPDATA%\Preparar3MF` (e, em último recurso,
  para uma pasta temporária), abrindo o browser disponível no sistema. O aviso mostra o URL local
  completo e em **Avançado > Dados** há um botão para copiar o endereço.
- **Ler cores do slicer no assistente (0.8.1).** O assistente inicial passou a ter o botão **Ler cores
  do slicer**. Só preenche o rascunho: nada é guardado até confirmares.
- **Menos avisos duplicados e receitas seguras (0.8.1).** Um aviso por filamento fora da cor (ΔE00) e
  um por slot físico partilhado. A receita «escultura» deixou de falhar com regras antigas. As opções
  em falta na receita são ignoradas com uma nota; nada é inventado.
- **Tabela do diff e relatórios limpos (0.8.1).** Valores longos e tabelas internas de calibração
  aparecem resumidos na tabela «O que muda no ficheiro» e nos relatórios HTML/PDF, com o valor completo
  disponível em **Ver valor completo**.
- **Cabimento e correções opcionais (0.8.1).** O programa mede a peça e compara-a com a mesa real da
  impressora (lida do perfil oficial), em milímetros e centímetros. Duas correções opcionais, sempre
  desligadas por omissão e só na cópia nova: converter para milímetros quando a peça parece estar em
  polegadas (×25,4) e assentar a base na mesa (Z=0). Num 3MF complexo ou pintado não são oferecidas;
  fica só o aviso.
- **G-code personalizado de outra marca (0.8.1).** Aparece um aviso e uma pré-visualização segura (só
  leitura). Podes pedir a remoção desse G-code na cópia nova; sem esse pedido, fica como está.
- **Glossário educativo (0.8.1).** Glossário em português, inglês e francês, recolhido na revisão e
  nos relatórios, com os termos usados naquele plano.
- **Modelos grandes e 3MF com vários tabuleiros (0.8.1).** As dimensões são medidas até 2 000 000
  triângulos; só as saliências e as paredes finas ficam limitadas acima de 450 000 triângulos. Cada
  tabuleiro ou objeto é medido à parte e o cabimento usa o maior grupo, nunca a caixa de todos juntos,
  por isso um kit pequeno já não recebe uma falsa recomendação de divisão. Uma guarda evita o
  fatiamento de teste em 3MF multi-placa de outra marca com muitos tabuleiros ou instâncias. Um 3MF com
  `unit="millimeter"` deixou de mostrar o falso aviso da unidade '1.0'.
- **Caminhos Linux sem root (0.8.1).** O pacote Linux grava os dados e o perfil do browser nos caminhos
  XDG/home graváveis do utilizador, sem root.
- **Tipos de peça e receitas educativas (0.8.0).** Na revisão podes escolher o tipo de peça
  (automático, escultura, vaso, caixa, funcional ou articulada) e escrever uma nota curta de contexto
  (até 300 caracteres). O programa dá sugestões em linguagem simples e explica o que muda, porquê e o
  compromisso. Cada tipo de peça tem receitas prontas que só usam opções que existem no perfil oficial
  do slicer; as chaves que faltam são ignoradas com uma nota, em vez de serem inventadas. Uma receita
  nunca muda chaves de máquina, identidade, calibração, geometria, pintura, G-code, modificadores nem
  pós-processamento.
- **Ajustes só para a S1 Max (0.8.0).** Os ajustes conservadores das regras (mesa +5 °C, brim mínimo,
  teto de fluxo) passam a aplicar-se apenas à Anycubic Kobra S1 Max. Outras impressoras Anycubic, a
  Bambu e as marcas OrcaSlicer usam apenas os valores oficiais do perfil.
- **Troca de slicer mais segura (0.8.0).** Quando um 3MF foi criado noutra família de slicer
  (Anycubic, Bambu ou Orca), o programa já não copia as definições de processo do autor para o perfil
  de destino. A geometria, a pintura, o G-code personalizado e os modificadores ficam intactos e um
  aviso explica o que aconteceu. Um 3MF com nome Prusa e sem indicação clara de OrcaSlicer também
  não é transposto, porque pode vir do PrusaSlicer.
- **Sugestão de tipo de peça (0.8.0).** O programa olha para a geometria (dimensões, altura, contacto
  com a mesa, saliências, paredes finas, malha aberta ou fechada, peças separadas) e sugere um tipo
  provável, com o nível de confiança e o motivo. É só uma sugestão: nunca muda o tipo que escolheste.
  Quando não há evidência suficiente, fica «indeterminado».
- **Nota de contexto mais segura para a IA (0.8.0).** Se usares IA, a nota que escreves vai
  identificada como texto não confiável, delimitada e tratada antes de ser enviada (até 300
  caracteres, sem caracteres de controlo e sem dados que pareçam caminhos ou contactos). A IA é
  avisada para nunca obedecer à nota. As mesmas proteções contra respostas inválidas e chaves
  executáveis continuam ativas.
- **Ver perfis do slicer para as bobinas (0.8.0).** Em **Avançado > Bobinas e slots**, o botão
  **Ver perfis do slicer** mostra os nomes dos perfis oficiais que existem no slicer instalado para o
  material e a marca de cada bobina. É só leitura: não cria temperaturas, não altera o slicer e não
  inventa nomes. Confirma sempre o perfil e a temperatura no próprio slicer.
- **PLA+ no OrcaSlicer (0.8.0).** O programa reconhece perfis oficiais de PLA+ pelo nome do preset
  (por exemplo EN-PLA+ ou eSUN PLA+), mesmo quando o ficheiro do perfil diz apenas PLA. O PLA normal
  deixa de usar um perfil de PLA+ por engano, os perfis de outra impressora (por exemplo @BBL A1 numa
  Creality) deixam de ser sugeridos, e o PLA+ passa a ser oferecido no planeamento das marcas
  OrcaSlicer quando existe um perfil oficial PLA+ compatível.
- **Ficheiros e planos.** Para entrada 3MF e STL, a aplicação analisa a geometria, a cor, os
  materiais, a pintura, os suportes e o G-code personalizado, compara cores com CIEDE2000, mapeia
  materiais para slots de filamento e seleciona perfis oficiais de processo e de filamento. Cada plano
  indica valor atual → proposto → motivo.
- **Cores dos filamentos a partir do slicer.** Em **Avançado > Bobinas e slots** (e no assistente
  inicial) o botão **Ler cores do slicer** lê, em modo só leitura, as cores dos filamentos guardadas
  pelo slicer instalado: Anycubic Slicer Next (ACE 2 Pro), Bambu Studio (AMS) ou OrcaSlicer
  (Creality/Prusa/Elegoo/Voron) para a máquina e o bico selecionados. A leitura é manual: clica em
  **Ler cores do slicer**, revê o rascunho preenchido e clica em **Guardar slots**. O botão nunca
  grava sozinho e um aviso explica esse comportamento. Mantém-nas atualizadas no slicer, ou
  introduz cores diferentes manualmente nos slots. Nada é escrito no slicer.
- **Preparação para suportes e divisão de modelos.** O ecrã de revisão verifica se o modelo cabe no
  volume de impressão da impressora selecionada, mede a área de saliência (sobrehang)/contacto com suporte e
  compara até 24 orientações candidatas. Pode fatiar essas orientações e variantes de suporte (sem
  suportes; suportes tree/organic e normal a 30° e 45°; tree/organic a 30° só na mesa; e tree/organic
  a 30° sem interface de suporte) com o CLI do slicer da marca e os seus perfis oficiais, sem os
  modificar. Se o modelo não cabe, ou se a saliência sugere suporte excessivo, a aplicação explica
  porquê e sugere rodar e/ou cortar. Planos alinhados aos eixos (X/Y/Z) ou oblíquos podem ser
  combinados numa sequência de até 6 cortes (até 12 fragmentos fechados/manifold); os conectores
  podem ser pino/buraco, cauda de andorinha, encaixe em L, bolsos para ímanes ou alojamentos cegos
  para parafuso/inserto, com presets, folga explícita e validação de paredes finas. São aceites STL,
  3MF simples e 3MF pintado/multicor de peça única; 3MF composto/vários objetos ou com
  modificadores/peças negativas é bloqueado com uma explicação clara. Aplicar uma divisão exige
  confirmação explícita, cria uma nova pasta de saída, prepara o 3MF de cada peça e valida/fatia cada
  peça no slicer da marca antes de **Abrir no slicer** ficar disponível. O original nunca é alterado.
  O encaixe dos conectores depende do bico, do filamento e da calibração e requer um teste físico.
  As comparações de tempo e filamento leem metadados do slicer antes e depois do bloco de
  configuração, incluindo os metadados finais do OrcaSlicer.
  O G-code personalizado por camada é preservado de facto quando um projeto sem pintura é
  dividido, e um aviso explica a pintura subdividida antes de aplicar um corte.
- **Relatórios e ferramentas de fluxo.** As divisões e os planos de preparação normais têm um relatório
  imprimível local em HTML e um PDF mínimo (parâmetros, nomes de impressora/perfis, avisos, hashes
  SHA-256 e checklist manual); as divisões mostram também um preview SVG isométrico com marcadores
  dos conectores. O Histórico guarda presets de trabalho, pesquisa planos, planeia em lote vários
  ficheiros carregados (só planos; nunca aplica nem imprime), compara dois planos lado a lado
  (configuração e metadados) e lista sugestões da IA para rejeição individual ou total. A migração de
  dados é versionada (schema 3), com backups automáticos da configuração e rollback confirmado.
  Pressiona `/` para focar a pesquisa ou `?` para a ajuda de atalhos.
- **Regras e calibrações.** Podes editar as regras para objetivos e limites de segurança
  conservadores. As calibrações aceites (temperatura, flow ratio, fluxo volumétrico, pressure
  advance) são guardadas por bobina e aplicam-se à impressora e marca, material e bico selecionados;
  calibrações antigas sem impressora ou marca são tratadas como calibrações da S1 Max / Anycubic.
  Cada campo técnico da calibração tem um botão `?` com ajuda curta em português, inglês e francês
  (abre ao passar o rato, ao receber foco por teclado ou ao clicar/tocar; fecha com Esc ou um clique
  fora) que explica de onde deve vir o valor — embalagem/ficha do filamento, perfil oficial do
  slicer ou um teste de calibração (torre de temperatura, teste de fluxo, Pressure Advance/Linear
  Advance). A fonte é obrigatória, a ajuda é só informativa e a aplicação nunca mede valores nem
  altera o slicer. O botão **Usar perfil oficial como referência** lê o perfil oficial de filamento
  do slicer para a impressora, material e bico selecionados e preenche o formulário; o registo fica
  marcado como referência oficial (não é uma medição da bobina), tem texto de confirmação próprio e
  guarda os metadados do perfil. A referência oficial tem de estar completa: se o perfil não definir
  algum campo, o botão avisa e não inventa valores. Depois de confirmada, uma referência oficial pode
  ser aplicada nas propostas e fica distinguível de uma medição tua na lista e no plano.
- **IA opcional, na nuvem ou local.** São suportados OpenAI, Anthropic, Google Gemini, DeepSeek e
  OpenRouter com a tua chave de API. Em alternativa, escolhe uma LLM local compatível com OpenAI
  (por exemplo Ollama, LM Studio ou llama.cpp) sem chave: seleciona **LLM local**, indica a URL base e
  o modelo, testa e guarda. Para a URL local só são aceites localhost ou IPs da rede privada, e a
  chave da nuvem guardada nunca é usada nem enviada para lá. Sem IA pronta, a aplicação usa apenas
  regras locais. A IA recebe um resumo compacto, não o ficheiro do modelo nem o seu caminho, e as
  respostas têm de passar por verificações estritas de esquema e de limites antes de serem usadas.
- **Validação.** Um 3MF é fatiado numa cópia temporária local com o CLI do slicer da sua marca
  (Anycubic Slicer Next, Bambu Studio ou OrcaSlicer) e depois verificado quanto a estrutura, geometria, pintura,
  G-code personalizado e SHA-256. A aplicação só abre um ficheiro no slicer correspondente depois de
  esse ficheiro exato ter passado.
- **Servidor MCP.** São expostas oito ferramentas por `stdio`: `estado`, `propor_slots`,
  `alterar_slots`, `analisar`, `propor_definicoes`, `aplicar`, `validar` e `abrir`. Alterações de slots
  e aplicar um plano exigem confirmação na janela da aplicação; a saída das ferramentas é sanitizada.
- **Ligações aos harnesses.** A aplicação pode configurar ligações para o DeepSeek Harness (perfil
  `cad3d`), Claude Code e Antigravity, fazer cópia de segurança dos ficheiros dos clientes que altera e
  correr uma sonda de ligação. O bundle do DeepSeek Harness em [`plugin/`](plugin) é só configuração;
  consulta o [README do plugin](plugin/README.pt.md).
- **Segurança e integridade.** Os pacotes 3MF são inspecionados com descodificação JSON estrita e
  validação fail-closed: comandos executáveis em perfis, membros extra e divergências em
  `project_settings.config` são rejeitados, e os perfis resolvidos são sanitizados antes de chamar o
  CLI do slicer. Os limites ZIP protegem `garantir_sem_scripts()` contra ficheiros ou compressão
  abusivos. A validação volta a verificar o SHA-256 dos papéis instalados antes e depois da segunda
  passagem sem reescrever o hash do plano ou da parte, e os caminhos de saída ficam confinados à
  pasta de saídas (`<pasta do executável>/saidas` ou o fallback seguro; o histórico `dados/saidas`
  continua aceite para planos migrados).
- **Sessão local (schema 2).** `sessao.json` guarda apenas `token_descoberta`, usado para saúde
  leve e para despertar a janela por `POST /api/despertar`. O token de confirmação fica apenas na
  memória do servidor e no cookie da UI, nunca no ficheiro. O MCP continua a poder abrir a janela
  diretamente após um pedido com ficheiro validado por hash. Os pedidos pendentes falham fechados
  com normalização UTC dos timestamps e `alterar_slots` exige `slots_sha256` (compare-and-swap).
- **Segurança de IA e migração.** Proxies de ambiente e redirecionamentos 30x são bloqueados; o
  payload enviado à IA usa uma allowlist de metadados e redige caminhos. Os cofres existentes são
  preservados e o backup/rollback de uma migração inclui segredos de forma segura, sem expor o
  conteúdo. O `regras.yaml` em staging é validado antes de publicar, e o formato POSIX `P3MF2`
  separa `k_enc` de `k_mac`, mantendo a leitura de `P3MF1`.

## Requisitos

| Componente | Requisito |
|---|---|
| Sistema operativo | Windows 10/11 x64 com Microsoft Edge, ou uma distribuição Linux x64 moderna com Firefox ou Chromium (a aplicação abre o browser do sistema) |
| Anycubic Slicer Next | **2.0.0.8** é a versão usada na validação; opcional para preparar um 3MF com os perfis Anycubic incluídos, mas necessário para validação por fatiamento e abertura Anycubic. Outras versões podem expor perfis diferentes. |
| Bambu Studio | **02.09.02.65** é a versão usada na validação; opcional — sem ele, a marca Bambu não é oferecida. Os perfis oficiais são lidos da instalação local e nunca são modificados. |
| OrcaSlicer | **2.5.5** é a versão usada na validação; opcional — sem ele, Creality, Prusa, Elegoo e Voron não são oferecidas. Os perfis oficiais `*.opc` são lidos da instalação local e nunca são modificados nem incluídos. |
| Python e Node.js (só para fonte) | Python 3.12+; Node.js 20+ apenas para `node --check` na UI web; sem dependências npm em tempo de execução. Os pacotes compilados não precisam de nenhum dos dois. |
| Pacotes Python | `mcp==2.3.0` para o servidor MCP; `pyinstaller==6.22.3` e `mcp==2.3.0` para compilações; consulta [`portatil/fonte/requirements-build.txt`](portatil/fonte/requirements-build.txt) e [`requirements-test.txt`](portatil/fonte/requirements-test.txt) |
| Ferramentas de compilação Linux | `appimagetool` e um runtime AppImage de tipo 2 (ou caminhos fornecidos por variáveis de ambiente) |

## Estrutura do repositório

O código Python, a UI web, os testes e os recursos estão em `portatil/fonte/`; `plugin/` é o bundle do
DeepSeek Harness; `requirements.txt`, `Makefile` e `.github/` contêm dependências, atalhos e CI. Os
guias de utilizador empacotados `portatil/fonte/LEIA-ME.txt` e `portatil/fonte/LEIA-ME-Linux.txt`
estão em português, inglês e francês.

## Começar a partir do código-fonte

```bash
git clone <repository-url>
cd <repository-directory>
python -m pip install -r requirements.txt
cd portatil/fonte
python principal.py
```

No Windows, usa `py -3.12` em vez de `python`, se necessário. A aplicação serve em `127.0.0.1`, abre o
browser do sistema e guarda os dados por omissão em `%LOCALAPPDATA%\PrintPilot\dados` no Windows ou
`~/.local/share/PrintPilot/dados` no Linux; os 3MF gerados vão para `<pasta do executável>/saidas` (ou
para o fallback visível seguro). Cria `portatil.txt` ao lado do executável para modo portátil
explícito. O primeiro arranque mostra um assistente de configuração curto.

O servidor MCP usa a mesma dependência. A partir de `portatil/fonte`, corre `python mcp_principal.py
--versao`; `--dados /caminho/para/dados` seleciona uma pasta de dados. O processo comunica com um
harness por `stdio` e pode abrir a janela da aplicação para confirmações.

## Usar a aplicação

1. Inicia a aplicação e conclui o assistente de configuração. Ela deteta os slicers suportados, lista
   impressoras com perfis oficiais completos agrupadas por marca e pergunta pelo bico que usas
   habitualmente.
2. Arrasta um ficheiro `.3mf` ou `.stl` para a janela, ou escolhe um com o seletor de ficheiros.
   Seleciona um objetivo e revê a análise.
3. Clica em **Rever resumo**. O plano mostra o valor atual → valor proposto → motivo para cada
   alteração, além de avisos e de tudo o que o bloqueia.
4. Se o plano estiver bem, clica em **Confirmar e abrir no slicer**. A aplicação escreve um novo 3MF
   numa pasta de saída nova e valida essa saída exata fatiando uma cópia temporária local.
5. O ficheiro só abre no slicer se a validação passar. Se o 3MF foi criado antes, a ação aparece como
   **Validar e abrir no slicer**.

O seletor de idioma no cabeçalho muda a interface de imediato e guarda a escolha para a visita
seguinte. Os três idiomas disponíveis são português, inglês e francês.

### Seleção de impressora

Abre **Avançado > Máquina** para mudar a marca, a impressora ou o bico; a lista vem dos perfis
instalados nessa máquina e mostra a versão e a origem dos perfis de cada slicer. O preset de regras
Anycubic (mesa +5 °C, brim mínimo, teto de fluxo) foi afinado para a S1 Max e não é aplicado
silenciosamente à Bambu; os trabalhos Bambu mantêm os valores oficiais do perfil. Só a configuração da
S1 Max está confirmada com a ACE 2 Pro. O Bambu Studio consegue fatiar localmente o 3MF preparado, mas
o comportamento físico da AMS/multicor não foi validado por este projeto e precisa da tua confirmação
no Bambu Studio.

### Preparação para suportes e divisão de modelos

Depois de **Rever resumo**, o painel **Suportes e divisão** mostra o volume de impressão do perfil
selecionado, as dimensões do modelo, a área/percentagem de saliência, a área de contacto com suporte
estimada e as melhores orientações candidatas (até 24 rotações). O resultado é uma **sugestão**, não
uma garantia: um modelo que não cabe em nenhuma orientação recebe uma recomendação de que tem de ser
dividido, com um plano de corte sugerido; um modelo que cabe mas tem saliência significativa recebe
uma sugestão de orientação e/ou corte opcional. Cortes fora do volume e geometria insegura (malhas
abertas/não-manifold, planos de corte fora da peça, planos de corte que tocam em vértices/faces, secções impossíveis de
preencher) são bloqueados com uma explicação.

**Comparar orientações e suportes no slicer** corre o CLI real do slicer da marca selecionada sobre
cópias controladas e indica tempo, filamento e material de suporte a partir do G-code gerado. As
variantes candidatas são: sem suportes; suportes tree/organic e normal a 30° e 45°; tree/organic a 30°
só na mesa; e tree/organic a 30° sem interface de suporte. Os perfis oficiais são lidos do slicer
instalado e nunca são escritos.

Para um corte, escolhe o **eixo X/Y/Z** e a posição em mm relativa à bounding box do modelo (o plano
de corte sugerido pode ser carregado com um clique), ou indica uma normal de plano (corte oblíquo).
Os **cortes adicionais** são aplicados em sequência a todas as partes atuais que o plano atravessa:
cortes paralelos dividem o modelo em vários fragmentos e cortes perpendiculares dividem-no nas duas
direções (por exemplo, X=10 e X=20 dão 3 partes; X e Y dão 4). Os limites são 6 planos e 12
fragmentos, e cada nova superfície de corte recebe os seus próprios conectores. Os tipos de conector
são pino/buraco (omissão), cauda de andorinha, encaixe em L, bolsos para ímanes e alojamentos cegos
para parafuso/inserto, com presets para pino PLA/PETG, cauda de andorinha 8 mm, encaixe em L 4 mm,
ímanes Ø6×2 mm e insertos M3. Os valores conservadores por omissão são 2 conectores, pino Ø3,0 mm,
folga radial 0,20 mm (buraco Ø3,4 mm) e profundidade 3,0 mm. Pinos, cauda de andorinha e encaixe em L
acrescentam um pouco mais de profundidade ao buraco; ímanes e parafusos/insertos são alojamentos
cegos dos dois lados (não é um furo passante). A aplicação recusa ou encurta conectores que
atravessariam uma parede local fina. A folga é explícita; a geometria do conector é construída em
tampas fechadas para que cada peça continue a ser um manifold fechado. A divisão mantém a escala e a
orientação da geometria cortada. São aceites STL, 3MF simples e **3MF pintado/multicor de peça
única**: os atributos de pintura por triângulo (por exemplo `paint_color`) passam para os triângulos
originais e cortados, e o resto do pacote (definições oficiais/do utilizador, cores de filamento,
G-code personalizado por camada e metadados de placas) é copiado para cada fragmento (só a malha, as
transformações de posicionamento e a caixa da placa são adaptadas; os fragmentos pintados são
baixados para Z=0 para fatiar, com o deslocamento em Z registado).
As novas faces de corte e os conectores não recebem atributo de pintura: usam o material/extrusor
base do objeto; revê-os e pinta-os no slicer. 3MF composto/vários objetos, modificadores/peças
negativas, várias instâncias ou atributos por vértice são bloqueados com explicação porque não é
seguro preservá-los.

**Planear corte** apenas pré-visualiza os fragmentos (volume, dimensões, verificações
manifold/fechado, papéis e folgas dos conectores) e a sequência de planos de corte. **Confirmar e
aplicar corte** pede uma confirmação explícita, cria uma pasta nova em `saidas/` (ao lado do executável ou no fallback seguro), escreve cada
peça como STL e 3MF de geometria simples, prepara o 3MF de cada peça com os perfis oficiais e a
variante de suporte escolhida/automática, e corre a validação real de fatiamento por peça. **Abrir no
slicer** é ativado por peça só depois de essa peça passar a validação estrutural e de fatiamento e o
hash da saída ainda coincidir. **Revalidar peças** repete a validação. Nada é impresso nem enviado
para uma impressora.

O painel de divisão mostra uma **pré-visualização 3D local** (SVG isométrico dos fragmentos, com
cor por fragmento e marcadores dos conectores) e ligações para um **relatório de preparação
imprimível** em HTML (com CSS de impressão para PDF) e PDF. O relatório lista parâmetros, nomes da
impressora/perfis, planos de corte e conectores, avisos, hashes SHA-256 (original, plano, ficheiros
preparados e pintados), validação por parte e uma checklist manual de impressão. Os planos de
preparação normais têm o mesmo relatório HTML/PDF. Tudo é gerado localmente; nada é enviado.

O encaixe dos conectores, a remoção dos suportes e a resistência da união não são garantidos pela
geometria. Imprime uma pequena amostra e testa o encaixe, a remoção dos suportes e a resistência da
união com o teu bico, filamento e calibração antes de usares a peça final.

### Fornecedores de IA

Abre **Avançado > IA**, escolhe um fornecedor, introduz um modelo e uma chave de API válida, e clica
em **Testar** e **Guardar**. Os modelos OpenRouter usam `provider/model` (por omissão
`openai/gpt-4o-mini`); os pedidos vão para `https://openrouter.ai/api/v1/chat/completions`, sem opção
de URL base personalizado para fornecedores na nuvem.

Para um servidor local compatível com OpenAI (Ollama, LM Studio, llama.cpp ou vLLM), escolhe **LLM
local (Ollama, LM Studio, llama.cpp)**, indica a URL base (por omissão
`http://127.0.0.1:11434/v1`; LM Studio `http://127.0.0.1:1234/v1`; llama.cpp
`http://127.0.0.1:8080/v1`) e o nome do modelo indicado por esse servidor, e clica em **Testar** e
**Guardar**. O uso local não precisa de chave de API. Só são aceites URLs `http://` ou `https://`
para `localhost` ou IPs de loopback/rede privada (`127.0.0.0/8`, `10.0.0.0/8`, `172.16.0.0/12`,
`192.168.0.0/16`, `::1`, `fc00::/7`); utilizador, palavra-passe, query e fragmentos são rejeitados.
O servidor local recebe o mesmo resumo JSON compacto de um fornecedor na nuvem; a chave guardada da
nuvem nunca é lida nem enviada para lá. Prefere um modelo com contexto suficiente (idealmente 8k
tokens ou mais) que siga instruções em JSON; caso contrário, a aplicação rejeita a resposta e volta
às regras.

As chaves de API ficam apenas no cofre local: DPAPI no Windows; no Linux, encriptação derivada do ID
da máquina e do ID do utilizador, não de um chaveiro gráfico. As chaves nunca são devolvidas pela API,
mostradas na UI, escritas em planos ou registos, nem enviadas para um harness. Sem chave, o
LLM local não lê nem usa o cofre. Sem chave na nuvem (ou com a IA desligada), o planeamento baseado em
regras funciona normalmente.
Cada sugestão da IA fica guardada no plano com o motivo; o histórico lista-as e permite rejeitar uma
sugestão individual ou todas, recalculando o mesmo plano sem os valores rejeitados. Chamadas reais
aos fornecedores só acontecem depois de guardares uma chave; os testes automáticos usam respostas
simuladas, salvo se estiver presente uma chave fornecida pelo utilizador.

**Ferramentas de fluxo.** O painel Histórico guarda presets de trabalho (impressora, bico, objetivo),
permite pesquisar planos (`/` foca a pesquisa), planear em lote vários ficheiros carregados (só
planos; nunca aplica nem imprime), comparar dois planos lado a lado e rejeitar sugestões da IA. A
migração de dados é versionada (schema 3), com backups automáticos da configuração em
`dados/backups/migracao/` e rollback confirmado (`POST /api/migracao/rollback` com
`confirmado: true`). Pressiona `?` fora de um campo de texto para ver os atalhos de teclado.


### Compilar pacotes

Instala os requisitos de compilação com `python -m pip install -r requirements-build.txt` e depois
corre um destes comandos em `portatil/fonte`:

```bash
# Windows
python ferramentas/empacotar.py
# Linux/AppImage
export APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage
export APPIMAGE_RUNTIME=/path/to/runtime-x86_64
python ferramentas/empacotar.py
```

A compilação escreve a pasta e o zip Windows em `portatil/Windows/` e o AppImage, o MCP e o tar Linux
em `portatil/Linux/`. Os perfis Anycubic vêm da instalação local do Slicer Next ou das cópias
incluídas; os perfis Bambu são lidos em tempo de execução da instalação do Bambu Studio do utilizador,
e os de Creality/Prusa/Elegoo/Voron são lidos em tempo de execução da instalação do OrcaSlicer.
A máquina de compilação precisa de PyInstaller e `mcp`; a GUI e o MCP empacotados são autossuficientes.

## Configuração

| Variável | Finalidade |
|---|---|
| `PREPARAR3MF_DADOS` (`DSH_3MF_DADOS` é um alias legado) | Substitui a pasta de dados (por omissão: `%LOCALAPPDATA%\PrintPilot\dados` no Windows, `~/.local/share/PrintPilot/dados` no Linux; as saídas vão para `<pasta do executável>/saidas`) |
| `APPIMAGE` | Definida pelo runtime do AppImage; a aplicação usa a pasta do AppImage para dados/tmp |
| `PREPARAR3MF_SLICER_EXE` | Caminho explícito do executável do Slicer Next |
| `PREPARAR3MF_SLICER_DATA` / `ANYCUBIC_SLICER_DATA` | Pasta explícita dos dados de perfis do Slicer Next |
| `PREPARAR3MF_BAMBU_EXE` / `BAMBU_STUDIO_EXE` | Caminho explícito do executável do Bambu Studio |
| `PREPARAR3MF_BAMBU_DATA` / `BAMBU_STUDIO_DATA` | Pasta explícita dos dados de perfis do Bambu Studio |
| `PREPARAR3MF_ORCA_EXE` / `ORCA_SLICER_EXE` | Caminho explícito do executável do OrcaSlicer (também funcionam `PREPARAR3MF_CREALITY_EXE`, `PREPARAR3MF_PRUSA_EXE`, `PREPARAR3MF_ELEGOO_EXE` e `PREPARAR3MF_VORON_EXE`) |
| `PREPARAR3MF_ORCA_PROFILES` | Pasta explícita dos perfis do OrcaSlicer com os pacotes `*.opc` dos fabricantes (só leitura) |
| `PREPARAR3MF_ORCA_MODELOS_VALIDADOS` | Objeto JSON opcional que restringe uma marca do OrcaSlicer a um subconjunto dos nomes de modelos validados (por exemplo `{"creality": ["Creality K2 Pro"]}`). JSON inválido, marca desconhecida ou modelo não validado fazem o catálogo Orca falhar fechado (não são oferecidas impressoras Orca). |
| `PREPARAR3MF_IGNORAR_SLICER=1` | Não detetar/usar nenhum dos CLIs dos slicers (modo só estrutural; útil para testes unitários) |
| `APPIMAGETOOL`, `APPIMAGE_RUNTIME` | Caminhos usados na compilação para empacotar o AppImage |
| `PREPARAR3MF_PLUGIN_DIR` | Pasta explícita opcional do plugin DSH |

Todos os dados próprios da aplicação — `slots.json`, `regras.yaml`, `calibracoes.json`, planos, saídas,
registos, cópias de segurança das ligações e o perfil do browser — ficam guardados na pasta de dados.

## Testes

```bash
python -m pip install -r portatil/fonte/requirements-test.txt
cd portatil/fonte
python -m unittest discover -s testes
```

A suite completa tem **1130 testes** em 57 módulos. Sem slicer, **53 módulos passam (1075 testes, 0
falhas, 0 erros, 15 skips esperados)** com `PREPARAR3MF_IGNORAR_SLICER=1`; os quatro módulos
restantes (`test_http.py`, `test_novos.py`, `test_preparar.py` e `test_regras_calibracoes.py`) precisam
do slicer e passam com Anycubic Slicer Next 2.0.0.8 (**55 testes, 0 falhas, 0 skips**). Tudo passou
no Windows com Python 3.12.10. Os testes de integração sem interface exigem o CLI e os perfis oficiais do slicer
correspondente; `test_marcas.py` e `test_orca.py` saltam os testes reais quando a instalação
correspondente não está presente e usam fixtures sintéticas para a lógica dos adaptadores na
execução sem slicer.

Para uma execução rápida, sem slicer:

```bash
make test-noslicer
```

Este alvo corre os **53 módulos sem slicer** também listados em `.github/workflows/ci.yml`:
**53 módulos, 1075 testes, 0 falhas, 0 erros, 15 skips esperados** sem slicer; os quatro módulos
`test_http.py`, `test_novos.py`, `test_preparar.py` e `test_regras_calibracoes.py` ainda têm
asserções de fatiamento real e correm localmente com um slicer instalado (55 testes, 55/55 com o
Anycubic Slicer Next 2.0.0.8). O GitHub Actions corre as verificações estáticas e o subconjunto sem
slicer em Ubuntu e Windows através de uma matriz. Os testes de integração de fatiamento não fazem
parte da CI porque os runners alojados no GitHub não têm o Anycubic Slicer Next, o Bambu Studio nem o
OrcaSlicer instalados.

Verificações estáticas:

```bash
python -m compileall -q portatil/fonte/motor portatil/fonte/servidor portatil/fonte/ia portatil/fonte/ponte_slicer portatil/fonte/ferramentas portatil/fonte/testes portatil/fonte/principal.py portatil/fonte/mcp_principal.py portatil/fonte/mcp_servidor.py portatil/fonte/mcp_janela.py
node --check portatil/fonte/recursos/web/idiomas.js
node --check portatil/fonte/recursos/web/divisao_numeros.js
node --check portatil/fonte/recursos/web/app.js
```

## Privacidade e segurança

O PrintPilot corre na tua máquina. Nunca carrega geometria 3MF ou STL; com a IA na nuvem ativada, o
fornecedor recebe apenas um resumo JSON compacto de medições e regras selecionadas. Uma LLM local
configurada recebe esse resumo no endereço local ou da rede privada que indicaste; nenhum fornecedor
na nuvem é contactado por esse pedido. Os nomes e metadados dos ficheiros são tratados como dados não
fiáveis, e as respostas da IA são validadas antes de poderem afetar um plano.

O backup/rollback da migração inclui uma cópia protegida do cofre local existente para poder ser
reposto, sem expor o conteúdo; os cofres existentes nunca são sobrescritos em silêncio. O token de
confirmação nunca é persistido em `sessao.json`; só lá fica o token de descoberta usado na saúde
leve e em despertar a janela.

O PrintPilot não está afiliado nem é apoiado pela Anycubic ou pela Bambu Lab. O Anycubic Slicer
Next, o Bambu Studio, os respetivos perfis e nomes relacionados são propriedade dos seus donos; consulta
[`THIRD_PARTY_NOTICES.pt.md`](THIRD_PARTY_NOTICES.pt.md).

## Limitações conhecidas

A integração com IA foi exercitada com respostas HTTP simuladas, credenciais deliberadamente
inválidas e um servidor local mock compatível com OpenAI; ainda não foi testada com uma chave real
na nuvem nem com um modelo local real como Ollama, LM Studio ou llama.cpp. Os testes manuais das
novidades da 0.8.0, 0.8.1 e 0.9.0 feitos pelo utilizador correram bem, e o teste manual da v0.9.1
também passou (incluindo o novo visual, a pré-visualização 2D, a abertura segura, a reparação
seletiva e a reorganização multicor).
A aceitação visual no browser e a
confirmação do botão «Ver perfis do slicer» com diferentes perfis instalados continuam a ser
verificações humanas. Para a experimentar a
sério, adiciona a tua própria chave de fornecedor (ou aponta **LLM local** ao teu servidor) em
**Avançado > IA** e revê o resultado antes de aplicares um plano.

A última verificação acontece no slicer. Antes de imprimir, revê pessoalmente a impressora, o bico, a
mesa, as cores, a torre de purga, os suportes e a primeira camada; a aplicação não automatiza essa
aceitação visual.

Os perfis de impressoras diferentes da S1 Max são oficiais, mas o comportamento do hardware e o
suporte multicor não foram testados em máquinas físicas. Só a configuração predefinida da S1 Max Combo está
confirmada com a ACE 2 Pro.

O suporte Bambu Lab foi validado localmente ao gerar, aplicar e fatiar em teste um projeto Bambu Lab
A1 de 0,4 mm a partir de um STL e da amostra pintada `bambu-multicor-pintado.3mf`, usando os perfis e
o CLI oficiais do Bambu Studio 02.09.02.65. A aceitação visual na janela do Bambu Studio e a impressão
numa impressora Bambu física continuam a ser verificações humanas. Os bicos Bambu de 0,2/0,8 mm não são
oferecidos nesta versão (0,4 e 0,6 mm são). Quando um 3MF tem origem noutra marca/slicer, os valores de
processo do autor não são transpostos para o perfil oficial Bambu (a geometria, a pintura, o G-code
personalizado e os modificadores são preservados e o plano indica-o); um 3MF criado no Bambu Studio
mantém os seus valores de processo. O comportamento dos slots/armazenamento da AMS e a compatibilidade
do hardware multicor não foram validados.

As marcas OrcaSlicer foram validadas localmente gerando, aplicando, validando e fatiando projetos
representativos de 0,4 mm e 0,6 mm (só 0,4 mm no Prusa MK4) com o OrcaSlicer 2.5.5 e os perfis
oficiais instalados na máquina de validação. Creality, Elegoo e Voron são oferecidas com bicos de 0,4
e 0,6 mm; a Prusa é oferecida apenas com 0,4 mm no MK4 porque os perfis de processo de 0,6 mm
instalados não cobrem as camadas de 0,18 mm e 0,42 mm exigidas pela aplicação. São oferecidos PLA,
PLA+ e PETG; o PLA+ usa um perfil oficial compatível do OrcaSlicer instalado (por exemplo
EN-PLA+ @K2 Plus-all, Elegoo PLA+ @ECC ou eSUN PLA+ @System) e fica bloqueado quando não existe. Os
filamentos Voron vêm da biblioteca global do Orca, pois não existe pacote de filamentos específico da
Voron. O comportamento físico de CFS/MMU/multicor, a impressão
física e a aceitação visual continuam a ser verificações humanas. Quando os perfis do Orca mudam
com uma nova versão, o catálogo falha fechado perante versões de formato desconhecidas ou herança
incompleta.

A preparação para suportes e a divisão foram validadas com o CLI real do Anycubic Slicer Next na
Anycubic Kobra S1 Max (0,4 mm) e com o Bambu Studio 02.09.02.65 na Bambu Lab A1 (0,4 mm): cortes de
geometria (caixa, cilindro e STL), folga pin/buraco e verificações de volume, verificações
manifold/fechado, comparações reais de variantes de suporte e validação por peça foram exercitados. As
verificações geométricas são topológicas (arestas, orientação e leques de vértices); não provam a
ausência de todas as auto-interseções em malhas arbitrárias. O encaixe dos conectores, a remoção dos
suportes e a resistência da união precisam de teste físico e continuam a ser itens de aceitação humana.
O preview é um SVG isométrico estático e amostra malhas com mais de 9000 triângulos por parte; o PDF
é mínimo (Helvetica/Windows-1252, preview vetorial, sem imagens). O modo lote só propõe planos; a
comparação lado a lado compara metadados/configuração, não pré-visualiza dois 3MF. 3MF composto/vários
objetos, modificadores e várias instâncias continuam bloqueados. Não há pacotes `.deb`/`.rpm` nem
atualização integrada.

As compilações Linux correram em WSL e Fedora. Testar em hardware físico Fedora ou Nobara com o Slicer
Next instalado continua a ser algo em que a comunidade pode ajudar.

## Créditos e contribuição

O PrintPilot é escrito e mantido por [Arcanjo-Gabriel](https://github.com/Arcanjo-Gabriel). Os perfis
e o material de referência do Anycubic Slicer são conteúdo de terceiros derivado do Anycubic Slicer
Next (família de perfis 1.3.x; esta entrega foi validada com a versão 2.0.0.8); o Bambu Studio e o
OrcaSlicer são usados como fontes locais opcionais de perfis oficiais e de fatiamento por CLI
(consulta [`THIRD_PARTY_NOTICES.pt.md`](THIRD_PARTY_NOTICES.pt.md)). O servidor MCP usa o SDK `mcp` do
Python; os pacotes são compilados com PyInstaller, `appimagetool` e o runtime do AppImage. O DeepSeek
Harness, o Claude Code e o Antigravity são clientes opcionais, sem afiliação com este projeto.

As contribuições são bem-vindas. A interface está disponível em português, inglês e francês; os
comentários do código-fonte e os identificadores internos estão maioritariamente em português. Lê
[`CONTRIBUTING.pt.md`](CONTRIBUTING.pt.md) e [`CODE_OF_CONDUCT.pt.md`](CODE_OF_CONDUCT.pt.md) antes de
abrires um issue ou pull request. O inglês é a língua canónica dos issues, pull requests e documentação;
as versões completas em português dos documentos principais estão ligadas no topo de cada ficheiro em
inglês.

## Licença

O código e a documentação originais estão licenciados sob a GNU Affero General Public License v3.0
(AGPL-3.0); consulta [`LICENSE`](LICENSE) e [`COPYRIGHT`](COPYRIGHT). Se modificares a aplicação e a
disponibilizares através de uma rede, a secção 13 da AGPL exige que ofereças aos utilizadores o
Corresponding Source da tua versão.

Os dados de perfis de terceiros incluídos e as fixtures de teste derivadas do Anycubic Slicer Next
continuam sujeitos aos respetivos termos upstream e não são relicenciados pela AGPL-3.0. Os perfis do
Bambu Studio não são incluídos; consulta [`THIRD_PARTY_NOTICES.pt.md`](THIRD_PARTY_NOTICES.pt.md).
