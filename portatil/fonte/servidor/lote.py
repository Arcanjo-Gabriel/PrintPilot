"""Preparação em lote simples (v0.9.2 Fase 4).

O lote é uma fila persistente de trabalhos ``.3mf`` já carregados. Cada item é
preparado sequencialmente com o mesmo fluxo unitário (proposta → aplicação →
validação), mas com isolamento total: uma falha ou uma decisão pendente num
item nunca impede os restantes e nunca altera os ficheiros originais.

Garantias desta camada:

- a configuração ativa ou uma predefinição rápida é resolvida para um retrato
  validado e guardada no lote; o estado global (assistente/slots) não muda;
- o otimizador só recebe pacotes disponíveis para cada plano; os que não se
  aplicam são ignorados com aviso e o item continua;
- quando a reparação pedida não é segura (peças não elegíveis, p. ex.
  não-manifold ou pintadas com defeito), o item fica ``requer_decisao`` com o
  plano e o diagnóstico guardados, sem aplicar nem alterar nada;
- a continuação sem reparar reutiliza o mesmo plano/SHA e só retira as
  reparações em causa, tal como o fluxo unitário; os outros itens ficam
  intactos;
- nunca abre o slicer, nunca imprime e nunca chama IA nem comparação de
  fatiamento; a pasta de saída de cada item é nova e o original não é tocado.
"""
from __future__ import annotations

import copy
import json
import re
import uuid
from contextlib import contextmanager
from pathlib import Path

from motor.bloqueio import bloquear
from motor.caminhos import dados_dir
from motor.erros import ErroPreparacao
from motor.ficheiro import escrever_texto_atomico
from motor.otimizador_impressao import PACOTES, normalizar_pacotes
from motor.regras import obter_regras
from motor.tempo import agora_iso
from motor.tipos_peca import validar_nota_utilizador, validar_tipo_peca

from . import assistente, predefinicoes, servico

SCHEMA = 1
MAXIMO_ITENS = 20
_LOTE_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_PACOTES_IDS = tuple(p[0] for p in PACOTES)

MSG_PEDIDO = "Pedido de lote inválido. Nada foi preparado."
MSG_VAZIO = "Indica pelo menos um trabalho .3mf para preparar em lote. Nada foi preparado."
MSG_LIMITE = f"O lote aceita no máximo {MAXIMO_ITENS} trabalhos por pedido. Nada foi preparado."
MSG_CFG_INVALIDA = "A configuração do lote é inválida. Nada foi preparado."
MSG_CFG_INDISPONIVEL = (
    "A configuração do lote não está disponível no catálogo desta máquina "
    "(impressora, perfil ou bico em falta). Nada foi preparado."
)
MSG_LOTE_NAO_ENCONTRADO = "O lote indicado não existe."
MSG_ITEM_NAO_ENCONTRADO = "O item indicado não existe neste lote."
MSG_ITEM_INVALIDO = "O item indicado não está à espera de uma decisão."


def _agora() -> str:
    return agora_iso()


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _dir() -> Path:
    return (dados_dir() / "lotes").resolve()


def _caminho(lote_id: str) -> Path:
    return _dir() / f"{lote_id}.json"


def _validar_lote_id(lote_id, *, nao_encontrado: bool = False) -> str:
    lid = lote_id.strip() if isinstance(lote_id, str) else ""
    if not isinstance(lote_id, str) or not _LOTE_ID.fullmatch(lid):
        if nao_encontrado:
            raise ErroPreparacao("lote-nao-encontrado", MSG_LOTE_NAO_ENCONTRADO)
        raise ErroPreparacao("lote-invalido", "Identificador de lote inválido.")
    return lid


@contextmanager
def _bloqueio_lote(lote_id: str, *, acao: bool = False, timeout: float = 30.0):
    tipo = "lote-acao" if acao else "lote-doc"
    with bloquear(f"{tipo}:{_caminho(lote_id)}", timeout=timeout,
                  descricao="preparação em lote"):
        yield


@contextmanager
def _acao_curta(lote_id: str):
    """Lock de ação sem espera longa: outra execução/aprovação dá conflito 409."""
    try:
        with _bloqueio_lote(lote_id, acao=True, timeout=0.2):
            yield
    except ErroPreparacao as e:
        if e.codigo == "bloqueio-ocupado":
            raise ErroPreparacao("lote-em-curso", "O lote está a ser processado agora. Tenta outra vez dentro de momentos.") from e
        raise


def _item_id_novo(existentes: set[str]) -> str:
    iid = uuid.uuid4().hex[:12]
    while iid in existentes:
        iid = uuid.uuid4().hex[:12]
    return iid


# ---- validação da configuração do lote ------------------------------------

CAMPOS_CONFIG = (
    "impressora", "perfil_id", "marca_id", "bico_mm", "objetivo", "tipo_peca",
    "nota_utilizador", "filamento", "reorganizacao", "reparacao", "abrir_no_slicer",
    "otimizador",
)


def _cfg_invalida(mensagem: str = MSG_CFG_INVALIDA, codigo: str = "lote-configuracao-invalida") -> ErroPreparacao:
    return ErroPreparacao(codigo, mensagem)


def _validar_config_snapshot(item) -> dict:
    """Valida um retrato de configuração com as mesmas regras da Fase 3."""
    if not isinstance(item, dict):
        raise _cfg_invalida()
    if set(item) - set(CAMPOS_CONFIG):
        raise _cfg_invalida("A configuração do lote contém campos desconhecidos. Nada foi preparado.")
    try:
        cfg = predefinicoes._validar_config({k: item.get(k) for k in CAMPOS_CONFIG})
    except ErroPreparacao as e:
        raise _cfg_invalida("A configuração do lote é inválida. " + str(e.mensagem or "")) from e
    objetivos = obter_regras().get("stl", {}).get("objetivos", {})
    if cfg["objetivo"] not in objetivos:
        raise _cfg_invalida("O objetivo indicado na configuração do lote não existe nas regras locais. Nada foi preparado.")
    try:
        maquina, bico_ok, _ignorados = predefinicoes._verificar_impressora(cfg)
    except ErroPreparacao as e:
        raise _cfg_invalida("A configuração do lote é inválida. " + str(e.mensagem or "")) from e
    if maquina is None or not bico_ok:
        raise _cfg_invalida(MSG_CFG_INDISPONIVEL, "lote-configuracao-indisponivel")
    return {
        "impressora": str(maquina.get("id") or ""),
        "perfil_id": str(maquina.get("perfil_id") or maquina.get("id") or ""),
        "marca_id": str(maquina.get("marca_id") or cfg["marca_id"]),
        "bico_mm": cfg["bico_mm"], "objetivo": cfg["objetivo"],
        "tipo_peca": cfg["tipo_peca"], "nota_utilizador": cfg["nota_utilizador"],
        "filamento": copy.deepcopy(cfg["filamento"]),
        "reorganizacao": copy.deepcopy(cfg["reorganizacao"]),
        "reparacao": copy.deepcopy(cfg["reparacao"]),
        "abrir_no_slicer": bool(cfg["abrir_no_slicer"]),
        "otimizador": copy.deepcopy(cfg["otimizador"]),
    }


