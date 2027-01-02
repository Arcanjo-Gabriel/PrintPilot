"""Otimizador de parâmetros de impressão — v0.9.2 Fase 2 (opt-in e transparente).

Regras conservadoras, determinísticas e sempre opcionais, em 3 pacotes:

1. **Suportes em árvore fáceis de destacar** — só atua quando o 3MF já tem
   suportes ativos (nunca liga suportes); ajusta a folga Z superior em função
   da altura de camada e do material (PLA ~1,10×; PETG ~1,25×, dentro de
   limites seguros), as camadas/espaçamento de interface e prefere suportes
   só na mesa quando o slicer o permite.
2. **Preenchimento seguro e acabamento limpo** — troca padrões que se cruzam
   na mesma camada (grid, triangles, cubic) por gyroid; se o brim estiver
   ativo, aumenta a folga brim-objeto; suaviza apenas velocidades de parede
   externa/saliências acima dos limiares seguros.
3. **Poupança de filamento em multicor** — só elegível em projetos multicor;
   ativa a purga para o preenchimento (para peças brancas/translúcidas fica o
   aviso claro).

Famílias de slicer suportadas (fail-closed): família OrcaSlicer/Bambu
Studio/Anycubic Slicer Next/Creality Print (``project_settings.config`` em
JSON, chaves Orca) e PrusaSlicer (``config/ini``). Só são escritas chaves
confirmadas para a família de destino; se uma chave não existir no perfil
alvo, a sub-regra é ignorada e explicada. Sem material ou altura de camada
fiáveis, a regra dependente não é aplicada. Nada é aplicado por omissão: as
alterações só entram na cópia nova gerada quando o utilizador escolhe os
pacotes ao confirmar.
"""

from __future__ import annotations

import copy
import math

from .erros import ErroPreparacao

FAMILIAS = ("orca", "prusa")

# Chaves reais confirmadas nos perfis oficiais incluídos (Orca/Anycubic/Bambu)
# e na configuração do PrusaSlicer (print settings em config/ini). Nunca se
# inventa uma chave: o que não estiver aqui (ou no perfil alvo) é ignorado.
CHAVES_POR_FAMILIA: dict[str, dict[str, str]] = {
    "orca": {
        "suportes_ativos": "enable_support",
        "folga_z": "support_top_z_distance",
        "interface_camadas": "support_interface_top_layers",
        "interface_espaco": "support_interface_spacing",
        "so_mesa": "support_on_build_plate_only",
        "preenchimento": "sparse_infill_pattern",
        "brim_gap": "brim_object_gap",
        "vel_parede": "outer_wall_speed",
        "vel_saliencia": "overhang_2_4_speed",
        "purga": "flush_into_infill",
    },
    "prusa": {
        "suportes_ativos": "support_material",
        "folga_z": "support_material_contact_distance",
        "interface_camadas": "support_material_interface_layers",
        "interface_espaco": "support_material_interface_spacing",
        "so_mesa": "support_material_buildplate_only",
        "preenchimento": "fill_pattern",
        "brim_gap": "brim_separation",
        "vel_parede": "external_perimeter_speed",
        # PrusaSlicer não tem uma chave única e estável equivalente a
        # overhang_2_4_speed; a sub-regra fica ignorada e explicada.
        "purga": "wipe_into_infill",
    },
}

FAMILIA_ROTULO = {
    "orca": "OrcaSlicer / Bambu Studio / Anycubic Slicer Next / Creality Print (JSON)",
    "prusa": "PrusaSlicer (config/ini)",
    None: "Família de slicer desconhecida",
}

PACOTES = (
    ("suportes", "Suportes em árvore fáceis de destacar",
     "Só atua quando o 3MF já tem suportes ativos. Ajusta a folga Z superior, as camadas e o espaçamento "
     "de interface e prefere suportes só na mesa."),
    ("enchimento", "Preenchimento seguro e acabamento limpo",
     "Troca preenchimentos com cruzamentos (grid, triangles, cubic) por gyroid, folga o brim se estiver "
     "ativo e suaviza velocidades excessivas de parede externa e saliências."),
    ("multicor", "Poupança de filamento em multicor",
     "Ativa a purga para o preenchimento em projetos multicor para poupar filamento. "
     "Não recomendado para peças brancas ou translúcidas."),
)

