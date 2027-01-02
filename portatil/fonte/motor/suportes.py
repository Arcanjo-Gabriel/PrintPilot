"""Diagnóstico de suportes/orientação e comparação real no slicer da marca.

Tudo aqui é uma **sugestão**: a geometria mede sobrehang/saliência e estima
contacto/volume de suporte; o fatiamento real com os perfis oficiais (lidos
sem escrever nos slicers) confirma tempo, material e uso de suporte. Nunca se
envia nada para a impressora e o ficheiro original não é alterado.
"""

from __future__ import annotations

import math
import re
import shutil
import tempfile
import time
from pathlib import Path

from . import leitura
from .erros import ErroPreparacao
from .malha import (
    Malha, caixa, fator_unidade_3mf, ler_malha, normalizar, transformar, volume_assinado,
    escrever_stl,
)

ANGULO_PADRAO = 45.0
TOL_CONTACTO = 0.3
_ROT_CACHE: list[dict] | None = None
_VARIANTES = [
    {
        "id": "sem_suportes", "rotulo": "Sem suportes",
        "overrides": {"enable_support": "0"},
    },
    {
        "id": "tree_30", "rotulo": "Tree/organic · 30°",
        "overrides": {"enable_support": "1", "support_type": "tree(auto)", "support_threshold_angle": "30"},
    },
    {
        "id": "normal_30", "rotulo": "Normal · 30°",
        "overrides": {"enable_support": "1", "support_type": "normal(auto)", "support_threshold_angle": "30"},
    },
    {
        "id": "tree_45", "rotulo": "Tree/organic · 45°",
        "overrides": {"enable_support": "1", "support_type": "tree(auto)", "support_threshold_angle": "45"},
    },
    {
        "id": "normal_45", "rotulo": "Normal · 45°",
        "overrides": {"enable_support": "1", "support_type": "normal(auto)", "support_threshold_angle": "45"},
    },
    {
        "id": "tree_30_so_mesa", "rotulo": "Tree/organic · 30° · só na mesa",
        "overrides": {"enable_support": "1", "support_type": "tree(auto)", "support_threshold_angle": "30",
                      "support_on_build_plate_only": "1"},
    },
    {
        "id": "tree_30_sem_interface", "rotulo": "Tree/organic · 30° · sem interface",
        "overrides": {"enable_support": "1", "support_type": "tree(auto)", "support_threshold_angle": "30",
                      "support_interface_top_layers": "0", "support_interface_bottom_layers": "0"},
    },
]


# ---- orientações -----------------------------------------------------------

def _rotacoes() -> list[dict]:
    global _ROT_CACHE
    if _ROT_CACHE is not None:
        return _ROT_CACHE
    from itertools import permutations, product

    mats: list[tuple[tuple[int, ...], ...]] = []
    for perm in permutations((0, 1, 2)):
        for sinais in product((-1, 1), repeat=3):
            m = [[0, 0, 0], [0, 0, 0], [0, 0, 0]]
            for i in range(3):
                m[i][perm[i]] = sinais[i]
            det = (
                m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
                - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0])
            )
            if det == 1:
                mats.append(tuple(tuple(int(x) for x in row) for row in m))
    ident = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
    mats.sort(key=lambda m: (0 if m == ident else 1, m))
    saida = []
    for i, m in enumerate(mats):
        baixo = tuple(-m[2][k] for k in range(3))  # direção original que fica para baixo
        nomes = {
            (0, 0, -1): "Como está (sem rodar)",
            (0, 0, 1): "Invertido (face +Z para baixo)",
            (1, 0, 0): "Deitado sobre a face +X",
            (-1, 0, 0): "Deitado sobre a face -X",
            (0, 1, 0): "Deitado sobre a face +Y",
            (0, -1, 0): "Deitado sobre a face -Y",
        }
        desc = nomes.get(baixo, "Orientação alternativa")
        if m == ident:
            desc = "Como está (sem rodar)"
        elif baixo == (0, 0, -1):
            desc = "Na mesma face, rodado em torno de Z (90°)" if m[0][1] else "Na mesma face, rodado em torno de Z (180°)"
        saida.append({"id": f"o{i}", "matriz": [list(r) for r in m],
                      "descricao": desc, "direcao_baixo": list(baixo), "identidade": m == ident})
    _ROT_CACHE = saida
    return saida


def rotacoes_orientacao() -> list[dict]:
    return _rotacoes()


def _obter_rotacao(oid: str | None) -> dict:
    rots = _rotacoes()
    if not oid:
        return rots[0]
    for r in rots:
        if r["id"] == oid:
            return r
    raise ErroPreparacao("orientacao-invalida", f"Orientação desconhecida: {oid!r}.")


# ---- leitura de triângulos (qualquer 3MF/STL, só para diagnóstico) ---------

def _tag_local(nome: str) -> str:
    return nome.rsplit("}", 1)[-1]


def triangulos_3mf(caminho: str | Path) -> list[tuple[tuple[float, float, float], ...]]:
    """Expande todos os objetos/componentes/build de um 3MF para triângulos (mm)."""
    from .analisar import _det3, _mat_mul, _matriz_3mf, _ponto_mat

    path = Path(caminho)
    z, membros = leitura.ler_zip(path)
    with z:
        nomes = list(membros)
        modelos = sorted(n for n in nomes if n.lower().startswith("3d/") and n.lower().endswith(".model"))
        if not modelos:
            raise ErroPreparacao("3mf-sem-modelo", "O 3MF não contém modelos 3D.")
        principal = "3D/3dmodel.model" if "3D/3dmodel.model" in nomes else modelos[0]
        if "_rels/.rels" in nomes:
            rels = leitura.ler_xml_membro(z, "_rels/.rels")
            for rel in rels:
                if _tag_local(rel.tag) == "Relationship" and str(rel.attrib.get("Type", "")).endswith("/3dmodel"):
                    alvo = str(rel.attrib.get("Target", "")).lstrip("/")
                    if alvo in nomes:
                        principal = alvo
                        break
        objetos: dict[tuple[str, str], dict] = {}
        builds: list[tuple[str, str, tuple]] = []
        fatores: dict[str, float] = {}
        vistos: set[str] = set()
        for membro in modelos:
            if membro in vistos:
                continue
            vistos.add(membro)
            raiz = leitura.ler_xml_membro(z, membro)
            _unidade, fatores[membro] = fator_unidade_3mf(raiz)
            for obj in (e for e in raiz.iter() if _tag_local(e.tag) == "object"):
                oid = str(obj.attrib.get("id", ""))
                if not oid:
                    continue
                rec = {"vertices": [], "triangulos": [], "componentes": []}
                for filho in obj:
                    fl = _tag_local(filho.tag)
                    if fl == "mesh":
                        for secao in filho:
                            sl = _tag_local(secao.tag)
                            if sl == "vertices":
                                for v in secao:
                                    if _tag_local(v.tag) == "vertex":
                                        try:
                                            rec["vertices"].append((float(v.attrib["x"]), float(v.attrib["y"]), float(v.attrib["z"])))
                                        except (KeyError, ValueError):
                                            pass
                            elif sl == "triangles":
                                for t in secao:
                                    if _tag_local(t.tag) == "triangle":
                                        try:
                                            rec["triangulos"].append((int(t.attrib["v1"]), int(t.attrib["v2"]), int(t.attrib["v3"])))
                                        except (KeyError, ValueError):
                                            pass
                    elif fl == "components":
                        for comp in filho:
                            if _tag_local(comp.tag) != "component":
                                continue
                            path_ref = ""
                            for k, v in comp.attrib.items():
                                if _tag_local(k).lower() == "path":
                                    path_ref = str(v)
                            try:
                                mt = _matriz_3mf(comp.attrib.get("transform"))
                            except (ValueError, TypeError):
                                mt = _matriz_3mf(None)
                            rec["componentes"].append((str(comp.attrib.get("objectid", "")), path_ref, mt))
                objetos[(membro, oid)] = rec
            if membro == principal or not builds:
                for item in (e for e in raiz.iter() if _tag_local(e.tag) == "item"):
                    oid = str(item.attrib.get("objectid", ""))
                    try:
                        mt = _matriz_3mf(item.attrib.get("transform"))
                    except (ValueError, TypeError):
                        mt = _matriz_3mf(None)
                    builds.append((membro, oid, mt))
        sockets = list(builds)
        tris: list[tuple[tuple[float, float, float], ...]] = []
        limite = 2_500_000

        def resolver(membro_atual: str, alvo: str) -> str | None:
            if not alvo:
                return membro_atual
            p = alvo.lstrip("/")
            if p in nomes:
                return p
            if "/" not in p and membro_atual.lower().startswith("3d/objects/"):
                cand = next((n for n in nomes if n.lower() == ("3d/objects/" + p).lower()), None)
                if cand:
                    return cand
            return None

        def expandir(membro: str, oid: str, matriz, nivel: int, pilha: tuple, fator_raiz: float) -> None:
            if nivel > 32 or len(tris) >= limite:
                return
            chave = (membro, oid)
            if chave in pilha or chave not in objetos:
                return
            rec = objetos[chave]
            if rec["triangulos"]:
                vs = rec["vertices"]
                invertido = _det3(matriz) < 0
                for i, j, k in rec["triangulos"]:
                    if i < 0 or j < 0 or k < 0 or i >= len(vs) or j >= len(vs) or k >= len(vs):
                        continue
                    a, b, c = vs[i], vs[j], vs[k]
                    pa0, pb0, pc0 = _ponto_mat(a, matriz), _ponto_mat(b, matriz), _ponto_mat(c, matriz)
                    pa = (pa0[0] * fator_raiz, pa0[1] * fator_raiz, pa0[2] * fator_raiz)
                    pb = (pb0[0] * fator_raiz, pb0[1] * fator_raiz, pb0[2] * fator_raiz)
                    pc = (pc0[0] * fator_raiz, pc0[1] * fator_raiz, pc0[2] * fator_raiz)
                    if invertido:
                        pb, pc = pc, pb
                    if all(math.isfinite(x) for p in (pa, pb, pc) for x in p):
                        tris.append((pa, pb, pc))
                        if len(tris) >= limite:
                            return
            for oid_filho, pref, mt in rec["componentes"]:
                alvo = resolver(membro, pref) if pref else membro
                if alvo is None:
                    continue
                if fatores.get(alvo) != fator_raiz:
                    raise ErroPreparacao(
                        "3mf-unidades-incompativeis",
                        f"O 3MF usa unidades diferentes no modelo principal e no submodelo "
                        f"{alvo!r}; o diagnóstico não converte unidades entre submodelos. "
                        "Exporta o projeto com uma única unidade.",
                    )
                expandir(alvo, oid_filho, _mat_mul(mt, matriz), nivel + 1, (*pilha, chave), fator_raiz)

        for membro, oid, mt in sockets:
            expandir(membro, oid, mt, 0, (), fatores.get(membro, 1.0))
        if not tris:
            raise ErroPreparacao("3mf-sem-malha", "O 3MF não tem malhas utilizáveis nos itens de build.")
        return tris