def _config_ativa() -> dict:
    """Retrato da configuração ativa, sem alterar nada no disco."""
    cfg_ass = assistente.ler()
    try:
        slots = servico.ler_slots()
    except ErroPreparacao as e:
        raise _cfg_invalida("A configuração ativa do lote não pode ser lida. " + str(e.mensagem or "")) from e
    objetivos = obter_regras().get("stl", {}).get("objetivos", {}) or {}
    objetivo = "equilibrado" if "equilibrado" in objetivos else (next(iter(objetivos), ""))
    bruto = {
        "impressora": cfg_ass.get("impressora_id") or cfg_ass.get("impressora"),
        "perfil_id": cfg_ass.get("perfil_id") or cfg_ass.get("impressora_id") or cfg_ass.get("impressora"),
        "marca_id": cfg_ass.get("marca_id"), "bico_mm": cfg_ass.get("bico_mm"),
        "objetivo": objetivo, "tipo_peca": "auto", "nota_utilizador": "",
        "filamento": slots,
        "reorganizacao": {"reorganizar": False},
        "reparacao": {"reparar": False, "pecas": []},
        "abrir_no_slicer": bool(cfg_ass.get("abrir_no_slicer", True)),
        "otimizador": normalizar_pacotes(None),
    }
    cfg = _validar_config_snapshot(bruto)
    cfg["origem"] = "ativa"
    return cfg


def _resolver_configuracao(dados: dict) -> dict:
    tem_preset = "predefinicao_id" in dados and dados.get("predefinicao_id") is not None
    tem_cfg = "configuracao" in dados and dados.get("configuracao") is not None
    if tem_preset and tem_cfg:
        raise _cfg_invalida(
            "Escolhe a configuração ativa ou uma predefinição rápida, não ambas. Nada foi preparado.",
            "lote-configuracao-conflito",
        )
    if tem_preset:
        r = predefinicoes.resolver_para_lote(dados.get("predefinicao_id"))
        bruta = r.get("config") if isinstance(r.get("config"), dict) else {}
        cfg = _validar_config_snapshot({k: bruta.get(k) for k in CAMPOS_CONFIG})
        cfg["predefinicao_id"] = str(bruta.get("predefinicao_id") or "")
        cfg["predefinicao_nome"] = str(bruta.get("predefinicao_nome") or "")
        cfg["origem"] = "predefinicao"
    elif tem_cfg:
        cfg = _validar_config_snapshot(dados.get("configuracao"))
        cfg["origem"] = "ativa"
    else:
        cfg = _config_ativa()
    if "otimizador" in dados and dados.get("otimizador") is not None:
        try:
            cfg["otimizador"] = normalizar_pacotes(dados.get("otimizador"))
        except ErroPreparacao as e:
            raise _cfg_invalida("A escolha do otimizador do lote é inválida. " + str(e.mensagem or "")) from e
    return cfg


# ---- persistência ---------------------------------------------------------

def _validar_doc(doc, lote_id: str) -> dict:
    if not isinstance(doc, dict) or doc.get("schema") != SCHEMA or doc.get("lote_id") != lote_id:
        raise ErroPreparacao("lote-corrompido", "O ficheiro do lote não tem a forma esperada. Nada foi alterado.")
    if not isinstance(doc.get("configuracao"), dict) or not isinstance(doc.get("itens"), list):
        raise ErroPreparacao("lote-corrompido", "O ficheiro do lote não tem a forma esperada. Nada foi alterado.")
    if doc.get("estado") not in ("pendente", "em_curso", "concluido", "cancelado"):
        raise ErroPreparacao("lote-corrompido", "O ficheiro do lote não tem a forma esperada. Nada foi alterado.")
    return doc


def _ler(lote_id: str) -> dict:
    p = _caminho(lote_id)
    if not p.is_file():
        raise ErroPreparacao("lote-nao-encontrado", MSG_LOTE_NAO_ENCONTRADO)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ErroPreparacao("lote-corrompido", "O ficheiro do lote existe mas não é legível. Nada foi alterado.") from e
    return _validar_doc(doc, lote_id)


def _gravar(doc: dict) -> None:
    doc["atualizado_em"] = _agora()
    doc["resumo"] = _resumo(doc)
    _dir().mkdir(parents=True, exist_ok=True)
    escrever_texto_atomico(_caminho(doc["lote_id"]), _json(doc))


def _resumo(doc: dict) -> dict:
    contagens = {"pendente": 0, "a_processar": 0, "concluido": 0, "requer_decisao": 0,
                 "erro_controlado": 0, "cancelado": 0}
    for item in doc.get("itens", []):
        est = str(item.get("estado") or "")
        if est in contagens:
            contagens[est] += 1
    total = len(doc.get("itens", []))
    return {"total": total, **contagens, "por_terminar": total - contagens["concluido"]}


def _publico(doc: dict) -> dict:
    pub = copy.deepcopy(doc)
    pub["resumo"] = _resumo(doc)
    for item in pub.get("itens", []):
        dec = item.get("decisao")
        if isinstance(dec, dict):
            dec.pop("tentativa", None)
    return pub


def _localizar_item(doc: dict, item_id) -> dict:
    if isinstance(item_id, str):
        encontrado = next((i for i in doc.get("itens", []) if i.get("item_id") == item_id), None)
        if encontrado is not None:
            return encontrado
    raise ErroPreparacao("lote-item-nao-encontrado", MSG_ITEM_NAO_ENCONTRADO)


@contextmanager
def _doc_mudanca(lote_id: str):
    """Lê, permite alterar e grava o documento sob lock de documento."""
    with _bloqueio_lote(lote_id, acao=False, timeout=30.0):
        doc = _ler(lote_id)
        yield doc
        _gravar(doc)


# ---- criação --------------------------------------------------------------

def _validar_trabalhos(trabalho_ids) -> list[dict]:
    if not isinstance(trabalho_ids, list) or not trabalho_ids:
        raise ErroPreparacao("lote-invalido", MSG_VAZIO)
    if len(trabalho_ids) > MAXIMO_ITENS:
        raise ErroPreparacao("lote-invalido", MSG_LIMITE)
    vistos: set[str] = set()
    itens: list[dict] = []
    for bruto in trabalho_ids:
        if not isinstance(bruto, str) or not bruto.strip():
            raise ErroPreparacao("lote-invalido", "Todos os trabalhos do lote têm de ter um identificador válido. Nada foi preparado.")
        tid = bruto.strip()
        if tid in vistos:
            raise ErroPreparacao("lote-invalido", "O lote tem trabalhos repetidos. Nada foi preparado.")
        vistos.add(tid)
        try:
            t = servico.obter_trabalho(tid)
        except ErroPreparacao as e:
            if e.codigo in ("id-invalido", "trabalho-inexistente"):
                raise ErroPreparacao("lote-invalido", "Um dos trabalhos do lote não existe ou já não está carregado. Nada foi preparado.") from e
            raise
        nome = str(t.get("nome") or "")
        if Path(nome).suffix.lower() != ".3mf":
            raise ErroPreparacao("lote-ficheiro-invalido",
                                 f"O trabalho {nome!r} não é um ficheiro .3mf; o lote só aceita 3MF. Nada foi preparado.")
        itens.append({"trabalho_id": tid, "nome": nome})
    return itens