ROTULOS = {
    "folga_z": "Folga Z superior",
    "interface_camadas": "Camadas de interface no topo",
    "interface_espaco": "Espaçamento de interface",
    "so_mesa": "Suportes só na mesa",
    "preenchimento": "Padrão de preenchimento",
    "brim_gap": "Folga entre o brim e o objeto",
    "vel_parede": "Velocidade da parede externa",
    "vel_saliencia": "Velocidade em saliências",
    "purga": "Purga para o preenchimento",
}

AVISO_MULTICOR = "Não recomendado para peças brancas ou translúcidas: a purga no preenchimento pode aparecer através da peça."

MOTIVOS = {
    "folga_pla": "Folga Z superior ajustada para cerca de 1,1× a altura de camada com PLA, para descolar sem fundir na peça.",
    "folga_petg": "Folga Z superior ajustada para cerca de 1,25× a altura de camada com PETG, mais folgada dentro da margem segura.",
    "interface_camadas": "Camadas de interface no topo ajustadas para 2, para uma superfície de apoio limpa e fácil de destacar.",
    "interface_espaco": "Espaçamento de interface aumentado para descolar mais facilmente, mantendo o apoio estável.",
    "so_mesa": "Suportes preferidos apenas na mesa, quando o slicer o permite, para simplificar a remoção.",
    "preenchimento": "Padrão de preenchimento que cruza linhas na mesma camada substituído por gyroid, para o bico não raspar nas interseções.",
    "brim_gap": "Folga entre o brim e o objeto aumentada para descolar à mão sem perder aderência.",
    "vel_parede": "Velocidade da parede externa acima do limiar seguro suavizada para 120 mm/s.",
    "vel_saliencia": "Velocidade em saliências acima do limiar seguro suavizada.",
    "purga": "Purga para o preenchimento ativada para poupar filamento. Não recomendado para peças brancas ou translúcidas.",
}

IGNORADAS = {
    "sem_suportes": "O 3MF não tem suportes ativos: os suportes não são ligados automaticamente.",
    "suportes_indeterminados": "O 3MF não declara se tem suportes ativos: a regra não é aplicada.",
    "material_ausente": "Material não detetado no 3MF: a folga Z não foi alterada.",
    "material_misto": "Materiais mistos no 3MF: a folga Z não foi alterada por segurança.",
    "material_desconhecido": "Material fora de PLA/PETG: a folga Z não foi alterada por segurança.",
    "altura_ausente": "Altura de camada ausente ou inválida: a folga Z não foi alterada.",
    "altura_limites": "Altura de camada fora dos limites seguros (0,04–0,32 mm): a folga Z não foi alterada.",
    "chave_ausente": "Chave não suportada por este slicer: ignorada.",
    "chave_missing_perfil": "Chave em falta no perfil de destino: ignorada.",
    "brim_inativo": "Brim não está ativo: a folga do brim não é alterada.",
    "ja_gyroid": "O preenchimento já é gyroid: mantido.",
    "vel_ok": "Velocidade já dentro do limiar seguro: mantida.",
    "monocor": "Projeto monocor: a purga para o preenchimento não se aplica.",
    "familia_desconhecida": "Família de slicer desconhecida: o otimizador não é aplicado.",
    "sem_alteracao": "O ficheiro já tem a configuração recomendada.",
    "sem_regra_segura": "Nenhuma regra pôde ser aplicada com segurança com os dados disponíveis.",
    "valor_invalido": "Valor atual ilegível: a regra não é aplicada.",
    "nada_a_alterar": "Nada a alterar neste pacote.",
}

# Textos que a UI mostra (para o teste de paridade PT/EN/FR).
TEXTOS_UI = tuple(
    [f[1] for f in PACOTES] + [f[2] for f in PACOTES]
    + list(ROTULOS.values()) + list(MOTIVOS.values()) + list(IGNORADAS.values())
    + [AVISO_MULTICOR]
)