def triangulos_para_diagnostico(caminho: str | Path) -> tuple[list, str]:
    path = Path(caminho)
    ext = path.suffix.lower()
    if ext == ".stl":
        m = ler_malha(path)[0]
        return [(m.vertices[a], m.vertices[b], m.vertices[c]) for a, b, c in m.triangulos], "stl"
    if ext == ".3mf":
        return triangulos_3mf(path), "3mf"
    raise ErroPreparacao("extensao-nao-suportada", "O diagnóstico só aceita .stl ou .3mf.")


# ---- volume da impressora --------------------------------------------------

def _pontos_area(texto) -> list[tuple[float, float]]:
    if isinstance(texto, str):
        partes = texto.split(",")
    elif isinstance(texto, (list, tuple)):
        partes = list(texto)
    else:
        return []
    pontos: list[tuple[float, float]] = []
    for item in partes:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            try:
                pontos.append((float(item[0]), float(item[1])))
            except (TypeError, ValueError):
                pass
            continue
        s = str(item).strip().strip("[]")
        if not s:
            continue
        if "x" in s.lower():
            sep = "x" if "x" in s else "X"
            a, _, b = s.partition(sep)
            try:
                pontos.append((float(a), float(b)))
            except ValueError:
                pass
        else:
            nums = re.findall(r"-?\d+(?:\.\d+)?", s)
            if len(nums) >= 2:
                pontos.append((float(nums[0]), float(nums[1])))
    return pontos


def volume_impressao(impressora: str | None = None, bico: str = "0.4", marca=None) -> dict:
    from .impressoras import IMPRESSORA_PADRAO, base_slicer, marca_id, marca_info, maquina_para, rotulo
    from ponte_slicer.catalogo import PresetStore

    base = base_slicer(impressora) or IMPRESSORA_PADRAO
    mid = marca_id(base, marca)
    mi = marca_info(mid)
    try:
        store = PresetStore(mid)
    except Exception as e:
        return {"disponivel": False, "motivo": f"Catálogo de perfis indisponível: {type(e).__name__}", "impressora": base, "marca_id": mid}
    nome_maquina = maquina_para(base, str(bico or "0.4"))
    cfg = None
    erro = None
    for cand in (nome_maquina, base):
        try:
            cfg = store.resolve("machine", cand)
            nome_maquina = cand
            break
        except (LookupError, ValueError) as e:
            erro = e
    if cfg is None:
        return {"disponivel": False, "motivo": f"Perfil da máquina não encontrado: {erro}", "impressora": base, "marca_id": mid, "slicer": mi["slicer"]}
    pontos = _pontos_area(cfg.get("printable_area"))
    try:
        altura = float(str(cfg.get("printable_height", "0")).replace(",", "."))
    except ValueError:
        altura = 0.0
    if len(pontos) < 3 or altura <= 0:
        return {"disponivel": False, "motivo": "O perfil da máquina não declara printable_area/printable_height utilizáveis.", "impressora": base, "marca_id": mid, "slicer": mi["slicer"], "perfil": nome_maquina}
    xs = [p[0] for p in pontos]
    ys = [p[1] for p in pontos]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    area = 0.0
    for i in range(len(pontos)):
        xa, ya = pontos[i]
        xb, yb = pontos[(i + 1) % len(pontos)]
        area += xa * yb - xb * ya
    return {
        "disponivel": True, "impressora": base, "rotulo": rotulo(base), "marca_id": mid,
        "marca": mi["nome"], "slicer": mi["slicer"], "perfil": nome_maquina,
        "bico_mm": str(bico), "x_mm": round(x1 - x0, 3), "y_mm": round(y1 - y0, 3), "z_mm": round(altura, 3),
        "min_mm": [round(x0, 3), round(y0, 3), 0.0], "max_mm": [round(x1, 3), round(y1, 3), round(altura, 3)],
        "area_mesa_mm2": round(abs(area) / 2.0, 1), "contorno_mm": [[round(x, 3), round(y, 3)] for x, y in pontos],
        "fonte": "perfil oficial da máquina (printable_area/printable_height), só leitura",
    }


# ---- medição geométrica por orientação ------------------------------------

def _volume_assinado_tris(tris) -> float:
    total = 0.0
    for (a, b, c) in tris:
        total += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
    return total


def _corrigir_orientacao(tris):
    """Política MOT-05: volume assinado negativo → inverter normais em memória.

    O ficheiro original nunca é alterado. Devolve (triângulos, invertida).
    """
    if _volume_assinado_tris(tris) < -1e-6:
        return [(a, c, b) for (a, b, c) in tris], True
    return list(tris), False


