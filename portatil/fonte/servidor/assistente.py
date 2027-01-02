"""Estado do assistente inicial e deteção de slicers/impressoras/bicos.

O assistente é curto de propósito: a aplicação deteta o que consegue, mostra
as linhas essenciais e pede apenas confirmação. Tudo o que aqui fica guardado
pode ser alterado depois em Avançado > Máquina. O estado vive em
``dados/assistente.json`` e não contém chaves nem dados de impressão.

Dados antigos sem marca continuam a ser interpretados como Anycubic Kobra S1
Max; a marca, o backend e o slicer são acrescentados sem remover os campos
históricos (``impressora_id`` e ``slicer_exe``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from ia.cliente import AUSENTE, ler_json_ficheiro
from motor.caminhos import dados_dir
from motor.erros import ErroPreparacao
from motor.ficheiro import escrever_texto_atomico
from motor.impressoras import (
    BICOS_SUPORTADOS, IMPRESSORA_PADRAO, IMPRESSORA_PADRAO_ROTULO, base_slicer,
    bicos_para, bicos_suportados, listar_disponiveis, marca_id, marcas_disponiveis, rotulo,
)
from motor.tempo import agora_iso
from ponte_slicer.marcas import marca_de_impressora, normalizar_marca, obter_marca

BICOS = BICOS_SUPORTADOS
IMPRESSORA = IMPRESSORA_PADRAO_ROTULO
# Preferências de aparência (v0.9.1 Fase 1). Listas fechadas: qualquer valor
# fora delas é recusado no guardar (fail-closed) e cai no valor por omissão na
# leitura, sem inventar tons nem aceitar valores arbitrários do cliente.
TEMAS = ("claro", "escuro")
TEMA_PADRAO = "claro"
CORES_DESTAQUE = ("verde", "azul", "laranja")
COR_DESTAQUE_PADRAO = "verde"
NOMES_CORES_DESTAQUE = {
    "verde": "Verde Esmeralda",
    "azul": "Azul Técnico",
    "laranja": "Laranja 3D",
}
_ENV_BRAND = {
    "anycubic": "PREPARAR3MF_SLICER_EXE",
    "bambu": "PREPARAR3MF_BAMBU_EXE",
    "creality": "PREPARAR3MF_CREALITY_EXE",
    "prusa": "PREPARAR3MF_PRUSA_EXE",
    "elegoo": "PREPARAR3MF_ELEGOO_EXE",
    "voron": "PREPARAR3MF_VORON_EXE",
}
_EXE_APLICADO: dict[str, str] = {}


def _agora() -> str:
    return agora_iso()


def caminho() -> Path:
    return dados_dir() / "assistente.json"


def _padrao() -> dict:
    m = obter_marca("anycubic")
    return {
        "schema": 1,
        "concluido": False,
        "impressora": IMPRESSORA,
        "impressora_id": IMPRESSORA_PADRAO,
        "marca": m.nome,
        "marca_id": m.id,
        "backend": m.backend,
        "slicer": m.slicer_nome,
        "perfil_id": IMPRESSORA_PADRAO,
        "bico_mm": "0.4",
        "slicer_exe": "",
        "slicers_exe": {mid: "" for mid in _ENV_BRAND},
        "verificar_atualizacoes": True,
        "abrir_no_slicer": True,
        "tema": TEMA_PADRAO,
        "cor_destaque": COR_DESTAQUE_PADRAO,
        "criado_em": None,
        "atualizado_em": None,
    }


def _ler_json(p: Path):
    return ler_json_ficheiro(p, AUSENTE, codigo="assistente-corrompido",
                             descricao="ficheiro do assistente (assistente.json)")


def _escrever_atomico(p: Path, texto: str) -> None:
    escrever_texto_atomico(p, texto)


def _normalizar_exes(obj: dict, cfg: dict) -> dict[str, str]:
    exes = {mid: "" for mid in _ENV_BRAND}
    origem = obj.get("slicers_exe")
    if isinstance(origem, dict):
        for mid in exes:
            exes[mid] = str(origem.get(mid) or "").strip()
    if not exes["anycubic"] and str(obj.get("slicer_exe") or "").strip():
        exes["anycubic"] = str(obj.get("slicer_exe") or "").strip()
    mid = str(cfg.get("marca_id") or "")
    if mid in exes and mid != "anycubic" and not exes[mid] and str(obj.get("slicer_exe") or "").strip():
        # Formato intermédio: um só caminho gravado para a marca selecionada.
        exes[mid] = str(obj.get("slicer_exe") or "").strip()
    return exes


def ler() -> dict:
    cfg = _padrao()
    obj = _ler_json(caminho())
    if obj is AUSENTE:
        obj = None
    elif not isinstance(obj, dict):
        raise ErroPreparacao(
            "assistente-corrompido",
            "O ficheiro assistente.json existe mas não contém um objeto JSON; "
            "não foi substituído por valores por omissão.",
        )
    if isinstance(obj, dict):
        for k in ("concluido", "impressora", "impressora_id", "marca", "marca_id", "backend", "slicer",
                  "perfil_id", "bico_mm", "slicer_exe", "verificar_atualizacoes", "abrir_no_slicer",
                  "tema", "cor_destaque", "criado_em", "atualizado_em"):
            if k in obj:
                cfg[k] = obj[k]
    base = base_slicer(cfg.get("impressora")) or base_slicer(cfg.get("impressora_id")) or IMPRESSORA_PADRAO
    m = marca_de_impressora(base, obj.get("marca_id") if isinstance(obj, dict) else None)
    if isinstance(obj, dict) and not normalizar_marca(obj.get("marca_id")) and normalizar_marca(obj.get("marca")):
        m = marca_de_impressora(base, obj.get("marca"))
    cfg["impressora_id"] = base
    cfg["impressora"] = rotulo(base)
    cfg["marca"] = m.nome
    cfg["marca_id"] = m.id
    cfg["backend"] = m.backend
    cfg["slicer"] = m.slicer_nome
    cfg["perfil_id"] = str(cfg.get("perfil_id") or base) if base_slicer(cfg.get("perfil_id")) == base else base
    cfg["slicers_exe"] = _normalizar_exes(obj if isinstance(obj, dict) else {}, cfg)
    cfg["slicer_exe"] = cfg["slicers_exe"].get("anycubic", "")
    if str(cfg.get("bico_mm")) not in BICOS:
        cfg["bico_mm"] = "0.4"
    # Aparência: valores desconhecidos ou de tipo errado voltam à omissão
    # (leitura tolerante, nunca rebenta por uma preferência estética).
    if str(cfg.get("tema")) not in TEMAS:
        cfg["tema"] = TEMA_PADRAO
    if str(cfg.get("cor_destaque")) not in CORES_DESTAQUE:
        cfg["cor_destaque"] = COR_DESTAQUE_PADRAO
    cfg["concluido"] = bool(cfg.get("concluido"))
    # Preferência de abertura automática (v0.9.2 Fase 3): ausente/antigo = True
    # para manter o comportamento das versões anteriores.
    if not isinstance(cfg.get("abrir_no_slicer"), bool):
        cfg["abrir_no_slicer"] = True
    return cfg


def _aplicar_exe_salvo(cfg: dict) -> None:
    global _EXE_APLICADO
    exes = cfg.get("slicers_exe") if isinstance(cfg.get("slicers_exe"), dict) else {}
    for mid, env_nome in _ENV_BRAND.items():
        exe = str(exes.get(mid) or "").strip()
        if mid == "anycubic" and not exe:
            exe = str(cfg.get("slicer_exe") or "").strip()
        if exe:
            os.environ[env_nome] = exe
            _EXE_APLICADO[mid] = exe
        elif _EXE_APLICADO.get(mid) and os.environ.get(env_nome) == _EXE_APLICADO.get(mid):
            os.environ.pop(env_nome, None)
            _EXE_APLICADO.pop(mid, None)


def aplicar_ambiente() -> dict:
    """Aplica as pastas dos slicers escolhidas, antes de detetar/guardar perfis."""
    cfg = ler()
    _aplicar_exe_salvo(cfg)
    return cfg


def _detetar_bicos(impressora_id: str | None = None, disponiveis: list[dict] | None = None) -> list[str]:
    # A 0.5.0 mantém os bicos suportados pela 0.4.0 (0,25/0,4/0,6 mm). O perfil
    # 0,8 mm pode existir no Slicer, mas não é oferecido como opção da app.
    # Para a Bambu o catálogo começa em 0,4/0,6 mm.
    mid = marca_id(impressora_id) if impressora_id else "anycubic"
    return bicos_para(impressora_id, disponiveis) or list(bicos_suportados(mid))


def detetar() -> dict:
    """Deteção só de leitura; nunca modifica perfis dos slicers."""
    cfg = ler()
    _aplicar_exe_salvo(cfg)
    slicers: dict[str, dict] = {}
    try:
        for st in marcas_disponiveis():
            slicers[st["marca_id"]] = st
    except Exception as e:
        slicers = {}
    m = obter_marca(cfg["marca_id"])
    st_atual = slicers.get(m.id) or {
        "marca_id": m.id, "marca_nome": m.nome, "slicer_nome": m.slicer_nome, "backend": m.backend,
        "exe": "", "exe_existe": False, "versao": "", "perfis": {}, "slicer_instalado": False,
        "slicer_pode_fatiar": False, "fonte_perfis": "indisponível", "erro": "deteção-falhou",
    }
    disponiveis = listar_disponiveis()
    base = cfg["impressora_id"]
    bicos = _detetar_bicos(base, disponiveis)
    detectada = any(item.get("id") == base and item.get("marca_id") == m.id and item.get("bicos") for item in disponiveis)
    bico = str(cfg.get("bico_mm") or "0.4")
    if bico not in bicos:
        bico = "0.4" if "0.4" in bicos else bicos[0]
    return {
        "mesa": _mesa_da_impressora(base, bico),
        "slicer": st_atual,
        "slicers": slicers,
        "marca": m.nome,
        "marca_id": m.id,
        "backend": m.backend,
        "slicer_nome": m.slicer_nome,
        "perfil_id": cfg.get("perfil_id") or base,
        "impressora": rotulo(base),
        "impressora_id": base,
        "impressora_detectada": bool(detectada),
        "impressoras": disponiveis,
        "bico_habitual": bico,
        "bicos_disponiveis": bicos,
        "slicer_exe": str(cfg.get("slicers_exe", {}).get(m.id) or ""),
        "nota": f"A impressão só é iniciada por ti no {m.slicer_nome}. O PrintPilot só abre a janela com o ficheiro validado.",
    }


def _mesa_da_impressora(impressora_id: str, bico: str) -> dict:
    """Tamanho real da mesa lido do perfil oficial (só leitura, nunca inventado).

    Usa ``motor.suportes.volume_impressao`` (printable_area/printable_height
    do perfil da máquina). Se o perfil não declarar as dimensões, devolve
    ``disponivel=False`` com o motivo, sem preencher valores por aproximação.
    """
    try:
        from motor.suportes import volume_impressao
        v = volume_impressao(impressora_id, str(bico or "0.4"))
    except Exception as e:  # deteção nunca rebenta a rota
        return {"disponivel": False, "motivo": f"Não consegui ler a mesa do perfil ({type(e).__name__})."}
    if not isinstance(v, dict):
        return {"disponivel": False, "motivo": "O perfil da máquina não declarou a mesa."}
    if not v.get("disponivel"):
        return {"disponivel": False, "motivo": str(v.get("motivo") or "O perfil da máquina não declarou a mesa.")}
    try:
        x = float(v.get("x_mm"))
        y = float(v.get("y_mm"))
        z = float(v.get("z_mm"))
    except (TypeError, ValueError):
        return {"disponivel": False, "motivo": "O perfil da máquina não declarou a mesa."}
    if not (x > 0 and y > 0 and z > 0):
        return {"disponivel": False, "motivo": "O perfil da máquina não declarou a mesa."}
    return {
        "disponivel": True, "x_mm": x, "y_mm": y, "z_mm": z,
        "fonte": str(v.get("fonte") or "perfil oficial da máquina"),
        "perfil": str(v.get("perfil") or ""),
    }


def preferencias_aparencia(cfg: dict | None = None) -> dict:
    """Devolve só as preferências de aparência (valores já normalizados)."""
    cfg = cfg if isinstance(cfg, dict) else ler()
    return {
        "tema": cfg.get("tema") if cfg.get("tema") in TEMAS else TEMA_PADRAO,
        "cor_destaque": cfg.get("cor_destaque") if cfg.get("cor_destaque") in CORES_DESTAQUE else COR_DESTAQUE_PADRAO,
    }


def guardar_aparencia(dados: dict) -> dict:
    """Guarda tema/cor_destaque com validação estrita e sem tocar no resto.

    Falha fechado: campo presente com valor fora da lista ou tipo errado devolve
    ErroPreparacao (HTTP 400) e não grava nada; pelo menos um dos dois campos é
    obrigatório. Nunca aceita HTML, nomes de cores arbitrários nem valores hex
    (os acentos são a paleta fechada definida em CSS).
    """
    if not isinstance(dados, dict):
        raise ErroPreparacao("aparencia-invalida", "Preferências de aparência inválidas.")
    tem_tema = "tema" in dados
    tem_cor = "cor_destaque" in dados
    tema = dados.get("tema", None)
    cor = dados.get("cor_destaque", None)
    if not tem_tema and not tem_cor:
        raise ErroPreparacao("aparencia-vazia", "Indica o tema ou a cor de destaque.")
    if tem_tema and (not isinstance(tema, str) or tema not in TEMAS):
        raise ErroPreparacao("tema-invalido", "O tema tem de ser «claro» ou «escuro».")
    if tem_cor and (not isinstance(cor, str) or cor not in CORES_DESTAQUE):
        raise ErroPreparacao(
            "cor-destaque-invalida",
            "A cor de destaque tem de ser «verde», «azul» ou «laranja».",
        )
    cfg = ler()
    if tem_tema:
        cfg["tema"] = tema
    if tem_cor:
        cfg["cor_destaque"] = cor
    agora = _agora()
    cfg["atualizado_em"] = agora
    cfg["criado_em"] = cfg.get("criado_em") or agora
    _escrever_atomico(caminho(), json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    return {"ok": True, "aparencia": preferencias_aparencia(cfg), "assistente": cfg}


def publico() -> dict:
    cfg = ler()
    return {"assistente": cfg, "deteccao": detetar(), "primeira_abertura": not cfg.get("concluido")}


def guardar(dados: dict) -> dict:
    """Guarda escolhas do assistente. Não mexe em slots, chaves ou calibrações."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("assistente-invalido", "Dados do assistente inválidos.")
    cfg = ler()
    lista = listar_disponiveis()
    marca_alvo = normalizar_marca(dados.get("marca") or dados.get("marca_id"))

    def usar_impressora(item: dict) -> None:
        base_item = item.get("id")
        cfg["impressora_id"] = base_item
        cfg["impressora"] = rotulo(base_item)
        cfg["marca_id"] = item.get("marca_id") or marca_alvo or cfg["marca_id"]
        cfg["perfil_id"] = item.get("perfil_id") or base_item
        m_item = obter_marca(cfg["marca_id"])
        cfg["marca"] = m_item.nome
        cfg["backend"] = m_item.backend
        cfg["slicer"] = m_item.slicer_nome

    if "impressora" in dados or "impressora_id" in dados:
        imp = str(dados.get("impressora") or dados.get("impressora_id") or "").strip()
        base = base_slicer(imp)
        alvo_m = normalizar_marca(dados.get("marca") or dados.get("marca_id")) or marca_id(base)
        item = next((x for x in lista if x.get("id") == base and x.get("marca_id") == alvo_m), None)
        if not base or item is None:
            nomes = ", ".join(item.get("id", "") for item in lista)
            raise ErroPreparacao(
                "impressora-nao-suportada",
                "Impressora não suportada nesta versão. Escolhe uma destas: " + (nomes or IMPRESSORA_PADRAO) + ".",
            )
        usar_impressora(item)
    elif marca_alvo and marca_alvo != cfg["marca_id"]:
        # Mudança de marca sem modelo escolhido: só troca se houver impressoras
        # detetadas dessa marca; caso contrário guarda o executável e tenta de
        # novo depois de o ambiente do slicer ser aplicado.
        candidatos = [x for x in lista if x.get("marca_id") == marca_alvo]
        if candidatos:
            usar_impressora(candidatos[0])
    if "bico_mm" in dados:
        bico = str(dados.get("bico_mm") or "").strip()
        if bico not in BICOS:
            raise ErroPreparacao("bico-invalido", "O bico tem de ser 0,25, 0,4 ou 0,6 mm.")
        bicos = bicos_para(cfg["impressora_id"], lista)
        if not bicos:
            bicos = list(bicos_suportados(cfg["marca_id"]))
        if bicos and bico not in bicos:
            raise ErroPreparacao(
                "bico-invalido",
                f"O bico {bico} mm não tem perfis para a impressora {cfg['impressora']}. Bicos disponíveis: {', '.join(bicos)} mm.",
            )
        cfg["bico_mm"] = bico
    if "slicer_exe" in dados:
        exe = str(dados.get("slicer_exe") or "").strip()
        alvo_brand = marca_alvo or cfg["marca_id"]
        if exe:
            p = Path(exe).expanduser()
            if not p.is_file():
                m = obter_marca(alvo_brand)
                raise ErroPreparacao(
                    "slicer-nao-encontrado",
                    f"Não encontrei o {m.slicer_nome} nesse caminho. Confirma a pasta e tenta outra vez.",
                )
            cfg.setdefault("slicers_exe", {})[alvo_brand] = str(p.resolve())
        else:
            cfg.setdefault("slicers_exe", {})[alvo_brand] = ""
        cfg["slicer_exe"] = cfg.get("slicers_exe", {}).get("anycubic", "")
    bicos_atuais = bicos_para(cfg["impressora_id"], lista)
    if not bicos_atuais:
        bicos_atuais = list(bicos_suportados(cfg["marca_id"]))
    if bicos_atuais and str(cfg.get("bico_mm")) not in bicos_atuais:
        cfg["bico_mm"] = "0.4" if "0.4" in bicos_atuais else bicos_atuais[0]
    if "concluido" in dados:
        cfg["concluido"] = bool(dados.get("concluido"))
    if "verificar_atualizacoes" in dados:
        cfg["verificar_atualizacoes"] = bool(dados.get("verificar_atualizacoes"))
    if "abrir_no_slicer" in dados:
        valor_abrir = dados.get("abrir_no_slicer")
        if not isinstance(valor_abrir, bool):
            raise ErroPreparacao("abrir-no-slicer-invalido",
                                 "A preferência de abertura automática tem de ser verdadeira ou falsa.")
        cfg["abrir_no_slicer"] = valor_abrir
    if "tema" in dados:
        if dados.get("tema") not in TEMAS:
            raise ErroPreparacao("tema-invalido", "O tema tem de ser «claro» ou «escuro».")
        cfg["tema"] = dados.get("tema")
    if "cor_destaque" in dados:
        if dados.get("cor_destaque") not in CORES_DESTAQUE:
            raise ErroPreparacao(
                "cor-destaque-invalida",
                "A cor de destaque tem de ser «verde», «azul» ou «laranja».",
            )
        cfg["cor_destaque"] = dados.get("cor_destaque")
    agora = _agora()
    cfg["atualizado_em"] = agora
    cfg["criado_em"] = cfg.get("criado_em") or agora
    _escrever_atomico(caminho(), json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    _aplicar_exe_salvo(cfg)
    if marca_alvo and cfg["marca_id"] != marca_alvo and not any(
            x.get("marca_id") == marca_alvo for x in lista):
        # O caminho acabado de guardar pode ter tornado a marca detetável.
        nova_lista = listar_disponiveis()
        candidatos = [x for x in nova_lista if x.get("marca_id") == marca_alvo]
        if candidatos:
            usar_impressora(candidatos[0])
            bicos_novos = bicos_para(cfg["impressora_id"], nova_lista) or list(bicos_suportados(cfg["marca_id"]))
            if bicos_novos and str(cfg.get("bico_mm")) not in bicos_novos:
                cfg["bico_mm"] = "0.4" if "0.4" in bicos_novos else bicos_novos[0]
            _escrever_atomico(caminho(), json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    return publico()