# Limiares conservadores e documentados.
_FATOR_Z = {"PLA": 1.10, "PETG": 1.25}
_Z_MIN, _Z_MAX = 0.06, {"PLA": 0.36, "PETG": 0.40}
_ALTURA_MIN, _ALTURA_MAX = 0.04, 0.32
_PADROES_QUE_CUZAM = ("grid", "triangles", "cubic")
_LIMIAR_PAREDE_EXTERNA = 120.0
_LIMIAR_SALIENCIA = 60.0
_BRIM_GAP_ALVO = 0.20
_BRIM_GAP_MIN = 0.10
_BRIM_GAP_MAX = 0.35
_INTERFACE_CAMADAS_ALVO = 2
_INTERFACE_ESPACO_ALVO = 0.6
_INTERFACE_ESPACO_MAX = 1.0


def normalizar_pacotes(valor) -> dict:
    """Estado dos 3 pacotes oficiais (v0.9.2 Fase 3, predefinições rápidas).

    Devolve sempre ``{id: bool}`` para os ids oficiais de :data:`PACOTES`,
    desligados por omissão. Aceita ``None``/``False``, uma lista de ids ou um
    objeto com as chaves oficiais e valores booleanos. Qualquer chave
    desconhecida, id desconhecido ou tipo errado é recusado em vez de ser
    ignorado em silêncio.
    """
    validos = [p[0] for p in PACOTES]
    estado = {pid: False for pid in validos}
    if valor in (None, False, "", []):
        return estado
    if isinstance(valor, dict):
        for k, v in valor.items():
            if k not in validos:
                raise ErroPreparacao("otimizador-pacote-desconhecido",
                                     f"Pacote do otimizador desconhecido: {k!r}. Nada foi alterado.")
            if not isinstance(v, bool):
                raise ErroPreparacao("otimizador-invalido",
                                     f"O estado do pacote {k!r} tem de ser booleano.")
            estado[k] = v
        return estado
    if isinstance(valor, (list, tuple)):
        for item in valor:
            pid = str(item or "").strip()
            if pid not in validos:
                raise ErroPreparacao("otimizador-pacote-desconhecido",
                                     f"Pacote do otimizador desconhecido: {pid!r}. Nada foi alterado.")
            estado[pid] = True
        return estado
    raise ErroPreparacao("otimizador-invalido",
                         "O estado do otimizador tem de indicar os pacotes oficiais como booleanos.")


def normalizar_familia(valor) -> str | None:
    """Normaliza a família de slicer; desconhecida devolve ``None`` (fail-closed)."""
    v = str(valor or "").strip().casefold().replace("_", "-").replace(" ", "-")
    if not v:
        return None
    if v in ("orca", "orcaslicer", "bambu", "bambu-studio", "bambustudio", "anycubic",
             "anycubic-slicer-next", "slicer-next", "creality", "creality-print", "crealityprint",
             "orca-slicer"):
        return "orca"
    if v in ("prusa", "prusaslicer", "prusa-slicer", "slic3r"):
        return "prusa"
    return None