def _medir_orientacao(tris, rot: dict, angulo: float, *, incluir_somas: bool = False) -> dict:
    tris, normais_invertidas = _corrigir_orientacao(tris)
    m = rot["matriz"]
    cos_lim = math.cos(math.radians(float(angulo)))
    pts = []
    total_area = 0.0
    frente_baixo = 0.0
    contacto = 0.0
    saliencia = 0.0
    vol_sup = 0.0
    soma_altura = 0.0
    xs = []
    ys = []
    zs = []
    for tri in tris:
        tp = []
        for p in tri:
            x = m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2]
            y = m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2]
            z = m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2]
            tp.append((x, y, z))
            xs.append(x); ys.append(y); zs.append(z)
        pts.append(tp)
    if not pts:
        return {"disponivel": False}
    bmin = (min(xs), min(ys), min(zs))
    bmax = (max(xs), max(ys), max(zs))
    zmin = bmin[2]
    volume = 0.0
    for (a, b, c) in pts:
        volume += (
            a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0])
        ) / 6.0
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        comp = math.sqrt(nx * nx + ny * ny + nz * nz)
        if comp <= 0:
            continue
        area = comp * 0.5
        nz /= comp
        total_area += area
        cz = (a[2] + b[2] + c[2]) / 3.0
        if nz <= -cos_lim:
            frente_baixo += area
            # Contacto com a mesa: face quase horizontal apoiada na base.
            eh_contacto = cz <= zmin + TOL_CONTACTO and nz <= -0.5
            if eh_contacto:
                contacto += area
            else:
                saliencia += area
                h = max(0.0, cz - zmin)
                vol_sup += area * h
                soma_altura += area * h
    pct = (100.0 * saliencia / total_area) if total_area else 0.0
    altura_media = (soma_altura / saliencia) if saliencia > 0 else 0.0
    saida = {
        "disponivel": True,
        "dimensoes_mm": {"x": round(bmax[0] - bmin[0], 3), "y": round(bmax[1] - bmin[1], 3), "z": round(bmax[2] - bmin[2], 3)},
        "caixa_mm": {"min": [round(v, 3) for v in bmin], "max": [round(v, 3) for v in bmax]},
        "volume_mm3": round(abs(volume), 2), "area_total_mm2": round(total_area, 2),
        "area_contacto_mesa_mm2": round(contacto, 2),
        "area_virada_para_baixo_mm2": round(frente_baixo, 2),
        "area_saliencia_mm2": round(saliencia, 2),
        "percentagem_saliencia": round(pct, 2),
        "area_contacto_suporte_estimada_mm2": round(saliencia, 2),
        "altura_media_suporte_mm": round(altura_media, 2),
        "volume_suporte_estimado_cm3": round(vol_sup / 1000.0, 2),
        "angulo_limite_graus": float(angulo),
        "normais_invertidas_corrigidas": normais_invertidas,
        "metodo": "geometria: faces viradas para baixo mais horizontais que o ângulo limite, excluindo a mesa; estimativa, não é garantia",
    }
    if incluir_somas:
        # Valores sem arredondamento para agregar vários grupos sem acumular
        # erro de arredondamento. É uma chave interna; não vai para a API.
        saida["somas_exatas"] = {
            "area_total_mm2": total_area,
            "area_saliencia_mm2": saliencia,
            "area_contacto_mesa_mm2": contacto,
            "area_virada_para_baixo_mm2": frente_baixo,
            "volume_suporte_mm3": vol_sup,
            "soma_altura": soma_altura,
        }
    return saida


def _cabe(dims: dict, volume: dict) -> tuple[bool, list[dict]]:
    eixos = []
    for chave, lim in (("x", "x_mm"), ("y", "y_mm"), ("z", "z_mm")):
        d, l = float(dims.get(chave, 0)), float(volume.get(lim, 0))
        if d > l + 0.001:
            eixos.append({"eixo": chave.upper(), "modelo_mm": round(d, 3), "limite_mm": round(l, 3), "excesso_mm": round(d - l, 3)})
    return not eixos, eixos


def avaliar_orientacoes(tris, volume: dict, angulo: float = ANGULO_PADRAO) -> list[dict]:
    out = []
    for rot in _rotacoes():
        med = _medir_orientacao(tris, rot, angulo)
        if not med.get("disponivel"):
            continue
        cabe, excessos = _cabe(med["dimensoes_mm"], volume) if volume.get("disponivel") else (None, [])
        out.append({
            "id": rot["id"], "descricao": rot["descricao"], "matriz": rot["matriz"],
            "identidade": rot["identidade"], "cabe": cabe, "eixos_excedidos": excessos,
            "medicoes": med,
        })
    return out


def _distribuicao_saliencia(tris, rot: dict, angulo: float, faixas: int = 12) -> list[dict]:
    tris, _ = _corrigir_orientacao(tris)
    m = rot["matriz"]
    med = _medir_orientacao(tris, rot, angulo)
    if not med.get("disponivel"):
        return []
    zmin, zmax = med["caixa_mm"]["min"][2], med["caixa_mm"]["max"][2]
    altura = max(1e-6, zmax - zmin)
    cos_lim = math.cos(math.radians(float(angulo)))
    bandas = [0.0] * faixas
    for tri in tris:
        tp = []
        for p in tri:
            tp.append((
                m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2],
                m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2],
                m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2],
            ))
        a, b, c = tp
        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        comp = math.sqrt(nx * nx + ny * ny + nz * nz)
        if comp <= 0:
            continue
        area = comp * 0.5
        nz /= comp
        cz = (a[2] + b[2] + c[2]) / 3.0
        if nz <= -cos_lim and cz > zmin + TOL_CONTACTO:
            idx = min(faixas - 1, max(0, int((cz - zmin) / altura * faixas)))
            bandas[idx] += area
    return [{"inicio_mm": round(i / faixas * altura, 2), "fim_mm": round((i + 1) / faixas * altura, 2),
             "area_saliencia_mm2": round(a, 2)} for i, a in enumerate(bandas)]


def _sugerir_corte(dims: dict, volume: dict, med: dict, tris, rot: dict, angulo: float) -> dict | None:
    """Sugere plano(s) de corte: obrigatório (não cabe) ou opcional (suporte)."""
    if not volume.get("disponivel"):
        return None
    excessos = []
    for i, (chave, lim) in enumerate((("x", "x_mm"), ("y", "y_mm"), ("z", "z_mm"))):
        d, l = float(dims[chave]), float(volume[lim])
        if d > l + 0.001:
            excessos.append((i, chave, d, l, math.ceil(d / l - 1e-9) - 1))
    if excessos:
        # Escolhe o eixo com mais excesso relativo para o primeiro corte.
        eixo, chave, d, l, cortes_necessarios = max(excessos, key=lambda x: (x[2] / x[3], x[0]))
        pos = d / 2.0
        if d <= 2.0 * l:
            pos = min(l, max(d - l, d / 2.0))
        planos = [{
            "eixo": chave.upper(), "posicao_relativa_mm": round(pos, 2),
            "uma_divisao_basta": bool(d <= 2.0 * l and len(excessos) == 1),
            "cortes_minimos_necessarios": sum(x[4] for x in excessos),
            "justificacao": f"{chave.upper()} tem {d:.1f} mm e o volume do perfil permite {l:.1f} mm; "
                            f"um corte a {pos:.1f} mm da caixa reduz as duas partes ao limite quando possível.",
        }]
        return {
            "necessario": True, "motivo": "nao-cabe", "planos": planos,
            "explicacao": "O modelo não cabe no volume de impressão deste perfil, em nenhuma orientação testada. "
                          "É necessário dividir (ou usar uma impressora/bico com volume maior).",
        }
    if med.get("percentagem_saliencia", 0.0) >= 8.0 or (
        med.get("area_saliencia_mm2", 0.0) >= 800.0 and med.get("percentagem_saliencia", 0.0) >= 4.0
    ):
        bandas = _distribuicao_saliencia(tris, rot, angulo)
        if bandas:
            maxima = max(bandas, key=lambda b: b["area_saliencia_mm2"])
            if maxima["area_saliencia_mm2"] > 0:
                pos = max(1.0, minima := maxima["inicio_mm"])
                dimz = dims["z"]
                pos = min(max(pos, 1.0), max(1.0, dimz - 1.0))
                return {
                    "necessario": False, "motivo": "suporte-excessivo",
                    "planos": [{
                        "eixo": "Z", "posicao_relativa_mm": round(pos, 2),
                        "justificacao": f"A maior zona de saliência está entre Z={maxima['inicio_mm']:.1f} e "
                                        f"Z={maxima['fim_mm']:.1f} mm. Um corte aí separa essa zona e permite orientá-la de forma diferente.",
                    }],
                    "explicacao": "O modelo cabe, mas há saliência que pode exigir suporte excessivo. "
                                  "Sugere-se comparar orientações no slicer e, se necessário, um corte opcional.",
                }
    return None


