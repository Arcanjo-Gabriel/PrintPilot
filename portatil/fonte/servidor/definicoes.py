"""Exportar e importar definições do utilizador num único ficheiro JSON.

v0.9.1 Fase 2. O ficheiro contém **apenas definições portáteis**:

- ``slots`` (bobinas/slots, ``slots.json``);
- ``assistente`` (impressora, bico, slicer exe, tema, cor de destaque e
  preferências — nunca caminhos de segredos);
- ``calibracoes`` (``calibracoes.json``);
- ``presets_trabalho`` (``presets_trabalho.json``);
- ``regras`` (texto YAML de ``regras.yaml``);
- ``canais_slicer`` (executáveis escolhidos por marca em ``assistente.slicers_exe``,
  guardados dentro do próprio assistente).

Nunca inclui chaves/segredos de IA (``segredos/``), tokens de sessão, logs nem
histórico de ficheiros 3MF/planos. A importação valida tudo fail-closed (tamanho
máximo, schema, tipos, regras YAML, calibrações e slots), cria um backup
automático em ``dados/backups/definicoes/<ts>/`` antes de aplicar, escreve de
forma atómica e devolve os ficheiros alterados para a interface recarregar.
"""
from __future__ import annotations

import copy
import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path

from motor import VERSAO
from motor.calibracoes import listar_calibracoes, caminho_calibracoes
from motor.caminhos import dados_dir
from motor.cores import normalizar_cor
from motor.erros import ErroPreparacao
from motor.ficheiro import escrever_texto_atomico
from motor.regras import caminho_regras, ler_yaml, limpar_cache, _validar as validar_regras
from motor.tempo import agora_iso

SCHEMA = 1
LIMITE_BYTES = 2 * 1024 * 1024
LIMITE_REGRAS = 512 * 1024
LIMITE_SLOTS = 4
LIMITE_CALIBRACOES = 500
LIMITE_PRESETS = 500
_MARCADOR = "printpilot-definicoes"
_CAMPOS_ASSISTENTE = (
    "concluido", "impressora", "impressora_id", "marca", "marca_id", "backend", "slicer",
    "perfil_id", "bico_mm", "slicer_exe", "slicers_exe", "verificar_atualizacoes",
    "abrir_no_slicer",
    "tema", "cor_destaque", "criado_em", "atualizado_em",
)
_MARCA_EXE = re.compile(r"^[a-z][a-z0-9_-]{1,32}$")
_MATERIAIS = ("", "PLA", "PLA+", "PETG")


def _agora() -> str:
    return agora_iso()


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _slot_limpo(s) -> dict:
    if not isinstance(s, dict):
        return {"indice": 0, "nome": "", "marca": "", "cor": "", "material": ""}
    cor = str(s.get("cor") or "").strip()
    cor = normalizar_cor(cor) or cor
    material = str(s.get("material") or "").strip().upper()
    return {
        "indice": int(s.get("indice") or 0),
        "nome": str(s.get("nome") or "")[:80],
        "marca": str(s.get("marca") or "")[:80],
        "cor": cor[:32],
        "material": material if material in _MATERIAIS else "",
    }


def _ler_json_ou_vazio(p: Path, padrao):
    if not p.is_file():
        return padrao
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return padrao


def _assistente_publico(dados: Path) -> dict:
    obj = _ler_json_ou_vazio(dados / "assistente.json", {})
    if not isinstance(obj, dict):
        obj = {}
    saida = {}
    for k in _CAMPOS_ASSISTENTE:
        if k not in obj:
            continue
        v = obj[k]
        if k == "slicers_exe" and isinstance(v, dict):
            saida[k] = {str(mid): str(exe or "").strip() for mid, exe in v.items()
                        if isinstance(mid, str) and _MARCA_EXE.match(mid) and isinstance(exe, str)}
        elif k == "slicer_exe":
            saida[k] = str(v or "").strip() if isinstance(v, str) else ""
        elif k == "verificar_atualizacoes":
            saida[k] = bool(v)
        elif k == "abrir_no_slicer":
            saida[k] = bool(v)
        elif k == "concluido":
            saida[k] = bool(v)
        elif isinstance(v, (str, int, float, bool)) or v is None:
            saida[k] = str(v)[:400] if isinstance(v, str) else v
    # Preferências de aparência explicitamente presentes (omissão se faltarem).
    saida.setdefault("tema", "claro")
    saida.setdefault("cor_destaque", "verde")
    return saida