def familia_de_marca(marca_id) -> str | None:
    """Família de chaves do slicer de **destino** desta aplicação.

    Todas as marcas suportadas usam perfis JSON no formato Orca (Anycubic
    Slicer Next, Bambu Studio, OrcaSlicer — incluindo a marca Prusa, que neste
    programa é suportada através do OrcaSlicer, não do PrusaSlicer). A família
    ``prusa`` (config/ini) só se aplica quando é pedida explicitamente.
    """
    mid = str(marca_id or "").strip().casefold()
    if mid in ("anycubic", "bambu", "creality", "prusa", "elegoo", "voron", "orca", "orcaslicer"):
        return "orca"
    return None


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, bool):
        return "1" if valor else "0"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def _num(valor) -> float | None:
    try:
        v = float(str(valor).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _ativo(valor) -> bool:
    return _texto(valor).casefold() in ("1", "true", "yes", "on", "sim")


def _mesmo(a, b) -> bool:
    na, nb = _num(a), _num(b)
    if na is not None and nb is not None:
        return abs(na - nb) <= 1e-9
    return _texto(a) == _texto(b)


def _fmt(valor, unidade: str = "") -> str:
    t = _texto(valor)
    if not t:
        return "—"
    return f"{t} {unidade}".strip() if unidade else t


def _num_texto(valor) -> str:
    """Representação mínima de um número (0.20 → 0.2; 0.60 → 0.6)."""
    v = _num(valor)
    if v is None:
        return str(valor)
    return f"{v:.6f}".rstrip("0").rstrip(".")


def _classificar_material(materiais) -> str | None:
    """PLA/PLA+ → ``PLA``; PETG → ``PETG``; ausente/misto/outro → ``None``."""
    vals = [_texto(m).upper() for m in (materiais or []) if _texto(m)]
    if not vals:
        return None
    familias = set()
    for m in vals:
        if m in ("PLA", "PLA+"):
            familias.add("PLA")
        elif m.startswith("PETG"):
            familias.add("PETG")
        else:
            return None
    if len(familias) != 1:
        return None
    return next(iter(familias))


def calcular_folga_z(altura_camada_mm, material) -> float | None:
    """Folga Z superior recomendada (mm) ou ``None`` se não houver dados fiáveis.

    PLA: ~1,10× a altura de camada; PETG: ~1,25× (mais folgado). Limites
    absolutos: 0,06 mm a 0,36 mm (PLA) / 0,40 mm (PETG); altura de camada
    aceite entre 0,04 e 0,32 mm. Arredonda a 2 casas decimais.
    """
    alt = _num(altura_camada_mm)
    if alt is None or not (_ALTURA_MIN <= alt <= _ALTURA_MAX):
        return None
    fam = _classificar_material([material] if isinstance(material, str) else material)
    if fam not in _FATOR_Z:
        return None
    alvo = alt * _FATOR_Z[fam]
    alvo = max(_Z_MIN, min(_Z_MAX[fam], alvo))
    return round(alvo, 2)


def _alteracao(cfg: dict, mapa: dict, logico: str, alvo, motivo: str, unidade: str = "") -> tuple[dict | None, dict | None]:
    """Devolve (alteração, ignorada) para um parâmetro lógico."""
    chave = mapa.get(logico)
    rotulo = ROTULOS.get(logico, logico)
    if not chave or chave not in cfg:
        return None, {"chave": chave or logico, "rotulo": rotulo, "motivo": IGNORADAS["chave_ausente"]}
    atual = cfg.get(chave)
    if unidade and _num(atual) is None:
        return None, {"chave": chave, "rotulo": rotulo, "motivo": IGNORADAS["valor_invalido"]}
    if _mesmo(atual, alvo):
        return None, None
    return {
        "chave": chave, "parametro": logico, "rotulo": rotulo,
        "antes": atual, "depois": alvo, "unidade": unidade,
        "antes_texto": _fmt(atual, unidade), "depois_texto": _fmt(alvo, unidade),
        "motivo": motivo,
    }, None


def _pacote(pid: str, rotulo: str, descricao: str, *, alteracoes, ignoradas,
            motivo: str | None = None, aviso: str | None = None) -> dict:
    disponivel = bool(alteracoes)
    if not disponivel and motivo is None:
        motivo = IGNORADAS["sem_regra_segura"] if ignoradas else IGNORADAS["sem_alteracao"]
    return {
        "id": pid, "rotulo": rotulo, "descricao": descricao,
        "disponivel": disponivel, "motivo": None if disponivel else motivo,
        "aviso": aviso,
        "alteracoes": list(alteracoes), "ignoradas": list(ignoradas),
    }


def avaliar_otimizador(config: dict, *, familia, materiais=None, multicor: bool = False) -> dict:
    """Calcula os 3 pacotes opt-in e a tabela Antes → Depois (sem alterar ``config``)."""
    cfg = config if isinstance(config, dict) else {}
    fam = normalizar_familia(familia)
    materiais_n = [_texto(m).upper() for m in (materiais or []) if _texto(m)]
    alt = _num(cfg.get("layer_height"))
    if alt is None and isinstance(cfg.get("layer_height"), (list, tuple)) and cfg.get("layer_height"):
        alt = _num(cfg["layer_height"][0])
    resultado = {
        "schema": 1, "familia": fam, "familia_rotulo": FAMILIA_ROTULO.get(fam),
        "mapa_chaves": dict(CHAVES_POR_FAMILIA.get(fam, {})),
        "multicor": bool(multicor), "materiais": list(materiais_n),
        "altura_camada_mm": round(alt, 4) if alt is not None else None,
        "pacotes": [], "alteracoes": [], "ignoradas": [],
        "disponivel": False, "motivo": None,
    }
    if fam is None:
        for pid, rotulo, descricao in PACOTES:
            resultado["pacotes"].append(_pacote(
                pid, rotulo, descricao, alteracoes=[],
                ignoradas=[{"chave": "familia", "rotulo": rotulo, "motivo": IGNORADAS["familia_desconhecida"]}],
                motivo=IGNORADAS["familia_desconhecida"]))
        resultado["motivo"] = IGNORADAS["familia_desconhecida"]
        resultado["ignoradas"] = [{"chave": "familia", "rotulo": "Família de slicer",
                                   "motivo": IGNORADAS["familia_desconhecida"]}]
        return resultado

    mapa = CHAVES_POR_FAMILIA[fam]

    # ---- Pacote 1: suportes ------------------------------------------------
    alteracoes, ignoradas = [], []
    chave_sup = mapa["suportes_ativos"]
    if chave_sup not in cfg:
        motivo_sup = IGNORADAS["suportes_indeterminados"]
        ignoradas.append({"chave": chave_sup, "rotulo": "Suportes ativos",
                          "motivo": motivo_sup})
    elif not _ativo(cfg.get(chave_sup)):
        motivo_sup = IGNORADAS["sem_suportes"]
        ignoradas.append({"chave": chave_sup, "rotulo": "Suportes ativos",
                          "motivo": motivo_sup})
    else:
        motivo_sup = None
        fam_mat = _classificar_material(materiais_n)
        if not materiais_n:
            ignoradas.append({"chave": mapa["folga_z"], "rotulo": ROTULOS["folga_z"],
                              "motivo": IGNORADAS["material_ausente"]})
        elif fam_mat is None:
            if len({m for m in materiais_n}) > 1 and all(
                    m in ("PLA", "PLA+", "PETG") or m.startswith("PETG") for m in materiais_n):
                ignoradas.append({"chave": mapa["folga_z"], "rotulo": ROTULOS["folga_z"],
                                  "motivo": IGNORADAS["material_misto"]})
            else:
                ignoradas.append({"chave": mapa["folga_z"], "rotulo": ROTULOS["folga_z"],
                                  "motivo": IGNORADAS["material_desconhecido"]})
        elif alt is None:
            ignoradas.append({"chave": mapa["folga_z"], "rotulo": ROTULOS["folga_z"],
                              "motivo": IGNORADAS["altura_ausente"]})
        elif not (_ALTURA_MIN <= alt <= _ALTURA_MAX):
            ignoradas.append({"chave": mapa["folga_z"], "rotulo": ROTULOS["folga_z"],
                              "motivo": IGNORADAS["altura_limites"]})
        else:
            alvo_z = calcular_folga_z(alt, fam_mat)
            motivo_z = MOTIVOS["folga_pla"] if fam_mat == "PLA" else MOTIVOS["folga_petg"]
            a, ig = _alteracao(cfg, mapa, "folga_z", _num_texto(alvo_z), motivo_z, "mm")
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)

        alvo_cam = str(_INTERFACE_CAMADAS_ALVO)
        a, ig = _alteracao(cfg, mapa, "interface_camadas", alvo_cam, MOTIVOS["interface_camadas"])
        if a:
            alteracoes.append(a)
        if ig:
            ignoradas.append(ig)

        atual_esp = _num(cfg.get(mapa["interface_espaco"]))
        if atual_esp is not None and atual_esp < _INTERFACE_ESPACO_ALVO:
            a, ig = _alteracao(cfg, mapa, "interface_espaco", _num_texto(_INTERFACE_ESPACO_ALVO),
                               MOTIVOS["interface_espaco"], "mm")
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)

        if "so_mesa" in mapa and mapa["so_mesa"] in cfg and not _ativo(cfg.get(mapa["so_mesa"])):
            a, ig = _alteracao(cfg, mapa, "so_mesa", "1", MOTIVOS["so_mesa"])
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)

    p_sup = _pacote("suportes", PACOTES[0][1], PACOTES[0][2],
                    alteracoes=alteracoes, ignoradas=ignoradas, motivo=motivo_sup)

    # ---- Pacote 2: preenchimento e acabamento ------------------------------
    alteracoes, ignoradas = [], []
    padrao_chave = mapa["preenchimento"]
    if padrao_chave not in cfg:
        ignoradas.append({"chave": padrao_chave, "rotulo": ROTULOS["preenchimento"],
                          "motivo": IGNORADAS["chave_ausente"]})
    else:
        atual = _texto(cfg.get(padrao_chave)).casefold()
        if atual in _PADROES_QUE_CUZAM:
            a, ig = _alteracao(cfg, mapa, "preenchimento", "gyroid", MOTIVOS["preenchimento"])
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)
        elif atual == "gyroid":
            ignoradas.append({"chave": padrao_chave, "rotulo": ROTULOS["preenchimento"],
                              "motivo": IGNORADAS["ja_gyroid"]})

    brim_ativo = False
    if fam == "orca":
        btipo = _texto(cfg.get("brim_type")).casefold()
        bw = _num(cfg.get("brim_width"))
        brim_ativo = btipo not in ("", "no_brim", "none", "0") and bw is not None and bw > 0
    else:
        bw = _num(cfg.get("brim_width"))
        brim_ativo = bw is not None and bw > 0
    if not brim_ativo:
        ignoradas.append({"chave": mapa["brim_gap"], "rotulo": ROTULOS["brim_gap"],
                          "motivo": IGNORADAS["brim_inativo"]})
    else:
        atual_gap = _num(cfg.get(mapa["brim_gap"]))
        if atual_gap is None and mapa["brim_gap"] in cfg:
            ignoradas.append({"chave": mapa["brim_gap"], "rotulo": ROTULOS["brim_gap"],
                              "motivo": IGNORADAS["valor_invalido"]})
        elif atual_gap is not None and atual_gap < _BRIM_GAP_ALVO:
            alvo_gap = min(_BRIM_GAP_MAX, max(_BRIM_GAP_MIN, _BRIM_GAP_ALVO))
            a, ig = _alteracao(cfg, mapa, "brim_gap", _num_texto(alvo_gap), MOTIVOS["brim_gap"], "mm")
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)
        elif mapa["brim_gap"] not in cfg:
            ignoradas.append({"chave": mapa["brim_gap"], "rotulo": ROTULOS["brim_gap"],
                              "motivo": IGNORADAS["chave_ausente"]})

    atual_v = _num(cfg.get(mapa["vel_parede"]))
    if mapa["vel_parede"] not in cfg:
        ignoradas.append({"chave": mapa["vel_parede"], "rotulo": ROTULOS["vel_parede"],
                          "motivo": IGNORADAS["chave_ausente"]})
    elif atual_v is None:
        ignoradas.append({"chave": mapa["vel_parede"], "rotulo": ROTULOS["vel_parede"],
                          "motivo": IGNORADAS["valor_invalido"]})
    elif atual_v > _LIMIAR_PAREDE_EXTERNA:
        a, ig = _alteracao(cfg, mapa, "vel_parede", str(int(_LIMIAR_PAREDE_EXTERNA)),
                           MOTIVOS["vel_parede"], "mm/s")
        if a:
            alteracoes.append(a)
        if ig:
            ignoradas.append(ig)

    chave_sal = mapa.get("vel_saliencia")
    if not chave_sal:
        ignoradas.append({"chave": "vel_saliencia", "rotulo": ROTULOS["vel_saliencia"],
                          "motivo": IGNORADAS["chave_ausente"]})
    elif chave_sal not in cfg:
        ignoradas.append({"chave": chave_sal, "rotulo": ROTULOS["vel_saliencia"],
                          "motivo": IGNORADAS["chave_missing_perfil"]})
    else:
        atual_s = _num(cfg.get(chave_sal))
        if atual_s is None:
            ignoradas.append({"chave": chave_sal, "rotulo": ROTULOS["vel_saliencia"],
                              "motivo": IGNORADAS["valor_invalido"]})
        elif atual_s > _LIMIAR_SALIENCIA:
            a, ig = _alteracao(cfg, mapa, "vel_saliencia", str(int(_LIMIAR_SALIENCIA)),
                               MOTIVOS["vel_saliencia"], "mm/s")
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)

    p_ench = _pacote("enchimento", PACOTES[1][1], PACOTES[1][2],
                     alteracoes=alteracoes, ignoradas=ignoradas)

    # ---- Pacote 3: poupança multicor ---------------------------------------
    alteracoes, ignoradas = [], []
    motivo_mc = None
    if not multicor:
        motivo_mc = IGNORADAS["monocor"]
    else:
        chave_purga = mapa["purga"]
        if chave_purga not in cfg:
            ignoradas.append({"chave": chave_purga, "rotulo": ROTULOS["purga"],
                              "motivo": IGNORADAS["chave_ausente"]})
            motivo_mc = IGNORADAS["chave_ausente"]
        elif _ativo(cfg.get(chave_purga)):
            motivo_mc = IGNORADAS["sem_alteracao"]
        else:
            a, ig = _alteracao(cfg, mapa, "purga", "1", MOTIVOS["purga"])
            if a:
                alteracoes.append(a)
            if ig:
                ignoradas.append(ig)
    p_mc = _pacote("multicor", PACOTES[2][1], PACOTES[2][2],
                   alteracoes=alteracoes, ignoradas=ignoradas, motivo=motivo_mc,
                   aviso=AVISO_MULTICOR if alteracoes else None)

    resultado["pacotes"] = [p_sup, p_ench, p_mc]
    for p in resultado["pacotes"]:
        resultado["alteracoes"].extend(p["alteracoes"])
        resultado["ignoradas"].extend(p["ignoradas"])
    resultado["disponivel"] = any(p["disponivel"] for p in resultado["pacotes"])
    if not resultado["disponivel"]:
        resultado["motivo"] = IGNORADAS["sem_regra_segura"] if resultado["ignoradas"] else IGNORADAS["sem_alteracao"]
    return resultado