def _medir_grupos_3mf(caminho: str | Path, volume: dict, angulo: float, tris=None):
    """Avalia cada tabuleiro/objeto de um 3MF face à mesa escolhida.

    Mede a caixa de cada grupo (medição rápida, sem somar grupos distantes);
    devolve ``grupos`` (id, tipo, dimensões, cabe, eixos excedidos) e o
    maior grupo. Se a geometria não permitir grupos, devolve ``None``.
    """
    from .analisar import grupos_geometria_3mf

    try:
        geo = grupos_geometria_3mf(caminho, "0.4")
    except ErroPreparacao:
        return None
    except Exception:
        return None
    info = geo.get("grupos") if isinstance(geo.get("grupos"), dict) else None
    if not info or not isinstance(info.get("grupos"), list) or not info["grupos"]:
        return None
    tris_por_grupo = geo.get("grupos_triangulos") if isinstance(geo.get("grupos_triangulos"), dict) else {}
    ident = _rotacoes()[0]
    medidas_por_grupo = {}
    somas = {"area_total_mm2": 0.0, "area_saliencia_mm2": 0.0, "area_contacto_mesa_mm2": 0.0,
             "area_virada_para_baixo_mm2": 0.0, "volume_suporte_mm3": 0.0, "soma_altura": 0.0}
    normais_invertidas = False
    completos = bool(tris_por_grupo)
    saida = []
    for g in info["grupos"]:
        dims = g.get("dimensoes_mm") or []
        if len(dims) < 3:
            completos = False
            continue
        dims_dict = {"x": float(dims[0]), "y": float(dims[1]), "z": float(dims[2])}
        cabe, excessos = _cabe(dims_dict, volume) if volume.get("disponivel") else (None, [])
        tris_g = tris_por_grupo.get(g.get("id"))
        med = None
        if tris_g:
            med = _medir_orientacao(tris_g, ident, angulo, incluir_somas=True)
        if not isinstance(med, dict) or not med.get("disponivel"):
            completos = False
        else:
            exatas = med.get("somas_exatas") or {}
            for k in somas:
                somas[k] += float(exatas.get(k) or 0.0)
            normais_invertidas = normais_invertidas or bool(med.get("normais_invertidas_corrigidas"))
            medidas_por_grupo[g.get("id")] = {k: v for k, v in med.items() if k != "somas_exatas"}
        item = {
            "id": g.get("id"), "tipo": g.get("tipo"), "nome": g.get("nome"),
            "objetos": g.get("objetos") or [],
            "dimensoes_mm": dims_dict, "caixa_mm": g.get("caixa_mm"),
            "triangulos": g.get("triangulos"), "cabe": cabe, "eixos_excedidos": excessos,
        }
        if g.get("id") in medidas_por_grupo:
            item["medicoes"] = medidas_por_grupo[g.get("id")]
        saida.append(item)
    if not saida:
        return None
    maior = max(saida, key=lambda x: (x["dimensoes_mm"]["x"] * x["dimensoes_mm"]["y"] * x["dimensoes_mm"]["z"], x.get("triangulos") or 0))
    agregadas = None
    motivo_medicoes = None
    if completos and saida:
        area_total = somas["area_total_mm2"]
        saliencia = somas["area_saliencia_mm2"]
        contacto = somas["area_contacto_mesa_mm2"]
        vol_sup = somas["volume_suporte_mm3"]
        pct = (100.0 * saliencia / area_total) if area_total else 0.0
        altura = (somas["soma_altura"] / saliencia) if saliencia > 0 else 0.0
        agregadas = {
            "disponivel": True,
            "metodo": ("geometria por grupo: soma das áreas e volumes de todos os tabuleiros/objetos, "
                       "na orientação atual; estimativa, não é garantia"),
            "dimensoes_mm": maior["dimensoes_mm"], "caixa_mm": maior.get("caixa_mm"),
            "volume_mm3": round(sum(float(m.get("volume_mm3") or 0.0) for m in medidas_por_grupo.values()), 2),
            "area_total_mm2": round(area_total, 2),
            "area_contacto_mesa_mm2": round(contacto, 2),
            "area_virada_para_baixo_mm2": round(somas["area_virada_para_baixo_mm2"], 2),
            "area_saliencia_mm2": round(saliencia, 2),
            "percentagem_saliencia": round(pct, 2),
            "area_contacto_suporte_estimada_mm2": round(saliencia, 2),
            "altura_media_suporte_mm": round(altura, 2),
            "volume_suporte_estimado_cm3": round(vol_sup / 1000.0, 2),
            "angulo_limite_graus": float(angulo),
            "normais_invertidas_corrigidas": normais_invertidas,
            "grupos_medidos": len(medidas_por_grupo),
        }
    elif tris:
        # Acima do limite da análise detalhada por grupo (ou sem triângulos
        # por grupo), mas com a malha expandida ainda disponível: mede todos
        # os triângulos reais uma vez, na orientação atual. Não se inventam
        # valores; se a malha não tiver triângulos, fica null com motivo.
        med_total = _medir_orientacao(tris, ident, angulo, incluir_somas=True)
        if med_total.get("disponivel"):
            agregadas = {k: v for k, v in med_total.items() if k != "somas_exatas"}
            agregadas["dimensoes_mm"] = maior["dimensoes_mm"]
            agregadas["caixa_mm"] = maior.get("caixa_mm")
            agregadas["metodo"] = ("geometria: todos os triângulos expandidos dos grupos, "
                                   "na orientação atual; estimativa, não é garantia")
            agregadas["grupos_medidos"] = None
        else:
            motivo_medicoes = ("As métricas de saliência/contacto/suporte não foram calculadas: "
                               "a malha não tem triângulos utilizáveis.")
    if agregadas is None:
        if motivo_medicoes is None:
            motivo_medicoes = ("As métricas de saliência/contacto/suporte não foram calculadas: "
                               "a geometria detalhada por grupo não está disponível (limite de triângulos ou malhas ilegíveis).")
    return {"tipo": info.get("tipo"), "quantidade": len(saida), "grupos": saida, "maior": maior,
            "avisos": list(geo.get("avisos") or []),
            "medicoes_agregadas": agregadas, "medicoes_motivo": motivo_medicoes}


def divisao_disponivel_para(caminho: str | Path) -> tuple[bool, str | None]:
    """Indica se a divisão segura automática se aplica a este ficheiro.

    Usa a leitura segura já existente (STL, 3MF simples/pintado de peça única);
    um 3MF composto, com vários objetos, modificadores ou várias placas fica
    bloqueado com o motivo concreto.
    """
    path = Path(caminho)
    try:
        if path.suffix.lower() == ".3mf":
            from .pintura3mf import ler_3mf_divisivel

            ler_3mf_divisivel(path)
        elif path.suffix.lower() == ".stl":
            from .malha import ler_malha

            ler_malha(path)
        else:
            return False, "A divisão segura só se aplica a STL ou 3MF."
    except ErroPreparacao as e:
        return False, e.mensagem
    except Exception as e:
        return False, f"Não foi possível confirmar a elegibilidade para divisão ({type(e).__name__})."
    return True, None