def criar(dados: dict) -> dict:
    """Cria um lote pendente a partir de trabalhos já carregados (sem executar)."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("lote-pedido-invalido", MSG_PEDIDO)
    permitidos = {"trabalho_ids", "predefinicao_id", "configuracao", "otimizador"}
    if set(dados) - permitidos:
        raise ErroPreparacao("lote-pedido-invalido", "O pedido de lote contém campos desconhecidos. Nada foi preparado.")
    trabalhos = _validar_trabalhos(dados.get("trabalho_ids"))
    config = _resolver_configuracao(dados)
    lid = str(uuid.uuid4())
    while _caminho(lid).exists():
        lid = str(uuid.uuid4())
    agora = _agora()
    existentes: set[str] = set()
    itens = []
    for pos, t in enumerate(trabalhos, 1):
        iid = _item_id_novo(existentes)
        existentes.add(iid)
        itens.append({
            "item_id": iid, "ordem": pos, "trabalho_id": t["trabalho_id"],
            "nome": t["nome"], "estado": "pendente", "criado_em": agora,
            "avisos": [], "avisos_plano": [],
        })
    doc = {
        "schema": SCHEMA, "lote_id": lid, "criado_em": agora, "atualizado_em": agora,
        "estado": "pendente", "configuracao": config, "itens": itens,
        "nunca_abre_slicer": True, "nunca_imprime": True, "nunca_usa_ia": True,
    }
    with _bloqueio_lote(lid, acao=True, timeout=30.0):
        _gravar(doc)
    return {"lote": _publico(doc)}


# ---- execução -------------------------------------------------------------

def _aviso(campo: str, codigo: str, mensagem: str, *, valor=None, motivo: str | None = None,
           nivel: str = "aviso") -> dict:
    a = {"campo": campo, "codigo": codigo, "nivel": nivel, "mensagem": mensagem}
    if valor is not None:
        a["valor"] = valor
    if motivo:
        a["motivo"] = str(motivo)
    return a


def _peca_reparavel(p: dict) -> bool:
    prob = p.get("problemas") if isinstance(p.get("problemas"), dict) else {}
    return bool(p.get("elegivel") is True and p.get("tem_problemas") is True
                and not (int(prob.get("arestas_nao_manifold") or 0) > 0))


def _peca_publica(p: dict, motivo_padrao: str = "") -> dict:
    return {
        "id": str(p.get("id") or ""), "membro": str(p.get("membro") or ""),
        "objeto": str(p.get("objeto") or ""), "nome": str(p.get("nome") or ""),
        "motivo": str(p.get("motivo") or p.get("nao_elegivel_motivo") or motivo_padrao)[:400],
    }


def _diagnostico_reparacao(plano: dict) -> tuple[list[dict], dict]:
    ma = plano.get("malhas_avancado") if isinstance(plano.get("malhas_avancado"), dict) else {}
    rp = ma.get("reparacao_pecas") if isinstance(ma.get("reparacao_pecas"), dict) else {}
    pecas = [p for p in (rp.get("pecas") if isinstance(rp.get("pecas"), list) else []) if isinstance(p, dict)]
    resumo = {
        "disponivel": bool(rp.get("disponivel")),
        "motivo": str(rp.get("motivo") or ""),
        "total_pecas": len(pecas),
        "com_problemas": int(rp.get("com_problemas") or 0),
        "elegiveis_com_defeito": [str(x) for x in (rp.get("elegiveis_com_defeito") or [])],
        "pecas_com_problemas": [
            {
                "id": str(p.get("id") or ""), "nome": str(p.get("nome") or ""),
                "objeto": str(p.get("objeto") or ""), "membro": str(p.get("membro") or ""),
                "elegivel": bool(p.get("elegivel")),
                "problemas": copy.deepcopy(p.get("problemas") or {}),
                "problemas_texto": copy.deepcopy(p.get("problemas_texto") or []),
                "nao_elegivel_motivo": str(p.get("nao_elegivel_motivo") or ""),
                "tem_pintura": bool(p.get("tem_pintura")),
                "atributos_por_triangulo": copy.deepcopy(p.get("atributos_por_triangulo") or []),
            }
            for p in pecas if p.get("tem_problemas")
        ],
    }
    return pecas, resumo


def _decidir_reparacao(cfg: dict, pecas: list[dict], plano: dict):
    """Resolve a reparação pedida sem aplicar nada.

    Devolve ``(operacoes, decisao, avisos)``. Uma decisão é criada quando há
    peças com problemas que a reparação automática segura não pode reparar
    (não elegíveis/não-manifold) e a configuração pediu reparação (global ou
    seletiva). Se a reparação simples estiver disponível usa-se o mecanismo
    unitário; num 3MF composto cai-se na reparação seletiva das peças seguras,
    que é o mesmo motor da v0.9.1.
    """
    rep_cfg = cfg.get("reparacao") if isinstance(cfg.get("reparacao"), dict) else {}
    reparar = rep_cfg.get("reparar") is True
    desejadas = [str(x) for x in (rep_cfg.get("pecas") or []) if isinstance(x, str)]
    por_id = {str(p.get("id") or ""): p for p in pecas}
    ma = plano.get("malhas_avancado") if isinstance(plano.get("malhas_avancado"), dict) else {}
    rep_simples = ma.get("reparacao") if isinstance(ma.get("reparacao"), dict) else {}
    avisos: list[dict] = []
    ops: dict = {}

    if desejadas:
        seguras: list[str] = []
        inseguras: list[dict] = []
        for pid in desejadas:
            p = por_id.get(pid)
            if p is None:
                avisos.append(_aviso("reparacao_pecas", "indisponivel",
                                     f"A peça {pid!r} não existe neste 3MF; não foi reparada.", valor=pid,
                                     motivo="peça desconhecida neste ficheiro"))
                continue
            if not p.get("tem_problemas"):
                avisos.append(_aviso("reparacao_pecas", "indisponivel",
                                     f"A peça {p.get('nome') or p.get('objeto') or pid} não tem defeitos reais de malha; não foi reparada.",
                                     valor=pid, motivo="peça sem defeitos reais"))
                continue
            if not _peca_reparavel(p):
                inseguras.append(p)
                continue
            if pid not in seguras:
                seguras.append(pid)
        if inseguras:
            nomes = ", ".join(str(p.get("nome") or p.get("objeto") or p.get("id")) for p in inseguras)
            return (
                {"reparar_pecas": seguras} if seguras else {},
                {
                    "codigo": "reparacao-pecas-nao-elegivel",
                    "mensagem": ("A reparação automática segura não pode ser feita nas peças em causa: " + nomes
                                 + ". O plano e o diagnóstico ficaram guardados; podes continuar sem reparar essas peças."),
                    "operacao": "reparar_pecas", "pecas": [_peca_publica(p) for p in inseguras],
                    "limpar_reparacao": False, "diagnostico": _diagnostico_reparacao(plano)[1],
                },
                avisos,
            )
        if seguras:
            ops["reparar_pecas"] = seguras
        return ops, None, avisos

    if not reparar:
        return ops, None, avisos

    com_problemas = [p for p in pecas if p.get("tem_problemas")]
    inseguras = [p for p in com_problemas if not _peca_reparavel(p)]
    seguras_ids = [str(p.get("id") or "") for p in com_problemas if _peca_reparavel(p)]
    if inseguras:
        nomes = ", ".join(str(p.get("nome") or p.get("objeto") or p.get("id")) for p in inseguras)
        return (
            {},
            {
                "codigo": "reparacao-requer-decisao",
                "mensagem": ("A reparação automática segura parou nas peças em causa: " + nomes
                             + ". O plano e o diagnóstico ficaram guardados; podes continuar sem reparar a malha."),
                "operacao": "reparar", "pecas": [_peca_publica(p) for p in inseguras],
                "limpar_reparacao": True, "diagnostico": _diagnostico_reparacao(plano)[1],
            },
            avisos,
        )
    if rep_simples.get("disponivel"):
        ops["reparar"] = True
        return ops, None, avisos
    if seguras_ids:
        # 3MF composto: a reparação simples não existe, mas a seletiva é o
        # mecanismo seguro equivalente. Repara só as peças elegíveis com defeito.
        ops["reparar_pecas"] = seguras_ids
        return ops, None, avisos
    if not com_problemas:
        # 3MF válido/limpo: pedir reparação da malha não é um erro nem uma
        # falta de suporte; não há nada a reparar e o item segue sem aviso.
        return ops, None, avisos
    avisos.append(_aviso("reparacao", "indisponivel",
                         "Reparação indisponível para este ficheiro; a preparação continua sem reparar a malha.",
                         motivo=str(rep_simples.get("motivo") or "sem reparação segura aplicável")))
    return ops, None, avisos


def _decidir_otimizador(cfg: dict, plano: dict) -> tuple[list[str], list[dict]]:
    avisos: list[dict] = []
    o = cfg.get("otimizador") if isinstance(cfg.get("otimizador"), dict) else {}
    pedidos = [pid for pid in _PACOTES_IDS if o.get(pid) is True]
    if not pedidos:
        return [], avisos
    aval = plano.get("otimizador") if isinstance(plano.get("otimizador"), dict) else {}
    por_id = {str(p.get("id")): p for p in (aval.get("pacotes") or []) if isinstance(p, dict) and p.get("id")}
    escolhidos: list[str] = []
    for pid in pedidos:
        pac = por_id.get(pid)
        if isinstance(pac, dict) and pac.get("disponivel") is True:
            escolhidos.append(pid)
            if pac.get("aviso"):
                avisos.append(_aviso("otimizador", "aviso-pacote", str(pac.get("aviso")),
                                     valor=pid, motivo=str(pac.get("aviso"))))
        else:
            motivo = (pac or {}).get("motivo") if isinstance(pac, dict) else None
            avisos.append(_aviso(
                "otimizador", "indisponivel",
                f"O pacote {pid!r} do otimizador não está disponível para este ficheiro; este item continua sem esse pacote.",
                valor=pid, motivo=str(motivo or "pacote não aplicável a este ficheiro"),
            ))
    return escolhidos, avisos


def _decidir_reorganizacao(cfg: dict, plano: dict) -> tuple[bool, list[dict]]:
    avisos: list[dict] = []
    r = cfg.get("reorganizacao") if isinstance(cfg.get("reorganizacao"), dict) else {}
    if r.get("reorganizar") is not True:
        return False, avisos
    ma = plano.get("malhas_avancado") if isinstance(plano.get("malhas_avancado"), dict) else {}
    reorg = ma.get("reorganizacao") if isinstance(ma.get("reorganizacao"), dict) else {}
    total = reorg.get("total_tabuleiros")
    if reorg.get("ok") is True and isinstance(total, int) and total >= 2:
        return True, avisos
    avisos.append(_aviso("reorganizacao", "indisponivel",
                         "Reorganização de tabuleiros indisponível para este ficheiro; não foi ativada.",
                         motivo=str(reorg.get("motivo") or "a pré-visualização não indicou dois ou mais tabuleiros")))
    return False, avisos


def _avisos_do_plano(plano: dict) -> list[dict]:
    saida: list[dict] = []
    for a in plano.get("avisos") or []:
        if not isinstance(a, dict):
            continue
        saida.append({
            "campo": "plano", "codigo": str(a.get("codigo") or ""),
            "nivel": str(a.get("nivel") or "aviso"),
            "mensagem": str(a.get("mensagem") or ""),
        })
    return saida


def _erro_item(codigo: str, mensagem: str, *, detalhes=None) -> dict:
    erro = {"codigo": str(codigo or "erro-interno"), "mensagem": str(mensagem or "Não foi possível preparar este item.")}
    if detalhes:
        erro["detalhes"] = detalhes
    return erro


def _resumo_validacao(validacao: dict) -> dict:
    val = validacao if isinstance(validacao, dict) else {}
    est = val.get("estrutural") if isinstance(val.get("estrutural"), dict) else {}
    fat = val.get("fatiamento") if isinstance(val.get("fatiamento"), dict) else {}
    erros = est.get("erros") if isinstance(est.get("erros"), list) else []
    return {
        "valido": val.get("valido") is True,
        "estrutural_ok": est.get("ok") is True,
        "estrutural_erros": [str(x)[:300] for x in erros[:8]],
        "fatiamento_ok": fat.get("ok") is True,
        "fatiamento_codigo": str(fat.get("codigo") or ""),
        "fatiamento_mensagem": str(fat.get("mensagem") or "")[:800],
        "fatiamento_prevenido": bool(fat.get("prevenido") is True or fat.get("codigo") == "slicer-crash-prevenido"),
        "plano_id": str(val.get("plano_id") or ""),
        "arquivo_saida_sha256": str(val.get("arquivo_saida_sha256") or ""),
    }


def _pode_abrir(validacao: dict, resumo: dict, plano_id: str, saida_sha: str) -> bool:
    if resumo.get("valido") is True:
        return resumo.get("estrutural_ok") is True and resumo.get("fatiamento_ok") is True
    if not resumo.get("estrutural_ok") or not resumo.get("fatiamento_prevenido"):
        return False
    if str(resumo.get("plano_id") or "") and str(resumo.get("plano_id")) != str(plano_id):
        return False
    sha = str(validacao.get("arquivo_saida_sha256") or resumo.get("arquivo_saida_sha256") or "")
    return bool(re.fullmatch(r"[0-9a-fA-F]{64}", sha)) and (not saida_sha or sha == saida_sha)


def _resumo_item(codigo: str, validacao_resumo: dict) -> str:
    if codigo == "preparado-validado":
        return "3MF novo preparado, validado e fatiado; o original ficou intacto."
    if codigo == "preparado-sem-slicer":
        return "3MF novo preparado e validado estruturalmente; o slicer não está instalado, por isso não houve fatiamento de teste."
    if codigo == "preparado-fatiamento-prevenido":
        return "3MF novo preparado e validado estruturalmente; o fatiamento de teste foi evitado por segurança."
    if codigo == "preparado-fatiamento-falhou":
        return "3MF novo preparado e validado estruturalmente; o fatiamento de teste não passou."
    return "3MF novo preparado; o original ficou intacto."


def _aplicar_do_item(plano_id: str, sha: str, tentativa: dict) -> dict:
    """Aplica o plano guardado com as operações já filtradas (nunca abre o slicer)."""
    ops = copy.deepcopy(tentativa.get("operacoes") or {})
    if not any(ops.get(k) for k in ("reparar", "reparar_pecas", "simplificar")):
        ops = None
    otim = tentativa.get("otimizador") or []
    return servico.aplicar_plano(
        plano_id, True, sha, operacoes=ops,
        reorganizar=True if tentativa.get("reorganizar") is True else None,
        otimizador={"pacotes": list(otim)} if otim else None,
    )


def _resultado_aplicado(plano_id: str, tentativa: dict, plano_aplicado: dict, plano_erro: dict | None = None) -> dict:
    """Valida o ficheiro criado e devolve o estado final do item (sem abrir)."""
    pid = str(plano_id)
    pbase = plano_aplicado if isinstance(plano_aplicado, dict) else {}
    base = {
        "plano_id": pid, "sha256_plano": str(pbase.get("sha256_plano") or ""),
        "saida_3mf": str(pbase.get("saida_3mf") or ""),
        "pasta_saida": str(pbase.get("pasta_saida") or ""),
        "saida_sha256": str(pbase.get("saida_3mf_sha256") or ""),
        "aplicado": True,
        "aplicado_em": str(pbase.get("aplicado_em") or ""),
        "continuado_sem_reparar": bool(tentativa.get("continuado_sem_reparar")),
    }
    try:
        r = servico.validar_plano(pid)
    except ErroPreparacao as e:
        return {
            **base, "estado": "erro_controlado", "resumo_codigo": "validacao-nao-concluida",
            "resumo": "O 3MF novo foi criado, mas a validação não foi concluída; nada foi aberto no slicer.",
            "erro": _erro_item(e.codigo, e.mensagem, detalhes=e.detalhes),
            "validacao": None, "pode_abrir": False, "processado_em": _agora(),
            "avisos": [], "avisos_plano": _avisos_do_plano(pbase),
            "reparacao_retirada": copy.deepcopy(tentativa.get("reparacao_retirada") or []),
        }
    except Exception as e:  # nunca deixa um item rebentar o lote
        return {
            **base, "estado": "erro_controlado", "resumo_codigo": "validacao-nao-concluida",
            "resumo": "O 3MF novo foi criado, mas a validação não foi concluída; nada foi aberto no slicer.",
            "erro": _erro_item("erro-interno", f"Falha inesperada na validação ({type(e).__name__})."),
            "validacao": None, "pode_abrir": False, "processado_em": _agora(),
            "avisos": [], "avisos_plano": _avisos_do_plano(pbase),
            "reparacao_retirada": copy.deepcopy(tentativa.get("reparacao_retirada") or []),
        }
    val = r.get("validacao") if isinstance(r, dict) else {}
    plano_final = r.get("plano") if isinstance(r, dict) and isinstance(r.get("plano"), dict) else pbase
    vr = _resumo_validacao(val)
    base.update({
        "sha256_plano": str(plano_final.get("sha256_plano") or pbase.get("sha256_plano") or ""),
        "saida_3mf": str(plano_final.get("saida_3mf") or base["saida_3mf"]),
        "pasta_saida": str(plano_final.get("pasta_saida") or base["pasta_saida"]),
        "saida_sha256": str(plano_final.get("saida_3mf_sha256") or base["saida_sha256"]),
    })
    if not vr.get("estrutural_ok"):
        return {
            **base, "estado": "erro_controlado", "resumo_codigo": "validacao-estrutural-falhou",
            "resumo": "O 3MF novo foi criado, mas a validação estrutural falhou; não pode ser aberto.",
            "erro": _erro_item("validacao-estrutural-falhou",
                               "A validação estrutural do ficheiro novo não passou; nada será aberto no slicer.",
                               detalhes={"erros": vr.get("estrutural_erros") or []}),
            "validacao": vr, "pode_abrir": False, "processado_em": _agora(),
            "avisos": [], "avisos_plano": _avisos_do_plano(plano_final),
            "reparacao_retirada": copy.deepcopy(tentativa.get("reparacao_retirada") or []),
        }
    if vr.get("valido") is True:
        codigo = "preparado-validado"
    elif vr.get("fatiamento_codigo") == "slicer-ausente":
        codigo = "preparado-sem-slicer"
    elif vr.get("fatiamento_prevenido"):
        codigo = "preparado-fatiamento-prevenido"
    else:
        # O 3MF novo foi criado e a estrutura passou, mas o fatiamento de
        # teste falhou de facto: não se declara sucesso nem se abre o slicer.
        codigo = "preparado-fatiamento-falhou"
        return {
            **base, "estado": "erro_controlado", "resumo_codigo": codigo,
            "resumo": "O 3MF novo foi criado e validado estruturalmente, mas o fatiamento de teste não passou; não pode ser aberto.",
            "erro": _erro_item("validacao-fatiamento-falhou",
                               vr.get("fatiamento_mensagem") or "O fatiamento de teste não passou.",
                               detalhes={"validacao": vr}),
            "validacao": vr, "pode_abrir": False, "processado_em": _agora(),
            "avisos": [], "avisos_plano": _avisos_do_plano(plano_final),
            "reparacao_retirada": copy.deepcopy(tentativa.get("reparacao_retirada") or []),
        }
    pode_abrir = _pode_abrir(val, vr, pid, base["saida_sha256"])
    return {
        **base, "estado": "concluido", "resumo_codigo": codigo,
        "resumo": _resumo_item(codigo, vr), "erro": None,
        "validacao": vr, "pode_abrir": pode_abrir, "processado_em": _agora(),
        "avisos": [], "avisos_plano": _avisos_do_plano(plano_final),
        "reparacao_retirada": copy.deepcopy(tentativa.get("reparacao_retirada") or []),
    }


def _processar_item(cfg: dict, trabalho_id: str, item_id: str) -> dict:
    """Prepara um item; devolve o dicionário de resultado a integrar no item."""
    try:
        t = servico.obter_trabalho(trabalho_id)
    except ErroPreparacao as e:
        return {"estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "Não foi possível abrir o trabalho carregado.", "erro": _erro_item(e.codigo, e.mensagem),
                "avisos": [], "avisos_plano": [], "processado_em": _agora(), "pode_abrir": False}
    if Path(str(t.get("nome") or "")).suffix.lower() != ".3mf":
        return {"estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "O trabalho carregado não é um ficheiro .3mf.",
                "erro": _erro_item("lote-ficheiro-invalido", "O lote só prepara ficheiros .3mf; este trabalho não é um 3MF."),
                "avisos": [], "avisos_plano": [], "processado_em": _agora(), "pode_abrir": False}
    try:
        plano = servico.propor_trabalho(
            trabalho_id, cfg["bico_mm"], cfg["objetivo"], False,
            impressora=cfg["impressora"], _validada=True,
            tipo_peca=cfg["tipo_peca"], nota_utilizador=cfg["nota_utilizador"],
            _slots=cfg["filamento"], comparar=False,
        )
    except ErroPreparacao as e:
        return {"estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "Não foi possível propor um plano para este item.",
                "erro": _erro_item(e.codigo, e.mensagem, detalhes=e.detalhes),
                "avisos": [], "avisos_plano": [], "processado_em": _agora(), "pode_abrir": False}
    except Exception as e:
        return {"estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "Falha inesperada ao propor o plano deste item.",
                "erro": _erro_item("erro-interno", f"Falha inesperada ({type(e).__name__})."),
                "avisos": [], "avisos_plano": [], "processado_em": _agora(), "pode_abrir": False}

    pid = str(plano.get("plano_id") or "")
    sha = str(plano.get("sha256_plano") or "")
    avisos_plano = _avisos_do_plano(plano)
    base = {"plano_id": pid, "sha256_plano": sha, "aplicado": False,
            "avisos_plano": avisos_plano}
    bloqueios = plano.get("bloqueios") if isinstance(plano.get("bloqueios"), list) else []
    if plano.get("pode_aplicar") is not True or bloqueios:
        codigo = str((bloqueios[0] or {}).get("codigo") or "plano-bloqueado") if bloqueios and isinstance(bloqueios[0], dict) else "plano-bloqueado"
        msgs = [str(b.get("mensagem") or b.get("codigo") or "") for b in bloqueios if isinstance(b, dict)]
        mensagem = ("O plano tem bloqueios e não pode ser aplicado: " + "; ".join(m for m in msgs if m)) if msgs else "O plano tem bloqueios e não pode ser aplicado."
        return {**base, "estado": "erro_controlado", "resumo_codigo": "plano-bloqueado",
                "resumo": "O plano para este item tem bloqueios; nada foi aplicado.",
                "erro": _erro_item(codigo, mensagem, detalhes={"bloqueios": copy.deepcopy(bloqueios)}),
                "avisos": [], "pode_abrir": False, "processado_em": _agora()}

    pecas, diag_resumo = _diagnostico_reparacao(plano)
    warnings: list[dict] = []
    ops_rep, decisao_rep, avisos_rep = _decidir_reparacao(cfg, pecas, plano)
    warnings.extend(avisos_rep)
    reorg, avisos_reorg = _decidir_reorganizacao(cfg, plano)
    warnings.extend(avisos_reorg)
    otim, avisos_otim = _decidir_otimizador(cfg, plano)
    warnings.extend(avisos_otim)

    tentativa = {"operacoes": copy.deepcopy(ops_rep), "reorganizar": bool(reorg),
                 "otimizador": list(otim), "avisos": copy.deepcopy(warnings),
                 "reparacao_retirada": [], "continuado_sem_reparar": False}
    if decisao_rep is not None:
        decisao = {**decisao_rep, "tentativa": tentativa, "diagnostico": diag_resumo}
        return {**base, "estado": "requer_decisao", "resumo_codigo": "requer_decisao",
                "resumo": "O plano e o diagnóstico ficaram guardados; este item espera uma decisão sobre a reparação.",
                "erro": None, "decisao": decisao, "validacao": None, "pode_abrir": False,
                "avisos": warnings, "processado_em": _agora()}

    try:
        r = _aplicar_do_item(pid, sha, tentativa)
    except ErroPreparacao as e:
        det = e.detalhes if isinstance(e.detalhes, dict) else {}
        retomavel = bool(det.get("continuar_sem_reparar") is True and (
            det.get("reparacao_local_falhou") is True or det.get("operacao") in ("reparar", "reparar_pecas")))
        if retomavel:
            pecas_dec = det.get("pecas") if isinstance(det.get("pecas"), list) else []
            decisao = {
                "codigo": e.codigo, "mensagem": e.mensagem,
                "operacao": str(det.get("operacao") or "reparar_pecas"),
                "pecas": [_peca_publica(p) for p in pecas_dec if isinstance(p, dict)],
                "limpar_reparacao": bool(det.get("operacao") == "reparar" or not pecas_dec),
                "diagnostico": diag_resumo, "tentativa": copy.deepcopy(tentativa),
                "falha_reparacao": True,
            }
            return {**base, "estado": "requer_decisao", "resumo_codigo": "requer_decisao",
                    "resumo": "A reparação local falhou sem alterar o original; o plano e o diagnóstico ficaram guardados.",
                    "erro": None, "decisao": decisao, "validacao": None, "pode_abrir": False,
                    "avisos": warnings, "processado_em": _agora()}
        return {**base, "estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "A aplicação do plano falhou; o original ficou intacto.",
                "erro": _erro_item(e.codigo, e.mensagem, detalhes=det or None),
                "avisos": warnings, "pode_abrir": False, "processado_em": _agora()}
    except Exception as e:
        return {**base, "estado": "erro_controlado", "resumo_codigo": "erro",
                "resumo": "Falha inesperada ao aplicar o plano; o original ficou intacto.",
                "erro": _erro_item("erro-interno", f"Falha inesperada ({type(e).__name__})."),
                "avisos": warnings, "pode_abrir": False, "processado_em": _agora()}

    plano_aplicado = (r.get("plano") if isinstance(r, dict) and isinstance(r.get("plano"), dict) else plano)
    plano_aplicado = {**plano_aplicado, "sha256_plano": plano_aplicado.get("sha256_plano") or sha}
    resultado = _resultado_aplicado(pid, tentativa, plano_aplicado)
    resultado["avisos"] = warnings + list(resultado.get("avisos") or [])
    if resultado.get("erro") is None:
        resultado["erro"] = None
    return {**base, **resultado}


def _marcar_cancelado(doc: dict) -> None:
    for item in doc.get("itens", []):
        if item.get("estado") == "pendente":
            item["estado"] = "cancelado"
            item["resumo_codigo"] = "cancelado"
            item["resumo"] = "Cancelado antes de ser processado."
            item["erro"] = None
            item["avisos"] = item.get("avisos") or []
            item["avisos_plano"] = item.get("avisos_plano") or []
            item["pode_abrir"] = False
            item["processado_em"] = _agora()


def executar(lote_id: str) -> dict:
    """Processa sequencialmente os itens pendentes; idempotente após concluir."""
    lid = _validar_lote_id(lote_id, nao_encontrado=True)
    if not _caminho(lid).is_file():
        raise ErroPreparacao("lote-nao-encontrado", MSG_LOTE_NAO_ENCONTRADO)
    try:
        with _bloqueio_lote(lid, acao=True, timeout=0.2):
            with _doc_mudanca(lid) as doc:
                if doc.get("estado") == "cancelado" or doc.get("cancelado_em"):
                    raise ErroPreparacao("lote-cancelado", "O lote foi cancelado; não há itens para executar.")
                if doc.get("estado") == "concluido":
                    return {"lote": _publico(doc)}
                if doc.get("estado") == "em_curso":
                    # Lock adquirido significa que não há execução viva neste
                    # processo/instância: a anterior foi interrompida. Não se
                    # repete automaticamente um item que já podia ter criado
                    # saída; marca-se como erro controlado e segue-se para os
                    # restantes pendentes.
                    for item in doc.get("itens", []):
                        if item.get("estado") == "a_processar":
                            item["estado"] = "erro_controlado"
                            item["resumo_codigo"] = "interrompido"
                            item["resumo"] = "A execução anterior foi interrompida; revê este item antes de tentar de novo."
                            item["erro"] = _erro_item("lote-interrompido",
                                                       "A preparação deste item foi interrompida. Nada foi aberto no slicer; revê o estado e cria um novo lote se necessário.")
                            item["pode_abrir"] = False
                            item["processado_em"] = _agora()
                doc["estado"] = "em_curso"
                doc["iniciado_em"] = doc.get("iniciado_em") or _agora()
                cfg = copy.deepcopy(doc.get("configuracao") or {})
            # Processa um item de cada vez; cada transição volta a ler o
            # documento para respeitar um cancelamento pedido entretanto.
            while True:
                with _bloqueio_lote(lid, acao=False, timeout=30.0):
                    atual = _ler(lid)
                    if atual.get("estado") == "cancelado" or atual.get("cancelado_em"):
                        return {"lote": _publico(atual)}
                    prox = next((i for i in atual.get("itens", []) if i.get("estado") == "pendente"), None)
                    if prox is None:
                        atual["estado"] = "concluido"
                        atual["concluido_em"] = _agora()
                        _gravar(atual)
                        return {"lote": _publico(atual)}
                    iid = prox["item_id"]
                    prox["estado"] = "a_processar"
                    prox["iniciado_em"] = _agora()
                    _gravar(atual)
                    trabalho_id = prox["trabalho_id"]
                try:
                    res = _processar_item(cfg, trabalho_id, iid)
                except Exception as e:  # salvaguarda final de isolamento
                    res = {"estado": "erro_controlado", "resumo_codigo": "erro",
                           "resumo": "Falha inesperada ao preparar este item.",
                           "erro": _erro_item("erro-interno", f"Falha inesperada ({type(e).__name__})."),
                           "avisos": [], "avisos_plano": [], "pode_abrir": False, "processado_em": _agora()}
                with _doc_mudanca(lid) as doc2:
                    item = next((x for x in doc2.get("itens", []) if x.get("item_id") == iid), None)
                    if item is not None:
                        # Não apagar campos de diagnóstico de uma decisão
                        # anterior se a nova tentativa não os trouxer.
                        anterior = copy.deepcopy(item)
                        for k in ("decisao", "validacao", "saida_3mf", "pasta_saida", "saida_sha256",
                                  "aplicado", "aplicado_em", "pode_abrir", "erro", "trabalho_id", "nome",
                                  "item_id", "ordem", "criado_em", "iniciado_em"):
                            if k not in res and k in anterior and k not in ("decisao", "validacao"):
                                res[k] = anterior[k]
                        item.update(res)
                        item["estado"] = res.get("estado") or "erro_controlado"
                    if doc2.get("estado") == "cancelado" or doc2.get("cancelado_em"):
                        _marcar_cancelado(doc2)
                        _gravar(doc2)
                        return {"lote": _publico(doc2)}
    except ErroPreparacao as e:
        if e.codigo == "bloqueio-ocupado":
            raise ErroPreparacao("lote-em-curso", "O lote está a ser processado agora. Tenta outra vez dentro de momentos.") from e
        raise


def _operacoes_sem_reparacao(decisao: dict) -> tuple[dict, list[str], bool]:
    """Retira da tentativa as reparações em causa, como o fluxo unitário.

    Devolve ``(novas_operacoes, ids_retirados, removeu_tudo)``.
    """
    tent = decisao.get("tentativa") if isinstance(decisao.get("tentativa"), dict) else {}
    ops = copy.deepcopy(tent.get("operacoes") or {})
    det_pecas = [str(p.get("id") or "") for p in (decisao.get("pecas") or []) if isinstance(p, dict) and p.get("id")]
    operacao = str(decisao.get("operacao") or "reparar_pecas")
    pecas_dec = decisao.get("pecas") if isinstance(decisao.get("pecas"), list) else []
    limpar = bool(decisao.get("limpar_reparacao") is True or operacao == "reparar" or not pecas_dec)
    retirados: list[str] = []
    removeu_tudo = False
    if limpar:
        if ops.get("reparar") or ops.get("reparar_pecas"):
            removeu_tudo = True
        ops.pop("reparar", None)
        ops.pop("reparar_pecas", None)
    else:
        atuais = [str(x) for x in (ops.get("reparar_pecas") or [])]
        restantes = []
        for pid in atuais:
            if pid in det_pecas:
                retirados.append(pid)
            elif pid not in restantes:
                restantes.append(pid)
        if restantes:
            ops["reparar_pecas"] = restantes
        else:
            ops.pop("reparar_pecas", None)
            removeu_tudo = True
    return ops, retirados or det_pecas, removeu_tudo


def continuar_sem_reparar(lote_id: str, item_id) -> dict:
    """Retoma um item em decisão sem reparar as peças em causa (mesmo plano/SHA)."""
    lid = _validar_lote_id(lote_id, nao_encontrado=True)
    if not _caminho(lid).is_file():
        raise ErroPreparacao("lote-nao-encontrado", MSG_LOTE_NAO_ENCONTRADO)
    with _acao_curta(lid):
        with _bloqueio_lote(lid, acao=False, timeout=30.0):
            doc = _ler(lid)
            item = _localizar_item(doc, item_id)
            if item.get("estado") != "requer_decisao":
                raise ErroPreparacao("lote-item-sem-decisao", MSG_ITEM_INVALIDO)
            decisao = item.get("decisao") if isinstance(item.get("decisao"), dict) else {}
            tent = copy.deepcopy(decisao.get("tentativa") or {}) if isinstance(decisao.get("tentativa"), dict) else {}
            if not tent:
                raise ErroPreparacao("lote-corrompido", "O diagnóstico guardado deste item não permite retomar sem reparar. Nada foi alterado.")
            ops, retirados, tudo = _operacoes_sem_reparacao(decisao)
            tent["operacoes"] = ops
            ret_ant = list(tent.get("reparacao_retirada") or [])
            for pid in retirados:
                if pid and pid not in ret_ant:
                    ret_ant.append(pid)
            tent["reparacao_retirada"] = ret_ant
            tent["continuado_sem_reparar"] = True
            pid_plano = str(item.get("plano_id") or "")
            sha = str(item.get("sha256_plano") or "")
            if not pid_plano or not sha:
                raise ErroPreparacao("lote-corrompido", "O plano guardado deste item não está disponível. Nada foi alterado.")
            item["estado"] = "a_processar"
            item["retomado_em"] = _agora()
            _gravar(doc)
        # O lock de documento é libertado durante a operação longa; o lock de
        # ação impede outra execução/continuação concorrente.
        avisos_antes = copy.deepcopy(item.get("avisos") or [])
        try:
            r = _aplicar_do_item(pid_plano, sha, tent)
        except ErroPreparacao as e:
            det = e.detalhes if isinstance(e.detalhes, dict) else {}
            retomavel = bool(det.get("continuar_sem_reparar") is True and (
                det.get("reparacao_local_falhou") is True or det.get("operacao") in ("reparar", "reparar_pecas")))
            pecas_dec = det.get("pecas") if isinstance(det.get("pecas"), list) else []
            with _doc_mudanca(lid) as d2:
                it2 = _localizar_item(d2, item_id)
                if retomavel:
                    nova_dec = {
                        "codigo": e.codigo, "mensagem": e.mensagem,
                        "operacao": str(det.get("operacao") or "reparar_pecas"),
                        "pecas": [_peca_publica(p) for p in pecas_dec if isinstance(p, dict)],
                        "limpar_reparacao": bool(det.get("operacao") == "reparar" or not pecas_dec),
                        "diagnostico": copy.deepcopy(decisao.get("diagnostico") or {}),
                        "tentativa": copy.deepcopy(tent), "falha_reparacao": True,
                    }
                    it2["estado"] = "requer_decisao"; it2["resumo_codigo"] = "requer_decisao"
                    it2["resumo"] = "A reparação local falhou sem alterar o original; o plano e o diagnóstico ficaram guardados."
                    it2["erro"] = None; it2["decisao"] = nova_dec; it2["pode_abrir"] = False
                    it2["avisos"] = avisos_antes
                    it2["processado_em"] = _agora()
                else:
                    it2["estado"] = "erro_controlado"; it2["resumo_codigo"] = "erro"
                    it2["resumo"] = "A aplicação do plano falhou; o original ficou intacto."
                    it2["erro"] = _erro_item(e.codigo, e.mensagem, detalhes=det or None)
                    it2["pode_abrir"] = False; it2["processado_em"] = _agora()
            return {"lote": _publico(_ler(lid))}
        except Exception as e:
            with _doc_mudanca(lid) as d2:
                it2 = _localizar_item(d2, item_id)
                it2["estado"] = "erro_controlado"; it2["resumo_codigo"] = "erro"
                it2["resumo"] = "Falha inesperada ao aplicar o plano; o original ficou intacto."
                it2["erro"] = _erro_item("erro-interno", f"Falha inesperada ({type(e).__name__}).")
                it2["pode_abrir"] = False; it2["processado_em"] = _agora()
            return {"lote": _publico(_ler(lid))}
        plano_aplicado = (r.get("plano") if isinstance(r, dict) and isinstance(r.get("plano"), dict) else {}) or {}
        plano_aplicado = {**plano_aplicado, "sha256_plano": plano_aplicado.get("sha256_plano") or sha}
        resultado = _resultado_aplicado(pid_plano, tent, plano_aplicado)
        resultado["avisos"] = avisos_antes + list(resultado.get("avisos") or [])
        resultado["retomado_sem_reparar"] = True
        resultado["reparacao_retirada"] = ret_ant
        with _doc_mudanca(lid) as d2:
            it2 = _localizar_item(d2, item_id)
            for k in ("decisao",):
                if k not in resultado:
                    it2.pop(k, None)
            it2.update(resultado)
            if d2.get("estado") == "cancelado" or d2.get("cancelado_em"):
                _marcar_cancelado(d2)
        return {"lote": _publico(_ler(lid))}


# ---- consulta, cancelamento e limpeza -------------------------------------

def obter(lote_id: str) -> dict:
    lid = _validar_lote_id(lote_id, nao_encontrado=True)
    with _bloqueio_lote(lid, acao=False, timeout=30.0):
        return _publico(_ler(lid))


def listar(limite: int = 50) -> dict:
    """Lista os lotes guardados (mais recentes primeiro); entradas ilegíveis não se inventam."""
    d = _dir()
    lotes: list[dict] = []
    if d.is_dir():
        try:
            ficheiros = sorted((p for p in d.iterdir() if p.is_file() and p.suffix.lower() == ".json"),
                               key=lambda p: p.stat().st_mtime, reverse=True)
        except OSError:
            ficheiros = []
        for p in ficheiros[:max(1, min(200, int(limite or 50)))]:
            try:
                doc = _ler(p.stem)
                lotes.append(_publico(doc))
            except ErroPreparacao:
                continue
    return {"lotes": lotes, "total": len(lotes)}


def cancelar(lote_id: str) -> dict:
    lid = _validar_lote_id(lote_id, nao_encontrado=True)
    with _bloqueio_lote(lid, acao=False, timeout=30.0):
        doc = _ler(lid)
        if doc.get("estado") == "cancelado":
            return {"lote": _publico(doc)}
        if doc.get("estado") == "concluido":
            raise ErroPreparacao("lote-concluido", "O lote já terminou; não há nada para cancelar.")
        doc["estado"] = "cancelado"
        doc["cancelado_em"] = _agora()
        _marcar_cancelado(doc)
        _gravar(doc)
        return {"lote": _publico(doc)}


def limpar(lote_id: str) -> dict:
    """Remove apenas o registo do lote (nunca planos, saídas ou originais)."""
    lid = _validar_lote_id(lote_id, nao_encontrado=True)
    try:
        with _acao_curta(lid):
            with _bloqueio_lote(lid, acao=False, timeout=30.0):
                doc = _ler(lid)
                if doc.get("estado") == "em_curso" and not doc.get("cancelado_em"):
                    raise ErroPreparacao("lote-em-curso", "O lote está a ser processado; cancela-o e espera que pare antes de o limpar.")
                _caminho(lid).unlink(missing_ok=True)
    except ErroPreparacao as e:
        if e.codigo == "lote-nao-encontrado":
            raise
        raise
    return {"removido": 1, "lote_id": lid}