def exportar_definicoes(destino: str | Path | None = None, *, nome: str | None = None) -> dict:
    """Gera um único JSON com as definições portáteis (sem segredos nem histórico).

    ``destino`` pode ser uma pasta ou um caminho .json; sem destino usa
    Transferências/Documentos/Documentos do utilizador (ou pasta atual). Nunca
    sobrescreve um ficheiro existente (acrescenta -2, -3, …).
    """
    d = dados_dir()
    slots = _ler_json_ou_vazio(d / "slots.json", [])
    if not isinstance(slots, list):
        slots = []
    calib_path = caminho_calibracoes()
    calib = _ler_json_ou_vazio(calib_path, {"schema": 3, "calibracoes": []})
    if not isinstance(calib, dict) or not isinstance(calib.get("calibracoes"), list):
        calib = {"schema": 3, "calibracoes": []}
    presets = _ler_json_ou_vazio(d / "presets_trabalho.json", {"schema": 1, "revisao": 0, "presets": []})
    if not isinstance(presets, dict) or not isinstance(presets.get("presets"), list):
        presets = {"schema": 1, "revisao": 0, "presets": []}
    regras_path = caminho_regras()
    try:
        regras_texto = regras_path.read_text(encoding="utf-8-sig") if regras_path.is_file() else ""
    except OSError:
        regras_texto = ""
    # v0.9.2 Fase 3: predefinições rápidas de 1 clique. Ficam numa secção
    # própria no topo do documento para não alterar o conjunto de chaves de
    # «definicoes» (contrato v0.9.1). São relidas com a validação estrita do
    # módulo; um ficheiro corrompido faz falhar a exportação em vez de sair
    # uma lista potencialmente inválida.
    from . import predefinicoes as _predefinicoes
    predefs = _predefinicoes.listar_para_exportar()
    payload = {
        "marcador": _MARCADOR,
        "schema": SCHEMA,
        "versao_app": VERSAO,
        "exportado_em": _agora(),
        "definicoes": {
            "slots": [_slot_limpo(s) for s in slots[:LIMITE_SLOTS]],
            "assistente": _assistente_publico(d),
            "calibracoes": {"schema": int(calib.get("schema") or 3),
                            "calibracoes": copy.deepcopy(calib.get("calibracoes") or [])[:LIMITE_CALIBRACOES]},
            "presets_trabalho": {"schema": 1, "revisao": int(presets.get("revisao") or 0),
                                 "presets": copy.deepcopy(presets.get("presets") or [])[:LIMITE_PRESETS]},
            "regras": {"texto": regras_texto},
        },
        "predefinicoes_rapidas": {
            "schema": 1,
            "revisao": int(predefs.get("revisao") or 0),
            "predefinicoes": copy.deepcopy(predefs.get("predefinicoes") or []),
        },
    }
    agora = datetime.now().strftime("%Y%m%d-%H%M%S")
    nome_base = nome or f"PrintPilot-definicoes-{agora}.json"
    if not nome_base.lower().endswith(".json"):
        nome_base += ".json"
    if destino is None:
        casa = Path.home()
        for cand in (casa / "Downloads", casa / "Documents"):
            if cand.is_dir():
                pasta = cand
                break
        else:
            pasta = Path.cwd()
        alvo = pasta / nome_base
    else:
        dd = Path(destino).expanduser()
        if dd.suffix.lower() == ".json":
            pasta = dd.parent
            alvo = dd
            nome_base = dd.name
        else:
            pasta = dd
            alvo = pasta / nome_base
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return {"ok": False, "mensagem": f"Não consegui criar a pasta das definições ({e})."}
    n = 2
    while alvo.exists():
        alvo = pasta / f"{Path(nome_base).stem}-{n}.json"
        n += 1
    texto = _json(payload)
    try:
        escrever_texto_atomico(alvo, texto)
    except OSError as e:
        return {"ok": False, "mensagem": f"Não consegui gravar as definições ({e})."}
    return {
        "ok": True, "ficheiro": str(alvo), "nome": alvo.name, "pasta": str(pasta),
        "bytes": len(texto.encode("utf-8")), "schema": SCHEMA,
        "contagem": {
            "slots": len(payload["definicoes"]["slots"]),
            "calibracoes": len(payload["definicoes"]["calibracoes"]["calibracoes"]),
            "presets": len(payload["definicoes"]["presets_trabalho"]["presets"]),
            "predefinicoes": len(payload["predefinicoes_rapidas"]["predefinicoes"]),
        },
        "mensagem": "Definições exportadas. O ficheiro não contém chaves nem histórico de 3MF.",
    }