def _pacotes_por_id(avaliacao: dict) -> dict:
    out = {}
    for p in (avaliacao or {}).get("pacotes", []) or []:
        if isinstance(p, dict) and p.get("id"):
            out[str(p["id"])] = p
    return out


def normalizar_otimizacao(valor, avaliacao: dict | None) -> dict:
    """Valida a escolha de pacotes (opt-in) contra a avaliação do plano.

    ``valor`` pode ser ``None``/``False``, uma lista de ids ou
    ``{"pacotes": [...]}``. Qualquer pacote desconhecido ou não disponível
    para este ficheiro é recusado (fail-closed).
    """
    if valor in (None, False, "", []):
        return {"pacotes": []}
    if isinstance(valor, dict):
        bruto = valor.get("pacotes")
    elif isinstance(valor, (list, tuple)):
        bruto = valor
    else:
        raise ErroPreparacao("otimizador-invalido",
                             "A escolha do otimizador tem de ser uma lista de pacotes ou «pacotes» num objeto.")
    if bruto is None:
        return {"pacotes": []}
    if not isinstance(bruto, (list, tuple)):
        raise ErroPreparacao("otimizador-invalido",
                             "A escolha do otimizador tem de indicar os pacotes como lista.")
    disponiveis = _pacotes_por_id(avaliacao or {})
    validos = {p[0] for p in PACOTES}
    escolhidos: list[str] = []
    for item in bruto:
        pid = str(item or "").strip()
        if pid not in validos:
            raise ErroPreparacao("otimizador-pacote-desconhecido",
                                 f"Pacote do otimizador desconhecido: {pid!r}. Nada foi alterado.")
        pac = disponiveis.get(pid)
        if not isinstance(pac, dict) or not pac.get("disponivel"):
            motivo = (pac or {}).get("motivo") if isinstance(pac, dict) else None
            raise ErroPreparacao("otimizador-pacote-indisponivel",
                                 f"O pacote {pid!r} do otimizador não está disponível para este ficheiro. "
                                 + str(motivo or "Nada foi alterado."))
        if pid not in escolhidos:
            escolhidos.append(pid)
    ordem = [p[0] for p in PACOTES]
    return {"pacotes": [p for p in ordem if p in escolhidos]}