def diagnosticar_suportes(caminho: str, bico: str = "0.4", objetivo: str = "funcional",
                           impressora: str | None = None, marca=None, angulo_suporte_graus: float = ANGULO_PADRAO) -> dict:
    from .impressoras import IMPRESSORA_PADRAO, base_slicer

    path = Path(caminho)
    if not path.is_file():
        raise ErroPreparacao("ficheiro-inexistente", f"O ficheiro não existe: {path}")
    try:
        angulo = float(angulo_suporte_graus)
    except (TypeError, ValueError) as e:
        raise ErroPreparacao("angulo-invalido", "O ângulo limite tem de ser numérico (graus).") from e
    if not (10.0 <= angulo <= 85.0):
        raise ErroPreparacao("angulo-invalido", "O ângulo limite tem de estar entre 10° e 85°.")
    base_imp = base_slicer(impressora) or IMPRESSORA_PADRAO
    tris, tipo = triangulos_para_diagnostico(path)
    volume = volume_impressao(base_imp, str(bico or "0.4"), marca)
    # 3MF com vários tabuleiros/objetos: avaliar cada grupo, nunca somar a
    # distância entre grupos distantes como se fosse uma peça única.
    grupos_info = None
    if tipo == "3mf":
        grupos_info = _medir_grupos_3mf(path, volume, angulo, tris)
    multi_grupo = bool(grupos_info and grupos_info.get("quantidade", 0) > 1)
    if multi_grupo:
        grupos = grupos_info["grupos"]
        maior = grupos_info["maior"]
        dims = maior["dimensoes_mm"]
        med = {
            "disponivel": True,
            "metodo": "caixa envolvente por tabuleiro/objeto (medição rápida)",
            "dimensoes_mm": dims,
            "caixa_mm": maior.get("caixa_mm"),
            "grupos": grupos_info,
            "multi_grupo": True,
            "percentagem_saliencia": None, "area_saliencia_mm2": None,
            "volume_suporte_estimado_cm3": None, "area_contacto_mesa_mm2": None,
            "area_contacto_suporte_estimada_mm2": None, "altura_media_suporte_mm": None,
            "area_total_mm2": None, "volume_mm3": None,
        }
        agregadas = grupos_info.get("medicoes_agregadas") if isinstance(grupos_info, dict) else None
        if isinstance(agregadas, dict) and agregadas.get("disponivel"):
            for campo in ("metodo", "area_total_mm2", "volume_mm3", "area_contacto_mesa_mm2",
                          "area_virada_para_baixo_mm2", "area_saliencia_mm2", "percentagem_saliencia",
                          "area_contacto_suporte_estimada_mm2", "altura_media_suporte_mm",
                          "volume_suporte_estimado_cm3", "angulo_limite_graus",
                          "normais_invertidas_corrigidas"):
                if campo in agregadas:
                    med[campo] = agregadas[campo]
            med["medicoes_agregadas"] = True
        else:
            med["medicoes_motivo"] = (grupos_info.get("medicoes_motivo") if isinstance(grupos_info, dict) else None) or (
                "As métricas de saliência/contacto/suporte não foram calculadas: a geometria detalhada por grupo não está disponível.")
        cabe_atual = all(g.get("cabe") is True for g in grupos) if volume.get("disponivel") else None
        cabe_alguma = cabe_atual
        # O grupo que excede (se algum) é o que interessa para a recomendação.
        excedentes = [g for g in grupos if g.get("cabe") is False]
        excessos = list(maior.get("eixos_excedidos") or [])
        if excedentes:
            maior_excedente = max(excedentes, key=lambda g: (g["dimensoes_mm"]["x"] * g["dimensoes_mm"]["y"] * g["dimensoes_mm"]["z"]))
            maior = maior_excedente
            dims = maior["dimensoes_mm"]
            med["dimensoes_mm"] = dims
            med["caixa_mm"] = maior.get("caixa_mm")
            excessos = maior.get("eixos_excedidos") or []
        viaveis = [g for g in grupos if g.get("cabe") is True]
        melhor = None
        alternativas = []
        alternativa_util = None
        pct = float(med.get("percentagem_saliencia") or 0.0)
        normais_invertidas = bool(med.get("normais_invertidas_corrigidas"))
        area_sal = float(med.get("area_saliencia_mm2") or 0.0)
        suporte_excessivo = bool(pct >= 8.0 or (area_sal >= 800.0 and pct >= 4.0))
        motivos: list[str] = []
        acoes: list[dict] = []
        corte = None
        if volume.get("disponivel"):
            if not cabe_alguma:
                motivos.append("nao-cabe-nenhuma-orientacao")
                corte = _sugerir_corte(dims, volume, med, tris, _rotacoes()[0], angulo)
                acoes.append({"tipo": "cortar", "obrigatorio": True})
            elif not cabe_atual:
                motivos.append("nao-cabe-orientacao-atual")
                acoes.append({"tipo": "rodar", "obrigatorio": True})
                if alternativa_util:
                    acoes.append({"tipo": "orientar", "orientacao": alternativa_util["id"], "obrigatorio": False})
                else:
                    acoes.append({"tipo": "cortar", "obrigatorio": False})
            else:
                motivos.append("cabe")
                acoes.append({"tipo": "comparar-no-slicer", "obrigatorio": False})
        else:
            motivos.append("volume-desconhecido")
            acoes.append({"tipo": "comparar-no-slicer", "obrigatorio": False})
    else:
        avaliacoes = avaliar_orientacoes(tris, volume, angulo)
        ident = next((a for a in avaliacoes if a["identidade"]), avaliacoes[0] if avaliacoes else None)
        if ident is None:
            raise ErroPreparacao("diagnostico-indisponivel", "Não foi possível medir a geometria do modelo.")
        med = ident["medicoes"]
        cabe_atual, excessos = _cabe(med["dimensoes_mm"], volume) if volume.get("disponivel") else (None, [])
        viaveis = [a for a in avaliacoes if a["cabe"] is True]
        melhor = None
        if viaveis:
            melhor = min(viaveis, key=lambda a: (
                a["medicoes"]["percentagem_saliencia"], a["medicoes"]["volume_suporte_estimado_cm3"],
                -a["medicoes"]["area_contacto_mesa_mm2"], 0 if a["identidade"] else 1,
            ))
        cabe_alguma = bool(viaveis) if volume.get("disponivel") else None
        alternativas = [
            a for a in viaveis
            if not a["identidade"] and a["medicoes"]["area_saliencia_mm2"] < med["area_saliencia_mm2"] * 0.75 - 1.0
        ] if volume.get("disponivel") else []
        alternativa_util = None
        if alternativas:
            alternativa_util = min(alternativas, key=lambda a: (a["medicoes"]["percentagem_saliencia"],
                                                                a["medicoes"]["volume_suporte_estimado_cm3"]))
        pct = med.get("percentagem_saliencia", 0.0)
        normais_invertidas = bool(med.get("normais_invertidas_corrigidas"))
        suporte_excessivo = pct >= 8.0 or (med.get("area_saliencia_mm2", 0.0) >= 800.0 and pct >= 4.0)
        motivos: list[str] = []
        acoes: list[dict] = []
        corte = None
        if volume.get("disponivel"):
            if not cabe_alguma:
                motivos.append("nao-cabe-nenhuma-orientacao")
                corte = _sugerir_corte(med["dimensoes_mm"], volume, med, tris, _rotacoes()[0], angulo)
                acoes.append({"tipo": "cortar", "obrigatorio": True})
            elif not cabe_atual:
                motivos.append("nao-cabe-orientacao-atual")
                acoes.append({"tipo": "rodar", "obrigatorio": True})
                if alternativa_util:
                    acoes.append({"tipo": "orientar", "orientacao": alternativa_util["id"], "obrigatorio": False})
                else:
                    acoes.append({"tipo": "cortar", "obrigatorio": False})
            else:
                motivos.append("cabe")
                if suporte_excessivo:
                    motivos.append("suporte-excessivo")
                    if alternativa_util:
                        motivos.append("orientacao-alternativa-reduz-suporte")
                        acoes.append({"tipo": "orientar", "orientacao": alternativa_util["id"], "obrigatorio": False})
                    else:
                        acoes.append({"tipo": "comparar-no-slicer", "obrigatorio": False})
                    corte_opcional = _sugerir_corte(med["dimensoes_mm"], volume, med, tris, _rotacoes()[0], angulo)
                    if corte_opcional:
                        if corte is None or not corte.get("necessario"):
                            corte = corte_opcional
                        acoes.append({"tipo": "cortar", "obrigatorio": False})
                else:
                    acoes.append({"tipo": "comparar-no-slicer", "obrigatorio": False})
        else:
            motivos.append("volume-desconhecido")
            if suporte_excessivo:
                motivos.append("suporte-excessivo")
            acoes.append({"tipo": "comparar-no-slicer", "obrigatorio": False})
    if suporte_excessivo and "suporte-excessivo" not in motivos:
        motivos.append("suporte-excessivo")
    # Ordenar candidatas: viáveis primeiro, depois saliência.
    if multi_grupo:
        candidatas = []
        orientacoes_total = 0
        orientacao_atual = "grupo"
    else:
        ordenadas = sorted(
            avaliacoes,
            key=lambda a: (
                0 if a["cabe"] is True else (1 if a["cabe"] is None else 2),
                a["medicoes"]["percentagem_saliencia"],
                a["medicoes"]["volume_suporte_estimado_cm3"],
                -a["medicoes"]["area_contacto_mesa_mm2"],
                0 if a["identidade"] else 1,
            ),
        )
        candidatas = ordenadas[:6]
        if ident not in candidatas:
            candidatas.insert(0, ident)
        orientacoes_total = len(avaliacoes)
        orientacao_atual = ident["id"]
    div_ok, div_motivo = divisao_disponivel_para(path)
    # texto PT para API/CLI; a UI compõe o texto traduzido a partir dos códigos.
    if not volume.get("disponivel"):
        texto = "Não foi possível ler o volume de impressão do perfil; a recomendação de encaixe fica indisponível. Confirma no slicer."
    elif multi_grupo:
        nome_tipo = "tabuleiros" if grupos_info.get("tipo") == "tabuleiros" else "objetos"
        qtd = grupos_info.get("quantidade") or len(grupos_info.get("grupos") or [])
        if not cabe_alguma:
            texto = (f"O 3MF tem {qtd} {nome_tipo}/peças e um dos grupos excede a mesa de {base_imp} "
                     f"({dims.get('x', 0):.1f} × {dims.get('y', 0):.1f} × {dims.get('z', 0):.1f} mm). "
                     + ("É necessária uma divisão (a divisão automática não se aplica a este 3MF; divide no slicer "
                        "ou usa outra impressora/bico)." if not div_ok
                        else "É necessária uma divisão ou outra impressora/bico."))
        elif not cabe_atual:
            texto = (f"O 3MF tem {qtd} {nome_tipo}/peças; o maior grupo não cabe na orientação atual, mas cabe se for rodado. "
                     "Compara as orientações no slicer.")
        else:
            texto = (f"O 3MF tem {qtd} {nome_tipo}/peças; cada grupo cabe na mesa de {base_imp} (dimensões medidas por tabuleiro/objeto). "
                     "Não é necessária uma divisão por causa do tamanho; confirma a orientação e os suportes no slicer.")
    elif not cabe_alguma:
        texto = "O modelo não cabe no volume de impressão deste perfil em nenhuma orientação testada. É necessária uma divisão ou outra impressora/bico. " + (
            f"Primeiro corte sugerido: {corte['planos'][0]['eixo']} a {corte['planos'][0]['posicao_relativa_mm']:.1f} mm da caixa." if corte else "")
    elif not cabe_atual:
        texto = ("O modelo não cabe na orientação atual, mas cabe se for rodado. " +
                 (f"Alternativa com menos saliência: {alternativa_util['descricao']}." if alternativa_util else "Compara as orientações no slicer.")
                 + " Dividir também é possível.")
    elif suporte_excessivo:
        texto = ("O modelo cabe, mas a saliência é significativa e pode exigir suporte excessivo. " +
                 (f"Sugestão: {alternativa_util['descricao']}." if alternativa_util else "")
                 + " Compara orientações e variantes de suporte no slicer; um corte opcional também pode ajudar.")
    else:
        texto = "O modelo cabe e a saliência geométrica é moderada. Confirma a orientação e os suportes no slicer antes de imprimir."
    avisos_base = [
        {"codigo": "sugestao-nao-garantia", "nivel": "info",
         "mensagem": "A recomendação é uma sugestão de engenharia; confirma sempre a orientação, os suportes e a primeira camada no slicer."},
    ]
    if not div_ok:
        avisos_base.append({"codigo": "divisao-nao-disponivel", "nivel": "info",
                            "mensagem": "A divisão automática não se aplica a este 3MF: "
                                        + (str(div_motivo or "") or "estrutura composta.")})
    if multi_grupo:
        avisos_base.append({"codigo": "3mf-varios-grupos", "nivel": "info",
                            "mensagem": f"O 3MF tem {grupos_info.get('quantidade')} tabuleiros/objetos; o diagnóstico de cabimento foi avaliado por grupo (maior grupo: "
                                        f"{maior['dimensoes_mm']['x']:.1f} × {maior['dimensoes_mm']['y']:.1f} × {maior['dimensoes_mm']['z']:.1f} mm)."})
    if not normais_invertidas:
        pass
    elif not multi_grupo:
        avisos_base.append({"codigo": "malha-invertida-corrigida", "nivel": "info",
                            "mensagem": "A malha tem volume assinado negativo (normais invertidas). O diagnóstico usa a orientação corrigida em memória; o ficheiro original não foi alterado."})
    return {
        "disponivel": True,
        "caminho": str(path), "tipo": tipo, "marca_id": (volume.get("marca_id") if volume.get("disponivel") else None),
        "bico_mm": str(bico or "0.4"), "objetivo": str(objetivo or "funcional"), "impressora": base_imp,
        "angulo_suporte_graus": angulo,
        "volume_impressao": volume,
        "dimensoes_atuais_mm": med["dimensoes_mm"], "caixa_atual_mm": med.get("caixa_mm"),
        "cabe": cabe_atual, "cabe_em_alguma_orientacao": cabe_alguma,
        "eixos_excedidos": excessos,
        "medicoes_atuais": med,
        "normais_invertidas_corrigidas": normais_invertidas,
        "suporte_excessivo": bool(suporte_excessivo),
        "criterio_suporte_excessivo": "saliência ≥ 8% da superfície, ou ≥ 800 mm² e ≥ 4% (heurística geométrica; o fatiamento real tem prioridade)",
        "orientacao_recomendada": (None if multi_grupo else (melhor["id"] if melhor else None)),
        "orientacao_recomendada_descricao": (None if multi_grupo else (melhor["descricao"] if melhor else None)),
        "orientacao_atual": orientacao_atual,
        "orientacoes_candidatas": candidatas,
        "orientacoes_avaliadas_total": orientacoes_total,
        "alternativa_util": (None if multi_grupo else (alternativa_util["id"] if alternativa_util else None)),
        "corte_sugerido": (corte if div_ok else None),
        "motivos": motivos,
        "acoes": (acoes if div_ok else [a for a in acoes if a.get("tipo") != "cortar"]),
        "recomendacao_codigos": motivos,
        "recomendacao_texto_pt": texto,
        "garantia": False,
        "aviso": "Sugestão baseada em geometria e, quando executada, em fatiamento real local com os perfis oficiais. "
                 "Não é garantia de impressão, de remoção de suportes nem de encaixe; valida no slicer e fisicamente.",
        "sugestao_tipo": _sugerir_tipo_suportes(med, path),
        "avisos": avisos_base,
        "divisao_disponivel": bool(div_ok),
        "divisao_motivo": (None if div_ok else str(div_motivo or "A divisão segura não se aplica a este ficheiro.")),
        **({"grupos": grupos_info, "multi_grupo": True} if multi_grupo else {}),
    }