def _validar_documento(doc: dict) -> dict:
    """Valida o documento completo (fail-closed) e devolve os dados normalizados."""
    if not isinstance(doc, dict):
        raise ErroPreparacao("definicoes-invalidas", "O ficheiro de definições tem de ser um objeto JSON.")
    if doc.get("marcador") != _MARCADOR:
        raise ErroPreparacao("definicoes-invalidas", "O ficheiro não é um export de definições do PrintPilot.")
    if doc.get("schema") != SCHEMA:
        raise ErroPreparacao("definicoes-invalidas", "Versão de schema das definições não suportada.")
    defs = doc.get("definicoes")
    if not isinstance(defs, dict):
        raise ErroPreparacao("definicoes-invalidas", "O ficheiro de definições não tem a secção «definicoes».")
    proibidas = {"segredos", "ia_config", "ia", "logs", "historico", "planos", "trabalhos", "saidas", "tokens", "sessao", "navegador"}
    if any(k in defs for k in proibidas):
        raise ErroPreparacao("definicoes-proibidas", "O ficheiro contém secções proibidas (segredos, tokens, logs ou histórico).")

    # --- slots ---
    slots_brutos = defs.get("slots", [])
    if not isinstance(slots_brutos, list) or len(slots_brutos) > LIMITE_SLOTS:
        raise ErroPreparacao("definicoes-invalidas", "A lista de slots é inválida (máximo 4).")
    slots = []
    for i, s in enumerate(slots_brutos, 1):
        if not isinstance(s, dict):
            raise ErroPreparacao("definicoes-invalidas", f"O slot {i} não é um objeto.")
        material = str(s.get("material") or "").strip().upper()
        if material not in _MATERIAIS:
            raise ErroPreparacao("definicoes-invalidas", f"Material inválido no slot {i} (usa PLA, PLA+ ou PETG).")
        cor = str(s.get("cor") or "").strip()
        if cor and not re.fullmatch(r"#[0-9a-fA-F]{6}", cor):
            raise ErroPreparacao("definicoes-invalidas", f"Cor inválida no slot {i} (usa #RRGGBB).")
        for campo in ("nome", "marca"):
            if not isinstance(s.get(campo, ""), str) or len(str(s.get(campo, ""))) > 80:
                raise ErroPreparacao("definicoes-invalidas", f"O campo {campo} do slot {i} é inválido.")
        slots.append({"indice": i, "nome": str(s.get("nome") or "").strip()[:80],
                      "marca": str(s.get("marca") or "").strip()[:80],
                      "cor": cor.lower()[:32], "material": material})
    while len(slots) < LIMITE_SLOTS:
        slots.append({"indice": len(slots) + 1, "nome": "", "marca": "", "cor": "", "material": ""})

    # --- assistente ---
    ass = defs.get("assistente", {})
    if not isinstance(ass, dict):
        raise ErroPreparacao("definicoes-invalidas", "A secção do assistente é inválida.")
    assistente_limpo: dict = {}
    for k, v in ass.items():
        if k not in _CAMPOS_ASSISTENTE:
            continue
        if k in ("tema", "cor_destaque"):
            continue
        if k == "slicers_exe":
            if not isinstance(v, dict) or len(v) > 16:
                raise ErroPreparacao("definicoes-invalidas", "A lista de executáveis de slicer é inválida.")
            exes = {}
            for mid, exe in v.items():
                if not isinstance(mid, str) or not _MARCA_EXE.match(mid) or not isinstance(exe, str) or len(exe) > 500:
                    raise ErroPreparacao("definicoes-invalidas", "Executável de slicer inválido na secção do assistente.")
                exes[mid] = exe.strip()
            assistente_limpo[k] = exes
        elif k == "slicer_exe":
            if not isinstance(v, str) or len(v) > 500:
                raise ErroPreparacao("definicoes-invalidas", "O campo slicer_exe é inválido.")
            assistente_limpo[k] = v.strip()
        elif k == "abrir_no_slicer":
            # v0.9.2 Fase 3: preferência global de abertura automática.
            if not isinstance(v, bool):
                raise ErroPreparacao("definicoes-invalidas", "O campo abrir_no_slicer tem de ser booleano.")
            assistente_limpo[k] = v
        elif k == "verificar_atualizacoes":
            if not isinstance(v, bool):
                raise ErroPreparacao("definicoes-invalidas", "O campo verificar_atualizacoes tem de ser booleano.")
            assistente_limpo[k] = v
        elif k == "concluido":
            if not isinstance(v, bool):
                raise ErroPreparacao("definicoes-invalidas", "O campo concluido tem de ser booleano.")
            assistente_limpo[k] = v
        elif k == "tema":
            pass
        elif k == "cor_destaque":
            pass
        elif isinstance(v, str):
            if len(v) > 400:
                raise ErroPreparacao("definicoes-invalidas", f"A campo {k} do assistente é demasiado longo.")
            assistente_limpo[k] = v
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            assistente_limpo[k] = v
        else:
            raise ErroPreparacao("definicoes-invalidas", f"O campo {k} do assistente tem um tipo inválido.")
    # Tema e cor de destaque: validados se presentes; se ausentes ficam na omissão.
    tema = ass.get("tema", "claro")
    cor_destaque = ass.get("cor_destaque", "verde")
    if tema not in ("claro", "escuro"):
        raise ErroPreparacao("definicoes-invalidas", "Tema inválido nas definições (claro ou escuro).")
    if cor_destaque not in ("verde", "azul", "laranja"):
        raise ErroPreparacao("definicoes-invalidas", "Cor de destaque inválida nas definições (verde, azul ou laranja).")
    assistente_limpo["tema"] = tema
    assistente_limpo["cor_destaque"] = cor_destaque
    if "bico_mm" in assistente_limpo and str(assistente_limpo["bico_mm"]) not in ("0.25", "0.4", "0.6"):
        raise ErroPreparacao("definicoes-invalidas", "Bico inválido nas definições (0.25, 0.4 ou 0.6).")

    # --- calibrações ---
    # Validação com a mesma função canónica do motor (valores numéricos nos
    # intervalos, material/bico/impressora/marca, origem, aceitação, data,
    # fonte e metadados da referência oficial). Itens antigos com metadados
    # de proveniência incompletos são aceites como legado, tal como na
    # leitura normal (listar_calibracoes), e nunca são apagados em silêncio.
    from motor.calibracoes import _validar_item as validar_calibracao
    cal = defs.get("calibracoes", {})
    if not isinstance(cal, dict) or not isinstance(cal.get("calibracoes", []), list):
        raise ErroPreparacao("definicoes-invalidas", "A secção de calibrações é inválida.")
    cal_lista = cal.get("calibracoes", [])
    if len(cal_lista) > LIMITE_CALIBRACOES:
        raise ErroPreparacao("definicoes-invalidas", "Demasiadas calibrações no ficheiro.")
    cal_validadas: list[dict] = []
    cal_vistas: set[tuple] = set()
    for i, c in enumerate(cal_lista, 1):
        if not isinstance(c, dict):
            raise ErroPreparacao("definicoes-invalidas", f"A calibração {i} não é um objeto.")
        id_c = c.get("id") if isinstance(c.get("id"), str) and c.get("id") else None
        if id_c is not None and len(id_c) > 80:
            raise ErroPreparacao("definicoes-invalidas", f"Identificador inválido na calibração {i}.")
        try:
            item = validar_calibracao(
                c, id_existente=id_c,
                criado_em=c.get("criado_em") if isinstance(c.get("criado_em"), str) else None,
                permitir_legado=True,
            )
        except ErroPreparacao as e:
            raise ErroPreparacao("definicoes-invalidas", f"Calibração {i} inválida: {e.mensagem}") from e
        if isinstance(c.get("atualizado_em"), str):
            item["atualizado_em"] = c["atualizado_em"]
        chave = (item["slot"], item["material"], item["bico_mm"], item["impressora"], item["marca"])
        if chave in cal_vistas:
            raise ErroPreparacao("definicoes-invalidas", "Há mais de uma calibração para o mesmo slot, material, bico e impressora.")
        cal_vistas.add(chave)
        if id_c and any(x.get("id") == id_c for x in cal_validadas):
            raise ErroPreparacao("definicoes-invalidas", "Há calibrações com o mesmo identificador.")
        cal_validadas.append(item)

    # --- presets ---
    from motor.tipos_peca import validar_tipo_peca, validar_nota_utilizador
    pres = defs.get("presets_trabalho", {})
    if not isinstance(pres, dict) or not isinstance(pres.get("presets", []), list):
        raise ErroPreparacao("definicoes-invalidas", "A secção de presets é inválida.")
    pres_lista = pres.get("presets", [])
    if len(pres_lista) > LIMITE_PRESETS:
        raise ErroPreparacao("definicoes-invalidas", "Demasiados presets no ficheiro.")
    campos_preset = ("bico_mm", "objetivo", "impressora", "marca_id", "suporte_variante", "usar_ia",
                     "tipo_peca", "nota_utilizador")
    pres_validadas: list[dict] = []
    pres_ids: set[str] = set()
    pres_nomes: set[str] = set()
    for i, p in enumerate(pres_lista, 1):
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not isinstance(p.get("nome"), str):
            raise ErroPreparacao("definicoes-invalidas", f"O preset {i} não tem id/nome válidos.")
        pid = p["id"].strip()
        nome = p["nome"].strip()
        if not (1 <= len(pid) <= 64) or not (1 <= len(nome) <= 80):
            raise ErroPreparacao("definicoes-invalidas", f"O preset {i} tem id/nome inválidos.")
        if pid in pres_ids or nome.casefold() in pres_nomes:
            raise ErroPreparacao("definicoes-invalidas", f"O preset {i} está duplicado (id ou nome).")
        pres_ids.add(pid)
        pres_nomes.add(nome.casefold())
        if not isinstance(p.get("opcoes", {}), dict):
            raise ErroPreparacao("definicoes-invalidas", f"As opções do preset {i} são inválidas.")
        opcoes = p.get("opcoes") or {}
        limpo: dict = {}
        for k, v in opcoes.items():
            if k not in campos_preset:
                raise ErroPreparacao("definicoes-invalidas", f"O preset {i} tem uma opção desconhecida ({k}).")
            if v is None:
                continue
            if k == "bico_mm":
                b = str(v).replace(",", ".").strip()
                if b not in ("0.25", "0.4", "0.6"):
                    raise ErroPreparacao("definicoes-invalidas", f"Bico inválido no preset {i} (0.25, 0.4 ou 0.6).")
                limpo[k] = b
            elif k == "usar_ia":
                if not isinstance(v, bool):
                    raise ErroPreparacao("definicoes-invalidas", f"O campo usar_ia do preset {i} tem de ser booleano.")
                limpo[k] = v
            elif k == "tipo_peca":
                try:
                    limpo[k] = validar_tipo_peca(v)
                except ErroPreparacao as e:
                    raise ErroPreparacao("definicoes-invalidas", f"Preset {i}: {e.mensagem}") from e
            elif k == "nota_utilizador":
                try:
                    limpo[k] = validar_nota_utilizador(v)
                except ErroPreparacao as e:
                    raise ErroPreparacao("definicoes-invalidas", f"Preset {i}: {e.mensagem}") from e
            else:
                if not isinstance(v, str):
                    raise ErroPreparacao("definicoes-invalidas", f"O campo {k} do preset {i} tem de ser texto.")
                t = v.strip()
                if len(t) > 200:
                    raise ErroPreparacao("definicoes-invalidas", f"O campo {k} do preset {i} é demasiado longo.")
                limpo[k] = t
        if not limpo:
            raise ErroPreparacao("definicoes-invalidas", f"O preset {i} não tem opções de trabalho válidas.")
        pres_validadas.append({
            "id": pid, "nome": nome, "opcoes": limpo,
            "criado_em": p.get("criado_em") if isinstance(p.get("criado_em"), str) else _agora(),
            "atualizado_em": p.get("atualizado_em") if isinstance(p.get("atualizado_em"), str) else _agora(),
        })

    # --- regras ---
    reg = defs.get("regras", {})
    if not isinstance(reg, dict) or not isinstance(reg.get("texto", ""), str):
        raise ErroPreparacao("definicoes-invalidas", "A secção de regras é inválida.")
    texto_regras = reg.get("texto", "")
    if len(texto_regras.encode("utf-8")) > LIMITE_REGRAS:
        raise ErroPreparacao("definicoes-invalidas", "O texto das regras é demasiado grande.")
    if texto_regras.strip():
        try:
            validar_regras(ler_yaml(texto_regras))
        except ErroPreparacao as e:
            raise ErroPreparacao("definicoes-invalidas", f"As regras do ficheiro não são válidas: {e.mensagem}") from e

    # --- predefinições rápidas (v0.9.2 Fase 3, retrocompatível) ---
    # Ausente num export v0.9.1: None significa "manter as atuais". Presente:
    # validação integral (≤8, ids/nomes únicos, campos estritos, pacotes
    # oficiais, sem segredos) antes de qualquer escrita.
    predefs_validadas = None
    if "predefinicoes_rapidas" in doc:
        from . import predefinicoes as _predefinicoes
        secao = doc.get("predefinicoes_rapidas")
        if not isinstance(secao, dict) or (set(secao) - {"schema", "revisao", "predefinicoes"}):
            raise ErroPreparacao("definicoes-invalidas", "A secção de predefinições rápidas é inválida.")
        if secao.get("schema") != 1:
            raise ErroPreparacao("definicoes-invalidas", "Schema inválido nas predefinições rápidas.")
        rev = secao.get("revisao", 0)
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 0:
            raise ErroPreparacao("definicoes-invalidas", "Revisão inválida nas predefinições rápidas.")
        lista = secao.get("predefinicoes")
        if not isinstance(lista, list):
            raise ErroPreparacao("definicoes-invalidas", "A lista de predefinições rápidas é inválida.")
        try:
            predefs_validadas = _predefinicoes.validar_importadas(lista)
        except ErroPreparacao as e:
            raise ErroPreparacao("definicoes-invalidas", e.mensagem) from e
    return {
        "slots": slots,
        "assistente": assistente_limpo,
        "calibracoes": {"schema": 3, "calibracoes": cal_validadas},
        "presets_trabalho": {"schema": 1, "revisao": 0, "presets": pres_validadas},
        "regras_texto": texto_regras,
        "predefinicoes": predefs_validadas,
    }