def aplicar_pacotes(config: dict, avaliacao: dict | None, pacotes) -> tuple[dict, dict]:
    """Aplica só os pacotes escolhidos a uma cópia de ``config``.

    Verifica o valor atual contra o «antes» registado no plano; se algo mudou
    desde a avaliação, falha fechado e nada é aplicado. Devolve
    ``(config_nova, info)``.
    """
    cfg = copy.deepcopy(config if isinstance(config, dict) else {})
    avaliacao = avaliacao if isinstance(avaliacao, dict) else {}
    por_id = _pacotes_por_id(avaliacao)
    escolhidos = [str(p) for p in (pacotes or [])]
    info = {"pacotes": escolhidos, "alteracoes": [], "ignoradas": [], "chaves": []}
    for pid in escolhidos:
        pac = por_id.get(pid)
        if not isinstance(pac, dict):
            raise ErroPreparacao("otimizador-pacote-desconhecido",
                                 f"O pacote {pid!r} não existe no plano. Nada foi alterado.")
        if not pac.get("disponivel"):
            raise ErroPreparacao("otimizador-pacote-indisponivel",
                                 f"O pacote {pid!r} do otimizador não está disponível para este ficheiro. "
                                 + str(pac.get("motivo") or "Nada foi alterado."))
        for alt in pac.get("alteracoes") or []:
            if not isinstance(alt, dict) or not alt.get("chave"):
                continue
            chave = str(alt["chave"])
            if chave not in cfg:
                raise ErroPreparacao("otimizador-chave-desconhecida",
                                     f"O perfil de destino não tem a chave {chave!r}; a regra foi recusada. Nada foi alterado.")
            if not _mesmo(cfg.get(chave), alt.get("antes")):
                raise ErroPreparacao("otimizador-desatualizado",
                                     f"O valor de {chave!r} mudou desde que o plano foi mostrado. Volta a propor; nada foi alterado.")
            cfg[chave] = alt["depois"]
            info["alteracoes"].append(dict(alt))
            info["chaves"].append(chave)
        info["ignoradas"].extend([dict(x) for x in (pac.get("ignoradas") or []) if isinstance(x, dict)])
    info["chaves"] = sorted(set(info["chaves"]))
    if info["chaves"]:
        _marcar_different_settings(cfg, info["chaves"])
    return cfg, info


