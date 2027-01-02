'use strict';

/* PrintPilot 0.9.2 — interface local. Sem dependências, sem CDN, sem HTML dinâmico. */

const $ = (sel, raiz = document) => raiz.querySelector(sel);
const $$ = (sel, raiz = document) => Array.from(raiz.querySelectorAll(sel));

const IMPRESSORA = 'Anycubic Kobra S1 Max Combo + ACE 2 Pro';
const IMPRESSORA_BASE_PADRAO = 'Anycubic Kobra S1 Max';
const OBJETIVOS_PRINCIPAIS = [
  { id: 'equilibrado', rotulo: 'Equilibrado', desc: 'O compromisso de sempre entre rigidez, acabamento e tempo.' },
  { id: 'resistencia', rotulo: 'Resistência', desc: 'Mais paredes e preenchimento para uma peça mais firme.' },
  { id: 'acabamento', rotulo: 'Acabamento', desc: 'Camada mais fina para uma superfície mais lisa.' },
  { id: 'rapidez', rotulo: 'Rapidez', desc: 'Camada mais alta para reduzir o tempo.' },
];
const ABAS = [
  { id: 'slots', rotulo: 'Slots' },
  { id: 'calibracoes', rotulo: 'Calibrações' },
  { id: 'regras', rotulo: 'Regras' },
  { id: 'ia', rotulo: 'IA' },
  { id: 'maquina', rotulo: 'Máquina' },
  { id: 'ligacoes', rotulo: 'Ligações' },
  { id: 'historico', rotulo: 'Histórico' },
  { id: 'dados', rotulo: 'Dados' },
];
const PROVEDORES_FALLBACK = {
  openai: { rotulo: 'OpenAI', modelo: 'gpt-6.3-astra', chave_obrigatoria: true, local: false },
  anthropic: { rotulo: 'Anthropic (Claude)', modelo: 'claude-sonnet-5-6', chave_obrigatoria: true, local: false },
  gemini: { rotulo: 'Google Gemini', modelo: 'gemini-3.6-flash', chave_obrigatoria: true, local: false },
  deepseek: { rotulo: 'DeepSeek', modelo: 'deepseek-flash', chave_obrigatoria: true, local: false },
  openrouter: { rotulo: 'OpenRouter', modelo: 'openai/gpt-4o-mini', chave_obrigatoria: true, local: false },
  local: {
    rotulo: 'LLM local (Ollama, LM Studio, llama.cpp)', modelo: '',
    base: 'http://127.0.0.1:11434/v1', chave_obrigatoria: false, local: true,
  },
};
const PROVEDORES_ORDEM = ['openai', 'anthropic', 'gemini', 'deepseek', 'openrouter', 'local'];
const MARCAS_SUGERIDAS = ['Anycubic', 'eSUN', 'Sunlu', 'Bambu Lab', 'Prusament', 'Overture', 'Polymaker', 'Creality', 'Prusa'];
const MAX_FICHEIRO = 512 * 1024 * 1024;
const TEMAS_APARENCIA = ['claro', 'escuro'];
const CORES_DESTAQUE = ['verde', 'azul', 'laranja'];
const NOMES_CORES_DESTAQUE = { verde: 'Verde Esmeralda', azul: 'Azul Técnico', laranja: 'Laranja 3D' };

const estado = {
  tela: 'carregando',
  saude: null,
  assistente: null,
  migracao: {},
  slots: [],
  aparencia: { tema: 'claro', cor_destaque: 'verde' },
  planosInicio: [],
  planosInicioCarregado: false,
  planosInicioCarregando: false,
  planosInicioErro: null,
  lateralLendoSlicer: false,
  lateralCoresSlicer: null,
  regras: null,
  calib: null,
  ia: null,
  arquivo: null,
  trabalho: null,
  plano: null,
  predefinicoes: [],
  predefinicoesRevisao: 0,
  predefinicoesMaximo: 8,
  predefinicoesCarregando: false,
  predefinicoesErro: null,
  predefinicoesAplicando: null,
  predefinicoesMensagem: null,
  predefinicoesFeedback: null,
  predefinicoesAvisos: [],
  predefinicoesPreferenciaSalvando: false,
  preferencias: null,
  objetivo: 'equilibrado',
  tipoPeca: 'auto',
  notaUtilizador: '',
  maisObjetivosAberto: false,
  wizard: { iniciado: false, passo: 1 },
  avancado: {
    construido: false, aba: 'slots', origem: null, paineis: {}, carregados: {}, cargas: {},
    slotsDraft: null, slotsSujo: false, regrasSujo: false, iaSujo: false, maquinaSujo: false,
    calibDirty: false, precisaAtualizarCalib: false,
    historico: { planos: [], selecionado: null, plano: null, carregando: false, erro: null,
      busca: '', presets: [], trabalhos: [], comparacaoLado: null, comparacaoA: '', comparacaoB: '' },
    ligacoes: null, ligacoesErro: null, ligacoesTestando: null, ligacoesResultados: {},
    ligacoesMensagem: null, ligacoesTrabalhando: null,
    dados: null, dadosErro: null,
    iaTeste: null, iaTestando: false,
  },
  pendentes: [],
  divisao: {
    carregando: false, erro: null, diagnostico: null, comparacao: null, comparando: false,
    planoDivisao: null, planeando: false, aplicando: false, validando: false, relatorio: null,
  },
  pendenteAtual: null,
  pendenteDecidindo: false,
  lote: {
    ficheiros: [], itens: [], configuracao: '', predefinicaoId: '', otimizador: {},
    carregando: false, aEnviar: false, aExecutar: false, aRetomar: null, aCancelar: false,
    aLimpar: false, erro: null, loteAtual: null, lotes: [], lotesCarregando: false,
    lotesErro: null, mensagem: null, aberto: false,
  },
  aPreparar: false,
  fluxoAtivo: false,
  abertoAgora: false,
  encerrando: false,
  pollAtivo: false,
  iniciado: false,
  carregandoInicial: false,
  inicialGeracao: 0,
};

/* ---------- Construção de DOM segura ---------- */

function h(tag, attrs, ...filhos) {
  const n = document.createElement(tag);
  if (attrs && typeof attrs === 'object' && !(attrs instanceof Node) && !Array.isArray(attrs)) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') n.className = v;
      else if (k === 'text') n.textContent = String(v);
      else if (k === 'dataset') { for (const [dk, dv] of Object.entries(v)) n.dataset[dk] = String(dv); }
      else if (k === 'style' && v && typeof v === 'object' && !Array.isArray(v)) {
        for (const [prop, val] of Object.entries(v)) {
          if (val === null || val === undefined) continue;
          if (prop.includes('-')) n.style.setProperty(prop, String(val));
          else n.style[prop] = String(val);
        }
      }
      else if (k.startsWith('on') && typeof v === 'function') n.addEventListener(k.slice(2).toLowerCase(), v);
      else if (k === 'checked' || k === 'selected' || k === 'disabled' || k === 'readOnly' || k === 'multiple' || k === 'required' || k === 'hidden') n[k] = Boolean(v);
      else if (k === 'value') n.value = v === null || v === undefined ? '' : String(v);
      else n.setAttribute(k, v === true ? '' : String(v));
    }
  } else if (attrs !== null && attrs !== undefined) {
    if (attrs instanceof Node) filhos.unshift(attrs);
    else filhos.unshift(String(attrs));
  }
  for (const f of filhos.flat(Infinity)) {
    if (f === null || f === undefined || f === false) continue;
    n.appendChild(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return n;
}

function limpar(n) { while (n && n.firstChild) n.removeChild(n.firstChild); }
function badge(texto, tipo = 'info') { return h('span', { class: `badge badge-${tipo}` }, texto); }
function plural(n, singular, pluralForma) { return `${n} ${n === 1 ? singular : pluralForma}`; }
function regiaoRolavel(tabela, rotulo, extra = '') {
  return h('div', { class: `tabela-rolagem${extra ? ' ' + extra : ''}`, tabindex: '0', role: 'region', 'aria-label': rotulo }, tabela);
}

function localeAtual() {
  const api = window.Preparar3MFIdioma;
  return api && typeof api.locale === 'function' ? api.locale() : 'pt-PT';
}

function fmtNum(v, casas = 1) {
  if (v === null || v === undefined || v === '' || Number.isNaN(Number(v))) return '—';
  return Number(v).toLocaleString(localeAtual(), { maximumFractionDigits: casas });
}

function fmtValor(v) {
  if (v === null || v === undefined) return '—';
  if (Array.isArray(v)) return v.map(fmtValor).join(', ');
  if (typeof v === 'boolean') return v ? 'Sim' : 'Não';
  if (typeof v === 'object') {
    try { return JSON.stringify(v); } catch (e) { return '—'; }
  }
  const s = String(v);
  return s.length > 260 ? s.slice(0, 260) + '…' : s;
}

function fmtBytes(n) {
  const v = Number(n);
  if (!Number.isFinite(v) || v < 0) return '—';
  if (v < 1024) return `${v} B`;
  if (v < 1024 * 1024) return `${fmtNum(v / 1024, 1)} KB`;
  return `${fmtNum(v / (1024 * 1024), 1)} MB`;
}

function fmtDataHora(iso) {
  if (!iso) return '—';
  const d = new Date(String(iso));
  if (Number.isNaN(d.getTime())) return String(iso);
  try {
    return d.toLocaleString(localeAtual(), { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
  } catch (e) { return String(iso); }
}

function fmtDuracaoSegundos(seg, comSinal = false) {
  if (seg === null || seg === undefined || !Number.isFinite(Number(seg))) return '—';
  const total = Math.round(Math.abs(Number(seg)));
  const hh = Math.floor(total / 3600);
  const mm = Math.floor((total % 3600) / 60);
  const ss = total % 60;
  let texto = hh ? `${hh}h ${mm}m` : (mm ? `${mm}m ${ss}s` : `${ss}s`);
  if (comSinal) {
    const n = Number(seg);
    if (n > 0) texto = '+' + texto;
    else if (n < 0) texto = '−' + texto;
  }
  return texto;
}

function fmtDelta(d, unidade) {
  if (!d || d.valor === null || d.valor === undefined) return '—';
  const n = Number(d.valor);
  if (!Number.isFinite(n)) return '—';
  const sinal = n > 0 ? '+' : (n < 0 ? '−' : '');
  const pct = d.percentagem === null || d.percentagem === undefined ? '' : ` (${d.percentagem > 0 ? '+' : ''}${fmtNum(d.percentagem, 1)}%)`;
  return `${sinal}${fmtNum(Math.abs(n), 2)} ${unidade}${pct}`;
}

function fmtDeltaTempo(d) {
  if (!d || d.valor === null || d.valor === undefined) return '—';
  const n = Number(d.valor);
  if (!Number.isFinite(n)) return '—';
  const pct = d.percentagem === null || d.percentagem === undefined ? '' : ` (${d.percentagem > 0 ? '+' : ''}${fmtNum(d.percentagem, 1)}%)`;
  return `${fmtDuracaoSegundos(n, true)}${pct}`;
}

function parseTempoTexto(texto) {
  if (typeof texto !== 'string') return null;
  let total = 0;
  let achou = false;
  for (const m of texto.matchAll(/(\d+(?:\.\d+)?)\s*([hms])/g)) {
    achou = true;
    total += Number(m[1]) * (m[2] === 'h' ? 3600 : m[2] === 'm' ? 60 : 1);
  }
  return achou ? total : null;
}

function somarGramas(valor) {
  if (valor === null || valor === undefined || valor === '') return null;
  if (typeof valor === 'number') return Number.isFinite(valor) ? valor : null;
  const nums = String(valor).match(/-?\d+(?:\.\d+)?/g);
  if (!nums || !nums.length) return null;
  return nums.reduce((soma, n) => soma + Number(n), 0);
}

function hojeISO() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

function hexValido(valor) { return /^#[0-9a-fA-F]{6}$/.test(String(valor || '').trim()); }
function corPicker(valor) { return hexValido(valor) ? String(valor).trim().toLowerCase() : '#ffffff'; }
function corSegura(valor) { return hexValido(valor) ? String(valor).trim().toLowerCase() : null; }
function corChip(valor) {
  const cor = corSegura(String(valor || '').trim());
  return h('span', { class: 'cor-chip', style: { background: cor || 'transparent' }, 'aria-hidden': 'true' });
}

/* ---------- Icones SVG inline locais (v0.9.1) ---------- */

const SVG_NS = 'http://www.w3.org/2000/svg';
const TRACO = { stroke: 'currentColor', 'stroke-width': '1.7', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', fill: 'none' };
const ICONES = {
  equilibrar: [
    ['path', { d: 'M12 3.5v17M5 7h14M5 7l-2.5 6a3 3 0 0 0 5 0L5 7Zm14 0-2.5 6a3 3 0 0 0 5 0L19 7Z' }],
  ],
  resistencia: [
    ['path', { d: 'M12 3 5 6v5.5c0 4.3 3 8.2 7 9.5 4-1.3 7-5.2 7-9.5V6l-7-3Z' }],
    ['path', { d: 'm9.5 12 2 2 3.5-4' }],
  ],
  acabamento: [
    ['path', { d: 'M4 18c2.5-1.5 4.5-1.5 7 0s4.5 1.5 7 0M4 13c2.5-1.5 4.5-1.5 7 0s4.5 1.5 7 0M4 8c2.5-1.5 4.5-1.5 7 0s4.5 1.5 7 0' }],
  ],
  velocidade: [
    ['path', { d: 'M13 2.5 5.5 13H11l-1 8.5L18.5 11H13V2.5Z' }],
  ],
  impressora: [
    ['path', { d: 'M4 8.5h16v9H4v-9Zm3-4h10v4H7v-4Zm2 9h6M8 21h8' }],
  ],
  bobina: [
    ['circle', { cx: '12', cy: '12', r: '8.5' }],
    ['circle', { cx: '12', cy: '12', r: '3' }],
  ],
  historico: [
    ['path', { d: 'M3.5 12a8.5 8.5 0 1 0 2.5-6M3.5 4.5V9H8M12 8v4.5l3 1.8' }],
  ],
  ficheiro: [
    ['path', { d: 'M14 3.5H7A1.5 1.5 0 0 0 5.5 5v14A1.5 1.5 0 0 0 7 20.5h10a1.5 1.5 0 0 0 1.5-1.5V8L14 3.5ZM14 3.5V8h4.5' }],
  ],
};

function icone(nome) {
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const pecas = ICONES[nome] || ICONES.ficheiro;
  for (const [tag, attrs] of pecas) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries({ ...TRACO, ...attrs })) el.setAttribute(k, v);
    svg.appendChild(el);
  }
  return svg;
}

function iconeDe(id) {
  if (id === 'equilibrado') return icone('equilibrar');
  if (id === 'resistencia') return icone('resistencia');
  if (id === 'acabamento') return icone('acabamento');
  if (id === 'rapidez') return icone('velocidade');
  return icone('ficheiro');
}

/* ---------- Aparencia: tema claro/escuro e cor de destaque (v0.9.1) ---------- */

function aparenciaNormalizada(obj) {
  const o = obj && typeof obj === 'object' ? obj : {};
  return {
    tema: TEMAS_APARENCIA.includes(o.tema) ? o.tema : 'claro',
    cor_destaque: CORES_DESTAQUE.includes(o.cor_destaque) ? o.cor_destaque : 'verde',
  };
}

function aplicarAparenciaLocal(ap) {
  const normal = aparenciaNormalizada(ap);
  const raiz = document.documentElement;
  raiz.setAttribute('data-tema', normal.tema);
  raiz.setAttribute('data-cor', normal.cor_destaque);
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.setAttribute('content', normal.tema === 'escuro' ? 'dark' : 'light');
  sincronizarControlosAparencia(normal);
  return normal;
}

function sincronizarControlosAparencia(ap) {
  const normal = aparenciaNormalizada(ap);
  const btn = $('#btn-tema');
  if (btn) {
    btn.setAttribute('aria-pressed', normal.tema === 'escuro' ? 'true' : 'false');
    btn.setAttribute('title', normal.tema === 'escuro' ? 'Alternar para tema claro' : 'Alternar para tema escuro');
    btn.setAttribute('aria-label', normal.tema === 'escuro' ? 'Tema escuro ativo. Alternar para claro' : 'Tema claro ativo. Alternar para escuro');
  }
  for (const b of $$('#seletor-cor .cor-opcao, .cor-opcao[data-cor-opcao]')) {
    const ativa = b.getAttribute('data-cor-opcao') === normal.cor_destaque;
    b.setAttribute('aria-checked', ativa ? 'true' : 'false');
    b.tabIndex = ativa ? 0 : -1;
  }
  const selTema = $('#av-tema');
  if (selTema) selTema.value = normal.tema;
  for (const b of $$('.cor-opcao-av')) {
    const ativa = b.getAttribute('data-cor-opcao') === normal.cor_destaque;
    b.setAttribute('aria-pressed', ativa ? 'true' : 'false');
  }
}

async function guardarAparencia(mudanca) {
  const anterior = aparenciaNormalizada(estado.aparencia);
  const candidata = aparenciaNormalizada({ ...anterior, ...mudanca });
  // Aplicacao imediata (sem esperar pela rede) para o clique responder ja.
  estado.aparencia = aplicarAparenciaLocal(candidata);
  try {
    const r = await api('POST', '/api/aparencia', mudanca);
    const guardada = aparenciaNormalizada(r && r.aparencia);
    estado.aparencia = aplicarAparenciaLocal(guardada);
    if (estado.assistente && estado.assistente.assistente) {
      estado.assistente.assistente.tema = guardada.tema;
      estado.assistente.assistente.cor_destaque = guardada.cor_destaque;
    }
    return true;
  } catch (e) {
    // Servidor recusou ou indisponivel: volta a preferencia anterior.
    estado.aparencia = aplicarAparenciaLocal(anterior);
    toast('Não foi possível guardar a aparência. A preferência anterior mantém-se.', 'aviso', 4200);
    return false;
  }
}

function alternarTema() {
  const atual = aparenciaNormalizada(estado.aparencia).tema;
  return guardarAparencia({ tema: atual === 'escuro' ? 'claro' : 'escuro' });
}

function ligarControlosAparencia() {
  const btn = $('#btn-tema');
  if (btn) btn.addEventListener('click', () => { alternarTema(); });
  for (const b of $$('.cor-opcao[data-cor-opcao]')) {
    b.addEventListener('click', () => {
      const cor = b.getAttribute('data-cor-opcao');
      if (CORES_DESTAQUE.includes(cor)) guardarAparencia({ cor_destaque: cor });
    });
  }
  const grupo = $('#seletor-cor');
  if (grupo) {
    grupo.addEventListener('keydown', (ev) => {
      if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(ev.key)) return;
      ev.preventDefault();
      const botoes = $$('.cor-opcao[data-cor-opcao]');
      if (!botoes.length) return;
      let idx = botoes.findIndex((b) => b.getAttribute('aria-checked') === 'true');
      if (ev.key === 'ArrowRight') idx = (idx + 1) % botoes.length;
      else if (ev.key === 'ArrowLeft') idx = (idx - 1 + botoes.length) % botoes.length;
      else if (ev.key === 'Home') idx = 0;
      else idx = botoes.length - 1;
      const alvo = botoes[idx];
      alvo.focus();
      const cor = alvo.getAttribute('data-cor-opcao');
      if (CORES_DESTAQUE.includes(cor)) guardarAparencia({ cor_destaque: cor });
    });
  }
}

function limparMensagem(texto) {
  return String(texto || '')
    .replace(/\s*\((?:[A-Za-z_][A-Za-z0-9_]*)?(?:Error|Exception)\)/g, '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 650);
}

function normalizarMensagens(lista, nivelPadrao = 'info') {
  const saida = [];
  const vistos = new Set();
  for (const item of Array.isArray(lista) ? lista : []) {
    let texto = '';
    let nivel = nivelPadrao;
    let codigo = '';
    if (typeof item === 'string') {
      texto = item;
    } else if (item && typeof item === 'object') {
      texto = String(item.mensagem || item.texto || item.detalhe || '');
      nivel = String(item.nivel || nivelPadrao);
      codigo = String(item.codigo || '');
    }
    texto = limparMensagem(texto);
    if (!texto || vistos.has(texto)) continue;
    vistos.add(texto);
    saida.push({ texto, nivel, codigo });
  }
  return saida;
}

/* ---------- Estado derivado ---------- */

function iaAtiva() {
  if (!estado.ia || estado.ia.enabled === false) return false;
  const prov = String(estado.ia.provider || '');
  if (provedorLocal(prov)) return Boolean(estado.ia.model);
  return Boolean(estado.ia.chave_guardada);
}

function provedoresIA() {
  const p = estado.ia && estado.ia.provedores;
  return p && typeof p === 'object' && Object.keys(p).length ? p : PROVEDORES_FALLBACK;
}

function provedorLocal(id) {
  if (id === 'local') return true;
  const p = provedoresIA()[id];
  return Boolean(p && p.local === true);
}

function provedorExigeChave(id) {
  const p = provedoresIA()[id];
  return !(p && p.chave_obrigatoria === false);
}

function baseLocalPadrao() {
  const p = provedoresIA().local;
  return (p && p.base) || 'http://127.0.0.1:11434/v1';
}

function rotuloProvedor(id) {
  const p = provedoresIA()[id];
  return (p && p.rotulo) || id || '—';
}

function modeloPadraoProvedor(id) {
  const p = provedoresIA()[id];
  return (p && p.modelo) || '';
}

function bicoAssistente() {
  const b = estado.assistente && estado.assistente.assistente && estado.assistente.assistente.bico_mm;
  const d = estado.assistente && estado.assistente.deteccao && estado.assistente.deteccao.bico_habitual;
  return String(b || d || '0.4');
}

function impressorasDeteccao(det) {
  const l = det && Array.isArray(det.impressoras) ? det.impressoras : [];
  return l.length ? l : [{
    id: IMPRESSORA_BASE_PADRAO, rotulo: IMPRESSORA, bicos: ['0.25', '0.4', '0.6'], ace: true,
    marca: 'Anycubic', marca_id: 'anycubic', backend: 'anycubic-slicer-next', slicer: 'Anycubic Slicer Next',
  }];
}

function impressoraAssistenteId() {
  const d = (estado.assistente && estado.assistente.deteccao) || {};
  const a = (estado.assistente && estado.assistente.assistente) || {};
  return String(d.impressora_id || a.impressora_id || IMPRESSORA_BASE_PADRAO);
}

function impressoraBaseAtual() {
  return impressoraAssistenteId();
}

function rotuloImpressoraAtual() {
  const d = (estado.assistente && estado.assistente.deteccao) || {};
  const item = impressorasDeteccao(d).find((x) => x.id === impressoraBaseAtual() && (!x.marca_id || x.marca_id === (d.marca_id || 'anycubic')));
  return (item && item.rotulo) || String(d.impressora || IMPRESSORA);
}

function bicosDaImpressora(det, id) {
  const mid = (det && det.marca_id) || 'anycubic';
  const item = impressorasDeteccao(det).find((x) => x.id === id && (!x.marca_id || x.marca_id === mid)) ||
    impressorasDeteccao(det).find((x) => x.id === id);
  const bicos = item && Array.isArray(item.bicos) && item.bicos.length ? item.bicos.map(String) : ['0.25', '0.4', '0.6'];
  return bicos.filter((b) => ['0.25', '0.4', '0.6'].includes(b));
}

function marcasDeteccao(det) {
  const sl = det && det.slicers && typeof det.slicers === 'object' ? det.slicers : {};
  const lista = Object.values(sl).filter((x) => x && x.marca_id);
  if (lista.length) return lista;
  const s = (det && det.slicer) || {};
  return [{
    marca_id: 'anycubic', marca_nome: 'Anycubic', slicer_nome: 'Anycubic Slicer Next',
    slicer_instalado: Boolean(s.slicer_instalado), versao: s.versao || '', exe: s.exe || '',
    fonte_perfis: s.fonte_perfis || '', perfis: s.perfis || {},
  }];
}

function agruparSlicersDeteccao(det) {
  // Uma linha por slicer real: Creality, Prusa, Elegoo e Voron usam todos o
  // mesmo OrcaSlicer (mesmo backend e executável) e aparecem uma só vez, com
  // as marcas associadas. A escolha de marca/impressora continua separada.
  const marcas = marcasDeteccao(det);
  const chaveDe = (m) => {
    const backend = String((m && m.backend) || '').trim().toLowerCase();
    const exe = String((m && m.exe) || '').trim().replace(/\\/g, '/').toLowerCase();
    if (backend) return backend + '|' + (exe || 'sem-exe');
    return String((m && (m.slicer_nome || m.marca_nome || m.marca_id)) || 'slicer').toLowerCase();
  };
  const grupos = [];
  for (const m of marcas) {
    const chave = chaveDe(m);
    let g = grupos.find((x) => x.chave === chave);
    if (!g) {
      g = { chave, principal: m, marcas: [m] };
      grupos.push(g);
    } else {
      g.marcas.push(m);
    }
  }
  return grupos.map((g) => {
    const p = g.principal || {};
    const comExe = g.marcas.find((x) => x.slicer_instalado && x.exe) ||
      g.marcas.find((x) => x.exe) || p;
    return {
      ...p,
      exe: String(comExe.exe || p.exe || ''),
      versao: String(comExe.versao || p.versao || ''),
      slicer_instalado: g.marcas.some((x) => Boolean(x.slicer_instalado)),
      fonte_perfis: String(comExe.fonte_perfis || p.fonte_perfis || ''),
      perfis: comExe.perfis || p.perfis || {},
      marcas: g.marcas,
      marca_ids: g.marcas.map((x) => x.marca_id),
      marcas_nomes: g.marcas.map((x) => x.marca_nome || x.marca_id),
    };
  });
}

function marcaAtualId() {
  const d = (estado.assistente && estado.assistente.deteccao) || {};
  return String(d.marca_id || 'anycubic');
}

function gruposImpressoras(det) {
  const grupos = [];
  for (const item of impressorasDeteccao(det)) {
    const nome = item.marca || item.marca_nome || 'Impressoras';
    let g = grupos.find((x) => x.nome === nome);
    if (!g) { g = { nome, itens: [] }; grupos.push(g); }
    g.itens.push(item);
  }
  return grupos;
}

function opcoesImpressoras(det, selecionada, marcaFiltro = null) {
  return gruposImpressoras(det).map((g) => ({
    ...g,
    itens: marcaFiltro ? g.itens.filter((x) => (x.marca_id || 'anycubic') === marcaFiltro) : g.itens,
  })).filter((g) => g.itens.length).map((g) => h('optgroup', { label: g.nome },
    g.itens.map((x) => h('option', {
      value: x.id,
      selected: x.id === selecionada,
    }, x.rotulo || x.id))));
}

function assistenteConcluido() {
  return Boolean(estado.assistente && estado.assistente.primeira_abertura === false);
}

function rotuloObjetivo(id, resumo = null) {
  const principal = OBJETIVOS_PRINCIPAIS.find((o) => o.id === id);
  if (principal) return principal.rotulo;
  const objs = (resumo || (estado.regras && estado.regras.resumo) || {}).objetivos || {};
  if (objs[id] && objs[id].rotulo) return String(objs[id].rotulo);
  return id || '—';
}

const TIPOS_PECA = [
  ['auto', 'Geral / automático'],
  ['escultura', 'Escultura / figura / miniatura'],
  ['vaso', 'Vaso / decorativa oca'],
  ['caixa', 'Caixa / tampa / organizador'],
  ['funcional', 'Peça funcional / mecânica / suporte'],
  ['articulada', 'Articulada / print-in-place'],
];

function rotuloTipoPeca(valor) {
  const id = String(valor || 'auto').trim().toLowerCase();
  const item = TIPOS_PECA.find((x) => x[0] === id);
  return item ? item[1] : TIPOS_PECA[0][1];
}

function slotVazio(indice) {
  return { indice, nome: '', marca: '', cor: '', material: '' };
}

function normalizarSlotsLocais(lista) {
  const arr = Array.isArray(lista) ? lista : [];
  const saida = [];
  for (let i = 1; i <= 4; i += 1) {
    const s = arr.find((x) => Number(x && x.indice) === i) || arr[i - 1] || {};
    saida.push({
      indice: i,
      nome: String(s.nome || '').slice(0, 80),
      marca: String(s.marca || '').slice(0, 80),
      cor: String(s.cor || '').slice(0, 32),
      material: String(s.material || '').trim().toUpperCase().slice(0, 40),
    });
  }
  return saida;
}

function clonarSlots(lista) {
  return normalizarSlotsLocais(lista).map((s) => ({ ...s }));
}

function slotDoIndice(indice, slots = estado.slots) {
  return slots.find((s) => Number(s.indice) === Number(indice)) || slotVazio(Number(indice));
}

function materialValido(valor) { return ['PLA', 'PLA+', 'PETG'].includes(String(valor || '').trim().toUpperCase()); }

function migracaoIndicaImportacao() {
  const m = estado.migracao || {};
  return m && m.modo === 'migracao';
}

function textoSobreMigracao() {
  const m = estado.migracao || {};
  if (!m || m.modo !== 'migracao') return '';
  const tipo = String(m.origem_tipo || '');
  if (!tipo || tipo === '0.4.0' || tipo === '0.5.0-base') return 'Dados importados da versão 0.4.0';
  return `Dados importados de uma versão anterior (${tipo}).`;
}

/* ---------- API ---------- */

async function api(metodo, caminho, corpo, arquivo, opcoes = {}) {
  const tentativasIniciais = Math.max(1, Number(opcoes.tentativasLigacao || 1));
  const esperaInicial = Math.max(0, Number(opcoes.esperaTentativaMs || 350));
  for (let tentativa = 1; tentativa <= tentativasIniciais; tentativa += 1) {
    try {
      return await _apiUmaVez(metodo, caminho, corpo, arquivo, opcoes);
    } catch (e) {
      const semServidor = e && e.codigo === 'sem-servidor';
      if (!semServidor || tentativa >= tentativasIniciais) throw e;
      if (typeof opcoes.aoRetentar === 'function') {
        try { opcoes.aoRetentar(tentativa, tentativasIniciais); } catch (erro) { /* apenas UI */ }
      }
      await new Promise((resolver) => setTimeout(resolver, esperaInicial));
    }
  }
  throw Object.assign(new Error('Não consegui falar com o programa. O programa pode ter sido fechado ou o servidor local parou.'), { codigo: 'sem-servidor' });
}

async function _apiUmaVez(metodo, caminho, corpo, arquivo, opcoes = {}) {
  const headers = { 'X-Preparar3mf': '1' };
  let body;
  if (arquivo) {
    body = arquivo;
    headers['Content-Type'] = 'application/octet-stream';
  } else if (corpo !== undefined) {
    body = JSON.stringify(corpo);
    headers['Content-Type'] = 'application/json';
  }
  let temporizador = null;
  let controlador = null;
  if (opcoes.timeoutMs) {
    controlador = new AbortController();
    temporizador = setTimeout(() => controlador.abort(), opcoes.timeoutMs);
  }
  let resp;
  try {
    resp = await fetch(caminho, {
      method: metodo, headers, body, credentials: 'same-origin',
      signal: controlador ? controlador.signal : undefined,
    });
  } catch (e) {
    if (temporizador) clearTimeout(temporizador);
    throw Object.assign(new Error('Não consegui falar com o programa. O programa pode ter sido fechado ou o servidor local parou.'), { codigo: 'sem-servidor' });
  }
  if (temporizador) clearTimeout(temporizador);
  let dados = null;
  try { dados = await resp.json(); } catch (e) { dados = null; }
  if (!resp.ok || !dados || dados.ok === false) {
    const erro = (dados && dados.erro) || { codigo: 'resposta-invalida', mensagem: 'O programa devolveu uma resposta inválida. Nada foi alterado.' };
    if (resp.status === 401) {
      erro.codigo = erro.codigo || 'nao-autenticado';
      erro.mensagem = 'A sessão terminou. Fecha este separador e abre outra vez o programa pelo atalho.';
    }
    throw Object.assign(new Error(erro.mensagem || 'Não consegui concluir o pedido.'), {
      codigo: erro.codigo || 'erro-desconhecido', detalhes: erro.detalhes, status: resp.status,
    });
  }
  return dados;
}

/* ---------- Toast e ocupado ---------- */

let temporizadorToast = null;
function ocultarToast() {
  const t = $('#toast');
  if (t) t.classList.add('oculto');
  clearTimeout(temporizadorToast);
}

function toast(mensagem, tipo = 'ok', ms = 4800) {
  const t = $('#toast');
  if (!t) return;
  t.textContent = String(mensagem || '');
  t.classList.toggle('erro', tipo === 'erro');
  t.classList.toggle('aviso', tipo === 'aviso');
  t.classList.remove('oculto');
  clearTimeout(temporizadorToast);
  temporizadorToast = setTimeout(() => t.classList.add('oculto'), ms);
}

function ocupadoVisivel() {
  const o = $('#ocupado');
  return Boolean(o && !o.classList.contains('oculto'));
}

let focoAntesOcupado = null;

function ocupado(mostrar, texto = 'A trabalhar…') {
  const o = $('#ocupado');
  if (!o) return;
  const t = $('#ocupado-texto');
  if (t) t.textContent = texto || 'A trabalhar…';
  const jaVisivel = ocupadoVisivel();
  if (mostrar && !jaVisivel) {
    focoAntesOcupado = capturarFoco();
    o.classList.remove('oculto');
    if (!o.hasAttribute('tabindex')) o.setAttribute('tabindex', '-1');
    atualizarInert();
    try { o.focus({ preventScroll: true }); } catch (e) { /* foco opcional */ }
    return;
  }
  if (!mostrar) o.classList.add('oculto');
  atualizarInert();
  if (!mostrar) {
    if (jaVisivel) {
      const anterior = focoAntesOcupado;
      focoAntesOcupado = null;
      if (!restaurarFoco(anterior) && modalAtual) {
        const dentro = focaveis(modalAtual)[0] || (modalAtual.hasAttribute('tabindex') ? modalAtual : null);
        if (dentro) { try { dentro.focus({ preventScroll: true }); } catch (e) { /* opcional */ } }
      }
    }
    setTimeout(() => { talvezAbrirPendente(); }, 0);
  }
}

/* ---------- Diálogos e foco ---------- */

let modalAtual = null;
let focoAntesModal = null;

function interfaceBloqueada() {
  return Boolean(modalAtual) || ocupadoVisivel();
}

function atualizarInert() {
  const bloqueado = Boolean(modalAtual) || ocupadoVisivel();
  for (const el of [document.querySelector('header.topo'), $('#conteudo'), document.querySelector('footer.rodape')]) {
    if (el && 'inert' in el) el.inert = bloqueado;
  }
}

function focaveis(el) {
  return $$('a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])', el)
    .filter((n) => !n.classList.contains('oculto') && !n.closest('.oculto') && n.getClientRects().length > 0);
}

function capturarFoco(raiz = document) {
  const ativo = document.activeElement;
  if (!(ativo instanceof HTMLElement)) return null;
  if (raiz && raiz !== document && !raiz.contains(ativo)) return null;
  return { id: ativo.id || '', chave: (ativo.dataset && ativo.dataset.focoRender) || '' };
}

function localizarFoco(foco) {
  if (!foco) return null;
  const valido = (n) => Boolean(n && n.isConnected && !n.disabled && !n.closest('.oculto') && !n.closest('[inert]'));
  if (foco.id) {
    const porId = document.getElementById(foco.id);
    if (valido(porId)) return porId;
  }
  if (foco.chave) {
    const porChave = $$('[data-foco-render]').find((n) => n.dataset.focoRender === foco.chave);
    if (valido(porChave)) return porChave;
  }
  return null;
}

function restaurarFoco(foco, alternativa = null) {
  let alvo = localizarFoco(foco);
  if (!alvo && alternativa) {
    alvo = typeof alternativa === 'string' ? document.querySelector(alternativa) : alternativa;
    const valido = Boolean(alvo && alvo.isConnected && !alvo.disabled && !alvo.closest('.oculto') && !alvo.closest('[inert]'));
    if (!valido) alvo = null;
  }
  if (!alvo) return false;
  if (!alvo.matches('a[href], button, input, select, textarea, [tabindex]')) alvo.setAttribute('tabindex', '-1');
  try {
    alvo.focus({ preventScroll: true });
    return document.activeElement === alvo;
  } catch (e) {
    return false;
  }
}

function focarTituloTela(raiz, seletor = '.titulo-tela, .titulo-secao, h2, h3') {
  if (!raiz) return false;
  const titulo = raiz.querySelector(seletor) || raiz.querySelector('h2, h3');
  if (!titulo) return false;
  if (!titulo.hasAttribute('tabindex')) titulo.setAttribute('tabindex', '-1');
  try {
    titulo.focus({ preventScroll: true });
    return document.activeElement === titulo;
  } catch (e) {
    return false;
  }
}

function bloquearEdicao(el, bloquear) {
  if (!el) return;
  if ('inert' in el) el.inert = Boolean(bloquear);
  if (bloquear) el.setAttribute('aria-busy', 'true');
  else el.removeAttribute('aria-busy');
  if (el.tagName === 'TEXTAREA') {
    if (bloquear) {
      el.dataset.leituraAntes = el.readOnly ? '1' : '0';
      el.readOnly = true;
    } else if (el.dataset.leituraAntes !== undefined) {
      el.readOnly = el.dataset.leituraAntes === '1';
      delete el.dataset.leituraAntes;
    }
  }
}

function retratoCampos(el) {
  if (!el) return '';
  return JSON.stringify($$('input, textarea, select', el).map((c) => [
    c.id || c.name || '', (c.type === 'checkbox' || c.type === 'radio') ? Boolean(c.checked) : String(c.value),
  ]));
}

function abrirModal(el, opcoes = {}) {
  if (!el) return;
  if (modalAtual && modalAtual !== el) fecharModal(modalAtual, true);
  modalAtual = el;
  focoAntesModal = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  el.classList.remove('oculto');
  el.setAttribute('aria-hidden', 'false');
  document.body.classList.add('com-modal');
  atualizarInert();
  const alvo = opcoes.foco || el.querySelector('[data-foco]') || focaveis(el)[0] || el;
  setTimeout(() => { try { alvo.focus({ preventScroll: false }); } catch (e) { /* foco opcional */ } }, 0);
}

function fecharModal(el = modalAtual, semFoco = false) {
  if (!el) return;
  el.classList.add('oculto');
  el.setAttribute('aria-hidden', 'true');
  if (modalAtual === el) {
    modalAtual = null;
    document.body.classList.remove('com-modal');
  }
  atualizarInert();
  const anterior = focoAntesModal;
  focoAntesModal = null;
  if (!semFoco && anterior && anterior.isConnected) {
    try { anterior.focus({ preventScroll: true }); } catch (e) { /* sem problema */ }
  }
  if (!modalAtual && !ocupadoVisivel()) setTimeout(() => { talvezAbrirPendente(); }, 0);
}

function ligarModaisEstaticos() {
  for (const id of ['modal-erro', 'modal-confirmar', 'modal-ligacao']) {
    const overlay = document.getElementById(id);
    if (!overlay) continue;
    overlay.addEventListener('click', (ev) => {
      if (ev.target === overlay && modalAtual === overlay) {
        if (typeof overlay._cancelar === 'function') overlay._cancelar();
      }
    });
  }
}

function tratarTecladoModal(ev) {
  if (!modalAtual) return;
  if (ev.key === 'Escape') {
    if (modalAtual.dataset.esc === '1') {
      ev.preventDefault();
      if (typeof modalAtual._cancelar === 'function') modalAtual._cancelar();
      else fecharModal();
    }
    return;
  }
  if (ev.key === 'Tab') {
    const itens = focaveis(modalAtual);
    if (!itens.length) { ev.preventDefault(); return; }
    const primeiro = itens[0];
    const ultimo = itens[itens.length - 1];
    if (ev.shiftKey) {
      if (document.activeElement === primeiro || !modalAtual.contains(document.activeElement)) {
        ev.preventDefault(); ultimo.focus();
      }
    } else if (document.activeElement === ultimo || !modalAtual.contains(document.activeElement)) {
      ev.preventDefault(); primeiro.focus();
    }
  }
}

/* ---------- Erros legíveis ---------- */

function contextoErroPadrao(contexto) {
  const mapa = {
    inicial: 'Não consegui abrir o programa',
    carregar: 'Não consegui carregar o ficheiro',
    propor: 'Não consegui preparar o resumo',
    revisao: 'Não consegui concluir a revisão',
    aplicar: 'Não consegui criar o ficheiro novo',
    validar: 'Não consegui validar o ficheiro',
    abrir: 'Não consegui abrir o slicer',
    resultado: 'Não consegui concluir a operação',
    'abrir-pasta': 'Não consegui abrir a pasta',
    slots: 'Não consegui guardar os slots',
    regras: 'Não consegui guardar as regras',
    calibracoes: 'Não consegui guardar a calibração',
    ia: 'Não consegui concluir a operação de IA',
    maquina: 'Não consegui guardar a máquina',
    ligacoes: 'Não consegui concluir a ligação',
    historico: 'Não consegui carregar o histórico',
    dados: 'Não consegui carregar os dados',
    mcp: 'Não consegui responder ao pedido',
    sair: 'Não consegui encerrar o programa',
    assistente: 'Não consegui guardar a configuração',
    predefinicoes: 'Não consegui concluir a operação de predefinições',
    geral: 'Não consegui concluir a operação',
  };
  return mapa[contexto] || mapa.geral;
}

function diagnosticarErro(erro, opcoes) {
  const ctx = opcoes.contexto || 'geral';
  const codigo = erro && erro.codigo ? String(erro.codigo) : '';
  const status = erro && erro.status ? Number(erro.status) : 0;
  const servidor = erro && erro.message ? limparMensagem(erro.message) : '';
  const extra = [];
  let titulo = contextoErroPadrao(ctx);
  let texto = servidor || 'Ocorreu um problema inesperado. Nada foi impresso nem enviado para a impressora. Tenta outra vez.';
  let icone = 'erro';
  let mostrarAvancado = false;
  let avancado = opcoes.avancadoAba || null;
  let retry = typeof opcoes.tentar === 'function' ? opcoes.tentar : null;
  let acaoEspecial = null;
  let origemAvancado = opcoes.origemAvancado || null;

  if (erro && erro.detalhes && erro.detalhes.backup) {
    extra.push({ rotulo: 'Cópia de segurança', valor: String(erro.detalhes.backup) });
  }

  if (codigo === 'sem-servidor') {
    titulo = 'Não consegui falar com o programa';
    texto = 'O programa pode ter sido fechado ou o servidor local parou. Verifica se a janela do PrintPilot continua aberta e tenta de novo.';
    icone = 'erro';
  } else if (codigo === 'nao-autenticado' || status === 401) {
    titulo = 'A sessão terminou';
    texto = 'A ligação a esta janela já não é válida. Fecha este separador e abre outra vez o programa pelo atalho.';
    icone = 'aviso';
    retry = null;
    mostrarAvancado = false;
  } else if (codigo === 'confirmacao-desatualizada') {
    if (ctx === 'mcp') {
      titulo = 'O plano mudou';
      texto = 'O plano mudou desde que o pedido foi feito. Nada foi aplicado. Pede uma nova proposta ao assistente ou revê o plano no Histórico.';
    } else {
      titulo = 'O plano mudou';
      texto = 'O plano foi atualizado desde que o reviste. Nada foi criado nem alterado. Vamos mostrar-te a versão atual para confirmares de novo.';
      acaoEspecial = {
        rotulo: 'Rever plano atualizado',
        acao: async () => { await recarregarPlanoAtualizado(); },
      };
      retry = null;
    }
    icone = 'aviso';
    mostrarAvancado = false;
  } else if (codigo === 'plano-bloqueado') {
    titulo = 'O plano está bloqueado';
    texto = servidor || 'Este plano tem bloqueios e não pode ser aplicado. Volta à revisão, resolve o que está assinalado e propõe de novo.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'confirmacao-em-falta') {
    titulo = 'Falta a confirmação';
    texto = 'A alteração precisa de uma confirmação explícita. Nada foi alterado; revê e confirma outra vez.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'sem-slicer-next' || codigo === 'slicer-ausente' || codigo === 'slicer-nao-instalado') {
    if (ctx === 'abrir' || ctx === 'resultado') {
      titulo = 'Não consegui abrir o slicer';
      texto = 'O ficheiro está validado. Confirma que o slicer está instalado em Avançado > Máquina.';
      icone = 'aviso';
      mostrarAvancado = true;
      avancado = 'maquina';
      origemAvancado = origemAvancado || 'resultado';
    } else if (ctx === 'validar' || ctx === 'validacao') {
      titulo = 'Sem slicer não consigo validar';
      texto = 'O ficheiro novo foi criado, mas não foi possível validar o fatiamento sem o slicer. Por segurança, não abri o slicer. Instala-o ou indica o caminho em Avançado > Máquina e tenta validar outra vez.';
      icone = 'aviso';
      mostrarAvancado = true;
      avancado = 'maquina';
      origemAvancado = origemAvancado || 'resultado';
    } else if (ctx === 'maquina' || ctx === 'assistente') {
      titulo = 'Não encontrei o slicer nesse caminho';
      texto = servidor || 'Confirma que escolheste o executável do slicer e tenta outra vez.';
      icone = 'aviso';
      retry = null;
    } else {
      titulo = 'slicer não encontrado';
      texto = servidor || 'O slicer não está instalado ou não foi encontrado neste computador. Podes indicar o caminho em Avançado > Máquina.';
      icone = 'aviso';
      mostrarAvancado = true;
      avancado = 'maquina';
    }
  } else if (codigo === 'slicer-crash' || codigo === 'slicer-crash-prevenido') {
    titulo = 'O slicer fechou inesperadamente';
    texto = codigo === 'slicer-crash-prevenido'
      ? 'O fatiamento de teste foi evitado por segurança: este 3MF tem muitos tabuleiros/instâncias de outra marca e o slicer de destino pode fechar ao carregá-lo. O 3MF preparado não foi alterado, o original fica intacto e nada foi impresso nem enviado para a impressora. Abre o 3MF manualmente no slicer para confirmar.'
      : 'O Anycubic Slicer Next fechou durante o fatiamento. Nada foi impresso nem enviado para a impressora e o original não foi alterado. Isto costuma acontecer em 3MF com vários tabuleiros/peças de outra marca. Podes tentar outra vez, abrir o 3MF manualmente no slicer ou reportar o erro; o detalhe técnico fica guardado no resultado.';
    icone = 'aviso';
    mostrarAvancado = true;
    avancado = 'maquina';
  } else if (codigo === 'slicer-nao-encontrado') {
    titulo = 'Não encontrei o slicer nesse caminho';
    texto = servidor || 'Confirma que escolheste o executável do slicer e tenta outra vez.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'validacao-fatiamento-falhou' || codigo === 'validacao-estrutural-falhou') {
    titulo = 'A validação não permite abrir';
    texto = 'O fatiamento local de teste não passou, por isso não abri o slicer. Volta a validar depois de reveres os detalhes do resultado.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'validacao-em-falta' || codigo === 'validacao-de-outro-plano') {
    titulo = 'Falta validar o ficheiro';
    texto = servidor || 'Este ficheiro ainda não tem uma validação válida. Valida-o antes de abrir o slicer.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'saida-alterada-desde-validar') {
    titulo = 'O ficheiro mudou depois de ser validado';
    texto = 'Por segurança, o slicer não foi aberto. Volta a validar o mesmo ficheiro antes de abrir.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'ia-sem-chave') {
    titulo = 'Falta a chave da IA';
    texto = 'Cola a chave do fornecedor escolhido e tenta outra vez. Também podes continuar só com as regras.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'ia-sem-modelo') {
    titulo = 'Falta o modelo de IA';
    texto = 'Indica o modelo do fornecedor em Avançado > IA e tenta outra vez.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'ia-fornecedor-invalido') {
    titulo = 'Fornecedor de IA não suportado';
    texto = 'Escolhe um fornecedor suportado em Avançado > IA (API ou LLM local).';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'ia-url-invalida') {
    titulo = 'URL do servidor local inválida';
    texto = servidor || 'Usa uma URL http:// ou https:// para localhost ou um endereço IP da rede privada, sem parâmetros. Ex.: http://127.0.0.1:11434/v1.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'ia-teste-falhou') {
    titulo = 'Não consegui confirmar a ligação à IA';
    texto = servidor || 'Confirma a chave (se for necessária), o fornecedor, o endereço e a ligação e tenta outra vez.';
    icone = 'aviso';
    retry = null;
  } else if (codigo === 'confirmar-mudanca-bobina') {
    titulo = 'A bobina mudou';
    texto = servidor || 'A calibração existente está ligada a outra bobina. Marca a confirmação de mudança de bobina e guarda outra vez.';
    icone = 'aviso';
    retry = null;
  } else if (erro && erro.detalhes && typeof erro.detalhes === 'object'
             && erro.detalhes.reparacao_local_falhou === true
             && (ctx === 'aplicar' || ctx === 'revisao')) {
    // A reparação local falhou de forma controlada (a malha original ficou
    // intacta). Em vez de um beco sem saída, oferece continuar sem reparar as
    // peças em causa e seguir com o 3MF original pronto para o slicer.
    titulo = 'A reparação local não alterou a malha';
    texto = 'O ficheiro original ficou intacto: a reparação local não conseguiu deixar a(s) peça(s) em causa válida(s). '
      + 'Podes continuar sem as reparar: o ficheiro novo é criado com a malha original dessas peças intacta e pronto '
      + 'para abrir no slicer, que pode tentar repará-las (ou corrigi-las em CAD).';
    icone = 'aviso';
    retry = null;
    const pecasEmCausa = Array.isArray(erro.detalhes.pecas) ? erro.detalhes.pecas : [];
    if (pecasEmCausa.length) {
      const nomes = pecasEmCausa.map((p) => String((p && (p.nome || p.objeto || p.id)) || '')).filter(Boolean);
      if (nomes.length) extra.push({ rotulo: 'Peças em causa', valor: nomes.join(', ') });
    }
    if (erro.detalhes.continuar_sem_reparar === true && ctx === 'aplicar') {
      acaoEspecial = {
        rotulo: 'Continuar sem reparar e abrir no slicer',
        acao: async () => { await continuarSemReparar(erro, opcoes); },
      };
    }
  } else if (codigo === 'nao-consegui-abrir-pasta' || codigo === 'pasta-inexistente' || codigo === 'fora-das-saidas' || ctx === 'abrir-pasta') {
    titulo = 'Não consegui abrir a pasta';
    texto = 'O Explorador de Ficheiros não abriu a pasta. Tenta outra vez; se continuar, abre-a manualmente.';
    if (opcoes.caminho) extra.push({ rotulo: 'Caminho', valor: String(opcoes.caminho) });
    icone = 'aviso';
  } else if (ctx === 'ligacoes') {
    titulo = codigo === 'mcp-ausente' ? 'A ligação não está disponível' : 'Não consegui concluir a ligação';
    texto = servidor || 'A ligação não foi concluída. Nada foi enviado para a impressora. revê o estado abaixo e tenta outra vez.';
    icone = 'erro';
  } else if (codigo === 'mcp-ausente') {
    titulo = 'A ligação não está disponível';
    texto = servidor || 'Não encontrei o executável do servidor MCP ao lado do programa. Extrai o pacote completo e tenta outra vez.';
    icone = 'aviso';
  } else if (codigo === 'sair') {
    titulo = 'Não consegui encerrar o programa';
    texto = 'O servidor local não confirmou o encerramento. Tenta outra vez; se a janela já não responder, fecha-a normalmente.';
    icone = 'aviso';
  }

  if (opcoes.mensagemExtra) extra.push({ rotulo: opcoes.mensagemExtra.rotulo || 'Nota', valor: String(opcoes.mensagemExtra.valor || '') });

  if (opcoes.titulo) titulo = opcoes.titulo;
  if (opcoes.texto) texto = opcoes.texto;
  if (opcoes.icone) icone = opcoes.icone;
  if (opcoes.mostrarAvancado === true && opcoes.avancadoAba) {
    mostrarAvancado = true;
    avancado = opcoes.avancadoAba;
  }
  if (opcoes.origemAvancado) origemAvancado = opcoes.origemAvancado;
  if (typeof opcoes.tentar === 'function') retry = opcoes.tentar;

  return { titulo, texto, icone, extra, mostrarAvancado, avancado, origemAvancado, retry, acaoEspecial };
}

function mostrarErro(erro, opcoes = {}) {
  const ctx = opcoes.contexto || 'geral';
  const d = diagnosticarErro(erro, opcoes);
  const modal = $('#modal-erro');
  const caixa = $('#modal-erro-caixa');
  if (!modal || !caixa) return;
  limpar(caixa);

  const onClose = typeof opcoes.aoFechar === 'function' ? opcoes.aoFechar : null;
  let fechado = false;
  const fecharAcao = () => {
    if (fechado) return;
    fechado = true;
    fecharModal(modal);
    if (onClose) onClose();
  };

  const btnX = h('button', { class: 'modal-fechar', type: 'button', 'aria-label': 'Fechar', title: 'Fechar' }, '×');
  btnX.addEventListener('click', fecharAcao);
  caixa.append(btnX);

  const simbolo = d.icone === 'aviso' ? '!' : '×';
  caixa.append(h('div', { class: `modal-icone ${d.icone === 'aviso' ? 'aviso' : ''}`, 'aria-hidden': 'true' }, simbolo));
  caixa.append(h('h2', { class: 'modal-titulo', id: 'erro-titulo' }, d.titulo));
  caixa.append(h('p', { class: 'modal-texto' }, d.texto));
  for (const ex of d.extra) {
    caixa.append(h('div', { class: 'modal-extra' }, h('strong', {}, ex.rotulo), h('div', { class: 'caminho' }, ex.valor)));
  }

  const rodapeAcoes = h('div', { class: 'modal-acoes' });
  const adicionarBotao = (rotulo, classe, acao, foco = false, asyncAcao = false) => {
    const b = h('button', { class: `btn ${classe}`, type: 'button' }, rotulo);
    if (foco) b.setAttribute('data-foco', '1');
    b.addEventListener('click', async () => {
      if (asyncAcao) {
        fecharModal(modal);
        try { await acao(); } catch (e) { mostrarErro(e, { contexto: ctx }); }
      } else {
        acao();
      }
    });
    rodapeAcoes.append(b);
    return b;
  };

  const temPrimaria = Boolean(d.acaoEspecial || d.retry);
  if (temPrimaria) {
    adicionarBotao('Fechar', 'btn-secundario', fecharAcao);
    if (d.mostrarAvancado && d.avancado) {
      adicionarBotao('Avançado', 'btn-secundario', () => {
        fecharModal(modal);
        abrirAvancado(d.avancado, { origem: d.origemAvancado });
      });
    }
    if (d.acaoEspecial) {
      adicionarBotao(d.acaoEspecial.rotulo, 'btn-primario', d.acaoEspecial.acao, true, true);
    } else if (d.retry) {
      adicionarBotao(opcoes.retryLabel || 'Tentar de novo', 'btn-primario', d.retry, true, true);
    }
  } else {
    if (d.mostrarAvancado && d.avancado) {
      adicionarBotao('Avançado', 'btn-secundario', () => {
        fecharModal(modal);
        abrirAvancado(d.avancado, { origem: d.origemAvancado });
      });
    }
    adicionarBotao('Fechar', d.mostrarAvancado ? 'btn-secundario' : 'btn-primario', fecharAcao, true);
  }
  // 0.9.0 Fase 2: em contextos de falha (servidor, ficheiro corrompido, erro
  // inesperado) oferece um botão direto para exportar o diagnóstico.
  if (ctx !== 'validacao' && ctx !== 'confirmacao' && ctx !== 'abrir-pasta') {
    adicionarBotao('Exportar diagnóstico', 'btn-secundario', async () => {
      try {
        const r = await api('POST', '/api/diagnostico/exportar', {}, undefined, { timeoutMs: 60000 });
        if (r && r.ok) toast(`Diagnóstico guardado em ${r.ficheiro || ''}.`, 'ok', 6000);
        else toast((r && r.mensagem) || 'Não foi possível exportar o diagnóstico.', 'aviso', 5000);
      } catch (e) {
        toast('Não foi possível exportar o diagnóstico agora.', 'aviso', 5000);
      }
    }, false, true);
  }
  caixa.append(rodapeAcoes);
  modal._cancelar = fecharAcao;
  abrirModal(modal);
  const foco = caixa.querySelector('[data-foco]') || btnX;
  setTimeout(() => { try { foco.focus({ preventScroll: false }); } catch (e) { /* foco opcional */ } }, 0);
}

/* ---------- Confirmação genérica ---------- */

function pedirConfirmacao(opcoes = {}) {
  return new Promise((resolve) => {
    const modal = $('#modal-confirmar');
    const caixa = $('#modal-confirmar-caixa');
    if (!modal || !caixa) { resolve(false); return; }
    limpar(caixa);
    let resolvido = false;
    const concluir = (valor) => {
      if (resolvido) return;
      resolvido = true;
      modal._cancelar = null;
      fecharModal(modal);
      resolve(valor);
    };
    const btnX = h('button', { class: 'modal-fechar', type: 'button', 'aria-label': 'Fechar', title: 'Fechar' }, '×');
    btnX.addEventListener('click', () => concluir(false));
    caixa.append(btnX);
    if (opcoes.icone) {
      caixa.append(h('div', { class: `modal-icone ${opcoes.icone === 'aviso' ? 'aviso' : ''}`, 'aria-hidden': 'true' }, opcoes.icone === 'aviso' ? '!' : '?'));
    }
    caixa.append(h('h2', { class: 'modal-titulo', id: 'confirmar-titulo' }, opcoes.titulo || 'Confirmar'));
    for (const p of (Array.isArray(opcoes.paragrafos) ? opcoes.paragrafos : [opcoes.mensagem || ''])) {
      if (p) caixa.append(h('p', { class: 'modal-texto' }, p));
    }
    if (Array.isArray(opcoes.lista) && opcoes.lista.length) {
      caixa.append(h('ul', { class: 'modal-lista' }, opcoes.lista.map((x) => h('li', {}, x))));
    }
    if (opcoes.extra) {
      caixa.append(h('div', { class: 'modal-extra' }, h('strong', {}, opcoes.extra.rotulo || 'Nota'), h('div', { class: 'caminho' }, opcoes.extra.valor)));
    }
    const acoes = h('div', { class: 'modal-acoes' });
    const btnCancelar = h('button', { class: 'btn btn-secundario', type: 'button', 'data-foco': '1' }, opcoes.cancelar || 'Cancelar');
    btnCancelar.addEventListener('click', () => concluir(false));
    const btnConfirmar = h('button', { class: `btn ${opcoes.perigo ? 'btn-perigo-solido' : 'btn-primario'}`, type: 'button' }, opcoes.confirmar || 'Confirmar');
    btnConfirmar.addEventListener('click', () => concluir(true));
    acoes.append(btnCancelar, btnConfirmar);
    caixa.append(acoes);
    modal._cancelar = () => concluir(false);
    abrirModal(modal, { foco: btnCancelar });
  });
}

/* ---------- Navegação entre ecrãs ---------- */

const TITULOS_ECRA = {
  assistente: 'Configuração inicial',
  inicio: 'Início',
  revisao: 'Rever resumo',
  resultado: 'Resultado',
  lote: 'Preparação em lote',
  avancado: 'Avançado',
};

function mostrarTela(nome) {
  ocultarToast();
  const telaAnterior = estado.tela;
  estado.tela = nome;
  for (const secao of $$('.tela')) {
    secao.classList.toggle('oculto', secao.id !== `tela-${nome}`);
  }
  const btnAvancado = $('#btn-avancado');
  if (btnAvancado) btnAvancado.setAttribute('aria-pressed', nome === 'avancado' ? 'true' : 'false');
  const btnLote = $('#btn-lote');
  if (btnLote) btnLote.setAttribute('aria-pressed', nome === 'lote' ? 'true' : 'false');
  if (nome !== 'carregando') window.scrollTo({ top: 0, behavior: 'auto' });
  const anuncio = $('#anuncio');
  if (anuncio && TITULOS_ECRA[nome]) anuncio.textContent = `Ecrã: ${TITULOS_ECRA[nome]}`;
  atualizarTituloDocumento();
  if (nome !== 'carregando' && telaAnterior !== nome && !interfaceBloqueada()) {
    const secao = document.getElementById(`tela-${nome}`);
    if (secao && !secao.classList.contains('oculto')) focarTituloTela(secao);
  }
}

function atualizarTituloDocumento() {
  const mapa = {
    assistente: 'Configuração inicial', inicio: 'Início', revisao: 'Rever resumo', resultado: 'Resultado',
    lote: 'Preparação em lote', avancado: 'Avançado',
  };
  document.title = mapa[estado.tela] ? `${mapa[estado.tela]} · PrintPilot` : 'PrintPilot';
}

function ajustarObjetivoSeNecessario() {
  const objs = (estado.regras && estado.regras.resumo && estado.regras.resumo.objetivos) || {};
  const ids = Object.keys(objs);
  if (ids.length && !ids.includes(estado.objetivo)) {
    if (ids.includes('equilibrado')) estado.objetivo = 'equilibrado';
    else estado.objetivo = ids[0];
  }
}

function irParaInicio() {
  limparAvisoInicio();
  ajustarObjetivoSeNecessario();
  mostrarTela('inicio');
  renderInicio();
}

/* ---------- Cabeçalho ---------- */

async function acaoAbrirPastaDados() {
  const botao = $('#btn-abrir-pasta');
  if (botao.disabled) return;
  botao.disabled = true;
  botao.setAttribute('aria-busy', 'true');
  try {
    const r = await api('POST', '/api/abrir-pasta', { tipo: 'dados' });
    toast(r && r.caminho ? 'Pasta de dados aberta.' : 'Pasta de dados aberta.');
  } catch (e) {
    mostrarErro(e, { contexto: 'abrir-pasta', caminho: estado.saude && estado.saude.dados_dir, tentar: acaoAbrirPastaDados });
  } finally {
    botao.disabled = false;
    botao.removeAttribute('aria-busy');
  }
}

async function acaoSair() {
  if (estado.encerrando) return;
  const botao = $('#btn-sair');
  if (botao) { botao.disabled = true; botao.setAttribute('aria-busy', 'true'); }
  try {
    await api('POST', '/api/sair', {});
    estado.encerrando = true;
    pararPolling();
    mostrarEcraFinal();
  } catch (e) {
    if (botao) { botao.disabled = false; botao.removeAttribute('aria-busy'); }
    mostrarErro(e, { contexto: 'sair', tentar: acaoSair });
  }
}

function mostrarEcraFinal() {
  const final = $('#ecra-final');
  if (!final) return;
  final.classList.remove('oculto');
  final.setAttribute('aria-hidden', 'false');
  modalAtual = final;
  focoAntesModal = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  final.dataset.esc = '0';
  document.body.classList.add('com-modal');
  atualizarInert();
  const btn = $('#btn-fechar-janela');
  setTimeout(() => { try { btn && btn.focus({ preventScroll: false }); } catch (e) { /* opcional */ } }, 0);
  setTimeout(() => {
    try { window.close(); } catch (e) { /* o browser pode impedir */ }
  }, 350);
}

function ligarAcoesFixas() {
  ligarControlosAparencia();
  const btnPasta = $('#btn-abrir-pasta');
  if (btnPasta) btnPasta.addEventListener('click', acaoAbrirPastaDados);
  const btnAv = $('#btn-avancado');
  if (btnAv) btnAv.addEventListener('click', () => abrirAvancado(estado.avancado.aba || 'slots'));
  const btnLote = $('#btn-lote');
  if (btnLote) btnLote.addEventListener('click', abrirLote);
  const btnSair = $('#btn-sair');
  if (btnSair) btnSair.addEventListener('click', acaoSair);
  const btnFechar = $('#btn-fechar-janela');
  if (btnFechar) btnFechar.addEventListener('click', () => {
    try { window.close(); } catch (e) { /* ignorar */ }
    setTimeout(() => {
      const msg = $('#final-mensagem');
      if (msg) msg.textContent = 'O browser não fechou o separador automaticamente. Fecha-o no separador do browser; o servidor local já parou.';
    }, 350);
  });
  const btnRever = $('#btn-rever');
  if (btnRever) btnRever.addEventListener('click', reverResumo);
  const zona = $('#zona-ficheiro');
  const input = $('#ficheiro');
  if (zona && input) {
    zona.addEventListener('click', () => input.click());
    for (const evt of ['dragenter', 'dragover']) {
      zona.addEventListener(evt, (ev) => {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
        zona.classList.add('arrastar');
      });
    }
    for (const evt of ['dragleave', 'dragend']) {
      zona.addEventListener(evt, (ev) => {
        if (evt === 'dragleave' && zona.contains(ev.relatedTarget)) return;
        zona.classList.remove('arrastar');
      });
    }
    zona.addEventListener('drop', (ev) => {
      ev.preventDefault();
      zona.classList.remove('arrastar');
      const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0];
      if (f) receberFicheiro(f);
    });
    input.addEventListener('change', () => {
      const f = input.files && input.files[0];
      input.value = '';
      if (f) receberFicheiro(f);
    });
  }
  const mais = $('#mais-objetivos');
  if (mais) mais.addEventListener('toggle', () => { estado.maisObjetivosAberto = mais.open; });
  const selTipo = $('#tipo-peca');
  if (selTipo) selTipo.addEventListener('change', () => { estado.tipoPeca = selTipo.value || 'auto'; });
  const inNota = $('#nota-utilizador');
  if (inNota) inNota.addEventListener('input', () => { estado.notaUtilizador = inNota.value || ''; });
  window.addEventListener('dragover', (ev) => {
    if (ev.dataTransfer && Array.from(ev.dataTransfer.types || []).includes('Files')) ev.preventDefault();
  });
  window.addEventListener('drop', (ev) => {
    if (ev.target && ev.target.closest && ev.target.closest('#zona-ficheiro')) return;
    if (ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files.length) ev.preventDefault();
  });
  document.addEventListener('keydown', tratarTecladoModal);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) pollPendentes(); });
}

/* ---------- Arranque ---------- */

async function iniciar() {
  if (estado.iniciado) return;
  estado.iniciado = true;
  ligarModaisEstaticos();
  ligarAcoesFixas();
  await carregarInicial();
}

/* Retry de arranque a frio: até ~8 tentativas a 450 ms (≈ 3,2–4 s no total).
   Cobre todos os pedidos do carregamento inicial, incluindo /api/aparencia,
   /api/migracao e o painel lateral (/api/planos). Durante as tentativas a UI
   mostra um estado calmo de ligação; o erro só surge depois de esgotar. */
const ARRANQUE_TENTATIVAS = 8;
const ARRANQUE_ESPERA_MS = 450;

function opcoesLigacaoInicial(aoRetentar) {
  return {
    timeoutMs: 15000,
    tentativasLigacao: ARRANQUE_TENTATIVAS,
    esperaTentativaMs: ARRANQUE_ESPERA_MS,
    aoRetentar: typeof aoRetentar === 'function' ? aoRetentar : null,
  };
}

async function carregarInicial() {
  estado.inicialGeracao += 1;
  const geracao = estado.inicialGeracao;
  estado.carregandoInicial = true;
  estado.tela = 'carregando';
  for (const secao of $$('.tela')) secao.classList.toggle('oculto', secao.id !== 'tela-carregando');
  renderCarregando();
  try {
    const ligacao = opcoesLigacaoInicial(() => {
      if (estado.inicialGeracao === geracao) renderLigacaoInicial();
    });
    const [saude, assistente, ia, slots, regras, calib, aparencia, predefinicoes] = await Promise.all([
      api('GET', '/api/saude', undefined, undefined, ligacao),
      api('GET', '/api/assistente', undefined, undefined, ligacao),
      api('GET', '/api/ia/config', undefined, undefined, ligacao),
      api('GET', '/api/slots', undefined, undefined, ligacao),
      api('GET', '/api/regras', undefined, undefined, ligacao),
      api('GET', '/api/calibracoes', undefined, undefined, ligacao),
      api('GET', '/api/aparencia', undefined, undefined, ligacao).catch(() => null),
      api('GET', '/api/predefinicoes', undefined, undefined, ligacao).catch((e) => ({ _erro: e })),
    ]);
    estado.saude = saude;
    estado.assistente = assistente;
    estado.ia = ia.config || {};
    estado.slots = normalizarSlotsLocais(slots.slots);
    aplicarPredefinicoesCarregadas(predefinicoes);
    if (predefinicoes && predefinicoes._erro) {
      // O ficheiro de predefinições pode estar corrompido: o resto do programa
      // continua a abrir, mas o bloco mostra o erro e não inventa lista vazia.
      estado.predefinicoesErro = limparMensagem(predefinicoes._erro && predefinicoes._erro.message)
        || 'Não consegui carregar as predefinições. Nada foi alterado.';
    }
    estado.regras = regras;
    estado.calib = calib;
    estado.aparencia = aplicarAparenciaLocal((aparencia && aparencia.aparencia) || (assistente && assistente.assistente) || {});
    estado.objetivo = 'equilibrado';
    estado.migracao = {};
    try {
      const mig = await api('GET', '/api/migracao', undefined, undefined, ligacao);
      estado.migracao = (mig && mig.migracao) || {};
    } catch (e) { /* a nota de migração é acessória */ }
    const versao = $('#rodape-versao');
    if (versao) versao.textContent = `PrintPilot ${saude.versao || '0.9.2'}`;
    ajustarObjetivoSeNecessario();
    estado.wizard = { iniciado: false, passo: 1 };
    if (!assistenteConcluido()) iniciarWizard(1);
    else irParaInicio();
    estado.pollAtivo = true;
    agendarPoll(900);
    verificarAtualizacoesAoIniciar();
    estado.carregandoInicial = false;
  } catch (e) {
    estado.carregandoInicial = false;
    renderFalhaCarregamento(e);
  }
}

/* ---------- Atualizações (0.9.0 Fase 2) ---------- */

let _atualizacaoEmCurso = false;

function _versaoTupla(v) {
  const nums = String(v || '').match(/\\d+/g) || [];
  return nums.slice(0, 6).map((n) => parseInt(n, 10));
}

function _haAtualizacao(info) {
  if (!info || !info.ha_atualizacao || !info.mais_recente) return false;
  const atual = _versaoTupla(info.versao_atual || '');
  const nova = _versaoTupla(info.mais_recente);
  for (let i = 0; i < Math.max(atual.length, nova.length); i += 1) {
    const a = atual[i] || 0;
    const b = nova[i] || 0;
    if (b > a) return true;
    if (b < a) return false;
  }
  return false;
}

async function verificarAtualizacoesAoIniciar() {
  try {
    const cfg = (estado.assistente && estado.assistente.assistente) || {};
    if (cfg.verificar_atualizacoes === false) return;
    const resp = await api('GET', '/api/atualizacoes', undefined, undefined, { timeoutMs: 20000 });
    const info = (resp && resp.atualizacoes) || {};
    estado.atualizacoes = info;
    if (_haAtualizacao(info)) mostrarBarraAtualizacao(info);
  } catch (e) {
    /* Falha silenciosa no arranque: offline ou GitHub sem resposta não bloqueia. */
  }
}

function mostrarBarraAtualizacao(info) {
  const barra = $('#barra-atualizacao');
  if (!barra || !_haAtualizacao(info)) return;
  const titulo = $('#barra-atualizacao-titulo');
  const resumo = $('#barra-atualizacao-resumo');
  if (titulo) titulo.textContent = `PrintPilot ${info.mais_recente} disponível`;
  if (resumo) resumo.textContent = info.resumo || info.titulo || 'Há uma versão nova disponível.';
  barra.classList.remove('oculto');
  const btnDescarregar = $('#btn-atualizacao-descarregar');
  if (btnDescarregar) {
    btnDescarregar.disabled = false;
    btnDescarregar.onclick = async () => {
      if (_atualizacaoEmCurso) return;
      _atualizacaoEmCurso = true;
      btnDescarregar.disabled = true;
      toast('A descarregar o pacote certo para este sistema e a confirmar o SHA-256…', 'info', 5000);
      try {
        const r = await api('POST', '/api/atualizacoes/descarregar', {}, undefined, { timeoutMs: 300000 });
        const res = (r && r.resultado) || {};
        if (res.ok) {
          toast(`Pacote guardado em ${res.pasta || ''}. ${res.mensagem || ''}`, 'ok', 9000);
        } else {
          toast(res.mensagem || 'Não foi possível descarregar a atualização.', 'aviso', 8000);
        }
      } catch (e) {
        toast('Não foi possível descarregar a atualização agora. Tenta novamente mais tarde.', 'aviso', 7000);
      } finally {
        _atualizacaoEmCurso = false;
        if (btnDescarregar.isConnected) btnDescarregar.disabled = false;
      }
    };
  }
  const btnFechar = $('#btn-atualizacao-fechar');
  if (btnFechar) btnFechar.onclick = () => barra.classList.add('oculto');
}

function renderCarregando() {
  const caixa = $('#carregando-caixa');
  if (!caixa) return;
  limpar(caixa);
  caixa.className = 'carregando-caixa';
  caixa.removeAttribute('data-estado-ligacao');
  caixa.removeAttribute('role');
  caixa.removeAttribute('aria-live');
  caixa.append(h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('p', {}, 'A preparar o teu espaço…'));
}

/* Estado calmo enquanto o servidor local acaba de arrancar (retry inicial). */
function renderLigacaoInicial() {
  const caixa = $('#carregando-caixa');
  if (!caixa || !estado.carregandoInicial) return;
  if (caixa.getAttribute('data-estado-ligacao') === '1') return;
  limpar(caixa);
  caixa.className = 'carregando-caixa carregando-ligacao';
  caixa.setAttribute('data-estado-ligacao', '1');
  caixa.setAttribute('role', 'status');
  caixa.setAttribute('aria-live', 'polite');
  caixa.append(
    h('span', { class: 'spinner', 'aria-hidden': 'true' }),
    h('p', {}, 'A ligar ao PrintPilot…'),
    h('p', { class: 'nota' }, 'A aguardar que o servidor local fique pronto. Isto pode levar alguns segundos.'),
  );
}

function renderFalhaCarregamento(erro) {
  const caixa = $('#carregando-caixa');
  if (!caixa) return;
  limpar(caixa);
  caixa.className = 'carregando-caixa falha-carregamento';
  const d = diagnosticarErro(erro, { contexto: 'inicial' });
  caixa.append(
    h('div', { class: 'modal-icone erro', 'aria-hidden': 'true' }, '×'),
    h('div', { class: 'falha-texto' },
      h('h2', { class: 'modal-titulo' }, d.titulo),
      h('p', { class: 'modal-texto' }, d.texto)));
  const btn = h('button', { class: 'btn btn-primario', type: 'button' }, 'Tentar de novo');
  btn.addEventListener('click', carregarInicial);
  const btnDiag = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Exportar diagnóstico');
  btnDiag.addEventListener('click', async () => {
    try {
      const r = await api('POST', '/api/diagnostico/exportar', {}, undefined, { timeoutMs: 60000 });
      if (r && r.ok) alert(`Diagnóstico guardado em ${r.ficheiro || ''}. Envia esse ficheiro para o suporte.`);
      else alert((r && r.mensagem) || 'Não foi possível exportar o diagnóstico.');
    } catch (e) {
      alert('Não foi possível exportar o diagnóstico agora. Abre Avançado > Dados e tenta novamente.');
    }
  });
  caixa.append(h('div', { class: 'acoes' }, btn, btnDiag));
}

/* ---------- Início ---------- */

function limparAvisoInicio() {
  const aviso = $('#inicio-aviso');
  if (!aviso) return;
  limpar(aviso);
  aviso.className = 'painel-aviso oculto';
}

function mostrarAvisoInicio(titulo, texto, tipo = 'erro') {
  const aviso = $('#inicio-aviso');
  if (!aviso) return;
  limpar(aviso);
  const classes = ['painel-aviso'];
  if (tipo === 'aviso') classes.push('aviso');
  else if (tipo === 'info') classes.push('info');
  aviso.className = classes.join(' ');
  if (titulo) aviso.append(h('strong', {}, titulo));
  aviso.append(h('p', {}, texto));
}

function receberFicheiro(f) {
  if (!f) return;
  const nome = String(f.name || '');
  const ext = nome.includes('.') ? nome.slice(nome.lastIndexOf('.')).toLowerCase() : '';
  if (ext !== '.3mf' && ext !== '.stl') {
    mostrarAvisoInicio('Formato não suportado', 'Só consigo preparar ficheiros .3mf ou .stl. Escolhe um desses.');
    return;
  }
  if (!f.size) {
    mostrarAvisoInicio('O ficheiro está vazio', 'Escolhe outro ficheiro .3mf ou .stl.');
    return;
  }
  if (f.size > MAX_FICHEIRO) {
    mostrarAvisoInicio('O ficheiro é demasiado grande', `O limite é de 512 MB. Este ficheiro tem ${fmtBytes(f.size)}.`);
    return;
  }
  estado.arquivo = f;
  estado.trabalho = null;
  estado.plano = null;
  estado.abertoAgora = false;
  limparAvisoInicio();
  renderRetomar();
  renderFicheiroEscolhido();
  renderContextoInicio();
  const btn = $('#btn-rever');
  if (btn) btn.disabled = false;
}

function abrirSeletorFicheiro() {
  const input = $('#ficheiro');
  if (input) input.click();
}

function renderFicheiroEscolhido() {
  const raiz = $('#ficheiro-escolhido');
  if (!raiz) return;
  limpar(raiz);
  const f = estado.arquivo;
  if (!f) return;
  const ext = String(f.name || '').toLowerCase().endsWith('.stl') ? 'STL' : '3MF';
  const trocar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Trocar');
  trocar.addEventListener('click', abrirSeletorFicheiro);
  raiz.append(h('div', { class: 'ficheiro-cartao' },
    h('span', { class: 'ficheiro-icone', 'aria-hidden': 'true' }, ext),
    h('div', { class: 'ficheiro-dados' },
      h('div', { class: 'sobretitulo', style: { margin: '0 0 2px', fontSize: '10.5px' } }, 'Ficheiro escolhido'),
      h('div', { class: 'ficheiro-nome' }, f.name),
      h('div', { class: 'ficheiro-meta' }, `${ext} · ${fmtBytes(f.size)} · o original fica intacto`)),
    trocar));
  const zona = $('#zona-ficheiro');
  if (zona) {
    const forte = zona.querySelector('.zona-ficheiro-forte');
    const fraco = zona.querySelector('.zona-ficheiro-fraco');
    if (forte) forte.textContent = 'Larga outro ficheiro ou clica para trocar';
    if (fraco) fraco.textContent = '3MF ou STL';
  }
}

function renderRetomar() {
  const raiz = $('#inicio-retomar');
  if (!raiz) return;
  limpar(raiz);
  const p = estado.plano;
  if (!p || !p.aplicado_em || !p.saida_3mf) return;
  const valido = Boolean(p.validacao && p.validacao.valido === true);
  const texto = valido
    ? 'Tens um ficheiro validado pronto para abrir no slicer.'
    : 'Tens um ficheiro criado à espera de validação.';
  const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Ver resultado');
  btn.addEventListener('click', irParaResultadoAtual);
  raiz.append(h('div', { class: 'retomar', role: 'status' },
    h('p', {}, h('strong', {}, 'Preparação em pausa'), texto),
    btn));
}

function renderContextoInicio() {
  const alvo = $('#inicio-contexto');
  if (!alvo) return;
  limpar(alvo);
  const bico = fmtNum(Number(bicoAssistente()), 2);
  alvo.append('Bico ', h('strong', {}, `${bico} mm`), ' · ', h('strong', {}, iaAtiva() ? 'IA ativa' : 'Só regras'), '. Podes mudar em Avançado.');
  const btn = $('#btn-rever');
  if (btn) btn.disabled = !estado.arquivo || estado.aPreparar;
}

/* ---------- Inicio: painel lateral de estado (v0.9.1) ---------- */

function cartaoLateral(titulo, iconeNome, corpo) {
  return [
    h('div', { class: 'lateral-cabeca' },
      h('span', { class: 'lateral-icone', 'aria-hidden': 'true' }, icone(iconeNome)),
      h('h3', {}, titulo)),
    corpo,
  ];
}

function renderLateralImpressora() {
  const alvo = $('#lateral-impressora');
  if (!alvo) return;
  limpar(alvo);
  const det = (estado.assistente && estado.assistente.deteccao) || {};
  const mesa = det.mesa && typeof det.mesa === 'object' ? det.mesa : {};
  const slicer = det.slicer && typeof det.slicer === 'object' ? det.slicer : {};
  const slicerNome = String(slicer.slicer_nome || det.slicer_nome || 'Slicer');
  const slicerVersao = String(slicer.versao || '').trim();
  const slicerDetetado = Boolean(slicer.slicer_instalado || (slicer.exe && slicer.exe_existe));
  const bico = fmtNum(Number(bicoAssistente()), 2);
  let mesaTxt = '—';
  if (mesa.disponivel) {
    mesaTxt = `${fmtNum(Number(mesa.x_mm), 0)} × ${fmtNum(Number(mesa.y_mm), 0)} × ${fmtNum(Number(mesa.z_mm), 0)} mm`;
  }
  const lista = h('ul', { class: 'lateral-lista' },
    h('li', { class: 'lateral-linha' },
      h('span', {}, 'Tamanho real da mesa'),
      h('strong', { class: 'medida', id: 'lateral-mesa' }, mesa.disponivel ? mesaTxt : 'Não confirmado')),
    h('li', { class: 'lateral-linha' },
      h('span', {}, 'Bico'),
      h('strong', { class: 'medida' }, `${bico} mm`)),
    h('li', { class: 'lateral-linha' },
      h('span', {}, 'Slicer detetado'),
      h('strong', { id: 'lateral-slicer' },
        slicerDetetado ? `${slicerNome}${slicerVersao ? ' ' + slicerVersao : ''}` : 'Não encontrado')));
  const corpo = h('div', {},
    h('p', { class: 'lateral-impressora-nome', id: 'lateral-impressora-nome' }, rotuloImpressoraAtual()),
    lista,
    !mesa.disponivel ? h('p', { class: 'lateral-nota' }, 'O tamanho da mesa não está declarado no perfil oficial; não invento valores. Confirma a máquina em Avançado > Máquina.') : null,
    h('p', { class: 'lateral-nota' }, 'Só leitura: nada é enviado para a impressora.'));
  alvo.append(...cartaoLateral('Impressora ativa', 'impressora', corpo));
}

function renderLateralSlots() {
  const alvo = $('#lateral-slots');
  if (!alvo) return;
  limpar(alvo);
  const slots = normalizarSlotsLocais(estado.slots);
  const grelha = h('div', { class: 'lateral-slots', id: 'lateral-slots-grelha' });
  for (const s of slots) {
    const vazio = !s.material && !s.cor;
    const cor = corSegura(s.cor);
    grelha.append(h('div', { class: `lateral-slot${vazio ? ' vazio' : ''}` },
      h('span', { class: 'lateral-slot-num' }, `${s.indice}`),
      vazio ? h('span', { class: 'cor-chip', 'aria-hidden': 'true' }) : corChip(cor || ''),
      h('span', { class: 'lateral-slot-nome', title: s.nome || s.material || '' }, vazio ? 'Vazio' : (s.nome || s.material || 'Sem nome'))));
  }
  const btnLer = h('button', {
    class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-lateral-ler-cores',
    disabled: estado.lateralLendoSlicer,
  }, estado.lateralLendoSlicer ? 'A ler do slicer…' : 'Ler cores do slicer');
  btnLer.addEventListener('click', lerCoresDoSlicerLateral);
  const previa = estado.lateralCoresSlicer && estado.lateralCoresSlicer.disponivel
    ? blocoPreviaCoresLateral() : null;
  const corpo = h('div', {},
    grelha,
    previa,
    h('div', { class: 'lateral-acoes' }, btnLer),
    h('p', { class: 'lateral-nota' }, 'A leitura só mostra as cores do slicer. Só ficam guardadas nos slots depois de confirmares.'));
  alvo.append(...cartaoLateral('Bobinas e slots atuais', 'bobina', corpo));
}

function blocoPreviaCoresLateral() {
  const r = estado.lateralCoresSlicer || {};
  const cores = (Array.isArray(r.slots) ? r.slots : [])
    .filter((s) => hexValido(s && s.cor))
    .slice(0, 4);
  const caixa = h('div', { class: 'lateral-previa', id: 'lateral-cores-previa' },
    h('strong', {}, 'Cores lidas do slicer'),
    h('div', { class: 'lateral-previa-cores' }, cores.map((s) => corChip(s.cor))));
  if (r.maquina) caixa.append(h('p', { class: 'lateral-nota' }, `Máquina: ${r.maquina}`));
  const acoes = h('div', { class: 'lateral-previa-acoes' },
    h('button', { class: 'btn btn-primario btn-pequeno', type: 'button', id: 'btn-lateral-aplicar-cores' }, 'Guardar nos slots'),
    h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-lateral-descartar-cores' }, 'Descartar'));
  acoes.querySelector('#btn-lateral-aplicar-cores').addEventListener('click', aplicarCoresDoSlicerLateral);
  acoes.querySelector('#btn-lateral-descartar-cores').addEventListener('click', () => {
    estado.lateralCoresSlicer = null;
    renderLateralSlots();
  });
  caixa.append(acoes);
  return caixa;
}

async function lerCoresDoSlicerLateral() {
  if (estado.lateralLendoSlicer) return;
  estado.lateralLendoSlicer = true;
  renderLateralSlots();
  try {
    const det = (estado.assistente && estado.assistente.deteccao) || {};
    const imp = String(det.impressora_id || IMPRESSORA_BASE_PADRAO);
    const bico = String((estado.assistente && estado.assistente.assistente && estado.assistente.assistente.bico_mm) || det.bico_habitual || '0.4');
    const marca = String(det.marca_id || 'anycubic');
    const resp = await api('GET', `/api/slots/do-slicer?impressora=${encodeURIComponent(imp)}&bico=${encodeURIComponent(bico)}&marca=${encodeURIComponent(marca)}`);
    estado.lateralCoresSlicer = resp && resp.disponivel ? resp : null;
    estado.lateralLendoSlicer = false;
    renderLateralSlots();
    if (!resp || !resp.disponivel) {
      toast(limparMensagem((resp && resp.motivo) || 'Não encontrei cores no slicer.') || 'Não encontrei cores no slicer.', 'aviso', 4800);
    } else {
      toast('Cores lidas do slicer. Confirma antes de guardar nos slots.', 'info', 4800);
    }
  } catch (e) {
    estado.lateralLendoSlicer = false;
    renderLateralSlots();
    toast('Não consegui ler as cores do slicer agora.', 'aviso', 4200);
  }
}

async function aplicarCoresDoSlicerLateral() {
  const r = estado.lateralCoresSlicer || {};
  const lidas = Array.isArray(r.slots) ? r.slots : [];
  // v0.9.1 Fase 2: o mesmo rigor da aba Avançado — se a alteração deixar
  // calibrações guardadas inativas, mostra-se o aviso antes de gravar.
  const cals = (estado.calib && estado.calib.calibracoes) || [];
  const draft = clonarSlots(estado.slots);
  for (const s of lidas) {
    const i = Number(s.indice) - 1;
    if (i < 0 || i >= 4) continue;
    const atual = draft[i] || slotVazio(i + 1);
    if (hexValido(s.cor)) atual.cor = String(s.cor).toLowerCase();
    if (!atual.material && ['PLA', 'PLA+', 'PETG'].includes(String(s.material || '').toUpperCase())) {
      atual.material = String(s.material).toUpperCase();
    }
    draft[i] = atual;
  }
  const antes = idsCalibAtivas(estado.slots, cals);
  const depois = idsCalibAtivas(draft, cals);
  const perdem = cals.filter((c) => antes.has(c.id) && !depois.has(c.id));
  const paragrafos = ['As cores e materiais lidos do slicer vão substituir os slots atuais. Nada é escrito no slicer e o ficheiro original não é tocado.'];
  if (perdem.length) {
    // Mesma frase (e tradução) usada em Avançado > Bobinas e slots.
    paragrafos.push(`Estas calibrações deixam de estar ligadas à bobina atual: ${perdem.map(descricaoCalibCurta).join(' · ')}. Podes confirmar a bobina em Calibrações depois de guardar.`);
  }
  const confirmado = await pedirConfirmacao({
    titulo: 'Guardar as cores lidas nos slots?',
    paragrafos,
    confirmar: 'Guardar slots', cancelar: 'Cancelar', icone: 'aviso',
  });
  if (!confirmado) return;
  const payload = draft.map((s, idx) => {
    const i = idx + 1;
    const material = String(s.material || '').trim().toUpperCase();
    if (!material) return slotVazio(i);
    return { indice: i, nome: String(s.nome || '').trim(), marca: String(s.marca || '').trim(), cor: String(s.cor || '').trim().toLowerCase(), material };
  });
  try {
    const resp = await api('POST', '/api/slots', { slots: payload });
    estado.slots = normalizarSlotsLocais(resp.slots);
    estado.lateralCoresSlicer = null;
    estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
    estado.avancado.slotsSujo = false;
    estado.avancado.carregados.slots = false;
    renderLateralSlots();
    const painelSlots = estado.avancado.paineis.slots;
    if (painelSlots && painelSlots.firstChild) renderPainelSlots(painelSlots);
    if (estado.tela === 'inicio') renderLateralSlots();
    if (perdem.length) {
      toast('Slots guardados com as cores lidas do slicer, mas há calibrações inativas. Confirma-as em Avançado > Calibrações.', 'aviso', 6500);
    } else {
      toast('Slots guardados com as cores lidas do slicer.');
    }
  } catch (e) {
    toast(limparMensagem(e && e.message) || 'Não foi possível guardar os slots.', 'aviso', 4200);
  }
}

async function carregarPlanosInicio() {
  if (estado.planosInicioCarregado || estado.planosInicioCarregando) return;
  estado.planosInicioCarregando = true;
  estado.planosInicioErro = null;
  renderLateralHistorico();
  try {
    const resp = await api('GET', '/api/planos', undefined, undefined, {
      timeoutMs: 15000, tentativasLigacao: ARRANQUE_TENTATIVAS, esperaTentativaMs: ARRANQUE_ESPERA_MS,
    });
    estado.planosInicio = Array.isArray(resp.planos) ? resp.planos : [];
    estado.planosInicioErro = null;
  } catch (e) {
    estado.planosInicioErro = e;
  }
  estado.planosInicioCarregando = false;
  estado.planosInicioCarregado = true;
  renderLateralHistorico();
}

function abrirPlanoNoHistorico(planoId) {
  estado.avancado.historico.selecionado = planoId || null;
  abrirAvancado('historico');
}

function renderLateralHistorico() {
  const alvo = $('#lateral-historico');
  if (!alvo) return;
  limpar(alvo);
  const planos = Array.isArray(estado.planosInicio) ? estado.planosInicio : [];
  const corpo = h('div', {});
  if (estado.planosInicioCarregando && !estado.planosInicioCarregado) {
    corpo.append(h('p', { class: 'lateral-vazio', id: 'lateral-historico-carregando' }, 'A carregar o histórico…'));
  } else if (estado.planosInicioErro) {
    corpo.append(h('p', { class: 'lateral-vazio' }, 'Não consegui carregar o histórico agora.'));
  } else if (!planos.length) {
    corpo.append(h('p', { class: 'lateral-vazio', id: 'lateral-historico-vazio' }, 'Ainda não há ficheiros preparados.'));
  } else {
    const lista = h('ul', { class: 'lateral-historico', id: 'lateral-historico-lista' });
    for (const p of planos.slice(0, 5)) {
      const nome = String(p.nome_ficheiro || 'Ficheiro sem nome');
      const quando = fmtDataHora(p.atualizado_em || p.criado_em);
      const btn = h('button', { class: 'lateral-historico-item', type: 'button', 'data-i18n-ignore': '' },
        h('span', { class: 'lateral-historico-nome', title: nome }, nome),
        h('span', { class: 'lateral-historico-meta' }, quando));
      btn.addEventListener('click', () => abrirPlanoNoHistorico(p.plano_id));
      lista.append(h('li', {}, btn));
    }
    corpo.append(lista);
  }
  alvo.append(...cartaoLateral('Últimos ficheiros preparados', 'historico', corpo));
}

function renderLateralInicio() {
  renderLateralImpressora();
  renderLateralSlots();
  renderLateralHistorico();
}

/* ---------- v0.9.2 Fase 3: predefinições rápidas de 1 clique ---------- */

const PREDEFINICOES_MAXIMO = 8;
const PREDEFINICOES_PACOTES = { suportes: 'Suportes', enchimento: 'Enchimento', multicor: 'Multicor' };

function abrirNoSlicerAtivo() {
  const a = estado.assistente && estado.assistente.assistente;
  return !(a && a.abrir_no_slicer === false);
}

function aplicarPredefinicoesCarregadas(resp) {
  const r = resp && typeof resp === 'object' ? resp : {};
  estado.predefinicoes = Array.isArray(r.predefinicoes)
    ? r.predefinicoes.filter((p) => p && typeof p === 'object') : [];
  estado.predefinicoesRevisao = Number(r.revisao) || 0;
  estado.predefinicoesMaximo = Math.max(1, Number(r.maximo) || PREDEFINICOES_MAXIMO);
  estado.predefinicoesErro = null;
}

async function carregarPredefinicoes() {
  if (estado.predefinicoesCarregando) return;
  estado.predefinicoesCarregando = true;
  estado.predefinicoesErro = null;
  try {
    const r = await api('GET', '/api/predefinicoes');
    aplicarPredefinicoesCarregadas(r);
  } catch (e) {
    estado.predefinicoesErro = limparMensagem(e && e.message) || 'Não consegui carregar as predefinições.';
  } finally {
    estado.predefinicoesCarregando = false;
    if (estado.tela === 'inicio') renderPredefinicoesRapidas();
  }
}

function predefinicaoPreferenciasAtuais() {
  const p = estado.plano && typeof estado.plano === 'object' ? estado.plano : null;
  const guardadas = (estado.preferencias && typeof estado.preferencias === 'object') ? estado.preferencias : {};
  const doPlano = Boolean(p && !p.aplicado_em);
  const aplicadas = (p && p.aplicado_em && p.malhas_avancado_aplicadas && typeof p.malhas_avancado_aplicadas === 'object')
    ? p.malhas_avancado_aplicadas : {};
  const otimAplicado = (p && p.aplicado_em && p.otimizador_aplicado && Array.isArray(p.otimizador_aplicado.pacotes))
    ? p.otimizador_aplicado.pacotes : [];
  const reorg = doPlano
    ? Boolean(p.malhas_ui_reorganizar)
    : Boolean((p && p.aplicado_em && aplicadas.reorganizar)
      || (guardadas.reorganizacao && guardadas.reorganizacao.reorganizar));
  const reparar = doPlano
    ? Boolean(p.malhas_ui_reparar)
    : Boolean((p && p.aplicado_em && aplicadas.operacoes && aplicadas.operacoes.reparar)
      || (guardadas.reparacao && guardadas.reparacao.reparar));
  let pecas = [];
  if (doPlano && p.malhas_ui_pecas && typeof p.malhas_ui_pecas === 'object') {
    pecas = Object.keys(p.malhas_ui_pecas).filter((k) => p.malhas_ui_pecas[k]).map(String);
  } else if (p && p.aplicado_em && aplicadas.operacoes && Array.isArray(aplicadas.operacoes.reparar_pecas)) {
    pecas = aplicadas.operacoes.reparar_pecas.map(String);
  } else if (!doPlano && guardadas.reparacao && Array.isArray(guardadas.reparacao.pecas)) {
    pecas = guardadas.reparacao.pecas.map(String);
  }
  const otimizador = {};
  for (const id of Object.keys(PREDEFINICOES_PACOTES)) {
    if (doPlano) otimizador[id] = Boolean(p.otimizador_ui && p.otimizador_ui[id]);
    else otimizador[id] = Boolean(otimAplicado.map(String).includes(id)
      || (guardadas.otimizador && guardadas.otimizador[id]));
  }
  return {
    reorganizacao: { reorganizar: reorg },
    reparacao: { reparar, pecas },
    otimizador,
  };
}

function predefinicaoConfigAtual() {
  const a = (estado.assistente && estado.assistente.assistente) || {};
  const d = (estado.assistente && estado.assistente.deteccao) || {};
  const impressora = String(a.impressora_id || d.impressora_id || impressoraAssistenteId() || '');
  const perfil = String(a.perfil_id || d.perfil_id || impressora);
  const marca = String(a.marca_id || d.marca_id || marcaAtualId() || 'anycubic');
  const bico = String(a.bico_mm || bicoAssistente() || '0.4');
  const prefs = predefinicaoPreferenciasAtuais();
  return {
    impressora,
    perfil_id: perfil,
    marca_id: marca,
    bico_mm: bico,
    objetivo: String(estado.objetivo || (estado.regras && estado.regras.resumo && estado.regras.resumo.objetivo_padrao) || 'equilibrado'),
    tipo_peca: String(estado.tipoPeca || 'auto'),
    nota_utilizador: String(estado.notaUtilizador || ''),
    filamento: clonarSlots(estado.slots),
    reorganizacao: { reorganizar: Boolean(prefs.reorganizacao.reorganizar) },
    reparacao: { reparar: Boolean(prefs.reparacao.reparar), pecas: prefs.reparacao.pecas.slice(0, 64) },
    abrir_no_slicer: abrirNoSlicerAtivo(),
    otimizador: {
      suportes: Boolean(prefs.otimizador.suportes),
      enchimento: Boolean(prefs.otimizador.enchimento),
      multicor: Boolean(prefs.otimizador.multicor),
    },
  };
}

/* Aplica as preferências guardadas (reorganização, reparação seletiva,
   otimizador) ao plano visível, só quando a opção existe no plano. Devolve a
   lista de opções que não puderam ser ativadas (fail-closed, sem inventar). */
function aplicarPreferenciasAoPlano(plano, prefs) {
  const avisos = [];
  if (!plano || typeof plano !== 'object' || !prefs || typeof prefs !== 'object') return avisos;
  if (plano.aplicado_em) {
    const querAlgo = Boolean((prefs.reorganizacao && prefs.reorganizacao.reorganizar)
      || (prefs.reparacao && (prefs.reparacao.reparar || (Array.isArray(prefs.reparacao.pecas) && prefs.reparacao.pecas.length)))
      || Object.keys(PREDEFINICOES_PACOTES).some((id) => prefs.otimizador && prefs.otimizador[id] === true));
    if (querAlgo) avisos.push({ campo: 'plano-aplicado', codigo: 'indisponivel' });
    return avisos;
  }
  const ma = plano.malhas_avancado || {};
  const reorg = ma.reorganizacao || {};
  const reorgDisp = Boolean(reorg.ok && Number(reorg.total_tabuleiros || 0) >= 2);
  const querReorg = Boolean(prefs.reorganizacao && prefs.reorganizacao.reorganizar);
  if (querReorg && !reorgDisp) avisos.push({ campo: 'reorganizacao', codigo: 'indisponivel' });
  plano.malhas_ui_reorganizar = Boolean(querReorg && reorgDisp);
  const rep = ma.reparacao || {};
  const repPecas = ma.reparacao_pecas || {};
  const pecas = Array.isArray(repPecas.pecas) ? repPecas.pecas : [];
  const haDefeito = Number(repPecas.com_problemas || 0) > 0
    || pecas.some((p) => p && p.tem_problemas);
  const querRep = Boolean(prefs.reparacao && prefs.reparacao.reparar);
  // Um 3MF válido/limpo não precisa de reparação: pedir a preferência não é
  // uma indisponibilidade nem um erro. Só se avisa quando há defeitos reais.
  if (querRep && !rep.disponivel && haDefeito) avisos.push({ campo: 'reparacao', codigo: 'indisponivel' });
  plano.malhas_ui_reparar = Boolean(querRep && rep.disponivel);
  const desejadas = Array.isArray(prefs.reparacao && prefs.reparacao.pecas)
    ? prefs.reparacao.pecas.map(String) : [];
  plano.malhas_ui_pecas = {};
  if (desejadas.length) {
    const elegiveis = new Set(pecas.filter((p) => p && p.elegivel && p.tem_problemas
      && !(p.problemas && Number(p.problemas.arestas_nao_manifold || 0) > 0)).map((p) => String(p.id)));
    let faltam = 0;
    for (const id of desejadas) {
      if (elegiveis.has(String(id))) plano.malhas_ui_pecas[String(id)] = true;
      else faltam += 1;
    }
    if (faltam && haDefeito) avisos.push({ campo: 'reparacao_pecas', codigo: 'indisponivel' });
  }
  if (!plano.otimizador_ui || typeof plano.otimizador_ui !== 'object') plano.otimizador_ui = {};
  const pacotes = Array.isArray(plano.otimizador && plano.otimizador.pacotes) ? plano.otimizador.pacotes : [];
  const dispOtim = new Map();
  for (const p of pacotes) if (p && p.id) dispOtim.set(String(p.id), Boolean(p && p.disponivel));
  const estadoOtim = (prefs.otimizador && typeof prefs.otimizador === 'object') ? prefs.otimizador : {};
  for (const id of Object.keys(PREDEFINICOES_PACOTES)) {
    const quer = estadoOtim[id] === true;
    const disp = dispOtim.get(id) === true;
    if (quer && !disp) avisos.push({ campo: 'otimizador', codigo: 'indisponivel', valor: id });
    plano.otimizador_ui[id] = Boolean(quer && disp);
  }
  return avisos;
}

function mensagemIgnoradoPredefinicao(aviso) {
  const campo = String((aviso && aviso.campo) || '');
  const mapa = {
    maquina: 'A máquina da predefinição não está disponível neste estado: impressora, perfil e bico ficaram como estavam.',
    filamento: 'Não foi possível guardar o filamento: os slots ficaram como estavam.',
    reorganizacao: 'Reorganização de tabuleiros indisponível para este ficheiro: não foi ativada.',
    reparacao: 'Reparação da malha indisponível para este ficheiro: não foi ativada.',
    reparacao_pecas: 'Algumas peças da reparação seletiva não existem ou não são reparáveis neste ficheiro: essas ficaram por selecionar.',
    otimizador: 'Alguns pacotes do otimizador não estão disponíveis para este ficheiro: esses ficaram desligados.',
    'plano-aplicado': 'O plano atual já criou um ficheiro novo: a reorganização, a reparação e o otimizador ficam guardados para o próximo plano e não alteram o ficheiro já criado.',
    plano: 'A impressora ou o bico mudou: o plano atual foi calculado com a máquina anterior. Volta ao início e usa «Rever resumo» para o recalcular antes de aplicar.',
  };
  return mapa[campo] || 'Uma opção da predefinição não pôde ser aplicada.';
}

function mensagensIgnoradosPredefinicao(ignorados) {
  const lista = Array.isArray(ignorados) ? ignorados : [];
  const campos = new Set(lista.map((x) => String((x && x.campo) || '')));
  const saida = [];
  const maq = ['impressora', 'perfil', 'bico', 'assistente'].some((c) => campos.has(c));
  if (maq) saida.push(mensagemIgnoradoPredefinicao({ campo: 'maquina' }));
  for (const campo of ['filamento', 'reorganizacao', 'reparacao', 'reparacao_pecas', 'otimizador', 'plano-aplicado', 'plano']) {
    if (campos.has(campo)) saida.push(mensagemIgnoradoPredefinicao({ campo }));
  }
  return saida;
}

function resumoFilamentoPredefinicao(pr) {
  const lista = Array.isArray(pr.filamento) ? pr.filamento : [];
  const partes = [];
  for (const s of lista) {
    if (!s || (!s.material && !s.cor)) continue;
    const nome = String(s.nome || '').trim();
    partes.push(`${String(s.material || '—')} ${String(s.cor || '')}${nome ? ' (' + nome + ')' : ''}`.trim());
  }
  return partes.length ? partes.join(' · ') : '—';
}

function resumoOpcoesPredefinicao(pr) {
  const partes = [pr.abrir_no_slicer === false ? 'Sem abertura automática' : 'Abrir no slicer automaticamente'];
  if (pr.reorganizacao && pr.reorganizacao.reorganizar === true) partes.push('Reorganizar tabuleiros');
  if (pr.reparacao && pr.reparacao.reparar === true) partes.push('Reparar a malha');
  if (pr.reparacao && Array.isArray(pr.reparacao.pecas) && pr.reparacao.pecas.length) partes.push('Reparação seletiva');
  for (const id of Object.keys(PREDEFINICOES_PACOTES)) {
    if (pr.otimizador && pr.otimizador[id] === true) partes.push(['Otimizador:', PREDEFINICOES_PACOTES[id]]);
  }
  return partes;
}

function renderPredefinicoesRapidas() {
  const alvo = $('#predefinicoes-rapidas');
  if (!alvo) return;
  const foco = capturarFoco(alvo);
  limpar(alvo);
  const lista = Array.isArray(estado.predefinicoes) ? estado.predefinicoes : [];
  const maximo = Math.max(1, Number(estado.predefinicoesMaximo) || PREDEFINICOES_MAXIMO);
  const cheio = lista.length >= maximo;
  const ocupadoPredef = Boolean(estado.predefinicoesAplicando);
  const cab = h('div', { class: 'linha-titulo' },
    h('h2', { class: 'predefinicoes-titulo', id: 'predefinicoes-titulo' }, 'Predefinições rápidas'),
    badge(`${lista.length}/${maximo}`, cheio ? 'aviso' : 'info'));
  const ajuda = h('p', { class: 'ajuda' },
    'Guarda até 8 combinações de trabalho e aplica-as com um clique. As predefinições nunca guardam segredos nem chaves de IA; o ficheiro original e os planos já preparados não são alterados.');
  alvo.append(cab, ajuda);
  if (estado.predefinicoesCarregando && !lista.length) {
    alvo.append(h('p', { class: 'ajuda', role: 'status' }, 'A carregar as predefinições…'));
    return;
  }
  if (estado.predefinicoesErro) {
    const btnTentar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'predefinicoes-tentar' }, 'Tentar de novo');
    btnTentar.addEventListener('click', () => {
      estado.predefinicoesErro = null;
      estado.predefinicoesCarregando = false;
      renderPredefinicoesRapidas();
      carregarPredefinicoes();
    });
    alvo.append(h('div', { class: 'predefinicoes-erro', role: 'alert' },
      h('p', {}, 'Não consegui carregar as predefinições. Nada foi alterado.'), btnTentar));
  }
  if (!lista.length && !estado.predefinicoesErro) {
    alvo.append(h('p', { class: 'nota' },
      'Ainda não há predefinições guardadas. Guarda a configuração atual para a reutilizares com um clique.'));
  }
  if (lista.length) {
    const ul = h('ul', { class: 'predefinicoes-lista' });
    for (const pr of lista) {
      const pid = String((pr && pr.id) || '');
      if (!pid) continue;
      const aplicando = estado.predefinicoesAplicando === pid;
      const btnAplicar = h('button', {
        class: 'btn btn-primario btn-pequeno', type: 'button', id: `predefinicao-aplicar-${pid}`,
        disabled: ocupadoPredef || estado.predefinicoesCarregando,
        'aria-busy': aplicando ? 'true' : null,
      }, aplicando ? 'A aplicar…' : 'Aplicar');
      btnAplicar.addEventListener('click', () => aplicarPredefinicaoRapida(pr));
      const btnRenomear = h('button', {
        class: 'btn btn-secundario btn-pequeno', type: 'button', id: `predefinicao-renomear-${pid}`,
        disabled: ocupadoPredef,
      }, 'Renomear');
      btnRenomear.addEventListener('click', () => abrirDialogoPredefinicao(pr));
      const btnEliminar = h('button', {
        class: 'btn btn-perigo btn-pequeno', type: 'button', id: `predefinicao-eliminar-${pid}`,
        disabled: ocupadoPredef,
      }, 'Eliminar');
      btnEliminar.addEventListener('click', () => eliminarPredefinicaoRapida(pr));
      const resumo = h('div', { class: 'predefinicao-resumo' },
        h('span', { class: 'predefinicao-resumo-linha' },
          h('span', {}, 'Impressora:'), ' ', h('span', { 'data-i18n-ignore': '' }, String(pr.impressora || '—')),
          ' · ', h('span', {}, 'Bico:'), ' ', `${fmtNum(Number(pr.bico_mm), 2)} mm`,
          ' · ', h('span', {}, 'Objetivo:'), ' ', rotuloObjetivo(String(pr.objetivo || ''))),
        h('span', { class: 'predefinicao-resumo-linha' },
          h('span', {}, 'Filamento:'), ' ', h('span', { 'data-i18n-ignore': '' }, resumoFilamentoPredefinicao(pr))),
        h('span', { class: 'predefinicao-marcas' },
          ...resumoOpcoesPredefinicao(pr).map((t) => h('span', { class: 'predefinicao-marca' },
            ...(Array.isArray(t) ? [t[0], ' ', t[1]] : [t])))));
      ul.append(h('li', { class: 'predefinicao-item', id: `predefinicao-${pid}` },
        h('div', { class: 'predefinicao-nome' }, h('strong', { 'data-i18n-ignore': '' }, String(pr.nome || ''))),
        resumo,
        h('div', { class: 'predefinicao-acoes' }, btnAplicar, btnRenomear, btnEliminar)));
    }
    alvo.append(ul);
  }
  if (estado.predefinicoesFeedback) {
    alvo.append(h('p', { class: `predefinicoes-feedback ${estado.predefinicoesFeedback.tipo || 'ok'}`, role: 'status' },
      estado.predefinicoesFeedback.texto));
  }
  const avisos = Array.isArray(estado.predefinicoesAvisos) ? estado.predefinicoesAvisos : [];
  if (avisos.length) {
    alvo.append(h('div', { class: 'predefinicoes-avisos', role: 'status' },
      h('p', {}, 'Predefinição aplicada, mas há opções por aplicar:'),
      h('ul', {}, avisos.map((t) => h('li', {}, String(t))))));
  }
  const chkAbrir = h('input', {
    type: 'checkbox', id: 'predefinicao-abrir-no-slicer', checked: abrirNoSlicerAtivo(),
    disabled: estado.predefinicoesPreferenciaSalvando || ocupadoPredef,
  });
  chkAbrir.addEventListener('change', () => guardarPreferenciaAbrirNoSlicer(chkAbrir.checked));
  alvo.append(h('label', { for: 'predefinicao-abrir-no-slicer', class: 'campo-check predefinicao-abrir' },
    chkAbrir, ' ', 'Abrir no slicer automaticamente depois de validar'));
  const inpNome = h('input', {
    type: 'text', id: 'predefinicao-nome', maxlength: '60', autocomplete: 'off', spellcheck: 'false',
    placeholder: 'Nome da nova predefinição', 'aria-label': 'Nome da nova predefinição',
    disabled: cheio || ocupadoPredef || estado.predefinicoesCarregando,
  });
  const btnGuardar = h('button', {
    class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'predefinicao-guardar',
    disabled: cheio || ocupadoPredef || estado.predefinicoesCarregando,
    title: cheio ? 'O limite de 8 predefinições foi atingido. Elimina uma predefinição antes de guardares outra.' : '',
  }, 'Guardar configuração atual');
  btnGuardar.addEventListener('click', () => guardarPredefinicaoAtual());
  alvo.append(h('div', { class: 'predefinicao-guardar-linha' }, inpNome, btnGuardar));
  if (cheio) {
    alvo.append(h('p', { class: 'predefinicoes-limite', role: 'status' },
      'O limite de 8 predefinições foi atingido. Elimina uma predefinição antes de guardares outra.'));
  }
  // Estado atual que seria guardado: dá feedback imediato do que a
  // predefinição vai capturar (impressora, filamento e opções de trabalho).
  const atual = predefinicaoConfigAtual();
  const estadoAtual = h('div', { class: 'predefinicao-estado-atual', id: 'predefinicao-estado-atual' },
    h('p', { class: 'predefinicao-estado-titulo' }, 'Configuração atual que será guardada'),
    h('p', { class: 'predefinicao-resumo-linha' },
      h('span', {}, 'Impressora:'), ' ', h('span', { 'data-i18n-ignore': '' }, String(atual.impressora || '—')),
      ' · ', h('span', {}, 'Bico:'), ' ', `${fmtNum(Number(atual.bico_mm), 2)} mm`,
      ' · ', h('span', {}, 'Objetivo:'), ' ', rotuloObjetivo(String(atual.objetivo || '')),
      ' · ', h('span', {}, 'Filamento:'), ' ', h('span', { 'data-i18n-ignore': '' }, resumoFilamentoPredefinicao(atual))),
    h('p', { class: 'predefinicao-marcas' },
      ...resumoOpcoesPredefinicao(atual).map((t) => h('span', { class: 'predefinicao-marca' },
        ...(Array.isArray(t) ? [t[0], ' ', t[1]] : [t])))));
  alvo.append(estadoAtual);
  if (foco) restaurarFoco(foco, '#predefinicoes-titulo');
}

async function guardarPreferenciaAbrirNoSlicer(ligado) {
  if (estado.predefinicoesPreferenciaSalvando) return;
  estado.predefinicoesPreferenciaSalvando = true;
  renderPredefinicoesRapidas();
  try {
    const resp = await api('POST', '/api/assistente', { abrir_no_slicer: Boolean(ligado) });
    estado.assistente = resp;
    estado.predefinicoesFeedback = {
      tipo: 'ok', texto: ligado ? 'Abertura automática ligada.' : 'Abertura automática desligada.',
    };
  } catch (e) {
    mostrarErro(e, { contexto: 'predefinicoes' });
  } finally {
    estado.predefinicoesPreferenciaSalvando = false;
    if (estado.tela === 'inicio') renderPredefinicoesRapidas();
  }
}

async function guardarPredefinicaoAtual() {
  if (estado.predefinicoesAplicando || estado.predefinicoesCarregando) return;
  if (estado.fluxoAtivo || estado.aPreparar) return;
  const inp = $('#predefinicao-nome');
  const nome = inp ? String(inp.value || '').trim() : '';
  if (!nome) {
    estado.predefinicoesFeedback = { tipo: 'aviso', texto: 'Indica um nome para a predefinição.' };
    renderPredefinicoesRapidas();
    if (inp) { try { inp.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  if (estado.predefinicoes.length >= estado.predefinicoesMaximo) {
    estado.predefinicoesFeedback = {
      tipo: 'aviso', texto: 'O limite de 8 predefinições foi atingido. Elimina uma predefinição antes de guardares outra.',
    };
    renderPredefinicoesRapidas();
    return;
  }
  estado.predefinicoesCarregando = true;
  renderPredefinicoesRapidas();
  try {
    const r = await api('POST', '/api/predefinicoes', { nome, ...predefinicaoConfigAtual() });
    aplicarPredefinicoesCarregadas(r);
    estado.predefinicoesFeedback = { tipo: 'ok', texto: 'Predefinição guardada.' };
    estado.predefinicoesAvisos = [];
    estado.predefinicoesMensagem = null;
  } catch (e) {
    estado.predefinicoesFeedback = { tipo: 'erro', texto: limparMensagem(e && e.message) || 'Não consegui guardar a predefinição.' };
    mostrarErro(e, { contexto: 'predefinicoes' });
  } finally {
    estado.predefinicoesCarregando = false;
    if (estado.tela === 'inicio') renderPredefinicoesRapidas();
  }
}

async function aplicarPredefinicaoRapida(pr) {
  if (!pr || estado.predefinicoesAplicando) return;
  if (estado.fluxoAtivo || estado.aPreparar) return;
  const pid = String(pr.id || '');
  if (!pid) return;
  estado.predefinicoesAplicando = pid;
  estado.predefinicoesAvisos = [];
  renderPredefinicoesRapidas();
  try {
    const r = await api('POST', '/api/predefinicoes/aplicar', { id: pid });
    if (r && r.assistente) estado.assistente = r.assistente;
    if (r && Array.isArray(r.slots)) estado.slots = normalizarSlotsLocais(r.slots);
    const prefs = (r && r.preferencias && typeof r.preferencias === 'object') ? r.preferencias : {};
    estado.objetivo = String(prefs.objetivo || estado.objetivo || 'equilibrado');
    estado.tipoPeca = String(prefs.tipo_peca || 'auto');
    estado.notaUtilizador = String(prefs.nota_utilizador || '');
    estado.preferencias = {
      reorganizacao: { reorganizar: Boolean(prefs.reorganizacao && prefs.reorganizacao.reorganizar) },
      reparacao: {
        reparar: Boolean(prefs.reparacao && prefs.reparacao.reparar),
        pecas: Array.isArray(prefs.reparacao && prefs.reparacao.pecas) ? prefs.reparacao.pecas.map(String) : [],
      },
      otimizador: {
        suportes: Boolean(prefs.otimizador && prefs.otimizador.suportes),
        enchimento: Boolean(prefs.otimizador && prefs.otimizador.enchimento),
        multicor: Boolean(prefs.otimizador && prefs.otimizador.multicor),
      },
    };
    let ignorados = Array.isArray(r && r.ignorados) ? r.ignorados : [];
    if (estado.plano) ignorados = ignorados.concat(aplicarPreferenciasAoPlano(estado.plano, estado.preferencias));
    if (estado.plano && !estado.plano.aplicado_em && (r && r.aplicado && (r.aplicado.impressora || r.aplicado.bico))) {
      // Um plano calculado para outra impressora/bico fica desatualizado: avisa
      // sem o apagar nem o recalcular sozinho (o utilizador decide).
      const op = estado.plano.opcoes || {};
      const impPlano = String(op.impressora || '');
      const bicoPlano = String(op.bico_mm || '');
      if ((impPlano && impPlano !== String(estado.assistente && estado.assistente.assistente && estado.assistente.assistente.impressora_id || ''))
        || (bicoPlano && bicoPlano !== String(bicoAssistente() || ''))) {
        ignorados = ignorados.concat([{ campo: 'plano', codigo: 'desatualizado' }]);
      }
    }
    const avisos = mensagensIgnoradosPredefinicao(ignorados);
    estado.predefinicoesAvisos = avisos;
    if (avisos.length) {
      estado.predefinicoesFeedback = { tipo: 'aviso', texto: 'Predefinição aplicada, com pontos por aplicar.' };
      toast('Predefinição aplicada, mas nem tudo ficou ativo. Vê os avisos no bloco de predefinições.', 'aviso', 6000);
    } else {
      estado.predefinicoesFeedback = { tipo: 'ok', texto: 'Predefinição aplicada.' };
      toast('Predefinição aplicada.', 'ok', 3200);
    }
    estado.predefinicoesMensagem = null;
    if (estado.tela === 'revisao') {
      renderRevisao();
    } else if (estado.tela === 'inicio') {
      renderObjetivosInicio();
      const selTipo = $('#tipo-peca');
      if (selTipo) selTipo.value = estado.tipoPeca;
      const inNota = $('#nota-utilizador');
      if (inNota) inNota.value = estado.notaUtilizador;
      renderLateralInicio();
      renderContextoInicio();
      renderPredefinicoesRapidas();
    } else {
      renderPredefinicoesRapidas();
    }
  } catch (e) {
    estado.predefinicoesFeedback = { tipo: 'erro', texto: limparMensagem(e && e.message) || 'Não consegui aplicar a predefinição.' };
    mostrarErro(e, { contexto: 'predefinicoes' });
  } finally {
    estado.predefinicoesAplicando = null;
    if (estado.tela === 'inicio') renderPredefinicoesRapidas();
  }
}

function abrirDialogoPredefinicao(pr) {
  if (!pr || interfaceBloqueada()) return;
  const existente = document.getElementById('predefinicao-dialogo');
  if (existente) { fecharModal(existente); existente.remove(); }
  const caixa = h('div', {
    id: 'predefinicao-dialogo', class: 'modal-fundo', role: 'dialog', 'aria-modal': 'true',
    'aria-labelledby': 'predefinicao-dialogo-titulo', 'data-esc': '1',
  });
  const conteudo = h('div', { class: 'modal-caixa estreita' });
  const fechar = () => {
    caixa._cancelar = null;
    fecharModal(caixa);
    if (caixa.parentNode) caixa.remove();
  };
  const btnX = h('button', { class: 'modal-fechar', type: 'button', 'aria-label': 'Fechar', title: 'Fechar' }, '×');
  btnX.addEventListener('click', fechar);
  const input = h('input', {
    type: 'text', id: 'predefinicao-nome-editar', maxlength: '60', autocomplete: 'off', spellcheck: 'false',
    value: String(pr.nome || ''), 'aria-label': 'Nome da predefinição',
  });
  const btnCancelar = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Cancelar');
  btnCancelar.addEventListener('click', fechar);
  const btnNome = h('button', { class: 'btn btn-primario', type: 'button', id: 'predefinicao-guardar-nome' }, 'Guardar nome');
  const btnAtualizar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'predefinicao-atualizar-atual' }, 'Atualizar com a configuração atual');
  const ocupar = (sim) => {
    for (const b of [btnNome, btnAtualizar, input]) b.disabled = Boolean(sim);
  };
  const gravar = async (atualizarConfig) => {
    if (btnNome.disabled) return;
    const nome = String(input.value || '').trim();
    if (!nome) {
      toast('Indica um nome para a predefinição.', 'aviso', 3200);
      try { input.focus(); } catch (e) { /* opcional */ }
      return;
    }
    ocupar(true);
    try {
      const payload = atualizarConfig ? { id: pr.id, nome, ...predefinicaoConfigAtual() } : { id: pr.id, nome };
      const r = await api('POST', '/api/predefinicoes/atualizar', payload);
      aplicarPredefinicoesCarregadas(r);
      estado.predefinicoesFeedback = {
        tipo: 'ok', texto: atualizarConfig ? 'Predefinição atualizada com a configuração atual.' : 'Nome da predefinição atualizado.',
      };
      estado.predefinicoesAvisos = [];
      fechar();
      if (estado.tela === 'inicio') renderPredefinicoesRapidas();
      toast(atualizarConfig ? 'Predefinição atualizada.' : 'Nome da predefinição atualizado.', 'ok', 3200);
    } catch (e) {
      ocupar(false);
      mostrarErro(e, { contexto: 'predefinicoes' });
    }
  };
  btnNome.addEventListener('click', () => gravar(false));
  btnAtualizar.addEventListener('click', () => gravar(true));
  input.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); gravar(false); }
  });
  conteudo.append(
    btnX,
    h('h2', { class: 'modal-titulo', id: 'predefinicao-dialogo-titulo' }, 'Renomear ou atualizar predefinição'),
    h('p', { class: 'modal-texto' },
      'Renomear só muda o nome. Atualizar com a configuração atual substitui também a impressora, o filamento e as opções de trabalho guardadas; os planos e ficheiros já preparados não são alterados.'),
    h('div', { class: 'campo' }, h('label', { for: 'predefinicao-nome-editar' }, 'Nome'), input),
    h('div', { class: 'modal-acoes' }, btnCancelar, btnAtualizar, btnNome));
  caixa.append(conteudo);
  caixa.addEventListener('click', (ev) => { if (ev.target === caixa) fechar(); });
  caixa._cancelar = fechar;
  document.body.append(caixa);
  abrirModal(caixa, { foco: input });
}

async function eliminarPredefinicaoRapida(pr) {
  if (!pr || estado.predefinicoesAplicando) return;
  if (estado.fluxoAtivo || estado.aPreparar) return;
  const confirmado = await pedirConfirmacao({
    titulo: 'Eliminar esta predefinição?',
    paragrafos: ['A predefinição deixa de estar disponível para aplicação imediata. Os planos e ficheiros já preparados não são alterados.'],
    extra: { rotulo: 'Predefinição', valor: String(pr.nome || '') },
    confirmar: 'Eliminar', cancelar: 'Manter', perigo: true, icone: 'aviso',
  });
  if (!confirmado) return;
  estado.predefinicoesAplicando = String(pr.id || '');
  renderPredefinicoesRapidas();
  try {
    const r = await api('POST', '/api/predefinicoes/remover', { id: String(pr.id || '') });
    aplicarPredefinicoesCarregadas(r);
    estado.predefinicoesFeedback = { tipo: 'ok', texto: 'Predefinição eliminada.' };
    estado.predefinicoesAvisos = [];
    toast('Predefinição eliminada.', 'ok', 3200);
  } catch (e) {
    mostrarErro(e, { contexto: 'predefinicoes' });
  } finally {
    estado.predefinicoesAplicando = null;
    if (estado.tela === 'inicio') renderPredefinicoesRapidas();
    else if (document.activeElement === document.body) restaurarFoco(null, '#predefinicoes-titulo');
  }
}

function cartaoObjetivo(id, rotulo, descricao) {
  const input = h('input', { type: 'radio', name: 'objetivo', value: id, checked: estado.objetivo === id });
  input.addEventListener('change', () => {
    if (input.checked) {
      estado.objetivo = id;
      const btn = $('#btn-rever');
      if (btn) btn.disabled = !estado.arquivo || estado.aPreparar;
    }
  });
  return h('label', { class: 'objetivo-cartao' },
    input,
    h('span', { class: 'objetivo-icone', 'aria-hidden': 'true' }, iconeDe(id)),
    h('span', { class: 'objetivo-marca', 'aria-hidden': 'true' }, '✓'),
    h('strong', {}, rotulo),
    descricao ? h('small', {}, descricao) : null);
}

function renderObjetivosInicio() {
  const raiz = $('#objetivos');
  const raizExtra = $('#objetivos-extra');
  const mais = $('#mais-objetivos');
  if (!raiz || !raizExtra || !mais) return;
  limpar(raiz);
  limpar(raizExtra);
  const resumo = (estado.regras && estado.regras.resumo) || {};
  const objs = resumo.objetivos && typeof resumo.objetivos === 'object' ? resumo.objetivos : {};
  const ids = Object.keys(objs);
  const disponiveis = ids.length ? ids : OBJETIVOS_PRINCIPAIS.map((o) => o.id);
  const principais = OBJETIVOS_PRINCIPAIS.filter((o) => disponiveis.includes(o.id));
  if (!principais.length) {
    for (const o of OBJETIVOS_PRINCIPAIS) principais.push(o);
  }
  for (const o of principais) raiz.append(cartaoObjetivo(o.id, o.rotulo, o.desc));
  const idsPrincipais = principais.map((o) => o.id);
  const extras = ids.filter((id) => !idsPrincipais.includes(id) && id !== 'equilibrado' && id !== 'resistencia' && id !== 'acabamento' && id !== 'rapidez');
  if (!extras.length) {
    mais.classList.add('oculto');
    mais.open = false;
    return;
  }
  for (const id of extras) {
    const o = objs[id] || {};
    const nota = o.nota ? String(o.nota) : '';
    raizExtra.append(cartaoObjetivo(id, String(o.rotulo || id), nota));
  }
  mais.classList.remove('oculto');
  const extraSelecionado = extras.includes(estado.objetivo);
  mais.open = Boolean(extraSelecionado || estado.maisObjetivosAberto);
}

function renderInicio() {
  const raiz = $('#inicio');
  renderRetomar();
  renderObjetivosInicio();
  renderFicheiroEscolhido();
  renderContextoInicio();
  renderLateralInicio();
  renderPredefinicoesRapidas();
  if (!estado.planosInicioCarregado) setTimeout(carregarPlanosInicio, 0);
  const selTipo = $('#tipo-peca');
  if (selTipo) selTipo.value = estado.tipoPeca;
  const inNota = $('#nota-utilizador');
  if (inNota) inNota.value = estado.notaUtilizador;
  const input = $('#ficheiro');
  if (input) input.value = '';
  const zona = $('#zona-ficheiro');
  if (zona && !estado.arquivo) {
    const forte = zona.querySelector('.zona-ficheiro-forte');
    const fraco = zona.querySelector('.zona-ficheiro-fraco');
    if (forte) forte.textContent = 'Larga aqui o teu 3MF ou STL';
    if (fraco) fraco.textContent = 'ou clica para escolher no computador';
  }
}

async function reverResumo() {
  if (estado.aPreparar) return;
  if (!estado.arquivo) {
    mostrarAvisoInicio('Falta escolher um ficheiro', 'Larga um ficheiro .3mf ou .stl na zona acima ou clica para o escolher.');
    const zona = $('#zona-ficheiro');
    if (zona) zona.focus();
    return;
  }
  ajustarObjetivoSeNecessario();
  const selTipo = $('#tipo-peca');
  if (selTipo) estado.tipoPeca = selTipo.value || 'auto';
  const inNota = $('#nota-utilizador');
  if (inNota) estado.notaUtilizador = inNota.value || '';
  const btn = $('#btn-rever');
  estado.aPreparar = true;
  limparAvisoInicio();
  if (btn) { btn.disabled = true; btn.setAttribute('aria-busy', 'true'); }
  let etapa = 'carregar';
  let erro = null;
  try {
    ocupado(true, 'A enviar o ficheiro…');
    const dadosCarregar = await api('POST', `/api/carregar?nome=${encodeURIComponent(estado.arquivo.name)}`, undefined, estado.arquivo);
    const trabalho = dadosCarregar.trabalho;
    if (!trabalho || !trabalho.trabalho_id) throw Object.assign(new Error('O programa não devolveu os dados do ficheiro carregado.'), { codigo: 'resposta-invalida' });
    estado.trabalho = trabalho;
    etapa = 'propor';
    ocupado(true, 'A analisar e a comparar no slicer… Isto pode demorar alguns minutos.');
    const dados = await api('POST', '/api/propor', {
      trabalho_id: trabalho.trabalho_id,
      bico_mm: bicoAssistente(),
      objetivo: estado.objetivo,
      usar_ia: iaAtiva(),
      tipo_peca: estado.tipoPeca,
      nota_utilizador: estado.notaUtilizador,
    });
    if (!dados || !dados.plano) throw Object.assign(new Error('O programa não devolveu a proposta.'), { codigo: 'resposta-invalida' });
    estado.plano = dados.plano;
    estado.plano.correcoes_ui_escala = false;
    estado.plano.correcoes_ui_assentar = false;
    estado.plano.remocoes_ui_gcode = false;
    estado.plano.malhas_ui_reparar = false;
    estado.plano.malhas_ui_nivel = '';
    estado.plano.malhas_ui_reorganizar = false;
    estado.plano.malhas_ui_pecas = {};
    // v0.9.2 Fase 3: uma predefinição aplicada antes de o plano existir fica
    // guardada em estado.preferencias e é semeada aqui, só nas opções que o
    // plano declara disponíveis (fail-closed, sem inventar).
    if (estado.preferencias) {
      const avisosPref = aplicarPreferenciasAoPlano(estado.plano, estado.preferencias);
      if (avisosPref.length) {
        toast('A predefinição guardada tem opções que este ficheiro não permite; essas ficaram por aplicar.', 'aviso', 6000);
      }
      // Consumida uma vez: a partir daqui o plano visível é a fonte de verdade
      // (alterações manuais nos checkboxes não são sobrepostas por uma
      // predefinição antiga num novo «Rever resumo»).
      estado.preferencias = null;
    }
    estado.divisao = {
      carregando: false, erro: null, diagnostico: null, comparacao: null, comparando: false,
      planoDivisao: null, planeando: false, aplicando: false, validando: false, relatorio: null,
    };
    estado.abertoAgora = false;
    estado.fluxoAtivo = false;
  } catch (e) {
    erro = e;
    estado.trabalho = null;
  } finally {
    estado.aPreparar = false;
    ocupado(false);
    if (btn) { btn.disabled = !estado.arquivo; btn.removeAttribute('aria-busy'); }
  }
  if (erro) {
    mostrarErro(erro, { contexto: etapa, tentar: reverResumo });
    return;
  }
  estado.maisObjetivosAberto = false;
  renderRevisao();
  mostrarTela('revisao');
  const anuncio = $('#anuncio');
  if (anuncio) anuncio.textContent = 'Revisão pronta. Revê os avisos e as alterações antes de confirmares.';
}

/* ---------- Assistente ---------- */

function iniciarWizard(passo = 1) {
  if (!estado.wizard.iniciado) {
    const ia = estado.ia || {};
    estado.wizard = {
      iniciado: true,
      passo: Math.min(4, Math.max(1, Number(passo) || 1)),
      bico: bicoAssistente(),
      impressora: impressoraAssistenteId(),
      slots: clonarSlots(estado.slots).map((s) => (s.material ? s : slotVazio(s.indice))),
      iaModo: iaAtiva() ? 'ia' : 'regras',
      iaProvider: ia.provider && PROVEDORES_ORDEM.includes(ia.provider) ? ia.provider : 'openai',
      iaModelo: ia.provider === 'local' ? String(ia.model || '') : '',
      iaBaseUrl: ia.provider === 'local' && ia.base_url ? String(ia.base_url) : baseLocalPadrao(),
      iaChave: '',
      iaTeste: null,
      iaTestando: false,
      iaSalvando: false,
      salvando: false,
      erro: null,
    };
  }
  estado.wizard.passo = Math.min(4, Math.max(1, Number(passo) || estado.wizard.passo || 1));
  mostrarTela('assistente');
  renderWizard();
}

function molduraWizard(passo, titulo, intro, corpo, acoes) {
  const raiz = $('#assistente-conteudo');
  const foco = capturarFoco(raiz);
  limpar(raiz);
  const segs = h('div', { class: 'passos-barra', 'aria-hidden': 'true' },
    [1, 2, 3, 4].map((n) => h('span', { class: `passo-seg${n < passo ? ' feito' : (n === passo ? ' atual' : '')}` })));
  const cartao = h('div', { class: 'cartao assistente-cartao' },
    h('div', { class: 'wizard-cabeca' },
      h('h2', { class: 'titulo-secao', id: 'wizard-titulo', tabindex: '-1' }, titulo),
      h('p', { class: 'intro' }, intro)),
    h('div', { class: 'wizard-erro painel-aviso oculto', id: 'wizard-erro', role: 'alert' }),
    h('div', { class: 'wizard-corpo' }, corpo),
    acoes);
  raiz.append(h('div', { class: 'assistente' },
    h('div', { class: 'passos-topo' },
      h('p', { class: 'sobretitulo' }, 'Primeira configuração'),
      h('span', { class: 'passo-contagem', 'aria-label': `Passo ${passo} de 4` }, `${passo} de 4`)),
    segs,
    cartao));
  if (foco && restaurarFoco(foco)) return;
  focarTituloTela(raiz, '#wizard-titulo');
}

function erroWizardInline(titulo, texto) {
  const alvo = $('#wizard-erro');
  if (!alvo) return;
  limpar(alvo);
  alvo.className = 'wizard-erro painel-aviso';
  if (titulo) alvo.append(h('strong', {}, titulo));
  alvo.append(h('p', {}, texto));
  try { alvo.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) { /* opcional */ }
}

function limparErroWizard() {
  const alvo = $('#wizard-erro');
  if (!alvo) return;
  limpar(alvo);
  alvo.className = 'wizard-erro painel-aviso oculto';
}

function renderWizard() {
  const passo = estado.wizard.passo || 1;
  if (passo === 2) renderWizardPasso2();
  else if (passo === 3) renderWizardPasso3();
  else if (passo === 4) renderWizardPasso4();
  else { estado.wizard.passo = 1; renderWizardPasso1(); }
}

function vistaSlicer(deteccao) {
  const sl = (deteccao && deteccao.slicer) || {};
  const instalado = Boolean(sl.slicer_instalado || (sl.exe && sl.exe_existe));
  const exe = String(sl.exe || (deteccao && deteccao.slicer_exe) || '');
  const versao = String(sl.versao || '').trim();
  return { instalado, exe, versao };
}

function renderWizardPasso1() {
  const det = (estado.assistente && estado.assistente.deteccao) || {};
  const impressoras = impressorasDeteccao(det);
  let impressoraId = String(estado.wizard.impressora || det.impressora_id || IMPRESSORA_BASE_PADRAO);
  if (!impressoras.some((x) => x.id === impressoraId)) impressoraId = impressoras[0].id;
  estado.wizard.impressora = impressoraId;
  const bicos = bicosDaImpressora(det, impressoraId);
  if (!bicos.includes(String(estado.wizard.bico))) estado.wizard.bico = bicos.includes('0.4') ? '0.4' : bicos[0];
  const marcas = marcasDeteccao(det);
  const slicersLista = agruparSlicersDeteccao(det);
  const itemSel = impressoras.find((x) => x.id === impressoraId) || {};
  const btnProcurar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-procurar-slicer' }, 'Procurar de novo');
  btnProcurar.addEventListener('click', procurarSlicerNovamente);

  const itensSlicer = slicersLista.map((m, idx) => {
    const instalado = Boolean(m.slicer_instalado);
    const versao = String(m.versao || '').trim();
    const nome = String(m.slicer_nome || m.marca_nome || 'Slicer');
    const usadosPor = Array.isArray(m.marcas_nomes) && m.marcas_nomes.length > 1
      ? `Usado por: ${m.marcas_nomes.join(', ')}.` : '';
    return h('div', { class: `deteccao-item${instalado ? '' : ' aviso'}` },
      h('span', { class: `deteccao-icone${instalado ? '' : ' aviso'}`, 'aria-hidden': 'true' }, instalado ? '✓' : '!'),
      h('div', { class: 'deteccao-corpo' },
        h('p', { class: 'deteccao-rotulo' }, nome),
        h('p', { class: 'deteccao-valor' }, instalado
          ? [h('span', {}, `${nome}${versao ? ' ' + versao : ''}`), ' ', badge('detetado', 'ok')]
          : 'Não encontrei o slicer neste computador.'),
        instalado && m.exe ? h('code', { class: 'caminho' }, m.exe) : null,
        usadosPor ? h('p', { class: 'deteccao-extra' }, usadosPor) : null,
        h('p', { class: 'deteccao-extra' }, instalado
          ? 'A deteção é automática. Os perfis oficiais são lidos do slicer instalado e nunca são escritos por esta aplicação.'
          : (m.marca_id === 'anycubic'
            ? 'Podes continuar: o ficheiro será preparado com os perfis incluídos, mas não será validado nem aberto automaticamente. Se o instalares, podes indicar o caminho depois em Avançado > Máquina.'
            : 'Esta marca usa os perfis oficiais do respetivo slicer instalado. Sem ele a marca não é oferecida; podes indicar o caminho em Avançado > Máquina.')),
        idx === 0 ? h('div', { class: 'deteccao-acoes' }, btnProcurar) : null));
  });

  const selectImpressora = h('select', { id: 'wiz-impressora', 'aria-describedby': 'wiz-impressora-ajuda' },
    opcoesImpressoras(det, impressoraId));
  selectImpressora.addEventListener('change', () => {
    estado.wizard.impressora = selectImpressora.value;
    const novosBicos = bicosDaImpressora(det, selectImpressora.value);
    if (novosBicos.length && !novosBicos.includes(String(estado.wizard.bico))) {
      estado.wizard.bico = novosBicos.includes('0.4') ? '0.4' : novosBicos[0];
    }
    renderWizardPasso1();
  });
  const itemImpressora = h('div', { class: 'deteccao-item' },
    h('span', { class: 'deteccao-icone', 'aria-hidden': 'true' }, '✓'),
    h('div', { class: 'deteccao-corpo' },
      h('label', { class: 'deteccao-rotulo', for: 'wiz-impressora', style: { display: 'block' } }, 'Impressora'),
      h('div', { class: 'campo-bico' }, selectImpressora),
      h('p', { class: 'deteccao-extra', id: 'wiz-impressora-ajuda' },
        'Impressoras com perfis oficiais completos, agrupadas por marca. A Kobra S1 Max Combo + ACE 2 Pro continua a ser a omissão; a Bambu Lab usa o Bambu Studio e a Creality, Prusa, Elegoo e Voron usam o OrcaSlicer instalado.')));

  const selectBico = h('select', { id: 'wiz-bico', 'aria-describedby': 'wiz-bico-ajuda' },
    bicos.map((b) => h('option', { value: b, selected: String(estado.wizard.bico) === b }, `${fmtNum(Number(b), 2)} mm`)));
  selectBico.addEventListener('change', () => { estado.wizard.bico = selectBico.value; });
  const itemBico = h('div', { class: 'deteccao-item suave' },
    h('span', { class: 'deteccao-icone', 'aria-hidden': 'true' }, '✓'),
    h('div', { class: 'deteccao-corpo' },
      h('label', { class: 'deteccao-rotulo', for: 'wiz-bico', style: { display: 'block' } }, 'Bico habitual'),
      h('div', { class: 'campo-bico' }, selectBico),
      h('p', { class: 'deteccao-extra', id: 'wiz-bico-ajuda' }, 'É este o bico que vou usar nas propostas. Podes mudar depois em Avançado > Máquina.')));

  const corpo = h('div', {},
    h('div', { class: 'deteccao-lista' }, ...itensSlicer, itemImpressora, itemBico),
    h('p', { class: 'nota', style: { marginTop: '16px' } }, 'A impressão só é iniciada por ti no slicer. Eu só preparo e abro o ficheiro validado.'));

  const btnContinuar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-wizard-passo1' }, 'Confirmar e continuar');
  btnContinuar.addEventListener('click', confirmarDeteccao);

  const acoes = h('div', { class: 'wizard-acoes' },
    h('span', { class: 'estado-inline', id: 'wizard-estado', 'aria-live': 'polite' }, 'A deteção é automática. Não precisas de indicar caminhos.'),
    h('div', { class: 'lado' }, btnContinuar));
  molduraWizard(1, 'Vamos começar pelo que já está no teu computador.', 'Encontrei o Slicer, a impressora e os bicos disponíveis. Confirma só o bico que usas habitualmente.', corpo, acoes);
}

async function procurarSlicerNovamente() {
  const btn = $('#btn-procurar-slicer');
  if (btn) { btn.disabled = true; btn.textContent = 'A procurar…'; }
  const estadoEl = $('#wizard-estado');
  if (estadoEl) estadoEl.textContent = 'A procurar os slicers…';
  try {
    const resposta = await api('GET', '/api/assistente');
    estado.assistente = resposta;
    const detNovo = resposta.deteccao || {};
    const impressorasNovas = impressorasDeteccao(detNovo);
    if (!impressorasNovas.some((x) => x.id === String(estado.wizard.impressora || ''))) {
      estado.wizard.impressora = detNovo.impressora_id || impressorasNovas[0].id;
    }
    const bicos = bicosDaImpressora(detNovo, estado.wizard.impressora);
    if (bicos.length && !bicos.map(String).includes(String(estado.wizard.bico))) {
      estado.wizard.bico = bicos.map(String).includes('0.4') ? '0.4' : String(bicos[0]);
    }
    renderWizardPasso1();
    const novoEstado = $('#wizard-estado');
    if (novoEstado) novoEstado.textContent = 'Deteção atualizada.';
    const det = resposta.deteccao || {};
    const detetados = marcasDeteccao(det).filter((x) => x.slicer_instalado).map((x) => x.slicer_nome);
    toast(detetados.length ? 'Slicer encontrado.' : 'Não encontrei nenhum slicer. Podes continuar com os perfis incluídos da Anycubic.', 'ok', 3800);
  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = 'Procurar de novo'; }
    if (e && e.codigo === 'sem-servidor') {
      mostrarErro(e, { contexto: 'assistente', tentar: procurarSlicerNovamente });
    } else {
      erroWizardInline('Não consegui procurar os slicers', limparMensagem(e && e.message) || 'Tenta outra vez.');
      if (estadoEl) estadoEl.textContent = '';
    }
  }
}

async function confirmarDeteccao() {
  if (estado.wizard.salvando) return;
  const bico = String(estado.wizard.bico || '');
  if (!['0.25', '0.4', '0.6'].includes(bico)) {
    erroWizardInline('Bico inválido', 'Escolhe um bico de 0,25, 0,4 ou 0,6 mm.');
    return;
  }
  estado.wizard.salvando = true;
  const btn = $('#btn-wizard-passo1');
  if (btn) { btn.disabled = true; btn.textContent = 'A confirmar…'; }
  try {
    const det = (estado.assistente && estado.assistente.deteccao) || {};
    const item = impressorasDeteccao(det).find((x) => x.id === (estado.wizard.impressora || impressoraAssistenteId())) || {};
    const resposta = await api('POST', '/api/assistente', {
      bico_mm: bico,
      impressora: estado.wizard.impressora || impressoraAssistenteId(),
      marca: item.marca_id || marcaAtualId(),
    });
    estado.assistente = resposta;
    estado.wizard.bico = bicoAssistente();
    estado.wizard.passo = 2;
    estado.wizard.salvando = false;
    renderWizard();
  } catch (e) {
    estado.wizard.salvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Confirmar e continuar'; }
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'assistente', tentar: confirmarDeteccao });
    } else {
      erroWizardInline('Não consegui guardar o bico', limparMensagem(e && e.message) || 'Tenta outra vez.');
    }
  }
}

function renderWizardPasso2() {
  const raiz = $('#assistente-conteudo');
  if (!estado.wizard.slots || !Array.isArray(estado.wizard.slots)) estado.wizard.slots = clonarSlots(estado.slots);
  const datalist = h('datalist', { id: 'marcas-wizard' }, MARCAS_SUGERIDAS.map((m) => h('option', { value: m })));
  const campos = {};
  const cartoes = [];
  for (let i = 1; i <= 4; i += 1) {
    const s = estado.wizard.slots[i - 1] || slotVazio(i);
    estado.wizard.slots[i - 1] = s;
    const matSel = h('select', { id: `wiz-mat-${i}` },
      h('option', { value: '', selected: !s.material }, 'Sem bobina'),
      ['PLA', 'PLA+', 'PETG'].map((m) => h('option', { value: m, selected: s.material === m }, m)));
    const marca = h('input', { type: 'text', id: `wiz-marca-${i}`, maxlength: '80', placeholder: 'Ex.: Anycubic', value: s.marca || '', list: 'marcas-wizard', autocomplete: 'off' });
    const picker = h('input', { type: 'color', id: `wiz-cor-picker-${i}`, value: corPicker(s.cor), 'aria-label': `Escolher a cor do slot ${i}` });
    const hex = h('input', { type: 'text', id: `wiz-cor-${i}`, maxlength: '7', placeholder: '#RRGGBB', value: hexValido(s.cor) ? s.cor : (s.cor || ''), inputmode: 'text', autocomplete: 'off', spellcheck: 'false', 'aria-label': `Cor do slot ${i} em hexadecimal` });
    const bico = h('input', { type: 'hidden', name: 'bico', value: estado.wizard.bico });

    const sincronizar = () => {
      const vazio = !s.material;
      marca.disabled = vazio;
      picker.disabled = vazio;
      hex.disabled = vazio;
      marca.value = vazio ? '' : (s.marca || '');
      hex.value = vazio ? '' : (s.cor || '');
      picker.value = corPicker(s.cor);
      if (vazio) marca.removeAttribute('aria-invalid');
      hex.removeAttribute('aria-invalid');
    };
    matSel.addEventListener('change', () => {
      s.material = matSel.value;
      if (!s.material) { s.nome = ''; s.marca = ''; s.cor = ''; }
      sincronizar();
      limparErroWizard();
    });
    marca.addEventListener('input', () => { s.marca = marca.value; });
    picker.addEventListener('input', () => {
      s.cor = picker.value;
      hex.value = s.cor;
      hex.removeAttribute('aria-invalid');
      limparErroWizard();
    });
    hex.addEventListener('input', () => {
      s.cor = hex.value.trim();
      if (hexValido(s.cor)) picker.value = s.cor.toLowerCase();
      hex.removeAttribute('aria-invalid');
      limparErroWizard();
    });
    sincronizar();
    campos[i] = { matSel, marca, picker, hex };
    cartoes.push(h('section', { class: 'slot-cartao', 'aria-labelledby': `wiz-slot-titulo-${i}` },
      h('div', { class: 'slot-cartao-cabeca' },
        h('span', { class: 'slot-numero', 'aria-hidden': 'true' }, String(i)),
        h('h3', { id: `wiz-slot-titulo-${i}` }, `Slot ${i}`)),
      h('div', { class: 'slot-campos' },
        h('div', { class: 'campo' }, h('label', { for: `wiz-mat-${i}` }, 'Material'), matSel),
        h('div', { class: 'campo' }, h('label', { for: `wiz-marca-${i}` }, 'Marca'), marca),
        h('div', { class: 'campo' },
          h('label', { for: `wiz-cor-${i}` }, 'Cor'),
          h('div', { class: 'linha-cor' }, picker, h('div', { class: 'cor-hex' }, hex))),
        bico)));
  }
  estado.wizard.camposSlots = campos;

  const btnLerSlicerWizard = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-ler-cores-slicer-wizard' }, 'Ler cores do slicer');
  btnLerSlicerWizard.addEventListener('click', lerCoresDoSlicerWizard);
  const corpo = h('div', {},
    h('div', { class: 'aviso-inline aviso', id: 'wiz-aviso-slicer', role: 'note' },
      h('p', {}, 'Podes ler as cores dos filamentos do slicer instalado (Anycubic Slicer Next, Bambu Studio ou OrcaSlicer) com o botão «Ler cores do slicer». A leitura só preenche este rascunho: nada é guardado nem alterado no slicer até clicares em «Continuar». Também podes introduzir ou editar as cores manualmente aqui.')),
    h('div', { class: 'operacao-linha' }, btnLerSlicerWizard),
    h('div', { class: 'aviso-inline oculto', id: 'wiz-mensagem-slicer', role: 'status', 'aria-live': 'polite' }),
    h('p', { class: 'nota', style: { marginBottom: '14px' } },
      'Diz-me só o que está em cada slot. Podes deixar slots vazios. A leitura do slicer só preenche o rascunho; só fica guardada quando clicares em «Continuar».'),
    datalist,
    h('div', { class: 'slots-wizard' }, cartoes));

  const btnVoltar = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Voltar');
  btnVoltar.addEventListener('click', () => {
    if (estado.wizard.salvando) return;
    estado.wizard.passo = 1;
    renderWizard();
  });
  const btnContinuar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-wizard-passo2' }, 'Continuar');
  btnContinuar.addEventListener('click', salvarSlotsWizard);
  const acoes = h('div', { class: 'wizard-acoes' },
    h('div', { class: 'lado' }, btnVoltar),
    h('div', { class: 'lado' },
      h('span', { class: 'estado-inline', id: 'wizard-estado', 'aria-live': 'polite' }),
      btnContinuar));
  molduraWizard(2, 'O que está na tua ACE?', 'Cada slot corresponde a uma bobina física. A cor e o material ajudam-me a escolher o perfil certo.', corpo, acoes);
}

async function lerCoresDoSlicerWizard() {
  if (estado.wizard.lendoSlicer) return;
  const btn = $('#btn-ler-cores-slicer-wizard');
  if (btn) { btn.disabled = true; btn.textContent = 'A ler do slicer…'; btn.setAttribute('aria-busy', 'true'); }
  estado.wizard.lendoSlicer = true;
  const box = $('#wiz-mensagem-slicer');
  const mostrar = (tipo, titulo, texto) => {
    if (!box) return;
    limpar(box);
    box.className = `aviso-inline ${tipo}`;
    if (titulo) box.append(h('strong', {}, titulo));
    if (texto) box.append(h('p', {}, texto));
  };
  try {
    const det = (estado.assistente && estado.assistente.deteccao) || {};
    const imp = String(estado.wizard.impressora || det.impressora_id || IMPRESSORA_BASE_PADRAO);
    const bico = String(estado.wizard.bico || bicoAssistente() || '0.4');
    const marca = String((impressorasDeteccao(det).find((x) => x.id === imp) || {}).marca_id || det.marca_id || 'anycubic');
    const resp = await api('GET', `/api/slots/do-slicer?impressora=${encodeURIComponent(imp)}&bico=${encodeURIComponent(bico)}&marca=${encodeURIComponent(marca)}`);
    if (!resp || !resp.disponivel) {
      mostrar('aviso', 'Não encontrei cores no slicer', limparMensagem(resp && resp.motivo) || 'Confirma que abriste o projeto no slicer da marca.');
      return;
    }
    if (!Array.isArray(estado.wizard.slots)) estado.wizard.slots = clonarSlots(estado.slots);
    let mudou = false;
    for (const s of (resp.slots || [])) {
      const i = Number(s.indice) - 1;
      if (i < 0 || i >= 4) continue;
      const atual = estado.wizard.slots[i] || slotVazio(i + 1);
      if (hexValido(s.cor) && String(atual.cor || '').toLowerCase() !== String(s.cor).toLowerCase()) {
        atual.cor = String(s.cor).toLowerCase();
        mudou = true;
      }
      if (!atual.material && ['PLA', 'PLA+', 'PETG'].includes(String(s.material || '').toUpperCase())) {
        atual.material = String(s.material).toUpperCase();
        mudou = true;
      }
      estado.wizard.slots[i] = atual;
    }
    // Atualizar os controlos do assistente (não guardar nada).
    const campos = estado.wizard.camposSlots || {};
    for (let i = 1; i <= 4; i += 1) {
      const q = campos[i];
      const d = estado.wizard.slots[i - 1] || slotVazio(i);
      if (!q) continue;
      q.matSel.value = d.material || '';
      q.marca.disabled = !d.material;
      q.picker.disabled = !d.material;
      q.hex.disabled = !d.material;
      q.marca.value = d.material ? (d.marca || '') : '';
      q.hex.value = d.material ? (d.cor || '') : '';
      q.picker.value = corPicker(d.cor);
    }
    mostrar(mudou ? 'ok' : 'info', mudou ? 'Cores lidas do slicer (rascunho)' : 'O rascunho já tem as cores do slicer',
      'Revê os campos e clica em «Continuar» para guardar. Nada foi guardado agora nem alterado no slicer.');
    toast('Cores lidas do slicer. Revê o rascunho antes de continuar.');
  } catch (e) {
    mostrar('erro', 'Não consegui ler as cores do slicer', limparMensagem(e && e.message) || 'Tenta outra vez.');
  } finally {
    estado.wizard.lendoSlicer = false;
    const b = $('#btn-ler-cores-slicer-wizard');
    if (b) { b.disabled = false; b.textContent = 'Ler cores do slicer'; b.removeAttribute('aria-busy'); }
  }
}

function slotsParaGuardarWizard() {
  const originais = normalizarSlotsLocais(estado.slots);
  return (estado.wizard.slots || []).slice(0, 4).map((s, idx) => {
    const i = idx + 1;
    const material = String(s.material || '').trim().toUpperCase();
    if (!material) return slotVazio(i);
    const cor = String(s.cor || '').trim().toLowerCase();
    const original = originais[idx] || slotVazio(i);
    const corIgual = String(original.cor || '').trim().toLowerCase() === cor;
    return {
      indice: i,
      nome: corIgual ? String(original.nome || '').trim() : '',
      marca: String(s.marca || '').trim(),
      cor,
      material,
    };
  });
}

async function salvarSlotsWizard() {
  if (estado.wizard.salvando) return;
  const invalidos = [];
  for (let i = 1; i <= 4; i += 1) {
    const s = estado.wizard.slots[i - 1];
    if (s && s.material && !hexValido(s.cor)) invalidos.push(i);
  }
  if (invalidos.length) {
    const campos = estado.wizard.camposSlots || {};
    for (const i of invalidos) {
      const c = campos[i];
      if (c) c.hex.setAttribute('aria-invalid', 'true');
    }
    const primeiro = campos[invalidos[0]] && campos[invalidos[0]].hex;
    erroWizardInline('Falta a cor de uma bobina', `O slot ${invalidos.join(', ')} tem material, mas a cor não está em hexadecimal (#RRGGBB). Escolhe uma cor ou escreve, por exemplo, #2855d8.`);
    if (primeiro) { try { primeiro.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  const slots = slotsParaGuardarWizard();
  const telaWizard = $('#tela-assistente');
  const retratoSlots = JSON.stringify(estado.wizard.slots || []);
  estado.wizard.salvando = true;
  limparErroWizard();
  const btn = $('#btn-wizard-passo2');
  if (btn) { btn.disabled = true; btn.textContent = 'A guardar…'; }
  bloquearEdicao(telaWizard, true);
  try {
    const resposta = await api('POST', '/api/slots', { slots });
    bloquearEdicao(telaWizard, false);
    if (JSON.stringify(estado.wizard.slots || []) !== retratoSlots) {
      estado.slots = normalizarSlotsLocais(resposta.slots);
      estado.wizard.salvando = false;
      if (btn) { btn.disabled = false; btn.textContent = 'Continuar'; }
      erroWizardInline('As bobinas mudaram durante a gravação',
        'Os valores enviados foram guardados, mas as alterações feitas entretanto não foram confirmadas. Confirma e guarda outra vez.');
      return;
    }
    estado.slots = normalizarSlotsLocais(resposta.slots);
    estado.wizard.slots = clonarSlots(estado.slots);
    estado.avancado.precisaAtualizarSlots = true;
    estado.avancado.precisaAtualizarCalib = true;
    estado.avancado.carregados.slots = false;
    estado.avancado.carregados.calibracoes = false;
    estado.avancado.slotsDraft = null;
    estado.avancado.slotsSujo = false;
    estado.wizard.passo = 3;
    estado.wizard.salvando = false;
    renderWizard();
  } catch (e) {
    estado.wizard.salvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Continuar'; }
    bloquearEdicao(telaWizard, false);
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'slots', tentar: salvarSlotsWizard });
    } else {
      erroWizardInline('Não consegui guardar as bobinas', limparMensagem(e && e.message) || 'Confirma os dados e tenta outra vez.');
    }
  }
}

function provedorEfetivoWizard() {
  const p = String(estado.wizard.iaProvider || 'openai');
  return PROVEDORES_ORDEM.includes(p) ? p : 'openai';
}

function modeloEfetivoWizard() {
  if (provedorLocal(provedorEfetivoWizard())) return String(estado.wizard.iaModelo || '').trim();
  const ia = estado.ia || {};
  return String(ia.provider === provedorEfetivoWizard() ? (ia.model || '') : '');
}

function baseUrlEfetivaWizard() {
  const b = String(estado.wizard.iaBaseUrl || '').trim();
  return b || baseLocalPadrao();
}

function testeIAWizardConfirmado() {
  const teste = estado.wizard.iaTeste;
  if (!teste || typeof teste !== 'object' || teste.ok !== true) return false;
  const prov = provedorEfetivoWizard();
  if (teste.provider !== prov) return false;
  if (provedorLocal(prov)) {
    return teste.model === modeloEfetivoWizard() && teste.base_url === baseUrlEfetivaWizard();
  }
  return true;
}

function localGuardadoWizard() {
  const ia = estado.ia || {};
  const prov = provedorEfetivoWizard();
  return Boolean(provedorLocal(prov) && ia.provider === prov && ia.enabled !== false
    && ia.model === modeloEfetivoWizard() && ia.base_url === baseUrlEfetivaWizard());
}

function podeContinuarComIAWizard() {
  if (estado.wizard.iaTestando) return false;
  const prov = provedorEfetivoWizard();
  const chave = String(estado.wizard.iaChave || '');
  if (testeIAWizardConfirmado()) return true;
  if (provedorExigeChave(prov)) {
    return !chave.trim() && Boolean(estado.ia && estado.ia.chave_guardada && estado.ia.provider === prov);
  }
  return localGuardadoWizard();
}

function textoEstadoIAWizard() {
  if (estado.wizard.iaTestando) return { classe: 'trabalho', texto: 'A testar a ligação à IA…' };
  const teste = estado.wizard.iaTeste;
  if (teste && typeof teste === 'object') {
    if (teste.ok === true) return { classe: 'ok', texto: 'Ligação à IA pronta.' };
    return { classe: 'erro', texto: limparMensagem(teste.mensagem) || 'Não consegui confirmar a ligação à IA. Confirma os dados e tenta outra vez.' };
  }
  const prov = provedorEfetivoWizard();
  if (provedorLocal(prov)) {
    if (localGuardadoWizard()) return { classe: 'ok', texto: 'Há um LLM local já configurado com estes dados. Podes testar ou continuar.' };
    return { classe: '', texto: 'Indica a URL e o modelo do LLM local e clica «Testar» para confirmar a ligação.' };
  }
  const temChave = Boolean(estado.ia && estado.ia.chave_guardada);
  if (String(estado.wizard.iaChave || '').trim()) return { classe: '', texto: 'Chave por testar. Clica «Testar» para confirmar a ligação antes de continuares.' };
  if (temChave && estado.ia.provider === prov) return { classe: 'ok', texto: 'Há uma chave guardada neste computador. Podes testar ou continuar.' };
  if (temChave && estado.ia.provider !== prov) return { classe: 'aviso', texto: 'Há uma chave guardada, mas o fornecedor mudou. Cola a chave nova ou testa a ligação.' };
  return { classe: '', texto: 'Ainda não há chave guardada. Cola a chave da API e testa a ligação.' };
}

function atualizarControlosIAWizard() {
  const modoIA = estado.wizard.iaModo === 'ia';
  const btnTestar = $('#btn-ia-testar');
  const btnContinuar = $('#btn-ia-continuar');
  const btnSaltar = $('#btn-ia-saltar');
  const status = $('#ia-wizard-estado');
  if (btnTestar) {
    btnTestar.disabled = !modoIA || estado.wizard.iaTestando || estado.wizard.iaSalvando;
    btnTestar.textContent = estado.wizard.iaTestando ? 'A testar…' : 'Testar';
  }
  if (btnContinuar) {
    btnContinuar.disabled = estado.wizard.iaSalvando || estado.wizard.iaTestando || (modoIA && !podeContinuarComIAWizard());
    btnContinuar.textContent = estado.wizard.iaSalvando ? 'A guardar…' : 'Guardar e continuar';
  }
  if (btnSaltar) btnSaltar.disabled = estado.wizard.iaSalvando || estado.wizard.iaTestando;
  if (status) {
    const st = textoEstadoIAWizard();
    status.className = `estado-teste${st.classe ? ' ' + st.classe : ''}`;
    status.textContent = st.texto;
  }
}

function renderWizardPasso3() {
  const ia = estado.ia || {};
  const provs = provedoresIA();
  const localInicial = provedorLocal(provedorEfetivoWizard());

  function opcaoModo(valor, titulo, descricao) {
    const input = h('input', { type: 'radio', name: 'wizard-ia-modo', value: valor, checked: estado.wizard.iaModo === valor });
    input.addEventListener('change', () => {
      if (!input.checked) return;
      estado.wizard.iaModo = valor;
      const campos = $('#campos-ia-wizard');
      if (campos) campos.classList.toggle('oculto', valor !== 'ia');
      atualizarControlosIAWizard();
    });
    return h('label', { class: 'opcao-ia' }, input,
      h('span', {}, h('strong', {}, titulo), h('small', {}, descricao)));
  }

  const opcoes = h('div', { class: 'opcoes-ia', role: 'radiogroup', 'aria-label': 'Como preparar a proposta' },
    opcaoModo('regras', 'Só regras — sem rede, sem chave', 'Uso as regras e as calibrações guardadas. A IA não é contactada e o ficheiro nunca sai deste computador.'),
    opcaoModo('ia', 'Usar IA', 'Envio só o resumo da análise ao fornecedor que escolheres (API ou LLM local). O ficheiro nunca sai deste computador e a resposta é validada pelo código.'));

  const selectProv = h('select', { id: 'ia-wizard-provider' },
    PROVEDORES_ORDEM.map((id) => h('option', { value: id, selected: provedorEfetivoWizard() === id }, (provs[id] && provs[id].rotulo) || (PROVEDORES_FALLBACK[id] && PROVEDORES_FALLBACK[id].rotulo) || id)));
  const chave = h('input', {
    type: 'password', id: 'ia-wizard-key', maxlength: '500', autocomplete: 'new-password', spellcheck: 'false',
    placeholder: (ia.chave_guardada && (ia.provider === provedorEfetivoWizard())) ? 'Chave guardada — deixa vazio para manter' : (ia.chave_guardada ? 'Chave guardada — cola a nova, se mudaste de fornecedor' : 'Cola a chave da API'),
    value: estado.wizard.iaChave || '',
  });
  const modeloLocal = h('input', {
    type: 'text', id: 'ia-wizard-model', maxlength: '200', autocomplete: 'off', spellcheck: 'false',
    placeholder: 'Ex.: qwen2.5:7b, llama3.1:8b', value: estado.wizard.iaModelo || '',
  });
  const baseLocal = h('input', {
    type: 'text', id: 'ia-wizard-base-url', maxlength: '500', autocomplete: 'off', spellcheck: 'false',
    placeholder: baseLocalPadrao(), value: estado.wizard.iaBaseUrl || baseLocalPadrao(),
  });
  const btnTestar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-ia-testar' }, 'Testar');
  btnTestar.addEventListener('click', testarIAWizard);
  const status = h('div', { class: 'estado-teste', id: 'ia-wizard-estado', 'aria-live': 'polite' });

  selectProv.addEventListener('change', () => {
    estado.wizard.iaProvider = selectProv.value;
    estado.wizard.iaTeste = null;
    if (provedorLocal(selectProv.value)) {
      if (!estado.wizard.iaBaseUrl) estado.wizard.iaBaseUrl = (ia.provider === 'local' && ia.base_url) ? String(ia.base_url) : baseLocalPadrao();
      if (!estado.wizard.iaModelo) estado.wizard.iaModelo = ia.provider === 'local' ? String(ia.model || '') : '';
    } else {
      estado.wizard.iaModelo = '';
    }
    renderWizardPasso3();
  });
  chave.addEventListener('input', () => {
    estado.wizard.iaChave = chave.value;
    estado.wizard.iaTeste = null;
    atualizarControlosIAWizard();
  });
  modeloLocal.addEventListener('input', () => {
    estado.wizard.iaModelo = modeloLocal.value;
    estado.wizard.iaTeste = null;
    atualizarControlosIAWizard();
  });
  baseLocal.addEventListener('input', () => {
    estado.wizard.iaBaseUrl = baseLocal.value;
    estado.wizard.iaTeste = null;
    atualizarControlosIAWizard();
  });

  const camposIA = h('div', { class: `campos-ia${estado.wizard.iaModo === 'ia' ? '' : ' oculto'}`, id: 'campos-ia-wizard' },
    h('div', { class: 'form-grelha dois' },
      h('div', { class: 'campo' }, h('label', { for: 'ia-wizard-provider' }, 'Fornecedor'), selectProv),
      h('div', { class: `campo${localInicial ? ' oculto' : ''}` }, h('label', { for: 'ia-wizard-key' }, 'Chave da API'), chave),
      h('div', { class: `campo${localInicial ? '' : ' oculto'}` }, h('label', { for: 'ia-wizard-model' }, 'Modelo'), modeloLocal),
      h('div', { class: `campo campo-span2${localInicial ? '' : ' oculto'}` }, h('label', { for: 'ia-wizard-base-url' }, 'URL do servidor local'), baseLocal,
        h('p', { class: 'ajuda' }, 'Endereço compatível com OpenAI. Exemplos: Ollama http://127.0.0.1:11434/v1 · LM Studio http://127.0.0.1:1234/v1 · llama.cpp http://127.0.0.1:8080/v1. Só são aceites endereços locais ou da rede privada.'))),
    h('div', { class: 'deteccao-acoes', style: { marginTop: '12px' } },
      btnTestar,
      h('span', { class: `ajuda${localInicial ? ' oculto' : ''}`, style: { margin: '0', alignSelf: 'center' } }, 'A chave fica protegida neste computador e nunca é mostrada de volta.')),
    status,
    h('p', { class: `ajuda${localInicial ? ' oculto' : ''}` }, ia.chave_guardada
      ? 'Já existe uma chave guardada. Podes trocá-la aqui; ela nunca é devolvida à página.'
      : 'Ainda não há chave guardada. Podes configurar o modelo e o resto mais tarde em Avançado > IA.'),
    h('p', { class: `ajuda${localInicial ? '' : ' oculto'}` }, 'O LLM local não precisa de chave de API. Só o teu computador ou a tua rede privada recebem o resumo da análise; nada é enviado para a internet pelo PrintPilot.'));

  const corpo = h('div', {}, opcoes, camposIA,
    h('p', { class: 'nota', style: { marginTop: '16px' } }, 'A IA é opcional. Sem ligação ou com falha, a proposta continua a ser feita com as regras e as calibrações aceites.'));

  const btnVoltar = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Voltar');
  btnVoltar.addEventListener('click', () => {
    if (estado.wizard.iaSalvando || estado.wizard.iaTestando) return;
    estado.wizard.passo = 2;
    renderWizard();
  });
  const btnSaltar = h('button', { class: 'btn btn-fantasma', type: 'button', id: 'btn-ia-saltar' }, 'Saltar por agora');
  btnSaltar.addEventListener('click', () => {
    if (estado.wizard.iaSalvando || estado.wizard.iaTestando) return;
    estado.wizard.passo = 4;
    renderWizard();
  });
  const btnContinuar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-ia-continuar' }, 'Guardar e continuar');
  btnContinuar.addEventListener('click', guardarIAWizard);

  const acoes = h('div', { class: 'wizard-acoes' },
    h('div', { class: 'lado' }, btnVoltar),
    h('p', { class: 'nota-salto' }, 'Saltar não altera a configuração de IA atual.'),
    h('div', { class: 'lado' }, btnSaltar, btnContinuar));
  molduraWizard(3, 'Queres ajuda da IA ou preferes ficar só pelas regras?', 'As regras e as calibrações funcionam sempre. A IA é opcional e só é usada se a escolheres e estiver pronta.', corpo, acoes);
  atualizarControlosIAWizard();
}

async function testarIAWizard() {
  if (estado.wizard.iaTestando) return;
  const prov = provedorEfetivoWizard();
  const local = provedorLocal(prov);
  const modelo = local ? modeloEfetivoWizard() : '';
  const baseUrl = local ? baseUrlEfetivaWizard() : '';
  const chave = String(estado.wizard.iaChave || '');
  const temGuardada = Boolean(estado.ia && estado.ia.chave_guardada && estado.ia.provider === prov);
  if (local && !modelo) {
    estado.wizard.iaTeste = { ok: false, provider: prov, codigo: 'ia-sem-modelo', mensagem: 'Falta o modelo de IA. Escreve o nome do modelo do fornecedor.' };
    atualizarControlosIAWizard();
    return;
  }
  if (!local && !chave.trim() && !temGuardada) {
    estado.wizard.iaTeste = { ok: false, provider: prov, codigo: 'ia-sem-chave', mensagem: 'Falta a chave da API. Cola a chave e tenta outra vez.' };
    atualizarControlosIAWizard();
    return;
  }
  estado.wizard.iaTestando = true;
  estado.wizard.iaTeste = null;
  atualizarControlosIAWizard();
  const payload = { provider: prov };
  if (local) {
    payload.model = modelo;
    payload.base_url = baseUrl;
  } else if (chave.trim()) {
    payload.api_key = chave;
  }
  try {
    const resposta = await api('POST', '/api/ia/testar', payload);
    const r = (resposta && resposta.resultado) || {};
    estado.wizard.iaTeste = {
      ok: r.ok === true,
      provider: prov,
      model: modelo,
      base_url: baseUrl,
      codigo: r.codigo || (r.ok === true ? 'ia-teste-ok' : 'ia-teste-falhou'),
      mensagem: limparMensagem(r.mensagem || (r.ok === true ? 'Ligação à IA pronta.' : 'Não consegui confirmar a ligação à IA.')),
    };
  } catch (e) {
    estado.wizard.iaTestando = false;
    atualizarControlosIAWizard();
    if (e && e.codigo === 'sem-servidor') {
      mostrarErro(e, { contexto: 'ia', tentar: testarIAWizard });
    } else {
      erroWizardInline('Não consegui testar a ligação à IA', limparMensagem(e && e.message) || 'Tenta outra vez.');
    }
    return;
  }
  estado.wizard.iaTestando = false;
  atualizarControlosIAWizard();
}

async function guardarIAWizard() {
  if (estado.wizard.iaSalvando || estado.wizard.iaTestando) return;
  const modo = estado.wizard.iaModo === 'ia' ? 'ia' : 'regras';
  if (modo === 'ia' && !podeContinuarComIAWizard()) {
    atualizarControlosIAWizard();
    erroWizardInline('Ainda falta confirmar a IA', 'Testa a ligação com os dados indicados ou continua só com as regras. Se já houver uma chave guardada para este fornecedor, podes continuar sem testar.');
    const btnTestar = $('#btn-ia-testar');
    if (btnTestar) { try { btnTestar.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  estado.wizard.iaSalvando = true;
  estado.wizard.erro = null;
  limparErroWizard();
  atualizarControlosIAWizard();
  const prov = provedorEfetivoWizard();
  const local = provedorLocal(prov);
  const chave = String(estado.wizard.iaChave || '');
  let payload;
  if (modo === 'ia') {
    payload = { provider: prov, enabled: true };
    if (local) {
      payload.model = modeloEfetivoWizard();
      payload.base_url = baseUrlEfetivaWizard();
    } else if (chave.trim()) {
      payload.api_key = chave;
    }
  } else {
    payload = { enabled: false };
  }
  try {
    const resposta = await api('POST', '/api/ia/config', payload);
    estado.ia = resposta.config || estado.ia || {};
    estado.wizard.iaSalvando = false;
    estado.wizard.iaChave = '';
    estado.wizard.iaTeste = null;
    estado.wizard.passo = 4;
    renderWizard();
  } catch (e) {
    estado.wizard.iaSalvando = false;
    atualizarControlosIAWizard();
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'ia', tentar: guardarIAWizard });
    } else {
      erroWizardInline('Não consegui guardar a configuração de IA', limparMensagem(e && e.message) || 'Confirma os dados e tenta outra vez.');
    }
  }
}

function resumoSlotsHTML(slots) {
  const preenchidos = normalizarSlotsLocais(slots).filter((s) => s.material);
  if (!preenchidos.length) return h('span', { class: 'nota' }, 'Nenhuma bobina configurada. Podes preencher em Avançado > Slots.');
  return h('div', { class: 'resumo-slots' }, preenchidos.map((s) => h('span', { class: 'slot-resumo' },
    corChip(s.cor),
    h('strong', {}, `Slot ${s.indice}`),
    ` ${s.material}`,
    s.marca ? h('span', { 'data-i18n-ignore': '' }, ` · ${s.marca}`) : '',
    hexValido(s.cor) || s.cor ? h('span', { 'data-i18n-ignore': '' }, ` · ${s.cor}`) : '',
    s.nome ? h('span', { 'data-i18n-ignore': '' }, ` · ${s.nome}`) : '')));
}

function renderWizardPasso4() {
  const det = (estado.assistente && estado.assistente.deteccao) || {};
  const marcaId = String(det.marca_id || 'anycubic');
  const marcaSt = marcasDeteccao(det).find((x) => x.marca_id === marcaId) || vistaSlicer(det);
  const slicerNome = String(marcaSt.slicer_nome || det.slicer_nome || 'Slicer');
  const slicerInstalado = Boolean(marcaSt.slicer_instalado || (marcaSt.exe && marcaSt.exe_existe));
  const slicerVersao = String(marcaSt.versao || '').trim();
  const slicerExe = String(marcaSt.exe || det.slicer_exe || '');
  const ia = estado.ia || {};
  const iaLigada = iaAtiva();
  const iaTexto = iaLigada
    ? `Usar IA · ${rotuloProvedor(ia.provider)}${ia.model ? ' · ' + ia.model : ''}`
    : (ia.enabled === false && (ia.chave_guardada || provedorLocal(ia.provider)) ? 'Só regras (IA desligada).' : 'Só regras (sem rede, sem chave).');
  const bicoTxt = `${fmtNum(Number(estado.wizard.bico || bicoAssistente()), 2)} mm`;
  const migracao = migracaoIndicaImportacao() ? textoSobreMigracao() : '';

  const resumo = h('div', { class: 'resumo-final' },
    h('div', { class: 'resumo-item' },
      h('span', { class: 'resumo-rotulo' }, 'Slicer'),
      h('span', { class: 'resumo-valor' }, slicerInstalado
        ? `${slicerNome}${slicerVersao ? ' ' + slicerVersao : ''}${slicerExe ? ' · ' + slicerExe : ''}`
        : (marcaId === 'anycubic'
          ? 'Sem slicer. Preparo com os perfis incluídos, mas não valido nem abro automaticamente.'
        : 'Sem slicer instalado. A marca não é oferecida até o instalares.'))),
    h('div', { class: 'resumo-item' },
      h('span', { class: 'resumo-rotulo' }, 'Impressora e bico'),
      h('span', { class: 'resumo-valor' }, `${String(det.impressora || IMPRESSORA)} · bico ${bicoTxt}`)),
    h('div', { class: 'resumo-item' },
      h('span', { class: 'resumo-rotulo' }, 'Bobinas'),
      h('div', { class: 'resumo-valor' }, resumoSlotsHTML(estado.slots))),
    h('div', { class: 'resumo-item' },
      h('span', { class: 'resumo-rotulo' }, 'IA'),
      h('span', { class: 'resumo-valor' }, iaTexto)),
    migracao ? h('div', { class: 'resumo-item' },
      h('span', { class: 'resumo-rotulo' }, 'Dados'),
      h('span', { class: 'resumo-valor' }, badge('Importado', 'ok'), ' ', migracao)) : null);

  const corpo = h('div', {}, resumo,
    h('p', { class: 'nota', style: { marginTop: '16px' } }, 'Tudo isto pode ser mudado mais tarde. O importante é que o original fica sempre intacto e nada é impresso sem ti.'));

  const btnAvancado = h('button', { class: 'link-botao', type: 'button' }, 'Avançado');
  btnAvancado.addEventListener('click', () => abrirAvancado('slots', { origem: 'assistente' }));
  const btnLinks = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-wizard-ligacoes' }, 'Configurar ligações');
  btnLinks.addEventListener('click', () => concluirAssistente('ligacoes'));
  const btnComecar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-wizard-comecar' }, 'Começar a preparar');
  btnComecar.addEventListener('click', () => concluirAssistente('inicio'));
  const estadoLinha = h('span', { class: 'estado-inline', id: 'wizard-estado', 'aria-live': 'polite' });

  const acoes = h('div', { class: 'wizard-acoes' },
    h('div', { class: 'lado' }, btnLinks),
    h('div', { class: 'lado' }, estadoLinha, btnComecar));

  molduraWizard(4, 'Tudo pronto. Podes mudar tudo em Avançado.', 'Vê só se está tudo certo. Ainda não criei nem abri nenhum ficheiro.', corpo, acoes);
  const nota = h('p', { class: 'nota', style: { marginTop: '16px' } }, 'Podes mudar tudo em ', btnAvancado, '.');
  const cabeca = $('.assistente-cartao .wizard-cabeca');
  if (cabeca) {
    const titulo = cabeca.querySelector('.titulo-secao');
    if (titulo) titulo.textContent = 'Tudo pronto. Vê só se está tudo certo.';
    cabeca.append(nota);
  }
}

async function concluirAssistente(destino) {
  if (estado.wizard.salvando) return;
  estado.wizard.salvando = true;
  const btnComecar = $('#btn-wizard-comecar');
  const btnLinks = $('#btn-wizard-ligacoes');
  const estadoEl = $('#wizard-estado');
  for (const b of [btnComecar, btnLinks]) if (b) b.disabled = true;
  if (estadoEl) estadoEl.textContent = 'A guardar…';
  try {
    const resposta = await api('POST', '/api/assistente', { concluido: true });
    estado.assistente = resposta;
    estado.wizard.salvando = false;
    estado.wizard.iniciado = false;
    estado.wizard.passo = 1;
    if (destino === 'ligacoes') {
      abrirAvancado('ligacoes', { origem: null });
    } else {
      estado.maisObjetivosAberto = false;
      mostrarTela('inicio');
      limparAvisoInicio();
      renderInicio();
      toast('Tudo pronto. Escolhe um ficheiro para preparar.');
    }
    setTimeout(() => { pollPendentes(); }, 350);
  } catch (e) {
    estado.wizard.salvando = false;
    for (const b of [btnComecar, btnLinks]) if (b) b.disabled = false;
    if (estadoEl) estadoEl.textContent = '';
    mostrarErro(e, { contexto: 'assistente', tentar: () => concluirAssistente(destino) });
  }
}

function voltarDoAvancado() {
  if (estado.assistente && estado.assistente.primeira_abertura === true) {
    const passo = Math.min(4, Math.max(1, estado.wizard.passo || 1));
    estado.wizard = { iniciado: false, passo };
    iniciarWizard(passo);
  } else {
    irParaInicio();
  }
}

/* ---------- Revisão ---------- */

function classificarBloqueio(codigo) {
  const c = String(codigo || '').toLowerCase();
  const abas = [];
  if (/025|calibra/.test(c)) abas.push('calibracoes');
  if (/slot|material|cor(es)?-|mapeamento|filament|demasiados/.test(c) && !/025|calibra/.test(c)) abas.push('slots');
  if (/perfil|base-oficial|recomendacao|slicer/.test(c) && !/025|calibra/.test(c) && !/slot|material/.test(c)) abas.push('maquina');
  if (!abas.length) abas.push('slots', 'calibracoes');
  return abas;
}

function rotuloOrigemAlteracao(origem) {
  const o = String(origem || '');
  if (o === 'regra_receita') return 'Receita determinística';
  if (o === 'calibracao_bobina' || o === 'calibracao_usuario') return 'Calibração aceite da bobina';
  if (o === 'ia_validada') return 'IA validada';
  if (o === 'correcao_opcional') return 'Correção opcional pedida';
  if (o === 'otimizador_impressao') return 'Otimizador de parâmetros (opt-in)';
  return 'Perfil oficial';
}

function valorDiffChave(item, campo) {
  // Devolve o elemento seguro da célula: resumo curto e «Ver valor completo»
  // quando o valor for longo/tabela interna. O texto integral nunca é HTML.
  if (!item || typeof item !== 'object') return fmtValor(item);
  const ehRemovida = campo === 'de' && item.valor_anterior !== undefined && item.para === undefined && item.de === undefined;
  const resumo = campo === 'de'
    ? (item.resumo_de || (item.de !== undefined ? fmtValor(item.de) : (ehRemovida ? fmtValor(item.valor_anterior) : '—')))
    : (item.resumo_para || fmtValor(item.para));
  const completo = campo === 'de' ? (item.completo_de || item.de) : (item.completo_para || item.para);
  const longo = campo === 'de' ? Boolean(item.completo_de || item.resumo_de) : Boolean(item.completo_para || item.resumo_para);
  if (!longo) return resumo;
  const det = h('details', { class: 'valor-completo' },
    h('summary', {}, 'Ver valor completo'),
    h('pre', { class: 'valor-bruto' }, String(completo === undefined || completo === null ? '' : completo)));
  return h('div', { class: 'valor-resumo' }, h('span', {}, String(resumo)), det);
}

function motivoDiff(item) {
  if (!item || typeof item !== 'object') return '';
  if (item.tabela_interna) return String(item.motivo || 'Valor do perfil oficial guardado como está; regula o fluxo de plástico nas acelerações e curvas.');
  return String(item.motivo || '—');
}

function construirTabelaDiff(plano, opcoes = {}) {
  const d = (plano && plano.diff) || {};
  const alt = Array.isArray(d.alteracoes) ? d.alteracoes : [];
  const rem = Array.isArray(d.removidas) ? d.removidas : [];
  const mant = Array.isArray(d.mantidas) ? d.mantidas : [];
  const cont = d.contagem || {};
  const totalAlt = cont.alteradas !== undefined ? cont.alteradas : alt.length;
  const totalRem = cont.removidas !== undefined ? cont.removidas : rem.length;
  const totalMant = cont.mantidas !== undefined ? cont.mantidas : mant.length;
  const raiz = h('div', {});
  raiz.append(h('p', { class: 'contagem-diff' },
    `${plural(totalAlt, 'alteração', 'alterações')} · ${plural(totalRem, 'removida', 'removidas')} · ${plural(totalMant, 'mantida', 'mantidas')}`));
  if (d.tipo) raiz.append(h('p', { class: 'ajuda', style: { margin: '0 0 8px' } }, String(d.tipo)));
  if (alt.length || rem.length) {
    const linhas = [];
    for (const item of alt) {
      const x = item && typeof item === 'object' ? item : {};
      const nome = x.rotulo || x.chave || '—';
      linhas.push(h('tr', {},
        h('td', {}, h('strong', { class: 'quebrado' }, String(nome)),
          x.rotulo && x.chave && x.rotulo !== x.chave ? h('div', { class: 'ajuda' }, String(x.chave)) : null,
          x.categoria === 'adicionada' ? h('div', { class: 'ajuda' }, badge('nova', 'info')) : null),
        h('td', { class: 'valor-atual quebrado' }, valorDiffChave(x, 'de')),
        h('td', { class: 'valor-proposto quebrado' }, valorDiffChave(x, 'para')),
        h('td', { class: 'motivo-cell quebrado' },
          x.origem ? h('div', { class: 'ajuda' }, 'Origem: ', h('span', {}, rotuloOrigemAlteracao(x.origem))) : null,
          x.explicacao && x.explicacao.o_que ? h('div', { class: 'ajuda' }, String(x.explicacao.o_que)) : null,
          x.explicacao && x.explicacao.porque ? h('div', { class: 'ajuda' }, String(x.explicacao.porque)) : null,
          x.explicacao && x.explicacao.compromisso ? h('div', { class: 'ajuda' }, String(x.explicacao.compromisso)) : null,
          motivoDiff(x),
          x.motivo_ia ? h('div', { class: 'ajuda' }, 'IA: ' + String(x.motivo_ia)) : null)));
    }
    for (const item of rem) {
      const x = item && typeof item === 'object' ? item : { chave: String(item || '') };
      linhas.push(h('tr', {},
        h('td', {}, h('strong', { class: 'quebrado' }, String(x.chave || '—')), h('div', { class: 'ajuda' }, badge('removida', 'aviso'))),
        h('td', { class: 'valor-atual quebrado' }, valorDiffChave(x, 'de')),
        h('td', { class: 'valor-proposto quebrado' }, '—'),
        h('td', { class: 'motivo-cell quebrado' }, motivoDiff(x))));
    }
    const tabela = h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Definição'), h('th', {}, 'Atual'), h('th', {}, 'Proposto'), h('th', {}, 'Motivo'))),
      h('tbody', {}, linhas));
    raiz.append(h('div', { class: `tabela-rolagem${opcoes.curta ? ' curta' : ''}`, tabindex: '0', role: 'region', 'aria-label': 'Alterações propostas face aos valores atuais' }, tabela));
  } else {
    raiz.append(h('p', { class: 'nota' }, 'Sem alterações propostas face aos valores atuais.'));
  }
  if (mant.length) {
    const det = h('details', { class: 'mais-definicoes' },
      h('summary', {}, `Ver todas as definições (${totalMant} mantidas)`));
    const itens = [];
    const limite = 400;
    for (const m of mant.slice(0, limite)) {
      if (typeof m === 'string') {
        itens.push(h('li', {}, h('code', {}, m)));
      } else if (m && typeof m === 'object') {
        const chave = m.chave || m.rotulo || '';
        const valor = m.valor !== undefined && m.valor !== null ? ` — ${fmtValor(m.valor)}` : '';
        const rotulo = m.rotulo && m.chave && m.rotulo !== m.chave ? ` · ${m.rotulo}` : '';
        itens.push(h('li', {}, h('code', {}, String(chave || '—')), `${rotulo}${valor}`));
      }
    }
    if (mant.length > limite) itens.push(h('li', {}, `… e mais ${mant.length - limite} definições no relatório do plano.`));
    det.append(h('div', { class: 'definicoes-conteudo' },
      h('div', { class: 'definicoes-rolagem' }, h('ul', { class: 'lista-simples' }, itens))));
    raiz.append(det);
  }
  return raiz;
}

function resumoPlacasValidacao(plates) {
  const arr = Array.isArray(plates) ? plates : [];
  let camadas = 0;
  let temCamadas = false;
  let tempo = 0;
  let temTempo = false;
  let gramas = 0;
  let temGramas = false;
  const itens = [];
  for (const p of arr) {
    if (!p || typeof p !== 'object') continue;
    const layers = Number(p.layers);
    const temLayer = Number.isFinite(layers) && layers > 0;
    if (temLayer) { camadas += layers; temCamadas = true; }
    const t = parseTempoTexto(p.time_normal);
    if (t !== null) { tempo += t; temTempo = true; }
    const g = somarGramas(p.filament_g);
    if (g !== null) { gramas += g; temGramas = true; }
    itens.push({ layers: temLayer ? layers : null, tempo: t, tempoTexto: String(p.time_normal || ''), gramas: g, grausMesa: p.bed_temperature });
  }
  return {
    placas: arr.length,
    camadas: temCamadas ? camadas : null,
    tempo: temTempo ? tempo : null,
    gramas: temGramas ? gramas : null,
    itens,
  };
}

function validacaoSemSlicer(validacao) {
  if (!validacao || !validacao.fatiamento) return false;
  return validacao.fatiamento.sem_slicer === true || validacao.fatiamento.codigo === 'slicer-ausente';
}

function mesmoCaminhoLocal(a, b) {
  const normal = (v) => String(v || '').trim().replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
  return normal(a) === normal(b);
}

/* v0.9.1 Fase 2: validação estrutural OK + fatiamento evitado pela guarda
   anti-crash. O backend continua a conferir SHA-256, original e membros
   protegidos; o UI só decide se mostra o botão «Abrir no slicer». */
function validacaoAberturaEstrutural(validacao, plano) {
  if (!validacao || validacao.valido === true) return false;
  const est = validacao.estrutural;
  const fat = validacao.fatiamento;
  if (!est || est.ok !== true) return false;
  if (!fat || !(fat.prevenido === true || fat.codigo === 'slicer-crash-prevenido') || fat.ok === true) return false;
  const pid = plano && plano.plano_id ? String(plano.plano_id) : '';
  if (validacao.plano_id && pid && String(validacao.plano_id) !== pid) return false;
  const saida = plano && plano.saida_3mf ? String(plano.saida_3mf) : '';
  if (validacao.arquivo_saida && saida && !mesmoCaminhoLocal(validacao.arquivo_saida, saida)) return false;
  const sha = String(validacao.arquivo_saida_sha256 || '');
  return /^[0-9a-fA-F]{64}$/.test(sha);
}

function mapeamentoStl(plano) {
  const opcoes = plano.opcoes || {};
  const slots = normalizarSlotsLocais(opcoes.slots);
  const rec = plano.recomendacoes_stl || {};
  let indice = Number(rec.slot_material);
  if (!Number.isInteger(indice) || indice < 1 || indice > 4) {
    const primeiro = slots.find((s) => s.material);
    indice = primeiro ? primeiro.indice : null;
  }
  const slot = indice ? slotDoIndice(indice, slots) : null;
  return { slot, material: rec.material || (slot && slot.material) || '' };
}

function blocoMapeamento(plano) {
  const raiz = h('section', { class: 'bloco-revisao', 'aria-labelledby': 'mapeamento-titulo' },
    h('h3', { id: 'mapeamento-titulo' }, 'Cores e bobinas'));
  raiz.append(h('p', { class: 'ajuda', style: { marginBottom: '10px' } }, 'Assim ficam associadas as cores do ficheiro aos quatro slots físicos.'));
  const m = Array.isArray(plano.mapeamento_filamentos) ? plano.mapeamento_filamentos : [];
  const linhas = [];
  if (m.length) {
    for (const item of m) {
      const x = item && typeof item === 'object' ? item : {};
      const slotNum = x.slot;
      const nota = [];
      if (x.calibracao) nota.push(badge('Calibração usada', 'ok'));
      if (x.suficiente === false) nota.push(badge('Confirmar cor', 'aviso'));
      if (x.slot_reutilizado) nota.push(badge('Slot partilhado', 'aviso'));
      if (x.material_compativel === false) nota.push(badge('Material diferente', 'erro'));
      if (!nota.length) nota.push(h('span', { class: 'ajuda' }, '—'));
      linhas.push(h('tr', {},
        h('td', {},
          h('strong', {}, `#${x.indice_origem !== undefined ? x.indice_origem : '—'}`), ' ',
          corChip(x.cor_origem),
          h('span', { class: 'quebrado' }, x.cor_origem ? String(x.cor_origem) : 'Sem cor declarada'),
          h('div', { class: 'ajuda' }, String(x.material_origem || 'material não indicado'))),
        h('td', {},
          slotNum !== null && slotNum !== undefined ? h('strong', {}, `Slot ${slotNum}`) : '—',
          x.slot_reutilizado ? h('div', { class: 'ajuda' }, 'reutilizado') : null),
        h('td', {},
          slotNum !== null && slotNum !== undefined
            ? h('span', {}, h('span', { class: 'quebrado' }, x.slot_nome || 'sem nome'), ' · ', corChip(x.slot_cor), ' ',
              h('span', { class: 'quebrado' }, x.slot_cor || 'sem cor'), ' · ', h('span', { class: 'quebrado' }, x.slot_material || 'sem material'))
            : '—'),
        h('td', {}, h('div', { class: 'plano-linha-badges' }, nota))));
    }
  } else if (plano.tipo === 'stl') {
    const stl = mapeamentoStl(plano);
    const s = stl.slot;
    linhas.push(h('tr', {},
      h('td', {}, h('strong', {}, 'STL sem paleta'), h('div', { class: 'ajuda' }, stl.material ? `material ${stl.material}` : 'material pelo slot')),
      h('td', {}, s ? h('strong', {}, `Slot ${s.indice}`) : '—'),
      h('td', {}, s ? h('span', {}, s.nome ? h('span', { class: 'quebrado', 'data-i18n-ignore': '' }, s.nome) : 'sem nome', ' · ', corChip(s.cor), ' ', s.cor ? h('span', { class: 'quebrado', 'data-i18n-ignore': '' }, s.cor) : 'sem cor', ' · ', h('span', { class: 'quebrado' }, s.material || 'sem material')) : 'Sem slot preenchido'),
      h('td', {}, h('span', { class: 'ajuda' }, s ? 'A peça sai com a cor do slot.' : 'Preenche um slot.'))));
    raiz.append(h('p', { class: 'ajuda', style: { marginBottom: '8px' } }, 'Um STL não traz cores: o material e a cor vêm do slot indicado.'));
  } else {
    raiz.append(h('p', { class: 'nota' }, 'Este plano não tem um mapeamento de cores para mostrar.'));
  }
  if (linhas.length) {
    raiz.append(h('div', { class: 'tabela-rolagem', tabindex: '0', role: 'region', 'aria-label': 'Mapeamento de cores para slots' },
      h('table', { class: 'tabela' },
        h('thead', {}, h('tr', {}, h('th', {}, 'No ficheiro'), h('th', {}, 'Slot'), h('th', {}, 'Bobina no slot'), h('th', {}, 'Nota'))),
        h('tbody', {}, linhas))));
  }
  return raiz;
}

function blocoComparacao(plano) {
  const comp = plano.comparacao;
  if (comp && comp.disponivel !== true && (comp.codigo === 'slicer-crash-prevenido' || comp.codigo === 'comparacao-multi-grupo' || comp.codigo === 'comparacao-sem-encaixe')) {
    return h('section', { class: 'bloco-revisao', 'aria-labelledby': 'comparacao-titulo' },
      h('h3', { id: 'comparacao-titulo' }, 'Tempo e consumo estimados'),
      h('p', { class: 'nota' }, String(comp.motivo || 'A comparação antes/depois não foi executada.')));
  }
  if (!comp || comp.disponivel !== true || comp.executado === false) return null;
  const antes = comp.antes || {};
  const depois = comp.depois || {};
  const dif = comp.diferenca || {};
  const cartao = (classe, rotulo, obj) => h('div', { class: `comp-cartao ${classe}` },
    h('p', { class: 'comp-rotulo' }, rotulo),
    h('div', { class: 'comp-valor' }, obj.tempo_texto || '—'),
    h('p', { class: 'comp-linha' },
      obj.consumo_g !== null && obj.consumo_g !== undefined ? `${fmtNum(obj.consumo_g, 2)} g` : '—',
      obj.camadas ? ` · ${fmtNum(obj.camadas, 0)} camadas` : '',
      obj.placas ? ` · ${plural(Number(obj.placas), 'placa', 'placas')}` : ''));
  const delta = h('div', { class: 'comp-cartao delta' },
    h('p', { class: 'comp-rotulo' }, 'Diferença'),
    h('div', { class: 'comp-valor' }, fmtDeltaTempo(dif.tempo_s)),
    h('p', { class: 'comp-linha' }, 'Tempo estimado'),
    h('p', { class: 'comp-linha' }, 'Consumo: ', fmtDelta(dif.consumo_g, 'g')));
  const secao = h('section', { class: 'bloco-revisao', 'aria-labelledby': 'comparacao-titulo' },
    h('h3', { id: 'comparacao-titulo' }, 'Tempo e consumo estimados'),
    h('p', { class: 'ajuda', style: { marginBottom: '10px' } }, 'O slicer fatiou uma cópia antes e outra depois, neste computador. São estimativas, não medições da impressora.'),
    h('div', { class: 'comparacao' }, cartao('antes', 'Antes', antes), cartao('depois', 'Depois', depois), delta));
  if (comp.nota) secao.append(h('p', { class: 'comparacao-nota' }, String(comp.nota)));
  return secao;
}

function blocoIARevisao(plano) {
  const ia = plano.ia || {};
  const ok = ia.estado === 'ok';
  const raiz = h('section', { class: 'bloco-revisao bloco-ia', 'aria-labelledby': 'ia-estado-titulo' },
    h('div', { class: 'linha-titulo' },
      h('h3', { id: 'ia-estado-titulo' }, 'Estado da IA'),
      badge(ok ? 'Proposta da IA validada' : 'Só regras', ok ? 'ok' : 'neutro')));
  if (ok) {
    raiz.append(h('p', { class: 'nota' },
      'A IA sugeriu ajustes e o código validou a proposta',
      ia.fornecedor || ia.modelo ? ` (${limparMensagem(ia.fornecedor || '')}${ia.modelo ? ' · ' + limparMensagem(ia.modelo) : ''})` : '',
      '. As calibrações aceites continuam a prevalecer.'));
  } else if (ia.estado === 'fallback') {
    raiz.append(h('p', { class: 'nota' }, 'A IA não foi usada nesta proposta. O plano foi feito com as regras e as calibrações guardadas; a chamada à IA não chegou a concluir.'));
  } else if (ia.estado === 'nao_executada') {
    raiz.append(h('p', { class: 'nota' }, 'A IA não foi chamada porque o plano tem bloqueios. O plano foi feito com as regras e as calibrações guardadas.'));
  } else {
    raiz.append(h('p', { class: 'nota' }, 'A IA não foi usada nesta proposta. O plano foi feito com as regras e as calibrações guardadas.'));
  }
  return raiz;
}

function blocoCabimentoMesa(plano) {
  const cab = plano && plano.cabimento;
  if (!cab) return null;
  const mm = Array.isArray(cab.dimensoes_mm) && cab.dimensoes_mm.length >= 3 ? cab.dimensoes_mm : null;
  const cm = mm ? (Array.isArray(cab.dimensoes_cm) ? cab.dimensoes_cm : mm.map((v) => Number(v) / 10)) : null;
  const mesa = cab.mesa || {};
  const excede = Array.isArray(cab.excede) ? cab.excede : [];
  const sec = h('section', { class: 'bloco-revisao bloco-cabimento', id: 'revisao-cabimento', 'aria-labelledby': 'cabimento-titulo' },
    h('h3', { id: 'cabimento-titulo' }, 'Tamanho da peça e mesa da impressora'));
  sec.append(h('p', {}, mm ? `Peça: ${mm.map((v) => fmtNum(Number(v), 1)).join(' × ')} mm (${cm.map((v) => fmtNum(Number(v), 2)).join(' × ')} cm).` : 'Não foi possível medir as dimensões da peça.'));
  if (cab.multi_grupo === true) {
    const infoG = cab.grupos && typeof cab.grupos === 'object' ? cab.grupos : {};
    const qtd = Number(infoG.quantidade || 0);
    const tipo = infoG.tipo === 'tabuleiros' ? 'tabuleiros' : 'objetos/peças';
    const glob = Array.isArray(cab.dimensoes_globais_mm) ? cab.dimensoes_globais_mm : null;
    sec.append(h('p', {}, `Este 3MF tem ${qtd} ${tipo} no mesmo ficheiro. A verificação de mesa é feita por tabuleiro/objeto (o maior mede ${mm ? mm.map((v) => fmtNum(Number(v), 1)).join(' × ') + ' mm' : '—'}); não somo a distância entre tabuleiros diferentes.`));
    if (glob) sec.append(h('p', { class: 'ajuda' }, `Caixa global ilustrativa de todos os tabuleiros juntos: ${glob.map((v) => fmtNum(Number(v), 1)).join(' × ')} mm (não é uma peça única).`));
  }
  if (mesa.disponivel) {
    sec.append(h('p', {}, `Mesa real de ${mesa.rotulo || mesa.impressora || 'impressora escolhida'}: ${fmtNum(Number(mesa.x_mm), 1)} × ${fmtNum(Number(mesa.y_mm), 1)} × ${fmtNum(Number(mesa.z_mm), 1)} mm.`));
    if (excede.length) {
      sec.append(h('p', { class: 'bloco-erro-inline' }, `A peça excede a mesa em ${excede.join(', ')}.`));
    } else if (cab.cabe === true) {
      sec.append(h('p', {}, 'A peça cabe na mesa nas dimensões X, Y e Z.'));
    } else {
      sec.append(h('p', {}, 'Não foi possível confirmar se a peça cabe na mesa.'));
    }
  } else {
    sec.append(h('p', {}, `Não foi possível confirmar se a peça cabe na mesa: ${mesa.motivo || 'o perfil da impressora não declara as dimensões úteis'}.`));
  }
  if (excede.length) {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-ir-divisao' }, 'Abrir Suportes e divisão do modelo');
    btn.addEventListener('click', () => {
      const alvo = document.getElementById('bloco-divisao');
      if (alvo) {
        alvo.scrollIntoView({ behavior: 'smooth', block: 'start' });
        const titulo = alvo.querySelector('h3');
        if (titulo) { titulo.setAttribute('tabindex', '-1'); try { titulo.focus({ preventScroll: true }); } catch (e) { /* opcional */ } }
      }
    });
    sec.append(btn);
  }
  const esc = cab.escala_polegadas || {};
  if (esc.detectada) {
    const conv = Array.isArray(esc.dimensoes_convertidas_mm) ? esc.dimensoes_convertidas_mm : [];
    sec.append(h('p', { class: 'ajuda' }, `A maior dimensão tem menos de 10 mm — provável erro de polegadas. Convertida para milímetros (×25,4): ${conv.map((v) => fmtNum(Number(v), 1)).join(' × ')} mm.`));
  }
  const ass = cab.assento || {};
  if (ass.fora_da_mesa) {
    sec.append(h('p', { class: 'ajuda' }, `A base não assenta na mesa: Z mínimo ${fmtNum(Number(ass.min_z_mm), 2)} mm (tolerância ${fmtNum(Number(ass.tolerancia_mm), 2)} mm).`));
  }
  const corr = cab.correcoes_disponiveis || {};
  if (!corr.escala_polegadas && !corr.assentar_mesa) {
    if (corr.motivo) sec.append(h('p', { class: 'ajuda' }, String(corr.motivo)));
    return sec;
  }
  const aplicado = Boolean(plano.aplicado_em);
  const caixas = h('div', { class: 'cabimento-correcoes' });
  if (corr.escala_polegadas) {
    const id = 'corr-escala-polegadas';
    const corrAplic = plano.correcoes_geom_aplicadas || {};
    const chk = h('input', { type: 'checkbox', id, checked: Boolean(plano.correcoes_ui_escala || corrAplic.escala_polegadas) });
    chk.addEventListener('change', () => { plano.correcoes_ui_escala = chk.checked; });
    const prev = (cab.correcoes_previstas || {}).escala_polegadas || {};
    const dims = Array.isArray(prev.dimensoes_mm) ? prev.dimensoes_mm : [];
    caixas.append(h('label', { for: id, class: 'campo-check' }, chk, ' Converter escala de polegadas para milímetros (×25,4) na cópia nova'),
      h('p', { class: 'ajuda' }, dims.length ? `Dimensões previstas: ${dims.map((v) => fmtNum(Number(v), 1)).join(' × ')} mm${prev.cabe === false ? ' — continua a exceder a mesa.' : (prev.cabe === true ? ' — cabe na mesa.' : '')}` : 'A cópia nova será convertida ×25,4; o original não é alterado.'));
  }
  if (corr.assentar_mesa) {
    const id = 'corr-assentar-mesa';
    const corrAplic2 = plano.correcoes_geom_aplicadas || {};
    const chk = h('input', { type: 'checkbox', id, checked: Boolean(plano.correcoes_ui_assentar || corrAplic2.assentar_mesa) });
    chk.addEventListener('change', () => { plano.correcoes_ui_assentar = chk.checked; });
    caixas.append(h('label', { for: id, class: 'campo-check' }, chk, ' Assentar a peça na mesa (base em Z=0) na cópia nova'),
      h('p', { class: 'ajuda' }, 'A cópia nova é deslocada em Z para a base tocar na mesa; as dimensões mantêm-se.'));
  }
  if (aplicado) {
    caixas.querySelectorAll('input[type="checkbox"]').forEach((c) => { c.disabled = true; });
    caixas.append(h('p', { class: 'ajuda' }, 'Este plano já criou o ficheiro novo; estas opções aplicam-se ao confirmar, antes de aplicar.'));
  }
  sec.append(caixas);
  return sec;
}

const GLOSSARIO_TERMOS = [
  { id: 'altura_camada', nome: 'Altura de camada', definicao: 'Espessura de cada camada de plástico. Camadas mais finas dão mais detalhe, mas demoram mais tempo a imprimir.' },
  { id: 'paredes_exteriores', nome: 'Paredes exteriores', definicao: 'Contornos de plástico que formam a superfície da peça. Mais paredes tornam a peça mais resistente; menos poupam plástico e tempo.' },
  { id: 'enchimento', nome: 'Enchimento', definicao: 'Percentagem de plástico no interior da peça. Mais enchimento significa mais resistência e peso; menos significa uma peça mais leve e rápida de imprimir.' },
  { id: 'bico', nome: 'Bico', definicao: 'A ponta por onde sai o plástico aquecido. O tamanho do bico muda o detalhe e a velocidade de impressão.' },
  { id: 'brim', nome: 'Brim (aba de aderência)', definicao: 'Anel extra de plástico à volta da base da peça. Ajuda a peça a agarrar-se à mesa e a não descolar durante a impressão.' },
  { id: 'suportes', nome: 'Suportes', definicao: 'Estruturas temporárias de plástico por baixo de partes que ficam no ar. Seguram o que ainda não tem base e são retiradas no fim.' },
  { id: 'saliencia', nome: 'Saliência (overhang)', definicao: 'Parte da peça que avança sem apoio por baixo. Saliências grandes precisam de suportes ou de uma orientação diferente.' },
  { id: 'malha_aberta', nome: 'Malha aberta / não manifold', definicao: 'A superfície da peça tem buracos ou faces mal ligadas. Pode gerar um ficheiro inválido no programa de fatiamento ou uma peça com falhas.' },
  { id: 'parede_fina', nome: 'Parede fina', definicao: 'Zona da peça mais estreita do que o bico consegue desenhar com segurança. Pode ficar frágil ou desaparecer na impressão.' },
  { id: 'modo_vaso', nome: 'Modo vaso (espiral)', definicao: 'Imprime a peça como uma única parede contínua, sem enchimento. Serve para vasos e recipientes leves; a peça fica frágil.' },
  { id: 'gcode_personalizado', nome: 'G-code personalizado', definicao: 'Comandos extra escritos para uma marca ou impressora específica. Podem provocar pausas ou movimentos estranhos na impressora de destino.' },
  { id: 'modificador', nome: 'Modificador', definicao: 'Objeto extra no 3MF que muda as definições só numa zona da peça (por exemplo, mais paredes). É preservado e não deve ser removido sem revisão.' },
  { id: 'diferenca_cor', nome: 'Diferença de cor (ΔE00)', definicao: 'Mede quanto duas cores são diferentes. Valores baixos indicam cores parecidas; o programa usa-a para aproximar a cor do fiel ao slot.' },
  { id: 'purga', nome: 'Purga / torre de purga', definicao: 'Plástico extra que o programa de fatiamento imprime para limpar a cor anterior quando troca de filamento. Evita misturar cores entre camadas.' },
];

function blocoGlossario(plano) {
  const sec = h('section', { class: 'bloco-revisao bloco-glossario', id: 'revisao-glossario' },
    h('details', {},
      h('summary', {}, h('h3', {}, 'Glossário de termos')),
      h('p', { class: 'ajuda' }, 'Explicações curtas para quem está a começar. Só abres se precisares.'),
      h('dl', { class: 'glossario-lista' },
        GLOSSARIO_TERMOS.flatMap((t) => [
          h('dt', {}, h('strong', {}, t.nome)),
          h('dd', {}, t.definicao),
        ]))));
  return sec;
}

const ROTULOS_NIVEL_SIMPLIFICACAO = { alta: 'Alta', equilibrada: 'Equilibrada', leve: 'Leve' };
/* v0.9.1 Fase 2: impacto e pré-visualização 2D da reorganização por cor. */

function numeroInteiroSeguro(v) {
  const n = Number(v);
  return Number.isFinite(n) && n >= 0 ? Math.floor(n) : 0;
}

function linhaImpactoReorg(rotulo, antes, depois, eliminados) {
  const par = h('span', { class: 'reorg-impacto-par' },
    h('span', {}, 'Antes:'), h('code', {}, String(numeroInteiroSeguro(antes))),
    h('span', { class: 'reorg-impacto-seta', 'aria-hidden': 'true' }, '→'),
    h('span', {}, 'Depois:'), h('code', {}, String(numeroInteiroSeguro(depois))));
  const linha = h('div', { class: 'reorg-impacto-linha' },
    h('span', { class: 'reorg-impacto-rotulo' }, rotulo), par);
  if (numeroInteiroSeguro(eliminados) > 0) {
    linha.append(h('span', { class: 'reorg-impacto-poupanca' },
      'Eliminados:', h('code', {}, String(numeroInteiroSeguro(eliminados)))));
  }
  return linha;
}

function blocoImpactoReorganizacao(impacto) {
  const i = impacto && typeof impacto === 'object' ? impacto : {};
  const sec = h('div', { class: 'reorg-impacto' },
    h('h4', {}, 'Impacto da reorganização'),
    h('div', { class: 'reorg-impacto-lista' },
      linhaImpactoReorg('Tabuleiros', i.tabuleiros_antes, i.tabuleiros_depois, 0),
      linhaImpactoReorg('Tabuleiros mistos', i.mistos_antes, i.mistos_depois, i.mistos_eliminados),
      linhaImpactoReorg('Trocas de cor', i.trocas_antes, i.trocas_depois, i.trocas_eliminadas)),
    h('p', { class: 'ajuda reorg-impacto-nota' },
      'Contagem determinística de transições entre peças consecutivas no mesmo tabuleiro. Não inclui gramas de purga nem o tempo real do fatiador.'));
  return sec;
}

/* v0.9.2 Fase 1: diagnóstico visual na pré-visualização 2D (estados, legenda e detalhe). */

const ROTULOS_ESTADO_PREVIA = Object.freeze({
  normal: 'Normal',
  nao_manifold: 'Não manifold',
  pintada: 'Pintada',
  altura_diferente: 'Altura de camada diferente',
  zona_torre: 'Torre de preparo',
});
const ORDEM_ESTADOS_PREVIA = ['normal', 'nao_manifold', 'pintada', 'altura_diferente', 'zona_torre'];
const CLASSE_AMOSTRA_ESTADO = Object.freeze({
  normal: 'reorg-amostra-normal',
  nao_manifold: 'reorg-amostra-nao_manifold',
  pintada: 'reorg-amostra-pintada',
  altura_diferente: 'reorg-amostra-altura_diferente',
  zona_torre: 'reorg-amostra-zona_torre',
});
const CLASSE_CHIP_ESTADO = Object.freeze({
  normal: 'reorg-estado-normal',
  nao_manifold: 'reorg-estado-nao_manifold',
  pintada: 'reorg-estado-pintada',
  altura_diferente: 'reorg-estado-altura_diferente',
});
let reorgSvgSequencia = 0;

function traducaoPrevia(texto) {
  const api = window.Preparar3MFIdioma;
  return api && typeof api.traduzir === 'function' ? api.traduzir(String(texto)) : String(texto);
}

function estadosDaCaixaPrevia(caixa) {
  const c = caixa && typeof caixa === 'object' ? caixa : {};
  const estados = [];
  const arestas = Number(c.arestas_nao_manifold);
  if (c.nao_manifold === true || (Number.isFinite(arestas) && arestas > 0)) estados.push('nao_manifold');
  if (c.pintada === true) estados.push('pintada');
  if (c.altura_camada_diferente === true) estados.push('altura_diferente');
  return estados.length ? estados : ['normal'];
}

function categoriasDaVistaPrevia(placas) {
  const presentes = new Set();
  for (const pl of Array.isArray(placas) ? placas : []) {
    if (!pl || typeof pl !== 'object') continue;
    if (pl.torre && typeof pl.torre === 'object') presentes.add('zona_torre');
    for (const c of Array.isArray(pl.caixas) ? pl.caixas : []) {
      for (const e of estadosDaCaixaPrevia(c)) presentes.add(e);
    }
  }
  return ORDEM_ESTADOS_PREVIA.filter((k) => presentes.has(k));
}

function legendaEstadosPrevia(categorias) {
  const lista = Array.isArray(categorias) ? categorias.filter((k) => ROTULOS_ESTADO_PREVIA[k]) : [];
  if (!lista.length) return null;
  const legenda = h('div', { class: 'reorg-previa-legenda reorg-previa-legenda-estados' },
    h('span', { class: 'reorg-previa-legenda-rotulo' }, 'Estados das peças:'));
  for (const k of lista) {
    legenda.append(h('span', { class: `reorg-previa-estado-item reorg-previa-estado-${k}` },
      h('span', { class: `reorg-legenda-amostra ${CLASSE_AMOSTRA_ESTADO[k] || ''}`, 'aria-hidden': 'true' }),
      ROTULOS_ESTADO_PREVIA[k]));
  }
  return legenda;
}

function linhaDetalhePrevia(rotulo, ...valores) {
  return [h('dt', {}, rotulo), h('dd', {}, ...valores)];
}

function desenharPlacaReorg(placa, mesa, margemMm) {
  const largura = Number(mesa && mesa.largura_mm) > 0 ? Number(mesa.largura_mm) : 250;
  const altura = Number(mesa && mesa.altura_mm) > 0 ? Number(mesa.altura_mm) : 250;
  const margem = Number.isFinite(Number(margemMm)) && Number(margemMm) > 0 ? Number(margemMm) : 10;
  const svg = document.createElementNS(SVG_NS, 'svg');
  svg.setAttribute('viewBox', `0 0 ${largura} ${altura}`);
  svg.setAttribute('class', 'reorg-previa-svg');
  svg.setAttribute('role', 'group');
  svg.setAttribute('aria-label', traducaoPrevia('Pré-visualização 2D do tabuleiro'));
  svg.setAttribute('focusable', 'false');
  svg.setAttribute('preserveAspectRatio', 'xMidYMid meet');
  svg.setAttribute('data-i18n-ignore', '');
  // Padrão de hachura para peças não manifold (cor do tema, claro/escuro).
  const seq = (reorgSvgSequencia += 1);
  const defs = document.createElementNS(SVG_NS, 'defs');
  const padraoErro = document.createElementNS(SVG_NS, 'pattern');
  for (const [k, v] of Object.entries({
    id: `reorg-padrao-erro-${seq}`, class: 'reorg-padrao reorg-padrao-erro',
    width: '3', height: '3', patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)',
  })) padraoErro.setAttribute(k, v);
  const listra = document.createElementNS(SVG_NS, 'line');
  for (const [k, v] of Object.entries({ x1: '0', y1: '0', x2: '0', y2: '3', class: 'reorg-padrao-linha' })) {
    listra.setAttribute(k, v);
  }
  padraoErro.appendChild(listra);
  defs.appendChild(padraoErro);
  svg.appendChild(defs);
  const fundo = document.createElementNS(SVG_NS, 'rect');
  for (const [k, v] of Object.entries({ class: 'reorg-mesa', x: '0', y: '0', width: String(largura), height: String(altura) })) {
    fundo.setAttribute(k, v);
  }
  svg.appendChild(fundo);
  // Margem de segurança útil (10 mm por omissão), só para leitura visual.
  const util = document.createElementNS(SVG_NS, 'rect');
  for (const [k, v] of Object.entries({
    class: 'reorg-margem', x: String(margem), y: String(margem),
    width: String(Math.max(0, largura - 2 * margem)), height: String(Math.max(0, altura - 2 * margem)),
  })) {
    util.setAttribute(k, v);
  }
  svg.appendChild(util);
  // Zona reservada para a torre de preparo, quando o tabuleiro é multicor.
  const torre = placa && placa.torre && typeof placa.torre === 'object' ? placa.torre : null;
  if (torre) {
    const tx0 = Number(torre.x_mm); const ty0 = Number(torre.y_mm);
    const tw0 = Number(torre.w_mm); const th0 = Number(torre.h_mm);
    if ([tx0, ty0, tw0, th0].every(Number.isFinite) && tw0 > 0 && th0 > 0) {
      const tx = Math.max(0, Math.min(largura, tx0));
      const tyTopo = Math.max(0, Math.min(altura, ty0));
      const tw = Math.max(0, Math.min(largura - tx, tw0));
      const th = Math.max(0, Math.min(altura - tyTopo, th0));
      if (tw > 0 && th > 0) {
        const zona = document.createElementNS(SVG_NS, 'rect');
        for (const [k, v] of Object.entries({
          class: 'reorg-torre', x: String(tx), y: String(altura - (tyTopo + th)),
          width: String(tw), height: String(th),
        })) {
          zona.setAttribute(k, v);
        }
        svg.appendChild(zona);
        if (tw >= 18 && th >= 8) {
          const rotulo = document.createElementNS(SVG_NS, 'text');
          for (const [k, v] of Object.entries({
            class: 'reorg-torre-rotulo', x: String(tx + tw / 2), y: String(altura - (tyTopo + th / 2)),
          })) rotulo.setAttribute(k, v);
          rotulo.textContent = traducaoPrevia('Torre de preparo');
          svg.appendChild(rotulo);
        }
      }
    }
  }
  const detalhe = h('div', { class: 'reorg-previa-detalhe', 'aria-live': 'polite' });
  const mostrarDica = () => {
    limpar(detalhe);
    detalhe.append(h('p', { class: 'ajuda reorg-previa-detalhe-dica' },
      'Passa o rato ou foca uma peça para ver os detalhes.'));
  };
  const mostrarDetalhe = (c, estados) => {
    limpar(detalhe);
    const id = String(c.objeto || '—');
    const nome = String(c.nome || '').trim();
    const cor = corSegura(c.cor);
    const alturaMm = Number(c.altura_camada_mm);
    const temAltura = c.altura_camada_mm !== null && c.altura_camada_mm !== undefined
      && Number.isFinite(alturaMm) && alturaMm > 0;
    const arestas = Math.max(0, Math.floor(Number(c.arestas_nao_manifold) || 0));
    const linhas = [
      ...linhaDetalhePrevia('Peça:', h('code', {}, id)),
      ...linhaDetalhePrevia('Nome:', nome || '—'),
      ...linhaDetalhePrevia('Cor:', cor ? corChip(cor) : h('span', { class: 'reorg-cor-neutra' }, '—'),
        cor ? h('code', { class: 'reorg-previa-cor-hex' }, cor) : ''),
      ...linhaDetalhePrevia('Altura de camada:', temAltura ? `${fmtNum(alturaMm, 3)} mm` : '—'),
      ...linhaDetalhePrevia('Estado:', h('span', { class: 'reorg-previa-estados' },
        ...estados.map((k) => h('span', { class: `reorg-estado-chip ${CLASSE_CHIP_ESTADO[k] || ''}` },
          ROTULOS_ESTADO_PREVIA[k],
          k === 'nao_manifold' && arestas > 0 ? h('span', { class: 'reorg-estado-conta' }, ` (${arestas})`) : null)))),
    ];
    if (estados.includes('nao_manifold')) {
      linhas.push(...linhaDetalhePrevia('Arestas não manifold:', String(arestas)));
    }
    detalhe.append(h('p', { class: 'reorg-previa-detalhe-titulo' }, 'Detalhes da peça'),
      h('dl', { class: 'reorg-previa-detalhe-lista' }, ...linhas));
  };
  mostrarDica();
  const caixas = Array.isArray(placa && placa.caixas) ? placa.caixas : [];
  for (const c of caixas) {
    if (!c || typeof c !== 'object') continue;
    const x0 = Number(c.x_mm); const y0 = Number(c.y_mm);
    const w0 = Number(c.w_mm); const h0 = Number(c.h_mm);
    if (![x0, y0, w0, h0].every(Number.isFinite)) continue;
    const x = Math.max(0, Math.min(largura, x0));
    const yTopo = Math.max(0, Math.min(altura, y0));
    const w = Math.max(0, Math.min(largura - x, w0));
    const h = Math.max(0, Math.min(altura - yTopo, h0));
    if (w <= 0 || h <= 0) continue;
    const cor = corSegura(c.cor) || null;
    const estados = estadosDaCaixaPrevia(c);
    const rect = document.createElementNS(SVG_NS, 'rect');
    rect.setAttribute('x', String(x));
    rect.setAttribute('y', String(altura - (yTopo + h)));
    rect.setAttribute('width', String(w));
    rect.setAttribute('height', String(h));
    const classes = ['reorg-caixa'];
    if (!cor) classes.push('reorg-caixa-neutra');
    if (estados.includes('nao_manifold')) classes.push('reorg-caixa-nao-manifold');
    rect.setAttribute('class', classes.join(' '));
    if (cor) rect.style.setProperty('fill', cor);
    rect.setAttribute('tabindex', '0');
    rect.setAttribute('role', 'img');
    const alturaMm = Number(c.altura_camada_mm);
    const temAltura = c.altura_camada_mm !== null && c.altura_camada_mm !== undefined
      && Number.isFinite(alturaMm) && alturaMm > 0;
    const id = String(c.objeto || '—');
    const nome = String(c.nome || '').trim();
    const estadosTexto = estados.map((k) => traducaoPrevia(ROTULOS_ESTADO_PREVIA[k])).join(', ');
    const descricao = [
      `${traducaoPrevia('Peça:')} ${id}`,
      nome ? `${traducaoPrevia('Nome:')} ${nome}` : null,
      `${traducaoPrevia('Cor:')} ${cor || '—'}`,
      `${traducaoPrevia('Altura de camada:')} ${temAltura ? `${fmtNum(alturaMm, 3)} mm` : '—'}`,
      `${traducaoPrevia('Estado:')} ${estadosTexto}`,
    ].filter(Boolean).join(' · ');
    rect.setAttribute('aria-label', descricao);
    const tituloNativo = document.createElementNS(SVG_NS, 'title');
    tituloNativo.textContent = descricao;
    rect.appendChild(tituloNativo);
    rect.addEventListener('pointerenter', () => mostrarDetalhe(c, estados));
    rect.addEventListener('focus', () => mostrarDetalhe(c, estados));
    rect.addEventListener('pointerleave', mostrarDica);
    rect.addEventListener('blur', mostrarDica);
    svg.appendChild(rect);
    if (estados.includes('nao_manifold')) {
      const marca = document.createElementNS(SVG_NS, 'rect');
      for (const [k, v] of Object.entries({
        class: 'reorg-caixa-marca reorg-caixa-marca-nao-manifold',
        x: String(x), y: String(altura - (yTopo + h)), width: String(w), height: String(h),
      })) marca.setAttribute(k, v);
      marca.setAttribute('fill', `url(#reorg-padrao-erro-${seq})`);
      svg.appendChild(marca);
    }
    if (estados.includes('pintada')) {
      const recuo = Math.min(w, h) * 0.12;
      const contorno = document.createElementNS(SVG_NS, 'rect');
      for (const [k, v] of Object.entries({
        class: 'reorg-caixa-marca reorg-caixa-marca-pintada',
        x: String(x + recuo), y: String(altura - (yTopo + h) + recuo),
        width: String(Math.max(0, w - 2 * recuo)), height: String(Math.max(0, h - 2 * recuo)),
      })) contorno.setAttribute(k, v);
      svg.appendChild(contorno);
    }
    if (estados.includes('altura_diferente')) {
      const lado = Math.max(3, Math.min(8, w * 0.22, h * 0.22));
      const canto = document.createElementNS(SVG_NS, 'polygon');
      const topo = altura - (yTopo + h);
      for (const [k, v] of Object.entries({
        class: 'reorg-caixa-marca reorg-caixa-marca-altura-diferente',
        points: `${x + w - lado},${topo} ${x + w},${topo} ${x + w},${topo + lado}`,
      })) canto.setAttribute(k, v);
      svg.appendChild(canto);
    }
  }
  return h('div', { class: 'reorg-previa-placa-visual' }, svg, detalhe);
}

function blocoPreviaReorganizacao(previa) {
  const p = previa && typeof previa === 'object' ? previa : {};
  const mesa = (p.mesa && typeof p.mesa === 'object') ? p.mesa : {};
  const vistas = {
    antes: Array.isArray(p.antes) ? p.antes : [],
    depois: Array.isArray(p.depois) ? p.depois : [],
  };
  const sec = h('div', { class: 'reorg-previa' },
    h('h4', {}, 'Pré-visualização 2D dos tabuleiros'));
  const avisos = Array.isArray(p.avisos) ? p.avisos.filter((a) => a && typeof a === 'object') : [];
  if (avisos.length) {
    const lista = h('ul', { class: 'reorg-previa-avisos' });
    for (const a of avisos) {
      if (a.texto) lista.append(h('li', { class: 'reorg-previa-aviso-texto' }, String(a.texto)));
    }
    if (lista.childNodes.length) sec.append(lista);
  }
  const grupo = h('div', {
    class: 'reorg-previa-acoes', role: 'group',
    'aria-label': 'Ver os tabuleiros antes ou depois da reorganização',
  });
  const btnAntes = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', 'aria-pressed': 'true' }, 'Antes (original)');
  const btnDepois = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', 'aria-pressed': 'false' }, 'Depois (reorganizado por cor)');
  grupo.append(btnAntes, btnDepois);
  const palco = h('div', { class: 'reorg-previa-palco', 'aria-live': 'polite' });
  const legendaEstados = h('div', { class: 'reorg-previa-legendas-estado' });
  const legenda = h('div', { class: 'reorg-previa-legenda' });
  const cores = (p.cores && typeof p.cores === 'object') ? p.cores : {};
  const chavesCores = Object.keys(cores);
  if (chavesCores.length) {
    legenda.append(h('span', { class: 'reorg-previa-legenda-rotulo' }, 'Cores dos extrusores:'));
    for (const k of chavesCores) {
      const cor = corSegura(cores[k]);
      legenda.append(h('span', { class: 'reorg-previa-cor' },
        corChip(cor || '#ffffff'),
        h('code', { class: cor ? 'reorg-previa-cor-hex' : 'reorg-previa-cor-hex reorg-cor-neutra' }, cor || String(cores[k] || '—'))));
    }
  }
  let atual = 'antes';
  const desenhar = () => {
    limpar(palco);
    limpar(legendaEstados);
    const placas = vistas[atual];
    if (!placas.length) {
      palco.append(h('p', { class: 'ajuda reorg-previa-vazio' }, 'Ainda não há dados para mostrar.'));
      return;
    }
    const mostrar = placas.slice(0, 12);
    for (let n = 0; n < mostrar.length; n += 1) {
      const pl = mostrar[n] && typeof mostrar[n] === 'object' ? mostrar[n] : {};
      const pid = (pl.plater_id === null || pl.plater_id === undefined) ? '—' : String(pl.plater_id);
      const caixas = Array.isArray(pl.caixas) ? pl.caixas : [];
      const topo = h('div', { class: 'reorg-previa-placa-topo' },
        h('span', { class: 'reorg-previa-placa-info' },
          h('span', {}, 'Tabuleiro'), h('code', {}, pid),
          h('span', { 'aria-hidden': 'true' }, '·'),
          h('span', {}, 'Peças:'), h('code', {}, String(caixas.length))));
      if (pl.mistos) topo.append(h('span', { class: 'badge badge-aviso reorg-previa-misto' }, 'Misto'));
      if (pl.ajustado) topo.append(h('span', { class: 'reorg-previa-aviso', title: 'Ajustado à mesa só para pré-visualizar; o ficheiro não mudou.' }, 'Ajustado à mesa'));
      if (pl.torre) topo.append(h('span', { class: 'reorg-previa-torre-aviso' }, 'Torre de preparo'));
      const cartao = h('div', { class: 'reorg-previa-placa' }, topo, desenharPlacaReorg(pl, mesa, p.margem_mm));
      palco.append(cartao);
    }
    if (placas.length > mostrar.length) {
      palco.append(h('p', { class: 'ajuda reorg-previa-parcial' }, `Mostrados ${mostrar.length} de ${placas.length} tabuleiros.`));
    }
    const calculadas = categoriasDaVistaPrevia(vistas.antes)
      .concat(categoriasDaVistaPrevia(vistas.depois)
        .filter((k) => !categoriasDaVistaPrevia(vistas.antes).includes(k)));
    const categorias = Array.isArray(p.categorias) && p.categorias.length
      ? p.categorias.filter((k) => ROTULOS_ESTADO_PREVIA[k])
      : calculadas;
    const legendaAtual = legendaEstadosPrevia(ORDEM_ESTADOS_PREVIA.filter((k) => categorias.includes(k)));
    if (legendaAtual) legendaEstados.append(legendaAtual);
  };
  const escolher = (qual) => {
    atual = qual === 'depois' ? 'depois' : 'antes';
    btnAntes.setAttribute('aria-pressed', atual === 'antes' ? 'true' : 'false');
    btnDepois.setAttribute('aria-pressed', atual === 'depois' ? 'true' : 'false');
    desenhar();
  };
  btnAntes.addEventListener('click', () => escolher('antes'));
  btnDepois.addEventListener('click', () => escolher('depois'));
  sec.append(grupo);
  if (p.truncado) {
    sec.append(h('p', { class: 'ajuda reorg-previa-parcial' },
      'Esquema parcial: há demasiadas peças; só são mostradas as primeiras caixas.'));
  }
  sec.append(palco);
  sec.append(legendaEstados);
  if (legenda.childNodes.length) sec.append(legenda);
  sec.append(h('p', { class: 'ajuda reorg-previa-nota' },
    'Esquema só para pré-visualizar: não altera o ficheiro original.'));
  const aoMudarIdioma = () => {
    if (sec.isConnected) desenhar();
    else document.removeEventListener('preparar3mf:idioma', aoMudarIdioma);
  };
  document.addEventListener('preparar3mf:idioma', aoMudarIdioma);
  desenhar();
  return sec;
}

/* v0.9.1 Fase 3: diagnóstico e reparação seletiva por peça em 3MF compostos.
   Mostra só as peças com problemas reais de malha e deixa escolher as
   elegíveis; as restantes peças, pintura, transformações e metadados ficam
   intactos. DOM seguro (h/textContent/createElementNS). */
function blocoReparacaoPecas(plano, repPecas, aplicadas, aplicado) {
  const pecas = Array.isArray(repPecas.pecas) ? repPecas.pecas : [];
  const comProblemas = pecas.filter((p) => p && p.tem_problemas);
  // Uma peça com arestas não manifold (partilhadas por mais de dois
  // triângulos) nunca é reparável localmente, mesmo que um plano antigo a
  // tenha marcado como elegível: o reparador local leve não a resolve de
  // forma determinística. Fica visível, mas sem caixa de seleção.
  const reparavelNaUi = (p) => Boolean(p && p.elegivel
    && !(p.problemas && Number(p.problemas.arestas_nao_manifold || 0) > 0));
  const elegiveis = comProblemas.filter(reparavelNaUi);
  if (!plano.malhas_ui_pecas || typeof plano.malhas_ui_pecas !== 'object') plano.malhas_ui_pecas = {};
  const aplicadasPecas = Array.isArray((aplicadas.operacoes || {}).reparar_pecas)
    ? (aplicadas.operacoes || {}).reparar_pecas : [];
  const sub = h('div', { class: 'malhas-pecas', id: 'malhas-pecas' });
  sub.append(h('p', { class: 'ajuda' },
    'Reparação seletiva por peça: num 3MF com várias peças, escolhe só as que têm problemas reais de malha (faces degeneradas, furos simples ou normais invertidas). As restantes peças, a pintura, as transformações e os metadados ficam intactos.'));
  if (!comProblemas.length) {
    sub.append(h('p', { class: 'ajuda' },
      repPecas.motivo || 'Nenhuma peça tem problemas reais de malha (faces degeneradas, furos simples ou normais invertidas).'));
    return sub;
  }
  const legenda = [];
  if (elegiveis.length) legenda.push('Seleciona as peças elegíveis que queres reparar na cópia nova.');
  else legenda.push('Nenhuma peça elegível tem problemas que possam ser reparados em segurança.');
  sub.append(h('p', { class: 'ajuda' }, legenda.join(' ')));
  if (elegiveis.length) {
    const btnTodas = h('button', { type: 'button', class: 'btn btn-fantasma btn-pequeno', id: 'pecas-selecionar-todas' },
      'Selecionar todas as peças elegíveis');
    btnTodas.addEventListener('click', () => {
      const todasMarcadas = elegiveis.every((p) => Boolean(plano.malhas_ui_pecas[p.id]));
      for (const p of elegiveis) plano.malhas_ui_pecas[p.id] = !todasMarcadas;
      for (const p of elegiveis) {
        const id = `peca-reparar-${String(p.id).replace(/[^A-Za-z0-9_-]/g, '-')}`;
        const chk = sub.querySelector(`#${id}`);
        if (chk) chk.checked = !todasMarcadas;
      }
    });
    sub.append(btnTodas);
  }
  const lista = h('ul', { class: 'lista-pecas-malha' });
  for (const p of comProblemas) {
    const prob = p.problemas || {};
    const rotulo = p.nome ? String(p.nome) : `#${String(p.objeto || '?')}`;
    const linha = h('li', { class: 'peca-malha' });
    const cab = h('div', { class: 'peca-malha-cab' },
      h('strong', {}, 'Peça'), ' ', h('span', { class: 'caminho' }, rotulo),
      h('span', { class: 'ajuda' }, ` · ${Number(p.triangulos || 0)} triângulos`));
    linha.append(cab);
    const probs = h('div', { class: 'peca-problemas' });
    const itens = [];
    if (Number(prob.degeneradas)) itens.push(['Faces degeneradas', prob.degeneradas]);
    if (Number(prob.furos_simples)) itens.push(['Furos simples', prob.furos_simples]);
    if (Number(prob.arestas_abertas)) itens.push(['Arestas abertas', prob.arestas_abertas]);
    if (Number(prob.arestas_nao_manifold)) itens.push(['Arestas não-manifold', prob.arestas_nao_manifold]);
    if (prob.orientacao_invertida) itens.push(['Normais invertidas', null]);
    if (Number(prob.vertices_soltos)) itens.push(['Vértices soltos', prob.vertices_soltos]);
    for (const [nome, valor] of itens) {
      probs.append(h('span', { class: 'peca-problema' },
        h('span', {}, nome), valor === null ? '' : `: ${valor}`));
    }
    linha.append(probs);
    if (reparavelNaUi(p)) {
      const id = `peca-reparar-${String(p.id).replace(/[^A-Za-z0-9_-]/g, '-')}`;
      const marcada = Boolean(plano.malhas_ui_pecas[p.id] || aplicadasPecas.includes(p.id));
      const chk = h('input', { type: 'checkbox', id, checked: marcada, disabled: aplicado });
      chk.addEventListener('change', () => { plano.malhas_ui_pecas[p.id] = chk.checked; });
      linha.append(h('label', { for: id, class: 'campo-check' }, chk, ' Reparar esta peça na cópia nova'));
    } else {
      const motivo = p.tem_pintura
        ? 'Tem pintura/cor por triângulo; não é alterada para não perder a pintura.'
        : (Array.isArray(p.atributos_por_triangulo) && p.atributos_por_triangulo.length
          ? 'Tem atributos por triângulo; não é alterada para não os perder.'
          : (Number(prob.arestas_nao_manifold || 0) > 0
            ? 'Tem arestas não manifold (partilhadas por mais de dois triângulos); pode ser levada ao slicer para o slicer tentar reparar ou corrigida em CAD. Não é alterada.'
            : 'Excede os limites seguros de reparação; não é alterada.'));
      linha.append(h('div', { class: 'peca-malha-motivo' },
        h('span', { class: 'badge badge-aviso' }, 'Não reparada'), ' ', h('span', { class: 'ajuda' }, motivo)));
    }
    lista.append(linha);
  }
  sub.append(lista);
  if (elegiveis.length) {
    sub.append(h('p', { class: 'ajuda' },
      'Só as peças marcadas são reparadas na cópia nova; o original nunca é alterado. Se a reparação degradar o volume ou a topologia, nada é aplicado.'));
  }
  return sub;
}

function blocoMalhasAvancado(plano) {
  const ma = plano && plano.malhas_avancado;
  if (!ma || typeof ma !== 'object') return null;
  const malha = ma.malha || {};
  const rep = ma.reparacao || {};
  const repPecas = ma.reparacao_pecas || {};
  const simp = ma.simplificacao || {};
  const reorg = ma.reorganizacao || null;
  const niveis = (simp && simp.niveis) ? simp.niveis : {};
  const chavesNivel = Object.keys(niveis).filter((k) => niveis[k] && niveis[k].disponivel);
  const repararDisp = Boolean(rep.disponivel);
  const pecasDisp = (Array.isArray(repPecas.pecas) && repPecas.pecas.length > 0)
    && Boolean(repPecas.disponivel || repPecas.pecas.some((p) => p && p.tem_problemas));
  const reorgDisp = Boolean(reorg && reorg.ok && Number(reorg.total_tabuleiros) >= 2);
  if (!repararDisp && !chavesNivel.length && !reorgDisp && !pecasDisp) return null;

  const aplicado = Boolean(plano.aplicado_em);
  const aplicadas = plano.malhas_avancado_aplicadas || {};
  const opsAplic = aplicadas.operacoes || {};
  const sec = h('section', { class: 'bloco-revisao bloco-malhas', id: 'revisao-malhas', 'aria-labelledby': 'malhas-titulo' },
    h('h3', { id: 'malhas-titulo' }, 'Geometria e tabuleiros'));
  if (Number.isFinite(Number(malha.triangulos))) {
    sec.append(h('p', {}, `Malha: ${Number(malha.triangulos)} triângulos.`));
  }
  if (malha.disponivel) {
    sec.append(h('p', { class: malha.valida ? 'ajuda' : 'bloco-erro-inline' },
      malha.valida ? 'A malha está fechada e válida.' : 'A malha tem problemas de topologia que podem impedir a simplificação.'));
  }
  const caixas = h('div', { class: 'malhas-opcoes' });
  let selectNivel = null;

  if (repararDisp) {
    const id = 'malha-reparar';
    const chk = h('input', { type: 'checkbox', id, checked: Boolean(plano.malhas_ui_reparar || opsAplic.reparar), disabled: aplicado });
    chk.addEventListener('change', () => { plano.malhas_ui_reparar = chk.checked; });
    caixas.append(h('label', { for: id, class: 'campo-check' }, chk, ' Reparar a malha na cópia nova'),
      h('p', { class: 'ajuda' },
        'Corrige faces degeneradas, orientação e furos simples. Só se aplica à cópia nova; o original fica intacto.'));
  } else if (rep.motivo && malha.disponivel) {
    caixas.append(h('p', { class: 'ajuda' }, `Reparação: ${String(rep.motivo)}`));
  }

  // v0.9.1 Fase 3: diagnóstico e reparação seletiva por peça em 3MF compostos.
  if (pecasDisp) {
    sec.append(blocoReparacaoPecas(plano, repPecas, aplicadas, aplicado));
  }

  if (chavesNivel.length) {
    const id = 'malha-nivel';
    const nivelSel = String(plano.malhas_ui_nivel || opsAplic.simplificar || '');
    const sel = h('select', { id, disabled: aplicado },
      h('option', { value: '' }, 'Não simplificar (manter a malha original)'),
      ...chavesNivel.map((k) => {
        const it = niveis[k] || {};
        const antes = Number(it.triangulos_antes);
        const depois = Number(it.triangulos_previstos);
        const contagem = Number.isFinite(antes) && Number.isFinite(depois) && antes !== depois ? ` — ${antes} → ${depois} triângulos` : '';
        return h('option', { value: k, selected: nivelSel === k }, `${ROTULOS_NIVEL_SIMPLIFICACAO[k] || String(it.rotulo || k)}${contagem}`);
      }));
    sel.addEventListener('change', () => { plano.malhas_ui_nivel = sel.value; });
    selectNivel = sel;
    const ajudaNivel = h('p', { class: 'ajuda' },
      'O colapso de arestas com erro quadrático (QEM) reduz triângulos mantendo a forma e o volume; é aplicado só à cópia nova e confirmado antes de guardar.'
      + (simp.estimativa ? ' Os números são uma estimativa para malhas grandes.' : '')
      + (simp.precisa_reparar ? ' Ativa primeiro a reparação: a malha tem de estar fechada e válida.' : ''));
    caixas.append(h('label', { for: id, class: 'campo-check' }, 'Simplificar a malha na cópia nova:'),
      h('div', { class: 'campo-bico' }, sel), ajudaNivel);
    const preencherNivel = () => {
      if (!simp.precisa_reparar) return;
      const pode = Boolean(plano.malhas_ui_reparar || opsAplic.reparar) && !aplicado;
      if (selectNivel) selectNivel.disabled = !pode;
      if (!pode) {
        selectNivel.value = '';
        plano.malhas_ui_nivel = '';
      }
    };
    preencherNivel();
    const chkRep = caixas.querySelector('#malha-reparar');
    if (chkRep) chkRep.addEventListener('change', preencherNivel);
  } else if (simp.motivo && malha.disponivel) {
    caixas.append(h('p', { class: 'ajuda' }, `Simplificação: ${String(simp.motivo)}`));
  }

  if (reorgDisp) {
    const id = 'malha-reorg';
    const chk = h('input', { type: 'checkbox', id, checked: Boolean(plano.malhas_ui_reorganizar || aplicadas.reorganizar), disabled: aplicado });
    chk.addEventListener('change', () => { plano.malhas_ui_reorganizar = chk.checked; });
    const totalTab = Number(reorg.total_tabuleiros || 0);
    const cores = Number(reorg.cores_distintas || 0);
    caixas.append(h('label', { for: id, class: 'campo-check' }, chk,
      ` Reorganizar tabuleiros por cor (${totalTab} tabuleiro(s), ${cores} cor(es))`),
      h('p', { class: 'ajuda' },
        'Agrupa as peças por cor em tabuleiros separados dentro da mesa da impressora. A disposição original fica intacta; a reorganização só é aplicada à cópia nova.'));
    const tabs = Array.isArray(reorg.tabuleiros) ? reorg.tabuleiros : [];
    if (tabs.length) {
      const lista = h('ul', { class: 'lista-tabuleiros' });
      for (const t of tabs.slice(0, 12)) {
        lista.append(h('li', {}, `Tabuleiro ${String(t.plater_id)}: ${Number(t.objetos || 0)} objeto(s) · cor ${String(t.cor || t.cor_indice || '?')}`));
      }
      caixas.append(h('details', {}, h('summary', {}, 'Ver tabuleiros previstos'), lista,
        tabs.length > 12 ? h('p', { class: 'ajuda' }, `Mostrados 12 de ${tabs.length} tabuleiros.`) : null));
    }
    // v0.9.1 Fase 2: impacto determinístico e pré-visualização 2D local.
    if (reorg.impacto && typeof reorg.impacto === 'object') {
      caixas.append(blocoImpactoReorganizacao(reorg.impacto));
    }
    if (reorg.previa && typeof reorg.previa === 'object') {
      caixas.append(blocoPreviaReorganizacao(reorg.previa));
    }
  } else if (reorg && reorg.motivo) {
    caixas.append(h('p', { class: 'ajuda' }, `Reorganização por cor: ${String(reorg.motivo)}`));
  }

  sec.append(caixas);
  if (aplicado) {
    sec.append(h('p', { class: 'ajuda' }, 'Este plano já criou o ficheiro novo; estas opções aplicam-se ao confirmar, antes de aplicar.'));
  }
  return sec;
}

function blocoGcodeEstrangeiro(plano) {
  const g = plano && plano.gcode_estrangeiro;
  if (!g || !g.presente) return null;
  const sec = h('section', { class: 'bloco-revisao bloco-gcode-estrangeiro', id: 'revisao-gcode-estrangeiro', 'aria-labelledby': 'gcode-estrangeiro-titulo' },
    h('h3', { id: 'gcode-estrangeiro-titulo' }, 'G-code personalizado'));
  if (g.aplicavel) {
    sec.append(h('p', { class: 'bloco-erro-inline' },
      'Este 3MF tem G-code personalizado escrito para outra marca ou impressora. Comandos de outra marca podem causar pausas estranhas ou falhas na impressora de destino. Nada foi executado nem interpretado: a pré-visualização abaixo é apenas texto.'));
  } else {
    sec.append(h('p', {}, 'Este 3MF tem G-code personalizado da mesma família de slicer do destino; é preservado como está.'));
  }
  const blocos = Number(g.blocos || 0);
  const linhas = Number(g.linhas || 0);
  sec.append(h('p', { class: 'ajuda' }, `Blocos de G-code personalizado: ${blocos} · linhas: ${linhas}.`));
  const previa = Array.isArray(g.previa) ? g.previa : [];
  if (previa.length) {
    const lista = h('ul', { class: 'lista-previa-gcode' });
    for (const b of previa) {
      const linhasG = String(b.gcode || '').split(/\r?\n/).filter((x) => x.trim());
      lista.append(h('li', {},
        h('code', {}, linhasG.length ? linhasG.join(' ⏎ ') : String(b.gcode || '')),
        b.z ? h('span', { class: 'ajuda' }, ` (Z ${b.z} mm)`) : null));
    }
    sec.append(h('details', {}, h('summary', {}, 'Pré-visualização segura (só leitura)'), lista));
  }
  if (g.previa_truncada) sec.append(h('p', { class: 'ajuda' }, 'Pré-visualização truncada: mostra apenas os primeiros blocos.'));
  if (g.aplicavel) {
    if (g.remocao_disponivel) {
      const aplicado = Boolean(plano.aplicado_em);
      const remAplic = plano.remocoes_gcode_aplicadas || {};
      const chk = h('input', { type: 'checkbox', id: 'remover-gcode-estrangeiro',
        checked: Boolean(plano.remocoes_ui_gcode || remAplic.gcode_personalizado_estrangeiro), disabled: aplicado });
      chk.addEventListener('change', () => { plano.remocoes_ui_gcode = chk.checked; });
      sec.append(h('label', { for: 'remover-gcode-estrangeiro', class: 'campo-check' }, chk,
        ' Remover G-code personalizado da marca original na cópia nova'));
      sec.append(h('p', { class: 'ajuda' }, 'Só é aplicado se marcares esta opção ao confirmar. A geometria, a pintura, as placas e os perfis mantêm-se; o original não é alterado.'));
    } else if (g.remocao_motivo) {
      sec.append(h('p', { class: 'ajuda' }, String(g.remocao_motivo)));
    }
  }
  return sec;
}

/* v0.9.2 Fase 2: otimizador de parâmetros de impressão (opt-in e transparente).
   Só mostra o que o motor já calculou; não inventa parâmetros nem valores. */
function valorOtimizador(v, unidade) {
  if (v === null || v === undefined || v === '') return '—';
  const u = unidade ? ` ${String(unidade)}` : '';
  return `${String(v)}${u}`;
}

function blocoOtimizadorImpressao(plano) {
  const o = plano && plano.otimizador;
  if (!o || typeof o !== 'object') return null;
  const pacotes = Array.isArray(o.pacotes) ? o.pacotes.filter((p) => p && typeof p === 'object') : [];
  if (!pacotes.length) return null;
  const aplicado = Boolean(plano.aplicado_em);
  const aplicados = (plano.otimizador_aplicado && Array.isArray(plano.otimizador_aplicado.pacotes))
    ? plano.otimizador_aplicado.pacotes : [];
  if (!plano.otimizador_ui || typeof plano.otimizador_ui !== 'object') plano.otimizador_ui = {};
  const sec = h('section', { class: 'bloco-revisao bloco-otimizador', id: 'revisao-otimizador',
    'aria-labelledby': 'otimizador-titulo' },
    h('h3', { id: 'otimizador-titulo' }, 'Otimizador de parâmetros de impressão'),
    h('p', { class: 'ajuda' },
      'Opcional e desligado por omissão: escolhe só os pacotes que queres aplicar à cópia nova. '
      + 'O ficheiro original fica intacto e cada parâmetro alterado aparece na tabela abaixo, com o motivo.'));
  if (o.materiais && o.materiais.length) {
    sec.append(h('p', { class: 'ajuda' }, h('span', {}, 'Material detetado:'), ' ',
      `${o.materiais.join(', ')}. `,
      o.altura_camada_mm !== null && o.altura_camada_mm !== undefined
        ? `Altura de camada: ${fmtNum(Number(o.altura_camada_mm), 3)} mm.` : 'Altura de camada não declarada.'));
  } else {
    sec.append(h('p', { class: 'ajuda' }, 'Material não detetado: as regras que dependem do material não são aplicadas.'));
  }
  if (o.familia_rotulo) sec.append(h('p', { class: 'ajuda' },
    h('span', {}, 'Slicer de destino:'), ' ', `${String(o.familia_rotulo)}.`));
  const lista = h('div', { class: 'otimizador-pacotes' });
  for (const p of pacotes) {
    const id = `otimizador-${String(p.id)}`;
    const disp = Boolean(p.disponivel);
    const marcado = Boolean(plano.otimizador_ui[p.id] || aplicados.includes(p.id));
    const chk = h('input', { type: 'checkbox', id, checked: marcado, disabled: aplicado || !disp });
    chk.addEventListener('change', () => { plano.otimizador_ui[p.id] = chk.checked; });
    const bloco = h('div', { class: 'otimizador-pacote' },
      h('label', { for: id, class: 'campo-check' }, chk, ' ', h('strong', {}, String(p.rotulo || p.id))),
      h('p', { class: 'ajuda' }, String(p.descricao || '')));
    if (!disp) {
      bloco.append(h('p', { class: 'otimizador-indisponivel' },
        h('span', {}, 'Não disponível:'), ' ', String(p.motivo || 'sem regra segura para este ficheiro.')));
    }
    if (p.aviso) bloco.append(h('p', { class: 'otimizador-aviso' }, String(p.aviso)));
    lista.append(bloco);
  }
  sec.append(lista);
  const alteracoes = Array.isArray(o.alteracoes) ? o.alteracoes.filter((a) => a && typeof a === 'object') : [];
  if (alteracoes.length) {
    const linhas = alteracoes.map((a) => h('tr', {},
      h('td', {}, h('strong', { class: 'quebrado' }, String(a.rotulo || a.chave || '—')),
        a.chave && a.rotulo !== a.chave ? h('div', { class: 'ajuda' }, String(a.chave)) : null),
      h('td', { class: 'valor-atual quebrado' }, valorOtimizador(a.antes, a.unidade)),
      h('td', { class: 'valor-proposto quebrado' }, valorOtimizador(a.depois, a.unidade)),
      h('td', { class: 'motivo-cell quebrado' }, String(a.motivo || '—'))));
    sec.append(h('h4', { class: 'otimizador-subtitulo' }, 'Antes → Depois'),
      h('div', { class: 'tabela-rolagem curta', tabindex: '0', role: 'region',
        'aria-label': 'Parâmetros que o otimizador vai mudar' },
        h('table', { class: 'tabela' },
          h('thead', {}, h('tr', {}, h('th', {}, 'Parâmetro'), h('th', {}, 'Antes'), h('th', {}, 'Depois'), h('th', {}, 'Motivo'))),
          h('tbody', {}, linhas))));
  } else {
    sec.append(h('p', { class: 'nota' }, 'Sem alterações propostas pelo otimizador para este ficheiro.'));
  }
  const ignoradas = Array.isArray(o.ignoradas) ? o.ignoradas.filter((x) => x && typeof x === 'object') : [];
  if (ignoradas.length) {
    const itens = ignoradas.map((x) => h('li', {},
      x.rotulo ? h('strong', {}, String(x.rotulo)) : null,
      x.chave ? h('code', { class: 'ajuda' }, String(x.chave)) : null,
      ' — ', String(x.motivo || '')));
    sec.append(h('details', { class: 'otimizador-ignoradas' },
      h('summary', {}, h('span', {}, 'Regras ignoradas:'), ' ', h('span', {}, String(ignoradas.length))),
      h('ul', { class: 'lista-simples' }, itens)));
  }
  if (aplicado && aplicados.length) {
    sec.append(h('p', { class: 'ajuda' }, h('span', {}, 'Aplicado na cópia nova:'), ' ', `${aplicados.join(', ')}.`));
  }
  return sec;
}

/* Agrupamento visual dos avisos da revisão (0.9.0).
   - alertas críticos/bloqueantes ficam sempre em destaque no topo;
   - avisos secundários/informativos (cor ΔE00, limites de triângulos, etc.)
     ficam agrupados por categoria num bloco recolhível com contagem. */
const CATEGORIAS_AVISO = [
  { id: 'cor', rotulo: 'Cor e slots', codigos: ['cor-pouco-proxima', 'sem-paleta-no-3mf', 'sem-cores-nos-slots', 'slot-com-varias-cores', 'mais-de-4-cores', 'slot-cor-invalida', 'cor-filamento-invalida', 'slot-reutilizado', 'filamento-pla-plus', 'pintura-sem-paleta', 'material-diferente', 'material-exterior', 'mistura-pla-petg', 'stl-sem-cores'] },
  { id: 'geometria', rotulo: 'Geometria e limites', codigos: ['analise-pesada-limitada', 'geometria-caixa-limitada', 'malha-invertida-corrigida', 'parede-fina-estimativa', 'geometria-nao-medida', 'geometria-ilegivel', 'unidade-3mf-nao-milimetro', 'base-fora-da-mesa', 'peca-nao-cabe', 'cabimento-nao-confirmado', 'escala-polegadas-provavel', 'correcao-3mf-nao-disponivel'] },
  { id: 'gcode', rotulo: 'G-code', codigos: ['gcode-ilegivel', 'gcode-sem-camadas', 'gcode-estrangeiro-marca', 'gcode-estrangeiro-diagnostico-falhou'] },
  { id: 'receitas', rotulo: 'Receitas e perfil', codigos: ['receita-chave-ignorada', 'receita-ausente', 'receita-brim-nao-confirmado', 'receita-suportes-nao-confirmado', 'tipo-provavel-sugerido', 'vaso-espiral-nao-confirmado', 'impressora-nao-padrao', 'autor-processo-nao-transposto', 'filamento-pla-plus'] },
  { id: 'calibracoes', rotulo: 'Calibrações', codigos: ['calibracao-aplicada', 'calibracao-difere-do-oficial', 'calibracao-bobina-alterada', 'calibracao-sensivel-a-alteracoes', 'calibracao-nao-usada', 'calibracao-inativa', 'conflito-calibracao', 'calibracoes-indisponiveis'] },
  { id: 'analise', rotulo: 'Análise do ficheiro', codigos: ['3mf-varios-grupos', 'modelo-raiz-estranho', 'sem-content-types', 'sem-relacoes', 'config-ilegivel', 'placas-ilegiveis'] },
];

function categoriaDoAviso(m) {
  const codigo = String(m.codigo || '').toLowerCase();
  for (const cat of CATEGORIAS_AVISO) {
    if (cat.codigos.includes(codigo)) return cat;
  }
  return { id: 'outros', rotulo: 'Outros avisos', codigos: [] };
}

function avisoCritico(m) {
  if (m.nivel === 'erro' || m.nivel === 'critico' || m.nivel === 'bloqueante') return true;
  const codigo = String(m.codigo || '');
  return codigo === 'peca-nao-cabe' || codigo === 'unidade-3mf-nao-milimetro' || codigo === 'base-fora-da-mesa'
    || codigo === 'cabimento-nao-confirmado' || codigo === 'autor-processo-nao-transposto'
    || codigo === 'gcode-estrangeiro-marca' || codigo === 'correcao-3mf-nao-disponivel';
}

function itemAviso(m) {
  const tipo = m.nivel === 'erro' ? 'erro' : (m.nivel === 'info' ? 'info' : 'aviso');
  return h('li', {}, badge(tipo, m.nivel === 'info' ? 'info' : (m.nivel === 'erro' ? 'erro' : 'aviso')),
    h('span', {}, m.texto));
}

function blocoAvisosRevisao(avisos) {
  const criticos = avisos.filter(avisoCritico);
  const secundarios = avisos.filter((m) => !avisoCritico(m));
  const secao = h('section', { class: 'bloco-revisao bloco-aviso', 'aria-labelledby': 'avisos-titulo' });
  if (criticos.length) {
    secao.append(h('div', { class: 'linha-titulo' },
      h('h3', { id: 'avisos-titulo' }, 'Avisos'),
      badge(plural(criticos.length, 'aviso', 'avisos'), 'aviso')),
      h('ul', { class: 'lista-avisos avisos-criticos' }, criticos.map(itemAviso)));
  }
  if (secundarios.length) {
    const grupos = new Map();
    for (const m of secundarios) {
      const cat = categoriaDoAviso(m);
      if (!grupos.has(cat.id)) grupos.set(cat.id, { rotulo: cat.rotulo, itens: [] });
      grupos.get(cat.id).itens.push(m);
    }
    const detalhes = h('details', { class: 'avisos-agrupados' });
    detalhes.append(h('summary', {},
      h('span', { class: 'avisos-resumo-titulo' }, `Avisos informativos (${secundarios.length})`),
      h('span', { class: 'avisos-resumo-nota' }, 'Mostrar avisos secundários')));
    for (const [, g] of grupos) {
      detalhes.append(h('div', { class: 'avisos-grupo' },
        h('h4', {}, g.rotulo),
        h('ul', { class: 'lista-avisos' }, g.itens.map(itemAviso))));
    }
    secao.append(detalhes);
  }
  if (!criticos.length) {
    // Só há avisos secundários: mantém um título visível para o bloco.
    secao.insertBefore(h('div', { class: 'linha-titulo' },
      h('h3', { id: 'avisos-titulo' }, 'Avisos'),
      badge(plural(secundarios.length, 'aviso', 'avisos'), 'info')), secao.firstChild);
  }
  return secao;
}

function renderRevisao() {
  const raiz = $('#revisao-conteudo');
  if (!raiz) return;
  const ativoAntes = document.activeElement instanceof HTMLElement && raiz.contains(document.activeElement) ? document.activeElement : null;
  const foco = capturarFoco(raiz);
  const eraDivisao = Boolean(ativoAntes && ativoAntes.closest('#bloco-divisao'));
  limpar(raiz);
  const plano = estado.plano;
  if (!plano) {
    const vazio = h('div', { class: 'revisao' },
      h('div', { class: 'revisao-cabeca' }, h('p', { class: 'sobretitulo' }, 'Revisão'), h('h2', { class: 'titulo-tela', id: 'revisao-titulo' }, 'Ainda não há nada para rever.')),
      h('div', { class: 'cartao-destaque revisao-vazia' },
        h('p', { class: 'nota' }, 'Escolhe um ficheiro no Início e clica «Rever resumo».'),
        h('button', { class: 'btn btn-primario', type: 'button', onclick: irParaInicio }, 'Voltar ao início')));
    raiz.append(vazio);
    if (foco) restaurarFoco(foco, '#revisao-titulo');
    return;
  }
  const analise = plano.analise || {};
  const opcoes = plano.opcoes || {};
  const mapeamento = Array.isArray(plano.mapeamento_filamentos) ? plano.mapeamento_filamentos : [];
  const tipo = String(plano.tipo || analise.tipo || '3mf').toLowerCase();
  const nome = (analise.ficheiro && analise.ficheiro.nome) || (plano.ficheiro_original && plano.ficheiro_original.nome) || (estado.arquivo && estado.arquivo.name) || 'Ficheiro sem nome';
  const cores = mapeamento.length || (analise.cores && Array.isArray(analise.cores.filamentos) ? analise.cores.filamentos.length : 0);
  const blocos = Array.isArray(plano.bloqueios) ? plano.bloqueios : [];
  const aplicado = Boolean(plano.aplicado_em);
  const podeConfirmar = aplicado ? Boolean(plano.saida_3mf) : (plano.pode_aplicar === true && !blocos.length);

  const wrapp = h('div', { class: 'revisao' });
  wrapp.append(h('div', { class: 'revisao-cabeca' },
    h('p', { class: 'sobretitulo' }, 'Revisão'),
    h('h2', { class: 'titulo-tela', id: 'revisao-titulo' }, 'Rever antes de preparar'),
    h('p', { class: 'intro' }, 'Vê os avisos e as alterações com calma. Só crio o ficheiro quando confirmares.')));
  wrapp.append(h('p', { class: 'revisao-ficheiro' }, String(nome)));
  const tipoPecaRotulo = rotuloTipoPeca(opcoes.tipo_peca);
  const notaUtilizador = String(opcoes.nota_utilizador || '');
  wrapp.append(h('div', { class: 'ficha' },
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Tipo'), h('p', { class: 'ficha-valor' }, tipo === 'stl' ? 'STL' : '3MF')),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Placas'), h('p', { class: 'ficha-valor' }, String((analise.placas && analise.placas.quantidade) || 1))),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Cores'), h('p', { class: 'ficha-valor' }, cores ? String(cores) : 'Sem paleta')),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Impressora'), h('p', { class: 'ficha-valor' }, IMPRESSORA)),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Bico'), h('p', { class: 'ficha-valor' }, `${fmtNum(Number(opcoes.bico_mm || bicoAssistente()), 2)} mm`)),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Objetivo'), h('p', { class: 'ficha-valor' }, rotuloObjetivo(opcoes.objetivo || estado.objetivo))),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Tipo de peça'), h('p', { class: 'ficha-valor' }, tipoPecaRotulo)),
    notaUtilizador ? h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Nota de contexto'), h('p', { class: 'ficha-valor' }, notaUtilizador)) : null));
  const sugestaoTipo = analise.sugestao_tipo || plano.sugestao_tipo;
  if (sugestaoTipo && sugestaoTipo.tipo_provavel && String(opcoes.tipo_peca || 'auto') === 'auto') {
    const expS = sugestaoTipo.explicacao || {};
    wrapp.append(h('section', { class: 'bloco-revisao bloco-sugestao-tipo', id: 'revisao-sugestao-tipo' },
      h('h3', {}, 'Tipo de peça provável (sugestão)'),
      h('p', {}, `${rotuloTipoPeca(sugestaoTipo.tipo_provavel)} · confiança: ${String(sugestaoTipo.confianca || 'indeterminada')}.`),
      expS.porque ? h('p', { class: 'ajuda' }, String(expS.porque)) : null,
      expS.compromisso ? h('p', { class: 'ajuda' }, String(expS.compromisso)) : null,
      h('p', { class: 'ajuda' }, 'É só uma sugestão: não alterei o tipo escolhido. Se concordares, escolhe-o no seletor «Tipo de peça».')));
  }

  const blocoCab = blocoCabimentoMesa(plano);
  if (blocoCab) wrapp.append(blocoCab);
  const blocoMalhas = blocoMalhasAvancado(plano);
  if (blocoMalhas) wrapp.append(blocoMalhas);
  const blocoGcode = blocoGcodeEstrangeiro(plano);
  if (blocoGcode) wrapp.append(blocoGcode);
  const blocoOtimizador = blocoOtimizadorImpressao(plano);
  if (blocoOtimizador) wrapp.append(blocoOtimizador);
  wrapp.append(blocoGlossario(plano));

  if (blocos.length) {
    const lista = h('ul', { class: 'lista-bloqueios' });
    for (const item of blocos) {
      const x = item && typeof item === 'object' ? item : { mensagem: String(item || '') };
      const acoes = h('div', { class: 'acoes-bloco' });
      for (const aba of classificarBloqueio(x.codigo)) {
        const rotuloAba = aba === 'slots' ? 'Abrir Slots' : (aba === 'calibracoes' ? 'Abrir Calibrações' : 'Abrir Máquina');
        const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, rotuloAba);
        btn.addEventListener('click', () => abrirAvancado(aba, { origem: 'revisao' }));
        acoes.append(btn);
      }
      const passos = Array.isArray(x.passos_desbloqueio) ? x.passos_desbloqueio : [];
      lista.append(h('li', {},
        h('strong', {}, String(x.titulo || x.codigo || 'Bloqueio')),
        h('p', {}, String(x.mensagem || '')),
        passos.length ? h('ol', { class: 'passos-bloqueio' }, passos.map((p) => h('li', {}, String(p)))) : null,
        acoes));
    }
    wrapp.append(h('section', { class: 'bloco-revisao bloco-bloqueio', 'aria-labelledby': 'bloqueios-titulo' },
      h('div', { class: 'linha-titulo' },
        h('h3', { id: 'bloqueios-titulo' }, 'Bloqueios'),
        badge(plural(blocos.length, 'bloqueio', 'bloqueios'), 'erro')),
      h('p', { class: 'nota', style: { marginBottom: '10px' } }, 'Resolve estes pontos antes de criares o ficheiro. Nada foi alterado.'),
      lista));
  }

  const avisos = normalizarMensagens(plano.avisos, 'info');
  if (avisos.length) {
    wrapp.append(blocoAvisosRevisao(avisos));
  }

  wrapp.append(blocoMapeamento(plano));

  wrapp.append(h('section', { class: 'bloco-revisao', 'aria-labelledby': 'alteracoes-titulo' },
    h('h3', { id: 'alteracoes-titulo' }, 'O que muda no ficheiro'),
    construirTabelaDiff(plano)));

  const comp = blocoComparacao(plano);
  if (comp) wrapp.append(comp);
  wrapp.append(blocoIARevisao(plano));
  wrapp.append(blocoSuportesDivisao(plano));

  const nota = aplicado
    ? (abrirNoSlicerAtivo()
      ? 'Este plano já criou um ficheiro novo. Vou validar esse mesmo ficheiro antes de abrir; o original continua intacto. Nunca imprimo.'
      : 'Este plano já criou um ficheiro novo. Vou validar esse mesmo ficheiro sem abrir o slicer; a abertura automática está desligada. O original continua intacto. Nunca imprimo.')
    : (abrirNoSlicerAtivo()
      ? 'Ao confirmar, crio um ficheiro novo; o original fica intacto. Valido o mesmo ficheiro antes de abrir. Nunca imprimo.'
      : 'Ao confirmar, crio um ficheiro novo; o original fica intacto. Valido o mesmo ficheiro sem abrir o slicer; a abertura automática está desligada. Nunca imprimo.');
  const btnCancelar = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Cancelar');
  btnCancelar.addEventListener('click', cancelarRevisao);
  const btnConfirmar = h('button', {
    class: 'btn btn-primario btn-grande', type: 'button', id: 'btn-confirmar-revisao',
    disabled: !podeConfirmar,
    title: podeConfirmar ? '' : 'Resolve os bloqueios assinalados antes de continuares.',
  }, aplicado
    ? (abrirNoSlicerAtivo() ? 'Validar e abrir no slicer' : 'Validar o ficheiro')
    : (abrirNoSlicerAtivo() ? 'Confirmar e abrir no slicer' : 'Confirmar e validar'));
  btnConfirmar.addEventListener('click', confirmarRevisao);
  wrapp.append(h('div', { class: 'revisao-fim' },
    h('p', { class: 'nota-confirmacao' }, nota),
    h('div', { class: 'acoes-revisao' }, btnCancelar, btnConfirmar)));
  raiz.append(wrapp);
  if (foco) {
    const alternativa = (foco.chave === 'divisao-remover-corte' || String(foco.id || '').startsWith('div-extra-'))
      ? '#div-add-corte' : (eraDivisao ? '#divisao-titulo' : '#revisao-titulo');
    restaurarFoco(foco, alternativa);
  }
}

function cancelarRevisao() {
  if (estado.fluxoAtivo) return;
  const aplicado = Boolean(estado.plano && estado.plano.aplicado_em);
  if (!aplicado) estado.plano = null;
  estado.abertoAgora = false;
  irParaInicio();
}

function confirmarRevisao() {
  if (estado.fluxoAtivo) return;
  const plano = estado.plano;
  if (!plano) return;
  if (plano.aplicado_em) { validarResultado(); return; }
  if (!plano.pode_aplicar || (Array.isArray(plano.bloqueios) && plano.bloqueios.length)) return;
  confirmarEAbrir();
}

/* ---------- Progresso real ---------- */

const PASSOS_PROGRESSO = [
  { id: 'analise', rotulo: 'Análise e regras', sub: 'A proposta e os avisos estão prontos.' },
  { id: 'ficheiro', rotulo: 'Ficheiro criado', sub: 'A criar um ficheiro novo, sem tocar no original.' },
  { id: 'validar', rotulo: 'A validar', sub: 'Estrutura, pintura, G-code e fatiamento de teste.' },
  { id: 'abrir', rotulo: 'A abrir no slicer', sub: 'Só depois de a validação passar.' },
];
const SIMBOLO_PASSO = { pendente: '○', ativo: '◌', ok: '✓', erro: '✕' };
const TEXTO_PASSO = { pendente: 'pendente', ativo: 'em curso', ok: 'concluído', erro: 'falhou' };

function abrirProgresso(opcoes = {}) {
  const aplicar = opcoes.aplicar === true;
  const modal = $('#modal-progresso');
  const caixa = $('#modal-progresso-caixa');
  if (!modal || !caixa) return;
  limpar(caixa);
  caixa.classList.add('sem-fechar');
  caixa.setAttribute('tabindex', '-1');
  caixa.append(
    h('h2', { class: 'modal-titulo', id: 'progresso-titulo' }, aplicar ? 'A preparar o teu ficheiro' : 'A validar o teu ficheiro'),
    h('p', { class: 'modal-sub' }, 'Não feches esta janela. Valido o mesmo ficheiro antes de o abrir no slicer.'));
  const lista = h('ol', { class: 'progresso-lista', 'aria-live': 'polite' });
  for (const passo of PASSOS_PROGRESSO) {
    let estadoInicial = 'pendente';
    if (passo.id === 'analise') estadoInicial = 'ok';
    else if (passo.id === 'ficheiro') estadoInicial = aplicar ? 'ativo' : 'ok';
    const li = h('li', { class: `progresso-passo ${estadoInicial}`, dataset: { passo: passo.id } },
      h('span', { class: 'progresso-simbolo', 'aria-hidden': 'true' }, SIMBOLO_PASSO[estadoInicial]),
      h('span', {},
        h('span', { class: 'progresso-texto' }, passo.rotulo),
        h('span', { class: 'progresso-sub' }, passo.sub),
        h('span', { class: 'sr-only progresso-estado' }, `Estado: ${TEXTO_PASSO[estadoInicial]}.`)));
    lista.append(li);
  }
  caixa.append(lista);
  caixa.append(h('p', { class: 'progresso-nota' }, 'Não imprimo nem envio para a impressora. O original fica intacto do princípio ao fim.'));
  modal._cancelar = null;
  abrirModal(modal, { foco: caixa });
}

function marcarProgresso(id, estadoPasso) {
  const modal = $('#modal-progresso');
  if (!modal) return;
  const li = modal.querySelector(`[data-passo="${id}"]`);
  if (!li) return;
  li.className = `progresso-passo ${estadoPasso}`;
  const simbolo = li.querySelector('.progresso-simbolo');
  const textoEstado = li.querySelector('.progresso-estado');
  if (simbolo) simbolo.textContent = SIMBOLO_PASSO[estadoPasso] || '○';
  if (textoEstado) textoEstado.textContent = `Estado: ${TEXTO_PASSO[estadoPasso] || estadoPasso}.`;
}

function fecharProgresso() {
  const modal = $('#modal-progresso');
  if (!modal) return;
  fecharModal(modal);
}

/* ---------- Aplicar / validar / abrir ---------- */

async function executarValidacaoEAbertura(plano, opcoes = {}) {
  const abrirAutomatico = opcoes.abrirAutomatico !== false;
  let dadosV;
  try {
    dadosV = await api('POST', '/api/validar', { plano_id: plano.plano_id });
  } catch (e) {
    marcarProgresso('validar', 'erro');
    return { tipo: 'erro-validar', erro: e, plano: estado.plano || plano };
  }
  const planoV = (dadosV && dadosV.plano) || plano;
  const validacao = (dadosV && dadosV.validacao) || (planoV && planoV.validacao) || null;
  if (planoV && validacao) planoV.validacao = validacao;
  if (!validacao || validacao.valido !== true) {
    marcarProgresso('validar', 'erro');
    return { tipo: 'invalido', plano: planoV, validacao: validacao || null };
  }
  marcarProgresso('validar', 'ok');
  if (!abrirAutomatico) {
    marcarProgresso('abrir', 'pendente');
    return { tipo: 'validado', plano: planoV, validacao };
  }
  marcarProgresso('abrir', 'ativo');
  try {
    const dadosA = await api('POST', '/api/abrir', { plano_id: plano.plano_id });
    const planoA = (dadosA && dadosA.plano) || planoV;
    marcarProgresso('abrir', 'ok');
    return { tipo: 'aberto', plano: planoA, validacao };
  } catch (e) {
    marcarProgresso('abrir', 'erro');
    return { tipo: 'erro-abrir', erro: e, plano: planoV, validacao };
  }
}

function dialogoValidacaoFalhou(validacao) {
  const semSlicer = validacaoSemSlicer(validacao);
  const est = (validacao && validacao.estrutural) || {};
  const fat = (validacao && validacao.fatiamento) || {};
  if (semSlicer) {
    mostrarErro(Object.assign(new Error('Sem slicer'), { codigo: 'sem-slicer-next' }), {
      contexto: 'validar',
      tentar: validarResultado,
      avancadoAba: 'maquina',
      origemAvancado: 'resultado',
      mostrarAvancado: true,
      titulo: 'Sem slicer não consigo validar',
      texto: 'O ficheiro novo foi criado, mas não foi possível validar o fatiamento sem o slicer. Por segurança, não abri o slicer. Instala-o ou indica o caminho em Avançado > Máquina e tenta validar outra vez.',
    });
    return;
  }
  const errosEstruturais = Array.isArray(est.erros) ? est.erros.filter(Boolean) : [];
  const crash = Boolean(fat && (fat.crash === true || fat.codigo === 'slicer-crash'));
  const prevenido = Boolean(fat && (fat.prevenido === true || fat.codigo === 'slicer-crash-prevenido'));
  // v0.9.1 Fase 2: quando a validação estrutural passou e só o fatiamento
  // foi evitado pela guarda anti-crash, não há motivo para um modal de erro:
  // o Resultado mostra um estado calmo e o botão «Abrir no slicer».
  if (prevenido && validacaoAberturaEstrutural(validacao, estado.plano)) {
    toast('O ficheiro preparado passou a validação estrutural; o fatiamento de teste foi evitado por segurança. O original ficou intacto e nada foi impresso.', 'aviso', 6000);
    return;
  }
  const detalhe = errosEstruturais.length
    ? `Erro estrutural: ${limparMensagem(errosEstruturais[0])}`
    : (fat && fat.mensagem ? limparMensagem(fat.mensagem) : 'O fatiamento de teste não passou.');
  if (crash || prevenido) {
    mostrarErro(Object.assign(new Error(detalhe), {
      codigo: crash ? 'slicer-crash' : 'slicer-crash-prevenido',
      detalhes: { exit_code: fat && fat.detalhes ? fat.detalhes.exit_code : undefined },
    }), {
      contexto: 'validar',
      tentar: validarResultado,
      retryLabel: 'Tentar de novo',
      titulo: crash ? 'O slicer fechou inesperadamente' : 'Fatiamento evitado por segurança',
      texto: crash
        ? 'O ficheiro novo está preparado e o original ficou intacto, mas o Anycubic Slicer Next fechou durante o fatiamento de teste. Nada foi impresso nem enviado para a impressora. Isto costuma acontecer em 3MF com vários tabuleiros/peças de outra marca: abre o 3MF manualmente no slicer para confirmar.'
        : 'O ficheiro novo está preparado e o original ficou intacto, mas o fatiamento de teste não foi executado para evitar um fecho inesperado do slicer (o 3MF tem vários tabuleiros/instâncias de outra marca). Nada foi impresso nem enviado para a impressora. Abre o 3MF manualmente no slicer para confirmar.',
      icone: 'aviso',
    });
    return;
  }
  mostrarErro(Object.assign(new Error(detalhe), { codigo: 'validacao-fatiamento-falhou' }), {
    contexto: 'validar',
    tentar: validarResultado,
    retryLabel: 'Tentar de novo',
    titulo: 'A validação não passou',
    texto: 'O ficheiro novo foi criado, mas a validação não passou. Por segurança, não abri o slicer. Vê os detalhes no resultado; podes tentar validar outra vez.',
    icone: 'aviso',
  });
}

function tratarResultadoFluxo(resultado) {
  estado.fluxoAtivo = false;
  fecharProgresso();
  if (!resultado) return;
  if (resultado.tipo === 'aberto') {
    estado.plano = resultado.plano;
    estado.abertoAgora = true;
    estado.erroValidacaoMensagem = null;
    renderResultado();
    mostrarTela('resultado');
    toast('slicer aberto com o ficheiro validado. Nada foi impresso.');
    return;
  }
  if (resultado.tipo === 'validado') {
    estado.plano = resultado.plano || estado.plano;
    estado.abertoAgora = false;
    estado.erroValidacaoMensagem = null;
    renderResultado();
    mostrarTela('resultado');
    toast('Ficheiro validado. A abertura automática está desligada; usa «Abrir no slicer» para o abrires.', 'ok', 6000);
    return;
  }
  if (resultado.tipo === 'invalido') {
    estado.plano = resultado.plano || estado.plano;
    estado.abertoAgora = false;
    estado.erroValidacaoMensagem = null;
    renderResultado();
    mostrarTela('resultado');
    dialogoValidacaoFalhou(resultado.validacao);
    return;
  }
  if (resultado.tipo === 'erro-validar') {
    estado.plano = resultado.plano || estado.plano;
    estado.abertoAgora = false;
    estado.erroValidacaoMensagem = limparMensagem(resultado.erro && resultado.erro.message) || 'A validação não foi concluída.';
    renderResultado();
    mostrarTela('resultado');
    mostrarErro(resultado.erro || new Error('A validação não foi concluída.'), {
      contexto: 'validar', tentar: validarResultado, origemAvancado: 'resultado',
    });
    return;
  }
  if (resultado.tipo === 'erro-abrir') {
    estado.plano = resultado.plano || estado.plano;
    estado.abertoAgora = false;
    estado.erroValidacaoMensagem = null;
    renderResultado();
    mostrarTela('resultado');
    mostrarErro(resultado.erro || new Error('Não consegui abrir o slicer.'), {
      contexto: 'abrir', tentar: abrirResultado, avancadoAba: 'maquina', origemAvancado: 'resultado',
    });
  }
}

/* Retoma segura quando a reparação local falha de forma controlada: o motor
   nunca alterou a malha original. Limpa só as peças/reparação em causa e
   repete o mesmo pedido; o 3MF novo leva a malha original dessas peças,
   intacta, e segue para validação e abertura no slicer (que pode tentar
   repará-las). */
async function continuarSemReparar(erro, opcoes) {
  if (estado.fluxoAtivo) return;
  const plano = estado.plano;
  if (!plano) return;
  const det = (erro && erro.detalhes && typeof erro.detalhes === 'object') ? erro.detalhes : {};
  const pecas = Array.isArray(det.pecas) ? det.pecas : [];
  const afetadas = [];
  if (!plano.malhas_ui_pecas || typeof plano.malhas_ui_pecas !== 'object') plano.malhas_ui_pecas = {};
  for (const p of pecas) {
    const id = p && p.id ? String(p.id) : '';
    if (!id) continue;
    if (plano.malhas_ui_pecas[id]) delete plano.malhas_ui_pecas[id];
    afetadas.push(String(p.nome || p.objeto || id));
  }
  if (det.operacao === 'reparar' || !pecas.length) {
    plano.malhas_ui_reparar = false;
    if (plano.malhas_ui_nivel) plano.malhas_ui_nivel = '';
  }
  if (estado.tela === 'revisao') renderRevisao();
  toast(afetadas.length
    ? `A continuar sem reparar: ${afetadas.join(', ')}. A malha original dessas peças fica intacta; o slicer pode tentar repará-las.`
    : 'A continuar sem reparar a malha: fica a original intacta; o slicer pode tentar repará-la.', 'aviso', 6000);
  await confirmarEAbrir();
}

async function confirmarEAbrir() {
  if (estado.fluxoAtivo) return;
  const plano = estado.plano;
  if (!plano || plano.aplicado_em || !plano.pode_aplicar) return;
  estado.fluxoAtivo = true;
  estado.erroValidacaoMensagem = null;
  abrirProgresso({ aplicar: true });
  let dados;
  try {
    const payloadAplicar = { plano_id: plano.plano_id, confirmado: true, sha256_plano: plano.sha256_plano };
    const cab = plano.cabimento || {};
    const corrDisp = cab.correcoes_disponiveis || {};
    const correcoes = {};
    if (corrDisp.escala_polegadas && plano.correcoes_ui_escala) correcoes.escala_polegadas = true;
    if (corrDisp.assentar_mesa && plano.correcoes_ui_assentar) correcoes.assentar_mesa = true;
    if (Object.keys(correcoes).length) payloadAplicar.correcoes = correcoes;
    const gcodeInfo = plano.gcode_estrangeiro || {};
    if (gcodeInfo.remocao_disponivel && plano.remocoes_ui_gcode) {
      payloadAplicar.remocoes = { gcode_personalizado_estrangeiro: true };
    }
    const malhasInfo = plano.malhas_avancado || {};
    const operacoes = {};
    if (malhasInfo.reparacao && malhasInfo.reparacao.disponivel && plano.malhas_ui_reparar) operacoes.reparar = true;
    const repPecasInfo = malhasInfo.reparacao_pecas || {};
    if (Array.isArray(repPecasInfo.pecas) && plano.malhas_ui_pecas && typeof plano.malhas_ui_pecas === 'object') {
      const idsPecas = repPecasInfo.pecas
        .filter((p) => p && p.elegivel && p.tem_problemas && plano.malhas_ui_pecas[p.id]
          && !(p.problemas && Number(p.problemas.arestas_nao_manifold || 0) > 0))
        .map((p) => p.id);
      if (idsPecas.length) operacoes.reparar_pecas = idsPecas;
    }
    const simpInfo = malhasInfo.simplificacao || {};
    const niveisDisp = simpInfo.niveis || {};
    const nivelEscolhido = String(plano.malhas_ui_nivel || '');
    if (nivelEscolhido && niveisDisp[nivelEscolhido] && niveisDisp[nivelEscolhido].disponivel) {
      operacoes.simplificar = nivelEscolhido;
    }
    if (Object.keys(operacoes).length) payloadAplicar.operacoes = operacoes;
    const reorgInfo = malhasInfo.reorganizacao || {};
    if (reorgInfo.ok && Number(reorgInfo.total_tabuleiros || 0) >= 2 && plano.malhas_ui_reorganizar) {
      payloadAplicar.reorganizar = true;
    }
    // v0.9.2 Fase 2: otimizador opt-in — só os pacotes escolhidos e disponíveis.
    const otimInfo = plano.otimizador || {};
    const otimPacotes = Array.isArray(otimInfo.pacotes) ? otimInfo.pacotes : [];
    const escolhidosOtim = otimPacotes
      .filter((p) => p && p.disponivel && plano.otimizador_ui && plano.otimizador_ui[p.id])
      .map((p) => String(p.id));
    if (escolhidosOtim.length) payloadAplicar.otimizador = { pacotes: escolhidosOtim };
    dados = await api('POST', '/api/aplicar', payloadAplicar);
  } catch (e) {
    marcarProgresso('ficheiro', 'erro');
    estado.fluxoAtivo = false;
    fecharProgresso();
    if (e && e.codigo === 'confirmacao-desatualizada') {
      mostrarErro(e, { contexto: 'revisao' });
    } else if (e && e.codigo === 'plano-bloqueado') {
      mostrarErro(e, { contexto: 'revisao' });
    } else {
      mostrarErro(e, { contexto: 'aplicar', tentar: confirmarEAbrir });
    }
    return;
  }
  const novoPlano = dados && dados.plano;
  if (!novoPlano || !novoPlano.aplicado_em) {
    marcarProgresso('ficheiro', 'erro');
    estado.fluxoAtivo = false;
    fecharProgresso();
    mostrarErro(Object.assign(new Error('O programa não confirmou a criação do ficheiro novo. Nada foi aberto.'), { codigo: 'resposta-invalida' }), {
      contexto: 'aplicar', tentar: confirmarEAbrir,
    });
    return;
  }
  estado.plano = novoPlano;
  marcarProgresso('ficheiro', 'ok');
  marcarProgresso('validar', 'ativo');
  try {
    const resultado = await executarValidacaoEAbertura(novoPlano, { abrirAutomatico: abrirNoSlicerAtivo() });
    tratarResultadoFluxo(resultado);
  } catch (e) {
    estado.fluxoAtivo = false;
    fecharProgresso();
    estado.plano = novoPlano;
    estado.abertoAgora = false;
    estado.erroValidacaoMensagem = limparMensagem(e && e.message) || 'A validação não foi concluída.';
    renderResultado();
    mostrarTela('resultado');
    mostrarErro(e, { contexto: 'validar', tentar: validarResultado, origemAvancado: 'resultado' });
  }
}

async function validarResultado() {
  if (estado.fluxoAtivo) return;
  const plano = estado.plano;
  if (!plano || !plano.aplicado_em) return;
  estado.fluxoAtivo = true;
  estado.erroValidacaoMensagem = null;
  abrirProgresso({ aplicar: false });
  try {
    const resultado = await executarValidacaoEAbertura(plano, { abrirAutomatico: abrirNoSlicerAtivo() });
    tratarResultadoFluxo(resultado);
  } catch (e) {
    estado.fluxoAtivo = false;
    fecharProgresso();
    estado.erroValidacaoMensagem = limparMensagem(e && e.message) || 'A validação não foi concluída.';
    renderResultado();
    mostrarTela('resultado');
    mostrarErro(e, { contexto: 'validar', tentar: validarResultado, origemAvancado: 'resultado' });
  }
}

async function abrirResultado() {
  if (estado.fluxoAtivo) return;
  const plano = estado.plano;
  if (!plano || !plano.plano_id) return;
  const aberturaEstrutural = Boolean(plano.aplicado_em && validacaoAberturaEstrutural(plano.validacao, plano));
  if (!plano.aplicado_em || !plano.validacao || (plano.validacao.valido !== true && !aberturaEstrutural)) {
    if (plano.aplicado_em && plano.validacao && plano.validacao.valido !== true) dialogoValidacaoFalhou(plano.validacao);
    else mostrarErro(Object.assign(new Error('Só abro o slicer depois de uma validação válida do mesmo ficheiro.'), { codigo: 'validacao-em-falta' }), { contexto: 'abrir' });
    return;
  }
  estado.fluxoAtivo = true;
  const btn = $('#btn-resultado-abrir');
  if (btn) { btn.disabled = true; btn.textContent = 'A abrir…'; btn.setAttribute('aria-busy', 'true'); }
  try {
    const dados = await api('POST', '/api/abrir', { plano_id: plano.plano_id });
    estado.plano = (dados && dados.plano) || estado.plano;
    estado.abertoAgora = true;
    estado.fluxoAtivo = false;
    renderResultado();
    toast(aberturaEstrutural
      ? 'slicer aberto com o ficheiro preparado. A validação estrutural passou e o fatiamento de teste foi evitado por segurança. Nada foi impresso.'
      : 'slicer aberto com o ficheiro validado. Nada foi impresso.');
  } catch (e) {
    estado.fluxoAtivo = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Abrir no slicer'; btn.removeAttribute('aria-busy'); }
    mostrarErro(e, { contexto: 'abrir', tentar: abrirResultado, avancadoAba: 'maquina', origemAvancado: 'resultado' });
  }
}

function abrirPastaSaida() {
  const plano = estado.plano;
  if (!plano || !plano.plano_id) return;
  abrirPastaDePlano(plano.plano_id, plano.pasta_saida || plano.saida_3mf || '', $('#btn-resultado-pasta'), abrirPastaSaida);
}

async function abrirPastaDePlano(planoId, caminho, botao, retomar) {
  if (botao && botao.disabled) return;
  if (botao) { botao.disabled = true; botao.setAttribute('aria-busy', 'true'); }
  try {
    await api('POST', '/api/abrir-pasta', { tipo: 'saida', plano_id: planoId });
    toast('Pasta de saída aberta.');
  } catch (e) {
    mostrarErro(e, { contexto: 'abrir-pasta', caminho, tentar: retomar });
  } finally {
    if (botao && botao.isConnected) { botao.disabled = false; botao.removeAttribute('aria-busy'); }
  }
}

function prepararOutro() {
  estado.arquivo = null;
  estado.trabalho = null;
  estado.plano = null;
  estado.abertoAgora = false;
  estado.erroValidacaoMensagem = null;
  estado.maisObjetivosAberto = false;
  const input = $('#ficheiro');
  if (input) input.value = '';
  irParaInicio();
  limparAvisoInicio();
  const zona = $('#zona-ficheiro');
  if (zona) setTimeout(() => { try { zona.focus(); } catch (e) { /* opcional */ } }, 60);
}

function nomeBase(caminho) {
  const s = String(caminho || '');
  const partes = s.split(/[\\/]/);
  return partes[partes.length - 1] || 'ficheiro.3mf';
}

function irParaResultadoAtual() {
  if (!estado.plano || !estado.plano.aplicado_em) return;
  mostrarTela('resultado');
  renderResultado();
}

async function recarregarPlanoAtualizado() {
  const plano = estado.plano;
  if (!plano || !plano.plano_id) return;
  try {
    const dados = await api('GET', `/api/planos/${encodeURIComponent(plano.plano_id)}`);
    estado.plano = dados.plano;
    estado.abertoAgora = false;
    estado.fluxoAtivo = false;
    renderRevisao();
    mostrarTela('revisao');
    toast('O plano foi atualizado. Revê a versão atual e confirma de novo.');
  } catch (e) {
    mostrarErro(e, { contexto: 'revisao', tentar: recarregarPlanoAtualizado });
  }
}

/* ---------- Resultado ---------- */

function cartaoFicheiroResultado(plano) {
  const nome = nomeBase(plano.saida_3mf) || (estado.arquivo && estado.arquivo.name) || 'ficheiro.3mf';
  return h('div', { class: 'ficheiro-cartao resultado-ficheiro' },
    h('span', { class: 'ficheiro-icone', 'aria-hidden': 'true' }, '3MF'),
    h('div', { class: 'ficheiro-dados' },
      h('div', { class: 'ficheiro-nome' }, nome),
      h('div', { class: 'ficheiro-meta' }, 'Ficheiro novo · o original ficou intacto'),
      plano.saida_3mf ? h('div', { class: 'ajuda quebrado' }, String(plano.saida_3mf)) : null));
}

function renderResultado() {
  const raiz = $('#resultado-conteudo');
  if (!raiz) return;
  const foco = capturarFoco(raiz);
  limpar(raiz);
  const plano = estado.plano;
  if (!plano || !plano.aplicado_em) {
    raiz.append(h('div', { class: 'resultado' },
      h('div', { class: 'resultado-cabeca' },
        h('p', { class: 'sobretitulo' }, 'Resultado'),
        h('h2', { id: 'resultado-titulo' }, 'Ainda não há um ficheiro preparado.')),
      h('div', { class: 'cartao-destaque revisao-vazia' },
        h('p', { class: 'nota' }, 'Escolhe um ficheiro no Início e confirma a revisão para criares um ficheiro novo.'),
        h('button', { class: 'btn btn-primario', type: 'button', onclick: irParaInicio }, 'Voltar ao início'))));
    if (foco) restaurarFoco(foco, '#resultado-titulo');
    return;
  }
  const validacao = plano.validacao || null;
  const valido = Boolean(validacao && validacao.valido === true);
  const aberturaEstrutural = !valido && validacaoAberturaEstrutural(validacao, plano);
  const semSlicer = !valido && validacaoSemSlicer(validacao);
  const aberto = Boolean((valido || aberturaEstrutural) && (plano.aberto_em || estado.abertoAgora));
  const wrapp = h('div', { class: 'resultado' });

  if (aberturaEstrutural) {
    // v0.9.1 Fase 2: estado calmo quando a validação estrutural passou mas o
    // fatiamento de teste foi evitado pela guarda anti-crash. O botão só
    // aparece porque o backend volta a conferir SHA-256, original e membros.
    wrapp.append(h('div', { class: 'resultado-cabeca' },
      h('div', { class: 'resultado-icone', 'aria-hidden': 'true' }, '✓'),
      h('p', { class: 'sobretitulo' }, 'Resultado'),
      h('h2', { id: 'resultado-titulo' }, 'Fatiamento de teste evitado por segurança'),
      h('p', { class: 'resultado-sub' }, 'O ficheiro novo passou a validação estrutural e o original ficou intacto. O slicer não foi aberto automaticamente.')));
    if (aberto) {
      wrapp.append(h('div', { class: 'estado-abertura ok', role: 'status' },
        h('span', { class: 'estado-ponto', 'aria-hidden': 'true' }, '✓'),
        h('div', {}, h('strong', {}, 'slicer aberto'),
          h('p', {}, 'O slicer foi aberto com o ficheiro preparado. A ordem de impressão é tua.'))));
    } else {
      wrapp.append(h('div', { class: 'estado-abertura aviso', role: 'status' },
        h('span', { class: 'estado-ponto', 'aria-hidden': 'true' }, '!'),
        h('div', {}, h('strong', {}, 'slicer ainda não aberto'),
          h('p', {}, 'O ficheiro preparado está pronto. Usa o botão «Abrir no slicer» para o abrires e confirmares no slicer; a validação estrutural já passou.'))));
    }
    const est = validacao.estrutural || {};
    const fat = validacao.fatiamento || {};
    const bloco = h('div', { class: 'bloco-falha' },
      h('h3', {}, 'O que foi verificado'),
      h('p', {}, 'A estrutura do 3MF preparado, as cores e os tabuleiros foram validados, o original ficou intacto e o ficheiro preparado corresponde ao mesmo SHA-256. O fatiamento de teste foi evitado para não arriscar um fecho inesperado do slicer.'),
      h('p', {}, 'Nada foi impresso nem enviado para a impressora. Podes abrir o 3MF no slicer para o confirmares visualmente e fatiar aí.'));
    if (Array.isArray(est.erros) && est.erros.length) {
      bloco.append(h('ul', { class: 'lista-erros' }, est.erros.map((x) => h('li', {}, limparMensagem(x)))));
    }
    const bruto = (fat && fat.detalhes && (fat.detalhes.detalhe_tecnico || fat.detalhes.exit_code !== undefined))
      ? `${fat.detalhes.exit_code !== undefined ? 'Código de saída: ' + fat.detalhes.exit_code + ' | ' : ''}${fat.detalhes.detalhe_tecnico || ''}`
      : (fat.mensagem || '');
    if (bruto) bloco.append(h('details', { class: 'valor-completo' }, h('summary', {}, 'Detalhe técnico (opcional)'), h('pre', { class: 'valor-bruto', 'data-i18n-ignore': '1' }, String(bruto).slice(0, 1500))));
    wrapp.append(bloco);
    wrapp.append(cartaoFicheiroResultado(plano));
    const btnAbrir = h('button', { class: 'btn btn-primario btn-grande', type: 'button', id: 'btn-resultado-abrir' }, 'Abrir no slicer');
    btnAbrir.addEventListener('click', abrirResultado);
    const btnValidar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-resultado-validar' }, 'Validar outra vez');
    btnValidar.addEventListener('click', validarResultado);
    const btnPasta = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-resultado-pasta' }, 'Abrir pasta');
    btnPasta.addEventListener('click', abrirPastaSaida);
    const btnOutro = h('button', { class: 'btn btn-fantasma', type: 'button', id: 'btn-resultado-outro' }, 'Preparar outro ficheiro');
    btnOutro.addEventListener('click', prepararOutro);
    // «Validar outra vez» fica em segundo plano para não competir com a ação
    // principal, que é abrir o ficheiro já verificado estruturalmente.
    wrapp.append(h('div', { class: 'resultado-acoes' }, btnAbrir, btnValidar, btnPasta, btnOutro));
    wrapp.append(h('p', { class: 'resultado-nota' }, 'Nunca imprimi nem enviei nada para a impressora. O ficheiro novo está guardado. A abertura volta a conferir o SHA-256 e a validação estrutural antes de abrir o slicer.'));
  } else if (valido) {
    wrapp.append(h('div', { class: 'resultado-cabeca' },
      h('div', { class: 'resultado-icone', 'aria-hidden': 'true' }, '✓'),
      h('p', { class: 'sobretitulo' }, 'Resultado'),
      h('h2', { id: 'resultado-titulo' }, 'Pronto para fatiar no slicer'),
      h('p', { class: 'resultado-sub' }, 'O ficheiro novo está validado e o original ficou intacto.')));

    if (aberto) {
      wrapp.append(h('div', { class: 'estado-abertura ok', role: 'status' },
        h('span', { class: 'estado-ponto', 'aria-hidden': 'true' }, '✓'),
        h('div', {}, h('strong', {}, 'slicer aberto'),
          h('p', {}, 'O slicer foi aberto com o ficheiro validado. A ordem de impressão é tua.'))));
    } else {
      wrapp.append(h('div', { class: 'estado-abertura aviso', role: 'status' },
        h('span', { class: 'estado-ponto', 'aria-hidden': 'true' }, '!'),
        h('div', {}, h('strong', {}, 'slicer ainda não aberto'),
          h('p', {}, abrirNoSlicerAtivo()
            ? 'O ficheiro está validado, mas o slicer não abriu automaticamente. Usa o botão «Abrir no slicer» ou confirma o caminho em Avançado > Máquina.'
            : 'O ficheiro está validado e a abertura automática está desligada. Usa o botão «Abrir no slicer» quando quiseres abri-lo.'))));
    }

    const fat = validacao.fatiamento || {};
    const placasResumo = resumoPlacasValidacao(fat.plates);
    const metricas = h('div', { class: 'metricas' });
    const totalPlacas = placasResumo.placas || (plano.analise && plano.analise.placas && plano.analise.placas.quantidade) || 1;
    metricas.append(h('div', { class: 'metrica' }, h('span', { class: 'metrica-rotulo' }, 'Placas'), h('span', { class: 'metrica-valor' }, String(totalPlacas))));
    if (placasResumo.camadas !== null) {
      metricas.append(h('div', { class: 'metrica' }, h('span', { class: 'metrica-rotulo' }, 'Camadas'), h('span', { class: 'metrica-valor' }, fmtNum(placasResumo.camadas, 0))));
    }
    if (placasResumo.tempo !== null) {
      metricas.append(h('div', { class: 'metrica' }, h('span', { class: 'metrica-rotulo' }, 'Tempo estimado'), h('span', { class: 'metrica-valor' }, fmtDuracaoSegundos(placasResumo.tempo)), h('span', { class: 'metrica-sub' }, 'estimativa do slicer')));
    }
    if (placasResumo.gramas !== null) {
      metricas.append(h('div', { class: 'metrica' }, h('span', { class: 'metrica-rotulo' }, 'Filamento'), h('span', { class: 'metrica-valor' }, `${fmtNum(placasResumo.gramas, 2)} g`), h('span', { class: 'metrica-sub' }, 'estimativa do slicer')));
    }
    wrapp.append(metricas);
    if (placasResumo.itens.length > 1) {
      wrapp.append(h('ul', { class: 'lista-placas' }, placasResumo.itens.map((p, i) => h('li', {},
        h('strong', {}, `Placa ${i + 1}`),
        p.layers !== null ? `${fmtNum(p.layers, 0)} camadas` : null,
        p.tempoTexto ? `tempo ${p.tempoTexto}` : null,
        p.gramas !== null ? `${fmtNum(p.gramas, 2)} g` : null))));
    }
    wrapp.append(cartaoFicheiroResultado(plano));

    const btnAbrir = h('button', { class: 'btn btn-primario btn-grande', type: 'button', id: 'btn-resultado-abrir' }, 'Abrir no slicer');
    btnAbrir.addEventListener('click', abrirResultado);
    const btnPasta = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-resultado-pasta' }, 'Abrir pasta');
    btnPasta.addEventListener('click', abrirPastaSaida);
    const btnOutro = h('button', { class: 'btn btn-fantasma', type: 'button', id: 'btn-resultado-outro' }, 'Preparar outro ficheiro');
    btnOutro.addEventListener('click', prepararOutro);
    wrapp.append(h('div', { class: 'resultado-acoes' }, btnAbrir, btnPasta, btnOutro));
    wrapp.append(h('p', { class: 'resultado-nota' }, 'Nunca imprimi nem enviei nada para a impressora. A validação estrutural e o fatiamento de teste foram feitos sobre o mesmo ficheiro que o slicer vai abrir.'));
  } else {
    wrapp.append(h('div', { class: 'resultado-cabeca' },
      h('div', { class: 'resultado-icone falha', 'aria-hidden': 'true' }, '!'),
      h('p', { class: 'sobretitulo' }, 'Resultado'),
      h('h2', { id: 'resultado-titulo' }, semSlicer ? 'Ficheiro criado, sem validação de fatiamento' : 'A validação não passou'),
      h('p', { class: 'resultado-sub' }, 'O ficheiro novo foi criado e o original ficou intacto. Por segurança, o slicer não foi aberto.')));

    const bloco = h('div', { class: 'bloco-falha' }, h('h3', {}, 'O que falhou'));
    const est = (validacao && validacao.estrutural) || {};
    const fat = (validacao && validacao.fatiamento) || {};
    if (semSlicer) {
      bloco.append(h('p', {}, 'O slicer não está instalado ou não foi encontrado, por isso não foi possível fazer o fatiamento de teste. O ficheiro existe e está guardado, mas não foi validado nem aberto.'));
      bloco.append(h('p', {}, 'Instala o slicer ou indica o caminho do executável em Avançado > Máquina e valida outra vez.'));
    } else if (validacao) {
      const fatCrash = Boolean(fat && (fat.crash === true || fat.codigo === 'slicer-crash'));
      const fatPrevenido = Boolean(fat && (fat.prevenido === true || fat.codigo === 'slicer-crash-prevenido'));
      if (fatCrash || fatPrevenido) {
        bloco.append(h('p', {}, fatCrash
          ? 'O Anycubic Slicer Next fechou inesperadamente durante o fatiamento de teste. O ficheiro novo está guardado, o original ficou intacto e nada foi impresso nem enviado para a impressora.'
          : 'O fatiamento de teste não foi executado para evitar um fecho inesperado do slicer (o 3MF tem vários tabuleiros/instâncias de outra marca). O ficheiro novo está guardado e o original ficou intacto.'));
        // v0.9.1 Fase 2: o botão «Abrir no slicer» abaixo só fica ativo no caso
        // exato (estrutural OK + fatiamento evitado); caso contrário, diz-se
        // claramente que o problema é estrutural e não se sugere abrir.
        const estruturalOk = est && est.ok === true;
        bloco.append(h('p', {}, estruturalOk
          ? 'Costuma acontecer com 3MF de outra marca com vários tabuleiros/peças. Se a validação estrutural e o original estiverem em ordem, usa o botão «Abrir no slicer» no fim desta página; se voltar a fechar, reporta o erro ao projeto do slicer.'
          : 'Costuma acontecer com 3MF de outra marca com vários tabuleiros/peças. Como a validação estrutural também não passou, o botão «Abrir no slicer» fica indisponível.'));
        const bruto = (fat && fat.detalhes && (fat.detalhes.detalhe_tecnico || fat.detalhes.exit_code !== undefined))
          ? `${fat.detalhes.exit_code !== undefined ? 'Código de saída: ' + fat.detalhes.exit_code + ' | ' : ''}${fat.detalhes.detalhe_tecnico || ''}`
          : (fat.mensagem || '');
        if (bruto) bloco.append(h('details', { class: 'valor-completo' }, h('summary', {}, 'Detalhe técnico (opcional)'), h('pre', { class: 'valor-bruto' }, String(bruto).slice(0, 1500))));
      } else {
        if (fat && fat.mensagem) bloco.append(h('p', {}, limparMensagem(fat.mensagem)));
      }
      if (Array.isArray(est.erros) && est.erros.length) {
        bloco.append(h('ul', { class: 'lista-erros' }, est.erros.map((x) => h('li', {}, limparMensagem(x)))));
      }
      if (!fat.mensagem && (!est.erros || !est.erros.length)) bloco.append(h('p', {}, 'A validação não devolveu detalhes. Podes tentar validar outra vez.'));
    } else {
      bloco.append(h('p', {}, estado.erroValidacaoMensagem || 'A validação ainda não foi concluída. Tenta validar outra vez.'));
      bloco.append(h('p', {}, 'O ficheiro novo está guardado na pasta de saída. Nada foi aberto no slicer.'));
    }
    const btnValidar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-resultado-validar' }, 'Validar outra vez');
    btnValidar.addEventListener('click', validarResultado);
    const acoesBloco = h('div', { class: 'acoes' }, btnValidar);
    if (semSlicer) {
      const btnMaq = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Avançado > Máquina');
      btnMaq.addEventListener('click', () => abrirAvancado('maquina', { origem: 'resultado' }));
      acoesBloco.append(btnMaq);
    }
    bloco.append(acoesBloco);
    wrapp.append(bloco);
    wrapp.append(cartaoFicheiroResultado(plano));

    const btnPasta = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-resultado-pasta' }, 'Abrir pasta');
    btnPasta.addEventListener('click', abrirPastaSaida);
    const btnOutro = h('button', { class: 'btn btn-fantasma', type: 'button', id: 'btn-resultado-outro' }, 'Preparar outro ficheiro');
    btnOutro.addEventListener('click', prepararOutro);
    const btnAbrir = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-resultado-abrir', disabled: true, title: 'Só abre depois de uma validação válida do mesmo ficheiro.' }, 'Abrir no slicer');
    wrapp.append(h('div', { class: 'resultado-acoes' }, btnValidar, btnPasta, btnOutro, btnAbrir));
    wrapp.append(h('p', { class: 'resultado-nota' }, 'Nunca imprimi nem enviei nada para a impressora. O ficheiro novo está guardado e o original ficou intacto.'));
  }
  raiz.append(wrapp);
  if (foco) restaurarFoco(foco, '#resultado-titulo');
}

/* ---------- Avançado: estrutura e separadores ---------- */

function iniciarCargaAba(aba) {
  estado.avancado.cargas[aba] = (estado.avancado.cargas[aba] || 0) + 1;
  return estado.avancado.cargas[aba];
}

function cargaAbaValida(aba, token) {
  return estado.avancado.cargas[aba] === token;
}

function mostrarCarregandoPainel(panel, texto = 'A carregar…') {
  limpar(panel);
  panel.append(h('div', { class: 'carregando-caixa', style: { margin: '14px auto' } },
    h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('p', {}, texto)));
}

function mostrarErroNoPainel(panel, erro, contexto, tentar) {
  limpar(panel);
  const d = diagnosticarErro(erro, { contexto });
  const caixa = h('div', { class: 'painel-aviso', role: 'alert' },
    h('strong', {}, d.titulo),
    h('p', {}, d.texto));
  if (d.extra.length) {
    for (const ex of d.extra) caixa.append(h('div', { class: 'modal-extra' }, h('strong', {}, ex.rotulo), h('div', { class: 'caminho' }, ex.valor)));
  }
  if (typeof tentar === 'function') {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Tentar de novo');
    btn.addEventListener('click', tentar);
    caixa.append(h('div', { class: 'acoes' }, btn));
  }
  panel.append(caixa);
}

function construirAvancado() {
  const raiz = $('#avancado-conteudo');
  limpar(raiz);
  const btnVoltar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-avancado-voltar' }, '← Voltar ao início');
  btnVoltar.addEventListener('click', voltarDoAvancado);
  const cabeca = h('div', { class: 'avancado-cabeca' },
    h('div', {},
      h('p', { class: 'sobretitulo' }, 'Configurações'),
      h('h2', { class: 'titulo-tela', id: 'avancado-titulo' }, 'Avançado'),
      h('p', {}, 'Tudo o que podes mudar depois do assistente, num só sítio.')),
    btnVoltar);
  const contexto = h('div', { id: 'avancado-contexto' });
  const tablist = h('div', { class: 'abas', role: 'tablist', 'aria-label': 'Secções de Avançado' });
  for (const aba of ABAS) {
    const btn = h('button', {
      class: 'aba', type: 'button', role: 'tab', id: `tab-${aba.id}`,
      'aria-controls': `painel-${aba.id}`, 'aria-selected': 'false', tabindex: '-1',
    }, aba.rotulo);
    btn.addEventListener('click', () => selecionarAba(aba.id));
    tablist.append(btn);
  }
  tablist.addEventListener('keydown', (ev) => {
    const teclas = ['ArrowRight', 'ArrowLeft', 'Home', 'End'];
    if (!teclas.includes(ev.key)) return;
    ev.preventDefault();
    const indiceAtual = ABAS.findIndex((a) => a.id === estado.avancado.aba);
    let proximo = indiceAtual < 0 ? 0 : indiceAtual;
    if (ev.key === 'ArrowRight') proximo = (proximo + 1) % ABAS.length;
    else if (ev.key === 'ArrowLeft') proximo = (proximo - 1 + ABAS.length) % ABAS.length;
    else if (ev.key === 'Home') proximo = 0;
    else if (ev.key === 'End') proximo = ABAS.length - 1;
    selecionarAba(ABAS[proximo].id, { focoAba: true });
  });
  const paineis = h('div', {});
  estado.avancado.paineis = {};
  for (const aba of ABAS) {
    const secao = h('section', {
      class: 'aba-painel oculto', id: `painel-${aba.id}`, role: 'tabpanel',
      'aria-labelledby': `tab-${aba.id}`, tabindex: '0',
    });
    paineis.append(secao);
    estado.avancado.paineis[aba.id] = secao;
  }
  raiz.append(h('div', { class: 'avancado' }, cabeca, contexto, tablist, paineis));
  estado.avancado.construido = true;
}

function abrirAvancado(aba = 'slots', opcoes = {}) {
  const alvo = ABAS.some((a) => a.id === aba) ? aba : 'slots';
  if (opcoes.origem !== undefined) estado.avancado.origem = opcoes.origem;
  else if (estado.tela !== 'avancado' && ['revisao', 'resultado', 'assistente'].includes(estado.tela)) estado.avancado.origem = estado.tela;
  else if (estado.tela !== 'avancado') estado.avancado.origem = null;
  if (!estado.avancado.construido) construirAvancado();
  mostrarTela('avancado');
  atualizarContextoAvancado();
  selecionarAba(alvo);
}

function atualizarContextoAvancado() {
  const alvo = $('#avancado-contexto');
  if (!alvo) return;
  limpar(alvo);
  const mensagens = [];
  if (estado.assistente && estado.assistente.primeira_abertura === true) {
    mensagens.push('Ainda estás na configuração inicial. O botão «Voltar ao início» leva-te de volta ao assistente.');
  }
  if (estado.avancado.origem === 'revisao' && estado.plano && !estado.plano.aplicado_em) {
    mensagens.push('Estás a resolver um bloqueio da revisão. Depois de guardares, volta ao início e clica «Rever resumo» para propores de novo.');
  }
  if (estado.avancado.origem === 'resultado' && estado.plano && estado.plano.aplicado_em) {
    mensagens.push('Tens um ficheiro preparado guardado. Depois de guardares, «Voltar ao início» mantém-no disponível para retomares.');
  }
  for (const texto of mensagens) {
    alvo.append(h('div', { class: 'painel-aviso info' }, h('p', {}, texto)));
  }
}

function selecionarAba(aba, opcoes = {}) {
  if (!ABAS.some((a) => a.id === aba)) aba = 'slots';
  estado.avancado.aba = aba;
  for (const def of ABAS) {
    const tab = document.getElementById(`tab-${def.id}`);
    const painel = estado.avancado.paineis[def.id];
    const ativo = def.id === aba;
    if (tab) {
      tab.setAttribute('aria-selected', ativo ? 'true' : 'false');
      tab.tabIndex = ativo ? 0 : -1;
    }
    if (painel) painel.classList.toggle('oculto', !ativo);
  }
  if (opcoes.focoAba) {
    const tab = document.getElementById(`tab-${aba}`);
    if (tab) tab.focus();
  }
  abrirPainel(aba);
}

function abrirPainel(aba) {
  const painel = estado.avancado.paineis[aba];
  if (!painel) return;
  if (aba === 'slots') {
    if (!estado.avancado.carregados.slots || estado.avancado.precisaAtualizarSlots || !painel.firstChild) carregarPainelSlots(painel);
  } else if (aba === 'calibracoes') {
    if (!estado.avancado.carregados.calibracoes || estado.avancado.precisaAtualizarCalib || !painel.firstChild) carregarPainelCalibracoes(painel);
  } else if (aba === 'regras') {
    if (!estado.avancado.carregados.regras || !painel.firstChild) carregarPainelRegras(painel);
  } else if (aba === 'ia') {
    if (!estado.avancado.carregados.ia || !painel.firstChild) carregarPainelIA(painel);
  } else if (aba === 'maquina') {
    if (!estado.avancado.carregados.maquina || !painel.firstChild) carregarPainelMaquina(painel);
  } else if (aba === 'ligacoes') {
    carregarPainelLigacoes(painel);
  } else if (aba === 'historico') {
    carregarPainelHistorico(painel);
  } else if (aba === 'dados') {
    carregarPainelDados(painel);
  }
}

/* ---------- Avançado: slots ---------- */

function idsCalibAtivas(slots, cals) {
  const set = new Set();
  for (const c of cals || []) {
    if (c && c.id && estadoCalibracaoLocal(c, slots).ativa) set.add(c.id);
  }
  return set;
}

function estadoCalibracaoLocal(cal, slots) {
  const slot = (slots || []).find((s) => Number(s.indice) === Number(cal.slot));
  const impCal = String(cal.impressora || IMPRESSORA_BASE_PADRAO);
  if (impCal !== impressoraBaseAtual()) return { ativa: false, motivo: 'impressora' };
  if (!slot) return { ativa: false, motivo: 'material' };
  const matCal = String(cal.material || '').trim().toUpperCase();
  const matSlot = String(slot.material || '').trim().toUpperCase();
  if (!matSlot || matCal !== matSlot) return { ativa: false, motivo: 'material' };
  const marcaCal = String(cal.bobina_marca || '').trim().toLowerCase();
  const corCal = String(cal.bobina_cor || '').trim().toLowerCase();
  const marcaSlot = String(slot.marca || '').trim().toLowerCase();
  const corSlot = String(slot.cor || '').trim().toLowerCase();
  if (!marcaCal || !corCal || marcaCal !== marcaSlot || corCal !== corSlot) return { ativa: false, motivo: 'bobina' };
  return { ativa: true, motivo: '' };
}

function descricaoCalibCurta(cal) {
  return `Slot ${cal.slot} · ${cal.nome || 'sem nome'} (${cal.material || '—'}, ${cal.bico_mm || '—'} mm, ${cal.impressora || IMPRESSORA_BASE_PADRAO})`;
}

function clonarSlotsParaEdicao(lista) {
  return clonarSlots(lista).map((s) => (s.material ? s : slotVazio(s.indice)));
}

async function carregarPainelSlots(painel) {
  const token = iniciarCargaAba('slots');
  mostrarCarregandoPainel(painel, 'A carregar os slots…');
  try {
    const [respSlots, respCalib] = await Promise.all([api('GET', '/api/slots'), api('GET', '/api/calibracoes')]);
    if (!cargaAbaValida('slots', token)) return;
    estado.slots = normalizarSlotsLocais(respSlots.slots);
    estado.calib = respCalib;
    estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
    estado.avancado.slotsSujo = false;
    estado.avancado.carregados.slots = true;
    estado.avancado.precisaAtualizarSlots = false;
    renderPainelSlots(painel);
  } catch (e) {
    if (!cargaAbaValida('slots', token)) return;
    mostrarErroNoPainel(painel, e, 'slots', () => carregarPainelSlots(painel));
  }
}

function renderPainelSlots(painel) {
  limpar(painel);
  if (!estado.avancado.slotsDraft) estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
  const draft = estado.avancado.slotsDraft;
  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Bobinas e slots'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'Diz o que está em cada um dos quatro slots. A marca e a cor ligam as calibrações à bobina física.'))));
  painel.append(h('p', { class: 'aba-ajuda' }, 'Escolhe «Sem bobina» para deixar um slot vazio. Se mudares a cor ou o material de uma bobina, as calibrações antigas podem ficar inativas.'));
  painel.append(h('div', { class: 'aviso-inline aviso', id: 'slots-aviso-slicer', role: 'note' },
    h('p', {}, 'Podes ler as cores dos filamentos do slicer instalado (Anycubic Slicer Next, Bambu Studio ou OrcaSlicer) com o botão «Ler cores do slicer» em Avançado > Bobinas e slots; a leitura só preenche o rascunho e só fica guardada quando clicares em «Guardar slots». Mantém essas cores atualizadas no slicer; se quiseres cores diferentes, podes introduzi-las ou editá-las manualmente aqui.')));
  painel.append(h('div', { class: 'aviso-inline aviso oculto', id: 'slots-avisos-calib', 'aria-live': 'polite' }));
  painel.append(h('div', { class: 'aviso-inline oculto', id: 'slots-mensagem', role: 'status', 'aria-live': 'polite' }));
  painel.append(h('datalist', { id: 'marcas-slots' }, MARCAS_SUGERIDAS.map((m) => h('option', { value: m }))));

  const linhas = [];
  const controles = {};
  for (let i = 1; i <= 4; i += 1) {
    const s = draft[i - 1] || slotVazio(i);
    draft[i - 1] = s;
    const matSel = h('select', { id: `slots-mat-${i}`, 'aria-label': `Material do slot ${i}` },
      h('option', { value: '', selected: !s.material }, 'Sem bobina'),
      ['PLA', 'PLA+', 'PETG'].map((m) => h('option', { value: m, selected: s.material === m }, m)));
    const nome = h('input', { type: 'text', id: `slots-nome-${i}`, maxlength: '80', placeholder: 'Ex.: azul', value: s.nome || '', 'aria-label': `Nome do slot ${i}`, autocomplete: 'off' });
    const marca = h('input', { type: 'text', id: `slots-marca-${i}`, maxlength: '80', placeholder: 'Ex.: Anycubic', value: s.marca || '', list: 'marcas-slots', 'aria-label': `Marca do slot ${i}`, autocomplete: 'off' });
    const picker = h('input', { type: 'color', id: `slots-cor-picker-${i}`, value: corPicker(s.cor), 'aria-label': `Escolher a cor do slot ${i}` });
    const hex = h('input', { type: 'text', id: `slots-cor-${i}`, maxlength: '7', placeholder: '#RRGGBB', value: hexValido(s.cor) ? s.cor : (s.cor || ''), 'aria-label': `Cor do slot ${i} em hexadecimal`, autocomplete: 'off', spellcheck: 'false' });
    const sincronizar = () => {
      const vazio = !s.material;
      nome.disabled = vazio;
      marca.disabled = vazio;
      picker.disabled = vazio;
      hex.disabled = vazio;
      nome.value = vazio ? '' : (s.nome || '');
      marca.value = vazio ? '' : (s.marca || '');
      hex.value = vazio ? '' : (s.cor || '');
      picker.value = corPicker(s.cor);
      hex.removeAttribute('aria-invalid');
    };
    matSel.addEventListener('change', () => {
      s.material = matSel.value;
      if (!s.material) { s.nome = ''; s.marca = ''; s.cor = ''; }
      sincronizar();
      marcarSlotsAlterados();
    });
    nome.addEventListener('input', () => { s.nome = nome.value; marcarSlotsAlterados(); });
    marca.addEventListener('input', () => { s.marca = marca.value; marcarSlotsAlterados(); });
    picker.addEventListener('input', () => {
      s.cor = picker.value;
      hex.value = s.cor;
      hex.removeAttribute('aria-invalid');
      marcarSlotsAlterados();
    });
    hex.addEventListener('input', () => {
      s.cor = hex.value.trim();
      if (hexValido(s.cor)) picker.value = s.cor.toLowerCase();
      hex.removeAttribute('aria-invalid');
      marcarSlotsAlterados();
    });
    sincronizar();
    controles[i] = { matSel, nome, marca, picker, hex };
    linhas.push(h('tr', {},
      h('td', {}, h('span', { class: 'slot-numero', 'aria-hidden': 'true' }, String(i))),
      h('td', {}, nome),
      h('td', {}, marca),
      h('td', {}, h('div', { class: 'cor-celula' }, picker, hex)),
      h('td', {}, matSel)));
  }
  estado.avancado.slotsControles = controles;

  painel.append(h('div', { class: 'tabela-rolagem', tabindex: '0', role: 'region', 'aria-label': 'Slots da ACE 2 Pro' },
    h('table', { class: 'tabela tabela-slots' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Slot'), h('th', {}, 'Nome'), h('th', {}, 'Marca'), h('th', {}, 'Cor'), h('th', {}, 'Material'))),
      h('tbody', {}, linhas))));

  const btnGuardar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-guardar-slots-av' }, 'Guardar slots');
  btnGuardar.addEventListener('click', guardarSlotsAvancado);
  const btnRepor = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-repor-slots-av', disabled: !estado.avancado.slotsSujo }, 'Repor alterações');
  btnRepor.addEventListener('click', reporSlotsAvancado);
  const btnSlicer = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-ler-cores-slicer' }, 'Ler cores do slicer');
  btnSlicer.addEventListener('click', lerCoresDoSlicer);
  const btnPerfis = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-perfis-bobina-slicer' }, 'Ver perfis do slicer');
  btnPerfis.addEventListener('click', consultarPerfisBobina);
  painel.append(h('div', { class: 'operacao-linha' },
    btnGuardar, btnRepor, btnSlicer, btnPerfis,
    h('span', { class: 'estado-operacao', id: 'slots-estado', role: 'status', 'aria-live': 'polite' },
      estado.avancado.slotsSujo ? 'Tens alterações por guardar.' : '')));
  painel.append(h('div', { class: 'aviso-inline oculto', id: 'slots-perfis-bobina', role: 'status', 'aria-live': 'polite' }));
  if (estado.avancado.slotsSujo) atualizarAvisoSlots();
}

async function consultarPerfisBobina() {
  const box = $('#slots-perfis-bobina');
  if (!box) return;
  limpar(box);
  const draft = estado.avancado.slotsDraft || [];
  const det = (estado.assistente && estado.assistente.deteccao) || {};
  const imp = String(det.impressora_id || IMPRESSORA_BASE_PADRAO);
  const bico = String((estado.assistente && estado.assistente.assistente && estado.assistente.assistente.bico_mm) || det.bico_habitual || '0.4');
  const marcaSlicer = String(det.marca_id || 'anycubic');
  const linhas = [];
  for (const s of draft.slice(0, 4)) {
    if (!s || !s.material) continue;
    try {
      const resp = await api('GET', `/api/slots/perfis-bobina?impressora=${encodeURIComponent(imp)}&bico=${encodeURIComponent(bico)}&marca=${encodeURIComponent(marcaSlicer)}&material=${encodeURIComponent(s.material)}&marca_bobina=${encodeURIComponent(s.marca || '')}`);
      if (resp && resp.disponivel && Array.isArray(resp.perfis) && resp.perfis.length) {
        const nomes = resp.perfis.slice(0, 8).map((p) => p.nome).join(' · ');
        const extra = resp.total > 8 ? ` (+${resp.total - 8})` : '';
        linhas.push(`Slot ${s.indice}: ${s.material}${s.marca ? ' · ' + s.marca : ''} → ${nomes}${extra}`);
      } else {
        linhas.push(`Slot ${s.indice}: ${s.material}${s.marca ? ' · ' + s.marca : ''} → sem perfil oficial correspondente neste slicer`);
      }
    } catch (e) {
      linhas.push(`Slot ${s.indice}: não consegui consultar os perfis (${limparMensagem(e && e.message) || 'erro'}).`);
    }
  }
  box.className = 'aviso-inline info';
  if (!linhas.length) {
    box.append(h('p', {}, 'Preenche primeiro o material de pelo menos uma bobina para ver os perfis oficiais do slicer.'));
    return;
  }
  box.append(h('strong', {}, 'Perfis oficiais do slicer para as tuas bobinas (só leitura)'));
  box.append(h('p', { class: 'ajuda' }, 'Mostro apenas nomes de perfis que existem no slicer instalado para o material e a marca. Não crio temperaturas nem altero o slicer; confirma o perfil e a temperatura no próprio slicer.'));
  for (const l of linhas) box.append(h('p', {}, l));
}

async function lerCoresDoSlicer() {
  if (estado.avancado.slotsLendoSlicer) return;
  const btn = $('#btn-ler-cores-slicer');
  if (btn) { btn.disabled = true; btn.textContent = 'A ler do slicer…'; btn.setAttribute('aria-busy', 'true'); }
  estado.avancado.slotsLendoSlicer = true;
  try {
    const det = (estado.assistente && estado.assistente.deteccao) || {};
    const imp = String(det.impressora_id || IMPRESSORA_BASE_PADRAO);
    const bico = String((estado.assistente && estado.assistente.assistente && estado.assistente.assistente.bico_mm) || det.bico_habitual || '0.4');
    const marca = String(det.marca_id || 'anycubic');
    const resp = await api('GET', `/api/slots/do-slicer?impressora=${encodeURIComponent(imp)}&bico=${encodeURIComponent(bico)}&marca=${encodeURIComponent(marca)}`);
    if (!resp || !resp.disponivel) {
      mostrarMensagemSlots('aviso', 'Não encontrei cores no slicer', limparMensagem(resp && resp.motivo) || 'Confirma que abriste o projeto no slicer da marca.');
      return;
    }
    const draft = estado.avancado.slotsDraft || [];
    let mudou = false;
    for (const s of (resp.slots || [])) {
      const i = Number(s.indice) - 1;
      if (i < 0 || i >= 4) continue;
      const atual = draft[i] || slotVazio(i + 1);
      if (hexValido(s.cor) && String(atual.cor || '').toLowerCase() !== String(s.cor).toLowerCase()) {
        atual.cor = String(s.cor).toLowerCase();
        mudou = true;
      }
      if (!atual.material && ['PLA', 'PLA+', 'PETG'].includes(String(s.material || '').toUpperCase())) {
        atual.material = String(s.material).toUpperCase();
        mudou = true;
      }
      draft[i] = atual;
    }
    estado.avancado.slotsDraft = draft;
    const painel = estado.avancado.paineis.slots;
    if (painel) renderPainelSlots(painel);
    if (mudou) marcarSlotsAlterados();
    const maquina = resp.maquina ? ` (${resp.maquina})` : '';
    const quando = resp.atualizado_em ? ` · ${fmtDataHora(resp.atualizado_em)}` : '';
    mostrarMensagemSlots('ok', 'Cores lidas do slicer',
      `Confirma e guarda os slots para as usar${maquina}${quando}. Nada foi alterado no slicer.`);
    toast('Cores lidas do slicer. Revê e guarda os slots.');
  } catch (e) {
    if (e && e.codigo === 'sem-servidor') {
      mostrarErro(e, { contexto: 'slots', tentar: lerCoresDoSlicer });
    } else {
      mostrarMensagemSlots('erro', 'Não consegui ler as cores do slicer', limparMensagem(e && e.message) || 'Tenta outra vez.');
    }
  } finally {
    estado.avancado.slotsLendoSlicer = false;
    const b = $('#btn-ler-cores-slicer');
    if (b) { b.disabled = false; b.textContent = 'Ler cores do slicer'; b.removeAttribute('aria-busy'); }
  }
}

function marcarSlotsAlterados() {
  estado.avancado.slotsSujo = true;
  const estadoEl = $('#slots-estado');
  if (estadoEl) { estadoEl.className = 'estado-operacao'; estadoEl.textContent = 'Tens alterações por guardar.'; }
  const btnRepor = $('#btn-repor-slots-av');
  if (btnRepor) btnRepor.disabled = false;
  const msg = $('#slots-mensagem');
  if (msg) { limpar(msg); msg.className = 'aviso-inline oculto'; }
  atualizarAvisoSlots();
}

function atualizarAvisoSlots() {
  const aviso = $('#slots-avisos-calib');
  if (!aviso) return;
  limpar(aviso);
  aviso.className = 'aviso-inline aviso oculto';
  if (!estado.avancado.slotsSujo) return;
  const cals = (estado.calib && estado.calib.calibracoes) || [];
  if (!cals.length) return;
  const draft = estado.avancado.slotsDraft || [];
  const antes = idsCalibAtivas(estado.slots, cals);
  const depois = idsCalibAtivas(draft, cals);
  const perdem = cals.filter((c) => antes.has(c.id) && !depois.has(c.id));
  if (!perdem.length) return;
  aviso.className = 'aviso-inline aviso';
  aviso.append(h('strong', {}, 'Se guardares, há calibrações que ficam inativas'));
  aviso.append(h('p', {}, `Estas calibrações deixam de estar ligadas à bobina atual: ${perdem.map(descricaoCalibCurta).join(' · ')}. Podes confirmar a bobina em Calibrações depois de guardar.`));
}

function mostrarMensagemSlots(tipo, titulo, texto, opcoes = {}) {
  const box = $('#slots-mensagem');
  if (!box) return;
  limpar(box);
  box.className = `aviso-inline ${tipo}`;
  if (titulo) box.append(h('strong', {}, titulo));
  if (texto) box.append(h('p', {}, texto));
  if (opcoes.acao) {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, opcoes.acao.rotulo);
    btn.addEventListener('click', opcoes.acao.executar);
    box.append(h('div', { class: 'acoes' }, btn));
  }
}

async function guardarSlotsAvancado() {
  if (estado.avancado.slotsSalvando) return;
  const draft = estado.avancado.slotsDraft || [];
  const invalidos = [];
  for (let i = 1; i <= 4; i += 1) {
    const s = draft[i - 1];
    if (s && s.material && !hexValido(s.cor)) invalidos.push(i);
  }
  if (invalidos.length) {
    const controles = estado.avancado.slotsControles || {};
    for (const i of invalidos) {
      const c = controles[i];
      if (c) c.hex.setAttribute('aria-invalid', 'true');
    }
    mostrarMensagemSlots('erro', 'Falta a cor de uma bobina', `O slot ${invalidos.join(', ')} tem material, mas a cor não está em hexadecimal (#RRGGBB). Escolhe uma cor ou escreve, por exemplo, #2855d8.`);
    const primeiro = controles[invalidos[0]] && controles[invalidos[0]].hex;
    if (primeiro) { try { primeiro.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  const payload = draft.map((s, idx) => {
    const i = idx + 1;
    const material = String(s.material || '').trim().toUpperCase();
    if (!material) return slotVazio(i);
    return {
      indice: i,
      nome: String(s.nome || '').trim(),
      marca: String(s.marca || '').trim(),
      cor: String(s.cor || '').trim().toLowerCase(),
      material,
    };
  });
  const cals = (estado.calib && estado.calib.calibracoes) || [];
  const antes = idsCalibAtivas(estado.slots, cals);
  const painel = estado.avancado.paineis.slots;
  const retratoDraft = JSON.stringify(estado.avancado.slotsDraft || []);
  estado.avancado.slotsSalvando = true;
  const btn = $('#btn-guardar-slots-av');
  const btnRepor = $('#btn-repor-slots-av');
  if (btn) { btn.disabled = true; btn.textContent = 'A guardar…'; btn.setAttribute('aria-busy', 'true'); }
  if (btnRepor) btnRepor.disabled = true;
  bloquearEdicao(painel, true);
  try {
    const resp = await api('POST', '/api/slots', { slots: payload });
    bloquearEdicao(painel, false);
    if (JSON.stringify(estado.avancado.slotsDraft || []) !== retratoDraft) {
      estado.slots = normalizarSlotsLocais(resp.slots);
      estado.avancado.slotsSalvando = false;
      estado.avancado.slotsSujo = true;
      estado.avancado.precisaAtualizarCalib = true;
      estado.avancado.carregados.calibracoes = false;
      if (btn) { btn.disabled = false; btn.textContent = 'Guardar slots'; btn.removeAttribute('aria-busy'); }
      if (btnRepor) btnRepor.disabled = false;
      mostrarMensagemSlots('aviso', 'Os slots mudaram durante a gravação',
        'O servidor guardou os valores enviados, mas as alterações feitas entretanto ficaram por guardar neste ecrã. Volta a guardar para as confirmar.');
      return;
    }
    estado.slots = normalizarSlotsLocais(resp.slots);
    const depois = idsCalibAtivas(estado.slots, cals);
    const perdem = cals.filter((c) => antes.has(c.id) && !depois.has(c.id));
    estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
    estado.avancado.slotsSujo = false;
    estado.avancado.slotsSalvando = false;
    estado.avancado.precisaAtualizarCalib = true;
    estado.avancado.carregados.calibracoes = false;
    renderPainelSlots(painel);
    if (estado.tela === 'inicio') renderLateralSlots();
    if (perdem.length) {
      mostrarMensagemSlots('aviso', 'Slots guardados, mas há calibrações inativas',
        `${plural(perdem.length, 'calibração deixou', 'calibrações deixaram')} de estar ligada à bobina atual: ${perdem.map(descricaoCalibCurta).join(' · ')}. Podes confirmar a bobina atual em Calibrações.`,
        { acao: { rotulo: 'Ver Calibrações', executar: () => selecionarAba('calibracoes') } });
      toast('Slots guardados. Há calibrações que ficaram inativas.', 'ok', 6500);
    } else {
      mostrarMensagemSlots('ok', '', 'Slots guardados.');
      toast('Slots guardados.');
    }
  } catch (e) {
    estado.avancado.slotsSalvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar slots'; btn.removeAttribute('aria-busy'); }
    if (btnRepor) btnRepor.disabled = !estado.avancado.slotsSujo;
    bloquearEdicao(painel, false);
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'slots', tentar: guardarSlotsAvancado });
    } else {
      mostrarMensagemSlots('erro', 'Não consegui guardar os slots', limparMensagem(e && e.message) || 'Confirma os dados e tenta outra vez.');
    }
  }
}

async function reporSlotsAvancado() {
  if (!estado.avancado.slotsSujo) return;
  const ok = await pedirConfirmacao({
    titulo: 'Descartar as alterações nos slots?',
    paragrafos: ['As alterações que ainda não guardaste vão desaparecer. Os slots guardados ficam iguais.'],
    confirmar: 'Descartar', cancelar: 'Continuar a editar', perigo: true, icone: 'aviso',
  });
  if (!ok) return;
  estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
  estado.avancado.slotsSujo = false;
  renderPainelSlots(estado.avancado.paineis.slots);
}

/* ---------- Avançado: calibrações ---------- */

async function carregarPainelCalibracoes(painel) {
  const token = iniciarCargaAba('calibracoes');
  mostrarCarregandoPainel(painel, 'A carregar as calibrações…');
  try {
    const [respSlots, respCalib] = await Promise.all([api('GET', '/api/slots'), api('GET', '/api/calibracoes')]);
    if (!cargaAbaValida('calibracoes', token)) return;
    estado.slots = normalizarSlotsLocais(respSlots.slots);
    estado.calib = respCalib;
    estado.avancado.carregados.calibracoes = true;
    estado.avancado.precisaAtualizarCalib = false;
    renderPainelCalibracoes(painel);
  } catch (e) {
    if (!cargaAbaValida('calibracoes', token)) return;
    mostrarErroNoPainel(painel, e, 'calibracoes', () => carregarPainelCalibracoes(painel));
  }
}

function motivoInatividadeCalib(cal, slots) {
  const estadoLocal = estadoCalibracaoLocal(cal, slots);
  if (estadoLocal.ativa) return null;
  if (estadoLocal.motivo === 'impressora') {
    return `Esta calibração foi guardada para ${cal.impressora || IMPRESSORA_BASE_PADRAO}, mas a impressora selecionada é ${rotuloImpressoraAtual()}. Escolhe essa impressora em Avançado > Máquina ou cria uma calibração nova para a impressora atual.`;
  }
  const slot = slotDoIndice(cal.slot, slots);
  if (estadoLocal.motivo === 'material') {
    return `O slot ${cal.slot} já não tem o material ${cal.material} (ou está vazio). Esta calibração não se aplica.`;
  }
  const slotSemBobina = !String(slot.marca || '').trim() || !String(slot.cor || '').trim();
  const texto = `A calibração está ligada a ${cal.bobina_marca || 'sem marca'} ${cal.bobina_cor || 'sem cor'}, mas o slot ${cal.slot} está com ${slot.marca || 'sem marca'} ${slot.cor || 'sem cor'}.`;
  return slotSemBobina
    ? `${texto} Preenche a marca e a cor do slot em Slots para poderes confirmar a bobina atual.`
    : `${texto} Confirma a mudança de bobina para a voltares a usar.`;
}

function preencherSelectSlotsCalib(slotAtual = 1) {
  const sel = $('#cal-slot');
  if (!sel) return;
  limpar(sel);
  for (let i = 1; i <= 4; i += 1) {
    const s = slotDoIndice(i, estado.slots);
    sel.append(h('option', { value: String(i), selected: Number(slotAtual) === i }, `Slot ${i}${s.nome ? ' · ' + s.nome : ''}`));
  }
  sel.value = String(slotAtual || 1);
}

function preencherBobinaCalibComSlot(indice) {
  const s = slotDoIndice(indice, estado.slots);
  const set = (id, valor) => { const el = document.getElementById(id); if (el) el.value = valor || ''; };
  set('cal-marca', s.marca);
  set('cal-cor', s.cor);
  const picker = $('#cal-cor-picker');
  if (picker) picker.value = corPicker(s.cor);
  if (materialValido(s.material)) {
    const mat = $('#cal-material');
    if (mat) mat.value = String(s.material).toUpperCase();
  }
  const nome = $('#cal-nome');
  if (nome && !nome.value) nome.value = s.nome ? `${s.material || ''} ${s.nome}`.trim() : '';
}

function origemCalibracaoAtual() {
  const el = $('#cal-origem');
  return el && el.value === 'referencia_oficial' ? 'referencia_oficial' : 'medicao';
}

function definirCamposChaveCalibracao(bloqueados) {
  for (const id of ['cal-slot', 'cal-material', 'cal-bico']) {
    const el = document.getElementById(id);
    if (el) el.disabled = Boolean(bloqueados);
  }
}

function definirOrigemCalibracao(origem, perfil) {
  let referencia = origem === 'referencia_oficial';
  let perfilRef = perfil;
  if (referencia && perfil) {
    const matAtual = String(($('#cal-material') && $('#cal-material').value) || '').trim().toUpperCase();
    const bicoAtual = String(($('#cal-bico') && $('#cal-bico').value) || '').replace(',', '.').trim();
    const matPerfil = String(perfil.material || '').trim().toUpperCase();
    const bicoPerfil = String(perfil.bico_mm || '').replace(',', '.').trim();
    if ((matPerfil && matPerfil !== matAtual) || (bicoPerfil && bicoPerfil !== bicoAtual)) {
      referencia = false;
      perfilRef = null;
      const estadoRef = $('#cal-referencia-estado');
      if (estadoRef) {
        estadoRef.classList.remove('oculto');
        estadoRef.textContent = 'O material ou o bico não corresponde ao perfil oficial indicado; a referência oficial foi descartada. Usa «Usar perfil oficial como referência» novamente.';
      }
    }
  }
  const campoOrigem = $('#cal-origem');
  if (campoOrigem) campoOrigem.value = referencia ? 'referencia_oficial' : 'medicao';
  const campoPerfil = $('#cal-perfil-oficial');
  if (campoPerfil) campoPerfil.value = referencia && perfilRef ? JSON.stringify(perfilRef) : '';
  const formRef = $('#calib-form');
  if (formRef && formRef.dataset) {
    formRef.dataset.refMaterial = referencia ? String(($('#cal-material') && $('#cal-material').value) || '') : '';
    formRef.dataset.refBico = referencia ? String(($('#cal-bico') && $('#cal-bico').value) || '') : '';
  }
  const rotulo = $('#cal-origem-rotulo');
  if (rotulo) {
    rotulo.textContent = referencia
      ? 'Origem: referência do perfil oficial (não é uma medição)'
      : 'Origem: medição da bobina';
  }
  const textoAceite = $('#cal-aceite-texto');
  if (textoAceite) {
    textoAceite.textContent = referencia
      ? 'Confirmo que estes valores são uma referência do perfil oficial (não uma medição desta bobina) e aceito usá-los nas propostas.'
      : 'Confirmo que estes valores foram medidos nesta bobina e aceito usá-los nas propostas.';
  }
  const aviso = $('#cal-referencia-aviso');
  if (aviso) aviso.classList.toggle('oculto', !referencia);
  const checkAceite = $('#cal-aceite');
  if (checkAceite) checkAceite.checked = false;
}

function limparFormCalibracao(manterSlot = true) {
  const form = $('#calib-form');
  if (!form) return;
  const selecionado = manterSlot ? Number($('#cal-slot') && $('#cal-slot').value) || 1 : 1;
  $('#cal-id').value = '';
  definirCamposChaveCalibracao(false);
  preencherSelectSlotsCalib(selecionado);
  $('#cal-material').value = 'PLA';
  $('#cal-bico').value = '0.4';
  for (const id of ['cal-nome', 'cal-marca', 'cal-cor', 'cal-temp', 'cal-temp1', 'cal-flow', 'cal-flowmax', 'cal-pa', 'cal-fonte']) {
    const el = document.getElementById(id);
    if (el) el.value = '';
  }
  definirOrigemCalibracao('medicao', null);
  const estadoRef = $('#cal-referencia-estado');
  if (estadoRef) { estadoRef.textContent = ''; estadoRef.classList.add('oculto'); }
  const picker = $('#cal-cor-picker');
  if (picker) picker.value = '#ffffff';
  $('#cal-data').value = hojeISO();
  $('#cal-aceite').checked = false;
  $('#cal-confirmar').checked = false;
  const titulo = $('#calib-form-titulo');
  if (titulo) titulo.textContent = 'Nova calibração';
  preencherBobinaCalibComSlot(selecionado);
  const status = $('#calib-estado');
  if (status) { status.className = 'estado-operacao'; status.textContent = ''; }
}

function carregarCalibracaoNoFormulario(cal, confirmarBobina) {
  const form = $('#calib-form');
  if (!form) return;
  $('#cal-id').value = cal.id || '';
  preencherSelectSlotsCalib(cal.slot);
  $('#cal-slot').value = String(cal.slot);
  $('#cal-material').value = cal.material || 'PLA';
  $('#cal-bico').value = cal.bico_mm || '0.4';
  definirCamposChaveCalibracao(true);
  $('#cal-nome').value = cal.nome || '';
  if (confirmarBobina) {
    const s = slotDoIndice(cal.slot, estado.slots);
    $('#cal-marca').value = s.marca || '';
    $('#cal-cor').value = s.cor || '';
    const picker = $('#cal-cor-picker');
    if (picker) picker.value = corPicker(s.cor);
    $('#cal-confirmar').checked = true;
    const titulo = $('#calib-form-titulo');
    if (titulo) titulo.textContent = 'Confirmar mudança de bobina';
  } else {
    $('#cal-marca').value = cal.bobina_marca || '';
    $('#cal-cor').value = cal.bobina_cor || '';
    const picker = $('#cal-cor-picker');
    if (picker) picker.value = corPicker(cal.bobina_cor);
    $('#cal-confirmar').checked = false;
    const titulo = $('#calib-form-titulo');
    if (titulo) titulo.textContent = 'Editar calibração';
  }
  $('#cal-temp').value = cal.temperatura_c !== undefined && cal.temperatura_c !== null ? cal.temperatura_c : '';
  $('#cal-temp1').value = cal.temperatura_primeira_camada_c !== undefined && cal.temperatura_primeira_camada_c !== null ? cal.temperatura_primeira_camada_c : '';
  $('#cal-flow').value = cal.flow_ratio !== undefined && cal.flow_ratio !== null ? cal.flow_ratio : '';
  $('#cal-flowmax').value = cal.fluxo_maximo_mm3_s !== undefined && cal.fluxo_maximo_mm3_s !== null ? cal.fluxo_maximo_mm3_s : '';
  $('#cal-pa').value = cal.pressure_advance !== undefined && cal.pressure_advance !== null ? cal.pressure_advance : '';
  $('#cal-fonte').value = cal.fonte || '';
  $('#cal-data').value = cal.data || hojeISO();
  $('#cal-aceite').checked = true;
  definirOrigemCalibracao(cal.origem || 'medicao', cal.perfil_oficial || null);
  $('#cal-aceite').checked = true;
  const status = $('#calib-estado');
  if (status) {
    status.className = 'estado-operacao';
    status.textContent = confirmarBobina
      ? 'Confirma a mudança de bobina e guarda para substituir a calibração antiga.'
      : 'A editar a calibração existente.';
  }
  try { form.scrollIntoView({ block: 'center', behavior: 'smooth' }); } catch (e) { /* opcional */ }
  setTimeout(() => {
    try {
      const alvo = confirmarBobina ? $('#cal-confirmar') : ($('#cal-id').value ? $('#cal-nome') : $('#cal-slot'));
      const focavel = alvo && !alvo.disabled ? alvo : $('#calib-form-titulo');
      if (focavel) focavel.focus({ preventScroll: true });
    } catch (e) { /* opcional */ }
  }, 60);
}

/* Ajuda contextual das calibrações: informativa, nunca altera valores nem o payload. */
const AJUDA_CALIBRACAO = {
  temp: 'Temperatura normal do bico durante a impressão. Obtém-na da embalagem/ficha do filamento, do perfil oficial do slicer ou de uma torre de temperatura. Se não tiveres a certeza, não a guardes como valor medido.',
  temp1: 'Temperatura do bico na primeira camada; por vezes usa-se alguns graus acima da restante impressão para melhorar a adesão à mesa. Sem indicação específica, usa o mesmo valor da temperatura do bico ou o valor do perfil oficial.',
  flow: 'Multiplicador de extrusão: 1,000 = quantidade nominal de filamento. Valores abaixo de 1 depositam menos material; acima de 1 depositam mais. Obtém-se com um teste de fluxo no slicer. Não é o fluxo máximo.',
  flowmax: 'Fluxo volumétrico máximo (mm³/s) que o bico e o hotend conseguem extrudir de forma fiável. Vem da ficha do filamento ou de um teste de fluxo máximo; sobe gradualmente e confirma a extrusão.',
  pa: 'Compensação da pressão atrasada no hotend, para cantos e mudanças de velocidade. Usa o valor do teste de Pressure Advance/Linear Advance no slicer/firmware; o método e as unidades dependem do slicer e da impressora.',
  fonte: 'Registo obrigatório de como obtiveste estes valores (ex.: torre de temperatura, teste de fluxo, ficha do filamento ou perfil oficial). Ajuda a distinguir uma medição tua de uma referência.',
  nome: 'Nome curto para reconheceres esta calibração na lista (ex.: PETG azul 0.25 medido). Não altera os valores nem o que é aplicado.',
  guia: 'Não sabes que valor colocar? Passa o rato ou toca no ? ao lado de cada campo.',
  aviso: 'A aplicação não mede valores nem altera o slicer. Usa valores do filamento, do perfil oficial ou de testes de calibração.',
};

const ajudasCalibracao = new Set();

function fecharAjudasCalibracao(excetoCampo, devolverFoco = false) {
  let fechou = false;
  for (const ajuda of Array.from(ajudasCalibracao)) {
    if (!document.contains(ajuda.campo)) {
      ajudasCalibracao.delete(ajuda);
      continue;
    }
    if (excetoCampo && ajuda.campo === excetoCampo) continue;
    if (!ajuda.caixa.hidden) fechou = true;
    ajuda.esconder(devolverFoco);
  }
  return fechou;
}

document.addEventListener('click', (ev) => {
  for (const ajuda of Array.from(ajudasCalibracao)) {
    if (!document.contains(ajuda.campo)) {
      ajudasCalibracao.delete(ajuda);
      continue;
    }
    if (!ajuda.caixa.hidden && !ajuda.campo.contains(ev.target)) ajuda.esconder(false);
  }
}, true);

function anexarAjudaCalibracao(campo, id, rotuloVisivel, rotuloAria, texto) {
  const ajudaId = `${id}-ajuda`;
  const botaoId = `${id}-ajuda-btn`;
  const botao = h('button', {
    type: 'button', class: 'calib-ajuda-btn', id: botaoId,
    'aria-label': `Explicar ${rotuloAria}`,
    'aria-expanded': 'false',
    'aria-controls': ajudaId,
    'aria-describedby': ajudaId,
  }, '?');
  const caixa = h('div', {
    class: 'calib-ajuda', id: ajudaId, role: 'tooltip', tabindex: '0', hidden: true,
  }, texto);
  const rotulo = h('div', { class: 'calib-campo-rotulo' }, h('label', { for: id }, rotuloVisivel), botao);
  campo.append(rotulo, caixa);

  const estadoAjuda = { fixado: false, aberto: false, suprimirFoco: false };
  const mostrar = () => {
    if (estadoAjuda.aberto) return;
    estadoAjuda.aberto = true;
    caixa.hidden = false;
    botao.setAttribute('aria-expanded', 'true');
  };
  const esconder = (devolverFoco = false) => {
    estadoAjuda.fixado = false;
    if (estadoAjuda.aberto) {
      estadoAjuda.aberto = false;
      caixa.hidden = true;
      botao.setAttribute('aria-expanded', 'false');
    }
    if (devolverFoco) {
      const ativo = document.activeElement;
      if (ativo === caixa || ativo === document.body || ativo === null) {
        estadoAjuda.suprimirFoco = true;
        try { botao.focus(); } catch (e) { /* opcional */ }
        estadoAjuda.suprimirFoco = false;
      }
    }
  };

  botao.addEventListener('pointerenter', (ev) => {
    if (ev.pointerType === 'mouse' && !estadoAjuda.fixado) mostrar();
  });
  botao.addEventListener('focus', () => { if (!estadoAjuda.fixado && !estadoAjuda.suprimirFoco) mostrar(); });
  caixa.addEventListener('focus', () => { if (!estadoAjuda.fixado) mostrar(); });
  botao.addEventListener('click', (ev) => {
    ev.preventDefault();
    ev.stopPropagation();
    if (estadoAjuda.fixado) esconder();
    else {
      estadoAjuda.fixado = true;
      mostrar();
    }
  });
  campo.addEventListener('pointerleave', (ev) => {
    if (ev.pointerType === 'mouse' && !estadoAjuda.fixado && !campo.contains(document.activeElement)) esconder();
  });
  campo.addEventListener('focusout', (ev) => {
    if (!estadoAjuda.fixado && !(ev.relatedTarget && campo.contains(ev.relatedTarget))) esconder();
  });
  campo.addEventListener('keydown', (ev) => {
    if (ev.key === 'Escape' && estadoAjuda.aberto) {
      ev.preventDefault();
      ev.stopPropagation();
      esconder(true);
    }
  });

  ajudasCalibracao.add({ campo, caixa, esconder });
  return { rotulo, botao, caixa };
}

function campoNumericoCalibracao(id, rotuloVisivel, rotuloAria, min, max, step, textoAjuda) {
  const campo = h('div', { class: 'campo calib-campo-com-ajuda' });
  anexarAjudaCalibracao(campo, id, rotuloVisivel, rotuloAria, textoAjuda);
  campo.append(h('input', {
    type: 'number', id, step, min, max, required: true, inputmode: 'decimal',
    'aria-describedby': `${id}-ajuda`,
  }));
  return campo;
}

function renderPainelCalibracoes(painel) {
  limpar(painel);
  const cals = (estado.calib && estado.calib.calibracoes) || [];
  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Calibrações por bobina'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'Uma calibração aceite liga-se a um slot, material, bico, marca e cor. Prevalece sobre o perfil oficial e sobre a IA.'))));
  painel.append(h('p', { class: 'aba-ajuda' }, 'Só uma calibração aceite e ligada à bobina atual desbloqueia PLA+ 0.25 e PETG 0.25. Se a bobina mudar, confirma a mudança antes de a usares.'));
  painel.append(h('p', { class: 'aba-ajuda' }, `As calibrações são guardadas para a impressora selecionada (${rotuloImpressoraAtual()}). Uma calibração de outra impressora fica inativa e não é aplicada.`));
  painel.append(h('p', { class: 'aba-ajuda' }, 'Podes preencher os campos com os valores do perfil oficial do slicer como referência (botão «Usar perfil oficial como referência»). Esses valores ficam marcados como referência oficial e não como medição desta bobina; revê-os e confirma a aceitação.'));

  const inativas = cals.filter((c) => !estadoCalibracaoLocal(c, estado.slots).ativa);
  if (inativas.length) {
    const bloco = h('div', { class: 'aviso-inline aviso', role: 'status' },
      h('strong', {}, plural(inativas.length, 'calibração inativa', 'calibrações inativas')));
    for (const c of inativas) {
      bloco.append(h('p', {}, `${descricaoCalibCurta(c)} — ${motivoInatividadeCalib(c, estado.slots)}`));
    }
    painel.append(bloco);
  }

  painel.append(h('div', { class: 'aviso-inline oculto', id: 'calib-estado', role: 'status', 'aria-live': 'polite' }));

  const lista = h('div', { class: 'lista-calib' });
  if (!cals.length) {
    lista.append(h('p', { class: 'estado-vazio' }, 'Ainda não há calibrações guardadas. PLA+ 0.25 e PETG 0.25 ficam bloqueados sem uma calibração aceite ligada à bobina.'));
  } else {
    for (const c of cals) {
      const info = estadoCalibracaoLocal(c, estado.slots);
      const card = h('article', { class: `cartao-calib${info.ativa ? '' : ' alerta'}` });
      const referencia = c.origem === 'referencia_oficial';
      const titulo = h('div', { class: 'calib-titulo' },
        h('strong', {}, c.nome ? h('span', { 'data-i18n-ignore': '' }, c.nome) : 'Calibração'),
        badge(`Slot ${c.slot} · ${c.material} · ${c.bico_mm} mm`, 'info'),
        badge(referencia ? 'Referência oficial' : 'Medição', referencia ? 'info' : 'ok'),
        badge(info.ativa ? 'Ativa' : 'Inativa', info.ativa ? 'ok' : 'aviso'));
      const acoes = h('div', { class: 'calib-acoes' });
      if (!info.ativa && info.motivo === 'bobina') {
        const btnConfirmar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Confirmar bobina atual');
        btnConfirmar.addEventListener('click', () => carregarCalibracaoNoFormulario(c, true));
        acoes.append(btnConfirmar);
      }
      const btnEditar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Editar');
      btnEditar.addEventListener('click', () => carregarCalibracaoNoFormulario(c, false));
      const btnRemover = h('button', { class: 'btn btn-perigo btn-pequeno', type: 'button' }, 'Remover');
      btnRemover.addEventListener('click', () => removerCalibracao(c));
      acoes.append(btnEditar, btnRemover);
      card.append(h('div', { class: 'calib-cabeca' }, titulo, acoes));
      card.append(h('p', { class: 'calib-detalhe' }, h('strong', {}, 'Impressora: '), c.impressora || IMPRESSORA_BASE_PADRAO));
      card.append(h('p', { class: 'calib-detalhe' },
        h('strong', {}, 'Bobina: '),
        h('span', { 'data-i18n-ignore': '' }, `${c.bobina_marca || 'sem marca'} · ${c.bobina_cor || 'sem cor'}${c.bobina_nome ? ' · ' + c.bobina_nome : ''} · `),
        `T ${fmtNum(c.temperatura_c, 1)}/${fmtNum(c.temperatura_primeira_camada_c, 1)} °C · flow ${fmtNum(c.flow_ratio, 3)} · fluxo máx. ${fmtNum(c.fluxo_maximo_mm3_s, 1)} mm³/s · PA ${fmtNum(c.pressure_advance, 3)}`));
      card.append(h('p', { class: 'calib-detalhe' }, h('strong', {}, 'Fonte: '),
        h('span', { 'data-i18n-ignore': '' }, `${c.fonte || '—'} · data ${c.data || '—'}`)));
      if (!info.ativa) card.append(h('p', { class: 'calib-detalhe' }, h('strong', {}, 'Porque não está a ser usada: '), motivoInatividadeCalib(c, estado.slots)));
      lista.append(card);
    }
  }
  painel.append(lista);

  painel.append(h('div', { class: 'calib-ajuda-guia', id: 'calib-ajuda-guia' },
    h('p', {}, AJUDA_CALIBRACAO.guia),
    h('p', {}, AJUDA_CALIBRACAO.aviso)));

  const form = h('form', { id: 'calib-form', class: 'calib-form', autocomplete: 'off' });
  form.append(h('input', { type: 'hidden', id: 'cal-id' }));
  form.append(h('input', { type: 'hidden', id: 'cal-origem', value: 'medicao' }));
  form.append(h('input', { type: 'hidden', id: 'cal-perfil-oficial', value: '' }));
  form.append(h('h4', { id: 'calib-form-titulo', tabindex: '-1' }, 'Nova calibração'));
  form.append(h('div', { class: 'calib-referencia' },
    h('div', { class: 'calib-referencia-acoes' },
      h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-usar-perfil-oficial' },
        'Usar perfil oficial como referência')),
    h('p', { class: 'ajuda' },
      'Preenche os campos com os valores do perfil oficial do slicer para o material, bico e impressora escolhidos. Fica marcada como referência oficial, não como medição desta bobina; revê os valores e confirma a aceitação para guardar.'),
    h('p', { class: 'calib-origem', id: 'cal-origem-rotulo' }, 'Origem: medição da bobina'),
    h('p', { class: 'calib-referencia-estado oculto', id: 'cal-referencia-estado', role: 'status', 'aria-live': 'polite' }),
    h('p', { class: 'calib-referencia-aviso oculto', id: 'cal-referencia-aviso' },
      'Referência oficial carregada. Não são valores medidos nesta bobina; revê-os e confirma a aceitação.')));
  const g1 = h('div', { class: 'form-grelha tres' });
  const selectSlot = h('select', { id: 'cal-slot', required: true });
  selectSlot.append(h('option', { value: '1' }, 'Slot 1'));
  g1.append(h('div', { class: 'campo' }, h('label', { for: 'cal-slot' }, 'Slot'), selectSlot));
  g1.append(h('div', { class: 'campo' }, h('label', { for: 'cal-material' }, 'Material'),
    h('select', { id: 'cal-material', required: true },
      ['PLA', 'PLA+', 'PETG'].map((m) => h('option', { value: m, selected: m === 'PLA' }, m)))));
  g1.append(h('div', { class: 'campo' }, h('label', { for: 'cal-bico' }, 'Bico'),
    h('select', { id: 'cal-bico', required: true },
      [['0.25', '0.25 mm'], ['0.4', '0.4 mm'], ['0.6', '0.6 mm']].map(([v, r]) => h('option', { value: v, selected: v === '0.4' }, r)))));
  form.append(g1);

  const g2 = h('div', { class: 'form-grelha tres', style: { marginTop: '14px' } });
  const campoNome = h('div', { class: 'campo campo-span2 calib-campo-com-ajuda' });
  anexarAjudaCalibracao(campoNome, 'cal-nome', 'Nome da calibração', 'Nome da calibração', AJUDA_CALIBRACAO.nome);
  campoNome.append(h('input', {
    type: 'text', id: 'cal-nome', maxlength: '80', placeholder: 'Ex.: PETG azul 0.25 medido',
    autocomplete: 'off', 'aria-describedby': 'cal-nome-ajuda',
  }));
  g2.append(campoNome);
  g2.append(h('div', { class: 'campo' }, h('label', { for: 'cal-data' }, 'Data da medição'), h('input', { type: 'date', id: 'cal-data', required: true })));
  form.append(g2);

  const g3 = h('div', { class: 'form-grelha tres', style: { marginTop: '14px' } });
  g3.append(h('div', { class: 'campo' }, h('label', { for: 'cal-marca' }, 'Marca da bobina'), h('input', { type: 'text', id: 'cal-marca', maxlength: '80', placeholder: 'Ex.: Anycubic', required: true, autocomplete: 'off' })));
  g3.append(h('div', { class: 'campo' }, h('label', { for: 'cal-cor' }, 'Cor da bobina'),
    h('div', { class: 'linha-cor' },
      h('input', { type: 'color', id: 'cal-cor-picker', value: '#ffffff', 'aria-label': 'Escolher a cor da bobina' }),
      h('div', { class: 'cor-hex' }, h('input', { type: 'text', id: 'cal-cor', maxlength: '32', placeholder: '#2855d8', required: true, autocomplete: 'off', spellcheck: 'false' })))));
  form.append(g3);

  const g4 = h('div', { class: 'form-grelha tres', style: { marginTop: '14px' } });
  g4.append(campoNumericoCalibracao('cal-temp', 'Temperatura do bico (°C)', 'Temperatura do bico', '150', '350', '1', AJUDA_CALIBRACAO.temp));
  g4.append(campoNumericoCalibracao('cal-temp1', 'Temperatura da 1.ª camada (°C)', 'Temperatura da 1.ª camada', '150', '350', '1', AJUDA_CALIBRACAO.temp1));
  g4.append(campoNumericoCalibracao('cal-flow', 'Flow ratio', 'Flow ratio', '0.3', '2', '0.001', AJUDA_CALIBRACAO.flow));
  g4.append(campoNumericoCalibracao('cal-flowmax', 'Fluxo máximo (mm³/s)', 'Fluxo máximo', '0.1', '100', '0.1', AJUDA_CALIBRACAO.flowmax));
  g4.append(campoNumericoCalibracao('cal-pa', 'Pressure advance', 'Pressure advance', '0', '2', '0.001', AJUDA_CALIBRACAO.pa));
  form.append(g4);

  const g5 = h('div', { class: 'form-grelha', style: { marginTop: '14px' } });
  const campoFonte = h('div', { class: 'campo calib-campo-com-ajuda' });
  anexarAjudaCalibracao(campoFonte, 'cal-fonte', 'Fonte / como foi medido', 'Fonte / como foi medido', AJUDA_CALIBRACAO.fonte);
  campoFonte.append(h('input', {
    type: 'text', id: 'cal-fonte', maxlength: '400',
    placeholder: 'Ex.: torre de temperatura + teste de fluxo no slicer',
    required: true, autocomplete: 'off', 'aria-describedby': 'cal-fonte-ajuda',
  }));
  g5.append(campoFonte);
  form.append(g5);

  const checkAceite = h('input', { type: 'checkbox', id: 'cal-aceite' });
  form.append(h('label', { class: 'check destaque', for: 'cal-aceite' }, checkAceite,
    h('span', { id: 'cal-aceite-texto' }, 'Confirmo que estes valores foram medidos nesta bobina e aceito usá-los nas propostas.')));
  const checkConfirmar = h('input', { type: 'checkbox', id: 'cal-confirmar' });
  form.append(h('label', { class: 'check aviso-bobina', for: 'cal-confirmar' }, checkConfirmar,
    h('span', {}, 'A bobina mudou: confirmo que quero substituir a calibração antiga pela bobina atual (marca e cor acima).')));

  const btnSalvar = h('button', { class: 'btn btn-primario', type: 'submit', id: 'btn-guardar-calib' }, 'Guardar calibração aceite');
  const btnLimpar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-limpar-calib' }, 'Limpar formulário');
  btnLimpar.addEventListener('click', () => { limparFormCalibracao(true); });
  const btnPerfilOficial = form.querySelector('#btn-usar-perfil-oficial');
  if (btnPerfilOficial) {
    btnPerfilOficial.addEventListener('click', async () => {
      if (btnPerfilOficial.disabled) return;
      const material = ($('#cal-material') && $('#cal-material').value) || '';
      const bico = ($('#cal-bico') && $('#cal-bico').value) || '';
      const impressora = impressoraBaseAtual();
      const estadoReferencia = $('#cal-referencia-estado');
      btnPerfilOficial.disabled = true;
      btnPerfilOficial.setAttribute('aria-busy', 'true');
      if (estadoReferencia) {
        estadoReferencia.classList.remove('oculto');
        estadoReferencia.textContent = 'A ler o perfil oficial do slicer…';
      }
      try {
        const resp = await api('GET', `/api/calibracoes/perfil-oficial?material=${encodeURIComponent(material)}&bico_mm=${encodeURIComponent(bico)}&impressora=${encodeURIComponent(impressora)}`);
        const perfil = resp && resp.perfil;
        if (!perfil || !perfil.valores) throw new Error('A resposta não trouxe valores do perfil oficial.');
        const ids = {
          temperatura_c: 'cal-temp',
          temperatura_primeira_camada_c: 'cal-temp1',
          flow_ratio: 'cal-flow',
          fluxo_maximo_mm3_s: 'cal-flowmax',
          pressure_advance: 'cal-pa',
        };
        for (const [campo, id] of Object.entries(ids)) {
          const el = document.getElementById(id);
          if (!el || perfil.valores[campo] === undefined || perfil.valores[campo] === null) continue;
          el.value = String(perfil.valores[campo]);
          el.dispatchEvent(new Event('input', { bubbles: true }));
        }
        const idioma = window.Preparar3MFIdioma;
        const traduzir = (texto) => (idioma && typeof idioma.traduzir === 'function' ? idioma.traduzir(texto) : texto);
        const fonte = $('#cal-fonte');
        if (fonte) {
          fonte.value = `${traduzir('Perfil oficial')}: ${perfil.nome_perfil || perfil.perfil || ''} — ${traduzir('referência, não medição')}`;
          fonte.dispatchEvent(new Event('input', { bubbles: true }));
        }
        definirOrigemCalibracao('referencia_oficial', {
          nome: perfil.nome_perfil || perfil.perfil || '',
          slicer: perfil.slicer || '',
          marca: perfil.marca || '',
          material: perfil.material || material,
          bico_mm: perfil.bico_mm || bico,
          impressora: perfil.impressora || impressora,
          fonte_perfis: perfil.fonte_perfis || '',
        });
        if (estadoReferencia) estadoReferencia.textContent = 'Valores de referência do perfil oficial carregados.';
      } catch (e) {
        if (estadoReferencia) {
          estadoReferencia.textContent = limparMensagem(e && e.message)
            || 'Não consegui ler o perfil oficial do slicer para este material/bico/impressora.';
        }
        if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) mostrarErro(e, { contexto: 'calibracoes' });
      } finally {
        btnPerfilOficial.disabled = false;
        btnPerfilOficial.removeAttribute('aria-busy');
      }
    });
  }
  form.append(h('div', { class: 'operacao-linha' }, btnSalvar, btnLimpar));
  form.addEventListener('submit', salvarCalibracaoPainel);
  const invalidarReferenciaPorMudanca = () => {
    if (origemCalibracaoAtual() !== 'referencia_oficial') return;
    const formRef = $('#calib-form');
    const refMat = formRef && formRef.dataset ? formRef.dataset.refMaterial : undefined;
    const refBico = formRef && formRef.dataset ? formRef.dataset.refBico : undefined;
    const materialAtual = String(($('#cal-material') && $('#cal-material').value) || '').trim().toUpperCase();
    const bicoAtual = String(($('#cal-bico') && $('#cal-bico').value) || '').replace(',', '.').trim();
    // Um evento "change" com o mesmo valor (por exemplo, ao preencher o
    // formulário de referência) não é uma mudança de material/bico.
    if (refMat !== undefined && refBico !== undefined
        && String(refMat).trim().toUpperCase() === materialAtual
        && String(refBico).replace(',', '.').trim() === bicoAtual) return;
    definirOrigemCalibracao('medicao', null);
    const estadoRef = $('#cal-referencia-estado');
    if (estadoRef) {
      estadoRef.classList.remove('oculto');
      estadoRef.textContent = 'O material ou o bico mudou: a referência oficial anterior foi descartada. Usa «Usar perfil oficial como referência» novamente para o novo perfil.';
    }
  };
  for (const campo of [form.querySelector('#cal-material'), form.querySelector('#cal-bico')]) {
    if (campo) campo.addEventListener('change', invalidarReferenciaPorMudanca);
  }
  selectSlot.addEventListener('change', () => {
    if (!$('#cal-id').value) {
      const nome = $('#cal-nome');
      if (nome) nome.value = '';
      const materialAntes = $('#cal-material') ? $('#cal-material').value : '';
      preencherBobinaCalibComSlot(Number(selectSlot.value) || 1);
      if ($('#cal-material') && $('#cal-material').value !== materialAntes) invalidarReferenciaPorMudanca();
    }
  });
  const picker = form.querySelector('#cal-cor-picker');
  const corTexto = form.querySelector('#cal-cor');
  if (picker && corTexto) {
    picker.addEventListener('input', () => { corTexto.value = picker.value; });
    corTexto.addEventListener('input', () => {
      if (hexValido(corTexto.value.trim())) picker.value = corTexto.value.trim().toLowerCase();
    });
  }
  painel.append(form);
  limparFormCalibracao(true);
}

function mostrarEstadoInline(box, tipo, titulo, texto) {
  if (!box) return;
  limpar(box);
  box.className = `aviso-inline${tipo ? ' ' + tipo : ''}`;
  if (titulo) box.append(h('strong', {}, titulo));
  if (texto) box.append(h('p', {}, texto));
  try { box.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); } catch (e) { /* opcional */ }
}

function mostrarEstadoCalib(tipo, titulo, texto) { mostrarEstadoInline($('#calib-estado'), tipo, titulo, texto); }

async function salvarCalibracaoPainel(ev) {
  if (ev) ev.preventDefault();
  if (estado.avancado.calibSalvando) return;
  const form = $('#calib-form');
  if (!form) return;
  const origem = origemCalibracaoAtual();
  let perfilOficial = null;
  if (origem === 'referencia_oficial') {
    try {
      perfilOficial = JSON.parse(($('#cal-perfil-oficial') && $('#cal-perfil-oficial').value) || 'null');
    } catch (e) { perfilOficial = null; }
  }
  const checkAceite = $('#cal-aceite');
  if (!checkAceite || !checkAceite.checked) {
    const aviso = origem === 'referencia_oficial'
      ? 'Marca a confirmação de referência oficial: estes valores não são uma medição desta bobina. Sem isso, a referência não é guardada.'
      : 'Marca a confirmação de que estes valores foram medidos nesta bobina. Sem isso, a calibração não é guardada.';
    mostrarEstadoCalib('erro', 'Falta a aceitação explícita', aviso);
    if (checkAceite) { try { checkAceite.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  const camposProveniencia = ['nome', 'material', 'bico_mm', 'impressora', 'marca', 'slicer', 'fonte_perfis'];
  if (origem === 'referencia_oficial' && (!perfilOficial || camposProveniencia.some((campo) => !String(perfilOficial[campo] || '').trim()))) {
    mostrarEstadoCalib('erro', 'Falta o perfil oficial de referência',
      'Usa o botão «Usar perfil oficial como referência» novamente para carregar os metadados do perfil oficial.');
    return;
  }
  if (!form.reportValidity()) return;
  const numero = (id) => Number(document.getElementById(id).value);
  const valores = {
    temperatura_c: numero('cal-temp'),
    temperatura_primeira_camada_c: numero('cal-temp1'),
    flow_ratio: numero('cal-flow'),
    fluxo_maximo_mm3_s: numero('cal-flowmax'),
    pressure_advance: numero('cal-pa'),
  };
  for (const [campo, valor] of Object.entries(valores)) {
    if (!Number.isFinite(valor)) {
      mostrarEstadoCalib('erro', 'Falta um valor numérico', 'Preenche todos os campos numéricos da calibração antes de guardar.');
      return;
    }
  }
  const payload = {
    slot: Number($('#cal-slot').value),
    material: $('#cal-material').value,
    bico_mm: $('#cal-bico').value,
    nome: $('#cal-nome').value.trim(),
    bobina_marca: $('#cal-marca').value.trim(),
    bobina_cor: $('#cal-cor').value.trim(),
    ...valores,
    fonte: $('#cal-fonte').value.trim(),
    data: $('#cal-data').value,
    aceite: true,
    confirmar_mudanca_bobina: Boolean($('#cal-confirmar') && $('#cal-confirmar').checked),
  };
  payload.origem = origem;
  if (origem === 'referencia_oficial') payload.perfil_oficial = perfilOficial;
  const id = $('#cal-id').value;
  if (id) payload.id = id;
  else payload.impressora = impressoraBaseAtual();
  const retratoCalib = retratoCampos(form);
  estado.avancado.calibSalvando = true;
  const btn = $('#btn-guardar-calib');
  if (btn) { btn.disabled = true; btn.textContent = 'A guardar…'; btn.setAttribute('aria-busy', 'true'); }
  bloquearEdicao(form, true);
  let resposta;
  try {
    resposta = await api('POST', '/api/calibracoes', payload);
  } catch (e) {
    estado.avancado.calibSalvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar calibração aceite'; btn.removeAttribute('aria-busy'); }
    bloquearEdicao(form, false);
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'calibracoes', tentar: () => salvarCalibracaoPainel() });
    } else if (e && e.codigo === 'confirmar-mudanca-bobina') {
      mostrarEstadoCalib('erro', 'A bobina mudou', limparMensagem(e.message) || 'Marca a confirmação de mudança de bobina e guarda outra vez.');
      const check = $('#cal-confirmar');
      if (check) { try { check.focus(); } catch (err) { /* opcional */ } }
    } else {
      mostrarEstadoCalib('erro', 'Não consegui guardar a calibração', limparMensagem(e && e.message) || 'Confirma os dados e tenta outra vez.');
    }
    return;
  }
  estado.avancado.calibSalvando = false;
  bloquearEdicao(form, false);
  if (retratoCampos(form) !== retratoCalib) {
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar calibração aceite'; btn.removeAttribute('aria-busy'); }
    mostrarEstadoCalib('aviso', 'A calibração mudou durante a gravação',
      'Os valores enviados foram guardados, mas as alterações feitas entretanto não foram confirmadas. Guarda outra vez.');
    return;
  }
  try {
    const respCalib = await api('GET', '/api/calibracoes');
    estado.calib = respCalib;
  } catch (e) { /* a lista atualiza na próxima abertura */ }
  const salva = resposta && resposta.calibracao;
  estado.avancado.carregados.calibracoes = true;
  estado.avancado.precisaAtualizarCalib = false;
  const painel = estado.avancado.paineis.calibracoes;
  renderPainelCalibracoes(painel);
  let ativa = false;
  if (salva) {
    const cals = (estado.calib && estado.calib.calibracoes) || [];
    const atual = cals.find((c) => c.id === salva.id) || salva;
    ativa = estadoCalibracaoLocal(atual, estado.slots).ativa;
  }
  if (salva && !ativa) {
    const cals = (estado.calib && estado.calib.calibracoes) || [];
    const atual = cals.find((c) => c.id === salva.id) || salva;
    mostrarEstadoCalib('aviso', 'Calibração guardada, mas inativa', motivoInatividadeCalib(atual, estado.slots) || 'A bobina indicada não coincide com o slot atual.');
    toast('Calibração guardada, mas ainda não está ativa.', 'ok', 6000);
  } else {
    if (origem === 'referencia_oficial') {
      mostrarEstadoCalib('ok', '', 'Referência oficial aceite guardada e ligada à bobina.');
      toast('Referência oficial guardada. Prevalece sobre as regras e a IA.');
    } else {
      mostrarEstadoCalib('ok', '', 'Calibração aceite guardada e ligada à bobina.');
      toast('Calibração guardada. A calibração aceite prevalece sobre as regras e a IA.');
    }
  }
}

async function removerCalibracao(cal) {
  const ok = await pedirConfirmacao({
    titulo: 'Remover esta calibração?',
    paragrafos: [`A calibração «${cal.nome || descricaoCalibCurta(cal)}» deixa de estar disponível para as próximas propostas. Os slots e os ficheiros já preparados não são alterados.`],
    confirmar: 'Remover', cancelar: 'Manter', perigo: true, icone: 'aviso',
  });
  if (!ok) return;
  ocupado(true, 'A remover a calibração…');
  try {
    await api('POST', '/api/calibracoes/remover', { id: cal.id });
    try {
      const resp = await api('GET', '/api/calibracoes');
      estado.calib = resp;
    } catch (e) { /* a lista atualiza na próxima abertura */ }
    estado.avancado.carregados.calibracoes = true;
    estado.avancado.precisaAtualizarCalib = false;
    renderPainelCalibracoes(estado.avancado.paineis.calibracoes);
    mostrarEstadoCalib('ok', '', 'Calibração removida.');
    toast('Calibração removida.');
  } catch (e) {
    mostrarErro(e, { contexto: 'calibracoes' });
  } finally {
    ocupado(false);
  }
}

/* ---------- Avançado: regras ---------- */

async function carregarPainelRegras(painel) {
  const token = iniciarCargaAba('regras');
  mostrarCarregandoPainel(painel, 'A carregar as regras…');
  try {
    const resp = await api('GET', '/api/regras');
    if (!cargaAbaValida('regras', token)) return;
    estado.regras = resp;
    estado.avancado.regrasSujo = false;
    estado.avancado.carregados.regras = true;
    renderPainelRegras(painel);
  } catch (e) {
    if (!cargaAbaValida('regras', token)) return;
    mostrarErroNoPainel(painel, e, 'regras', () => carregarPainelRegras(painel));
  }
}

function renderPainelRegras(painel) {
  limpar(painel);
  const texto = (estado.regras && typeof estado.regras.texto === 'string') ? estado.regras.texto : '';
  const area = h('textarea', { id: 'regras-texto', class: 'textarea-regras', spellcheck: 'false', rows: '18', 'aria-describedby': 'regras-ajuda' }, texto);
  area.value = texto;
  area.addEventListener('input', () => {
    estado.avancado.regrasSujo = true;
    const st = $('#regras-estado');
    if (st) { st.className = 'estado-operacao'; st.textContent = 'Tens alterações por guardar.'; }
    const btn = $('#btn-repor-regras');
    if (btn) btn.disabled = false;
  });
  const btnGuardar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-guardar-regras' }, 'Guardar regras');
  btnGuardar.addEventListener('click', guardarRegrasAvancado);
  const btnRepor = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-repor-regras', disabled: !estado.avancado.regrasSujo }, 'Repor');
  btnRepor.addEventListener('click', () => {
    area.value = (estado.regras && estado.regras.texto) || '';
    estado.avancado.regrasSujo = false;
    btnRepor.disabled = true;
    const st = $('#regras-estado');
    if (st) { st.className = 'estado-operacao'; st.textContent = 'Texto reposto ao último guardado.'; }
  });
  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Regras'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'As regras locais ajustam sugestões, limites e objetivos. Os perfis oficiais e as calibrações aceites continuam a ter prioridade.'))));
  painel.append(h('p', { class: 'aba-ajuda', id: 'regras-ajuda' }, 'Texto YAML. Se as regras tiverem um erro, nada é guardado e o ficheiro anterior fica igual. Alterações aqui só entram nas próximas propostas.'));
  painel.append(h('div', { class: 'aviso-inline oculto', id: 'regras-estado', role: 'status', 'aria-live': 'polite' }));
  painel.append(area);
  painel.append(h('div', { class: 'operacao-linha' }, btnGuardar, btnRepor));
  if (estado.avancado.regrasSujo) {
    const st = $('#regras-estado');
    if (st) { st.className = 'aviso-inline aviso'; st.append(h('p', {}, 'Tens alterações por guardar.')); }
  }
}

async function guardarRegrasAvancado() {
  if (estado.avancado.regrasSalvando) return;
  const area = $('#regras-texto');
  if (!area) return;
  const texto = area.value;
  const box = $('#regras-estado');
  if (box) { limpar(box); box.className = 'aviso-inline oculto'; }
  estado.avancado.regrasSalvando = true;
  const btn = $('#btn-guardar-regras');
  const btnRepor = $('#btn-repor-regras');
  if (btn) { btn.disabled = true; btn.textContent = 'A validar…'; btn.setAttribute('aria-busy', 'true'); }
  if (btnRepor) btnRepor.disabled = true;
  bloquearEdicao(area, true);
  try {
    const resp = await api('POST', '/api/regras', { texto });
    bloquearEdicao(area, false);
    if (area.value !== texto) {
      estado.regras = resp;
      estado.avancado.regrasSalvando = false;
      if (btn) { btn.disabled = false; btn.textContent = 'Guardar regras'; btn.removeAttribute('aria-busy'); }
      if (btnRepor) btnRepor.disabled = !estado.avancado.regrasSujo;
      mostrarEstadoRegras('aviso', 'O texto mudou durante a gravação', 'O texto enviado foi validado, mas as alterações feitas entretanto não foram guardadas. Guarda outra vez.');
      return;
    }
    estado.regras = resp;
    estado.avancado.regrasSujo = false;
    estado.avancado.regrasSalvando = false;
    estado.avancado.carregados.regras = true;
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar regras'; btn.removeAttribute('aria-busy'); }
    if (btnRepor) btnRepor.disabled = true;
    mostrarEstadoRegras('ok', '', 'Regras validadas e guardadas.');
    toast('Regras guardadas. As próximas propostas usam estas regras.');
  } catch (e) {
    estado.avancado.regrasSalvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar regras'; btn.removeAttribute('aria-busy'); }
    if (btnRepor) btnRepor.disabled = !estado.avancado.regrasSujo;
    bloquearEdicao(area, false);
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'regras', tentar: guardarRegrasAvancado });
    } else {
      mostrarEstadoRegras('erro', 'As regras não foram guardadas', limparMensagem(e && e.message) || 'Há um erro no texto. Corrige e tenta outra vez.');
    }
  }
}

function mostrarEstadoRegras(tipo, titulo, texto) { mostrarEstadoInline($('#regras-estado'), tipo, titulo, texto); }

/* ---------- Avançado: IA ---------- */

async function carregarPainelIA(painel) {
  const token = iniciarCargaAba('ia');
  mostrarCarregandoPainel(painel, 'A carregar a configuração de IA…');
  try {
    const resp = await api('GET', '/api/ia/config');
    if (!cargaAbaValida('ia', token)) return;
    estado.ia = resp.config || {};
    estado.avancado.iaSujo = false;
    estado.avancado.iaTeste = null;
    estado.avancado.carregados.ia = true;
    renderPainelIA(painel);
  } catch (e) {
    if (!cargaAbaValida('ia', token)) return;
    mostrarErroNoPainel(painel, e, 'ia', () => carregarPainelIA(painel));
  }
}

function definirStatusIA(tipo, texto) {
  const box = $('#ia-status');
  if (!box) return;
  box.className = `estado-teste${tipo ? ' ' + tipo : ''}`;
  box.textContent = texto || '';
}

function atualizarControlosIA() {
  const testando = Boolean(estado.avancado.iaTestando);
  const salvando = Boolean(estado.avancado.iaSalvando);
  const btnTestar = $('#btn-ia-testar');
  const btnGuardar = $('#btn-ia-guardar');
  const btnApagar = $('#btn-ia-apagar');
  if (btnTestar) {
    btnTestar.disabled = testando || salvando;
    btnTestar.textContent = testando ? 'A testar…' : 'Testar';
  }
  if (btnGuardar) {
    btnGuardar.disabled = testando || salvando;
    btnGuardar.textContent = salvando ? 'A guardar…' : 'Guardar';
  }
  if (btnApagar) btnApagar.disabled = testando || salvando || !(estado.ia && estado.ia.chave_guardada);
  if (!salvando) {
    if (testando) {
      definirStatusIA('trabalho', 'A testar a ligação à IA…');
    } else {
      const teste = estado.avancado.iaTeste;
      if (teste && typeof teste === 'object') {
        definirStatusIA(teste.ok ? 'ok' : 'erro', teste.mensagem || (teste.ok ? 'Ligação à IA pronta.' : 'Não consegui confirmar a ligação à IA.'));
      } else if (!testando) {
        definirStatusIA('', 'Ligação ainda não testada.');
      }
    }
  }
}

function renderPainelIA(painel) {
  const foco = capturarFoco(painel);
  limpar(painel);
  const cfg = estado.ia || {};
  const provs = provedoresIA();
  let prov = PROVEDORES_ORDEM.includes(String(cfg.provider || '')) ? String(cfg.provider) : 'openai';
  const modeloInicial = String(cfg.model || modeloPadraoProvedor(prov) || '');
  const baseInicial = cfg.provider === 'local' && cfg.base_url ? String(cfg.base_url) : baseLocalPadrao();

  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'IA por API ou LLM local (opcional)'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'A IA recebe só o resumo da análise, nunca o ficheiro. Se a IA não estiver pronta ou a chamada falhar, o plano segue só com as regras e as calibrações.'))));
  painel.append(h('p', { class: 'aba-ajuda' }, 'A chave fica protegida neste computador e nunca é mostrada de volta, nem em planos ou relatórios. Na nuvem são usados apenas os fornecedores suportados (OpenAI, Anthropic, Google Gemini, DeepSeek e OpenRouter) nos respetivos endpoints oficiais. A opção LLM local aceita apenas endereços locais ou da rede privada e não precisa de chave.'));

  const boaChave = h('div', { class: 'campo' },
    h('label', {}, 'Chave guardada'),
    h('div', { class: 'ligacao-caixa' },
      cfg.chave_guardada
        ? [badge('Guardada', 'ok'), ' ', document.createTextNode(`${cfg.protecao_chave || 'proteção local'}`)]
        : 'Não há chave guardada. A IA não é usada nas propostas.'));

  const selectProv = h('select', { id: 'ia-provider' },
    PROVEDORES_ORDEM.map((id) => h('option', { value: id, selected: prov === id }, (provs[id] && provs[id].rotulo) || (PROVEDORES_FALLBACK[id] && PROVEDORES_FALLBACK[id].rotulo) || id)));
  const campoModelo = h('input', { type: 'text', id: 'ia-model', maxlength: '200', value: modeloInicial, autocomplete: 'off', spellcheck: 'false' });
  const campoBase = h('input', { type: 'text', id: 'ia-base-url', maxlength: '500', value: baseInicial, autocomplete: 'off', spellcheck: 'false', placeholder: baseLocalPadrao() });
  const campoChave = h('input', {
    type: 'password', id: 'ia-key', maxlength: '500', autocomplete: 'new-password', spellcheck: 'false',
    placeholder: cfg.chave_guardada ? 'Chave guardada — deixa vazio para manter' : 'Cola a chave da API',
  });
  const checkAtiva = h('input', { type: 'checkbox', id: 'ia-enabled', checked: cfg.enabled !== false });
  const textoCheck = h('span', {}, 'Usar IA nas propostas quando houver uma chave guardada');
  const btnTestar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-ia-testar' }, 'Testar');
  const btnGuardar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-ia-guardar' }, 'Guardar');
  const btnApagar = h('button', { class: 'btn btn-perigo', type: 'button', id: 'btn-ia-apagar' }, 'Apagar chave');
  btnTestar.addEventListener('click', testarIAAvancado);
  btnGuardar.addEventListener('click', guardarIAAvancado);
  btnApagar.addEventListener('click', apagarChaveIA);

  const ajudaModeloNuvem = h('p', { class: 'ajuda' }, 'OpenRouter: usa o id do modelo no formato fornecedor/modelo (por exemplo, openai/gpt-4o-mini).');
  const ajudaModeloLocal = h('p', { class: 'ajuda' }, 'Modelo instalado no servidor local (ex.: qwen2.5:7b, llama3.1:8b).');
  const campoChaveUI = h('div', { class: 'campo campo-span2' }, h('label', { for: 'ia-key' }, 'Chave da API'), campoChave,
    h('p', { class: 'ajuda' }, 'Deixa vazio para manter a chave já guardada. A chave nunca é mostrada de volta.'));
  const campoBaseUI = h('div', { class: 'campo campo-span2' }, h('label', { for: 'ia-base-url' }, 'URL do servidor local'), campoBase,
    h('p', { class: 'ajuda' }, 'Endereço compatível com OpenAI. Exemplos: Ollama http://127.0.0.1:11434/v1 · LM Studio http://127.0.0.1:1234/v1 · llama.cpp http://127.0.0.1:8080/v1. Só são aceites endereços locais ou da rede privada.'));

  function aplicarEstadoLocal() {
    const local = provedorLocal(prov);
    campoChaveUI.classList.toggle('oculto', local);
    boaChave.classList.toggle('oculto', local);
    campoBaseUI.classList.toggle('oculto', !local);
    ajudaModeloNuvem.classList.toggle('oculto', local);
    ajudaModeloLocal.classList.toggle('oculto', !local);
    btnApagar.classList.toggle('oculto', local);
    textoCheck.textContent = local ? 'Usar IA nas propostas quando o LLM local estiver disponível' : 'Usar IA nas propostas quando houver uma chave guardada';
    campoModelo.setAttribute('placeholder', local ? 'Ex.: qwen2.5:7b, llama3.1:8b' : '');
  }

  function marcarSujo() {
    estado.avancado.iaSujo = true;
    estado.avancado.iaTeste = null;
    atualizarControlosIA();
  }
  selectProv.addEventListener('change', () => {
    prov = selectProv.value;
    campoModelo.value = modeloPadraoProvedor(prov) || '';
    aplicarEstadoLocal();
    marcarSujo();
  });
  campoModelo.addEventListener('input', marcarSujo);
  campoBase.addEventListener('input', marcarSujo);
  campoChave.addEventListener('input', marcarSujo);
  checkAtiva.addEventListener('change', () => { estado.avancado.iaSujo = true; });

  const form = h('div', { class: 'form-grelha dois' },
    h('div', { class: 'campo' }, h('label', { for: 'ia-provider' }, 'Fornecedor'), selectProv),
    h('div', { class: 'campo' }, h('label', { for: 'ia-model' }, 'Modelo'), campoModelo, ajudaModeloNuvem, ajudaModeloLocal),
    campoBaseUI,
    campoChaveUI,
    boaChave,
    h('div', { class: 'campo' },
      h('label', {}, 'Estado'),
      h('label', { class: 'check', for: 'ia-enabled', style: { margin: '4px 0 0' } }, checkAtiva,
        textoCheck)));

  aplicarEstadoLocal();
  painel.append(form);
  painel.append(h('div', { class: 'estado-teste', id: 'ia-status', 'aria-live': 'polite' }, 'Ligação ainda não testada.'));
  painel.append(h('div', { class: 'operacao-linha' }, btnTestar, btnGuardar, btnApagar));
  painel.append(h('p', { class: 'observacao' }, 'Testar não grava a chave. Nos fornecedores na nuvem usa o endpoint oficial; no LLM local usa o endereço indicado (local ou rede privada). Guardar é que coloca a chave no cofre local, se existir. A IA nunca recebe o ficheiro, apenas medidas, regras e calibrações resumidas.'));
  atualizarControlosIA();
  if (foco) restaurarFoco(foco, '#ia-provider');
}

async function testarIAAvancado() {
  if (estado.avancado.iaTestando || estado.avancado.iaSalvando) return;
  const prov = $('#ia-provider') ? $('#ia-provider').value : '';
  const modelo = $('#ia-model') ? $('#ia-model').value.trim() : '';
  const baseUrl = $('#ia-base-url') ? $('#ia-base-url').value.trim() : '';
  const chave = $('#ia-key') ? $('#ia-key').value : '';
  const local = provedorLocal(prov);
  if (!PROVEDORES_ORDEM.includes(prov)) {
    definirStatusIA('erro', 'Fornecedor de IA inválido.');
    return;
  }
  if (!modelo) {
    definirStatusIA('erro', 'Falta o modelo de IA. Escreve o nome do modelo do fornecedor.');
    const campo = $('#ia-model');
    if (campo) { try { campo.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  if (local && !baseUrl) {
    definirStatusIA('erro', 'Indica a URL do servidor local.');
    const campo = $('#ia-base-url');
    if (campo) { try { campo.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  if (!local && !chave.trim() && !(estado.ia && estado.ia.chave_guardada)) {
    definirStatusIA('erro', 'Falta a chave da API. Cola a chave e tenta outra vez.');
    const campo = $('#ia-key');
    if (campo) { try { campo.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  estado.avancado.iaTestando = true;
  estado.avancado.iaTeste = null;
  atualizarControlosIA();
  const payload = { provider: prov, model: modelo };
  if (local) payload.base_url = baseUrl;
  else if (chave.trim()) payload.api_key = chave;
  try {
    const resp = await api('POST', '/api/ia/testar', payload);
    const r = (resp && resp.resultado) || {};
    estado.avancado.iaTeste = {
      ok: r.ok === true,
      mensagem: limparMensagem(r.mensagem || (r.ok === true ? 'Ligação à IA pronta.' : 'Não consegui confirmar a ligação à IA.')),
      provider: prov, model: modelo, base_url: baseUrl,
    };
  } catch (e) {
    estado.avancado.iaTestando = false;
    atualizarControlosIA();
    definirStatusIA('erro', 'Não consegui testar a ligação à IA.');
    mostrarErro(e, { contexto: 'ia', tentar: testarIAAvancado });
    return;
  }
  estado.avancado.iaTestando = false;
  atualizarControlosIA();
}

async function guardarIAAvancado() {
  if (estado.avancado.iaTestando || estado.avancado.iaSalvando) return;
  const focoAntes = capturarFoco(estado.avancado.paineis.ia);
  const prov = $('#ia-provider') ? $('#ia-provider').value : '';
  const modelo = $('#ia-model') ? $('#ia-model').value.trim() : '';
  const baseUrl = $('#ia-base-url') ? $('#ia-base-url').value.trim() : '';
  const chave = $('#ia-key') ? $('#ia-key').value : '';
  const ativa = Boolean($('#ia-enabled') && $('#ia-enabled').checked);
  const local = provedorLocal(prov);
  if (!PROVEDORES_ORDEM.includes(prov)) {
    definirStatusIA('erro', 'Fornecedor de IA inválido.');
    return;
  }
  if (!modelo) {
    definirStatusIA('erro', 'Falta o modelo de IA. Escreve o nome do modelo do fornecedor.');
    const campo = $('#ia-model');
    if (campo) { try { campo.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  if (local && !baseUrl) {
    definirStatusIA('erro', 'Indica a URL do servidor local.');
    const campo = $('#ia-base-url');
    if (campo) { try { campo.focus(); } catch (e) { /* opcional */ } }
    return;
  }
  estado.avancado.iaSalvando = true;
  estado.avancado.iaTeste = null;
  atualizarControlosIA();
  const painelIA = estado.avancado.paineis.ia;
  const retratoIA = retratoCampos(painelIA);
  bloquearEdicao(painelIA, true);
  const payload = { provider: prov, model: modelo, enabled: ativa };
  if (local) payload.base_url = baseUrl;
  else if (chave.trim()) payload.api_key = chave;
  let resposta;
  try {
    resposta = await api('POST', '/api/ia/config', payload);
  } catch (e) {
    estado.avancado.iaSalvando = false;
    bloquearEdicao(painelIA, false);
    atualizarControlosIA();
    if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#ia-provider');
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'ia', tentar: guardarIAAvancado });
    } else {
      definirStatusIA('erro', limparMensagem(e && e.message) || 'Não consegui guardar a configuração de IA.');
    }
    return;
  }
  estado.avancado.iaSalvando = false;
  bloquearEdicao(painelIA, false);
  if (retratoCampos(painelIA) !== retratoIA) {
    estado.ia = (resposta && resposta.config) || estado.ia || {};
    atualizarControlosIA();
    definirStatusIA('aviso', 'A configuração mudou durante a gravação; as alterações novas não foram guardadas. Guarda outra vez.');
    if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#ia-provider');
    return;
  }
  estado.avancado.iaSujo = false;
  estado.ia = (resposta && resposta.config) || estado.ia || {};
  const painel = estado.avancado.paineis.ia;
  renderPainelIA(painel);
  restaurarFoco(focoAntes, '#ia-provider');
  const cfg = estado.ia;
  if (local) {
    definirStatusIA('ok', 'Configuração guardada. O LLM local é usado nas propostas quando estiver disponível.');
    toast('Configuração de IA guardada. O LLM local fica ativo.');
  } else if (chave.trim()) {
    definirStatusIA('ok', 'Configuração e chave guardadas. A chave não é mostrada de volta.');
    toast('Configuração de IA guardada. A chave fica protegida neste computador.');
  } else if (ativa && !cfg.chave_guardada) {
    definirStatusIA('aviso', 'Configuração guardada, mas falta uma chave. A IA só será usada quando houver uma chave guardada.');
    toast('Configuração guardada. Falta a chave para a IA ser usada.');
  } else if (!ativa) {
    definirStatusIA('ok', 'Configuração guardada. A IA fica desligada; as propostas usam as regras e as calibrações.');
    toast('Configuração de IA guardada. A IA fica desligada.');
  } else {
    definirStatusIA('ok', 'Configuração guardada.');
    toast('Configuração de IA guardada.');
  }
  estado.avancado.iaTeste = null;
}

async function apagarChaveIA() {
  if (estado.avancado.iaTestando || estado.avancado.iaSalvando) return;
  if (!(estado.ia && estado.ia.chave_guardada)) return;
  const ok = await pedirConfirmacao({
    titulo: 'Apagar a chave de IA guardada?',
    paragrafos: ['A chave é removida do cofre local deste computador. Sem chave, a IA não é usada nas propostas e o plano segue só com as regras e as calibrações.'],
    confirmar: 'Apagar chave', cancelar: 'Manter chave', perigo: true, icone: 'aviso',
  });
  if (!ok) return;
  const focoAntes = capturarFoco(estado.avancado.paineis.ia);
  estado.avancado.iaSalvando = true;
  atualizarControlosIA();
  try {
    const resp = await api('POST', '/api/ia/config', { apagar_chave: true });
    estado.ia = (resp && resp.config) || estado.ia || {};
    estado.avancado.iaSalvando = false;
    estado.avancado.iaSujo = false;
    estado.avancado.iaTeste = null;
    renderPainelIA(estado.avancado.paineis.ia);
    restaurarFoco(focoAntes, '#ia-provider');
    definirStatusIA('aviso', 'Chave de IA apagada. A IA fica inativa até adicionares uma chave nova.');
    toast('Chave de IA apagada do cofre local.');
  } catch (e) {
    estado.avancado.iaSalvando = false;
    atualizarControlosIA();
    if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#ia-provider');
    mostrarErro(e, { contexto: 'ia', tentar: apagarChaveIA });
  }
}

/* ---------- Avançado: máquina ---------- */

async function carregarPainelMaquina(painel) {
  const token = iniciarCargaAba('maquina');
  mostrarCarregandoPainel(painel, 'A detetar o Slicer e a máquina…');
  try {
    const resp = await api('GET', '/api/assistente');
    if (!cargaAbaValida('maquina', token)) return;
    estado.assistente = resp;
    estado.avancado.maquinaSujo = false;
    estado.avancado.carregados.maquina = true;
    renderPainelMaquina(painel);
  } catch (e) {
    if (!cargaAbaValida('maquina', token)) return;
    mostrarErroNoPainel(painel, e, 'maquina', () => carregarPainelMaquina(painel));
  }
}

function renderPainelMaquina(painel) {
  const foco = capturarFoco(painel);
  limpar(painel);
  const dados = estado.assistente || {};
  const det = dados.deteccao || {};
  const cfg = dados.assistente || {};
  const marcas = marcasDeteccao(det);
  const slicersLista = agruparSlicersDeteccao(det);
  const impressoras = impressorasDeteccao(det);
  let marcaId = String(cfg.marca_id || det.marca_id || 'anycubic');
  if (!marcas.some((m) => m.marca_id === marcaId)) marcaId = det.marca_id || 'anycubic';
  let impressoraId = String(cfg.impressora_id || det.impressora_id || IMPRESSORA_BASE_PADRAO);
  const daMarca = (mid) => impressoras.filter((x) => (x.marca_id || 'anycubic') === mid);
  if (!daMarca(marcaId).some((x) => x.id === impressoraId)) impressoraId = (daMarca(marcaId)[0] || {}).id || '';
  const bicos = impressoraId ? bicosDaImpressora(det, impressoraId) : [];
  const bicoAtual = bicos.includes(String(cfg.bico_mm || '')) ? String(cfg.bico_mm) : (bicos.includes('0.4') ? '0.4' : bicos[0]);
  const exeDe = (mid) => String((cfg.slicers_exe && cfg.slicers_exe[mid]) || (mid === cfg.marca_id ? (det.slicer_exe || cfg.slicer_exe || '') : '') || '');
  const exeAtual = exeDe(marcaId);

  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Máquina e slicers'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'A deteção é automática. Só precisas de indicar um caminho se o slicer estiver instalado num sítio invulgar.'))));
  painel.append(h('p', { class: 'aba-ajuda' }, 'São oferecidas as impressoras com perfis oficiais completos de cada slicer instalado, agrupadas por marca. Por omissão: Anycubic Kobra S1 Max Combo + ACE 2 Pro. A compatibilidade física com sistemas multicor (AMS/CFS/MMU) não foi validada por esta aplicação; o slicer só é aberto depois de o ficheiro passar a validação.'));

  const lista = h('div', { class: 'maquina-deteccao' },
    ...slicersLista.map((m) => {
      const instalado = Boolean(m.slicer_instalado);
      const nome = String(m.slicer_nome || m.marca_nome || 'Slicer');
      const versao = String(m.versao || '').trim();
      const perfis = m.perfis || {};
      const contagem = `${fmtNum(Number(perfis.machine || 0), 0)} máquinas, ${fmtNum(Number(perfis.process || 0), 0)} processos e ${fmtNum(Number(perfis.filament || 0), 0)} filamentos`;
      const marcasNomes = Array.isArray(m.marcas_nomes) ? m.marcas_nomes : [];
      const titulo = marcasNomes.length > 1 ? nome : `${m.marca_nome || 'Marca'} — ${nome}`;
      return h('div', { class: `deteccao-item${instalado ? '' : ' aviso'}` },
        h('span', { class: `deteccao-icone${instalado ? '' : ' aviso'}`, 'aria-hidden': 'true' }, instalado ? '✓' : '!'),
        h('div', { class: 'deteccao-corpo' },
          h('p', { class: 'deteccao-rotulo' }, titulo),
          h('p', { class: 'deteccao-valor' }, instalado
            ? [h('span', {}, `${nome}${versao ? ' ' + versao : ''}`), ' ', badge('detetado', 'ok')]
            : 'Não encontrei o slicer neste computador.'),
          instalado && m.exe ? h('code', { class: 'caminho' }, m.exe) : null,
          marcasNomes.length > 1 ? h('p', { class: 'deteccao-extra' }, `Usado por: ${marcasNomes.join(', ')}.`) : null,
          h('p', { class: 'deteccao-extra' }, 'Origem dos perfis: ', String(m.fonte_perfis || '—'), ' · Perfis visíveis: ', contagem),
          h('p', { class: 'deteccao-extra' }, instalado
            ? 'A validação e a abertura usam este executável. O slicer é lido e chamado diretamente; os perfis oficiais nunca são escritos por esta aplicação.'
            : (m.marca_id === 'anycubic'
              ? 'Sem slicer, o ficheiro pode ser criado com os perfis incluídos, mas não é validado por fatiamento nem aberto automaticamente.'
              : 'Esta marca usa os perfis oficiais do respetivo slicer instalado. Sem ele a marca não é oferecida; podes indicar o caminho em Avançado > Máquina.'))));
    }));
  painel.append(lista);

  const selectMarca = h('select', { id: 'maq-marca' },
    marcas.map((m) => h('option', { value: m.marca_id, selected: m.marca_id === marcaId },
      `${m.marca_nome || m.marca_id}${m.slicer_instalado ? '' : ' (slicer não detetado)'}`)));
  selectMarca.value = marcaId;
  const selectBico = h('select', { id: 'maq-bico' },
    bicos.map((b) => h('option', { value: b, selected: bicoAtual === b }, `${fmtNum(Number(b), 2)} mm`)));
  selectBico.value = bicoAtual;
  const selectImpressora = h('select', { id: 'maq-impressora' },
    opcoesImpressoras({ ...det, marca_id: marcaId }, impressoraId, marcaId));
  selectImpressora.value = impressoraId;
  const exeInput = h('input', {
    type: 'text', id: 'maq-exe', maxlength: '500', value: exeAtual, autocomplete: 'off', spellcheck: 'false',
    placeholder: 'Deixa vazio para a deteção automática',
  });
  const status = h('div', { class: 'aviso-inline oculto', id: 'maquina-status', role: 'status', 'aria-live': 'polite' });
  const ajudaExe = h('p', { class: 'ajuda' }, 'Deixa vazio para deteção automática. Só é guardado se o ficheiro existir.');

  function marcarSujo() {
    estado.avancado.maquinaSujo = true;
    limpar(status); status.className = 'aviso-inline aviso'; status.append(h('p', {}, 'Tens alterações por guardar.'));
  }
  function preencherImpressoras(mid) {
    limpar(selectImpressora);
    const listaM = daMarca(mid);
    if (!listaM.length) {
      selectImpressora.append(h('option', { value: '' }, 'Sem impressoras disponíveis para esta marca'));
    } else {
      selectImpressora.append(...opcoesImpressoras({ ...det, marca_id: mid }, listaM[0].id, mid));
    }
    selectImpressora.value = listaM.length ? listaM[0].id : '';
    preencherBicos(mid);
  }
  function preencherBicos(mid) {
    const atualImp = selectImpressora.value;
    const novos = atualImp ? bicosDaImpressora({ ...det, marca_id: mid }, atualImp) : [];
    const atual = selectBico.value;
    limpar(selectBico);
    for (const b of novos) selectBico.append(h('option', { value: b }, `${fmtNum(Number(b), 2)} mm`));
    selectBico.value = novos.includes(atual) ? atual : (novos.includes('0.4') ? '0.4' : (novos[0] || ''));
    selectBico.disabled = !novos.length;
  }
  selectMarca.addEventListener('change', () => {
    marcaId = selectMarca.value;
    preencherImpressoras(marcaId);
    exeInput.value = exeDe(marcaId);
    ajudaExe.textContent = 'Deixa vazio para deteção automática. Só é guardado se o ficheiro existir.';
    marcarSujo();
  });
  selectImpressora.addEventListener('change', () => {
    preencherBicos(marcaId);
    marcarSujo();
  });
  selectBico.addEventListener('change', marcarSujo);
  exeInput.addEventListener('input', marcarSujo);

  const btnGuardar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-guardar-maq' }, 'Guardar');
  btnGuardar.addEventListener('click', salvarMaquinaAvancado);
  const btnProcurar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-procurar-maq' }, 'Procurar de novo');
  btnProcurar.addEventListener('click', procurarMaquinaNovamente);

  painel.append(h('div', { class: 'form-grelha dois' },
    h('div', { class: 'campo' }, h('label', { for: 'maq-marca' }, 'Marca'), selectMarca,
      h('p', { class: 'ajuda' }, 'A Anycubic mantém a Kobra S1 Max Combo + ACE 2 Pro como omissão. A Bambu Lab usa o Bambu Studio; a Creality, Prusa, Elegoo e Voron usam o OrcaSlicer instalado.')),
    h('div', { class: 'campo' }, h('label', { for: 'maq-impressora' }, 'Impressora'), selectImpressora,
      h('p', { class: 'ajuda' }, 'Lista calculada com os perfis oficiais disponíveis. Ao mudar de impressora, os perfis do plano passam a ser os dela.')),
    h('div', { class: 'campo' }, h('label', { for: 'maq-bico' }, 'Bico habitual'), selectBico,
      h('p', { class: 'ajuda' }, 'Usado nas propostas do Início. Podes mudar quando trocares de bico.')),
    h('div', { class: 'campo' }, h('label', { for: 'maq-exe' }, 'Caminho do executável do Slicer (opcional)'), exeInput, ajudaExe)));
  painel.append(status);
  painel.append(h('div', { class: 'operacao-linha' }, btnGuardar, btnProcurar));
  painel.append(h('p', { class: 'observacao' }, 'Guardar aqui não altera o assistente nem repõe a configuração inicial. Os perfis e as pastas dos slicers nunca são escritos por esta aplicação.'));
  if (foco) restaurarFoco(foco, '#maq-marca');
}

async function salvarMaquinaAvancado() {
  if (estado.avancado.maquinaSalvando) return;
  const focoAntes = capturarFoco(estado.avancado.paineis.maquina);
  const marca = $('#maq-marca') ? $('#maq-marca').value : marcaAtualId();
  const impressora = $('#maq-impressora') ? $('#maq-impressora').value : impressoraBaseAtual();
  const bico = $('#maq-bico') ? $('#maq-bico').value : '0.4';
  const exe = $('#maq-exe') ? $('#maq-exe').value.trim() : '';
  if (impressora && !['0.25', '0.4', '0.6'].includes(bico)) {
    definirStatusMaquina('erro', 'O bico tem de ser 0,25, 0,4 ou 0,6 mm.');
    return;
  }
  estado.avancado.maquinaSalvando = true;
  const painelMaq = estado.avancado.paineis.maquina;
  const retratoMaq = retratoCampos(painelMaq);
  const btn = $('#btn-guardar-maq');
  if (btn) { btn.disabled = true; btn.textContent = 'A guardar…'; btn.setAttribute('aria-busy', 'true'); }
  bloquearEdicao(painelMaq, true);
  try {
    const payload = { marca, slicer_exe: exe };
    if (impressora) { payload.impressora = impressora; payload.bico_mm = bico; }
    const resp = await api('POST', '/api/assistente', payload);
    bloquearEdicao(painelMaq, false);
    if (retratoCampos(painelMaq) !== retratoMaq) {
      estado.assistente = resp;
      estado.avancado.maquinaSalvando = false;
      estado.avancado.maquinaSujo = true;
      if (btn) { btn.disabled = false; btn.textContent = 'Guardar'; btn.removeAttribute('aria-busy'); }
      definirStatusMaquina('aviso', 'As definições mudaram durante a gravação; as alterações novas não foram guardadas. Guarda outra vez.');
      if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#maq-marca');
      return;
    }
    estado.assistente = resp;
    estado.avancado.maquinaSalvando = false;
    estado.avancado.maquinaSujo = false;
    estado.avancado.carregados.maquina = true;
    estado.wizard.bico = bicoAssistente();
    renderPainelMaquina(estado.avancado.paineis.maquina);
    restaurarFoco(focoAntes, '#maq-marca');
    definirStatusMaquina('ok', 'Definições da máquina guardadas.');
    toast('Definições da máquina guardadas.');
  } catch (e) {
    estado.avancado.maquinaSalvando = false;
    if (btn) { btn.disabled = false; btn.textContent = 'Guardar'; btn.removeAttribute('aria-busy'); }
    bloquearEdicao(painelMaq, false);
    if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#maq-marca');
    if (e && (e.codigo === 'sem-servidor' || e.status >= 500)) {
      mostrarErro(e, { contexto: 'maquina', tentar: salvarMaquinaAvancado });
    } else {
      definirStatusMaquina('erro', limparMensagem(e && e.message) || 'Não consegui guardar as definições da máquina.');
      if (e && e.codigo === 'slicer-nao-encontrado') {
        const campo = $('#maq-exe');
        if (campo) { try { campo.focus(); } catch (err) { /* opcional */ } }
      }
    }
  }
}

function definirStatusMaquina(tipo, texto) {
  const box = $('#maquina-status');
  if (!box) return;
  limpar(box);
  box.className = `aviso-inline${tipo ? ' ' + tipo : ''}`;
  if (texto) box.append(h('p', {}, texto));
}

async function procurarMaquinaNovamente() {
  if (estado.avancado.maquinaProcurando) return;
  const focoAntes = capturarFoco(estado.avancado.paineis.maquina);
  const marcaAntes = $('#maq-marca') ? $('#maq-marca').value : null;
  const impressoraAntes = $('#maq-impressora') ? $('#maq-impressora').value : null;
  const bicoAntes = $('#maq-bico') ? $('#maq-bico').value : null;
  const exeAntes = $('#maq-exe') ? $('#maq-exe').value : null;
  const sujoAntes = Boolean(estado.avancado.maquinaSujo);
  estado.avancado.maquinaProcurando = true;
  definirStatusMaquina('aviso', 'A procurar os slicers…');
  const btn = $('#btn-procurar-maq');
  if (btn) { btn.disabled = true; btn.textContent = 'A procurar…'; }
  try {
    const resp = await api('GET', '/api/assistente');
    estado.assistente = resp;
    estado.avancado.maquinaSujo = false;
    estado.avancado.carregados.maquina = true;
    renderPainelMaquina(estado.avancado.paineis.maquina);
    if (sujoAntes) {
      const selMarca = $('#maq-marca');
      const selImpressora = $('#maq-impressora');
      if (marcaAntes && selMarca && Array.from(selMarca.options).some((o) => o.value === marcaAntes)) {
        selMarca.value = marcaAntes;
        selMarca.dispatchEvent(new Event('change'));
      }
      if (impressoraAntes && selImpressora && Array.from(selImpressora.options).some((o) => o.value === impressoraAntes)) {
        selImpressora.value = impressoraAntes;
        selImpressora.dispatchEvent(new Event('change'));
      }
      if (bicoAntes && $('#maq-bico') && Array.from($('#maq-bico').options).some((o) => o.value === bicoAntes)) {
        $('#maq-bico').value = bicoAntes;
      }
      if (exeAntes !== null && $('#maq-exe')) $('#maq-exe').value = exeAntes;
      estado.avancado.maquinaSujo = true;
      definirStatusMaquina('aviso', 'Deteção atualizada. As tuas alterações por guardar mantêm-se.');
    } else {
      const det = resp.deteccao || {};
      const detetados = marcasDeteccao(det).filter((x) => x.slicer_instalado).map((x) => x.slicer_nome);
      definirStatusMaquina(detetados.length ? 'ok' : 'aviso',
        detetados.length ? 'Deteção atualizada: slicer encontrado.' : 'Deteção atualizada: não encontrei nenhum slicer neste computador.');
      toast(detetados.length ? 'Slicer encontrado.' : 'Não encontrei nenhum slicer neste computador.');
    }
  } catch (e) {
    if (e && e.codigo === 'sem-servidor') {
      definirStatusMaquina('');
      mostrarErro(e, { contexto: 'maquina', tentar: procurarMaquinaNovamente });
    } else {
      definirStatusMaquina('erro', limparMensagem(e && e.message) || 'Não consegui procurar os slicers.');
    }
  } finally {
    estado.avancado.maquinaProcurando = false;
    const b = $('#btn-procurar-maq');
    if (b) { b.disabled = false; b.textContent = 'Procurar de novo'; }
    if (!interfaceBloqueada()) restaurarFoco(focoAntes, '#btn-procurar-maq');
  }
}

/* ---------- Avançado: ligações ---------- */

const NOMES_HARNESS = { dsh: 'DeepSeek Harness', claude: 'Claude Code', antigravity: 'Antigravity' };

function nomeHarness(id) {
  const data = estado.avancado.ligacoes;
  const item = data && Array.isArray(data.ligacoes) ? data.ligacoes.find((l) => l.id === id) : null;
  return (item && item.nome) || NOMES_HARNESS[id] || id || 'Ligação';
}

function classeEstadoLigacao(estadoLigacao) {
  if (estadoLigacao === 'ligado') return { rotulo: 'Ligado', tipo: 'ok' };
  if (estadoLigacao === 'precisa-religar') return { rotulo: 'Precisa de religar', tipo: 'aviso' };
  if (estadoLigacao === 'nao-instalado') return { rotulo: 'Não instalado', tipo: 'neutro' };
  return { rotulo: 'Desligado', tipo: 'neutro' };
}

function ficheirosParaAcao(item, acao) {
  const ficheiros = Array.isArray(item.ficheiros) ? item.ficheiros.slice() : [];
  if (item.id === 'dsh' && acao === 'desligar') {
    return ficheiros.filter((p) => !/[\\/]cordis\.patch\.yml$/i.test(String(p)));
  }
  return ficheiros;
}

function textoMudancasLigacao(item, acao) {
  const id = item.id;
  if (acao === 'ligar') {
    if (id === 'dsh') {
      return [
        'Acrescenta o bundle dsh-3mf-portable ao perfil cad3d e escreve o ficheiro de configuração do plugin.',
        'Retira o plugin antigo dsh-3mf-prep da lista de bundles do perfil; a pasta antiga não é apagada.',
        'Atualiza package.json, pnpm-lock.yaml e node_modules do perfil para instalar o plugin novo.',
      ];
    }
    if (id === 'claude') {
      return [
        'Acrescenta a entrada MCP preparar3mf em ~/.claude.json (âmbito user).',
        'As restantes entradas e configurações ficam intactas.',
      ];
    }
    return [
      'Acrescenta a entrada MCP preparar3mf à configuração global do Antigravity.',
      'As restantes entradas ficam intactas.',
    ];
  }
  if (acao === 'desligar') {
    if (id === 'dsh') {
      return [
        'Remove o plugin dsh-3mf-portable do perfil cad3d.',
        'Não repõe o plugin 0.3.0; a pasta do plugin e os dados ficam guardados.',
        'Atualiza package.json, pnpm-lock.yaml e node_modules do perfil.',
      ];
    }
    if (id === 'claude') {
      return [
        'Remove apenas a entrada MCP preparar3mf de ~/.claude.json.',
        'As restantes entradas ficam intactas.',
      ];
    }
    return [
      'Remove apenas a entrada MCP preparar3mf da configuração do Antigravity.',
      'As restantes entradas ficam intactas.',
    ];
  }
  if (id === 'dsh') {
    return [
      'Atualiza o caminho do executável MCP no ficheiro de configuração do plugin.',
      'Reinstala o bundle no perfil cad3d; package.json, pnpm-lock.yaml e node_modules são atualizados.',
      'O plugin antigo não é reposto.',
    ];
  }
  if (id === 'claude') {
    return [
      'Atualiza o comando da entrada preparar3mf em ~/.claude.json para a pasta atual.',
      'As restantes entradas ficam intactas.',
    ];
  }
  return [
    'Atualiza o comando da entrada preparar3mf na configuração do Antigravity para a pasta atual.',
    'As restantes entradas ficam intactas.',
  ];
}

async function carregarPainelLigacoes(painel) {
  const token = iniciarCargaAba('ligacoes');
  mostrarCarregandoPainel(painel, 'A verificar as ligações aos assistentes…');
  try {
    const data = await api('GET', '/api/ligacoes');
    if (!cargaAbaValida('ligacoes', token)) return;
    estado.avancado.ligacoes = data;
    estado.avancado.ligacoesErro = null;
    estado.avancado.carregados.ligacoes = true;
    renderPainelLigacoes(painel);
  } catch (e) {
    if (!cargaAbaValida('ligacoes', token)) return;
    estado.avancado.ligacoesErro = e;
    mostrarErroNoPainel(painel, e, 'ligacoes', () => carregarPainelLigacoes(painel));
  }
}

function linhaLigacao(rotulo, valor) {
  return h('div', { class: 'ligacao-secao' },
    h('p', { class: 'ligacao-secao-titulo' }, rotulo),
    valor);
}

function blocoUltimoTeste(lt) {
  if (!lt) return h('div', { class: 'ligacao-caixa' }, 'Ainda não testado.');
  const ok = lt.ok === true;
  return h('div', { class: 'ligacao-caixa' },
    h('div', { class: 'plano-linha-badges' },
      badge(ok ? 'Passou' : 'Falhou', ok ? 'ok' : 'erro'),
      lt.em ? h('span', { class: 'ajuda', style: { margin: '0' } }, fmtDataHora(lt.em)) : null),
    h('p', { style: { margin: '5px 0 0' } }, limparMensagem(lt.mensagem || '—')));
}

function blocoResultadoLigacao(resultado, acao) {
  if (!resultado) return null;
  const ok = resultado.ok === true;
  const caixa = h('div', { class: `ligacao-resultado ${ok ? 'ok' : 'erro'}`, role: 'status', 'aria-live': 'polite' });
  let titulo = 'Operação concluída';
  if (acao === 'testar' || resultado.acao === 'testar') titulo = ok ? 'Teste da ligação' : 'Teste da ligação falhou';
  else if (!ok) titulo = 'A operação falhou';
  caixa.append(h('strong', {}, titulo));
  if (resultado.mensagem) caixa.append(h('p', {}, limparMensagem(resultado.mensagem)));
  if (resultado.teste && resultado.teste.mensagem && resultado.acao !== 'testar' && resultado.teste.mensagem !== resultado.mensagem) {
    caixa.append(h('p', {}, h('strong', {}, 'Teste: '), limparMensagem(resultado.teste.mensagem)));
  }
  if (Array.isArray(resultado.ficheiros_alterados) && resultado.ficheiros_alterados.length) {
    caixa.append(h('p', { style: { margin: '5px 0 2px', fontWeight: '650' } }, 'Ficheiros alterados'));
    caixa.append(h('ul', { class: 'ligacao-resultado-lista' }, resultado.ficheiros_alterados.map((p) => h('li', {}, h('code', {}, String(p))))));
  }
  if (resultado.backup) {
    caixa.append(h('p', { style: { margin: '6px 0 0', fontWeight: '650' } }, 'Cópia de segurança'));
    caixa.append(h('code', { class: 'caminho', style: { marginTop: '2px' } }, String(resultado.backup)));
  }
  return caixa;
}

function renderPainelLigacoes(painel) {
  limpar(painel);
  const data = estado.avancado.ligacoes;
  if (!data) {
    mostrarErroNoPainel(painel, estado.avancado.ligacoesErro || new Error('Ainda não consegui carregar as ligações.'), 'ligacoes', () => carregarPainelLigacoes(painel));
    return;
  }
  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Ligações aos assistentes'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'Liga o PrintPilot ao DeepSeek Harness, ao Claude Code ou ao Antigravity. Cada ligação só altera os ficheiros que vês antes de confirmares e cria uma cópia de segurança.'))));
  painel.append(h('p', { class: 'aba-ajuda' }, 'A chave da IA e as calibrações nunca são partilhadas com o assistente. As ferramentas MCP só podem propor alterações e pedir confirmação; nunca imprimem nem aplicam nada sem o teu clique.'));

  const avisosGlobais = normalizarMensagens(data.avisos, 'aviso');
  if (avisosGlobais.length) {
    painel.append(h('div', { class: 'aviso-inline aviso', role: 'status' },
      h('strong', {}, 'Atenção'),
      h('ul', { class: 'lista-simples' }, avisosGlobais.map((m) => h('li', {}, m.texto)))));
  }

  if (data.mudou || data.precisa_religar) {
    const banner = h('div', { class: 'banner-religar', role: 'status' },
      h('div', {},
        h('h4', {}, 'A pasta do programa mudou…'),
        h('p', {}, data.precisa_religar
          ? 'As ligações existentes apontam para a pasta anterior. Usa «Religar» para atualizar os caminhos para a pasta atual.'
          : 'A pasta do programa é diferente da última registada. Se houver ligações ativas, usa «Religar» para atualizar os caminhos.'),
        data.pasta_atual ? h('p', { class: 'caminho' }, `Pasta atual: ${data.pasta_atual}`) : null,
        data.pasta_anterior ? h('p', { class: 'caminho' }, `Pasta anterior: ${data.pasta_anterior}`) : null));
    const btnReligar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-religar-banner' }, 'Religar');
    btnReligar.addEventListener('click', () => abrirModalLigacao('todos', 'religar'));
    banner.append(btnReligar);
    painel.append(banner);
  }

  if (estado.avancado.ligacoesMensagem) {
    const m = estado.avancado.ligacoesMensagem;
    painel.append(h('div', { class: `aviso-inline ${m.tipo === 'erro' ? 'erro' : 'ok'}`, role: 'status' },
      h('p', {}, limparMensagem(m.texto || ''))));
  }

  const lista = h('div', { class: 'ligacoes-lista' });
  const ligacoes = Array.isArray(data.ligacoes) ? data.ligacoes : [];
  const ocupadoLig = Boolean(estado.avancado.ligacoesTestando || estado.avancado.ligacoesTrabalhando);
  for (const item of ligacoes) {
    const situacao = classeEstadoLigacao(item.estado);
    const classe = item.estado === 'ligado' ? ' ligado' : (item.estado === 'precisa-religar' ? ' precisa-religar' : (item.estado === 'nao-instalado' ? ' nao-instalado' : ''));
    const card = h('article', { class: `ligacao${classe}`, 'aria-labelledby': `ligacao-nome-${item.id}` });
    const nome = h('h4', { id: `ligacao-nome-${item.id}` }, item.nome || nomeHarness(item.id));
    const acoes = h('div', { class: 'ligacao-acoes' });
    const trabalhandoAqui = estado.avancado.ligacoesTestando === item.id;
    const ligar = h('button', {
      class: 'btn btn-secundario btn-pequeno', type: 'button', id: `btn-ligar-${item.id}`,
      disabled: ocupadoLig || !item.pode_ligar || item.ligado,
      title: item.ligado ? 'Já está ligado.' : (!item.instalado ? 'O harness não está instalado neste computador.' : (!item.pode_ligar ? 'Falta o executável MCP ou o plugin necessário.' : '')),
    }, 'Ligar');
    ligar.addEventListener('click', () => abrirModalLigacao(item.id, 'ligar'));
    const desligar = h('button', {
      class: 'btn btn-secundario btn-pequeno', type: 'button', id: `btn-desligar-${item.id}`,
      disabled: ocupadoLig || !item.pode_desligar,
      title: item.pode_desligar ? '' : 'Não está ligado.',
    }, 'Desligar');
    desligar.addEventListener('click', () => abrirModalLigacao(item.id, 'desligar'));
    const testar = h('button', {
      class: 'btn btn-secundario btn-pequeno', type: 'button', id: `btn-testar-${item.id}`,
      disabled: ocupadoLig || !item.pode_testar,
      title: item.pode_testar ? '' : 'Liga primeiro para poderes testar.',
    }, trabalhandoAqui ? 'A testar…' : 'Testar');
    testar.addEventListener('click', () => testarLigacao(item.id));
    acoes.append(ligar, desligar, testar);
    if (item.estado === 'precisa-religar') {
      const religar = h('button', {
        class: 'btn btn-primario btn-pequeno', type: 'button', id: `btn-religar-${item.id}`,
        disabled: ocupadoLig,
      }, 'Religar');
      religar.addEventListener('click', () => abrirModalLigacao(item.id, 'religar'));
      acoes.append(religar);
    }
    card.append(h('div', { class: 'ligacao-cabeca' },
      h('div', {},
        h('div', { class: 'ligacao-nome' }, nome, badge(situacao.rotulo, situacao.tipo)),
        h('p', { class: 'ligacao-detalhe' }, String(item.detalhe || ''))),
      acoes));

    const avisos = normalizarMensagens(item.avisos, 'aviso');
    if (avisos.length) {
      card.append(h('div', { class: 'aviso-inline aviso ligacao-aviso', role: 'status' },
        h('ul', { class: 'lista-simples' }, avisos.map((m) => h('li', {}, m.texto)))));
    }
    const ficheiros = Array.isArray(item.ficheiros) ? item.ficheiros : [];
    card.append(linhaLigacao('Ficheiros que podem ser alterados',
      ficheiros.length ? h('ul', { class: 'ligacao-ficheiros' }, ficheiros.map((p) => h('li', {}, String(p)))) : h('div', { class: 'ligacao-caixa' }, 'Nenhum ficheiro indicado.')));
    card.append(linhaLigacao('Backup',
      item.backup
        ? h('div', { class: 'ligacao-caixa' }, h('div', {}, 'Último backup:'), h('code', { class: 'caminho' }, String(item.backup)))
        : h('div', { class: 'ligacao-caixa' }, 'Ainda não há uma cópia de segurança registada para esta ligação.')));
    card.append(linhaLigacao('Último teste', blocoUltimoTeste(item.ultimo_teste)));

    if (trabalhandoAqui) {
      card.append(h('div', { class: 'estado-teste trabalho', role: 'status' }, 'A testar a ligação ao servidor MCP. Isto pode demorar alguns segundos…'));
    }
    const resultado = estado.avancado.ligacoesResultados[item.id];
    if (resultado) card.append(blocoResultadoLigacao(resultado, resultado.acao || (trabalhandoAqui ? 'testar' : '')));
    lista.append(card);
  }
  painel.append(lista);
  painel.append(h('p', { class: 'observacao' }, 'Ligar, Desligar e Religar pedem sempre confirmação e mostram os ficheiros exatos antes de alterar. O teste lança o servidor MCP em modo de diagnóstico e não abre o Slicer nem imprime.'));
}

function abrirModalLigacao(harness, acao) {
  if (estado.avancado.ligacoesTrabalhando || estado.avancado.ligacoesTestando) {
    toast('Espera que a operação de ligação atual termine.', 'erro');
    return;
  }
  const data = estado.avancado.ligacoes;
  if (!data) return;
  const modal = $('#modal-ligacao');
  const caixa = $('#modal-ligacao-caixa');
  if (!modal || !caixa) return;
  const ligacoes = Array.isArray(data.ligacoes) ? data.ligacoes : [];
  const ativos = ligacoes.filter((l) => l.ligado === true);
  let item = null;
  if (harness !== 'todos') {
    item = ligacoes.find((l) => l.id === harness) || null;
    if (!item) { toast('Não encontrei essa ligação. Atualiza a lista e tenta outra vez.', 'erro'); return; }
  }
  const todos = harness === 'todos';
  const alvos = todos ? ativos : [item];
  const aAlterar = todos ? alvos.filter((l) => l.ligado === true) : alvos;
  const rotuloAcao = acao === 'ligar' ? 'Ligar' : (acao === 'desligar' ? 'Desligar' : 'Religar');
  let titulo;
  if (todos) titulo = 'Religar as ligações ativas?';
  else if (acao === 'ligar') titulo = `Ligar ao ${item.nome || nomeHarness(item.id)}?`;
  else if (acao === 'desligar') titulo = `Desligar do ${item.nome || nomeHarness(item.id)}?`;
  else titulo = `Religar ao ${item.nome || nomeHarness(item.id)}?`;
  let intro;
  if (todos) intro = 'Vou religar todas as ligações ativas para a pasta atual. As ligações não ativas não são alteradas.';
  else if (acao === 'ligar') intro = `Vou ligar o PrintPilot ao ${item.nome || nomeHarness(item.id)}.`;
  else if (acao === 'desligar') intro = `Vou desligar o PrintPilot do ${item.nome || nomeHarness(item.id)}.`;
  else intro = `Vou atualizar a ligação ao ${item.nome || nomeHarness(item.id)} para a pasta atual.`;

  limpar(caixa);
  let fechado = false;
  const fechar = () => {
    if (fechado) return;
    fechado = true;
    modal._cancelar = null;
    fecharModal(modal);
  };
  const btnX = h('button', { class: 'modal-fechar', type: 'button', 'aria-label': 'Fechar', title: 'Fechar' }, '×');
  btnX.addEventListener('click', fechar);
  caixa.append(btnX);
  caixa.append(h('div', { class: 'modal-icone aviso', 'aria-hidden': 'true' }, '!'));
  caixa.append(h('h2', { class: 'modal-titulo', id: 'ligacao-titulo' }, titulo));
  caixa.append(h('p', { class: 'modal-sub' }, intro));
  if (todos) {
    caixa.append(h('p', { class: 'modal-texto' }, 'As ligações não ativas ou não instaladas são ignoradas. Depois de religar, volto a testar cada ligação ativa.'));
  }

  const avisos = [];
  for (const alvo of alvos) {
    for (const a of normalizarMensagens(alvo.avisos, 'aviso')) {
      if (!avisos.includes(a.texto)) avisos.push(a.texto);
    }
  }
  if (acao === 'ligar' && item && item.id === 'dsh' && !avisos.some((a) => /0\.3\.0|bundles/i.test(a))) {
    avisos.push('O plugin 0.3.0 é retirado da lista de bundles do perfil cad3d; a pasta antiga não é apagada.');
  }
  if (avisos.length) {
    caixa.append(h('div', { class: 'aviso-inline aviso', role: 'status' },
      h('strong', {}, 'Tem atenção'),
      h('ul', { class: 'lista-simples' }, avisos.map((a) => h('li', {}, a)))));
  }

  caixa.append(h('div', { class: 'modal-secao' },
    h('h3', {}, 'Ficheiros que serão alterados'),
    (() => {
      if (todos && !aAlterar.length) {
        return h('p', { class: 'modal-texto' }, 'Não há ligações ativas. Nenhum ficheiro de harness será alterado; a operação só atualiza o registo da pasta do programa.');
      }
      if (!todos) {
        const ficheiros = ficheirosParaAcao(item, acao);
        return ficheiros.length
          ? h('ul', { class: 'ligacao-modal-ficheiros' }, ficheiros.map((p) => h('li', {}, String(p))))
          : h('p', { class: 'modal-texto' }, 'Nenhum ficheiro indicado.');
      }
      const blocos = [];
      for (const alvo of aAlterar) {
        const ficheiros = ficheirosParaAcao(alvo, 'religar');
        const lista = h('div', { class: 'modal-secao' },
          h('h3', {}, alvo.nome || nomeHarness(alvo.id)),
          ficheiros.length
            ? h('ul', { class: 'ligacao-modal-ficheiros' }, ficheiros.map((p) => h('li', {}, String(p))))
            : h('p', { class: 'modal-texto' }, 'Nenhum ficheiro indicado.'));
        blocos.push(lista);
      }
      return blocos;
    })()));

  caixa.append(h('div', { class: 'modal-secao' },
    h('h3', {}, 'Cópia de segurança'),
    (() => {
      const filhos = [];
      if (todos && !aAlterar.length) {
        filhos.push(h('p', { class: 'modal-texto' }, 'Não é necessária uma cópia de segurança porque não há ficheiros de harness a alterar.'));
        return filhos;
      }
      filhos.push(h('p', { class: 'modal-texto' }, todos
        ? 'Será criada uma cópia de segurança por cada harness ativo em dados/backups/ligacoes. O caminho exato de cada uma aparece no resultado.'
        : 'Será criada uma cópia de segurança em dados/backups/ligacoes. O caminho exato aparece no resultado.'));
      for (const alvo of aAlterar) {
        if (alvo.backup) filhos.push(h('div', { class: 'modal-extra' }, h('strong', {}, `Último backup · ${alvo.nome || nomeHarness(alvo.id)}`), h('div', { class: 'caminho' }, String(alvo.backup))));
      }
      return filhos;
    })()));

  caixa.append(h('div', { class: 'modal-secao' },
    h('h3', {}, 'O que será acrescentado ou removido'),
    (() => {
      const itens = [];
      if (todos) {
        if (!aAlterar.length) itens.push('Nada é acrescentado ou removido nos harnesses.');
        else itens.push('As ligações não ativas não são alteradas.');
        for (const alvo of aAlterar) {
          itens.push(`${alvo.nome || nomeHarness(alvo.id)}: ${textoMudancasLigacao(alvo, 'religar').join(' ')}`);
        }
      } else {
        for (const linha of textoMudancasLigacao(item, acao)) itens.push(linha);
      }
      return h('ul', { class: 'modal-lista' }, itens.map((t) => h('li', {}, t)));
    })()));

  caixa.append(h('p', { class: 'modal-rodape' }, 'Nada é enviado para a impressora. Se algo falhar, o backend tenta repor os ficheiros a partir da cópia de segurança e indica o caminho no erro.'));
  const btnCancelar = h('button', { class: 'btn btn-secundario', type: 'button' }, 'Cancelar');
  btnCancelar.addEventListener('click', fechar);
  const btnConfirmar = h('button', { class: 'btn btn-primario', type: 'button' }, rotuloAcao);
  btnConfirmar.addEventListener('click', () => {
    if (fechado) return;
    fechado = true;
    modal._cancelar = null;
    fecharModal(modal);
    executarAcaoLigacao(harness, acao);
  });
  caixa.append(h('div', { class: 'modal-acoes' }, btnCancelar, btnConfirmar));
  modal._cancelar = fechar;
  abrirModal(modal, { foco: btnCancelar });
}

function registarResultadoLigacao(harness, resultado) {
  if (!resultado) return;
  if (harness === 'todos') {
    estado.avancado.ligacoesResultados = {};
    for (const r of Array.isArray(resultado.resultados) ? resultado.resultados : []) {
      if (r && r.harness) estado.avancado.ligacoesResultados[r.harness] = r;
    }
    estado.avancado.ligacoesMensagem = { tipo: resultado.ok ? 'ok' : 'erro', texto: resultado.mensagem || (resultado.ok ? 'Ligações atualizadas.' : 'Algumas ligações falharam.') };
  } else {
    estado.avancado.ligacoesResultados[harness] = resultado;
    estado.avancado.ligacoesMensagem = null;
  }
}

async function recarregarEstadoLigacoesEmSegundoPlano() {
  try {
    const data = await api('GET', '/api/ligacoes');
    estado.avancado.ligacoes = data;
    estado.avancado.ligacoesErro = null;
  } catch (e) { /* mantém o último estado conhecido */ }
}

async function executarAcaoLigacao(harness, acao) {
  if (estado.avancado.ligacoesTrabalhando) return;
  const nomes = harness === 'todos' ? 'as ligações ativas' : nomeHarness(harness);
  let texto = 'A atualizar as ligações…';
  if (acao === 'ligar') texto = `A ligar ao ${nomes}… Pode demorar alguns minutos.`;
  else if (acao === 'desligar') texto = `A desligar do ${nomes}…`;
  else if (acao === 'religar') texto = `A religar ${nomes}… Pode demorar alguns minutos.`;
  estado.avancado.ligacoesTrabalhando = { harness, acao };
  ocupado(true, texto);
  let erro = null;
  let resp = null;
  try {
    resp = await api('POST', '/api/ligacoes', { harness, acao, confirmar: true });
  } catch (e) {
    erro = e;
  }
  ocupado(false);
  estado.avancado.ligacoesTrabalhando = null;
  const painel = estado.avancado.paineis.ligacoes;
  if (erro) {
    await recarregarEstadoLigacoesEmSegundoPlano();
    estado.avancado.ligacoesResultados = {};
    estado.avancado.ligacoesMensagem = { tipo: 'erro', texto: limparMensagem(erro.message) || 'A operação de ligação falhou.' };
    renderPainelLigacoes(painel);
    mostrarErro(erro, { contexto: 'ligacoes', tentar: () => executarAcaoLigacao(harness, acao) });
    return;
  }
  const resultado = (resp && resp.resultado) || {};
  estado.avancado.ligacoes = (resp && resp.estado) || estado.avancado.ligacoes || {};
  estado.avancado.ligacoesErro = null;
  registarResultadoLigacao(harness, resultado);
  renderPainelLigacoes(painel);
  const toastTexto = resultado.mensagem || (resultado.ok ? 'Operação concluída.' : 'A operação falhou.');
  toast(toastTexto, resultado.ok ? 'ok' : 'erro', 6500);
  if (resultado.ok === false) {
    if (harness === 'todos') {
      const falhas = (Array.isArray(resultado.resultados) ? resultado.resultados : []).filter((r) => r && r.ok === false);
      const partes = falhas.map((r) => `${r.nome || nomeHarness(r.harness)}: ${limparMensagem(r.mensagem || 'falhou')}${r.backup ? ' · Cópia de segurança: ' + r.backup : ''}`);
      mostrarErro(Object.assign(new Error('Algumas ligações falharam.'), { codigo: 'ligacoes-parciais' }), {
        contexto: 'ligacoes',
        titulo: 'Algumas ligações falharam',
        texto: partes.length ? partes.join(' ') : 'A operação não foi concluída em todas as ligações. Vê o estado de cada uma abaixo.',
        tentar: () => executarAcaoLigacao(harness, acao),
      });
    } else {
      mostrarErro(Object.assign(new Error(resultado.mensagem || 'A operação falhou.'), { codigo: 'ligacao-falhou' }), {
        contexto: 'ligacoes', tentar: () => executarAcaoLigacao(harness, acao),
      });
    }
  }
}

async function testarLigacao(id) {
  if (estado.avancado.ligacoesTestando || estado.avancado.ligacoesTrabalhando) return;
  estado.avancado.ligacoesTestando = id;
  estado.avancado.ligacoesResultados[id] = null;
  renderPainelLigacoes(estado.avancado.paineis.ligacoes);
  let erro = null;
  let resp = null;
  try {
    resp = await api('POST', '/api/ligacoes', { harness: id, acao: 'testar' });
  } catch (e) {
    erro = e;
  }
  estado.avancado.ligacoesTestando = null;
  if (erro) {
    await recarregarEstadoLigacoesEmSegundoPlano();
    renderPainelLigacoes(estado.avancado.paineis.ligacoes);
    mostrarErro(erro, { contexto: 'ligacoes', tentar: () => testarLigacao(id) });
    return;
  }
  estado.avancado.ligacoes = (resp && resp.estado) || estado.avancado.ligacoes || {};
  const resultado = (resp && resp.resultado) || {};
  estado.avancado.ligacoesResultados[id] = resultado;
  renderPainelLigacoes(estado.avancado.paineis.ligacoes);
  toast(resultado.ok ? 'Teste da ligação concluído com sucesso.' : 'O teste da ligação falhou.', resultado.ok ? 'ok' : 'erro', 5500);
  const btn = document.getElementById(`btn-testar-${id}`);
  if (btn && !btn.disabled) setTimeout(() => { try { btn.focus({ preventScroll: true }); } catch (e) { /* opcional */ } }, 0);
}

/* ---------- Avançado: histórico ---------- */

function podeAbrirPlano(plano) {
  if (!plano || !plano.aplicado_em) return false;
  const v = plano.validacao;
  if (!v) return false;
  if (v.valido === true) {
    if (v.plano_id && v.plano_id !== plano.plano_id) return false;
    return true;
  }
  // v0.9.1 Fase 2: validação estrutural OK + fatiamento evitado pela guarda
  // anti-crash. O backend volta a conferir SHA-256/original/membros ao abrir.
  return validacaoAberturaEstrutural(v, plano);
}

let temporizadorBuscaHistorico = null;

async function carregarPainelHistorico(painel) {
  const token = iniciarCargaAba('historico');
  const foco = capturarFoco(painel);
  mostrarCarregandoPainel(painel, 'A carregar o histórico…');
  try {
    const historicoAnterior = estado.avancado.historico || {};
    const busca = String(historicoAnterior.busca || '').trim();
    const resp = await api('GET', `/api/planos${busca ? `?q=${encodeURIComponent(busca)}` : ''}`);
    if (!cargaAbaValida('historico', token)) return;
    const planos = Array.isArray(resp.planos) ? resp.planos : [];
    const respPresets = await api('GET', '/api/presets').catch(() => ({ presets: [] }));
    const respTrabalhos = await api('GET', '/api/trabalhos').catch(() => ({ trabalhos: [] }));
    if (!cargaAbaValida('historico', token)) return;
    let selecionado = historicoAnterior.selecionado;
    if (selecionado && !planos.some((p) => p.plano_id === selecionado)) selecionado = null;
    let plano = null;
    let erroDetalhe = null;
    if (selecionado) {
      try {
        const detalhe = await api('GET', `/api/planos/${encodeURIComponent(selecionado)}`);
        if (!cargaAbaValida('historico', token)) return;
        plano = detalhe.plano;
      } catch (e) {
        if (!cargaAbaValida('historico', token)) return;
        erroDetalhe = e;
      }
    }
    estado.avancado.historico = {
      planos, selecionado, plano, carregando: false, erro: erroDetalhe, busca,
      presets: Array.isArray(respPresets.presets) ? respPresets.presets : [],
      trabalhos: Array.isArray(respTrabalhos.trabalhos) ? respTrabalhos.trabalhos : [],
      comparacaoLado: historicoAnterior.comparacaoLado || null,
      comparacaoA: historicoAnterior.comparacaoA || '',
      comparacaoB: historicoAnterior.comparacaoB || '',
    };
    renderPainelHistorico(painel);
    if (foco) restaurarFoco(foco, '#hist-busca');
  } catch (e) {
    if (!cargaAbaValida('historico', token)) return;
    mostrarErroNoPainel(painel, e, 'historico', () => carregarPainelHistorico(painel));
    if (foco) restaurarFoco(foco, painel.querySelector('button'));
  }
}

function badgesPlanoResumo(p) {
  const badges = [badge(p.tipo === 'stl' ? 'STL' : '3MF', 'info')];
  if (p.aplicado) badges.push(badge('Aplicado', 'ok'));
  if (p.validado) badges.push(badge('Validado', 'ok'));
  if (p.aberto) badges.push(badge('Aberto no Slicer', 'info'));
  if (p.pode_aplicar === false) badges.push(badge('Bloqueado', 'erro'));
  return badges;
}

async function selecionarPlanoHistorico(id, painel) {
  const token = iniciarCargaAba('historico');
  estado.avancado.historico.selecionado = id;
  estado.avancado.historico.plano = null;
  estado.avancado.historico.carregando = true;
  estado.avancado.historico.erro = null;
  renderPainelHistorico(painel);
  try {
    const detalhe = await api('GET', `/api/planos/${encodeURIComponent(id)}`);
    if (!cargaAbaValida('historico', token)) return;
    estado.avancado.historico.plano = detalhe.plano;
  } catch (e) {
    if (!cargaAbaValida('historico', token)) return;
    estado.avancado.historico.erro = e;
  }
  estado.avancado.historico.carregando = false;
  renderPainelHistorico(painel);
  const detalheEl = $('#historico-detalhe');
  if (detalheEl) setTimeout(() => { try { detalheEl.focus({ preventScroll: false }); } catch (e) { /* opcional */ } }, 30);
}

function blocoValidacaoHistorico(plano) {
  const v = plano.validacao;
  if (!v) {
    return h('p', { class: 'nota' }, plano.aplicado_em
      ? 'Ainda não há validação para este ficheiro. Usa «Validar ficheiro» para o validares antes de abrir.'
      : 'Ainda não há validação. Aplica o plano primeiro.');
  }
  const valido = v.valido === true;
  const est = v.estrutural || {};
  const fat = v.fatiamento || {};
  const caixa = h('div', { class: 'resumo-validacao' });
  caixa.append(h('div', { class: 'plano-linha-badges' },
    badge(valido ? 'Validado' : 'Não validado', valido ? 'ok' : 'aviso'),
    badge(est.ok ? 'Estrutura OK' : 'Estrutura com erros', est.ok ? 'ok' : 'erro'),
    badge(fat.ok ? 'Fatiamento OK' : (fat.sem_slicer ? 'Sem Slicer' : 'Fatiamento não passou'), fat.ok ? 'ok' : (fat.sem_slicer ? 'aviso' : 'erro'))));
  if (plano.validado_em || v.validado_em) caixa.append(h('p', {}, `Validado em ${fmtDataHora(plano.validado_em || v.validado_em)}.`));
  if (fat.sem_slicer) {
    caixa.append(h('p', {}, 'Sem slicer instalado: o ficheiro foi preparado, mas não houve fatiamento de teste nem validação para abertura.'));
  } else if (fat.ok === false && fat.mensagem) {
    caixa.append(h('p', {}, limparMensagem(fat.mensagem)));
  }
  if (Array.isArray(est.erros) && est.erros.length) {
    caixa.append(h('ul', { class: 'lista-erros' }, est.erros.map((x) => h('li', {}, limparMensagem(x)))));
  }
  if (fat.ok === true) {
    const r = resumoPlacasValidacao(fat.plates);
    const partes = [];
    if (r.placas || (plano.analise && plano.analise.placas && plano.analise.placas.quantidade)) {
      partes.push(plural(r.placas || plano.analise.placas.quantidade, 'placa', 'placas'));
    }
    if (r.camadas !== null) partes.push(`${fmtNum(r.camadas, 0)} camadas`);
    if (r.tempo !== null) partes.push(fmtDuracaoSegundos(r.tempo));
    if (r.gramas !== null) partes.push(`${fmtNum(r.gramas, 2)} g`);
    if (partes.length) caixa.append(h('p', {}, `Fatiamento de teste: ${partes.join(' · ')}.`));
  }
  if (plano.aberto_em) caixa.append(h('p', {}, `slicer aberto em ${fmtDataHora(plano.aberto_em)}.`));
  return caixa;
}

function blocoSugestoesIA(plano, painel) {
  const sug = plano && plano.ia_sugestoes && typeof plano.ia_sugestoes === 'object' ? plano.ia_sugestoes : null;
  if (!sug || !Object.keys(sug).length) return null;
  const bloco = h('div', { class: 'ia-sugestoes' }, h('h5', {}, 'Sugestões da IA'),
    h('p', { class: 'nota' }, 'Rejeita sugestões individualmente ou todas; o plano é recalculado sem elas e mantém o mesmo identificador.'));
  const rejeitar = async (chaves) => {
    ocupado(true, 'A recalcular o plano sem as sugestões rejeitadas…');
    try {
      const corpo = chaves ? { plano_id: plano.plano_id, chaves } : { plano_id: plano.plano_id };
      const resp = await api('POST', '/api/ia/rejeitar', corpo);
      estado.avancado.historico.plano = resp.plano || estado.avancado.historico.plano;
      toast('Plano recalculado sem as sugestões indicadas.', 'ok', 4200);
      await carregarPainelHistorico(painel);
    } catch (e) {
      mostrarErro(e, { contexto: 'historico' });
    } finally {
      ocupado(false);
    }
  };
  for (const k of Object.keys(sug)) {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, `Rejeitar ${k}`);
    btn.addEventListener('click', () => rejeitar([k]));
    bloco.append(h('div', { class: 'linha-sugestao' }, h('span', {}, `${k}: ${JSON.stringify(sug[k])}`), btn));
  }
  const btnTodas = h('button', { class: 'btn btn-fantasma btn-pequeno', type: 'button' }, 'Rejeitar todas as sugestões da IA');
  btnTodas.addEventListener('click', () => rejeitar(null));
  bloco.append(btnTodas);
  return bloco;
}

function blocoGestaoHistorico(hist, painel) {
  const bloco = h('div', { class: 'historico-gestao' });
  const inpBusca = h('input', { id: 'hist-busca', type: 'search',
    placeholder: 'Pesquisar por ficheiro, marca, objetivo…', value: String(hist.busca || ''),
    'aria-label': 'Pesquisar no histórico de planos' });
  inpBusca.addEventListener('input', () => {
    estado.avancado.historico.busca = inpBusca.value;
    clearTimeout(temporizadorBuscaHistorico);
    temporizadorBuscaHistorico = setTimeout(() => {
      temporizadorBuscaHistorico = null;
      if (!inpBusca.isConnected || document.getElementById('hist-busca') !== inpBusca) return;
      carregarPainelHistorico(painel);
    }, 350);
  });
  bloco.append(h('div', { class: 'campo' }, h('label', { for: 'hist-busca' }, 'Pesquisar no histórico'), inpBusca));

  const presets = Array.isArray(hist.presets) ? hist.presets : [];
  const blocoP = h('div', { class: 'historico-presets' }, h('h4', {}, 'Presets de trabalho'));
  if (!presets.length) {
    blocoP.append(h('p', { class: 'nota' }, 'Ainda não há presets guardados. Guarda a impressora, o bico e o objetivo atuais para os reutilizar.'));
  }
  for (const pr of presets) {
    const op = pr.opcoes || {};
    const btnUsar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button',
      dataset: { focoRender: `historico-preset-usar-${pr.id}` } }, 'Usar');
    let aplicandoPreset = false;
    btnUsar.addEventListener('click', async () => {
      if (aplicandoPreset) return;
      aplicandoPreset = true;
      ocupado(true, 'A aplicar o preset…');
      try {
        const payload = {};
        if (op.impressora) payload.impressora = op.impressora;
        if (op.bico_mm) payload.bico_mm = op.bico_mm;
        let marcaPreset = String(op.marca_id || '').trim();
        if (!marcaPreset && op.impressora) {
          const det = (estado.assistente && estado.assistente.deteccao) || {};
          const alvo = impressorasDeteccao(det).find((x) => x.id === op.impressora);
          marcaPreset = String((alvo && alvo.marca_id) || '').trim();
        }
        if (marcaPreset) payload.marca = marcaPreset;
        const resp = await api('POST', '/api/assistente', payload);
        estado.assistente = resp;
        if (op.objetivo) estado.objetivo = op.objetivo;
        estado.tipoPeca = op.tipo_peca || 'auto';
        estado.notaUtilizador = op.nota_utilizador || '';
        if (op.suporte_variante && estado.divisao && estado.divisao.form) {
          estado.divisao.form.suporte = op.suporte_variante;
        }
        toast(`Preset «${pr.nome}» aplicado.`, 'ok', 4200);
        await carregarPainelHistorico(painel);
      } catch (e) {
        mostrarErro(e, { contexto: 'historico' });
      } finally {
        aplicandoPreset = false;
        ocupado(false);
      }
    });
    const btnRem = h('button', { class: 'btn btn-fantasma btn-pequeno', type: 'button',
      dataset: { focoRender: `historico-preset-remover-${pr.id}` } }, 'Remover');
    let removendoPreset = false;
    btnRem.addEventListener('click', async () => {
      if (removendoPreset) return;
      removendoPreset = true;
      try {
        const confirmado = await pedirConfirmacao({
          titulo: 'Remover este preset?',
          paragrafos: [`O preset «${pr.nome}» deixa de estar disponível para os próximos trabalhos. As propostas e os ficheiros já preparados não são alterados.`],
          confirmar: 'Remover', cancelar: 'Manter', perigo: true, icone: 'aviso',
        });
        if (!confirmado) return;
        btnRem.disabled = true;
        btnRem.setAttribute('aria-busy', 'true');
        await api('POST', '/api/presets/remover', { id: pr.id });
        toast('Preset removido.', 'ok', 3000);
        await carregarPainelHistorico(painel);
        if (document.activeElement === document.body) restaurarFoco(null, '#hist-busca');
      } catch (e) {
        mostrarErro(e, { contexto: 'historico' });
      } finally {
        removendoPreset = false;
        if (btnRem.isConnected) {
          btnRem.disabled = false;
          btnRem.removeAttribute('aria-busy');
        }
      }
    });
    blocoP.append(h('div', { class: 'linha-preset' },
      h('span', {}, h('span', { 'data-i18n-ignore': '' }, pr.nome),
        ` · ${op.impressora || 'impressora atual'} · ${op.bico_mm || '0.4'} mm · ${op.objetivo || '—'} · ${rotuloTipoPeca(op.tipo_peca)}`),
      btnUsar, btnRem));
  }
  const inpNome = h('input', { id: 'hist-preset-nome', type: 'text', placeholder: 'Nome do preset', 'aria-label': 'Nome do novo preset' });
  const btnGuardarPreset = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button',
    dataset: { focoRender: 'historico-preset-guardar' } }, 'Guardar definições atuais');
  btnGuardarPreset.addEventListener('click', async () => {
    const nome = inpNome.value.trim();
    if (!nome) { toast('Indica um nome para o preset.', 'aviso', 3200); inpNome.focus(); return; }
    const a = (estado.assistente && estado.assistente.assistente) || {};
    const d = (estado.assistente && estado.assistente.deteccao) || {};
    const formDiv = estado.divisao && estado.divisao.form;
    try {
      await api('POST', '/api/presets', { nome, opcoes: {
        impressora: a.impressora_id || d.impressora_id || '',
        bico_mm: a.bico_mm || bicoAssistente(), objetivo: estado.objetivo || 'equilibrado',
        marca_id: a.marca_id || d.marca_id || marcaAtualId(),
        suporte_variante: (formDiv && formDiv.suporte) || a.suporte_variante || 'auto',
        usar_ia: iaAtiva(),
        tipo_peca: estado.tipoPeca || 'auto',
        nota_utilizador: estado.notaUtilizador || '',
      } });
      toast('Preset guardado.', 'ok', 3200);
      await carregarPainelHistorico(painel);
    } catch (e) {
      mostrarErro(e, { contexto: 'historico' });
    }
  });
  blocoP.append(h('div', { class: 'operacao-linha' }, inpNome, btnGuardarPreset));
  bloco.append(blocoP);

  const blocoC = h('div', { class: 'historico-comparar' }, h('h4', {}, 'Comparação lado a lado'));
  const opcoesPlanosHistorico = (dados, selecionado) => (dados.planos || []).map((p) => h('option', {
    value: p.plano_id, selected: String(selecionado || '') === String(p.plano_id),
  }, `${(p.nome_ficheiro || String(p.plano_id).slice(0, 8))} · ${p.objetivo || ''} · ${p.bico_mm || ''} mm`));
  const selA = h('select', { id: 'hist-comp-a', 'aria-label': 'Plano A' }, h('option', { value: '' }, 'Plano A…'), ...opcoesPlanosHistorico(hist, hist.comparacaoA));
  const selB = h('select', { id: 'hist-comp-b', 'aria-label': 'Plano B' }, h('option', { value: '' }, 'Plano B…'), ...opcoesPlanosHistorico(hist, hist.comparacaoB));
  const guardarSelecaoComparacao = () => {
    estado.avancado.historico.comparacaoA = selA.value;
    estado.avancado.historico.comparacaoB = selB.value;
  };
  selA.addEventListener('change', guardarSelecaoComparacao);
  selB.addEventListener('change', guardarSelecaoComparacao);
  const btnComp = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-hist-comparar' }, 'Comparar lado a lado');
  btnComp.addEventListener('click', async () => {
    estado.avancado.historico.comparacaoA = selA.value;
    estado.avancado.historico.comparacaoB = selB.value;
    if (!selA.value || !selB.value) { toast('Escolhe dois planos para comparar.', 'aviso', 3600); return; }
    try {
      const resp = await api('GET', `/api/planos/comparar?a=${encodeURIComponent(selA.value)}&b=${encodeURIComponent(selB.value)}`);
      estado.avancado.historico.comparacaoLado = resp.comparacao;
      renderPainelHistorico(painel);
    } catch (e) {
      mostrarErro(e, { contexto: 'historico' });
    }
  });
  blocoC.append(h('div', { class: 'form-grelha tres' },
    h('div', { class: 'campo' }, selA), h('div', { class: 'campo' }, selB),
    h('div', { class: 'campo' }, btnComp)));
  if (hist.comparacaoLado) {
    const c = hist.comparacaoLado;
    const corpo = h('tbody');
    for (const k of Object.keys(c.a || {})) {
      if (k === 'bloqueios') continue;
      const va = c.a ? c.a[k] : '—';
      const vb = c.b ? c.b[k] : '—';
      const sa = typeof va === 'object' ? JSON.stringify(va) : String(va ?? '—');
      const sb = typeof vb === 'object' ? JSON.stringify(vb) : String(vb ?? '—');
      corpo.append(h('tr', {}, h('th', {}, k), h('td', {}, sa), h('td', {}, sb)));
    }
    blocoC.append(regiaoRolavel(h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Campo'), h('th', {}, 'Plano A'), h('th', {}, 'Plano B'))), corpo),
      'Comparação lado a lado dos planos A e B', 'curta'));
    const difs = Array.isArray(c.config_diferencas) ? c.config_diferencas : [];
    if (difs.length) {
      const cb = h('tbody');
      for (const d of difs.slice(0, 40)) {
        cb.append(h('tr', {}, h('td', {}, String(d.chave)), h('td', {}, String(JSON.stringify(d.a))), h('td', {}, String(JSON.stringify(d.b)))));
      }
      blocoC.append(h('details', {}, h('summary', {}, `Diferenças de configuração (${c.config_diferencas_total})`),
        regiaoRolavel(h('table', { class: 'tabela' },
          h('thead', {}, h('tr', {}, h('th', {}, 'Chave'), h('th', {}, 'A'), h('th', {}, 'B'))), cb),
          'Diferenças de configuração entre os planos A e B', 'curta')));
    } else {
      blocoC.append(h('p', { class: 'nota' }, 'Sem diferenças de configuração entre os dois planos.'));
    }
  }
  bloco.append(blocoC);

  const trabalhos = Array.isArray(hist.trabalhos) ? hist.trabalhos : [];
  const blocoL = h('div', { class: 'historico-lote' }, h('h4', {}, 'Modo lote'));
  blocoL.append(h('p', { class: 'nota' }, 'Propõe um plano por ficheiro carregado, com o bico e o objetivo atuais. Cada plano continua a exigir revisão e confirmação individual (não aplica nem imprime).'));
  if (!trabalhos.length) blocoL.append(h('p', { class: 'nota' }, 'Não há ficheiros carregados.'));
  const checks = [];
  for (const t of trabalhos.slice(0, 20)) {
    const chk = h('input', { type: 'checkbox', value: t.trabalho_id, id: `lote-${t.trabalho_id}` });
    checks.push(chk);
    blocoL.append(h('label', { class: 'lote-item', for: `lote-${t.trabalho_id}` }, chk,
      h('span', {}, `${t.nome} · ${fmtDataHora(t.carregado_em)}`)));
  }
  const btnLote = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-hist-lote' }, 'Propor em lote');
  btnLote.addEventListener('click', async () => {
    const ids = checks.filter((c) => c.checked).map((c) => c.value);
    if (!ids.length) { toast('Seleciona pelo menos um ficheiro.', 'aviso', 3400); return; }
    ocupado(true, 'A propor planos em lote…');
    try {
      const resp = await api('POST', '/api/lote/propor', {
        trabalho_ids: ids, bico_mm: bicoAssistente(), objetivo: estado.objetivo || 'equilibrado', usar_ia: false,
        tipo_peca: estado.tipoPeca || 'auto', nota_utilizador: estado.notaUtilizador || '',
      });
      const l = resp.lote || {};
      toast(`Lote: ${l.ok || 0}/${l.total || 0} planos propostos; revê no histórico.`, (l.falhas ? 'aviso' : 'ok'), 5200);
      await carregarPainelHistorico(painel);
    } catch (e) {
      mostrarErro(e, { contexto: 'historico' });
    } finally {
      ocupado(false);
    }
  });
  blocoL.append(h('div', { class: 'acoes' }, btnLote));
  bloco.append(blocoL);
  return bloco;
}

function fecharAjudaAtalhos() {
  const caixa = document.getElementById('ajuda-atalhos');
  if (!caixa) return;
  fecharModal(caixa);
  caixa.remove();
}

function mostrarAjudaAtalhos() {
  const existente = document.getElementById('ajuda-atalhos');
  if (existente) { fecharAjudaAtalhos(); return; }
  if (interfaceBloqueada()) return;
  const caixa = h('div', { id: 'ajuda-atalhos', class: 'ajuda-atalhos', role: 'dialog', 'aria-modal': 'true',
    'aria-labelledby': 'ajuda-atalhos-titulo', 'data-esc': '1' },
    h('h3', { id: 'ajuda-atalhos-titulo', tabindex: '-1' }, 'Atalhos de teclado'),
    h('ul', {},
      h('li', {}, h('kbd', {}, '/'), ' — focar a pesquisa do histórico'),
      h('li', {}, h('kbd', {}, '?'), ' — mostrar ou fechar esta ajuda'),
      h('li', {}, h('kbd', {}, 'Esc'), ' — fechar esta ajuda')),
    h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'fechar-ajuda-atalhos' }, 'Fechar'));
  caixa.querySelector('#fechar-ajuda-atalhos').addEventListener('click', () => fecharAjudaAtalhos());
  caixa._cancelar = () => fecharAjudaAtalhos();
  document.body.append(caixa);
  const btn = caixa.querySelector('button');
  abrirModal(caixa, { foco: btn || caixa.querySelector('h3') });
}

document.addEventListener('keydown', (ev) => {
  const alvo = ev.target;
  const digitando = alvo && (alvo.tagName === 'INPUT' || alvo.tagName === 'TEXTAREA'
    || alvo.tagName === 'SELECT' || alvo.isContentEditable);
  if (ev.key === 'Escape') {
    if (fecharAjudasCalibracao(null, true)) { ev.preventDefault(); ev.stopImmediatePropagation(); return; }
    const caixa = document.getElementById('ajuda-atalhos');
    if (caixa) {
      ev.preventDefault();
      ev.stopImmediatePropagation();
      fecharAjudaAtalhos();
    }
    return;
  }
  if (digitando || ev.ctrlKey || ev.metaKey || ev.altKey) return;
  if (ev.key === '/') {
    if (interfaceBloqueada()) return;
    const inp = document.getElementById('hist-busca');
    if (inp) { ev.preventDefault(); inp.focus(); }
  } else if (ev.key === '?') {
    const caixa = document.getElementById('ajuda-atalhos');
    if (caixa) { ev.preventDefault(); fecharAjudaAtalhos(); return; }
    if (interfaceBloqueada()) return;
    ev.preventDefault();
    mostrarAjudaAtalhos();
  }
});

function renderPainelHistorico(painel) {
  clearTimeout(temporizadorBuscaHistorico);
  temporizadorBuscaHistorico = null;
  const foco = capturarFoco(painel);
  limpar(painel);
  const hist = estado.avancado.historico || { planos: [], selecionado: null, plano: null, carregando: false, erro: null };
  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Histórico de planos'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'Todos os planos ficam guardados neste computador, com o estado da aplicação, validação e abertura. Escolhe um para ver os detalhes.'))));
  painel.append(blocoGestaoHistorico(hist, painel));

  const esquerda = h('div', { class: 'historico-lista' });
  if (!hist.planos.length) {
    esquerda.append(h('p', { class: 'estado-vazio' }, 'Ainda não há planos guardados. Quando preparares um ficheiro no Início, ele aparece aqui.'));
  } else {
    for (const p of hist.planos) {
      const nome = p.nome_ficheiro || 'Ficheiro sem nome';
      const btn = h('button', {
        class: 'plano-linha', type: 'button', 'aria-pressed': hist.selecionado === p.plano_id ? 'true' : 'false',
        'aria-label': `Ver plano de ${nome}`, dataset: { focoRender: `historico-plano-${p.plano_id}` },
      },
        h('span', { class: 'plano-linha-nome', 'data-i18n-ignore': '' }, nome),
        h('span', { class: 'plano-linha-badges' }, badgesPlanoResumo(p)),
        h('span', { class: 'plano-linha-meta' },
          `${rotuloObjetivo(p.objetivo || '—')} · bico ${fmtNum(Number(p.bico_mm || 0), 2)} mm · ${fmtDataHora(p.atualizado_em || p.criado_em)}`));
      btn.addEventListener('click', () => selecionarPlanoHistorico(p.plano_id, painel));
      esquerda.append(btn);
    }
  }

  const direita = h('div', { class: 'historico-detalhe', id: 'historico-detalhe', tabindex: '-1' });
  if (hist.carregando) {
    direita.append(h('div', { class: 'carregando-caixa', style: { margin: '16px auto' } }, h('span', { class: 'spinner', 'aria-hidden': 'true' }), h('p', {}, 'A carregar o plano…')));
  } else if (hist.erro) {
    const d = diagnosticarErro(hist.erro, { contexto: 'historico' });
    direita.append(h('div', { class: 'painel-aviso', role: 'alert' },
      h('strong', {}, d.titulo), h('p', {}, d.texto)));
    if (hist.selecionado) {
      const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Tentar de novo');
      btn.addEventListener('click', () => selecionarPlanoHistorico(hist.selecionado, painel));
      direita.append(h('div', { class: 'acoes' }, btn));
    }
  } else if (!hist.plano) {
    direita.append(h('p', { class: 'estado-vazio' }, 'Escolhe um plano da lista para veres as diferenças, a validação e o estado.'));
  } else {
    const p = hist.plano;
    const iaBloco = blocoSugestoesIA(p, painel);
    if (iaBloco) direita.append(iaBloco);
    const nome = (p.analise && p.analise.ficheiro && p.analise.ficheiro.nome) || (p.ficheiro_original && p.ficheiro_original.nome) || 'Ficheiro sem nome';
    direita.append(
      h('h4', {}, String(nome)),
      h('div', { class: 'plano-linha-badges' }, badgesPlanoResumo({
        tipo: p.tipo, aplicado: Boolean(p.aplicado_em), validado: Boolean(p.validacao && p.validacao.valido === true),
        aberto: Boolean(p.aberto_em), pode_aplicar: p.pode_aplicar,
      })));
    const opcoes = p.opcoes || {};
    direita.append(h('div', { class: 'ficha' },
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Estado'), h('p', { class: 'ficha-valor' },
        p.aplicado_em ? (podeAbrirPlano(p) ? 'Aplicado e validado' : 'Aplicado; validação pendente') : (p.pode_aplicar ? 'Pronto a aplicar' : 'Bloqueado'))),
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Objetivo'), h('p', { class: 'ficha-valor' }, rotuloObjetivo(opcoes.objetivo || '—'))),
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Bico'), h('p', { class: 'ficha-valor' }, `${fmtNum(Number(opcoes.bico_mm || 0), 2)} mm`)),
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Criado'), h('p', { class: 'ficha-valor' }, fmtDataHora(p.criado_em))),
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Atualizado'), h('p', { class: 'ficha-valor' }, fmtDataHora(p.atualizado_em))),
      h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Plano'), h('p', { class: 'ficha-valor' }, String(p.plano_id || '').slice(0, 8) + '…'))));

    if (!p.aplicado_em) {
      direita.append(h('p', { class: 'nota', style: { marginBottom: '10px' } },
        p.pode_aplicar
          ? 'Este plano ainda não foi aplicado. Para criares o ficheiro, volta ao Início e revê uma proposta nova.'
          : 'Este plano tem bloqueios e não pode ser aplicado. Volta ao Início para revê-lo depois de corrigires o que está assinalado.'));
    }
    const blocos = Array.isArray(p.bloqueios) ? p.bloqueios : [];
    if (blocos.length) {
      direita.append(h('div', { class: 'aviso-inline erro' },
        h('strong', {}, plural(blocos.length, 'bloqueio', 'bloqueios')),
        h('ul', { class: 'lista-simples' }, blocos.map((b) => h('li', {}, limparMensagem((b && (b.titulo || b.codigo)) || '') + ' — ' + limparMensagem((b && b.mensagem) || ''))))));
    }
    direita.append(h('h5', {}, 'Diferenças'));
    direita.append(construirTabelaDiff(p, { curta: true }));
    direita.append(h('h5', {}, 'Validação'));
    direita.append(blocoValidacaoHistorico(p));

    const caminhoPasta = p.pasta_saida || p.saida_3mf || '';
    const btnPasta = h('button', {
      class: 'btn btn-secundario btn-pequeno', type: 'button',
      disabled: !p.aplicado_em,
      title: p.aplicado_em ? '' : 'Ainda não há uma pasta de saída para este plano.',
    }, 'Abrir pasta');
    const abrirPasta = () => abrirPastaDePlano(p.plano_id, caminhoPasta, btnPasta, abrirPasta);
    btnPasta.addEventListener('click', abrirPasta);

    const acoes = h('div', { class: 'historico-acoes' }, btnPasta);
    const baseRel = `/api/planos/${encodeURIComponent(p.plano_id)}`;
    acoes.append(h('a', { class: 'btn btn-secundario btn-pequeno', href: `${baseRel}/relatorio.html`, target: '_blank', rel: 'noopener' }, 'Relatório HTML'));
    acoes.append(h('a', { class: 'btn btn-secundario btn-pequeno', href: `${baseRel}/relatorio.pdf`, target: '_blank', rel: 'noopener' }, 'Relatório PDF'));
    if (p.aplicado_em && !(p.validacao && p.validacao.valido === true)) {
      const btnValidar = h('button', { class: 'btn btn-primario btn-pequeno', type: 'button' }, p.validacao ? 'Validar outra vez' : 'Validar ficheiro');
      btnValidar.addEventListener('click', () => validarPlanoHistorico(p, painel));
      acoes.append(btnValidar);
    }
    const podeAbrir = podeAbrirPlano(p);
    const btnAbrir = h('button', {
      class: `btn btn-pequeno ${podeAbrir ? 'btn-primario' : 'btn-secundario'}`, type: 'button',
      disabled: !podeAbrir,
      title: podeAbrir ? '' : 'Só abre depois de uma validação válida do mesmo ficheiro.',
    }, 'Abrir no slicer');
    btnAbrir.addEventListener('click', () => abrirPlanoHistorico(p, painel));
    acoes.append(btnAbrir);
    direita.append(acoes);
    if (!podeAbrir) direita.append(h('p', { class: 'ajuda' }, '«Abrir no slicer» só fica disponível depois de uma validação válida do mesmo ficheiro.'));
  }
  painel.append(h('div', { class: 'historico' }, esquerda, direita));
  if (foco) restaurarFoco(foco, '#hist-busca');
}

function atualizarPlanoNoHistorico(planoAtualizado, painel) {
  if (!planoAtualizado) return;
  const hist = estado.avancado.historico;
  if (!hist) return;
  hist.plano = planoAtualizado;
  const idx = hist.planos.findIndex((p) => p.plano_id === planoAtualizado.plano_id);
  if (idx >= 0) {
    const antigo = hist.planos[idx];
    hist.planos[idx] = {
      ...antigo,
      aplicado: Boolean(planoAtualizado.aplicado_em),
      validado: Boolean(planoAtualizado.validacao && planoAtualizado.validacao.valido === true),
      aberto: Boolean(planoAtualizado.aberto_em),
      pode_aplicar: Boolean(planoAtualizado.pode_aplicar),
      ia: planoAtualizado.ia && planoAtualizado.ia.estado ? planoAtualizado.ia.estado : antigo.ia,
    };
  }
  renderPainelHistorico(painel);
}

async function validarPlanoHistorico(plano, painel) {
  if (!plano || !plano.aplicado_em || estado.avancado.ligacoesTrabalhando) return;
  ocupado(true, 'A validar o ficheiro e a fatiar uma cópia de teste…');
  let erro = null;
  let dados = null;
  try {
    dados = await api('POST', '/api/validar', { plano_id: plano.plano_id });
  } catch (e) {
    erro = e;
  }
  ocupado(false);
  if (erro) {
    mostrarErro(erro, { contexto: 'validar', tentar: () => validarPlanoHistorico(plano, painel) });
    return;
  }
  const v = (dados && dados.validacao) || null;
  const novoPlano = (dados && dados.plano) || { ...plano, validacao: v };
  atualizarPlanoNoHistorico(novoPlano, painel);
  if (v && v.valido === true) {
    toast('Validação concluída com sucesso. O ficheiro já pode ser aberto no slicer.');
    return;
  }
  const semSlicer = validacaoSemSlicer(v);
  if (semSlicer) {
    mostrarErro(Object.assign(new Error('Sem slicer'), { codigo: 'sem-slicer-next' }), {
      contexto: 'validar', tentar: () => validarPlanoHistorico(novoPlano, painel), avancadoAba: 'maquina',
      titulo: 'Sem slicer não consigo validar',
      texto: 'O ficheiro novo foi criado, mas não foi possível validar o fatiamento sem o slicer. Por segurança, não abri o slicer. Indica o caminho em Avançado > Máquina e tenta validar outra vez.',
      mostrarAvancado: true,
    });
  } else {
    const est = (v && v.estrutural) || {};
    const fat = (v && v.fatiamento) || {};
    const detalhe = Array.isArray(est.erros) && est.erros.length ? limparMensagem(est.erros[0]) : limparMensagem(fat.mensagem || 'O fatiamento de teste não passou.');
    mostrarErro(Object.assign(new Error(detalhe), { codigo: 'validacao-fatiamento-falhou' }), {
      contexto: 'validar', tentar: () => validarPlanoHistorico(novoPlano, painel),
      titulo: 'A validação não passou',
      texto: 'O ficheiro novo foi criado, mas a validação não passou. Por segurança, não abri o slicer. Vê os detalhes no histórico; podes tentar validar outra vez.',
      icone: 'aviso',
    });
  }
}

async function abrirPlanoHistorico(plano, painel) {
  if (!podeAbrirPlano(plano)) return;
  ocupado(true, 'A abrir o slicer com o ficheiro validado…');
  let erro = null;
  let dados = null;
  try {
    dados = await api('POST', '/api/abrir', { plano_id: plano.plano_id });
  } catch (e) {
    erro = e;
  }
  ocupado(false);
  if (erro) {
    try {
      const atual = await api('GET', `/api/planos/${encodeURIComponent(plano.plano_id)}`);
      atualizarPlanoNoHistorico(atual.plano, painel);
    } catch (e) { /* mantém os detalhes */ }
    mostrarErro(erro, { contexto: 'abrir', tentar: () => abrirPlanoHistorico(plano, painel) });
    return;
  }
  const novoPlano = (dados && dados.plano) || { ...plano, aberto_em: new Date().toISOString() };
  atualizarPlanoNoHistorico(novoPlano, painel);
  toast((dados && dados.abertura_estrutural)
    ? 'slicer aberto com o ficheiro preparado. A validação estrutural passou e o fatiamento de teste foi evitado por segurança. Nada foi impresso.'
    : 'slicer aberto com o ficheiro validado. Nada foi impresso.');
}

/* ---------- Avançado: dados ---------- */

function juntarCaminho(base, sub) {
  const b = String(base || '');
  if (!b) return '';
  const separador = b.includes('\\') ? '\\' : '/';
  return b.replace(/[\\/]+$/, '') + separador + String(sub).replace(/^[\\/]+/, '');
}

async function carregarPainelDados(painel) {
  const token = iniciarCargaAba('dados');
  mostrarCarregandoPainel(painel, 'A carregar os caminhos e o manifesto de escritas…');
  try {
    const [saude, escritas, migracao, urlLocalResp, assistenteResp] = await Promise.all([
      api('GET', '/api/saude'),
      api('GET', '/api/escritas'),
      api('GET', '/api/migracao'),
      api('GET', '/api/url-local').catch(() => ({})),
      api('GET', '/api/assistente').catch(() => ({})),
    ]);
    if (!cargaAbaValida('dados', token)) return;
    estado.saude = saude;
    estado.migracao = (migracao && migracao.migracao) || {};
    estado.avancado.dados = { saude, escritas, migracao: estado.migracao, urlLocal: urlLocalResp, assistente: assistenteResp };
    estado.avancado.dadosErro = null;
    estado.avancado.carregados.dados = true;
    renderPainelDados(painel);
  } catch (e) {
    if (!cargaAbaValida('dados', token)) return;
    estado.avancado.dadosErro = e;
    mostrarErroNoPainel(painel, e, 'dados', () => carregarPainelDados(painel));
  }
}

function blocoMigracaoDados(m) {
  if (!m || typeof m !== 'object' || !Object.keys(m).length) {
    return h('div', { class: 'migracao-caixa' }, h('p', {}, 'Ainda não há informação de migração.'));
  }
  if (m.modo === 'migracao') {
    const caixa = h('div', { class: 'migracao-caixa ok' });
    caixa.append(h('p', {}, h('strong', {}, textoSobreMigracao())));
    caixa.append(h('p', {}, `Origem: ${m.origem || '—'}${m.origem_tipo ? ' (' + m.origem_tipo + ')' : ''}.`));
    const linhas = [];
    if (m.slots !== undefined) linhas.push(`Slots importados: ${m.slots}`);
    if (m.calibracoes !== undefined) linhas.push(`Calibrações importadas: ${m.calibracoes}${m.calibracoes_ligadas_a_bobina ? ` (${m.calibracoes_ligadas_a_bobina} ligadas à bobina na migração)` : ''}`);
    if (m.regras_copiadas !== undefined) linhas.push(`Regras copiadas: ${m.regras_copiadas ? 'sim' : 'não'}`);
    if (m.ia) {
      const partes = [];
      partes.push(m.ia.config ? 'configuração copiada' : 'sem configuração');
      partes.push(m.ia.chave ? 'chave protegida copiada' : 'sem chave');
      if (m.ia.fornecedor_convertido) partes.push(`fornecedor antigo convertido (${m.ia.fornecedor_convertido})`);
      linhas.push(`IA: ${partes.join('; ')}`);
    }
    if (m.historico) {
      const hist = m.historico;
      linhas.push(`Histórico: ${hist.copiado ? `${plural(Number(hist.planos || 0), 'plano copiado', 'planos copiados')}${Array.isArray(hist.pastas) && hist.pastas.length ? ' (' + hist.pastas.join(', ') + ')' : ''}` : 'não copiado'}`);
    }
    if (m.atualizado_em) linhas.push(`Relatório atualizado em ${fmtDataHora(m.atualizado_em)}.`);
    if (linhas.length) caixa.append(h('ul', {}, linhas.map((l) => h('li', {}, l))));
    return caixa;
  }
  if (m.modo === 'dados-existentes') {
    const caixa = h('div', { class: 'migracao-caixa' });
    caixa.append(h('p', {}, 'A pasta de dados já existia; não foi importada nenhuma configuração antiga.'));
    if (Array.isArray(m.ficheiros) && m.ficheiros.length) caixa.append(h('p', {}, `Ficheiros presentes: ${m.ficheiros.join(', ')}.`));
    if (m.atualizacao_calibracoes) caixa.append(h('p', {}, 'As calibrações antigas foram convertidas para o formato atual e ligadas à bobina, quando possível.'));
    if (m.atualizado_em) caixa.append(h('p', {}, `Relatório atualizado em ${fmtDataHora(m.atualizado_em)}.`));
    return caixa;
  }
  if (m.modo === 'vazio') {
    const caixa = h('div', { class: 'migracao-caixa aviso' });
    caixa.append(h('p', {}, 'Não foi encontrada uma pasta de dados antiga nem a cópia de configuração incluída.'));
    if (m.erro) caixa.append(h('p', {}, limparMensagem(m.erro)));
    return caixa;
  }
  return h('div', { class: 'migracao-caixa' }, h('p', {}, `Estado da migração: ${String(m.modo || 'sem informação')}.`));
}

function renderPainelDados(painel) {
  limpar(painel);
  const data = estado.avancado.dados;
  if (!data) {
    mostrarErroNoPainel(painel, estado.avancado.dadosErro || new Error('Ainda não consegui carregar os dados.'), 'dados', () => carregarPainelDados(painel));
    return;
  }
  const saude = data.saude || {};
  const dadosDir = String(saude.dados_dir || '');
  const urlLocal = String((data.urlLocal && data.urlLocal.url_local) || '');
  const escritas = data.escritas || {};
  const manifesto = escritas.manifesto || {};
  const migracao = data.migracao || {};

  painel.append(
    h('div', { class: 'aba-cabeca' },
      h('div', {},
        h('h3', {}, 'Dados e privacidade'),
        h('p', { class: 'aba-ajuda', style: { marginBottom: '0' } }, 'Vê onde ficam os teus dados e exatamente o que o programa escreve. Tudo o que é do utilizador fica dentro da pasta de dados, ao lado do programa.'))));

  const listaCaminhos = h('div', { class: 'caminhos-lista' });
  const linhas = [
    ['Pasta de dados', dadosDir],
    ['Saídas (3MF novos)', saude.saidas_dir || juntarCaminho(saude.programa_dir || dadosDir, 'saidas')],
    ['Planos', juntarCaminho(dadosDir, 'planos')],
    ['Validações', juntarCaminho(dadosDir, 'validacoes')],
    ['Cache', saude.cache_dir || juntarCaminho(dadosDir, 'cache')],
    ['Backups', saude.backups_dir || juntarCaminho(dadosDir, 'backups')],
    ['Logs', saude.logs_dir || juntarCaminho(dadosDir, 'logs')],
    ['Pasta do programa', saude.programa_dir || '—'],
  ];
  for (const [rotulo, valor] of linhas) {
    listaCaminhos.append(h('div', { class: 'caminho-item' },
      h('span', { class: 'caminho-rotulo' }, rotulo),
      h('code', { class: 'caminho' }, String(valor || '—'))));
  }
  const btnPasta = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-dados-abrir' }, 'Abrir pasta de dados');
  const btnSaidas = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-saidas-abrir' }, 'Abrir pasta de saídas');
  const abrirPastaSaidas = async () => {
    if (btnSaidas.disabled) return;
    btnSaidas.disabled = true;
    btnSaidas.setAttribute('aria-busy', 'true');
    try {
      await api('POST', '/api/abrir-pasta', { tipo: 'saidas' });
      toast('Pasta de saídas aberta.');
    } catch (e) {
      mostrarErro(e, { contexto: 'abrir-pasta', caminho: saude.saidas_dir || '', tentar: abrirPastaSaidas });
    } finally {
      if (btnSaidas.isConnected) { btnSaidas.disabled = false; btnSaidas.removeAttribute('aria-busy'); }
    }
  };
  btnSaidas.addEventListener('click', abrirPastaSaidas);
  const abrirPastaDados = async () => {
    if (btnPasta.disabled) return;
    btnPasta.disabled = true;
    btnPasta.setAttribute('aria-busy', 'true');
    try {
      await api('POST', '/api/abrir-pasta', { tipo: 'dados' });
      toast('Pasta de dados aberta.');
    } catch (e) {
      mostrarErro(e, { contexto: 'abrir-pasta', caminho: dadosDir, tentar: abrirPastaDados });
    } finally {
      if (btnPasta.isConnected) { btnPasta.disabled = false; btnPasta.removeAttribute('aria-busy'); }
    }
  };
  btnPasta.addEventListener('click', abrirPastaDados);
  if (urlLocal) {
    const btnCopiarUrl = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'btn-copiar-url-local' }, 'Copiar endereço');
    btnCopiarUrl.addEventListener('click', async () => {
      try {
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(urlLocal);
          toast('Endereço local copiado.', 'ok', 3500);
        } else {
          toast('Não consegui copiar automaticamente; seleciona o endereço à mão.', 'aviso', 4500);
        }
      } catch (e) {
        toast('Não consegui copiar automaticamente; seleciona o endereço à mão.', 'aviso', 4500);
      }
    });
    painel.append(h('section', { class: 'dados-secao' },
      h('h4', {}, 'Endereço local desta janela'),
      h('p', { class: 'aba-ajuda' }, 'Se a janela não abrir noutro browser, copia este endereço para o Edge, Chrome ou Firefox. É a mesma sessão; o endereço contém o token de acesso e não deve ser partilhado.'),
    h('div', { class: 'caminho-item' }, h('code', { class: 'caminho quebrado', id: 'url-local-atual' }, urlLocal)),
      h('div', { class: 'operacao-linha' }, btnCopiarUrl)));
  }
  painel.append(h('section', { class: 'dados-secao' },
    h('h4', {}, 'Onde ficam os teus dados'),
    listaCaminhos,
    h('div', { class: 'operacao-linha' }, btnPasta, btnSaidas)));

  const dentro = Array.isArray(manifesto.dentro) ? manifesto.dentro : [];
  const fora = Array.isArray(manifesto.fora) ? manifesto.fora : [];
  const blocoDentro = h('div', { class: 'manifesto-bloco' },
    h('h5', {}, 'Dentro da pasta de dados'),
    dentro.length
      ? h('ul', { class: 'manifesto-lista' }, dentro.map((x) => h('li', { class: 'manifesto-item' },
        h('strong', {}, String(x.pasta || '—')),
        h('span', {}, String(x.conteudo || '')))))
      : h('p', { class: 'nota' }, 'Sem informação.'));
  const blocoFora = h('div', { class: 'manifesto-bloco' },
    h('h5', {}, 'Fora da pasta de dados'),
    fora.length
      ? h('ul', { class: 'manifesto-lista' }, fora.map((x) => h('li', { class: 'manifesto-item' },
        h('strong', {}, String(x.quem || '—')),
        h('span', { class: 'quebrado' }, String(x.caminho || '')),
        x.quando ? h('span', {}, `Quando: ${x.quando}`) : null,
        x.motivo ? h('span', {}, `Porquê: ${x.motivo}`) : null)))
      : h('p', { class: 'nota' }, 'Sem informação.'));
  painel.append(h('section', { class: 'dados-secao' },
    h('h4', {}, 'O que o programa escreve'),
    h('p', { class: 'aba-ajuda', style: { marginBottom: '8px' } }, 'Dentro da pasta de dados fica tudo o que é configuração e histórico. Fora dela, só os ficheiros de ligação que confirmares em Ligações e o que o Slicer ou o browser escreverem por conta própria.'),
    h('div', { class: 'manifesto-grelha' }, blocoDentro, blocoFora),
    manifesto.nota ? h('p', { class: 'manifesto-nota' }, String(manifesto.nota)) : null,
    manifesto.dados_dir ? h('p', { class: 'manifesto-nota' }, 'Pasta de dados do manifesto: ', h('code', {}, String(manifesto.dados_dir))) : null));

  painel.append(h('section', { class: 'dados-secao' },
    h('h4', {}, 'Migração de dados'),
    blocoMigracaoDados(migracao),
    h('p', { class: 'manifesto-nota' }, 'A migração nunca altera a pasta de origem. Logs, tokens, cache e perfis do Slicer não são importados.')));

  /* Atualizações (0.9.0 Fase 2): verificação só de leitura da API oficial do
     GitHub; sem telemetria. O utilizador pode desligar no arranque. */
  const assist = (data.assistente && data.assistente.assistente) || (estado.assistente && estado.assistente.assistente) || {};
  const chkAtualizacoes = h('input', {
    type: 'checkbox', id: 'chk-atualizacoes-iniciar',
    checked: assist.verificar_atualizacoes !== false,
  });
  chkAtualizacoes.addEventListener('change', async () => {
    try {
      const r = await api('POST', '/api/atualizacoes/ao-iniciar', { ativar: chkAtualizacoes.checked });
      if (r && r.ok) {
        if (estado.assistente && estado.assistente.assistente) estado.assistente.assistente.verificar_atualizacoes = chkAtualizacoes.checked;
        toast(chkAtualizacoes.checked ? 'Verificação de atualizações ao iniciar ligada.' : 'Verificação de atualizações ao iniciar desligada.', 'ok', 3500);
      }
    } catch (e) {
      toast('Não foi possível guardar a preferência.', 'aviso', 4000);
    }
  });
  const resultadoAtualizacao = h('p', { class: 'manifesto-nota', id: 'atualizacoes-resultado' }, '');
  const btnProcurar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-procurar-atualizacoes' }, 'Procurar atualizações');
  btnProcurar.addEventListener('click', async () => {
    if (btnProcurar.disabled) return;
    btnProcurar.disabled = true;
    resultadoAtualizacao.textContent = 'A procurar atualizações no GitHub…';
    try {
      const r = await api('GET', '/api/atualizacoes', undefined, undefined, { timeoutMs: 20000 });
      const info = (r && r.atualizacoes) || {};
      estado.atualizacoes = info;
      if (!info.ok) {
        resultadoAtualizacao.textContent = info.mensagem || 'Sem ligação ao GitHub. O programa continua a funcionar offline.';
      } else if (_haAtualizacao(info)) {
        resultadoAtualizacao.textContent = `Há uma versão nova: PrintPilot ${info.mais_recente}. ${info.resumo || ''}`;
        mostrarBarraAtualizacao(info);
      } else {
        resultadoAtualizacao.textContent = `Já tens a versão mais recente (${info.versao_atual || '0.9.2'}).`;
      }
    } catch (e) {
      resultadoAtualizacao.textContent = 'Não foi possível verificar atualizações agora. Tenta novamente mais tarde.';
    } finally {
      if (btnProcurar.isConnected) btnProcurar.disabled = false;
    }
  });
  painel.append(h('section', { class: 'dados-secao dados-atualizacao' },
    h('h4', {}, 'Atualizações'),
    h('p', { class: 'aba-ajuda' }, 'A verificação é só de leitura: consulta a API oficial de Releases do GitHub e não envia dados do utilizador nem telemetria. As tuas definições, bobinas e histórico ficam preservados na pasta do utilizador quando substituíres a pasta antiga do programa pela nova.'),
    h('div', { class: 'operacao-linha' }, btnProcurar, resultadoAtualizacao),
    h('label', { class: 'campo-check', style: { marginTop: '8px', display: 'flex', alignItems: 'flex-start', gap: '8px' } },
      chkAtualizacoes,
      h('span', {}, 'Verificar atualizações ao iniciar (desliga para uso 100% offline)'))));

  /* Diagnóstico para suporte (0.9.0 Fase 2). */
  const resultadoDiag = h('p', { class: 'manifesto-nota', id: 'diagnostico-resultado' }, '');
  const btnDiag = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-exportar-diagnostico' }, 'Exportar diagnóstico para suporte');
  btnDiag.addEventListener('click', async () => {
    if (btnDiag.disabled) return;
    btnDiag.disabled = true;
    resultadoDiag.textContent = 'A preparar o diagnóstico…';
    try {
      const r = await api('POST', '/api/diagnostico/exportar', {}, undefined, { timeoutMs: 60000 });
      if (r && r.ok) {
        resultadoDiag.textContent = `${r.mensagem || 'Diagnóstico exportado.'} Pasta interna do PrintPilot (nunca Downloads). Ficheiro: ${r.ficheiro || ''}`;
        if (r.pasta) {
          const btnAbrir = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Abrir pasta');
          btnAbrir.addEventListener('click', async () => {
            try { await api('POST', '/api/abrir-pasta', { tipo: 'diagnostico', pasta: r.pasta }); }
            catch (e) { toast('Não consegui abrir a pasta.', 'aviso', 3500); }
          });
          resultadoDiag.append(' ', btnAbrir);
        }
      } else {
        resultadoDiag.textContent = (r && r.mensagem) || 'Não foi possível exportar o diagnóstico.';
      }
    } catch (e) {
      resultadoDiag.textContent = 'Não foi possível exportar o diagnóstico agora.';
    } finally {
      if (btnDiag.isConnected) btnDiag.disabled = false;
    }
  });
  painel.append(h('section', { class: 'dados-secao dados-diagnostico' },
    h('h4', {}, 'Diagnóstico para suporte'),
    h('p', { class: 'aba-ajuda' }, 'Gera um único ficheiro de texto pronto a enviar para reportar um bug. O relatório é guardado apenas na pasta interna do PrintPilot (dados/diagnosticos), nunca em Downloads. Antes de gravar, remove tokens e chaves e substitui o nome de utilizador por <utilizador> nos caminhos; nunca inclui ficheiros 3MF, modelos nem dados pessoais.'),
    h('div', { class: 'operacao-linha' }, btnDiag, resultadoDiag)));

  /* Exportar/importar definições (v0.9.1 Fase 2): um único JSON portátil,
     sem chaves de IA nem histórico. A importação valida tudo no servidor
     (fail-closed), faz backup automático e só depois aplica. */
  const resultadoDefs = h('p', { class: 'manifesto-nota', id: 'definicoes-resultado', role: 'status', 'aria-live': 'polite' }, '');
  const inputImportar = h('input', {
    type: 'file', id: 'input-importar-definicoes', accept: '.json,application/json',
    class: 'oculto', tabindex: '-1', 'aria-hidden': 'true',
  });
  const btnExportarDefs = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-exportar-definicoes' }, 'Exportar definições');
  const btnImportarDefs = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-importar-definicoes' }, 'Importar definições');
  btnExportarDefs.addEventListener('click', async () => {
    if (btnExportarDefs.disabled) return;
    btnExportarDefs.disabled = true;
    btnExportarDefs.setAttribute('aria-busy', 'true');
    resultadoDefs.textContent = 'A preparar o ficheiro de definições…';
    try {
      const r = await api('POST', '/api/definicoes/exportar', {}, undefined, { timeoutMs: 30000 });
      if (r && r.ok) {
        resultadoDefs.textContent = '';
        resultadoDefs.append('Definições exportadas. O ficheiro não contém chaves nem histórico de 3MF. ', h('span', { class: 'caminho' }, String(r.ficheiro || '')));
        if (r.pasta) {
          const btnAbrir = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Abrir pasta');
          btnAbrir.addEventListener('click', async () => {
            try { await api('POST', '/api/abrir-pasta', { tipo: 'definicoes', pasta: r.pasta }); }
            catch (e) { toast('Não consegui abrir a pasta.', 'aviso', 3500); }
          });
          resultadoDefs.append(' ', btnAbrir);
        }
      } else {
        resultadoDefs.textContent = (r && r.mensagem) || 'Não foi possível exportar as definições.';
      }
    } catch (e) {
      resultadoDefs.textContent = limparMensagem(e && e.message) || 'Não foi possível exportar as definições.';
    } finally {
      if (btnExportarDefs.isConnected) { btnExportarDefs.disabled = false; btnExportarDefs.removeAttribute('aria-busy'); }
    }
  });
  btnImportarDefs.addEventListener('click', () => {
    try { inputImportar.value = ''; inputImportar.click(); }
    catch (e) { toast('Não consegui abrir o seletor de ficheiros.', 'aviso', 3500); }
  });
  inputImportar.addEventListener('change', async () => {
    const ficheiro = inputImportar.files && inputImportar.files[0];
    if (!ficheiro) return;
    if (ficheiro.size > 2 * 1024 * 1024) {
      resultadoDefs.textContent = 'O ficheiro é demasiado grande (máximo 2 MB). Nada foi alterado.';
      inputImportar.value = '';
      return;
    }
    let texto = '';
    try {
      texto = await ficheiro.text();
    } catch (e) {
      resultadoDefs.textContent = 'Não consegui ler o ficheiro escolhido. Nada foi alterado.';
      inputImportar.value = '';
      return;
    }
    let documento = null;
    try {
      documento = JSON.parse(texto);
    } catch (e) {
      resultadoDefs.textContent = 'O ficheiro não contém JSON válido. Nada foi alterado.';
      inputImportar.value = '';
      return;
    }
    if (!documento || typeof documento !== 'object' || Array.isArray(documento)) {
      resultadoDefs.textContent = 'O ficheiro não tem o formato de um export de definições do PrintPilot. Nada foi alterado.';
      inputImportar.value = '';
      return;
    }
    const confirmado = await pedirConfirmacao({
      titulo: 'Importar definições?',
      paragrafos: [
        'As definições do ficheiro vão substituir os slots, o assistente, as calibrações, os presets de trabalho e as regras que tens agora.',
        'Antes de alterar, o PrintPilot grava um backup automático em dados > backups > definicoes. O histórico de 3MF, os planos e as chaves de IA não são tocados.',
      ],
      confirmar: 'Importar definições', cancelar: 'Cancelar', icone: 'aviso',
    });
    if (!confirmado) { inputImportar.value = ''; return; }
    btnImportarDefs.disabled = true;
    btnImportarDefs.setAttribute('aria-busy', 'true');
    resultadoDefs.textContent = 'A validar e importar as definições…';
    try {
      const r = await api('POST', '/api/definicoes/importar', { documento }, undefined, { timeoutMs: 60000 });
      if (r && r.ok) {
        estado.aparencia = aplicarAparenciaLocal(r.aparencia || {});
        for (const k of Object.keys(estado.avancado.carregados)) estado.avancado.carregados[k] = false;
        estado.avancado.slotsDraft = null;
        estado.lateralCoresSlicer = null;
        toast('Definições importadas. A interface vai ser atualizada com as novas preferências.');
        await carregarInicial();
      } else {
        resultadoDefs.textContent = (r && r.mensagem) || 'Não foi possível importar as definições. Nada foi alterado.';
      }
    } catch (e) {
      resultadoDefs.textContent = limparMensagem(e && e.message) || 'Não foi possível importar as definições. Nada foi alterado.';
      toast('A importação não foi concluída. Nada foi alterado.', 'erro', 4500);
    } finally {
      inputImportar.value = '';
      if (btnImportarDefs.isConnected) { btnImportarDefs.disabled = false; btnImportarDefs.removeAttribute('aria-busy'); }
    }
  });
  painel.append(h('section', { class: 'dados-secao dados-definicoes', id: 'dados-definicoes' },
    h('h4', {}, 'Definições do utilizador'),
    h('p', { class: 'aba-ajuda' }, 'Exporta ou importa num único ficheiro JSON os slots, o assistente, as calibrações, os presets de trabalho e as regras. O ficheiro nunca inclui chaves de IA, tokens, logs nem histórico de 3MF. A importação valida tudo antes de aplicar e grava primeiro um backup automático.'),
    h('div', { class: 'operacao-linha' }, btnExportarDefs, btnImportarDefs, inputImportar, resultadoDefs)));

  /* Aparência (v0.9.1 Fase 1): tema claro/escuro e cor de destaque. */
  const apAtual = aparenciaNormalizada(estado.aparencia);
  const selTema = h('select', { id: 'av-tema' },
    h('option', { value: 'claro', selected: apAtual.tema === 'claro' }, 'Claro'),
    h('option', { value: 'escuro', selected: apAtual.tema === 'escuro' }, 'Escuro'));
  selTema.addEventListener('change', () => {
    if (TEMAS_APARENCIA.includes(selTema.value)) guardarAparencia({ tema: selTema.value });
  });
  const coresAv = h('div', { class: 'lateral-acoes', role: 'group', 'aria-label': 'Cor de destaque' },
    CORES_DESTAQUE.map((cor) => {
      const b = h('button', {
        class: 'btn btn-secundario btn-pequeno cor-opcao-av', type: 'button',
        'data-cor-opcao': cor, 'aria-pressed': apAtual.cor_destaque === cor ? 'true' : 'false',
      },
        corChip(cor === 'verde' ? '#0e8a5f' : (cor === 'azul' ? '#1a6fc9' : '#d15c0f')),
        NOMES_CORES_DESTAQUE[cor]);
      b.addEventListener('click', () => {
        if (CORES_DESTAQUE.includes(cor)) guardarAparencia({ cor_destaque: cor });
      });
      return b;
    }));
  painel.append(h('section', { class: 'dados-secao dados-aparencia', id: 'dados-aparencia' },
    h('h4', {}, 'Aparência'),
    h('p', { class: 'aba-ajuda' }, 'Escolhe o tema e a cor de destaque. A preferência fica guardada em assistente.json e é aplicada logo no arranque, sem piscar.'),
    h('div', { class: 'form-grelha dois' },
      h('div', { class: 'campo' },
        h('label', { for: 'av-tema' }, 'Tema'),
        selTema),
      h('div', { class: 'campo' },
        h('label', {}, 'Cor de destaque'),
        coresAv))));
}

/* ---------- Pedidos de confirmação por MCP ---------- */

let temporizadorPoll = null;
let pollEmCurso = false;

function agendarPoll(ms = 1200) {
  clearTimeout(temporizadorPoll);
  temporizadorPoll = setTimeout(async () => {
    await pollPendentes();
    if (estado.pollAtivo) agendarPoll(1200);
  }, ms);
}

function pararPolling() {
  estado.pollAtivo = false;
  clearTimeout(temporizadorPoll);
  temporizadorPoll = null;
}

async function pollPendentes() {
  if (!estado.pollAtivo || estado.encerrando || pollEmCurso) return;
  if (estado.tela === 'assistente' || estado.tela === 'carregando') return;
  if (estado.pendenteAtual || estado.pendenteDecidindo) return;
  pollEmCurso = true;
  try {
    const resp = await api('GET', '/api/pendentes', undefined, undefined, { timeoutMs: 5000 });
    estado.pendentes = Array.isArray(resp.pendentes) ? resp.pendentes : [];
  } catch (e) {
    /* O polling é discreto: uma falha de rede não interrompe o ecrã atual. */
  } finally {
    pollEmCurso = false;
  }
  talvezAbrirPendente();
}

function talvezAbrirPendente() {
  if (!estado.pollAtivo || estado.encerrando) return;
  if (estado.tela === 'assistente' || estado.tela === 'carregando') return;
  if (estado.pendenteAtual || estado.pendenteDecidindo) return;
  if (interfaceBloqueada()) return;
  const pedido = (estado.pendentes || []).find((p) => p && p.id);
  if (!pedido) return;
  abrirPedidoPendente(pedido);
}

function valorPendente(v) {
  if (v === null || v === undefined || v === '') return '—';
  return fmtValor(v);
}

function tabelaAlteracoesPendentes(alteracoes) {
  const itens = Array.isArray(alteracoes) ? alteracoes : [];
  if (!itens.length) return h('p', { class: 'nota' }, 'O pedido não indica alterações concretas.');
  const nomesCampo = { nome: 'Nome', marca: 'Marca', cor: 'Cor', material: 'Material' };
  return h('div', { class: 'tabela-rolagem mcp-caixa-tabela', tabindex: '0', role: 'region', 'aria-label': 'Alterações propostas pelo assistente' },
    h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Slot'), h('th', {}, 'Campo'), h('th', {}, 'Atual'), h('th', {}, 'Proposto'), h('th', {}, 'Motivo'))),
      h('tbody', {}, itens.map((x) => {
        const a = x && typeof x === 'object' ? x : {};
        const campo = nomesCampo[String(a.campo || '').toLowerCase()] || String(a.campo || '—');
        return h('tr', {},
          h('td', { class: 'cell-nowrap' }, a.slot !== undefined && a.slot !== null ? `Slot ${a.slot}` : '—'),
          h('td', { class: 'cell-nowrap' }, campo),
          h('td', { class: 'valor-atual quebrado' }, valorPendente(a.de)),
          h('td', { class: 'valor-proposto quebrado' }, valorPendente(a.para)),
          h('td', { class: 'motivo-cell quebrado' }, a.motivo ? limparMensagem(a.motivo) : '—'));
      }))));
}

function definirBotoesPendente(decidindo = null) {
  const bRejeitar = $('#btn-pendente-rejeitar');
  const bConfirmar = $('#btn-pendente-confirmar');
  if (bRejeitar) {
    bRejeitar.disabled = Boolean(decidindo);
    bRejeitar.textContent = decidindo === 'rejeitar' ? 'A rejeitar…' : 'Rejeitar';
  }
  if (bConfirmar) {
    bConfirmar.disabled = Boolean(decidindo) || !estado.pendentePodeConfirmar;
    bConfirmar.textContent = decidindo === 'confirmar' ? 'A confirmar…' : 'Confirmar';
  }
}

function erroPendenteInline(texto) {
  const box = $('#pendente-erro');
  if (!box) return;
  limpar(box);
  if (!texto) { box.className = 'aviso-inline erro oculto'; return; }
  box.className = 'aviso-inline erro';
  box.append(h('p', {}, texto));
}

function abrirPedidoPendente(pedido) {
  if (!pedido || !pedido.id || estado.pendenteAtual) return;
  const modal = $('#modal-pendente');
  const caixa = $('#modal-pendente-caixa');
  if (!modal || !caixa) return;
  estado.pendenteAtual = pedido.id;
  estado.pendentePodeConfirmar = false;
  estado.pendenteDecidindo = false;
  const dados = pedido.dados && typeof pedido.dados === 'object' ? pedido.dados : {};
  const tipo = String(pedido.tipo || '');
  limpar(caixa);
  caixa.append(h('div', { class: 'modal-icone aviso', 'aria-hidden': 'true' }, '!'));
  caixa.append(h('h2', { class: 'modal-titulo', id: 'pendente-titulo' }, 'Pedido de um assistente ligado por MCP'));
  let subtitulo = 'Um assistente ligado por MCP pediu a tua confirmação. Nada é confirmado sem o teu clique.';
  if (tipo === 'alterar_slots') subtitulo = 'O assistente quer alterar as tuas bobinas. Vê as diferenças antes de decidires.';
  else if (tipo === 'aplicar') subtitulo = 'O assistente quer criar um ficheiro novo a partir de um plano revisto. Vê os avisos e as alterações antes de decidires.';
  caixa.append(h('p', { class: 'modal-sub' }, subtitulo));
  if (pedido.origem) caixa.append(h('p', { class: 'ajuda', style: { marginTop: '-8px', marginBottom: '12px' } }, `Pedido recebido do assistente (${pedido.origem}).`));
  const corpo = h('div', { id: 'pendente-corpo' });
  caixa.append(corpo);
  caixa.append(h('div', { class: 'aviso-inline erro oculto', id: 'pendente-erro', role: 'alert' }));
  caixa.append(h('p', { class: 'nota-privacidade' }, 'A chave da IA e as calibrações nunca são partilhadas com o assistente.'));
  const bRejeitar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-pendente-rejeitar', 'data-foco': '1' }, 'Rejeitar');
  bRejeitar.addEventListener('click', () => decidirPendente('rejeitar'));
  const bConfirmar = h('button', { class: 'btn btn-primario', type: 'button', id: 'btn-pendente-confirmar', disabled: true }, 'Confirmar');
  bConfirmar.addEventListener('click', () => decidirPendente('confirmar'));
  caixa.append(h('div', { class: 'modal-acoes' }, bRejeitar, bConfirmar));
  modal._cancelar = null;
  modal.dataset.esc = '0';
  abrirModal(modal, { foco: bRejeitar });
  definirBotoesPendente();

  if (tipo === 'alterar_slots') {
    estado.pendentePodeConfirmar = true;
    const avisos = normalizarMensagens(dados.avisos, 'aviso');
    if (avisos.length) {
      corpo.append(h('div', { class: 'aviso-inline aviso', role: 'status' },
        h('strong', {}, 'Avisos do assistente'),
        h('ul', { class: 'lista-simples' }, avisos.map((m) => h('li', {}, m.texto)))));
    }
    corpo.append(tabelaAlteracoesPendentes(dados.alteracoes));
    corpo.append(h('p', { class: 'nota', style: { marginTop: '10px' } }, 'Se confirmares, os slots são guardados com estes valores. As calibrações e a chave da IA não são alteradas.'));
    definirBotoesPendente();
    return;
  }

  if (tipo === 'aplicar') {
    const pid = String(dados.plano_id || '');
    const shaPedido = String(dados.sha256_plano || '');
    mostrarCarregandoPainel(corpo, 'A carregar o plano para poderes revê-lo…');
    (async () => {
      let plano = null;
      let erro = null;
      try {
        const resp = await api('GET', `/api/planos/${encodeURIComponent(pid)}`);
        plano = resp.plano;
      } catch (e) {
        erro = e;
      }
      if (estado.pendenteAtual !== pedido.id) return;
      if (erro || !plano) {
        limpar(corpo);
        const d = diagnosticarErro(erro || new Error('Não consegui carregar o plano.'), { contexto: 'mcp' });
        corpo.append(h('div', { class: 'painel-aviso' },
          h('strong', {}, 'Não consegui carregar o plano'),
          h('p', {}, 'Não consegui obter os detalhes do plano para te mostrar as alterações. Podes rejeitar o pedido; nada será alterado.')));
        const btnTentar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Tentar carregar o plano');
        btnTentar.addEventListener('click', () => {
          const atual = (estado.pendentes || []).find((p) => p.id === pedido.id) || pedido;
          fecharModal(modal);
          estado.pendenteAtual = null;
          estado.pendenteDecidindo = false;
          setTimeout(() => { abrirPedidoPendente(atual); }, 0);
        });
        corpo.append(h('div', { class: 'acoes' }, btnTentar));
        estado.pendentePodeConfirmar = false;
        definirBotoesPendente();
        return;
      }
      renderCorpoPendenteAplicar(corpo, pedido, plano, shaPedido);
    })();
    return;
  }

  limpar(corpo);
  corpo.append(h('div', { class: 'painel-aviso' }, h('strong', {}, 'Tipo de pedido não suportado'), h('p', {}, 'Este pedido não é reconhecido por esta versão. Podes rejeitá-lo; nada será alterado.')));
  estado.pendentePodeConfirmar = false;
  definirBotoesPendente();
}

function renderCorpoPendenteAplicar(corpo, pedido, plano, shaPedido) {
  limpar(corpo);
  const analise = plano.analise || {};
  const opcoes = plano.opcoes || {};
  const nome = (analise.ficheiro && analise.ficheiro.nome) || (plano.ficheiro_original && plano.ficheiro_original.nome) || 'Ficheiro sem nome';
  const shaPlano = String(plano.sha256_plano || '');
  const shaMudou = Boolean(shaPedido && shaPlano && shaPedido !== shaPlano);
  const bloqueios = Array.isArray(plano.bloqueios) ? plano.bloqueios : [];
  const pode = plano.pode_aplicar === true && !bloqueios.length && !shaMudou;
  corpo.append(h('div', { class: 'mcp-resumo' },
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Ficheiro'), h('p', { class: 'ficha-valor' }, String(nome))),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Tipo'), h('p', { class: 'ficha-valor' }, plano.tipo === 'stl' ? 'STL' : '3MF')),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Objetivo'), h('p', { class: 'ficha-valor' }, rotuloObjetivo(opcoes.objetivo || '—'))),
    h('div', { class: 'ficha-item' }, h('p', { class: 'ficha-rotulo' }, 'Bico'), h('p', { class: 'ficha-valor' }, `${fmtNum(Number(opcoes.bico_mm || 0), 2)} mm`))));
  corpo.append(h('p', { class: 'nota', style: { marginBottom: '12px' } },
    'Este pedido só cria o ficheiro novo. A validação e a abertura no slicer são pedidas pelo assistente depois; o Slicer só abre se a validação passar. O original fica intacto.'));

  if (bloqueios.length) {
    const bloco = h('div', { class: 'aviso-inline erro', role: 'status' },
      h('strong', {}, 'Este plano tem bloqueios'),
      h('ul', { class: 'lista-simples' }, bloqueios.map((b) => h('li', {}, limparMensagem((b && (b.titulo || b.codigo)) || 'Bloqueio') + ' — ' + limparMensagem((b && b.mensagem) || '')))));
    corpo.append(bloco);
  }
  if (shaMudou) {
    corpo.append(h('div', { class: 'aviso-inline aviso', role: 'status' },
      h('strong', {}, 'O plano mudou desde que o pedido foi feito'),
      h('p', {}, 'A versão atual do plano já não é a que o assistente reviu. Se confirmares, o pedido será recusado e nada será aplicado. O mais seguro é rejeitar e pedir uma nova proposta ao assistente.'),
      h('p', {}, `Versão revista no pedido: ${shaPedido.slice(0, 12)}… · versão atual: ${shaPlano.slice(0, 12)}…`)));
  }
  if (plano.aplicado_em) {
    corpo.append(h('div', { class: 'aviso-inline aviso', role: 'status' },
      h('strong', {}, 'Este plano já criou um ficheiro'),
      h('p', {}, 'Confirmar este pedido cria outra saída nova. O ficheiro anterior não é alterado.')));
  }

  const avisos = normalizarMensagens(plano.avisos, 'info');
  corpo.append(h('h3', { class: 'modal-secao-titulo', style: { marginTop: '4px' } }, 'Avisos do plano'));
  if (avisos.length) {
    corpo.append(h('ul', { class: 'lista-avisos mcp-aviso-plano' }, avisos.map((m) => h('li', {},
      badge(m.nivel === 'erro' ? 'erro' : (m.nivel === 'info' ? 'info' : 'aviso'), m.nivel === 'info' ? 'info' : (m.nivel === 'erro' ? 'erro' : 'aviso')),
      h('span', {}, m.texto)))));
  } else {
    corpo.append(h('p', { class: 'nota', style: { marginBottom: '10px' } }, 'Sem avisos para este plano.'));
  }

  corpo.append(h('h3', { class: 'modal-secao-titulo', style: { marginTop: '4px' } }, 'Alterações face ao atual'));
  corpo.append(construirTabelaDiff(plano, { curta: true }));
  corpo.append(h('p', { class: 'ajuda', style: { marginTop: '8px' } }, shaPlano ? `Versão do plano: ${shaPlano.slice(0, 12)}…` : ''));
  estado.pendentePodeConfirmar = pode;
  definirBotoesPendente();
}

async function atualizarDadosAposPendente(pedido, resposta) {
  const resultados = await Promise.allSettled([
    api('GET', '/api/slots'),
    api('GET', '/api/calibracoes'),
    api('GET', '/api/planos'),
  ]);
  let extra = '';
  if (resultados[0].status === 'fulfilled') {
    estado.slots = normalizarSlotsLocais(resultados[0].value.slots);
    estado.avancado.slotsDraft = clonarSlotsParaEdicao(estado.slots);
    estado.avancado.slotsSujo = false;
    estado.avancado.precisaAtualizarSlots = false;
    estado.avancado.carregados.slots = true;
    if (estado.avancado.construido) {
      const painel = estado.avancado.paineis.slots;
      renderPainelSlots(painel);
    }
  }
  if (resultados[1].status === 'fulfilled') {
    estado.calib = resultados[1].value;
    estado.avancado.precisaAtualizarCalib = true;
    estado.avancado.carregados.calibracoes = false;
    if (estado.avancado.construido && estado.avancado.aba === 'calibracoes') {
      carregarPainelCalibracoes(estado.avancado.paineis.calibracoes);
    }
  }
  if (resultados[2].status === 'fulfilled') {
    if (estado.avancado.construido && estado.avancado.aba === 'historico') {
      carregarPainelHistorico(estado.avancado.paineis.historico);
    }
  }

  const pid = pedido && pedido.dados && pedido.dados.plano_id ? String(pedido.dados.plano_id) : '';
  if (pedido && pedido.tipo === 'aplicar' && resposta && resposta.ok === true && pid && estado.plano && estado.plano.plano_id === pid) {
    try {
      const atual = await api('GET', `/api/planos/${encodeURIComponent(pid)}`);
      estado.plano = atual.plano;
      estado.abertoAgora = false;
      if (estado.tela === 'revisao') {
        renderRevisao();
      } else if (estado.tela === 'resultado') {
        if (estado.plano.aplicado_em) renderResultado();
      }
    } catch (e) { /* o histórico já foi atualizado */ }
  }

  if (pedido && pedido.tipo === 'alterar_slots' && resposta && resposta.ok === true && estado.tela === 'revisao' && estado.plano && !estado.plano.aplicado_em) {
    estado.plano = null;
    estado.abertoAgora = false;
    limparAvisoInicio();
    irParaInicio();
    extra = ' A proposta anterior ficou desatualizada; revê uma nova proposta antes de continuares.';
  }
  return extra;
}

async function decidirPendente(decisao) {
  if (estado.pendenteDecidindo || !estado.pendenteAtual) return;
  if (!['confirmar', 'rejeitar'].includes(decisao)) return;
  const pedidoId = estado.pendenteAtual;
  const pedidoAtual = (estado.pendentes || []).find((p) => p.id === pedidoId) || { id: pedidoId };
  const modal = $('#modal-pendente');
  estado.pendenteDecidindo = true;
  erroPendenteInline('');
  definirBotoesPendente(decisao);
  let resp = null;
  let erro = null;
  try {
    resp = await api('POST', `/api/pendentes/${encodeURIComponent(pedidoId)}`, { decisao });
  } catch (e) {
    erro = e;
  }

  if (erro) {
    const codigo = erro.codigo || '';
    const terminais = ['pedido-ja-respondido', 'pedido-expirado', 'pedido-inexistente', 'confirmacao-desatualizada', 'decisao-invalida'];
    if (terminais.includes(codigo)) {
      estado.pendenteAtual = null;
      fecharModal(modal);
      estado.pendentes = (estado.pendentes || []).filter((p) => p.id !== pedidoId);
      await atualizarDadosAposPendente(pedidoAtual, null);
      mostrarErro(erro, { contexto: 'mcp' });
      estado.pendenteDecidindo = false;
      setTimeout(() => { pollPendentes(); }, 300);
      return;
    }
    estado.pendenteDecidindo = false;
    if (codigo === 'sem-servidor') {
      erroPendenteInline('Não consegui falar com o programa. O programa pode ter sido fechado. Tenta novamente; se já fechou, reabre-o e verifica o Histórico.');
    } else {
      erroPendenteInline(limparMensagem(erro.message) || 'Não consegui responder ao pedido. Nada foi confirmado. Tenta novamente.');
    }
    definirBotoesPendente();
    return;
  }

  const pedido = (resp && resp.pedido) || {};
  const resposta = (pedido && pedido.resposta) || {};
  estado.pendenteAtual = null;
  fecharModal(modal);
  estado.pendentes = (estado.pendentes || []).filter((p) => p.id !== pedidoId);
  let extra = '';
  try {
    extra = await atualizarDadosAposPendente(pedido.tipo ? pedido : { ...pedidoAtual, tipo: pedidoAtual.tipo }, resposta);
  } catch (e) { /* os dados atualizam na próxima abertura */ }
  const mensagem = resposta.mensagem || (resposta.ok ? 'Pedido confirmado.' : 'Pedido rejeitado.');
  const tipoToast = resposta.ok === false && resposta.estado !== 'rejeitado' ? 'erro' : 'ok';
  toast(mensagem + extra, tipoToast, extra ? 7000 : 5200);
  if (resposta.ok === false && resposta.estado !== 'rejeitado') {
    const codigo = resposta.codigo || 'erro-pendente';
    if (codigo === 'confirmacao-desatualizada') {
      mostrarErro(Object.assign(new Error(mensagem), { codigo }), { contexto: 'mcp' });
    } else {
      mostrarErro(Object.assign(new Error(mensagem), { codigo: 'erro-pendente' }), {
        contexto: 'mcp',
        titulo: 'Não consegui concluir o pedido',
        texto: limparMensagem(mensagem) || 'O pedido não foi concluído. Nada foi enviado para a impressora.',
      });
    }
  }
  estado.pendenteDecidindo = false;
  definirBotoesPendente();
  setTimeout(() => { talvezAbrirPendente(); pollPendentes(); }, 0);
}

/* ---------- Suportes e divisão ---------- */

function divisaoTrabalhoId(plano) {
  const orig = (plano && plano.ficheiro_original) || {};
  const t = estado.trabalho || {};
  return String(orig.trabalho_id || t.trabalho_id || '');
}

function divisaoBicoAtual() {
  const o = estado.plano && estado.plano.opcoes;
  return String((o && o.bico_mm) || bicoAssistente());
}

function divisaoObjetivoAtual() {
  const o = estado.plano && estado.plano.opcoes;
  return String((o && o.objetivo) || estado.objetivo || 'funcional');
}

function motivoDivisaoTexto(codigo) {
  const mapa = {
    'nao-cabe-nenhuma-orientacao': 'Não cabe em nenhuma orientação testada. É necessária uma divisão ou outra impressora/bico.',
    'nao-cabe-orientacao-atual': 'Não cabe na orientação atual, mas há orientações que cabem. Roda o modelo ou divide-o.',
    'cabe': 'Cabe no volume de impressão deste perfil.',
    'suporte-excessivo': 'A saliência é significativa e pode exigir suporte excessivo.',
    'orientacao-alternativa-reduz-suporte': 'Há uma orientação alternativa que reduz bastante a saliência.',
    'volume-desconhecido': 'Não foi possível ler o volume de impressão do perfil; confirma o encaixe no slicer.',
  };
  return mapa[String(codigo || '')] || '';
}

const PRESETS_CONECTORES_UI = {
  pino_pla: { rotulo: 'Pino PLA (Ø3,0 mm · folga 0,20 mm)', tipo: 'pino', numero: 2, diametro: 3.0, folga: 0.2, profundidade: 3.0 },
  pino_petg: { rotulo: 'Pino PETG (Ø3,0 mm · folga 0,25 mm)', tipo: 'pino', numero: 2, diametro: 3.0, folga: 0.25, profundidade: 3.0 },
  cauda_andorinha_8: { rotulo: 'Cauda de andorinha 8 mm', tipo: 'cauda_andorinha', numero: 1, diametro: 8.0, folga: 0.2, profundidade: 4.0, angulo: 10, comprimento: 8.0 },
  encaixe_l_4: { rotulo: 'Encaixe em L 4 mm', tipo: 'encaixe_L', numero: 1, diametro: 4.0, folga: 0.2, profundidade: 4.0, comprimento: 8.0, espessura: 1.5 },
  iman_6x2: { rotulo: 'Íman Ø6 × 2 mm', tipo: 'iman', numero: 2, diametro: 6.0, folga: 0.1, profundidade: 2.0 },
  parafuso_m3_inserto: { rotulo: 'Parafuso/inserto M3 (Ø4 × 4 mm)', tipo: 'parafuso', numero: 2, diametro: 4.0, folga: 0.1, profundidade: 4.0 },
};

const TIPOS_CONECTOR_UI = [
  ['pino', 'Pino e buraco (cilíndrico)'],
  ['cauda_andorinha', 'Cauda de andorinha'],
  ['encaixe_L', 'Encaixe em L'],
  ['iman', 'Bolsos para ímanes'],
  ['parafuso', 'Alojamentos para parafuso/inserto'],
];

function rotuloPapelConectores(papel) {
  const mapa = {
    pinos: 'Pinos', buracos: 'Buracos', bolsos: 'Bolsos (ímanes)',
    alojamentos: 'Alojamentos (parafuso)', misto: 'Misto', nenhum: 'Sem conectores',
  };
  return mapa[String(papel || 'nenhum')] || 'Sem conectores';
}

function rotuloDiametroConector(tipo) {
  if (tipo === 'iman' || tipo === 'parafuso') return 'Diâmetro do alojamento (mm)';
  if (tipo === 'pino') return 'Diâmetro do pino (mm)';
  return 'Largura nominal (mm)';
}

function formDivisaoInicial(diag) {
  const dims = (diag && diag.dimensoes_atuais_mm) || { x: 0, y: 0, z: 0 };
  const sug = diag && diag.corte_sugerido && Array.isArray(diag.corte_sugerido.planos) ? diag.corte_sugerido.planos[0] : null;
  const eixo = sug && sug.eixo ? String(sug.eixo).toLowerCase() : 'z';
  const dim = Number(dims[eixo] || dims.z || 0);
  const pos = sug && sug.posicao_relativa_mm !== undefined ? Number(sug.posicao_relativa_mm) : dim / 2;
  return {
    eixo,
    posicao: Number.isFinite(pos) ? String(Math.round(pos * 100) / 100) : '0',
    conectores: true,
    tipo: 'pino',
    preset: '',
    numero: 2,
    diametro: 3.0,
    folga: 0.2,
    profundidade: 3.0,
    angulo: 10,
    comprimento: 6.0,
    espessura: 1.5,
    rotacao: '',
    extras: [],
    suporte: 'auto',
  };
}

function metricaDivisao(rotulo, valor, sub) {
  return h('div', { class: 'metrica' },
    h('span', { class: 'metrica-rotulo' }, rotulo),
    h('span', { class: 'metrica-valor' }, valor),
    sub ? h('span', { class: 'metrica-sub' }, sub) : null);
}

function erroInlineDivisao(mensagem, tentar) {
  const caixa = h('div', { class: 'painel-aviso', role: 'alert', style: { marginTop: '12px' } },
    h('strong', {}, 'Não consegui concluir a operação de divisão'),
    h('p', {}, limparMensagem(mensagem) || 'O pedido não foi concluído. Nada foi alterado.'));
  if (typeof tentar === 'function') {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Tentar outra vez');
    btn.addEventListener('click', () => { ocupado(true, 'A tentar outra vez…'); Promise.resolve(tentar()).finally(() => ocupado(false)); });
    caixa.append(btn);
  }
  return caixa;
}

async function carregarDiagnosticoDivisao(tid) {
  const d = estado.divisao;
  if (!tid || d.carregando) return;
  d.carregando = true;
  d.erro = null;
  if (estado.tela === 'revisao') renderRevisao();
  try {
    const dados = await api('POST', '/api/suportes/diagnosticar', {
      trabalho_id: tid, bico_mm: divisaoBicoAtual(), objetivo: divisaoObjetivoAtual(),
      angulo_suporte_graus: 45, impressora: impressoraBaseAtual(),
    });
    d.diagnostico = dados.diagnostico || null;
    if (!d.diagnostico) throw Object.assign(new Error('O programa não devolveu o diagnóstico.'), { codigo: 'resposta-invalida' });
    if (!d.form) d.form = formDivisaoInicial(d.diagnostico);
  } catch (e) {
    d.erro = e;
    d.diagnostico = null;
  } finally {
    d.carregando = false;
    if (estado.tela === 'revisao') renderRevisao();
  }
}

async function compararSuportesDivisao(tid) {
  const d = estado.divisao;
  if (d.comparando) return;
  d.comparando = true;
  d.comparacao = null;
  d.erroComparacao = null;
  renderRevisao();
  ocupado(true, 'A fatiar orientações e variantes de suporte no slicer da marca…');
  try {
    const dados = await api('POST', '/api/suportes/comparar', {
      trabalho_id: tid, bico_mm: divisaoBicoAtual(), objetivo: divisaoObjetivoAtual(),
      max_orientacoes: 2, angulo_suporte_graus: 45, impressora: impressoraBaseAtual(),
    });
    d.comparacao = dados.comparacao || null;
    if (!d.comparacao) throw Object.assign(new Error('O programa não devolveu a comparação.'), { codigo: 'resposta-invalida' });
  } catch (e) {
    d.erroComparacao = e;
  } finally {
    d.comparando = false;
    ocupado(false);
    if (estado.tela === 'revisao') renderRevisao();
  }
}

function obterFormDivisao() {
  const d = estado.divisao;
  if (!d.form) d.form = formDivisaoInicial(d.diagnostico);
  return d.form;
}

function marcarFormAlteradoDivisao(renderizar = false) {
  const d = estado.divisao;
  if (d.planoDivisao && d.planoDivisao.estado === 'planeado') d.planoDivisao = null;
  d.erroPlano = null;
  if (renderizar && estado.tela === 'revisao') renderRevisao();
}

async function planearDivisao(tid) {
  const d = estado.divisao;
  if (d.planeando) return;
  const f = obterFormDivisao();
  const num = window.Preparar3MFDivisaoNumeros;
  if (!num) {
    d.erroPlano = new Error('O validador numérico da divisão não foi carregado; recarrega a página.');
    renderRevisao();
    return;
  }
  const dims = (d.diagnostico && d.diagnostico.dimensoes_atuais_mm) || {};
  const maxEixo = (eixo) => {
    const valor = Number(dims[eixo]);
    return Number.isFinite(valor) && valor > 0 ? valor : Number.POSITIVE_INFINITY;
  };
  const falhar = (erro) => {
    d.erroPlano = new Error(erro);
    renderRevisao();
  };
  const pos = num.validarNumero(f.posicao, {
    rotulo: 'a posição do plano de corte', min: 0, max: maxEixo(f.eixo),
  });
  if (!pos.ok) { falhar(pos.erro); return; }
  const bico = Number(String(divisaoBicoAtual()).replace(',', '.')) || 0.4;
  let conectores = { ativo: false };
  if (Boolean(f.conectores)) {
    const resultadoCon = num.validarConectores({
      ativo: true, tipo: f.tipo || 'pino', numero: f.numero, diametro_mm: f.diametro,
      folga_mm: f.folga, profundidade_mm: f.profundidade, angulo_graus: f.angulo,
      comprimento_mm: f.comprimento, espessura_mm: f.espessura, rotacao_graus: f.rotacao,
    }, bico);
    if (!resultadoCon.ok) { falhar(resultadoCon.erro); return; }
    conectores = resultadoCon.valores;
  }
  const extras = Array.isArray(f.extras) ? f.extras : [];
  const posicoesExtras = [];
  for (const ex of extras) {
    const eixoEx = ex.eixo || 'x';
    const valorEx = num.validarNumero(ex.posicao, {
      rotulo: 'a posição de cada corte adicional', min: 0, max: maxEixo(eixoEx),
    });
    if (!valorEx.ok) { falhar(valorEx.erro); return; }
    posicoesExtras.push({ eixo: eixoEx, posicao_mm: valorEx.valor });
  }
  const cortes = extras.length ? [
    { eixo: f.eixo, posicao_mm: pos.valor, conectores },
    ...posicoesExtras.map((ex) => ({ eixo: ex.eixo, posicao_mm: ex.posicao_mm, conectores })),
  ] : null;
  const corpo = {
    trabalho_id: tid, bico_mm: divisaoBicoAtual(), objetivo: divisaoObjetivoAtual(),
    impressora: impressoraBaseAtual(), conectores, suporte_variante: f.suporte || 'auto',
    angulo_suporte_graus: 45,
  };
  if (cortes) {
    corpo.cortes = cortes;
  } else {
    corpo.eixo = f.eixo;
    corpo.posicao_mm = pos.valor;
  }
  d.planeando = true;
  d.erroPlano = null;
  renderRevisao();
  ocupado(true, 'A planear o corte e a validar a geometria das peças…');
  try {
    const dados = await api('POST', '/api/divisao/planear', corpo);
    d.planoDivisao = dados.divisao || null;
    if (!d.planoDivisao) throw Object.assign(new Error('O programa não devolveu o plano de corte.'), { codigo: 'resposta-invalida' });
    toast('Plano de corte pronto para rever. Nada foi alterado ainda.', 'ok', 5200);
  } catch (e) {
    d.erroPlano = e;
  } finally {
    d.planeando = false;
    ocupado(false);
    if (estado.tela === 'revisao') renderRevisao();
  }
}

async function confirmarAplicarDivisao() {
  const d = estado.divisao;
  const plano = d.planoDivisao;
  if (!plano || d.aplicando) return;
  const ok = await pedirConfirmacao({
    titulo: 'Confirmar corte e preparação das peças',
    paragrafos: [
      'Vou criar uma pasta de saída nova com as partes cortadas e os respetivos 3MF preparados. O ficheiro original não é alterado.',
      'Cada parte será validada e fatiada no slicer da marca antes de poder ser aberta. O encaixe dos conectores depende do bico, do filamento e da calibração e precisa de teste físico.',
      'Nunca imprimo nem envio nada para a impressora.',
    ],
    confirmar: 'Confirmar e aplicar corte',
    cancelar: 'Cancelar',
    icone: 'aviso',
  });
  if (!ok) return;
  d.aplicando = true;
  d.erroPlano = null;
  renderRevisao();
  ocupado(true, 'A cortar, preparar e fatiar cada parte no slicer da marca…');
  try {
    const dados = await api('POST', '/api/divisao/aplicar', {
      divisao_id: plano.divisao_id, confirmado: true, sha256_plano: plano.sha256_plano,
    });
    d.planoDivisao = dados.divisao || null;
    d.relatorio = dados.relatorio || null;
    const validadas = Boolean(d.planoDivisao && d.planoDivisao.resumo && d.planoDivisao.resumo.todas_validadas);
    toast(validadas ? 'Corte aplicado e peças validadas no slicer.' : 'Corte aplicado, mas há peças sem validação. Revê os erros antes de abrir.', validadas ? 'ok' : 'aviso', 7000);
  } catch (e) {
    d.erroPlano = e;
    toast('Não foi possível aplicar o corte. Nada foi alterado.', 'erro', 6000);
  } finally {
    d.aplicando = false;
    ocupado(false);
    if (estado.tela === 'revisao') renderRevisao();
  }
}

async function revalidarDivisao() {
  const d = estado.divisao;
  const plano = d.planoDivisao;
  if (!plano || d.validando) return;
  d.validando = true;
  renderRevisao();
  ocupado(true, 'A revalidar e fatiar cada parte no slicer da marca…');
  try {
    const dados = await api('POST', '/api/divisao/validar', { divisao_id: plano.divisao_id });
    d.planoDivisao = dados.divisao || plano;
    const validadas = Boolean(d.planoDivisao.resumo && d.planoDivisao.resumo.todas_validadas);
    toast(validadas ? 'Peças revalidadas com sucesso.' : 'A revalidação não passou em todas as peças.', validadas ? 'ok' : 'aviso', 6000);
  } catch (e) {
    d.erroPlano = e;
  } finally {
    d.validando = false;
    ocupado(false);
    if (estado.tela === 'revisao') renderRevisao();
  }
}

async function abrirParteDivisao(indice) {
  const d = estado.divisao;
  const plano = d.planoDivisao;
  if (!plano) return;
  try {
    ocupado(true, 'A abrir a parte validada no slicer…');
    const dados = await api('POST', '/api/divisao/abrir', { divisao_id: plano.divisao_id, parte: indice });
    if (dados.divisao) d.planoDivisao = dados.divisao;
    toast('Slicer aberto com a parte validada.', 'ok', 5200);
  } catch (e) {
    mostrarErro(e, { contexto: 'abertura' });
  } finally {
    ocupado(false);
    if (estado.tela === 'revisao') renderRevisao();
  }
}

function novaTentativaDivisao() {
  const d = estado.divisao;
  d.planoDivisao = null;
  d.erroPlano = null;
  renderRevisao();
}

function campoNumeroDivisao(id, rotulo, valor, passo, min, max, aoMudar, desativado) {
  const inp = h('input', { id, type: 'number', value: String(valor), step: String(passo), min: String(min), max: String(max), disabled: Boolean(desativado) });
  inp.addEventListener('change', () => { aoMudar(inp.value); });
  return h('div', { class: 'campo' }, h('label', { for: id }, rotulo), inp);
}

function aplicarPresetDivisao(presetId) {
  const f = obterFormDivisao();
  const p = PRESETS_CONECTORES_UI[presetId];
  if (!p) return;
  f.tipo = p.tipo;
  f.numero = p.numero;
  f.diametro = p.diametro;
  f.folga = p.folga;
  f.profundidade = p.profundidade;
  if (p.angulo !== undefined) f.angulo = p.angulo;
  if (p.comprimento !== undefined) f.comprimento = p.comprimento;
  if (p.espessura !== undefined) f.espessura = p.espessura;
  f.preset = presetId;
  marcarFormAlteradoDivisao(true);
}

function linhaCorteExtraDivisao(idx) {
  const f = obterFormDivisao();
  const extra = f.extras[idx];
  const sel = h('select', { id: `div-extra-eixo-${idx}`, 'aria-label': `Eixo do corte extra ${idx + 1}` },
    ['x', 'y', 'z'].map((e) => h('option', { value: e, selected: String(extra.eixo) === e }, e.toUpperCase())));
  sel.addEventListener('change', () => { extra.eixo = sel.value; marcarFormAlteradoDivisao(false); });
  const inp = h('input', { id: `div-extra-pos-${idx}`, type: 'number', step: '0.1', min: '0', value: String(extra.posicao), 'aria-label': `Posição do corte extra ${idx + 1} em mm` });
  inp.addEventListener('change', () => { extra.posicao = inp.value; marcarFormAlteradoDivisao(false); });
  const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button',
    dataset: { focoRender: 'divisao-remover-corte' } }, 'Remover');
  btn.addEventListener('click', () => { f.extras.splice(idx, 1); marcarFormAlteradoDivisao(true); });
  return h('div', { class: 'form-grelha tres' },
    h('div', { class: 'campo' }, h('label', { for: `div-extra-eixo-${idx}` }, `Corte ${idx + 2} · eixo`), sel),
    h('div', { class: 'campo' }, h('label', { for: `div-extra-pos-${idx}` }, 'Posição relativa à caixa (mm)'), inp),
    h('div', { class: 'campo' }, h('label', {}, ' '), btn));
}

function blocoDiagnosticoDivisao(diag, tid) {
  const d = estado.divisao;
  const vol = diag.volume_impressao || {};
  const med = diag.medicoes_atuais || {};
  const bloco = h('div', { class: 'divisao-diagnostico' });
  bloco.append(h('h4', {}, 'Diagnóstico por impressora, bico e objetivo'));
  const metricas = h('div', { class: 'metricas' },
    metricaDivisao('Impressora', String(diag.impressora || '—'), vol.rotulo || vol.slicer || ''),
    metricaDivisao('Volume de impressão', vol.disponivel ? `${fmtNum(vol.x_mm, 0)} × ${fmtNum(vol.y_mm, 0)} × ${fmtNum(vol.z_mm, 0)} mm` : '—', vol.perfil || vol.motivo || ''),
    metricaDivisao('Modelo', diag.dimensoes_atuais_mm ? `${fmtNum(diag.dimensoes_atuais_mm.x, 1)} × ${fmtNum(diag.dimensoes_atuais_mm.y, 1)} × ${fmtNum(diag.dimensoes_atuais_mm.z, 1)} mm` : '—', String(diag.orientacao_atual || '')),
    metricaDivisao('Cabe na orientação atual', diag.cabe === true ? 'Sim' : (diag.cabe === false ? 'Não' : '—'), ''));
  bloco.append(metricas);
  const sugestaoTipoDiag = diag.sugestao_tipo || {};
  if (sugestaoTipoDiag.tipo_provavel) {
    const expT = sugestaoTipoDiag.explicacao || {};
    bloco.append(h('div', { class: 'divisao-sugestao' },
      h('strong', {}, 'Tipo de peça provável (sugestão)'),
      h('p', {}, `${rotuloTipoPeca(sugestaoTipoDiag.tipo_provavel)} · confiança: ${String(sugestaoTipoDiag.confianca || 'indeterminada')}.`),
      expT.porque ? h('p', { class: 'nota' }, String(expT.porque)) : null,
      h('p', { class: 'nota' }, 'É só uma sugestão; não altera o tipo escolhido.')));
  }
  const metricas2 = h('div', { class: 'metricas' },
    metricaDivisao('Saliência (sobrehang)', `${fmtNum(med.area_saliencia_mm2, 1)} mm²`, `${fmtNum(med.percentagem_saliencia, 1)} % da superfície`),
    metricaDivisao('Contacto com a mesa', `${fmtNum(med.area_contacto_mesa_mm2, 1)} mm²`, ''),
    metricaDivisao('Contacto com suporte (estimado)', `${fmtNum(med.area_contacto_suporte_estimada_mm2, 1)} mm²`, 'estimativa geométrica'),
    metricaDivisao('Suporte estimado', `${fmtNum(med.volume_suporte_estimado_cm3, 2)} cm³`, `altura média ${fmtNum(med.altura_media_suporte_mm, 1)} mm`));
  bloco.append(metricas2);
  const motivos = Array.isArray(diag.motivos) ? diag.motivos : [];
  const rec = h('div', { class: 'divisao-recomendacao' }, h('strong', {}, 'Recomendação'));
  for (const m of motivos) {
    const txt = motivoDivisaoTexto(m);
    if (txt) rec.append(h('p', {}, txt));
  }
  if (diag.multi_grupo === true) {
    const cabeTudo = diag.cabe === true;
    rec.append(h('p', {}, 'Este 3MF tem vários tabuleiros/objetos; a avaliação é feita por tabuleiro/objeto e não pela caixa de todos juntos.'));
    rec.append(h('p', {}, cabeTudo
      ? 'Cada grupo cabe na mesa: não é necessária uma divisão por causa do tamanho; confirma a orientação e os suportes no slicer.'
      : 'Um dos grupos excede a mesa: é necessária uma divisão ou outra impressora/bico.'));
    if (!cabeTudo && diag.divisao_disponivel === false) {
      rec.append(h('p', { class: 'nota' }, 'A divisão automática não se aplica a este 3MF; divide no slicer ou escolhe outra impressora/bico.'));
    }
  }
  if (diag.orientacao_recomendada && diag.orientacao_recomendada_descricao) {
    rec.append(h('p', {},
      h('span', {}, 'Orientação sugerida: '),
      h('strong', {}, String(diag.orientacao_recomendada_descricao)),
      h('span', {}, ' (sugestão; a divisão preserva a orientação do corte).')));
  }
  if (diag.suporte_excessivo) {
    rec.append(h('p', { class: 'nota' }, diag.criterio_suporte_excessivo ? String(diag.criterio_suporte_excessivo) : 'A saliência pode exigir suporte excessivo.'));
  }
  bloco.append(rec);
  const sugestao = diag.corte_sugerido;
  if (diag.divisao_disponivel === false) {
    bloco.append(h('div', { class: 'divisao-sugestao' },
      h('strong', {}, 'Divisão automática não disponível para este 3MF'),
      h('p', { class: 'nota' }, String(diag.divisao_motivo || 'A divisão segura não se aplica a este ficheiro (vários objetos/placas ou modificadores). Exporta um STL ou um 3MF simples, ou divide no slicer.'))));
  }
  if (sugestao && Array.isArray(sugestao.planos) && sugestao.planos.length && diag.divisao_disponivel !== false) {
    const p0 = sugestao.planos[0];
    const caixa = h('div', { class: 'divisao-sugestao' },
      h('strong', {}, sugestao.necessario ? 'Divisão obrigatória recomendada' : 'Corte opcional sugerido'));
    if (sugestao.explicacao) caixa.append(h('p', {}, String(sugestao.explicacao)));
    caixa.append(h('p', {},
      h('span', {}, 'Eixo: '), h('strong', {}, String(p0.eixo)), ' · ',
      h('span', {}, 'Posição relativa à caixa (mm): '), h('strong', {}, fmtNum(p0.posicao_relativa_mm, 2))));
    const divOk = !(diag.divisao_disponivel === false);
    if (divOk) {
      const btnUsar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button',
        id: 'btn-usar-plano-sugerido',
        dataset: { focoRender: 'divisao-plano-sugerido' } }, 'Usar plano sugerido');
      btnUsar.addEventListener('click', () => {
        const f = obterFormDivisao();
        const eixo = String(p0.eixo || 'Z').toLowerCase();
        f.eixo = eixo;
        f.posicao = String(p0.posicao_relativa_mm);
        f.extras = Array.isArray(f.extras) ? [] : f.extras;
        // Aplicar visivelmente aos campos do formulário (mesmo antes do rerender).
        const selEixo = document.getElementById('div-eixo');
        if (selEixo) selEixo.value = eixo;
        const inpPos = document.getElementById('div-posicao');
        if (inpPos) inpPos.value = String(p0.posicao_relativa_mm);
        marcarFormAlteradoDivisao(true);
        const aviso = document.getElementById('divisao-sugerido-aplicado');
        if (aviso) aviso.textContent = `Plano sugerido aplicado ao formulário: eixo ${String(p0.eixo).toUpperCase()} a ${fmtNum(p0.posicao_relativa_mm, 2)} mm.`;
        const form = document.getElementById('div-eixo');
        if (form) { try { form.scrollIntoView({ block: 'nearest' }); } catch (e) { /* opcional */ } }
        toast('Plano sugerido aplicado ao formulário. Revê e clica em «Planear corte».', 'ok', 4200);
      });
      caixa.append(btnUsar);
    } else {
      caixa.append(h('p', { class: 'nota' }, 'A divisão automática não se aplica a este 3MF; vê o motivo na recomendação. Não mostra um plano que não pode ser aplicado.'));
    }
    bloco.append(caixa);
  }
  const cands = Array.isArray(diag.orientacoes_candidatas) ? diag.orientacoes_candidatas : [];
  if (cands.length) {
    const detalhes = h('details', {}, h('summary', {}, 'Orientações candidatas (sugestão)'));
    const corpo = h('tbody');
    for (const o of cands) {
      const m = o.medicoes || {};
      corpo.append(h('tr', {},
        h('td', {}, String(o.descricao || o.id)),
        h('td', { class: 'col-num' }, `${fmtNum(m.dimensoes_mm && m.dimensoes_mm.x, 1)} × ${fmtNum(m.dimensoes_mm && m.dimensoes_mm.y, 1)} × ${fmtNum(m.dimensoes_mm && m.dimensoes_mm.z, 1)}`),
        h('td', {}, badge(o.cabe === true ? 'Sim' : (o.cabe === false ? 'Não' : '—'), o.cabe === true ? 'ok' : (o.cabe === false ? 'erro' : 'info'))),
        h('td', { class: 'col-num' }, `${fmtNum(m.percentagem_saliencia, 1)} %`),
        h('td', { class: 'col-num' }, fmtNum(m.volume_suporte_estimado_cm3, 2)),
        h('td', { class: 'col-num' }, fmtNum(m.area_contacto_mesa_mm2, 1))));
    }
    detalhes.append(regiaoRolavel(h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {},
        h('th', {}, 'Orientação'), h('th', {}, 'Dimensões (mm)'), h('th', {}, 'Cabe'),
        h('th', {}, 'Saliência'), h('th', {}, 'Suporte estimado (cm³)'), h('th', {}, 'Contacto com a mesa (mm²)'))),
      corpo), 'Orientações candidatas e medidas', 'curta'));
    bloco.append(detalhes);
  }
  const acoes = h('div', { class: 'acoes', style: { marginTop: '14px' } });
  const semEncaixe = diag.cabe_em_alguma_orientacao === false && diag.multi_grupo !== true;
  const multiGrupo = diag.multi_grupo === true;
  const naoElegivel = diag.divisao_disponivel === false;
  if (semEncaixe) {
    bloco.append(h('p', { class: 'nota', id: 'divisao-sem-encaixe' }, 'O modelo excede a mesa em todas as orientações testadas. A comparação no slicer seria desperdiçada: divide o modelo ou escolhe outra impressora/bico primeiro.'));
  }
  if (multiGrupo) {
    bloco.append(h('p', { class: 'nota', id: 'divisao-sem-por-grupo' }, 'Este 3MF tem vários tabuleiros/objetos. A comparação de orientações e suportes só se aplica a uma peça única; as dimensões de cada grupo já foram avaliadas na recomendação acima.'));
  }
  if (naoElegivel && !multiGrupo) {
    bloco.append(h('p', { class: 'nota', id: 'divisao-comparacao-nao-elegivel' }, 'Este 3MF não é elegível para a divisão e comparação segura (estrutura composta, vários objetos/placas ou modificadores). Exporta um STL ou um 3MF simples, ou compara no slicer.'));
  }
  const btnComparar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-div-comparar', disabled: d.comparando || semEncaixe || multiGrupo || naoElegivel }, d.comparando ? 'A fatiar variantes de suporte…' : 'Comparar orientações e suportes no slicer');
  btnComparar.addEventListener('click', () => compararSuportesDivisao(tid));
  acoes.append(btnComparar);
  bloco.append(acoes);
  bloco.append(h('p', { class: 'nota' }, 'A comparação usa o CLI do slicer da marca com os perfis oficiais, em cópias controladas e sem alterar perfis. Nunca imprime nem envia para a impressora.'));
  const comp = d.comparacao;
  if (d.erroComparacao) {
    bloco.append(erroInlineDivisao(d.erroComparacao.message || String(d.erroComparacao), () => compararSuportesDivisao(tid)));
  } else if (comp) {
    const caixaComp = h('div', { class: 'divisao-comparacao' }, h('h4', {}, 'Resultado do fatiamento real no slicer'));
    if (!comp.disponivel) {
      caixaComp.append(h('p', { class: 'nota' }, limparMensagem(String(comp.motivo || 'A comparação não está disponível.'))));
    } else {
      if (comp.melhor_variante) {
        caixaComp.append(h('p', {},
          h('span', {}, 'Melhor combinação fatiada: '),
          h('strong', {}, String((comp.melhor_orientacao && comp.melhor_orientacao.descricao) || '')),
          h('span', {}, ' · '),
          h('strong', {}, String(comp.melhor_variante.rotulo || comp.melhor_variante.id))));
      }
      const res = Array.isArray(comp.resultados) ? comp.resultados : [];
      const corpo = h('tbody');
      for (const r of res) {
        corpo.append(h('tr', {},
          h('td', {}, String(r.descricao_orientacao || r.orientacao)),
          h('td', {}, String(r.rotulo || r.variante)),
          h('td', {}, r.ok ? badge('OK', 'ok') : badge('Falhou', 'erro')),
          h('td', { class: 'col-num' }, r.tempo_s !== null && r.tempo_s !== undefined ? fmtDuracaoSegundos(r.tempo_s) : '—'),
          h('td', { class: 'col-num' }, r.material_g !== null && r.material_g !== undefined ? `${fmtNum(r.material_g, 2)} g` : '—'),
          h('td', { class: 'col-num' }, r.suporte_g !== null && r.suporte_g !== undefined ? `${fmtNum(r.suporte_g, 3)} g` : '—'),
          h('td', { class: 'col-num' }, r.suporte_pct !== null && r.suporte_pct !== undefined ? `${fmtNum(r.suporte_pct, 1)} %` : '—'),
          h('td', {}, r.recomendada ? badge('Recomendada', 'ok') : h('span', { class: 'nota' }, String(r.nota || (r.ok ? 'Fatiamento válido; sem nota adicional.' : 'Falhou sem detalhe devolvido pelo slicer.'))))));
      }
      caixaComp.append(regiaoRolavel(h('table', { class: 'tabela' },
        h('thead', {}, h('tr', {},
          h('th', {}, 'Orientação'), h('th', {}, 'Variante de suporte'), h('th', {}, 'Fatiamento'),
          h('th', {}, 'Tempo'), h('th', {}, 'Material'), h('th', {}, 'Suporte estimado'), h('th', {}, '% suporte'), h('th', {}, 'Nota'))),
        corpo), 'Resultado do fatiamento real no slicer'));
      caixaComp.append(h('p', { class: 'nota' }, 'Tempo e material são estimativas do G-code do slicer; o suporte é somado a partir das extrusões marcadas como suporte. Confirma visualmente no slicer.'));
    }
    bloco.append(caixaComp);
  }
  return bloco;
}

function blocoFormularioCorteDivisao(diag, tid) {
  const d = estado.divisao;
  const f = obterFormDivisao();
  const dims = diag.dimensoes_atuais_mm || { x: 0, y: 0, z: 0 };
  const bloco = h('div', { class: 'divisao-formulario' }, h('h4', {}, 'Plano de corte e conectores'));
  bloco.append(h('p', { class: 'nota' }, 'Escolhe o eixo e a posição do plano relativamente à caixa do modelo (mm). O corte preserva a escala e a orientação e nunca altera o ficheiro original.'));
  bloco.append(h('p', { class: 'aviso-inline ok', id: 'divisao-sugerido-aplicado', role: 'status', 'aria-live': 'polite' }, ''));
  const selectEixo = h('select', { id: 'div-eixo' },
    ['x', 'y', 'z'].map((e) => h('option', { value: e, selected: String(f.eixo) === e }, e.toUpperCase())));
  selectEixo.addEventListener('change', () => {
    f.eixo = selectEixo.value;
    const dim = Number(dims[f.eixo] || 0);
    f.posicao = String(Math.round((dim / 2) * 100) / 100);
    marcarFormAlteradoDivisao(true);
  });
  const g1 = h('div', { class: 'form-grelha dois' },
    h('div', { class: 'campo' }, h('label', { for: 'div-eixo' }, 'Eixo do corte'), selectEixo),
    campoNumeroDivisao('div-posicao', 'Posição relativa à caixa (mm)', f.posicao, 0.1, 0, Math.max(0, Number(dims[f.eixo] || 0)),
      (v) => { f.posicao = v; marcarFormAlteradoDivisao(false); }));
  bloco.append(g1);
  const chk = h('input', { id: 'div-conectores', type: 'checkbox', checked: Boolean(f.conectores) });
  chk.addEventListener('change', () => { f.conectores = chk.checked; marcarFormAlteradoDivisao(true); });
  bloco.append(h('label', { class: 'divisao-check', for: 'div-conectores' }, chk, h('span', {}, 'Adicionar conectores de união entre as partes')));
  const tipoAtual = String(f.tipo || 'pino');
  const selTipo = h('select', { id: 'div-tipo', disabled: !f.conectores },
    TIPOS_CONECTOR_UI.map(([v, rot]) => h('option', { value: v, selected: tipoAtual === v }, rot)));
  selTipo.addEventListener('change', () => { f.tipo = selTipo.value; f.preset = ''; marcarFormAlteradoDivisao(true); });
  const selPreset = h('select', { id: 'div-preset', disabled: !f.conectores },
    [h('option', { value: '' }, 'Personalizado')].concat(
      Object.keys(PRESETS_CONECTORES_UI).map((k) => h('option', { value: k, selected: String(f.preset || '') === k }, PRESETS_CONECTORES_UI[k].rotulo))));
  selPreset.addEventListener('change', () => {
    if (selPreset.value) aplicarPresetDivisao(selPreset.value);
    else { f.preset = ''; marcarFormAlteradoDivisao(false); }
  });
  bloco.append(h('div', { class: 'form-grelha dois', style: { marginTop: '10px' } },
    h('div', { class: 'campo' }, h('label', { for: 'div-tipo' }, 'Tipo de conector'), selTipo),
    h('div', { class: 'campo' }, h('label', { for: 'div-preset' }, 'Preset (preenche os valores abaixo)'), selPreset)));
  const g2 = h('div', { class: 'form-grelha quatro' },
    campoNumeroDivisao('div-numero', 'Número de conectores', f.numero, 1, 1, 8, (v) => { f.numero = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
    campoNumeroDivisao('div-diametro', rotuloDiametroConector(tipoAtual), f.diametro, 0.1, 1, 30, (v) => { f.diametro = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
    campoNumeroDivisao('div-folga', 'Folga radial (mm)', f.folga, 0.05, 0, 1, (v) => { f.folga = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
    campoNumeroDivisao('div-profundidade', 'Profundidade (mm)', f.profundidade, 0.5, 0.8, 100, (v) => { f.profundidade = v; marcarFormAlteradoDivisao(false); }, !f.conectores));
  bloco.append(g2);
  const inpRot = h('input', { id: 'div-rotacao', type: 'number', step: '5', min: '-180', max: '180', value: String(f.rotacao ?? ''), disabled: !f.conectores, placeholder: 'automático' });
  inpRot.addEventListener('change', () => { f.rotacao = inpRot.value; marcarFormAlteradoDivisao(false); });
  bloco.append(h('details', { class: 'nota', style: { marginTop: '8px' } },
    h('summary', {}, 'Opções avançadas do conector (cauda de andorinha / encaixe em L)'),
    h('div', { class: 'form-grelha quatro', style: { marginTop: '10px' } },
      campoNumeroDivisao('div-angulo', 'Ângulo da cauda de andorinha (°)', f.angulo ?? 10, 1, 0, 35, (v) => { f.angulo = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
      campoNumeroDivisao('div-comprimento', 'Comprimento do conector (mm)', f.comprimento ?? 6, 0.5, 1, 100, (v) => { f.comprimento = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
      campoNumeroDivisao('div-espessura', 'Espessura do lábio em L (mm)', f.espessura ?? 1.5, 0.1, 0.5, 50, (v) => { f.espessura = v; marcarFormAlteradoDivisao(false); }, !f.conectores),
      h('div', { class: 'campo' }, h('label', { for: 'div-rotacao' }, 'Rotação na face (°, vazio = automático)'), inpRot))));
  bloco.append(h('p', { class: 'nota' }, 'Valores conservadores por omissão: pino Ø3,0 mm, folga radial 0,20 mm (buraco Ø3,4 mm), profundidade 3,0 mm. A cauda de andorinha e o encaixe em L usam um tenon com folga explícita; os ímanes e os parafusos usam alojamentos cegos dos dois lados (ímanes colados com polaridade confirmada; parafuso/inserto roscado, não é furo passante). A parede local é validada e a profundidade é reduzida ou o conector bloqueado se for demasiado fina. O encaixe depende do bico, do filamento e da calibração e precisa de teste físico.'));
  const blocoExtras = h('div', { class: 'divisao-cortes-extra', style: { marginTop: '12px' } },
    h('h5', {}, 'Cortes adicionais (opcional)'),
    h('p', { class: 'nota' }, 'Cada corte adicional é aplicado depois do primeiro, a todas as partes que atravessa (ex.: X=10 e X=20 dão 3 fragmentos; X e Y dão 4). As posições são relativas à caixa original do modelo. Limites: 6 planos e 12 fragmentos. Os conectores escolhidos acima aplicam-se a cada nova superfície de corte.'));
  if (!Array.isArray(f.extras)) f.extras = [];
  for (let i = 0; i < f.extras.length; i += 1) blocoExtras.append(linhaCorteExtraDivisao(i));
  const btnAddCorte = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'div-add-corte' }, 'Adicionar corte');
  btnAddCorte.addEventListener('click', () => {
    f.extras.push({ eixo: f.eixo === 'x' ? 'y' : 'x', posicao: '' });
    marcarFormAlteradoDivisao(true);
  });
  blocoExtras.append(h('div', { class: 'acoes', style: { marginTop: '8px' } }, btnAddCorte));
  bloco.append(blocoExtras);
  const variantes = [
    ['auto', 'Automático (recomendado)'], ['perfil', 'Perfil oficial (sem alterar suportes)'],
    ['sem_suportes', 'Sem suportes'], ['tree_30', 'Tree/organic · 30°'], ['normal_30', 'Normal · 30°'],
    ['tree_45', 'Tree/organic · 45°'], ['normal_45', 'Normal · 45°'],
    ['tree_30_so_mesa', 'Tree/organic · 30° · só na mesa'], ['tree_30_sem_interface', 'Tree/organic · 30° · sem interface'],
  ];
  const selSup = h('select', { id: 'div-suporte' }, variantes.map(([v, rot]) => h('option', { value: v, selected: String(f.suporte) === v }, rot)));
  selSup.addEventListener('change', () => { f.suporte = selSup.value; marcarFormAlteradoDivisao(false); });
  bloco.append(h('div', { class: 'form-grelha dois', style: { marginTop: '12px' } },
    h('div', { class: 'campo' }, h('label', { for: 'div-suporte' }, 'Suportes candidatos para as peças preparadas'), selSup),
    h('div', { class: 'campo' }, h('span', { class: 'nota' }, 'As candidatas são sugestões: revê-as no slicer e testa a remoção dos suportes.'))));
  const btnPlanear = h('button', { class: 'btn btn-primario', type: 'button', id: 'div-planear', disabled: d.planeando }, d.planeando ? 'A planear o corte…' : 'Planear corte');
  btnPlanear.addEventListener('click', () => planearDivisao(tid));
  bloco.append(h('div', { class: 'acoes', style: { marginTop: '14px' } }, btnPlanear));
  if (d.erroPlano) bloco.append(erroInlineDivisao(d.erroPlano.message || String(d.erroPlano)));
  return bloco;
}

let previewDivisaoCache = { did: null, svg: '' };

function montarPreviewDivisao(plano) {
  const did = plano && plano.divisao_id ? String(plano.divisao_id) : '';
  const caixa = h('div', { class: 'divisao-preview', id: 'divisao-preview' });
  if (!did) return caixa;
  if (previewDivisaoCache.did === did && previewDivisaoCache.svg) {
    caixa.innerHTML = previewDivisaoCache.svg;
    return caixa;
  }
  caixa.append(h('p', { class: 'nota' }, 'A carregar a pré-visualização 3D local…'));
  api('GET', `/api/divisao/${encodeURIComponent(did)}/preview`).then((dados) => {
    if (dados && dados.svg) {
      previewDivisaoCache = { did, svg: dados.svg };
      if (caixa.isConnected) caixa.innerHTML = dados.svg;
    }
  }).catch(() => {
    caixa.textContent = 'Pré-visualização 3D indisponível para este plano.';
  });
  return caixa;
}

function linksRelatorioDivisao(plano) {
  const did = plano && plano.divisao_id ? String(plano.divisao_id) : '';
  if (!did) return null;
  const base = `/api/divisao/${encodeURIComponent(did)}`;
  return h('div', { class: 'acoes', style: { marginTop: '10px' } },
    h('a', { class: 'btn btn-secundario btn-pequeno', href: `${base}/relatorio.html`, target: '_blank', rel: 'noopener' }, 'Abrir relatório de preparação (HTML)'),
    h('a', { class: 'btn btn-secundario btn-pequeno', href: `${base}/relatorio.pdf`, target: '_blank', rel: 'noopener' }, 'Abrir relatório de preparação (PDF)'));
}

function blocoPlanoDivisaoAplicado(plano) {
  const d = estado.divisao;
  const corte = plano.corte || {};
  const con = corte.conectores || {};
  const cortesLista = Array.isArray(corte.cortes) ? corte.cortes : [];
  const numeroCortes = cortesLista.length || 1;
  const tipoCon = String(con.tipo || (cortesLista[0] && cortesLista[0].conectores && cortesLista[0].conectores.tipo) || 'pino');
  const textoConectores = (() => {
    if (!con.aplicados) return 'Sem conectores';
    if (!con.opcoes) return 'Por plano (ver detalhe abaixo)';
    const n = con.opcoes.numero !== undefined ? con.opcoes.numero : '';
    if (tipoCon === 'iman' || tipoCon === 'parafuso') {
      return `${n} × Ø${fmtNum(con.diametro_buraco_mm, 2)} mm · prof. ${fmtNum(con.profundidade_alojamento_mm, 2)} mm`;
    }
    if (tipoCon === 'cauda_andorinha' || tipoCon === 'encaixe_L') {
      return `${n} × ${tipoCon === 'cauda_andorinha' ? 'cauda de andorinha' : 'encaixe em L'} ${fmtNum(con.diametro_pino_mm, 2)} mm`;
    }
    return `${n} × Ø${fmtNum(con.diametro_pino_mm, 2)} mm`;
  })();
  const aplicado = plano.estado === 'aplicado' && Array.isArray(plano.partes) && plano.partes.length;
  const bloco = h('div', { class: 'divisao-plano-corte', id: 'divisao-plano' });
  bloco.append(h('h4', {}, aplicado ? 'Peças cortadas, preparadas e validadas' : 'Pré-visualização do plano de corte'));
  bloco.append(montarPreviewDivisao(plano));
  if (!aplicado) {
    const partes = Array.isArray(corte.partes) ? corte.partes : [];
    bloco.append(h('div', { class: 'metricas' },
      metricaDivisao('Planos de corte', String(numeroCortes), corte.multiplo ? 'planos sequenciais' : 'plano único'),
      metricaDivisao('Eixo', String(corte.eixo || '—'), ''),
      metricaDivisao('Posição relativa à caixa (mm)', fmtNum(corte.posicao_relativa_mm, 2), ''),
      metricaDivisao('Posição absoluta (mm)', fmtNum(corte.posicao_absoluta_mm, 2), ''),
      metricaDivisao('Conectores', textoConectores, '')));
    const corpo = h('tbody');
    for (const p of partes) {
      const val = p.validacao || {};
      corpo.append(h('tr', {},
        h('td', {}, h('strong', {}, `Parte ${p.indice}`)),
        h('td', {}, String(p.lado_eixo || p.lado || '')),
        h('td', { class: 'col-num' }, `${fmtNum(p.dimensoes_mm && p.dimensoes_mm.x, 1)} × ${fmtNum(p.dimensoes_mm && p.dimensoes_mm.y, 1)} × ${fmtNum(p.dimensoes_mm && p.dimensoes_mm.z, 1)}`),
        h('td', { class: 'col-num' }, fmtNum(p.volume_mm3, 1)),
        h('td', {}, rotuloPapelConectores(p.papel_conectores)),
        h('td', {}, val.valida ? badge('Estanque e manifold', 'ok') : badge('Falhou', 'erro'))));
    }
    bloco.append(regiaoRolavel(h('table', { class: 'tabela' },
      h('thead', {}, h('tr', {},
        h('th', {}, 'Parte'), h('th', {}, 'Lado'), h('th', {}, 'Dimensões (mm)'), h('th', {}, 'Volume (mm³)'),
        h('th', {}, 'Conectores'), h('th', {}, 'Verificação'))),
      corpo), 'Partes do plano de corte'));
    if (con.aplicados) {
      const detalhesCon = h('div', { class: 'divisao-conectores' }, h('strong', {}, 'Conectores de união'));
      if (tipoCon === 'iman' || tipoCon === 'parafuso') {
        detalhesCon.append(
          h('p', {}, `${tipoCon === 'iman' ? 'Bolsos para ímanes' : 'Alojamentos para parafuso/inserto'} · Ø${fmtNum(con.diametro_buraco_mm, 3)} mm · ` +
            `profundidade ${fmtNum(con.profundidade_alojamento_mm, 2)} mm · folga radial ${fmtNum(con.folga_radial_mm, 3)} mm`),
          h('p', {}, `Parede local mínima ${fmtNum(con.espessura_local_minima_mm, 2)} mm · margem de parede ${fmtNum(con.margem_parede_mm, 2)} mm · ` +
            'alojamentos cegos nos dois lados (não é um furo passante)'));
      } else if (tipoCon === 'cauda_andorinha' || tipoCon === 'encaixe_L') {
        detalhesCon.append(
          h('p', {}, `${tipoCon === 'cauda_andorinha' ? 'Cauda de andorinha' : 'Encaixe em L'} · largura nominal ${fmtNum(con.diametro_pino_mm, 2)} mm · ` +
            `buraco ${fmtNum(con.diametro_buraco_mm, 2)} mm · folga radial ${fmtNum(con.folga_radial_mm, 3)} mm`),
          h('p', {}, `Profundidade do tenon ${fmtNum(con.profundidade_pino_mm, 2)} mm · profundidade do buraco ${fmtNum(con.profundidade_buraco_mm, 2)} mm · ` +
            `folga de fundo ${fmtNum(con.folga_fundo_mm, 2)} mm · comprimento ${fmtNum(con.comprimento_mm, 2)} mm · rotação ${fmtNum(con.rotacao_graus, 1)}°` +
            (tipoCon === 'cauda_andorinha' ? ` · ângulo ${fmtNum(con.angulo_graus, 1)}°` : ` · espessura do lábio ${fmtNum(con.espessura_mm, 2)} mm`)),
          h('p', {}, `Parede local mínima ${fmtNum(con.espessura_local_minima_mm, 2)} mm · margem de parede ${fmtNum(con.margem_parede_mm, 2)} mm · ` +
            `tenon na parte ${con.pinos_na_parte} · buraco na parte ${con.buracos_na_parte}`));
      } else {
        detalhesCon.append(
          h('p', {}, `Pino Ø${fmtNum(con.diametro_pino_mm, 3)} mm · buraco Ø${fmtNum(con.diametro_buraco_mm, 3)} mm · ` +
            `folga radial ${fmtNum(con.folga_radial_mm, 3)} mm (diametral ${fmtNum(con.folga_diametral_mm, 3)} mm)`),
          h('p', {}, `Profundidade do pino ${fmtNum(con.profundidade_pino_mm, 2)} mm · profundidade do buraco ${fmtNum(con.profundidade_buraco_mm, 2)} mm · ` +
            `folga de fundo ${fmtNum(con.folga_fundo_mm, 2)} mm`),
          h('p', {}, `Parede local mínima ${fmtNum(con.espessura_local_minima_mm, 2)} mm · margem de parede ${fmtNum(con.margem_parede_mm, 2)} mm · ` +
            `pinos na parte ${con.pinos_na_parte} · buracos na parte ${con.buracos_na_parte}`));
      }
      detalhesCon.append(
        con.profundidade_ajustada ? h('p', { class: 'nota' }, 'A profundidade foi ajustada automaticamente para não atravessar a parede; confirma os valores acima.') : null,
        h('p', { class: 'nota' }, 'A folga é explícita. O encaixe real depende do bico, do filamento e da calibração: imprime uma amostra e testa fisicamente.'));
      if (cortesLista.length > 1) {
        detalhesCon.append(h('details', {}, h('summary', {}, `Detalhe por plano de corte (${cortesLista.length})`),
          h('ul', {}, cortesLista.map((c) => {
            const ci = c.conectores || {};
            return h('li', {}, `Corte ${c.indice} · ${String(c.eixo)} · posição ${fmtNum(c.posicao_absoluta_mm, 2)} mm · ` +
              (ci.aplicados ? `${String(ci.tipo || 'pino')} × ${ci.opcoes ? ci.opcoes.numero : ''}` : 'sem conectores'));
          }))));
      }
      bloco.append(detalhesCon);
    }
    if (corte.pintura && corte.pintura.presente) {
      bloco.append(h('p', { class: 'nota' },
        '3MF pintado/multicor: a pintura original e o G-code personalizado são preservados; as novas faces de corte (tampas e conectores) usam o material/extrusor base do objeto e devem ser revistas no slicer.'));
    }
    const avisos = normalizarMensagens(plano.avisos || [], 'info');
    if (avisos.length) {
      bloco.append(h('ul', { class: 'lista-avisos' }, avisos.map((m) => h('li', {},
        badge(m.nivel === 'erro' ? 'erro' : (m.nivel === 'aviso' ? 'aviso' : 'info'), m.nivel === 'info' ? 'info' : (m.nivel === 'erro' ? 'erro' : 'aviso')),
        h('span', {}, m.texto)))));
    }
    bloco.append(h('p', { class: 'nota' }, 'Confirmar o corte cria uma pasta de saída nova. Cada parte é preparada com os perfis oficiais e validada/fatiada no slicer da marca antes de poder ser aberta. O original não é alterado.'));
    const btnAplicar = h('button', { class: 'btn btn-primario btn-grande', type: 'button', id: 'div-aplicar', disabled: d.aplicando || !plano.pode_aplicar },
      d.aplicando ? 'A cortar e a validar as peças…' : 'Confirmar e aplicar corte');
    btnAplicar.addEventListener('click', confirmarAplicarDivisao);
    bloco.append(h('div', { class: 'acoes', style: { marginTop: '14px' } }, btnAplicar));
    bloco.append(linksRelatorioDivisao(plano));
    return bloco;
  }
  // Estado aplicado
  const resumo = plano.resumo || {};
  bloco.append(h('div', { class: 'metricas' },
    metricaDivisao('Validação', resumo.todas_validadas ? 'Todas as peças' : 'Há falhas', resumo.todas_validadas ? 'validadas e fatiadas' : 'revê os erros abaixo'),
    metricaDivisao('Tempo total estimado', resumo.tempo_total_s !== null && resumo.tempo_total_s !== undefined ? fmtDuracaoSegundos(resumo.tempo_total_s) : '—', 'G-code do slicer'),
    metricaDivisao('Material total estimado', resumo.material_total_g !== null && resumo.material_total_g !== undefined ? `${fmtNum(resumo.material_total_g, 2)} g` : '—', 'G-code do slicer'),
    metricaDivisao('Suporte total estimado', resumo.suporte_total_estimado_g !== null && resumo.suporte_total_estimado_g !== undefined ? `${fmtNum(resumo.suporte_total_estimado_g, 3)} g` : '—', 'extrusões de suporte no G-code')));
  for (const p of plano.partes || []) {
    const val = p.validacao || {};
    const valida = val.valido === true;
    const est = val.estrutural || {};
    const fat = val.fatiamento || {};
    const sup = p.suporte_estimado_gcode || {};
    const cartao = h('div', { class: 'divisao-parte', id: `divisao-parte-${p.indice}` });
    cartao.append(h('div', { class: 'linha-titulo' },
      h('h4', {}, `Parte ${p.indice} · ${rotuloPapelConectores(p.papel_conectores)}`),
      valida ? badge('Validada e fatiada', 'ok') : badge('Validação falhou', 'erro')));
    cartao.append(h('p', { class: 'nota' },
      `${fmtNum(p.dimensoes_mm && p.dimensoes_mm.x, 1)} × ${fmtNum(p.dimensoes_mm && p.dimensoes_mm.y, 1)} × ${fmtNum(p.dimensoes_mm && p.dimensoes_mm.z, 1)} mm · ` +
      `${fmtNum(p.volume_mm3, 1)} mm³ · ${p.variante_suportes_escolhida || ''}`));
    if (p.variante_suportes_motivo) cartao.append(h('p', { class: 'nota' }, `Variante de suporte: ${p.variante_suportes_motivo}`));
    if (valida) {
      cartao.append(h('div', { class: 'metricas' },
        metricaDivisao('Tempo estimado', p.tempo_s ? String(p.tempo_s) : '—', 'slicer'),
        metricaDivisao('Material', p.material_g ? `${String(p.material_g)} g` : '—', 'slicer'),
        metricaDivisao('Suporte estimado', sup.suporte_g !== undefined ? `${fmtNum(sup.suporte_g, 3)} g` : '—', sup.percentagem_extrusao_suporte !== undefined ? `${fmtNum(sup.percentagem_extrusao_suporte, 1)} % da extrusão` : ''),
        metricaDivisao('Camadas', p.camadas !== null && p.camadas !== undefined ? String(p.camadas) : '—', '')));
    } else {
      const erros = [];
      if (Array.isArray(est.erros)) erros.push(...est.erros);
      if (fat.mensagem) erros.push(fat.mensagem);
      if (erros.length) cartao.append(h('ul', { class: 'lista-erros' }, erros.map((x) => h('li', {}, limparMensagem(String(x))))));
    }
    const btnAbrir = h('button', { class: 'btn btn-primario', type: 'button', id: `btn-div-abrir-${p.indice}`, disabled: !valida },
      valida ? 'Abrir no slicer' : 'Abrir no slicer (bloqueado até validar)');
    btnAbrir.addEventListener('click', () => abrirParteDivisao(p.indice));
    cartao.append(h('div', { class: 'acoes' }, btnAbrir));
    bloco.append(cartao);
  }
  const btnRevalidar = h('button', { class: 'btn btn-secundario', type: 'button', id: 'btn-div-revalidar', disabled: d.validando }, d.validando ? 'A revalidar…' : 'Revalidar peças');
  btnRevalidar.addEventListener('click', revalidarDivisao);
  const btnNovo = h('button', { class: 'btn btn-fantasma', type: 'button', id: 'btn-div-novo' }, 'Novo corte');
  btnNovo.addEventListener('click', novaTentativaDivisao);
  bloco.append(h('div', { class: 'acoes', style: { marginTop: '14px' } }, btnRevalidar, btnNovo));
  bloco.append(linksRelatorioDivisao(plano));
  bloco.append(h('p', { class: 'resultado-nota' }, 'Nunca imprimi nem enviei nada para a impressora. O original ficou intacto. O encaixe real, a remoção dos suportes e a resistência da união exigem confirmação física.'));
  return bloco;
}

function blocoCorteDivisao(diag, tid) {
  const d = estado.divisao;
  const bloco = h('div', { class: 'divisao-corte' });
  if (diag && diag.divisao_disponivel === false) {
    bloco.append(h('h4', {}, 'Plano de corte e conectores'),
      h('p', { class: 'nota' }, 'A divisão automática não se aplica a este 3MF: ' + String(diag.divisao_motivo || 'vários objetos/placas ou modificadores.') + ' Não mostro um formulário de corte que não pode ser aplicado. Exporta um STL ou um 3MF simples, ou divide no slicer.'));
    return bloco;
  }
  bloco.append(blocoFormularioCorteDivisao(diag, tid));
  if (d.planoDivisao) bloco.append(blocoPlanoDivisaoAplicado(d.planoDivisao));
  return bloco;
}

function blocoSuportesDivisao(plano) {
  const d = estado.divisao;
  const tid = divisaoTrabalhoId(plano);
  const sec = h('section', { class: 'bloco-revisao bloco-divisao', id: 'bloco-divisao', 'aria-labelledby': 'divisao-titulo' },
    h('div', { class: 'linha-titulo' },
      h('h3', { id: 'divisao-titulo', tabindex: '-1' }, 'Suportes e divisão do modelo'),
      badge('Sugestão', 'info')),
    h('p', { class: 'nota' }, 'Preparação para suportes e divisão: verifica se o modelo cabe no perfil selecionado, mede sobrehang/saliência e sugere orientação ou corte. As recomendações são sugestões, não garantias; confirma sempre no slicer e testa fisicamente.'));
  if (!tid) {
    sec.append(h('p', { class: 'nota' }, 'O diagnóstico de suportes precisa de um ficheiro carregado nesta sessão.'));
    return sec;
  }
  if (!d.diagnostico && !d.carregando && !d.erro) {
    setTimeout(() => carregarDiagnosticoDivisao(tid), 0);
  }
  if (d.carregando) sec.append(h('p', { class: 'nota', id: 'divisao-a-carregar' }, 'A medir o volume de impressão, a saliência e as orientações candidatas…'));
  if (d.erro) sec.append(erroInlineDivisao(d.erro.message || String(d.erro), () => carregarDiagnosticoDivisao(tid)));
  if (d.diagnostico) {
    sec.append(blocoDiagnosticoDivisao(d.diagnostico, tid));
    sec.append(blocoCorteDivisao(d.diagnostico, tid));
  }
  return sec;
}

/* ---------- v0.9.2 Fase 4: preparação em lote simples ---------- */

const LOTE_MAXIMO = 20;
const LOTE_PACOTES = { suportes: 'Suportes', enchimento: 'Enchimento', multicor: 'Multicor' };
const LOTE_ESTADOS = {
  pendente: 'Pendente', a_processar: 'A processar…', concluido: 'Concluído',
  requer_decisao: 'Requer decisão', erro_controlado: 'Erro controlado', cancelado: 'Cancelado',
};
const LOTE_CLASSES_ESTADO = {
  concluido: 'lote-cartao-concluido', requer_decisao: 'lote-cartao-requer_decisao',
  erro_controlado: 'lote-cartao-erro_controlado',
};
const LOTE_RESUMOS = {
  'preparado-validado': '3MF novo preparado, validado e fatiado; o original ficou intacto.',
  'preparado-sem-slicer': '3MF novo preparado e validado estruturalmente; o slicer não está instalado, por isso não houve fatiamento de teste.',
  'preparado-fatiamento-prevenido': '3MF novo preparado e validado estruturalmente; o fatiamento de teste foi evitado por segurança.',
  'preparado-fatiamento-falhou': '3MF novo preparado e validado estruturalmente; o fatiamento de teste não passou.',
  'requer_decisao': 'O plano e o diagnóstico ficaram guardados; este item espera uma decisão sobre a reparação.',
  'plano-bloqueado': 'O plano para este item tem bloqueios; nada foi aplicado.',
  'cancelado': 'Cancelado antes de ser processado.',
  'interrompido': 'A execução anterior foi interrompida; revê este item antes de tentar de novo.',
  'validacao-nao-concluida': 'O 3MF novo foi criado, mas a validação não foi concluída; nada foi aberto no slicer.',
  'validacao-estrutural-falhou': 'O 3MF novo foi criado, mas a validação estrutural falhou; não pode ser aberto.',
  'erro': 'Não foi possível preparar este item; os restantes não foram afetados.',
  'pendente': 'Ainda não foi processado.',
  'a_processar': 'A processar…',
};

function loteOtimizadorInicial() {
  const o = {};
  for (const id of Object.keys(LOTE_PACOTES)) o[id] = false;
  return o;
}

function lotePredefinicaoSelecionada() {
  const lista = Array.isArray(estado.predefinicoes) ? estado.predefinicoes : [];
  const valor = String(estado.lote.configuracao || '');
  const id = valor.startsWith('predefinicao:') ? valor.slice('predefinicao:'.length) : '';
  return lista.find((p) => p && String(p.id) === id) || null;
}

function lotePreferenciasDoPreset(pr) {
  if (!pr || typeof pr !== 'object') return { reparacao: { reparar: false, pecas: [] }, reorganizacao: { reorganizar: false }, otimizador: loteOtimizadorInicial(), abrir_no_slicer: true };
  const rep = pr.reparacao && typeof pr.reparacao === 'object' ? pr.reparacao : {};
  const reorg = pr.reorganizacao && typeof pr.reorganizacao === 'object' ? pr.reorganizacao : {};
  return {
    reparacao: { reparar: rep.reparar === true, pecas: Array.isArray(rep.pecas) ? rep.pecas.map(String) : [] },
    reorganizacao: { reorganizar: reorg.reorganizar === true },
    otimizador: {
      suportes: Boolean(pr.otimizador && pr.otimizador.suportes === true),
      enchimento: Boolean(pr.otimizador && pr.otimizador.enchimento === true),
      multicor: Boolean(pr.otimizador && pr.otimizador.multicor === true),
    },
    abrir_no_slicer: pr.abrir_no_slicer !== false,
  };
}

function loteConfiguracaoEscolhida() {
  const sel = String(estado.lote.configuracao || 'ativa');
  if (sel.startsWith('predefinicao:')) {
    const pr = lotePredefinicaoSelecionada();
    if (!pr) return null;
    const o = estado.lote.otimizador || loteOtimizadorInicial();
    return {
      predefinicao_id: String(pr.id),
      otimizador: { suportes: Boolean(o.suportes), enchimento: Boolean(o.enchimento), multicor: Boolean(o.multicor) },
    };
  }
  const base = predefinicaoConfigAtual();
  return {
    configuracao: {
      ...base,
      otimizador: {
        suportes: Boolean(estado.lote.otimizador && estado.lote.otimizador.suportes),
        enchimento: Boolean(estado.lote.otimizador && estado.lote.otimizador.enchimento),
        multicor: Boolean(estado.lote.otimizador && estado.lote.otimizador.multicor),
      },
    },
    otimizador: {
      suportes: Boolean(estado.lote.otimizador && estado.lote.otimizador.suportes),
      enchimento: Boolean(estado.lote.otimizador && estado.lote.otimizador.enchimento),
      multicor: Boolean(estado.lote.otimizador && estado.lote.otimizador.multicor),
    },
  };
}

function loteAdicionarFicheiros(lista) {
  const ficheiros = Array.from(lista || []);
  if (!ficheiros.length) return;
  let ignorados = 0;
  let cheios = 0;
  for (const f of ficheiros) {
    const nome = String((f && f.name) || '');
    if (!/\.3mf$/i.test(nome)) { ignorados += 1; continue; }
    if (estado.lote.ficheiros.length >= LOTE_MAXIMO) { cheios += 1; continue; }
    const repetido = estado.lote.ficheiros.some((x) => x && x.name === f.name && x.size === f.size && x.lastModified === f.lastModified);
    if (repetido) continue;
    estado.lote.ficheiros.push(f);
  }
  if (ignorados || cheios) {
    toast(ignorados && cheios
      ? 'Só foram adicionados ficheiros .3mf, até 20 no total.'
      : (ignorados ? 'Só foram adicionados ficheiros .3mf.' : 'Só foram adicionados ficheiros .3mf, até 20 no total.'), 'aviso', 6000);
  }
  estado.lote.erro = null;
  renderLote();
}

function loteRemoverFicheiro(indice) {
  if (estado.lote.aEnviar || estado.lote.aExecutar) return;
  if (Number.isInteger(indice) && indice >= 0 && indice < estado.lote.ficheiros.length) {
    estado.lote.ficheiros.splice(indice, 1);
    renderLote();
  }
}

function loteAtivarDestaque(el, ligado) {
  if (!el) return;
  el.classList.toggle('arrastar', Boolean(ligado));
}

function loteLimparMensagem() {
  estado.lote.erro = null;
  estado.lote.mensagem = null;
}

async function loteCarregarGuardados() {
  if (estado.lote.lotesCarregando) return;
  estado.lote.lotesCarregando = true;
  estado.lote.lotesErro = null;
  renderLote();
  try {
    const r = await api('GET', '/api/lotes');
    estado.lote.lotes = Array.isArray(r && r.lotes) ? r.lotes.filter((l) => l && l.lote_id) : [];
  } catch (e) {
    estado.lote.lotesErro = limparMensagem(e && e.message) || 'Não consegui carregar o lote.';
  } finally {
    estado.lote.lotesCarregando = false;
    renderLote();
  }
}

function loteAbrirGuardado(loteId) {
  if (estado.lote.aExecutar || estado.lote.aEnviar) return;
  const l = (estado.lote.lotes || []).find((x) => x && x.lote_id === loteId);
  if (!l) return;
  estado.lote.loteAtual = l;
  estado.lote.aberto = true;
  estado.lote.mensagem = null;
  estado.lote.erro = null;
  renderLote();
  const raiz = $('#lote-conteudo');
  const foco = raiz && raiz.querySelector('#lote-resultado');
  if (foco && foco.focus) {
    try { foco.focus({ preventScroll: true }); } catch (e) { /* opcional */ }
  }
}

async function loteEnviarEIniciar() {
  if (estado.lote.aEnviar || estado.lote.aExecutar) return;
  if (!estado.lote.ficheiros.length) {
    estado.lote.erro = 'Indica pelo menos um ficheiro .3mf para preparar em lote.';
    renderLote();
    return;
  }
  const escolha = loteConfiguracaoEscolhida();
  if (!escolha) {
    estado.lote.erro = 'Escolhe uma predefinição rápida para este lote.';
    renderLote();
    return;
  }
  estado.lote.aEnviar = true;
  estado.lote.erro = null;
  estado.lote.mensagem = null;
  estado.lote.loteAtual = null;
  renderLote();
  const ids = [];
  try {
    for (let i = 0; i < estado.lote.ficheiros.length; i += 1) {
      estado.lote.mensagem = `A enviar o ficheiro ${i + 1} de ${estado.lote.ficheiros.length}…`;
      renderLote();
      const f = estado.lote.ficheiros[i];
      const d = await api('POST', `/api/carregar?nome=${encodeURIComponent(f.name)}`, undefined, f);
      const t = d && d.trabalho;
      if (!t || !t.trabalho_id) {
        throw Object.assign(new Error('O programa não devolveu os dados de um ficheiro enviado.'), { codigo: 'resposta-invalida' });
      }
      ids.push(String(t.trabalho_id));
    }
    estado.lote.mensagem = 'A criar o lote…';
    renderLote();
    const r = await api('POST', '/api/lotes/criar', { trabalho_ids: ids, ...escolha });
    const lote = r && r.lote;
    if (!lote || !lote.lote_id) {
      throw Object.assign(new Error('O programa não devolveu o lote criado.'), { codigo: 'resposta-invalida' });
    }
    estado.lote.loteAtual = lote;
    estado.lote.aberto = true;
    estado.lote.ficheiros = [];
    estado.lote.mensagem = null;
    estado.lote.aEnviar = false;
    estado.lote.aExecutar = true;
    renderLote();
    const ex = await api('POST', '/api/lotes/executar', { lote_id: lote.lote_id });
    estado.lote.loteAtual = (ex && ex.lote) || lote;
    const estadoFinal = String((estado.lote.loteAtual && estado.lote.loteAtual.estado) || '');
    if (estadoFinal === 'cancelado') {
      estado.lote.mensagem = 'Lote cancelado.';
      toast('Lote cancelado.', 'ok', 6000);
    } else {
      estado.lote.mensagem = 'Lote concluído.';
      toast('Lote concluído.', 'ok', 6000);
    }
  } catch (e) {
    estado.lote.erro = limparMensagem(e && e.message) || 'Não consegui preparar o lote.';
    estado.lote.mensagem = null;
    if (estado.lote.loteAtual && estado.lote.loteAtual.lote_id) {
      try {
        const r = await api('GET', `/api/lotes/${encodeURIComponent(estado.lote.loteAtual.lote_id)}`);
        if (r && r.lote) estado.lote.loteAtual = r.lote;
      } catch (e2) { /* mantém o último retrato conhecido */ }
    }
  } finally {
    estado.lote.aEnviar = false;
    estado.lote.aExecutar = false;
    if (estado.tela === 'lote') renderLote();
  }
}

async function loteContinuarSemReparar(loteId, itemId) {
  if (estado.lote.aExecutar || estado.lote.aRetomar) return;
  estado.lote.aRetomar = { loteId, itemId };
  estado.lote.erro = null;
  estado.lote.mensagem = 'A retomar sem reparar a malha…';
  renderLote();
  try {
    const r = await api('POST', `/api/lotes/${encodeURIComponent(loteId)}/continuar-sem-reparar`, { item_id: itemId });
    if (r && r.lote) {
      estado.lote.loteAtual = r.lote;
      estado.lote.lotes = (estado.lote.lotes || []).map((l) => (l && l.lote_id === r.lote.lote_id ? r.lote : l));
    }
    estado.lote.mensagem = 'A malha original das peças em causa ficou intacta; o ficheiro novo foi criado a partir do mesmo plano.';
  } catch (e) {
    estado.lote.erro = limparMensagem(e && e.message) || 'Não consegui retomar este item.';
    estado.lote.mensagem = null;
    if (loteId) {
      try {
        const r = await api('GET', `/api/lotes/${encodeURIComponent(loteId)}`);
        if (r && r.lote) estado.lote.loteAtual = r.lote;
      } catch (e2) { /* mantém o último retrato conhecido */ }
    }
  } finally {
    estado.lote.aRetomar = null;
    if (estado.tela === 'lote') renderLote();
  }
}

async function loteAbrirNoSlicer(loteId, planoId) {
  if (estado.lote.aExecutar) return;
  estado.lote.erro = null;
  estado.lote.mensagem = 'A abrir no slicer…';
  renderLote();
  try {
    await api('POST', '/api/abrir', { plano_id: planoId });
    toast('Ficheiro aberto no slicer.', 'ok', 6000);
    estado.lote.mensagem = null;
    // O plano guardou aberto_em; o resultado do lote não precisa de mudar de estado.
  } catch (e) {
    estado.lote.erro = limparMensagem(e && e.message) || 'Não consegui abrir o ficheiro no slicer.';
    estado.lote.mensagem = null;
  } finally {
    if (estado.tela === 'lote') renderLote();
  }
}

async function loteCancelar(loteId) {
  if (estado.lote.aCancelar || estado.lote.aEnviar) return;
  const ok = await pedirConfirmacao({
    titulo: 'Cancelar este lote?',
    mensagem: 'Os itens ainda pendentes ficam cancelados. Os itens já preparados e os ficheiros originais não são alterados.',
    confirmar: 'Cancelar lote',
    cancelar: 'Manter lote',
    perigo: true,
  });
  if (!ok) return;
  estado.lote.aCancelar = true;
  estado.lote.erro = null;
  renderLote();
  try {
    const r = await api('POST', `/api/lotes/${encodeURIComponent(loteId)}/cancelar`, {});
    if (r && r.lote) estado.lote.loteAtual = r.lote;
    estado.lote.lotes = (estado.lote.lotes || []).map((l) => (l && l.lote_id === (r.lote && r.lote.lote_id) ? r.lote : l));
    toast('Lote cancelado.', 'ok');
  } catch (e) {
    estado.lote.erro = limparMensagem(e && e.message) || 'Não consegui cancelar o lote.';
  } finally {
    estado.lote.aCancelar = false;
    if (estado.tela === 'lote') renderLote();
  }
}

async function loteLimparRegisto(loteId) {
  if (estado.lote.aLimpar || estado.lote.aExecutar) return;
  const ok = await pedirConfirmacao({
    titulo: 'Limpar o registo deste lote?',
    mensagem: 'O registo do lote é removido. Os ficheiros preparados, os planos e os originais ficam no disco e não são alterados.',
    confirmar: 'Limpar registo do lote',
    cancelar: 'Manter registo',
    perigo: true,
  });
  if (!ok) return;
  estado.lote.aLimpar = true;
  estado.lote.erro = null;
  renderLote();
  try {
    await api('POST', `/api/lotes/${encodeURIComponent(loteId)}/limpar`, {});
    estado.lote.lotes = (estado.lote.lotes || []).filter((l) => l && l.lote_id !== loteId);
    if (estado.lote.loteAtual && estado.lote.loteAtual.lote_id === loteId) estado.lote.loteAtual = null;
    toast('Registo do lote removido.', 'ok');
  } catch (e) {
    estado.lote.erro = limparMensagem(e && e.message) || 'Não consegui limpar o registo do lote.';
  } finally {
    estado.lote.aLimpar = false;
    if (estado.tela === 'lote') renderLote();
  }
}

function loteBlocoEscolhaFicheiros() {
  const l = estado.lote;
  const ocupado = l.aEnviar || l.aExecutar;
  const sec = h('section', { class: 'lote-cartao', 'aria-labelledby': 'lote-ficheiros-titulo' },
    h('h3', { id: 'lote-ficheiros-titulo' }, 'Ficheiros .3mf para o lote'),
    h('p', { class: 'ajuda' }, 'O lote só aceita ficheiros .3mf (máximo 20). Os ficheiros originais não são alterados.'),
    h('button', { type: 'button', class: 'lote-zona-ficheiro', id: 'lote-zona-ficheiro', disabled: ocupado, 'aria-describedby': 'lote-zona-ajuda' },
      h('span', { class: 'lote-zona-icone', 'aria-hidden': 'true' }, '＋'),
      h('span', { class: 'lote-zona-forte' }, 'Larga aqui um ou mais ficheiros .3mf'),
      h('span', { class: 'lote-zona-fraca' }, 'ou clica para escolher no computador')),
    h('label', { for: 'lote-ficheiro', class: 'sr-only' }, 'Escolher ficheiros .3mf para o lote'),
    h('input', { type: 'file', id: 'lote-ficheiro', class: 'sr-only', accept: '.3mf', multiple: true, tabindex: '-1', disabled: ocupado }),
    h('p', { id: 'lote-zona-ajuda', class: 'ajuda' }, 'Nenhum slicer foi aberto automaticamente. Cada abertura é feita individualmente pelo botão «Abrir no slicer».'));
  const lista = h('div', { class: 'lote-ficheiros', id: 'lote-ficheiros', 'aria-live': 'polite' });
  if (!l.ficheiros.length) {
    lista.append(h('p', { class: 'ajuda' }, 'Nenhum ficheiro escolhido.'));
  } else {
    lista.append(h('p', { class: 'lote-contagem' }, 'Ficheiros escolhidos: ' + String(l.ficheiros.length)));
    l.ficheiros.forEach((f, i) => {
      const btn = h('button', { type: 'button', class: 'btn btn-fantasma btn-pequeno', 'aria-label': 'Remover ' + String(f.name), disabled: ocupado }, 'Remover');
      btn.addEventListener('click', () => loteRemoverFicheiro(i));
      lista.append(h('div', { class: 'lote-ficheiro' },
        h('span', { class: 'lote-ficheiro-nome', 'data-i18n-ignore': '1' }, String(f.name)),
        h('span', { class: 'lote-ficheiro-tamanho' }, f.size !== undefined ? `${fmtNum(Number(f.size) / (1024 * 1024), 2)} MB` : ''),
        btn));
    });
  }
  sec.append(lista);
  const zona = sec.querySelector('#lote-zona-ficheiro');
  const input = sec.querySelector('#lote-ficheiro');
  if (zona && input) {
    zona.addEventListener('click', () => { if (!zona.disabled) input.click(); });
    input.addEventListener('change', () => {
      const fs = input.files;
      input.value = '';
      if (fs && fs.length) loteAdicionarFicheiros(fs);
    });
    for (const evt of ['dragenter', 'dragover']) {
      zona.addEventListener(evt, (ev) => {
        ev.preventDefault();
        if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'copy';
        loteAtivarDestaque(zona, true);
      });
    }
    zona.addEventListener('dragleave', (ev) => {
      if (ev.relatedTarget && zona.contains(ev.relatedTarget)) return;
      loteAtivarDestaque(zona, false);
    });
    zona.addEventListener('drop', (ev) => {
      ev.preventDefault();
      loteAtivarDestaque(zona, false);
      const fs = ev.dataTransfer && ev.dataTransfer.files;
      if (fs && fs.length) loteAdicionarFicheiros(fs);
    });
  }
  return sec;
}

function loteBlocoConfiguracao() {
  const l = estado.lote;
  const ocupado = l.aEnviar || l.aExecutar;
  const lista = Array.isArray(estado.predefinicoes) ? estado.predefinicoes : [];
  const sel = h('select', { id: 'lote-configuracao', disabled: ocupado });
  sel.append(h('option', { value: 'ativa' }, 'Configuração ativa'));
  if (lista.length) {
    const g = h('optgroup', { label: 'Predefinição rápida' });
    for (const pr of lista) {
      if (!pr || !pr.id) continue;
      g.append(h('option', { value: `predefinicao:${String(pr.id)}` }, String(pr.nome || '')));
    }
    sel.append(g);
  } else {
    sel.append(h('option', { value: 'predefinicao:', disabled: true }, 'Predefinição rápida (nenhuma guardada)'));
  }
  const valor = String(l.configuracao || 'ativa');
  const existe = valor === 'ativa' || lista.some((p) => p && p.id && `predefinicao:${p.id}` === valor);
  sel.value = existe ? valor : 'ativa';
  if (!existe) estado.lote.configuracao = 'ativa';
  sel.addEventListener('change', () => {
    estado.lote.configuracao = sel.value;
    const pr = sel.value.startsWith('predefinicao:') ? (estado.predefinicoes || []).find((p) => p && p.id === sel.value.slice('predefinicao:'.length)) : null;
    if (pr) estado.lote.otimizador = lotePreferenciasDoPreset(pr).otimizador;
    else estado.lote.otimizador = loteOtimizadorInicial();
    renderLote();
  });
  const sec = h('section', { class: 'lote-cartao', 'aria-labelledby': 'lote-config-titulo' },
    h('h3', { id: 'lote-config-titulo' }, 'Configuração a usar neste lote'),
    h('p', { class: 'ajuda' }, 'Abre a configuração no momento em que iniciares o lote; a configuração global não é alterada.'),
    h('div', { class: 'campo' }, h('label', { for: 'lote-configuracao' }, 'Configuração do lote'), sel));
  const pr = lotePredefinicaoSelecionada();
  if (valor.startsWith('predefinicao:') && pr) {
    const prefs = lotePreferenciasDoPreset(pr);
    const partes = [prefs.abrir_no_slicer ? 'Abertura manual no slicer (o lote nunca abre sozinho)' : 'Sem abertura automática'];
    if (prefs.reorganizacao.reorganizar) partes.push('Reorganizar tabuleiros');
    if (prefs.reparacao.reparar) partes.push('Reparar a malha');
    if (prefs.reparacao.pecas.length) partes.push('Reparação seletiva');
    sec.append(h('p', { class: 'nota' }, String(pr.nome || '') + ' · ' + partes.join(' · ')));
  }
  const otim = h('fieldset', { class: 'lote-otimizador' },
    h('legend', {}, 'Otimizador de parâmetros de impressão (opcional)'),
    h('p', { class: 'ajuda' }, 'Só os pacotes disponíveis para cada ficheiro são aplicados; os restantes são ignorados com aviso.'));
  const o = l.otimizador || loteOtimizadorInicial();
  for (const id of Object.keys(LOTE_PACOTES)) {
    const chk = h('input', { type: 'checkbox', id: `lote-otim-${id}`, disabled: ocupado });
    chk.checked = o[id] === true;
    chk.addEventListener('change', () => {
      estado.lote.otimizador[id] = chk.checked;
    });
    otim.append(h('label', { class: 'lote-check', for: `lote-otim-${id}` }, chk, h('span', {}, LOTE_PACOTES[id])));
  }
  sec.append(otim);
  return sec;
}

function loteBlocoAcoes() {
  const l = estado.lote;
  const ocupado = l.aEnviar || l.aExecutar;
  const acoes = h('div', { class: 'lote-acoes' });
  const btn = h('button', { class: 'btn btn-primario btn-grande', type: 'button', id: 'lote-iniciar',
    disabled: ocupado || !l.ficheiros.length }, ocupado ? (l.aEnviar ? 'A enviar e a preparar…' : 'A preparar o lote…') : 'Iniciar preparação em lote');
  btn.addEventListener('click', loteEnviarEIniciar);
  acoes.append(btn);
  if (l.aExecutar) acoes.append(h('p', { class: 'ajuda', role: 'status' }, l.mensagem || 'A preparar o lote…'));
  return acoes;
}

function loteBadgeEstado(estadoItem) {
  const est = String(estadoItem || 'pendente');
  const tipo = est === 'concluido' ? 'ok' : (est === 'requer_decisao' ? 'aviso' : (est === 'erro_controlado' ? 'erro' : 'info'));
  return badge(LOTE_ESTADOS[est] || est, tipo);
}

function loteBlocoDiagnostico(item) {
  const dec = item && item.decisao && typeof item.decisao === 'object' ? item.decisao : null;
  if (!dec) return null;
  const diag = dec.diagnostico && typeof dec.diagnostico === 'object' ? dec.diagnostico : {};
  const pecas = Array.isArray(dec.pecas) ? dec.pecas : [];
  const sec = h('div', { class: 'lote-decisao' },
    h('h4', {}, 'Diagnóstico da reparação'),
    h('p', { class: 'lote-decisao-motivo' }, dec.falha_reparacao
      ? 'A reparação local falhou sem alterar o original. Podes continuar sem reparar as peças em causa.'
      : 'A reparação automática segura não pode ser aplicada às peças em causa. O plano e o diagnóstico ficaram guardados; podes continuar sem reparar a malha.'));
  if (pecas.length) {
    sec.append(h('h5', {}, 'Peças em causa'));
    const lista = h('ul', { class: 'lote-pecas' });
    for (const p of pecas) {
      if (!p || typeof p !== 'object') continue;
      lista.append(h('li', {},
        h('strong', { 'data-i18n-ignore': '1' }, String(p.nome || p.objeto || p.id || '—')),
        p.motivo ? h('span', { class: 'lote-peca-motivo', 'data-i18n-ignore': '1' }, ' — ' + String(p.motivo)) : null));
    }
    sec.append(lista);
  }
  const comProb = Array.isArray(diag.pecas_com_problemas) ? diag.pecas_com_problemas : [];
  if (comProb.length) {
    sec.append(h('p', { class: 'nota' }, 'Problemas detetados: ' + String(comProb.length)));
    const detalhes = h('details', { class: 'lote-detalhes' }, h('summary', {}, 'Ver diagnóstico por peça'));
    const ul = h('ul', { class: 'lote-pecas' });
    for (const p of comProb) {
      const txt = Array.isArray(p.problemas_texto) && p.problemas_texto.length
        ? p.problemas_texto.map(String).join('; ')
        : 'Sem descrição detalhada.';
      ul.append(h('li', { 'data-i18n-ignore': '1' },
        String(p.nome || p.objeto || p.id || '—') + ' — ' + txt));
    }
    detalhes.append(ul);
    sec.append(detalhes);
  }
  if (dec.operacao) sec.append(h('p', { class: 'nota' }, 'Operação pedida: ' + String(dec.operacao === 'reparar' ? 'reparação simples' : 'reparação seletiva por peça')));
  const tent = dec.tentativa && typeof dec.tentativa === 'object' ? dec.tentativa : {};
  if (dec.mensagem) {
    sec.append(h('details', { class: 'lote-detalhes' }, h('summary', {}, 'Detalhe técnico (opcional)'),
      h('p', { 'data-i18n-ignore': '1' }, limparMensagem(String(dec.mensagem)))));
  }
  const btn = h('button', { class: 'btn btn-primario btn-pequeno', type: 'button', id: `lote-continuar-${String(item.item_id)}`,
    disabled: Boolean(estado.lote.aRetomar) || estado.lote.aExecutar || estado.lote.aEnviar }, 'Continuar sem reparar');
  btn.addEventListener('click', () => loteContinuarSemReparar(estado.lote.loteAtual && estado.lote.loteAtual.lote_id, item.item_id));
  sec.append(h('div', { class: 'lote-decisao-acoes' }, btn));
  return sec;
}

function loteAvisos(item, campo, rotulo) {
  const lista = Array.isArray(item[campo]) ? item[campo] : [];
  if (!lista.length) return null;
  const det = h('details', { class: 'lote-detalhes' }, h('summary', {}, rotulo, ' (', String(lista.length), ')'));
  const ul = h('ul', { class: 'lote-avisos' });
  for (const a of lista) {
    if (!a || typeof a !== 'object') continue;
    const nivel = String(a.nivel || 'aviso');
    const tipo = nivel === 'erro' ? 'erro' : (nivel === 'info' ? 'info' : 'aviso');
    const etiqueta = tipo === 'erro' ? 'Erro' : (tipo === 'info' ? 'Info' : 'Aviso');
    ul.append(h('li', {}, badge(etiqueta, tipo), h('span', { 'data-i18n-ignore': '1' }, ' ' + String(a.mensagem || a.codigo || ''))));
  }
  det.append(ul);
  return det;
}

function loteCartaoItem(item, loteId) {
  const est = String(item.estado || 'pendente');
  const aberto = Boolean(item.pode_abrir === true && item.plano_id);
  const cartao = h('article', { class: `lote-cartao-item ${LOTE_CLASSES_ESTADO[est] || ''}`, 'aria-labelledby': `lote-cartao-titulo-${item.item_id}` },
    h('div', { class: 'lote-cartao-cabeca' },
      h('h4', { id: `lote-cartao-titulo-${item.item_id}`, 'data-i18n-ignore': '1' }, `${Number(item.ordem) || 0}. ${String(item.nome || '—')}`),
      loteBadgeEstado(est)),
    h('p', { class: 'lote-cartao-resumo' }, LOTE_RESUMOS[String(item.resumo_codigo || '')] || LOTE_RESUMOS.erro));
  if (est === 'requer_decisao') {
    const dec = loteBlocoDiagnostico(item);
    if (dec) cartao.append(dec);
  }
  if (item.erro && typeof item.erro === 'object') {
    const bloco = h('div', { class: 'lote-erro', role: 'alert' },
      h('strong', {}, 'Erro controlado'),
      h('p', { 'data-i18n-ignore': '1' }, String(item.erro.codigo || 'erro')),
      h('p', { 'data-i18n-ignore': '1' }, limparMensagem(String(item.erro.mensagem || ''))));
    cartao.append(bloco);
  }
  const val = item.validacao && typeof item.validacao === 'object' ? item.validacao : null;
  if (val) {
    const metricas = h('div', { class: 'lote-validacao' });
    const estOk = val.estrutural_ok === true;
    metricas.append(badge(estOk ? 'Validação estrutural confirmada' : 'Validação estrutural falhou', estOk ? 'ok' : 'erro'));
    if (val.fatiamento_ok === true) metricas.append(badge('Fatiamento de teste confirmado', 'ok'));
    else if (val.fatiamento_codigo === 'slicer-ausente') metricas.append(badge('Sem slicer', 'aviso'));
    else metricas.append(badge('Fatiamento de teste não concluído', 'aviso'));
    cartao.append(metricas);
    if (Array.isArray(val.estrutural_erros) && val.estrutural_erros.length) {
      cartao.append(h('ul', { class: 'lote-erros', 'data-i18n-ignore': '1' }, val.estrutural_erros.map((x) => h('li', {}, limparMensagem(String(x))))));
    }
    if (val.fatiamento_codigo === 'slicer-ausente') {
      cartao.append(h('p', { class: 'ajuda' }, 'O ficheiro novo está preparado e validado estruturalmente, mas sem o slicer não houve fatiamento de teste; o botão de abrir fica bloqueado até uma validação completa.'));
    } else if (val.fatiamento_mensagem && val.fatiamento_ok !== true) {
      cartao.append(h('p', { class: 'ajuda', 'data-i18n-ignore': '1' }, limparMensagem(String(val.fatiamento_mensagem))));
    }
  }
  if (item.saida_3mf) {
    cartao.append(h('p', { class: 'ajuda' }, 'Caminho do ficheiro preparado'),
      h('p', { class: 'caminho lote-caminho' }, String(item.saida_3mf)));
  }
  const av = loteAvisos(item, 'avisos', 'Avisos deste item');
  if (av) cartao.append(av);
  const avPlano = loteAvisos(item, 'avisos_plano', 'Avisos do plano');
  if (avPlano) cartao.append(avPlano);
  const acoes = h('div', { class: 'lote-cartao-acoes' });
  if (aberto) {
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: `lote-abrir-${item.item_id}` }, 'Abrir no slicer');
    btn.addEventListener('click', () => loteAbrirNoSlicer(loteId, item.plano_id));
    acoes.append(btn);
  }
  if (acoes.childNodes.length) cartao.append(acoes);
  return cartao;
}

function loteBlocoResultado() {
  const l = estado.lote;
  const lote = l.loteAtual;
  if (!lote || !lote.lote_id) return null;
  const res = lote.resumo && typeof lote.resumo === 'object' ? lote.resumo : {};
  const sec = h('section', { class: 'lote-resultado', id: 'lote-resultado', tabindex: '-1', 'aria-labelledby': 'lote-resultado-titulo' },
    h('div', { class: 'linha-titulo' },
      h('h3', { id: 'lote-resultado-titulo' }, 'Resultado do lote'),
      lote.estado === 'concluido' ? badge('Concluído', 'ok') : (lote.estado === 'cancelado' ? badge('Cancelado', 'info') : badge('Em curso', 'info'))),
    h('p', { class: 'nota' }, 'Nenhum slicer foi aberto automaticamente. Cada abertura é feita individualmente pelo botão «Abrir no slicer».')
  );
  const cfg = lote.configuracao && typeof lote.configuracao === 'object' ? lote.configuracao : {};
  const origem = cfg.origem === 'predefinicao' ? `Predefinição rápida: ${String(cfg.predefinicao_nome || '')}` : 'Configuração ativa';
  sec.append(h('p', { class: 'nota' }, origem));
  const chat = h('div', { class: 'lote-resumo' });
  for (const par of [['Total de itens', res.total], ['Concluído', res.concluido], ['Requer decisão', res.requer_decisao],
    ['Erro controlado', res.erro_controlado], ['Pendente', res.pendente], ['Cancelado', res.cancelado]]) {
    chat.append(h('div', { class: 'lote-resumo-item' }, h('span', { class: 'lote-resumo-rotulo' }, par[0]), h('strong', {}, String(par[1] === undefined ? 0 : par[1]))));
  }
  sec.append(chat);
  const acoes = h('div', { class: 'lote-acoes' });
  if (lote.estado === 'em_curso' || lote.estado === 'pendente') {
    const btnCancel = h('button', { class: 'btn btn-perigo btn-pequeno', type: 'button', disabled: l.aCancelar || l.aEnviar }, l.aCancelar ? 'A cancelar…' : 'Cancelar lote');
    btnCancel.addEventListener('click', () => loteCancelar(lote.lote_id));
    acoes.append(btnCancel);
  }
  if (lote.estado === 'concluido' || lote.estado === 'cancelado') {
    const btnLimpar = h('button', { class: 'btn btn-fantasma btn-pequeno', type: 'button', disabled: l.aLimpar || l.aExecutar }, l.aLimpar ? 'A limpar…' : 'Limpar registo do lote');
    btnLimpar.addEventListener('click', () => loteLimparRegisto(lote.lote_id));
    acoes.append(btnLimpar);
  }
  if (acoes.childNodes.length) sec.append(acoes);
  const itens = Array.isArray(lote.itens) ? lote.itens : [];
  for (const item of itens) {
    if (item && item.item_id) sec.append(loteCartaoItem(item, lote.lote_id));
  }
  return sec;
}

function loteBlocoGuardados() {
  const l = estado.lote;
  const lista = Array.isArray(l.lotes) ? l.lotes : [];
  const sec = h('section', { class: 'lote-cartao', 'aria-labelledby': 'lote-guardados-titulo' },
    h('h3', { id: 'lote-guardados-titulo' }, 'Lotes guardados'));
  if (l.lotesCarregando && !lista.length) {
    sec.append(h('p', { class: 'ajuda', role: 'status' }, 'A carregar o lote…'));
    return sec;
  }
  if (l.lotesErro) {
    sec.append(h('p', { class: 'painel-aviso', role: 'alert', 'data-i18n-ignore': '1' }, String(l.lotesErro)));
    const btn = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button' }, 'Tentar de novo');
    btn.addEventListener('click', loteCarregarGuardados);
    sec.append(btn);
    return sec;
  }
  if (!lista.length) {
    sec.append(h('p', { class: 'ajuda' }, 'Sem lotes guardados.'));
    return sec;
  }
  for (const lote of lista) {
    if (!lote || !lote.lote_id) continue;
    const res = lote.resumo && typeof lote.resumo === 'object' ? lote.resumo : {};
    const linha = h('div', { class: 'lote-guardado' },
      h('div', {},
        h('strong', {}, `Lote ${String(lote.lote_id).slice(0, 8)}`),
        h('p', { class: 'nota' }, `${String(lote.criado_em || '')} · ${String(res.total || 0)} itens · ${Number(res.concluido || 0)} concluídos · ${Number(res.requer_decisao || 0)} requerem decisão · ${Number(res.erro_controlado || 0)} erros`)),
      h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: `lote-guardado-${String(lote.lote_id).slice(0, 8)}` }, 'Abrir'));
    const btn = linha.querySelector('button');
    btn.addEventListener('click', () => loteAbrirGuardado(lote.lote_id));
    sec.append(linha);
  }
  return sec;
}

function renderLote() {
  const raiz = $('#lote-conteudo');
  if (!raiz) return;
  const foco = capturarFoco(raiz);
  limpar(raiz);
  const l = estado.lote;
  const ocupado = l.aEnviar || l.aExecutar;
  const cab = h('div', { class: 'lote-cabeca' },
    h('p', { class: 'sobretitulo' }, 'Vários ficheiros, o mesmo cuidado'),
    h('h2', { class: 'titulo-tela', id: 'lote-titulo' }, 'Preparação em lote'),
    h('p', { class: 'intro' }, 'Escolhe até 20 ficheiros .3mf, uma configuração e corre a preparação em sequência. Cada item é isolado: um bloqueio ou decisão num ficheiro não para os restantes nem altera os originais.'));
  const aviso = h('div', { class: 'lote-cabeca-acoes' });
  const btnCarregar = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', disabled: l.lotesCarregando || ocupado, title: 'Lotes guardados' }, 'Lotes guardados');
  btnCarregar.addEventListener('click', () => {
    estado.lote.aberto = false;
    estado.lote.loteAtual = null;
    estado.lote.mensagem = null;
    estado.lote.erro = null;
    renderLote();
    loteCarregarGuardados();
    const alvo = $('#lote-guardados');
    if (alvo && alvo.scrollIntoView) {
      try { alvo.scrollIntoView({ block: 'nearest' }); } catch (e) { /* opcional */ }
    }
  });
  aviso.append(btnCarregar);
  cab.append(aviso);
  raiz.append(cab);
  if (l.erro) {
    raiz.append(h('div', { class: 'painel-aviso lote-aviso', role: 'alert' }, String(l.erro)));
  }
  if (l.mensagem) {
    raiz.append(h('p', { class: 'lote-mensagem', role: 'status' }, String(l.mensagem)));
  }
  if (!l.aberto || !l.loteAtual) {
    raiz.append(h('div', { class: 'lote-grelha-inicio' },
      h('div', { class: 'lote-coluna' }, loteBlocoEscolhaFicheiros(), loteBlocoConfiguracao(), loteBlocoAcoes()),
      h('div', { class: 'lote-coluna', id: 'lote-guardados' }, loteBlocoGuardados())));
  } else {
    const acoes = h('div', { class: 'lote-acoes lote-topo' });
    const btnNovo = h('button', { class: 'btn btn-secundario btn-pequeno', type: 'button', id: 'lote-novo' }, 'Novo lote');
    btnNovo.addEventListener('click', () => {
      if (l.aExecutar) return;
      estado.lote.aberto = false;
      estado.lote.loteAtual = null;
      estado.lote.mensagem = null;
      estado.lote.erro = null;
      renderLote();
    });
    acoes.append(btnNovo);
    raiz.append(acoes);
    const bloco = loteBlocoResultado();
    if (bloco) raiz.append(bloco);
  }
  if (foco) restaurarFoco(foco, '#lote-titulo');
}

function abrirLote() {
  estado.lote.aberto = Boolean(estado.lote.loteAtual && estado.lote.loteAtual.lote_id && estado.lote.aberto);
  mostrarTela('lote');
  renderLote();
  if (!estado.lote.lotes.length && !estado.lote.lotesCarregando && !estado.lote.lotesErro) loteCarregarGuardados();
}

/* ---------- Arranque final ---------- */

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', iniciar, { once: true });
} else {
  iniciar();
}