def _backup_atual(dados: Path, motivo: str) -> dict:
    """Copia as definições atuais (sem segredos) antes de importar."""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    pasta = dados / "backups" / "definicoes" / ts
    nomes = {
        "slots.json": dados / "slots.json",
        "assistente.json": dados / "assistente.json",
        "calibracoes.json": caminho_calibracoes(),
        "presets_trabalho.json": dados / "presets_trabalho.json",
        "predefinicoes_rapidas.json": dados / "predefinicoes_rapidas.json",
        "regras.yaml": caminho_regras(),
    }
    ficheiros = {}
    for nome, p in nomes.items():
        if not p.is_file():
            continue
        try:
            ficheiros[nome] = p.read_bytes()
        except OSError as e:
            raise ErroPreparacao("backup-definicoes-falhou",
                                 f"Não foi possível ler {nome} para o backup ({e}). Nada foi alterado.") from e
    if not ficheiros:
        return {"pasta": None, "ficheiros": {}}
    try:
        pasta.mkdir(parents=True, exist_ok=False)
        for nome, conteudo in ficheiros.items():
            escrever_texto_atomico(pasta / nome, conteudo.decode("utf-8", "replace"))
        escrever_texto_atomico(pasta / "manifesto.json", _json({
            "schema": 1, "criado_em": _agora(), "motivo": str(motivo)[:120],
            "ficheiros": sorted(ficheiros),
        }))
    except OSError as e:
        shutil.rmtree(pasta, ignore_errors=True)
        raise ErroPreparacao("backup-definicoes-falhou",
                             f"Não consegui criar o backup das definições ({e}). Nada foi alterado.") from e
    return {"pasta": str(pasta), "ficheiros": sorted(ficheiros)}