def _marcar_different_settings(cfg: dict, chaves) -> None:
    """Acrescenta as chaves alteradas à lista de diferenças do projeto Orca.

    ``different_settings_to_system`` é uma lista de strings separadas por ``;``:
    processo, filamentos (um por extrusor) e máquina. As chaves do otimizador
    são de processo; ficam no primeiro grupo, sem duplicar.
    """
    marcadores = cfg.get("different_settings_to_system")
    if not isinstance(marcadores, list) or not marcadores:
        return
    try:
        primeiro = [x for x in str(marcadores[0] or "").split(";") if x]
    except Exception:
        return
    existentes = {k for k in primeiro}
    for chave in chaves:
        if chave not in existentes and chave not in ("different_settings_to_system",):
            primeiro.append(chave)
            existentes.add(chave)
    marcadores[0] = ";".join(sorted(existentes))


# ---- PrusaSlicer: configuração em config/ini -------------------------------

def ler_config_ini(texto: str) -> dict:
    """Lê um print settings INI do PrusaSlicer para um dicionário chave→valor."""
    cfg: dict[str, str] = {}
    for linha in str(texto or "").splitlines():
        s = linha.strip()
        if not s or s.startswith(("#", ";", "[")):
            continue
        if "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        if k:
            cfg[k] = v.strip()
    return cfg