def _sugerir_tipo_suportes(med: dict, caminho) -> dict:
    """Sugestão geométrica do tipo provável para o diagnóstico (informativa)."""
    try:
        from .tipos_peca import sugerir_tipo_provavel

        comp = None
        try:
            malha, _ = ler_malha(caminho)
            from .malha import validar_malha

            val = validar_malha(malha)
            comp = val.get("componentes") if val.get("valida") else None
        except ErroPreparacao:
            comp = None
        return sugerir_tipo_provavel(med, componentes=comp)
    except Exception:
        from .tipos_peca import explicacao_sugestao_tipo

        return {"disponivel": False, "tipo": None, "tipo_provavel": None,
                "confianca": "indeterminada", "motivo": explicacao_sugestao_tipo(None)["porque"],
                "explicacao": explicacao_sugestao_tipo(None), "metricas": {}}


# ---- fatiamento real: variantes de suporte e orientação -------------------

def variantes_suporte() -> list[dict]:
    return [{"id": v["id"], "rotulo": v["rotulo"], "overrides": dict(v["overrides"])} for v in _VARIANTES]


def _variante(pid: str) -> dict:
    for v in _VARIANTES:
        if v["id"] == pid:
            return v
    raise ErroPreparacao("variante-invalida", f"Variante de suporte desconhecida: {pid!r}.")


def _orientar_stl(malha: Malha, rot: dict, destino: Path) -> None:
    rotada = transformar(malha, rot["matriz"])
    (x0, y0, z0), _ = caixa(rotada)
    deslocada = Malha([(p[0] - x0, p[1] - y0, p[2] - z0) for p in rotada.vertices], list(rotada.triangulos))
    escrever_stl(deslocada, destino, "PrintPilot-orientacao")


