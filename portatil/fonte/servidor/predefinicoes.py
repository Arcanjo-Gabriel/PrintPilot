"""Predefinições rápidas de 1 clique (v0.9.2 Fase 3).

Até 8 receitas nomeadas na configuração local do utilizador
(``dados/predefinicoes_rapidas.json``), escritas de forma atómica e com bloqueio
exclusivo, à imagem dos presets de trabalho. Cada receita guarda apenas
escolhas do PrintPilot, com as mesmas chaves usadas na seleção atual:

- ``impressora``/``perfil_id``/``marca_id``/``bico_mm``/``objetivo`` (assistente
  e proposta de trabalho);
- ``filamento``: os 4 slots no formato de ``slots.json``;
- ``tipo_peca``/``nota_utilizador`` (metadados do trabalho);
- ``reorganizacao``, ``reparacao`` e ``otimizador`` (opt-in, desligados por
  omissão; os pacotes usam as chaves oficiais de
  ``motor.otimizador_impressao.PACOTES``);
- ``abrir_no_slicer`` (preferência de abertura automática).

Nunca são guardados segredos, tokens, chaves de IA nem histórico. A validação
é fail-closed: payloads malformados, nomes vazios/duplicados, o nono item,
pacotes desconhecidos ou chaves suspeitas são recusados sem alterar o ficheiro.
A aplicação de uma predefinição nunca inventa valores: a máquina só muda se a
impressora/perfil existirem no catálogo disponível, o bico só muda se existir
para essa impressora, e o que não puder ser aplicado é devolvido em
``ignorados`` para a interface avisar.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import unicodedata
import uuid
from contextlib import contextmanager
from pathlib import Path

from ia.cliente import AUSENTE, ler_json_ficheiro
from motor.bloqueio import bloquear
from motor.caminhos import dados_dir
from motor.erros import ErroPreparacao
from motor.ficheiro import escrever_texto_atomico
from motor.impressoras import base_slicer, bicos_para, listar_disponiveis
from motor.otimizador_impressao import normalizar_pacotes
from motor.tempo import agora_iso
from motor.tipos_peca import validar_nota_utilizador, validar_tipo_peca

from . import assistente

SCHEMA = 1
MAXIMO = 8
NOME_MAX = 60
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
_MARCA_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
_COR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
_MATERIAIS = ("", "PLA", "PLA+", "PETG")
_MAX_PECAS = 64

MSG_NOME = "Indica um nome para a predefinição (1 a 60 caracteres)."
MSG_DUPLICADO = "Já existe uma predefinição com esse nome."
MSG_LIMITE = "O limite de 8 predefinições foi atingido. Elimina uma predefinição antes de guardares outra."
MSG_SEGREDO = "As predefinições não podem conter segredos, tokens ou chaves de IA."
MSG_INVALIDA = "A predefinição tem dados inválidos. Nada foi alterado."
MSG_PACOTE = "A predefinição tem um pacote do otimizador desconhecido ou inválido. Nada foi alterado."
MSG_NAO_ENCONTRADA = "A predefinição indicada não existe."
MSG_CORROMPIDA = ("O ficheiro de predefinições existe mas não tem a forma esperada; "
                  "não foi substituído por valores por omissão.")
MSG_ID = "Identificador de predefinição inválido."
MSG_PEDIDO = "Pedido de predefinição inválido."
MSG_BICO = "A predefinição tem um bico inválido (usa 0.25, 0.4 ou 0.6 mm)."

# Palavras que nunca podem aparecer como chave de uma predefinição (comparação
# por tokens e subcadeias conhecidas). Cobre api_key, chave_ia, token, segredo,
# password, cofre, ia_config, credenciais e afins, em qualquer nível.
_TOKENS_SEGREDO = {
    "segredo", "segredos", "token", "tokens", "senha", "senhas", "password", "passwords",
    "api", "apikey", "api_key", "apikeys", "chave", "chaves", "cofre", "cofres", "secret",
    "secrets", "authorization", "credential", "credentials", "cofre_ia", "iaconfig",
    "credenciais", "credencial", "segredo_ia", "chave_api", "key", "keys", "auth", "bearer",
}
_SUBSTR_SEGREDO = ("segredo", "token", "password", "api_key", "apikey", "chave", "cofre",
                   "secret", "authorization", "credential", "ia_config", "senha")

CAMPOS_META = ("id", "nome", "criado_em", "atualizado_em")
CAMPOS_CONFIG = (
    "impressora", "perfil_id", "marca_id", "bico_mm", "objetivo", "tipo_peca",
    "nota_utilizador", "filamento", "reorganizacao", "reparacao", "abrir_no_slicer",
    "otimizador",
)
CAMPOS = CAMPOS_META + CAMPOS_CONFIG
CAMPOS_OBRIGATORIOS = ("impressora", "perfil_id", "marca_id", "bico_mm", "objetivo", "filamento")


def _agora() -> str:
    return agora_iso()


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _caminho() -> Path:
    return dados_dir() / "predefinicoes_rapidas.json"


@contextmanager
def _bloqueio():
    with bloquear(f"predefinicoes:{_caminho().resolve()}", timeout=30.0,
                  descricao="predefinições rápidas"):
        yield


def _sha256(revisao: int, lista: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps({"revisao": revisao, "predefinicoes": lista}, ensure_ascii=False,
                   sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


# ---- validação ------------------------------------------------------------

def _invalida(mensagem: str = MSG_INVALIDA) -> ErroPreparacao:
    return ErroPreparacao("predefinicao-invalida", mensagem)


def _contem_segredo(obj) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                chave = k.strip().casefold()
                tokens = set(re.split(r"[^a-z0-9]+", chave))
                if tokens & _TOKENS_SEGREDO:
                    return True
                if any(s in chave for s in _SUBSTR_SEGREDO):
                    return True
            if _contem_segredo(v):
                return True
        return False
    if isinstance(obj, (list, tuple)):
        return any(_contem_segredo(x) for x in obj)
    return False


def _sem_controlo(texto: str) -> bool:
    return all(ch in "\n\t" or unicodedata.category(ch) not in ("Cc", "Cf", "Cs") for ch in texto)


def _texto(valor, maximo: int, *, obrigatorio: bool = False, mensagem: str = MSG_INVALIDA) -> str:
    if not isinstance(valor, str):
        raise _invalida(mensagem)
    if not _sem_controlo(valor):
        raise _invalida(mensagem)
    t = valor.strip()
    if obrigatorio and not t:
        raise _invalida(mensagem)
    if len(t) > maximo:
        raise _invalida(mensagem)
    return t


def _validar_nome(valor) -> str:
    if not isinstance(valor, str):
        raise ErroPreparacao("predefinicao-nome-invalido", MSG_NOME)
    if not _sem_controlo(valor):
        raise ErroPreparacao("predefinicao-nome-invalido", MSG_NOME)
    t = valor.strip()
    if not (1 <= len(t) <= NOME_MAX):
        raise ErroPreparacao("predefinicao-nome-invalido", MSG_NOME)
    return t


def _validar_filamento(valor) -> list[dict]:
    if valor is None:
        return [{"indice": i, "nome": "", "marca": "", "cor": "", "material": ""} for i in range(1, 5)]
    if not isinstance(valor, list) or len(valor) > 4:
        raise _invalida()
    saida: list[dict] = []
    permitidos = {"indice", "nome", "marca", "cor", "material"}
    for pos, s in enumerate(valor, 1):
        if not isinstance(s, dict) or (set(s) - permitidos):
            raise _invalida()
        if "indice" in s:
            ind = s.get("indice")
            if isinstance(ind, bool) or not isinstance(ind, int) or ind != pos:
                raise _invalida()
        nome = s.get("nome", "")
        marca = s.get("marca", "")
        cor = s.get("cor", "")
        material = s.get("material", "")
        if not isinstance(nome, str) or not isinstance(marca, str) or len(nome) > 80 or len(marca) > 80:
            raise _invalida()
        if not _sem_controlo(nome) or not _sem_controlo(marca) or not isinstance(cor, str) or not isinstance(material, str):
            raise _invalida()
        cor = cor.strip()
        if cor and not _COR_RE.fullmatch(cor):
            raise _invalida()
        material = material.strip().upper()
        if material not in _MATERIAIS:
            raise _invalida()
        saida.append({"indice": pos, "nome": nome.strip(), "marca": marca.strip(),
                      "cor": cor.lower(), "material": material})
    while len(saida) < 4:
        pos = len(saida) + 1
        saida.append({"indice": pos, "nome": "", "marca": "", "cor": "", "material": ""})
    return saida


def _validar_reorganizacao(valor) -> dict:
    if valor is None:
        return {"reorganizar": False}
    if not isinstance(valor, dict) or (set(valor) - {"reorganizar"}):
        raise _invalida()
    v = valor.get("reorganizar", False)
    if not isinstance(v, bool):
        raise _invalida()
    return {"reorganizar": v}


def _validar_reparacao(valor) -> dict:
    if valor is None:
        return {"reparar": False, "pecas": []}
    if not isinstance(valor, dict) or (set(valor) - {"reparar", "pecas"}):
        raise _invalida()
    reparar = valor.get("reparar", False)
    if not isinstance(reparar, bool):
        raise _invalida()
    pecas_brutas = valor.get("pecas", [])
    if not isinstance(pecas_brutas, list) or len(pecas_brutas) > _MAX_PECAS:
        raise _invalida()
    pecas: list[str] = []
    vistos: set[str] = set()
    for p in pecas_brutas:
        if not isinstance(p, str):
            raise _invalida()
        if not _sem_controlo(p):
            raise _invalida()
        t = p.strip()
        if not (1 <= len(t) <= 120) or t in vistos:
            raise _invalida()
        vistos.add(t)
        pecas.append(t)
    return {"reparar": reparar, "pecas": pecas}


def _validar_otimizador(valor) -> dict:
    if valor is None:
        return normalizar_pacotes(None)
    if not isinstance(valor, dict):
        raise _invalida()
    try:
        return normalizar_pacotes(valor)
    except ErroPreparacao as e:
        if e.codigo == "otimizador-pacote-desconhecido":
            raise ErroPreparacao("predefinicao-pacote-invalido", MSG_PACOTE) from e
        raise ErroPreparacao("predefinicao-pacote-invalido", MSG_PACOTE) from e


def _validar_config(item: dict) -> dict:
    """Valida e normaliza os campos de trabalho de uma predefinição."""
    if not isinstance(item, dict):
        raise _invalida()
    for campo in CAMPOS_OBRIGATORIOS:
        if campo not in item:
            raise _invalida()
    impressora = _texto(item.get("impressora"), 120, obrigatorio=True)
    perfil_id = _texto(item.get("perfil_id"), 120, obrigatorio=True)
    marca_id = item.get("marca_id")
    if not isinstance(marca_id, str) or not _MARCA_RE.fullmatch(marca_id.strip()):
        raise _invalida()
    marca_id = marca_id.strip()
    bico = item.get("bico_mm")
    if not isinstance(bico, str) or bico.strip() not in ("0.25", "0.4", "0.6"):
        raise ErroPreparacao("predefinicao-bico-invalido", MSG_BICO)
    bico = bico.strip()
    # O objetivo é uma chave das regras locais: aceita-se texto seguro curto
    # (as regras do utilizador podem usar ids personalizados), nunca um valor
    # inventado pelo backend.
    objetivo = _texto(item.get("objetivo"), 60, obrigatorio=True)
    try:
        tipo_peca = validar_tipo_peca(item.get("tipo_peca", "auto"))
        nota = validar_nota_utilizador(item.get("nota_utilizador", ""))
    except ErroPreparacao as e:
        raise _invalida() from e
    filamento = _validar_filamento(item.get("filamento"))
    reorganizacao = _validar_reorganizacao(item.get("reorganizacao"))
    reparacao = _validar_reparacao(item.get("reparacao"))
    abrir = item.get("abrir_no_slicer", True)
    if not isinstance(abrir, bool):
        raise _invalida()
    otimizador = _validar_otimizador(item.get("otimizador"))
    return {
        "impressora": impressora, "perfil_id": perfil_id, "marca_id": marca_id,
        "bico_mm": bico, "objetivo": objetivo, "tipo_peca": tipo_peca,
        "nota_utilizador": nota, "filamento": filamento,
        "reorganizacao": reorganizacao, "reparacao": reparacao,
        "abrir_no_slicer": abrir, "otimizador": otimizador,
    }


def _validar_metadados(item: dict) -> dict:
    pid = item.get("id")
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid.strip()):
        raise _invalida(MSG_ID)
    pid = pid.strip()
    nome = item.get("nome")
    try:
        nome = _validar_nome(nome)
    except ErroPreparacao as e:
        raise _invalida(MSG_NOME) from e
    meta = {"id": pid, "nome": nome}
    for campo in ("criado_em", "atualizado_em"):
        v = item.get(campo)
        if v is None:
            meta[campo] = _agora()
        elif isinstance(v, str) and 1 <= len(v.strip()) <= 40 and _sem_controlo(v):
            meta[campo] = v.strip()
        else:
            raise _invalida()
    return meta


def validar_item(item) -> dict:
    """Valida um item completo (formato guardado/exportado). Fail-closed."""
    if not isinstance(item, dict):
        raise _invalida()
    if _contem_segredo(item):
        raise ErroPreparacao("predefinicao-segredo", MSG_SEGREDO)
    if set(item) - set(CAMPOS):
        raise _invalida()
    meta = _validar_metadados(item)
    config = _validar_config(item)
    return {**meta, **config}


def validar_importadas(lista) -> list[dict]:
    """Valida uma lista vinda de um export (≤8, ids/nomes únicos, campos estritos)."""
    if not isinstance(lista, list):
        raise _invalida()
    if len(lista) > MAXIMO:
        raise ErroPreparacao("predefinicao-limite", MSG_LIMITE)
    ids: set[str] = set()
    nomes: set[str] = set()
    saida: list[dict] = []
    for item in lista:
        if isinstance(item, dict) and _contem_segredo(item):
            raise ErroPreparacao("predefinicao-segredo", MSG_SEGREDO)
        norm = validar_item(item)
        if norm["id"] in ids:
            raise _invalida()
        if norm["nome"].casefold() in nomes:
            raise ErroPreparacao("predefinicao-nome-duplicado", MSG_DUPLICADO)
        ids.add(norm["id"])
        nomes.add(norm["nome"].casefold())
        saida.append(norm)
    return saida


# ---- leitura/escrita ------------------------------------------------------

def _ler_documento() -> dict:
    caminho = _caminho()
    try:
        obj = ler_json_ficheiro(caminho, AUSENTE, codigo="predefinicoes-corrompidas",
                                descricao="ficheiro de predefinições rápidas (predefinicoes_rapidas.json)")
    except ErroPreparacao as e:
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA) from e
    if obj is AUSENTE:
        return {"schema": SCHEMA, "revisao": 0, "_predefinicoes": []}
    if not isinstance(obj, dict):
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA)
    if "schema" in obj and obj.get("schema") != SCHEMA:
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA)
    revisao = obj.get("revisao", 0)
    if isinstance(revisao, bool) or not isinstance(revisao, int) or revisao < 0:
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA)
    lista = obj.get("predefinicoes")
    if not isinstance(lista, list) or len(lista) > MAXIMO:
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA)
    try:
        vistas = validar_importadas(lista)
    except ErroPreparacao as e:
        raise ErroPreparacao("predefinicoes-corrompidas", MSG_CORROMPIDA) from e
    return {"schema": SCHEMA, "revisao": revisao, "_predefinicoes": vistas}


def _gravar(lista: list[dict], revisao: int) -> None:
    escrever_texto_atomico(
        _caminho(),
        _json({"schema": SCHEMA, "revisao": int(revisao),
               "predefinicoes": lista, "atualizado_em": _agora()}),
    )


def _resposta(doc: dict, *, extra: dict | None = None) -> dict:
    lista = doc["_predefinicoes"] if "_predefinicoes" in doc else doc.get("predefinicoes", [])
    saida = {
        "predefinicoes": copy.deepcopy(lista), "total": len(lista), "maximo": MAXIMO,
        "revisao": int(doc["revisao"]),
        "sha256": _sha256(int(doc["revisao"]), lista),
    }
    if extra:
        saida.update(extra)
    return saida


# ---- API interna ----------------------------------------------------------

def estado() -> dict:
    """Lista as predefinições com contagem e revisão (falha fechada se corrompido)."""
    return _resposta(_ler_documento())


def listar_para_exportar() -> dict:
    doc = _ler_documento()
    return {"revisao": doc["revisao"], "predefinicoes": copy.deepcopy(doc["_predefinicoes"])}


def contar_tolerante() -> int:
    try:
        return len(_ler_documento()["_predefinicoes"])
    except ErroPreparacao:
        return 0


def guardar(dados: dict) -> dict:
    """Cria uma predefinição a partir do estado atual. Valida antes de escrever."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("predefinicao-pedido-invalido", MSG_PEDIDO)
    if _contem_segredo(dados):
        raise ErroPreparacao("predefinicao-segredo", MSG_SEGREDO)
    permitidos = set(CAMPOS_CONFIG) | {"nome"}
    if set(dados) - permitidos:
        raise _invalida()
    nome = _validar_nome(dados.get("nome"))
    config = _validar_config(dados)
    with _bloqueio():
        doc = _ler_documento()
        lista = list(doc["_predefinicoes"])
        if any(p["nome"].casefold() == nome.casefold() for p in lista):
            raise ErroPreparacao("predefinicao-nome-duplicado", MSG_DUPLICADO)
        if len(lista) >= MAXIMO:
            raise ErroPreparacao("predefinicao-limite", MSG_LIMITE)
        existentes = {p["id"] for p in lista}
        pid = uuid.uuid4().hex[:12]
        while pid in existentes:
            pid = uuid.uuid4().hex[:12]
        agora = _agora()
        item = {"id": pid, "nome": nome, "criado_em": agora, "atualizado_em": agora, **config}
        lista.append(item)
        revisao = doc["revisao"] + 1
        _gravar(lista, revisao)
    final = _ler_documento()
    vista = next(p for p in final["_predefinicoes"] if p["id"] == pid)
    return _resposta(final, extra={"predefinicao": copy.deepcopy(vista)})