def escrever_config_ini(texto: str, alteracoes) -> str:
    """Reescreve só as chaves indicadas num INI, preservando o resto das linhas."""
    mudancas = {str(a["chave"]): _texto(a["depois"]) for a in (alteracoes or [])
                if isinstance(a, dict) and a.get("chave")}
    if not mudancas:
        return str(texto or "")
    vistas: set[str] = set()
    saida: list[str] = []
    for linha in str(texto or "").splitlines():
        s = linha.strip()
        if s and not s.startswith(("#", ";", "[")) and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in mudancas:
                saida.append(f"{k} = {mudancas[k]}")
                vistas.add(k)
                continue
        saida.append(linha)
    for k in sorted(mudancas):
        if k not in vistas:
            saida.append(f"{k} = {mudancas[k]}")
    return "\n".join(saida) + ("\n" if str(texto or "").endswith("\n") else "")


def aplicar_pacotes_ini(texto: str, avaliacao: dict | None, pacotes) -> tuple[str, dict]:
    """Aplica os pacotes escolhidos a um INI PrusaSlicer (só no texto novo)."""
    cfg = ler_config_ini(texto)
    config_nova, info = aplicar_pacotes(cfg, avaliacao, pacotes)
    if not info["alteracoes"]:
        return str(texto or ""), info
    return escrever_config_ini(texto, info["alteracoes"]), info