def importar_definicoes(conteudo, *, nome: str | None = None) -> dict:
    """Valida e aplica um ficheiro de definições (fail-closed, backup, atómico).

    ``conteudo`` pode ser o texto JSON ou os bytes do ficheiro. Devolve
    ``ok``, ``aplicado`` (lista de ficheiros), ``backup`` (pasta) e
    ``assistente``/``aparencia`` finais.
    """
    if isinstance(conteudo, dict):
        # Documento já interpretado (enviado pela UI como objeto JSON dentro do
        # envelope HTTP). O limite aplica-se ao tamanho do documento.
        if len(json.dumps(conteudo, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) > LIMITE_BYTES:
            raise ErroPreparacao("definicoes-grande",
                                 f"O ficheiro de definições excede o limite de {LIMITE_BYTES // (1024 * 1024)} MB.")
        doc = conteudo
    else:
        if isinstance(conteudo, bytes):
            if len(conteudo) > LIMITE_BYTES:
                raise ErroPreparacao("definicoes-grande",
                                     f"O ficheiro de definições excede o limite de {LIMITE_BYTES // (1024 * 1024)} MB.")
            try:
                texto = conteudo.decode("utf-8-sig")
            except UnicodeDecodeError as e:
                raise ErroPreparacao("definicoes-invalidas", "O ficheiro de definições não está em UTF-8.") from e
        elif isinstance(conteudo, str):
            if len(conteudo.encode("utf-8")) > LIMITE_BYTES:
                raise ErroPreparacao("definicoes-grande",
                                     f"O ficheiro de definições excede o limite de {LIMITE_BYTES // (1024 * 1024)} MB.")
            texto = conteudo
        else:
            raise ErroPreparacao("definicoes-invalidas", "O ficheiro de definições é inválido.")
        try:
            doc = json.loads(texto)
        except ValueError as e:
            raise ErroPreparacao("definicoes-invalidas", "O ficheiro de definições não contém JSON válido.") from e
    dados = _validar_documento(doc)
    d = dados_dir()
    d.mkdir(parents=True, exist_ok=True)
    backup = _backup_atual(d, "importar definições")
    aplicados = []
    try:
        escrever_texto_atomico(d / "slots.json", _json(dados["slots"]))
        aplicados.append("slots.json")
        # Assistente: junta o importado ao existente, preservando campos que o
        # ficheiro não traga (ex.: verificar_atualizacoes, exes não incluídos) e
        # nunca tocando em segredos.
        atual = _ler_json_ou_vazio(d / "assistente.json", {})
        if not isinstance(atual, dict):
            atual = {}
        novo_ass = dict(atual)
        for k, v in dados["assistente"].items():
            if k in ("criado_em", "atualizado_em"):
                continue
            novo_ass[k] = v
        novo_ass["atualizado_em"] = _agora()
        novo_ass["criado_em"] = novo_ass.get("criado_em") or _agora()
        escrever_texto_atomico(d / "assistente.json", _json(novo_ass))
        aplicados.append("assistente.json")
        cal_path = caminho_calibracoes()
        cal_doc = _ler_json_ou_vazio(cal_path, {"schema": 3, "calibracoes": []})
        cal_doc = cal_doc if isinstance(cal_doc, dict) else {"schema": 3, "calibracoes": []}
        cal_doc["schema"] = 3
        cal_doc["calibracoes"] = dados["calibracoes"]["calibracoes"]
        cal_doc["atualizado_em"] = _agora()
        escrever_texto_atomico(cal_path, _json(cal_doc))
        aplicados.append("calibracoes.json")
        pres_doc = _ler_json_ou_vazio(d / "presets_trabalho.json", {"schema": 1, "revisao": 0, "presets": []})
        revisao = int(pres_doc.get("revisao") or 0) if isinstance(pres_doc, dict) else 0
        escrever_texto_atomico(d / "presets_trabalho.json", _json({
            "schema": 1, "revisao": revisao + 1,
            "presets": dados["presets_trabalho"]["presets"], "atualizado_em": _agora(),
        }))
        aplicados.append("presets_trabalho.json")
        # v0.9.2 Fase 3: só escreve predefinições quando o documento as traz.
        # Um JSON v0.9.1 (sem a chave) preserva as predefinições atuais.
        if dados.get("predefinicoes") is not None:
            from . import predefinicoes as _predefinicoes
            _predefinicoes.escrever_importadas(dados["predefinicoes"])
            aplicados.append("predefinicoes_rapidas.json")
        if dados["regras_texto"].strip():
            escrever_texto_atomico(caminho_regras(), dados["regras_texto"])
            aplicados.append("regras.yaml")
        limpar_cache()
    except OSError as e:
        raise ErroPreparacao("definicoes-nao-importadas",
                             f"Não consegui gravar as definições ({e}). O backup anterior está em {backup.get('pasta')}.") from e
    assistente_final = _ler_json_ou_vazio(d / "assistente.json", {})
    tema = assistente_final.get("tema") if assistente_final.get("tema") in ("claro", "escuro") else "claro"
    cor = assistente_final.get("cor_destaque") if assistente_final.get("cor_destaque") in ("verde", "azul", "laranja") else "verde"
    return {
        "ok": True, "aplicados": aplicados, "backup": backup.get("pasta"),
        "aparencia": {"tema": tema, "cor_destaque": cor},
        "assistente": {"tema": tema, "cor_destaque": cor},
        "contagem": {
            "slots": len(dados["slots"]),
            "calibracoes": len(dados["calibracoes"]["calibracoes"]),
            "presets": len(dados["presets_trabalho"]["presets"]),
            "predefinicoes": len(dados["predefinicoes"]) if dados.get("predefinicoes") is not None else None,
        },
        "mensagem": "Definições importadas e interface recarregada.",
    }