def comparar_suportes(caminho: str, slots: list | None = None, bico: str = "0.4", objetivo: str = "funcional",
                       perfil_dir: str | None = None, impressora: str | None = None, marca=None,
                       orientacoes: list[str] | None = None, variantes: list[str] | None = None,
                       max_orientacoes: int = 2, angulo_suporte_graus: float = ANGULO_PADRAO,
                       timeout_s: int = 240) -> dict:
    """Compara orientações e variantes de suporte com fatiamento real."""
    from .preparar import propor, _sha_file
    from .comparacao import _segundos, _gramas
    from ponte_slicer import cli as slicer_cli

    path = Path(caminho)
    if not path.is_file():
        raise ErroPreparacao("ficheiro-inexistente", f"O ficheiro não existe: {path}")
    inicio = time.time()
    sha_antes = _sha_file(path)
    diag = diagnosticar_suportes(str(path), bico, objetivo, impressora, marca, angulo_suporte_graus)
    if not diag.get("volume_impressao", {}).get("disponivel"):
        return {"disponivel": False, "executado": False, "motivo": "O volume de impressão do perfil não está disponível.",
                "diagnostico": diag, "resultados": [], "garantia": False}
    # Se o diagnóstico já sabe que o modelo não cabe em nenhuma orientação
    # (e o 3MF tem um único grupo), a comparação seriam fatiamentos condenados
    # a falhar: avisar antes em vez de gastar 7 tentativas no slicer.
    if diag.get("multi_grupo"):
        return {
            "disponivel": False, "executado": False,
            "motivo": ("A comparação de suportes no slicer foi pensada para uma peça única; "
                       "este 3MF tem vários tabuleiros/objetos. Abre-o no slicer ou compara cada peça individualmente. "
                       "Nada foi fatiado nem alterado."),
            "codigo": "comparacao-multi-grupo",
            "diagnostico": diag, "resultados": [], "garantia": False,
        }
    if diag.get("cabe_em_alguma_orientacao") is False and not diag.get("multi_grupo"):
        return {
            "disponivel": False, "executado": False,
            "motivo": ("O modelo excede a mesa da impressora selecionada em todas as orientações testadas. "
                       "A comparação no slicer foi evitada para não gastar fatiamentos condenados a falhar; "
                       "divide o modelo (ou escolhe outra impressora/bico) e tenta outra vez."),
            "codigo": "comparacao-sem-encaixe",
            "diagnostico": diag, "resultados": [], "garantia": False,
        }
    try:
        plano = propor(str(path), slots or [], str(bico or "0.4"), str(objetivo or "funcional"), perfil_dir, impressora=impressora)
    except ErroPreparacao as e:
        return {"disponivel": False, "executado": False, "motivo": e.mensagem,
                "diagnostico": diag, "resultados": [], "garantia": False}
    if not plano.get("pode_aplicar"):
        blocos = plano.get("bloqueios") or []
        motivo = (blocos[0].get("mensagem") if blocos else "O plano tem bloqueios.") if blocos else "O plano tem bloqueios."
        return {"disponivel": False, "executado": False, "motivo": motivo, "bloqueios": blocos,
                "diagnostico": diag, "resultados": [], "garantia": False}
    interno = plano.get("_interno") or {}
    es_3mf = plano.get("tipo") == "3mf" or (not plano.get("tipo") and (
        "identidades" in interno or "config_final" in interno))
    identidades = interno.get("identidades") if isinstance(interno.get("identidades"), dict) else {}
    overrides_base = dict(interno.get("overrides") or {})
    if es_3mf:
        cfg_final = interno.get("config_final")
        cfg_base = interno.get("config_base_oficial")
        maquina, processo, filamentos = identidades.get("maquina"), identidades.get("processo"), identidades.get("filamentos")
        if isinstance(cfg_final, dict):
            if not maquina:
                maquina = cfg_final.get("printer_settings_id")
            if not processo:
                processo = cfg_final.get("print_settings_id")
            if not filamentos:
                filamentos = cfg_final.get("filament_settings_id")
        if isinstance(maquina, (list, tuple)):
            maquina = maquina[0] if len(maquina) == 1 else None
        if isinstance(processo, (list, tuple)):
            processo = processo[0] if len(processo) == 1 else None
        if isinstance(filamentos, str):
            filamentos = [filamentos]
        if (not isinstance(maquina, str) or not maquina.strip()
                or not isinstance(processo, str) or not processo.strip()
                or not isinstance(filamentos, (list, tuple)) or not filamentos
                or any(not isinstance(x, str) or not x.strip() for x in filamentos)):
            return {"disponivel": False, "executado": False,
                    "motivo": "O plano .3mf não contém identidades completas de máquina, processo e filamentos para fatiar a comparação em segurança.",
                    "diagnostico": diag, "resultados": [], "garantia": False}
        if not isinstance(cfg_final, dict) or not isinstance(cfg_base, dict):
            return {"disponivel": False, "executado": False,
                    "motivo": "O plano .3mf não contém a configuração final e a base oficial necessárias para reproduzir o fatiamento da comparação em segurança.",
                    "diagnostico": diag, "resultados": [], "garantia": False}
        filamentos = [str(x) for x in filamentos]
        # A comparação fatia geometria STL com os perfis oficiais; reproduz
        # as alterações de processo preservadas no plano .3mf sem transpor
        # chaves que os perfis oficiais não aceitam.
        chaves_processo = (interno.get("chaves") or {}).get("processo") or []
        overrides_base = {}
        for k in chaves_processo:
            if not isinstance(k, str) or k == "different_settings_to_system":
                continue
            if k.lower() == "post_process" or k.lower().endswith("_gcode"):
                continue
            if k in cfg_final and cfg_final.get(k) != cfg_base.get(k):
                overrides_base[k] = cfg_final[k]
        marca_id = identidades.get("marca_id") or (plano.get("opcoes") or {}).get("marca_id") or diag.get("marca_id")
    else:
        maquina, processo, filamentos = interno.get("maquina"), interno.get("processo"), interno.get("filamentos")
        marca_id = (plano.get("opcoes") or {}).get("marca_id") or diag.get("marca_id")
        if not maquina or not processo or not filamentos:
            return {"disponivel": False, "executado": False, "motivo": "Faltam os perfis oficiais para fatiar.",
                    "diagnostico": diag, "resultados": [], "garantia": False}
    store_exe = getattr(slicer_cli._novo_store(marca_id), "exe", None)
    if store_exe is None:
        return {"disponivel": False, "executado": False, "motivo": "O slicer da marca não está instalado.",
                "diagnostico": diag, "resultados": [], "garantia": False}
    # Orientações a avaliar.
    if orientacoes:
        rots = [_obter_rotacao(x) for x in orientacoes]
    else:
        candidatas = [a["id"] for a in diag.get("orientacoes_candidatas", []) if a.get("cabe") is True]
        if not candidatas:
            candidatas = [diag["orientacao_atual"]]
        rots = [_obter_rotacao(x) for x in candidatas[:max(1, int(max_orientacoes))]]
    # Variantes pedidas.
    ids_var = list(variantes) if variantes else [v["id"] for v in _VARIANTES]
    ids_var = [x for x in ids_var if any(v["id"] == x for v in _VARIANTES)]
    ids_var_ref = "tree_30"
    # Malha para escrever STL orientados (geometria; cores/pintura não entram na comparação).
    try:
        malha, _ = ler_malha(path)
        geometria_simples = True
    except ErroPreparacao:
        geometria_simples = False
        tris_3mf = triangulos_3mf(path)
        verts: list[tuple[float, float, float]] = []
        faces: list[tuple[int, int, int]] = []
        for tri in tris_3mf:
            i = len(verts)
            verts.extend(tri)
            faces.append((i, i + 1, i + 2))
        malha = normalizar(verts, faces)
    if volume_assinado(malha) < -1e-6:
        # Mesma política do diagnóstico: inverter as normais em memória para o
        # fatiamento de comparação (o original permanece intacto).
        malha = Malha(malha.vertices, [(a, c, b) for a, b, c in malha.triangulos], malha.atributos)
    tmp = Path(tempfile.mkdtemp(prefix="p3mf-suportes-"))
    resultados: list[dict] = []
    avisos: list[str] = []
    if not geometria_simples:
        avisos.append("O fatiamento de comparação usa só a geometria (STL derivado): pintura/cores do 3MF não fazem parte desta comparação de suportes.")
    try:
        # 1) Referência de orientação: variante tree_30 em cada orientação.
        ref_resultados: dict[str, dict] = {}
        for rot in rots:
            stl = tmp / f"orient_{rot['id']}.stl"
            _orientar_stl(malha, rot, stl)
            resultados.append(_fatiar_variante(stl, rot, _variante(ids_var_ref), overrides_base, maquina, processo,
                                               filamentos, marca_id, perfil_dir, timeout_s, tmp, avisos, diag, _segundos, _gramas))
            ref_resultados[rot["id"]] = resultados[-1]
        # Melhor orientação: entre as que fatiaram, a que precisa de menos suporte; senão a primeira.
        ok_ref = [r for r in resultados if r.get("ok")]
        if ok_ref:
            melhor_ref = min(ok_ref, key=lambda r: (r.get("suporte_g") if r.get("suporte_g") is not None else 1e9,
                                                     r.get("tempo_s") if r.get("tempo_s") is not None else 1e9,
                                                     r.get("material_g") if r.get("material_g") is not None else 1e9))
            melhor_rot = _obter_rotacao(melhor_ref["orientacao"])
        else:
            melhor_rot = rots[0]
        # 2) Restantes variantes na melhor orientação.
        rot_best = _obter_rotacao(melhor_rot["id"])
        stl_best = tmp / f"orient_{rot_best['id']}.stl"
        if not stl_best.exists():
            _orientar_stl(malha, rot_best, stl_best)
        for vid in ids_var:
            if vid == ids_var_ref:
                # Já foi fatida para esta orientação na fase 1 (se a orientação estava em rots).
                if any(r["orientacao"] == rot_best["id"] and r["variante"] == vid for r in resultados):
                    continue
            resultados.append(_fatiar_variante(stl_best, rot_best, _variante(vid), overrides_base, maquina, processo,
                                               filamentos, marca_id, perfil_dir, timeout_s, tmp, avisos, diag, _segundos, _gramas))
        ok = [r for r in resultados if r.get("ok")]
        # Recomendação de variante: se há saliência relevante, não recomenda "sem suportes".
        med_best = _medir_orientacao([(malha.vertices[a], malha.vertices[b], malha.vertices[c]) for a, b, c in malha.triangulos],
                                     rot_best, angulo_suporte_graus)
        pct_best = med_best.get("percentagem_saliencia", 0.0)
        permitidos = [r for r in ok if r["orientacao"] == rot_best["id"]]
        if pct_best >= 5.0 or (med_best.get("area_saliencia_mm2", 0.0) >= 100.0 and pct_best >= 2.0):
            sem_sup = [r for r in permitidos if r["variante"] == "sem_suportes"]
            permitidos = [r for r in permitidos if r["variante"] != "sem_suportes"]
            for r in sem_sup:
                r["nota"] = "Não recomendada como primeira escolha: há saliência geométrica relevante (pode precisar de suporte)."
        melhor_var = None
        if permitidos:
            melhor_var = min(permitidos, key=lambda r: (
                r.get("suporte_g") if r.get("suporte_g") is not None else 1e9,
                r.get("tempo_s") if r.get("tempo_s") is not None else 1e9,
                r.get("material_g") if r.get("material_g") is not None else 1e9,
            ))
        melhor_orient_final = melhor_var["orientacao"] if melhor_var else melhor_rot["id"]
        # Escolhe a referência da orientação final para a recomendação.
        if melhor_var:
            melhor_var["recomendada"] = True
        for r in resultados:
            r.setdefault("recomendada", False)
        return {
            "disponivel": True, "executado": True,
            "diagnostico": diag,
            "printer": maquina, "process": processo, "filaments": filamentos,
            "marca_id": marca_id, "marca": diag.get("volume_impressao", {}).get("marca"),
            "slicer": diag.get("volume_impressao", {}).get("slicer"),
            "resultados": resultados,
            "orientacoes_avaliadas": [r["id"] for r in rots],
            "melhor_orientacao": {"id": melhor_orient_final, "descricao": _obter_rotacao(melhor_orient_final)["descricao"]},
            "melhor_variante": {
                "id": melhor_var["variante"], "rotulo": melhor_var["rotulo"],
                "suporte_g": melhor_var.get("suporte_g"), "tempo_s": melhor_var.get("tempo_s"),
                "material_g": melhor_var.get("material_g"),
            } if melhor_var else None,
            "recomendacao": {
                "codigo": "fatiamento-real-comparado",
                "orientacao_id": melhor_orient_final,
                "variante_id": melhor_var["variante"] if melhor_var else None,
                "texto_pt": (f"Com fatiamento real: orientação «{_obter_rotacao(melhor_orient_final)['descricao']}» e variante "
                             f"«{melhor_var['rotulo']}» foram as melhores entre {len(ok)} fatiamentos concluídos "
                             f"(menos material de suporte, depois tempo).") if melhor_var else "Nenhuma combinação foi recomendada.",
                "garantia": False,
            },
            "total_fatiamentos": len(resultados), "falhas": sum(1 for r in resultados if not r.get("ok")),
            "tempo_total_s": round(time.time() - inicio, 1),
            "fonte": "fatiamento real pelo CLI do slicer da marca com perfis oficiais (só leitura); nunca imprime nem envia",
            "avisos": avisos + ["A comparação é uma sugestão: valida visualmente no slicer antes de imprimir; a remoção de suportes e a resistência dependem do material e da calibração."],
            "original_intacto": _sha_file(path) == sha_antes,
            "garantia": False,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _fatiar_variante(stl: Path, rot: dict, var: dict, overrides_base: dict, maquina: str, processo: str,
                      filamentos: list, marca_id: str, perfil_dir: str | None, timeout_s: int, tmp: Path,
                      avisos: list[str], diag: dict, segundos, gramas) -> dict:
    from ponte_slicer import cli as slicer_cli

    overrides = dict(overrides_base)
    overrides.update(var["overrides"])
    out_dir = tmp / "out" / f"{rot['id']}_{var['id']}"
    item = {
        "orientacao": rot["id"], "descricao_orientacao": rot["descricao"], "variante": var["id"],
        "rotulo": var["rotulo"], "ok": False, "recomendada": False,
        "overrides": {k: str(v) for k, v in var["overrides"].items()},
    }
    try:
        res = slicer_cli.gerar_projeto_oficial(
            maquina, processo, filamentos, overrides=overrides, modelo=stl, output_dir=out_dir,
            output_name=f"{rot['id']}_{var['id']}", timeout_s=timeout_s, perfil_dir=perfil_dir, marca=marca_id,
        )
    except ErroPreparacao as e:
        item["erro"] = e.mensagem[:800]
        item["erro_codigo"] = e.codigo
        item["crash"] = bool(getattr(e, "detalhes", {}).get("crash") or e.codigo == "slicer-crash")
        item["prevenido"] = e.codigo == "slicer-crash-prevenido"
        if item["crash"]:
            item["nota"] = ("O slicer fechou inesperadamente ao fatiar esta variante; "
                            "não é um problema do teu ficheiro original. Tenta no slicer ou noutra variante.")
        elif item["prevenido"]:
            item["nota"] = ("Fatiamento evitado por segurança: o 3MF tem vários tabuleiros/instâncias "
                            "de outra marca que podem fazer o slicer fechar.")
        else:
            item["nota"] = "Não foi possível fatiar esta variante. " + (e.mensagem[:160] or "Tenta outra vez.")
        return item
    plates = res.get("plates") or []
    plate = plates[0] if plates else {}
    tempo_s = segundos(plate.get("time_normal"))
    material_g = gramas(plate.get("filament_g"))
    support = plate.get("suporte") or {}
    _ok_item = bool(res.get("ok")) and bool(plates)
    item.update({
        "ok": _ok_item,
        "tempo_s": round(tempo_s, 1) if tempo_s is not None else None,
        "tempo_texto": plate.get("time_normal"),
        "material_g": round(material_g, 3) if material_g is not None else None,
        "camadas": plate.get("layers"),
        "suporte_mm": support.get("suporte_mm"),
        "suporte_g": support.get("suporte_g"),
        "suporte_pct": support.get("percentagem_extrusao_suporte"),
        "suporte_estimado": support or None,
        "printer": res.get("printer"), "process": res.get("process"), "filaments": res.get("filaments"),
        "elapsed_s": res.get("elapsed_s"),
        "warnings": res.get("warnings", []),
        "overrides_aplicados": res.get("overrides_aplicados"),
    })
    for w in res.get("warnings", []):
        if w and w not in avisos:
            avisos.append(w)
    if not item.get("ok") and not item.get("nota"):
        motivo = ""
        for w in (res.get("warnings") or []):
            if w:
                motivo = str(w)
                break
        item["nota"] = ("O slicer não devolveu um fatiamento válido para esta variante. "
                        + (motivo[:160] if motivo else "Tenta outra variante ou confirma no slicer."))
    return item