def atualizar(dados: dict) -> dict:
    """Atualiza/renomeia uma predefinição. Só nome, ou o retrato completo."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("predefinicao-pedido-invalido", MSG_PEDIDO)
    if _contem_segredo(dados):
        raise ErroPreparacao("predefinicao-segredo", MSG_SEGREDO)
    permitidos = set(CAMPOS_CONFIG) | {"id", "nome"}
    if set(dados) - permitidos:
        raise _invalida()
    pid = dados.get("id")
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid.strip()):
        raise ErroPreparacao("predefinicao-id-invalido", MSG_ID)
    pid = pid.strip()
    tem_config = any(k in dados for k in CAMPOS_CONFIG)
    if tem_config:
        for campo in CAMPOS_OBRIGATORIOS:
            if campo not in dados:
                raise _invalida()
        config = _validar_config(dados)
    else:
        config = None
    with _bloqueio():
        doc = _ler_documento()
        lista = list(doc["_predefinicoes"])
        atual = next((p for p in lista if p["id"] == pid), None)
        if atual is None:
            raise ErroPreparacao("predefinicao-nao-encontrada", MSG_NAO_ENCONTRADA)
        nome = _validar_nome(dados.get("nome")) if "nome" in dados else atual["nome"]
        if any(p["id"] != pid and p["nome"].casefold() == nome.casefold() for p in lista):
            raise ErroPreparacao("predefinicao-nome-duplicado", MSG_DUPLICADO)
        novo = {
            "id": pid, "nome": nome,
            "criado_em": atual.get("criado_em") or _agora(),
            "atualizado_em": _agora(),
            **(config if config is not None else {k: atual[k] for k in CAMPOS_CONFIG}),
        }
        lista = [novo if p["id"] == pid else p for p in lista]
        revisao = doc["revisao"] + 1
        _gravar(lista, revisao)
    final = _ler_documento()
    vista = next(p for p in final["_predefinicoes"] if p["id"] == pid)
    return _resposta(final, extra={"predefinicao": copy.deepcopy(vista)})


def remover(pid) -> dict:
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid.strip()):
        raise ErroPreparacao("predefinicao-id-invalido", MSG_ID)
    pid = pid.strip()
    with _bloqueio():
        doc = _ler_documento()
        lista = list(doc["_predefinicoes"])
        se_existe = any(p["id"] == pid for p in lista)
        if not se_existe:
            raise ErroPreparacao("predefinicao-nao-encontrada", MSG_NAO_ENCONTRADA)
        lista = [p for p in lista if p["id"] != pid]
        revisao = doc["revisao"] + 1
        _gravar(lista, revisao)
    return _resposta(_ler_documento(), extra={"removidos": 1})


def escrever_importadas(lista: list[dict]) -> dict:
    """Substitui as predefinições a partir de um import já validado (atómico)."""
    vistas = validar_importadas(lista)
    with _bloqueio():
        try:
            atual = _ler_documento()
            revisao = atual["revisao"]
        except ErroPreparacao:
            revisao = 0
        nova = revisao + 1
        _gravar(vistas, nova)
    return {"revisao": nova, "total": len(vistas)}


def _verificar_impressora(preset: dict) -> tuple[dict | None, bool, list[dict]]:
    """Valida impressora/perfil/bico contra o catálogo oficial disponível.

    Devolve ``(item, bico_ok, ignorados)``. A máquina só é aplicada quando
    impressora, perfil e bico existem no catálogo: se o bico não existir para
    essa impressora, a máquina inteira fica por aplicar (não se troca a
    impressora e o bico por um valor inventado).
    """
    ignorados: list[dict] = []
    base = base_slicer(preset["impressora"])
    perfil_base = base_slicer(preset["perfil_id"])
    disponiveis = listar_disponiveis()
    item = next((x for x in disponiveis if x.get("id") == base), None) if base else None
    marca_confere = bool(item) and str(item.get("marca_id") or "") == preset["marca_id"]
    perfil_item = (str(item.get("perfil_id") or item.get("id") or "") if item else "")
    perfil_confere = bool(item) and perfil_base is not None and perfil_base in {
        str(item.get("id") or ""), perfil_item}
    if item is None or not marca_confere or not perfil_confere:
        if item is None or not marca_confere:
            ignorados.append({"campo": "impressora", "codigo": "indisponivel",
                              "valor": preset["impressora"]})
        ignorados.append({"campo": "perfil", "codigo": "indisponivel",
                          "valor": preset["perfil_id"]})
        ignorados.append({"campo": "bico", "codigo": "indisponivel",
                          "valor": preset["bico_mm"]})
        return None, False, ignorados
    bicos = item.get("bicos") or bicos_para(base, disponiveis) or []
    bicos = [str(b) for b in bicos] if isinstance(bicos, (list, tuple)) else []
    if preset["bico_mm"] not in bicos:
        ignorados.append({"campo": "bico", "codigo": "indisponivel", "valor": preset["bico_mm"]})
        return item, False, ignorados
    return item, True, ignorados


def aplicar(pid) -> dict:
    """Aplica uma predefinição: máquina/filamento no disco + preferências de UI.

    Nunca inventa: se a impressora/perfil não existirem no catálogo, a máquina
    fica como está e o motivo volta em ``ignorados``. O ficheiro 3MF original,
    os planos e o histórico nunca são tocados.
    """
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid.strip()):
        raise ErroPreparacao("predefinicao-id-invalido", MSG_ID)
    pid = pid.strip()
    doc = _ler_documento()
    preset = next((p for p in doc["_predefinicoes"] if p["id"] == pid), None)
    if preset is None:
        raise ErroPreparacao("predefinicao-nao-encontrada", MSG_NAO_ENCONTRADA)
    aplicado = {"impressora": False, "perfil": False, "bico": False, "filamento": False,
                "abrir_no_slicer": False, "marca": False}
    ignorados: list[dict] = []
    item, bico_ok, ign_maq = _verificar_impressora(preset)
    ignorados.extend(ign_maq)
    aplicar_maquina = bool(item is not None and bico_ok)
    dados_ass: dict = {"abrir_no_slicer": bool(preset["abrir_no_slicer"])}
    if aplicar_maquina:
        dados_ass["impressora"] = item.get("id")
        dados_ass["marca"] = item.get("marca_id")
        dados_ass["bico_mm"] = preset["bico_mm"]
    try:
        assistente.guardar(dados_ass)
        aplicado["abrir_no_slicer"] = True
        if aplicar_maquina:
            aplicado["impressora"] = True
            aplicado["perfil"] = True
            aplicado["marca"] = True
            aplicado["bico"] = True
    except ErroPreparacao as e:
        ignorados.append({"campo": "assistente", "codigo": "erro", "valor": str(e.mensagem or "")[:200]})
        if aplicar_maquina:
            ignorados.append({"campo": "impressora", "codigo": "indisponivel",
                              "valor": preset["impressora"]})
    from . import servico as _servico  # import diferido: evita ciclo de módulos
    try:
        _servico.guardar_slots(copy.deepcopy(preset["filamento"]))
        aplicado["filamento"] = True
    except ErroPreparacao:
        ignorados.append({"campo": "filamento", "codigo": "invalido", "valor": ""})
    preferencias = {
        "objetivo": preset["objetivo"], "tipo_peca": preset["tipo_peca"],
        "nota_utilizador": preset["nota_utilizador"],
        "reorganizacao": copy.deepcopy(preset["reorganizacao"]),
        "reparacao": copy.deepcopy(preset["reparacao"]),
        "abrir_no_slicer": bool(preset["abrir_no_slicer"]),
        "otimizador": copy.deepcopy(preset["otimizador"]),
    }
    return {
        "predefinicao": copy.deepcopy(preset), "aplicado": aplicado,
        "ignorados": ignorados, "preferencias": preferencias,
        "assistente": assistente.publico(), "slots": _servico.ler_slots(),
    }


def resolver_para_lote(pid) -> dict:
    """Resolve uma predefinição para um lote sem alterar o estado global.

    É a variante de leitura estrita da Fase 4: usa a mesma validação do
    ficheiro e a mesma verificação de impressora/perfil/bico da Fase 3, mas
    não grava o assistente, os slots nem preferências. Se a máquina da
    predefinição não existir no catálogo, o lote inteiro falha fechado (não
    troca silenciosamente de impressora nem usa a configuração ativa).
    """
    if not isinstance(pid, str) or not _ID_RE.fullmatch(pid.strip()):
        raise ErroPreparacao("predefinicao-id-invalido", MSG_ID)
    pid = pid.strip()
    doc = _ler_documento()
    preset = next((p for p in doc["_predefinicoes"] if p["id"] == pid), None)
    if preset is None:
        raise ErroPreparacao("predefinicao-nao-encontrada", MSG_NAO_ENCONTRADA)
    item, bico_ok, ignorados = _verificar_impressora(preset)
    if item is None or not bico_ok:
        raise ErroPreparacao(
            "predefinicao-maquina-indisponivel",
            "A predefinição indicada não pode ser usada neste lote: a impressora, "
            "o perfil ou o bico não existem no catálogo disponível. Nada foi preparado.",
        )
    config = {
        "origem": "predefinicao",
        "predefinicao_id": preset["id"],
        "predefinicao_nome": preset["nome"],
        "impressora": str(item.get("id") or ""),
        "perfil_id": str(item.get("perfil_id") or item.get("id") or ""),
        "marca_id": str(item.get("marca_id") or ""),
        "bico_mm": preset["bico_mm"],
        "objetivo": preset["objetivo"],
        "tipo_peca": preset["tipo_peca"],
        "nota_utilizador": preset["nota_utilizador"],
        "filamento": _validar_filamento(copy.deepcopy(preset["filamento"])),
        "reorganizacao": copy.deepcopy(preset["reorganizacao"]),
        "reparacao": copy.deepcopy(preset["reparacao"]),
        "abrir_no_slicer": bool(preset["abrir_no_slicer"]),
        "otimizador": copy.deepcopy(preset["otimizador"]),
    }
    return {"predefinicao": copy.deepcopy(preset), "config": config,
            "ignorados": copy.deepcopy(ignorados)}
