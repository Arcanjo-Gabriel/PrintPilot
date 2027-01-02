"""Simplificação, reparação segura de malhas e reorganização por cor (v0.9.0 Fase 3).

Tudo em Python puro, determinístico e sem dependências externas (o runtime
empacotado só traz a biblioteca padrão). Nunca altera o ficheiro original:
qualquer operação escreve apenas numa cópia de trabalho nova.

Simplificação
-------------
Colapso de arestas com erro quadrático (QEM, estilo Garland-Heckbert): cada
vértice tem uma quadric 4x4 somada das faces vizinhas; o colapso mais barato é
escolhido por uma fila de prioridade com desempate determinístico (índices).
Só se aceita um colapso que não crie faces degeneradas, não inverta normais
além de 60° e não parta a topologia (condição de link). Os níveis são
"alta" (mantém mais detalhe), "equilibrada" e "leve" (ficheiro mais pequeno).
Depois valida-se a malha resultante e o volume: se o volume sair da janela
esperada ou a malha deixar de ser fechada/manifold, a operação é recusada e
nada é escrito.

Reparação
---------
 - remove faces degeneradas (área nula ou índices repetidos) e vértices soltos;
 - corrige orientação inconsistente entre vizinhos (BFS) e normais invertidas
   (volume assinado negativo → inverte todas as faces);
 - fecha furos simples (ciclos de fronteira com 3 a 64 arestas), triangulando
   o buraco com o ``earcut`` já incluído no projeto e orientando as faces novas
   como as vizinhas;
 - se a malha já estiver limpa, não há modificação: devolve ``limpa=True`` com
   aviso claro; se a reparação não resultar numa malha válida, recusa.

Reorganização de tabuleiros por cor
-----------------------------------
Lê o modelo principal (build itens e transformações), o
``Metadata/model_settings.config`` (objetos, ``extruder`` e placas) e o
``Metadata/project_settings.config`` (paleta ``filament_colour`` e área útil).
Agrupa os itens de build por cor (índice de extrusor), distribui-os em
tabuleiros de uma só cor (um ou mais por cor, se não couber num só), dentro
da mesa configurada e com espaçamento seguro entre peças. Reescreve só a
tradução X/Y dos itens de build e as placas; o resto do 3MF (geometria,
pintura, G-code, perfis) fica byte a byte igual. O original nunca é escrito.
"""

from __future__ import annotations

import heapq
import io
import json
import math
import os
import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from . import leitura
from .erros import ErroPreparacao
from .malha import Malha, normalizar, validar_malha, volume_assinado

NIVEIS_SIMPLIFICACAO = {
    "alta": {"rotulo": "Alta", "alvo": 0.60, "descricao": "Mantém mais detalhe; ficheiro maior."},
    "equilibrada": {"rotulo": "Equilibrada", "alvo": 0.35, "descricao": "Equilíbrio entre detalhe e tamanho."},
    "leve": {"rotulo": "Leve", "alvo": 0.15, "descricao": "Ficheiro mais pequeno; menos detalhe."},
}
_EPS_AREA = 1e-12
_MAX_TRIANGULOS_SIMPLIFICAR = 400_000
_MAX_TRIANGULOS_REPARAR = 400_000
_COS_NORMAL_MIN = 0.5  # 60 graus
SEPARACAO_SEGURA_MM = 8.0
MARGEM_MESA_MM = 10.0


# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------

def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(a):
    return math.sqrt(_dot(a, a))


def _normal_tri(p0, p1, p2):
    n = _cross(_sub(p1, p0), _sub(p2, p0))
    comp = _norm(n)
    return ((n[0] / comp, n[1] / comp, n[2] / comp) if comp > 1e-15 else (0.0, 0.0, 0.0), comp)


def _area_tri(p0, p1, p2) -> float:
    return 0.5 * _norm(_cross(_sub(p1, p0), _sub(p2, p0)))


def estado_malha(malha: Malha) -> dict:
    """Resumo leve de uma malha (para antes/depois)."""
    vol = volume_assinado(malha)
    return {"vertices": len(malha.vertices), "triangulos": len(malha.triangulos),
            "volume_mm3": round(abs(vol), 3), "volume_assinado_mm3": round(vol, 3)}


def _problemas(malha: Malha) -> dict:
    tris = malha.triangulos
    verts = malha.vertices
    degeneradas = 0
    usados = set()
    arestas: dict[tuple[int, int], int] = {}
    for tri in tris:
        if len(set(tri)) != 3 or min(tri) < 0 or max(tri) >= len(verts):
            degeneradas += 1
            continue
        usados.update(tri)
        if _area_tri(verts[tri[0]], verts[tri[1]], verts[tri[2]]) <= _EPS_AREA:
            degeneradas += 1
        a, b, c = tri
        for u, w in ((a, b), (b, c), (c, a)):
            key = (u, w) if u < w else (w, u)
            arestas[key] = arestas.get(key, 0) + 1
    vol = volume_assinado(malha)
    return {
        "degeneradas": degeneradas,
        "arestas_abertas": sum(1 for n in arestas.values() if n == 1),
        "arestas_nao_manifold": sum(1 for n in arestas.values() if n > 2),
        "vertices_soltos": len(verts) - len(usados),
        "orientacao_invertida": vol < -1e-6,
        "volume_mm3": round(abs(vol), 3),
    }


# ---------------------------------------------------------------------------
# simplificação (QEM)
# ---------------------------------------------------------------------------

def _quadric_face(p0, p1, p2, area):
    n, _ = _normal_tri(p0, p1, p2)
    a, b, c = n
    d = -(a * p0[0] + b * p0[1] + c * p0[2])
    w = max(area, 1e-12)
    return (a * a * w, a * b * w, a * c * w, a * d * w,
            b * b * w, b * c * w, b * d * w,
            c * c * w, c * d * w, d * d * w)


def _q_soma(q1, q2):
    return tuple(x + y for x, y in zip(q1, q2))


def _q_erro(q, p) -> float:
    x, y, z = p
    return (q[0] * x * x + 2 * q[1] * x * y + 2 * q[2] * x * z + 2 * q[3] * x
            + q[4] * y * y + 2 * q[5] * y * z + 2 * q[6] * y
            + q[7] * z * z + 2 * q[8] * z + q[9])


def _resolver_3x3(m, b1, b2, b3):
    a11, a12, a13, a21, a22, a23, a31, a32, a33 = m
    det = (a11 * (a22 * a33 - a23 * a32) - a12 * (a21 * a33 - a23 * a31) + a13 * (a21 * a32 - a22 * a31))
    if abs(det) < 1e-18:
        return None
    d1 = (b1 * (a22 * a33 - a23 * a32) - a12 * (b2 * a33 - a23 * b3) + a13 * (b2 * a32 - a22 * b3))
    d2 = (a11 * (b2 * a33 - a23 * b3) - b1 * (a21 * a33 - a23 * a31) + a13 * (a21 * b3 - b2 * a31))
    d3 = (a11 * (a22 * b3 - b2 * a32) - a12 * (a21 * b3 - b2 * a31) + b1 * (a21 * a32 - a22 * a31))
    return (d1 / det, d2 / det, d3 / det)


def _posicao_otima(q, p_u, p_v):
    m = _resolver_3x3((q[0], q[1], q[2], q[1], q[4], q[5], q[2], q[5], q[7]), -q[3], -q[6], -q[8])
    if m is None:
        return ((p_u[0] + p_v[0]) / 2.0, (p_u[1] + p_v[1]) / 2.0, (p_u[2] + p_v[2]) / 2.0)
    mx = max(abs(p_u[0] - p_v[0]), abs(p_u[1] - p_v[1]), abs(p_u[2] - p_v[2]), 1.0)
    if (abs(m[0] - p_u[0]) > 2 * mx or abs(m[1] - p_u[1]) > 2 * mx or abs(m[2] - p_u[2]) > 2 * mx):
        return ((p_u[0] + p_v[0]) / 2.0, (p_u[1] + p_v[1]) / 2.0, (p_u[2] + p_v[2]) / 2.0)
    return m


def _colapso_valido(verts, tris, faces_de, u, v, p_novo) -> bool:
    comuns = faces_de[u] & faces_de[v]
    if len(comuns) > 2:
        return False
    viz_u = set()
    for fi in faces_de[u]:
        viz_u.update(tris[fi])
    viz_v = set()
    for fi in faces_de[v]:
        viz_v.update(tris[fi])
    viz_u.discard(u); viz_u.discard(v)
    viz_v.discard(u); viz_v.discard(v)
    comuns_v = viz_u & viz_v
    vertices_comuns_faces = set()
    for fi in comuns:
        vertices_comuns_faces.update(tris[fi])
    vertices_comuns_faces.discard(u); vertices_comuns_faces.discard(v)
    if comuns_v != vertices_comuns_faces:
        return False
    for fi in faces_de[u] - comuns:
        a, b, c = tris[fi]
        n_ant, comp_ant = _normal_tri(verts[a], verts[b], verts[c])
        if comp_ant <= 1e-15:
            return False
        p_a = p_novo if a == u else verts[a]
        p_b = p_novo if b == u else verts[b]
        p_c = p_novo if c == u else verts[c]
        n_nov, comp_nov = _normal_tri(p_a, p_b, p_c)
        if comp_nov <= 1e-15:
            return False
        if _dot(n_ant, n_nov) < _COS_NORMAL_MIN:
            return False
    return True


def _simplificar_qem(malha: Malha, alvo: int) -> Malha:
    verts = [tuple(float(c) for c in v) for v in malha.vertices]
    tris = [tuple(t) for t in malha.triangulos]
    if alvo >= len(tris):
        return malha
    faces_de: dict[int, set[int]] = {i: set() for i in range(len(verts))}
    for fi, (a, b, c) in enumerate(tris):
        faces_de[a].add(fi); faces_de[b].add(fi); faces_de[c].add(fi)
    quad = [(0.0,) * 10 for _ in range(len(verts))]
    for fi, (a, b, c) in enumerate(tris):
        area = _area_tri(verts[a], verts[b], verts[c])
        q = _quadric_face(verts[a], verts[b], verts[c], area)
        quad[a] = _q_soma(quad[a], q); quad[b] = _q_soma(quad[b], q); quad[c] = _q_soma(quad[c], q)
    ativo = [True] * len(verts)
    versao = [0] * len(verts)
    heap: list = []

    def custo(u, v):
        q = _q_soma(quad[u], quad[v])
        p = _posicao_otima(q, verts[u], verts[v])
        return max(0.0, _q_erro(q, p)), p

    for a, b, c in tris:
        for u, v in ((a, b), (b, c), (c, a)):
            if u < v:
                cst, _p = custo(u, v)
                heapq.heappush(heap, (cst, u, v, versao[u], versao[v]))
    removidas: set[int] = set()
    while heap and (len(tris) - len(removidas)) > alvo:
        _cst, u, v, vu, vv = heapq.heappop(heap)
        if not ativo[u] or not ativo[v] or versao[u] != vu or versao[v] != vv:
            continue
        if not (faces_de[u] & faces_de[v]):
            continue
        q = _q_soma(quad[u], quad[v])
        _cst2, p_novo = custo(u, v)
        if not _colapso_valido(verts, tris, faces_de, u, v, p_novo):
            continue
        comuns = faces_de[u] & faces_de[v]
        for fi in comuns:
            removidas.add(fi)
            a, b, c = tris[fi]
            for x in (a, b, c):
                faces_de[x].discard(fi)
        for fi in list(faces_de[u]):
            if fi in removidas:
                continue
            a, b, c = tris[fi]
            tris[fi] = tuple(v if x == u else x for x in (a, b, c))
            faces_de[v].add(fi)
        ativo[u] = False
        versao[u] += 1
        versao[v] += 1
        quad[v] = q
        verts[v] = p_novo
        faces_de[u] = set()
        viz = set()
        for fi in faces_de[v]:
            viz.update(tris[fi])
        viz.discard(v)
        for w in sorted(viz):
            if not ativo[w]:
                continue
            a, b = (v, w) if v < w else (w, v)
            if not (faces_de[a] & faces_de[b]):
                continue
            cst2, _ = custo(a, b)
            heapq.heappush(heap, (cst2, a, b, versao[a], versao[b]))
    novas_tris = [tris[i] for i in range(len(tris)) if i not in removidas]
    mapa = {i: k for k, i in enumerate(i for i in range(len(verts)) if ativo[i])}
    novas_tris = [(mapa[a], mapa[b], mapa[c]) for a, b, c in novas_tris
                  if a in mapa and b in mapa and c in mapa and len({a, b, c}) == 3]
    novos_verts = [verts[i] for i in range(len(verts)) if ativo[i]]
    return normalizar(novos_verts, novas_tris)


def simplificar_malha(malha: Malha, nivel: str) -> tuple[Malha | None, dict]:
    """Simplifica por QEM mantendo topologia e volume.

    Devolve ``(nova_malha, relatorio)``. Se a malha não for fechada/manifold,
    ou o volume se afastar do esperado, devolve ``(None, relatorio)`` com
    ``motivo`` (nada é alterado).
    """
    nivel = str(nivel or "").strip().lower()
    if nivel not in NIVEIS_SIMPLIFICACAO:
        raise ErroPreparacao("simplificacao-invalida", "Nível de simplificação desconhecido. Usa Alta, Equilibrada ou Leve.")
    # Soldar vértices duplicados (comum em 3MF exportados) antes de validar.
    malha = normalizar(malha.vertices, malha.triangulos)
    n0 = len(malha.triangulos)
    rel = {"nivel": nivel, "rotulo": NIVEIS_SIMPLIFICACAO[nivel]["rotulo"],
           "triangulos_antes": n0, "triangulos_depois": n0, "vertices_antes": len(malha.vertices)}
    if n0 > _MAX_TRIANGULOS_SIMPLIFICAR:
        rel["motivo"] = f"A malha tem {n0} triângulos, acima do limite de simplificação de {_MAX_TRIANGULOS_SIMPLIFICAR}."
        return None, rel
    val = validar_malha(malha)
    if not val.get("valida"):
        rel["motivo"] = ("A malha não é fechada e manifold por arestas/vertices; a simplificação só é feita em malhas válidas. "
                         + " ".join(val.get("erros") or [])[:240])
        return None, rel
    alvo = max(12, int(round(n0 * NIVEIS_SIMPLIFICACAO[nivel]["alvo"])))
    if alvo >= n0:
        rel["motivo"] = "A malha já é demasiado pequena para simplificar neste nível."
        return None, rel
    vol_antes = abs(volume_assinado(malha))
    try:
        nova = _simplificar_qem(malha, alvo)
    except Exception:
        rel["motivo"] = "A simplificação falhou; a malha original fica intacta."
        return None, rel
    n1 = len(nova.triangulos)
    rel["triangulos_depois"] = n1
    rel["vertices_depois"] = len(nova.vertices)
    if n1 >= n0 * 0.98:
        rel["motivo"] = "Não foi possível reduzir triângulos com segurança neste nível (a malha já está próxima do mínimo)."
        return None, rel
    val2 = validar_malha(nova)
    if not val2.get("valida"):
        rel["motivo"] = ("A malha simplificada deixou de ser válida; a operação foi abortada e o original fica intacto. "
                         + " ".join(val2.get("erros") or [])[:240])
        return None, rel
    vol_depois = abs(volume_assinado(nova))
    rel["volume_antes_mm3"] = round(vol_antes, 3)
    rel["volume_depois_mm3"] = round(vol_depois, 3)
    if vol_antes > 1e-9:
        ratio = vol_depois / vol_antes
        rel["volume_ratio"] = round(ratio, 4)
        if ratio < 0.95 or ratio > 1.05:
            rel["motivo"] = (f"A simplificação degradou o volume de forma inesperada ({ratio:.3f}); a operação foi abortada "
                             "e a geometria original fica intacta.")
            return None, rel
    rel["ok"] = True
    rel["reducao_percent"] = round(100.0 * (1 - n1 / n0), 1) if n0 else 0.0
    return nova, rel


# ---------------------------------------------------------------------------
# reparação segura
# ---------------------------------------------------------------------------

def _arestas_dirigidas(tris):
    mapa: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    for fi, (a, b, c) in enumerate(tris):
        for u, w in ((a, b), (b, c), (c, a)):
            key = (u, w) if u < w else (w, u)
            mapa.setdefault(key, []).append((fi, u, w))
    return mapa


def _corrigir_orientacao(tris):
    if not tris:
        return tris, 0
    tris = [tuple(t) for t in tris]
    pares = _arestas_dirigidas(tris)
    viz: list[list[int]] = [[] for _ in tris]
    for key, lst in pares.items():
        if len(lst) != 2:
            continue
        (f1, u1, v1), (f2, u2, v2) = lst
        if u1 == v2 and v1 == u2:
            continue
        viz[f1].append(f2)
        viz[f2].append(f1)
    visto = [False] * len(tris)
    virar = [False] * len(tris)
    for s in range(len(tris)):
        if visto[s]:
            continue
        visto[s] = True
        fila = [s]
        while fila:
            f = fila.pop()
            for g in viz[f]:
                if not visto[g]:
                    visto[g] = True
                    virar[g] = not virar[f]
                    fila.append(g)
    corrigidas = 0
    for fi, v in enumerate(virar):
        if v:
            a, b, c = tris[fi]
            tris[fi] = (a, c, b)
            corrigidas += 1
    return tris, corrigidas


def _loops_fronteira(tris):
    mapa = _arestas_dirigidas(tris)
    depois: dict[int, list[int]] = {}
    for key, lst in mapa.items():
        if len(lst) == 1:
            _fi, u, v = lst[0]
            depois.setdefault(v, []).append(u)
    usados: set[tuple[int, int]] = set()
    loops = []
    for u in sorted(depois):
        for v0 in depois[u]:
            if (u, v0) in usados:
                continue
            loop = [u]
            a, b = u, v0
            ok = False
            while True:
                usados.add((a, b))
                if b == u:
                    ok = True
                    break
                if b in loop or b not in depois:
                    break
                loop.append(b)
                cand = [x for x in depois[b] if (b, x) not in usados]
                if not cand:
                    break
                a, b = b, cand[0]
            if ok and 3 <= len(loop) <= 64:
                loops.append(loop)
    return loops


def _normal_media(tris, verts, faces_idx):
    sx = sy = sz = 0.0
    for fi in faces_idx:
        a, b, c = tris[fi]
        n, comp = _normal_tri(verts[a], verts[b], verts[c])
        sx += n[0] * comp; sy += n[1] * comp; sz += n[2] * comp
    comp = math.sqrt(sx * sx + sy * sy + sz * sz)
    if comp < 1e-15:
        return (0.0, 0.0, 1.0)
    return (sx / comp, sy / comp, sz / comp)


def _soldar_vertices(malha: Malha) -> Malha:
    """Solda vértices por coordenada preservando faces (mesmo degeneradas)."""
    mapa: dict[tuple[float, float, float], int] = {}
    verts: list[tuple[float, float, float]] = []
    remap: list[int] = []
    for v in malha.vertices:
        k = (round(float(v[0]), 5), round(float(v[1]), 5), round(float(v[2]), 5))
        i = mapa.get(k)
        if i is None:
            i = len(verts)
            mapa[k] = i
            verts.append((float(v[0]), float(v[1]), float(v[2])))
        remap.append(i)
    tris = []
    for tri in malha.triangulos:
        a, b, c = tri
        if 0 <= a < len(remap) and 0 <= b < len(remap) and 0 <= c < len(remap):
            tris.append((remap[a], remap[b], remap[c]))
        else:
            tris.append(tuple(tri))
    return Malha(verts, tris)


def _problemas_de_peca(malha: Malha, *, devolver_malha: bool = False):
    """Problemas reais de uma peça, na mesma base topológica de ``reparar_malha``.

    O diagnóstico tem de julgar a malha tal como o reparador a vê: vértices
    duplicados por coordenada (comuns em exportações Bambu/Orca) são soldados
    antes de contar arestas abertas/não-manifold e furos. Sem isto, uma malha
    válida aparecia com dezenas de "furos" no diagnóstico e era considerada
    "já limpa" pela reparação, o que gerava um ``reparacao-falhou`` falso.

    Vértices soltos não são defeito de shell (o reparador ignora-os e a
    validação final também); continuam contados para informação, mas não
    tornam a peça defeituosa nem elegível por si só.
    """
    soldada = _soldar_vertices(malha)
    prob = _problemas(soldada)
    prob["vertices_soltos"] = int(prob.get("vertices_soltos") or 0)
    if devolver_malha:
        return prob, soldada
    return prob


def _tem_defeito_real(prob: dict) -> bool:
    """Defeito que a reparação local deve tentar resolver (sem vértices soltos)."""
    return bool(prob.get("degeneradas") or prob.get("arestas_abertas")
                or prob.get("arestas_nao_manifold") or prob.get("orientacao_invertida"))


def _partes_auxiliares_3mf(membros) -> dict[str, set[str]]:
    """Mapa objeto principal -> IDs de peças auxiliares (modificador, etc.).

    O Bambu Studio/Orca guarda os volumes modificadores/negativos/suporte em
    ``Metadata/model_settings.config`` com ``subtype`` diferente de
    ``normal_part``. O ``id`` do ``<part>`` coincide com o ``objectid`` do
    componente/sub-ficheiro que representa esse volume; o mapa é por objeto
    principal para não confundir IDs iguais de sub-ficheiros diferentes.
    Esses volumes não são peças impressas: não devem ser marcados como
    defeituosos nem enviados para a reparação local.
    """
    auxiliares: dict[str, set[str]] = {}
    normal = ("normal_part", "normalpart", "normal", "")
    for info, dados in membros or []:
        nome = str(getattr(info, "filename", "") or "")
        if nome.lower() != "metadata/model_settings.config":
            continue
        try:
            raiz = leitura.validar_xml(dados, nome)
        except Exception:
            continue
        for obj in raiz:
            if _local(obj.tag) != "object":
                continue
            oid = str(obj.get("id") or "")
            partes = [p for p in obj if _local(p.tag) == "part"]
            if not partes:
                continue
            for parte in partes:
                pid = str(parte.get("id") or "")
                subtipo = str(parte.get("subtype") or "normal_part").strip().lower()
                if subtipo in normal:
                    continue
                if pid:
                    auxiliares.setdefault(oid, set()).add(pid)
    return auxiliares


def _e_objeto_auxiliar(obj: dict) -> bool:
    """Verdadeiro para objetos de suporte/modificador/auxiliares (não peças)."""
    tipo = str(obj.get("tipo") or "model").strip().lower()
    return tipo not in ("", "model", "solid")


def _alcance_pecas_3mf(membros, partes_aux: dict[str, set[str]] | None = None) -> tuple[set[tuple[str, str]], bool, bool]:
    """Malhas diretas alcançadas por itens de build através de objetos normais.

    Devolve ``(chaves, houve_builds, completo)``. Percorre as componentes (incluindo
    ``p:path`` para sub-ficheiros) e para quando o objeto é auxiliar (tipo
    diferente de ``model``/``solid`` ou volume modificador/negativo/suporte
    declarado em ``model_settings.config``). Assim, um volume modificador num
    sub-ficheiro não é confundido com uma peça impressa válida/defeituosa.
    """
    objetos: dict[tuple[str, str], dict] = {}
    builds: list[tuple[str, str]] = []
    nomes = {info.filename for info, _d in membros}
    partes_aux = partes_aux if isinstance(partes_aux, dict) else {}
    completo = True
    for info, dados in membros:
        nome = str(info.filename or "")
        if not (nome.lower().endswith(".model") and not nome.startswith("_rels/")):
            continue
        try:
            raiz = leitura.validar_xml(dados, nome)
        except Exception:
            completo = False
            continue
        for obj in (e for e in raiz.iter() if _local(e.tag) == "object"):
            oid = str(obj.get("id") or "")
            rec = {"tipo": str(obj.get("type") or "model"), "mesh": False, "componentes": []}
            for filho in obj:
                ln = _local(filho.tag)
                if ln == "mesh":
                    rec["mesh"] = True
                elif ln == "components":
                    for comp in filho:
                        if _local(comp.tag) != "component":
                            continue
                        path = ""
                        for k, v in comp.attrib.items():
                            if _local(k).lower() == "path":
                                path = str(v or "").strip()
                        rec["componentes"].append((str(comp.get("objectid") or ""), path))
            objetos[(nome, oid)] = rec
        for b in (e for e in raiz.iter() if _local(e.tag) == "build"):
            for item in b:
                if _local(item.tag) == "item":
                    builds.append((nome, str(item.get("objectid") or "")))
    if not builds:
        return set(), False, completo
    visitados: set[tuple[str, str]] = set()
    alcancadas: set[tuple[str, str]] = set()
    pilha = list(builds)
    while pilha:
        chave = pilha.pop()
        if chave in visitados:
            continue
        visitados.add(chave)
        rec = objetos.get(chave)
        if rec is None:
            continue
        if str(rec.get("tipo") or "model").strip().lower() not in ("", "model", "solid"):
            continue
        aux_do_objeto = partes_aux.get(chave[1]) or set()
        if rec.get("mesh") and chave[1] not in aux_do_objeto:
            alcancadas.add(chave)
        for oid_f, path in rec.get("componentes") or []:
            if oid_f in aux_do_objeto:
                continue
            alvo = _resolver_membro(chave[0], path, nomes) if path else chave[0]
            if alvo is not None:
                pilha.append((alvo, oid_f))
    return alcancadas, True, completo


def reparar_malha(malha: Malha) -> tuple[Malha | None, dict]:
    """Repara faces degeneradas, orientação e furos simples; falha fechado."""
    malha = _soldar_vertices(malha)
    rel: dict = {"limpa": False, "triangulos_antes": len(malha.triangulos), "vertices_antes": len(malha.vertices)}
    if len(malha.triangulos) > _MAX_TRIANGULOS_REPARAR:
        rel["motivo"] = f"A malha tem {len(malha.triangulos)} triângulos, acima do limite de reparação de {_MAX_TRIANGULOS_REPARAR}."
        return None, rel
    problemas = _problemas(malha)
    rel["problemas_antes"] = problemas
    limpa = (problemas["degeneradas"] == 0 and problemas["arestas_abertas"] == 0
             and problemas["arestas_nao_manifold"] == 0 and problemas["vertices_soltos"] == 0
             and not problemas["orientacao_invertida"])
    if limpa and validar_malha(malha).get("valida"):
        rel["limpa"] = True
        rel["motivo"] = "A malha já está limpa: não há faces degeneradas, furos simples nem normais invertidas. Nada foi alterado."
        return None, rel
    verts = [tuple(float(c) for c in v) for v in malha.vertices]
    tris: list[tuple[int, int, int]] = []
    degeneradas = 0
    vistos: set[tuple[int, int, int]] = set()
    for tri in malha.triangulos:
        a, b, c = tri
        if len({a, b, c}) != 3 or max(a, b, c) >= len(verts) or min(a, b, c) < 0:
            degeneradas += 1
            continue
        if _area_tri(verts[a], verts[b], verts[c]) <= _EPS_AREA:
            degeneradas += 1
            continue
        chave = tuple(sorted((a, b, c)))
        if chave in vistos:
            degeneradas += 1
            continue
        vistos.add(chave)
        tris.append((a, b, c))
    rel["degeneradas_removidas"] = degeneradas
    if not tris:
        rel["motivo"] = "A malha não tem faces utilizáveis depois de remover as degeneradas."
        return None, rel
    volume_inicial = volume_assinado(Malha(verts, tris))
    tris, corrigidas = _corrigir_orientacao(tris)
    rel["orientacoes_corrigidas"] = corrigidas
    invertida = volume_inicial < -1e-6
    if invertida:
        tris = [(a, c, b) for a, b, c in tris]
    rel["normal_invertida_corrigida"] = bool(invertida)
    from .earcut import triangulate_loops
    furos = 0
    tris_novas = 0
    for _ciclo in range(64):
        loops = _loops_fronteira(tris)
        if not loops:
            break
        alterou = False
        mapa = _arestas_dirigidas(tris)
        for loop in loops:
            faces_adj = []
            for i in range(len(loop)):
                u, v = loop[i], loop[(i + 1) % len(loop)]
                key = (u, v) if u < v else (v, u)
                lst = mapa.get(key) or []
                if len(lst) == 1:
                    faces_adj.append(lst[0][0])
            if not faces_adj:
                continue
            n_media = _normal_media(tris, verts, faces_adj)
            ref = (1.0, 0.0, 0.0) if abs(n_media[0]) < 0.9 else (0.0, 1.0, 0.0)
            e1 = _cross(n_media, ref)
            comp = _norm(e1)
            if comp < 1e-12:
                continue
            e1 = (e1[0] / comp, e1[1] / comp, e1[2] / comp)
            e2 = _cross(n_media, e1)
            poly = [(_dot(verts[v], e1), _dot(verts[v], e2)) for v in loop]
            try:
                tri_idx = triangulate_loops(poly, ())
            except Exception:
                continue
            if not tri_idx:
                continue
            for a, b, c in tri_idx:
                if len({a, b, c}) != 3:
                    continue
                ia, ib, ic = loop[a], loop[b], loop[c]
                n_tri, comp_n = _normal_tri(verts[ia], verts[ib], verts[ic])
                if comp_n <= 1e-14:
                    continue
                if _dot(n_tri, n_media) < 0:
                    ib, ic = ic, ib
                tris.append((ia, ib, ic))
                tris_novas += 1
            furos += 1
            alterou = True
            break
        if not alterou:
            break
    rel["furos_preenchidos"] = furos
    rel["triangulos_adicionados"] = tris_novas
    nova = normalizar(verts, tris)
    val = validar_malha(nova)
    rel["triangulos_depois"] = len(nova.triangulos)
    rel["vertices_depois"] = len(nova.vertices)
    rel["volume_depois_mm3"] = round(abs(volume_assinado(nova)), 3)
    if not val.get("valida"):
        rel["motivo"] = ("A reparação não conseguiu deixar a malha válida; nada foi alterado. "
                         + " ".join(val.get("erros") or [])[:240])
        return None, rel
    if furos == 0 and degeneradas == 0 and corrigidas == 0 and not invertida:
        rel["limpa"] = True
        rel["motivo"] = "A malha já está limpa: nada foi alterado."
        return None, rel
    rel["ok"] = True
    return nova, rel


# ---------------------------------------------------------------------------
# 3MF simples (um objeto/malha direta)
# ---------------------------------------------------------------------------

def _local(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def malha_de_3mf_simples(membros, membro_modelo: str) -> Malha:
    dados = next((d for info, d in membros if info.filename == membro_modelo), None)
    if dados is None:
        raise ErroPreparacao("3mf-sem-modelo", "O 3MF não contém o modelo principal.")
    raiz = leitura.validar_xml(dados, membro_modelo)
    verts, tris = [], []
    for elem in raiz.iter():
        if _local(elem.tag) == "vertex":
            verts.append((float(elem.attrib["x"]), float(elem.attrib["y"]), float(elem.attrib["z"])))
        elif _local(elem.tag) == "triangle":
            tris.append((int(elem.attrib["v1"]), int(elem.attrib["v2"]), int(elem.attrib["v3"])))
    if not verts or not tris:
        raise ErroPreparacao("3mf-sem-malha", "O 3MF não tem malha com vértices e triângulos.")
    return Malha(verts, tris)


def reescrever_malha_3mf_simples(membros, membro_modelo: str, malha: Malha):
    """Substitui só a malha do modelo principal por ``malha`` (resto igual)."""
    indice = next((i for i, (info, _d) in enumerate(membros) if info.filename == membro_modelo), None)
    if indice is None:
        raise ErroPreparacao("3mf-sem-modelo", "O 3MF não contém o modelo principal.")
    info, dados = membros[indice]
    raiz = leitura.validar_xml(dados, membro_modelo)
    sec_verts = next((e for e in raiz.iter() if _local(e.tag) == "vertices"), None)
    sec_tris = next((e for e in raiz.iter() if _local(e.tag) == "triangles"), None)
    if sec_verts is None or sec_tris is None:
        raise ErroPreparacao("3mf-sem-malha", "O 3MF não tem as secções <vertices>/<triangles>.")
    ns = raiz.tag.split("}", 1)[0][1:] if "}" in raiz.tag else ""
    prefixo = ("{" + ns + "}") if ns else ""
    for filho in list(sec_verts):
        sec_verts.remove(filho)
    for filho in list(sec_tris):
        sec_tris.remove(filho)
    for x, y, z in malha.vertices:
        ET.SubElement(sec_verts, prefixo + "vertex", {"x": f"{x:.9g}", "y": f"{y:.9g}", "z": f"{z:.9g}"})
    for a, b, c in malha.triangulos:
        ET.SubElement(sec_tris, prefixo + "triangle", {"v1": str(a), "v2": str(b), "v3": str(c)})
    if ns:
        ET.register_namespace("", ns)
    xml = ET.tostring(raiz, encoding="utf-8", xml_declaration=True)
    novos = list(membros)
    novos[indice] = (info, xml)
    return novos


# ---------------------------------------------------------------------------
# diagnóstico e reparação seletiva por peça em 3MF compostos (v0.9.1 Fase 3)
# ---------------------------------------------------------------------------

_MAX_TRIANGULOS_DIAGNOSTICO_PECAS = 1_500_000
_MAX_PECAS_DIAGNOSTICO = 2000


def _fim_tag_xml(dados: bytes, inicio: int) -> int:
    """Fim do tag ``>`` que começa em ``inicio`` (respeita aspas de atributos)."""
    i = dados.find(b"<", max(0, int(inicio)))
    if i < 0:
        return -1
    j = i + 1
    aspas = 0
    n = len(dados)
    while j < n:
        c = dados[j]
        if aspas:
            if c == aspas:
                aspas = 0
        elif c == 34 or c == 39:
            aspas = c
        elif c == 62:
            return j
        j += 1
    return -1


def _tem_pintura_attrs(attrs: dict) -> bool:
    for k in attrs:
        kl = _local(k).lower()
        if "paint" in kl or "mmu_segmentation" in kl:
            return True
    return False


def _varrer_malhas_modelo(dados: bytes, membro: str, orcamento: dict | None = None):
    """Lê um membro ``.model`` com Expat e devolve os objetos-malha e os seus spans.

    Cada objeto devolvido tem ``id``, ``nome``, ``tipo``, ``attrs_obj``,
    ``mesh`` (bool), ``components`` (bool), ``vertices``, ``triangulos``,
    ``extras_tri``, ``pintura``, ``prefixo`` e os spans do elemento
    ``<vertices>``/``<triangles>`` (``span_vertices``/``span_triangles``) que o
    splicing usa para reescrever só o conteúdo dessa peça. O resto do XML do
    ficheiro não é interpretado nem reescrito.
    """
    from xml.parsers import expat
    from . import limites as _limites

    orcamento = orcamento if isinstance(orcamento, dict) else {}
    if "restante" not in orcamento:
        orcamento["restante"] = _MAX_TRIANGULOS_DIAGNOSTICO_PECAS
    objetos: list[dict] = []
    pilha: list[dict] = []
    atual: dict | None = None
    nos = [0]

    def _rejeitar(*_a):
        raise ErroPreparacao("xml-entidades", "O XML contém declarações DOCTYPE/ENTITY e foi recusado.")

    def _rejeitar_ext(*_a):
        raise ErroPreparacao("xml-entidades", "O XML tenta referenciar uma entidade externa e foi recusado.")

    p = expat.ParserCreate()
    p.StartDoctypeDeclHandler = _rejeitar
    p.EntityDeclHandler = _rejeitar
    p.UnparsedEntityDeclHandler = _rejeitar
    p.NotationDeclHandler = _rejeitar
    p.ExternalEntityRefHandler = _rejeitar_ext

    def _novo_objeto(attrs):
        return {
            "membro": membro, "id": str(attrs.get("id") or ""), "nome": str(attrs.get("name") or ""),
            "tipo": str(attrs.get("type") or "model"),
            "attrs_obj": {_local(k): str(v) for k, v in attrs.items()},
            "mesh": False, "components": False, "vertices": [], "triangulos": [],
            "extras_tri": set(), "pintura": False, "prefixo": "",
            "span_vertices": None, "span_triangles": None,
            "triangulos_total": 0, "limitado": False,
        }

    def start(nome, attrs):
        nonlocal atual
        nos[0] += 1
        if nos[0] > _limites.MAX_NOs_XML:
            raise ErroPreparacao("xml-demasiados-nos", f"O XML interno excede o limite de {_limites.MAX_NOs_XML} elementos.")
        ln = _local(nome)
        inicio = p.CurrentByteIndex
        fim_tag = _fim_tag_xml(dados, inicio)
        contexto = {"nome": nome, "ln": ln, "inicio": inicio, "fim_tag": fim_tag}
        pilha.append(contexto)
        if ln == "object":
            atual = _novo_objeto(attrs)
            atual["abertura_ln"] = ln
        if atual is None:
            return
        if _tem_pintura_attrs(attrs):
            atual["pintura"] = True
        if ln == "mesh":
            atual["mesh"] = True
            if not atual["prefixo"]:
                atual["prefixo"] = (nome.split(":", 1)[0] + ":") if ":" in nome else ""
        elif ln == "components":
            atual["components"] = True
        elif ln == "vertices" and len(pilha) >= 2 and pilha[-2]["ln"] == "mesh":
            atual["span_vertices"] = [inicio, -1, fim_tag]
        elif ln == "triangles" and len(pilha) >= 2 and pilha[-2]["ln"] == "mesh":
            atual["span_triangles"] = [inicio, -1, fim_tag]
        elif ln == "vertex" and any(c["ln"] == "vertices" for c in pilha[:-1]):
            try:
                atual["vertices"].append((float(attrs.get("x")), float(attrs.get("y")), float(attrs.get("z"))))
            except (TypeError, ValueError):
                atual["vertices"].append((math.nan, math.nan, math.nan))
        elif ln == "triangle" and any(c["ln"] == "triangles" for c in pilha[:-1]):
            atual["triangulos_total"] += 1
            extras = {_local(k) for k in attrs if _local(k) not in ("v1", "v2", "v3")}
            if extras:
                atual["extras_tri"].update(extras)
                for k in attrs:
                    kl = _local(k).lower()
                    if "paint" in kl or "mmu_segmentation" in kl:
                        atual["pintura"] = True
            if orcamento["restante"] > 0:
                try:
                    atual["triangulos"].append((int(attrs.get("v1")), int(attrs.get("v2")), int(attrs.get("v3"))))
                    orcamento["restante"] -= 1
                except (TypeError, ValueError):
                    atual["triangulos"].append((-1, -1, -1))
                    orcamento["restante"] -= 1
            else:
                atual["limitado"] = True

    def end(nome):
        nonlocal atual
        ln = _local(nome)
        if not pilha:
            return
        contexto = pilha.pop()
        if atual is not None:
            if ln == "vertices" and atual.get("span_vertices") is not None:
                atual["span_vertices"][1] = p.CurrentByteIndex
                atual["span_vertices"].append(_fim_tag_xml(dados, p.CurrentByteIndex) + 1)
            elif ln == "triangles" and atual.get("span_triangles") is not None:
                atual["span_triangles"][1] = p.CurrentByteIndex
                atual["span_triangles"].append(_fim_tag_xml(dados, p.CurrentByteIndex) + 1)
            elif ln == "object":
                # Só interessam os objetos com malha direta (os de componentes
                # são preservados byte a byte e não entram na reparação).
                if atual.get("mesh"):
                    objetos.append(atual)
                atual = None
        _ = contexto

    p.StartElementHandler = start
    p.EndElementHandler = end
    p.Parse(dados, True)
    return objetos


def _malha_das_pecas(peca: dict) -> Malha:
    """Malha da peça para julgar/reparar.

    Triângulos com índices inválidos ou repetidos são mantidos como
    degenerados (índices 0,0,0) para que o diagnóstico os conte e a reparação
    os remova, sem corromper o volume assinado.
    """
    verts = list(peca.get("vertices") or [])
    tris = []
    for tri in peca.get("triangulos") or []:
        try:
            a, b, c = int(tri[0]), int(tri[1]), int(tri[2])
        except (TypeError, ValueError, IndexError):
            if verts:
                tris.append((0, 0, 0))
            continue
        if min(a, b, c) < 0 or max(a, b, c) >= len(verts) or len({a, b, c}) != 3:
            if verts:
                tris.append((0, 0, 0))
            continue
        tris.append((a, b, c))
    return Malha(verts, tris)


def _descrever_problemas(prob: dict, furos: int) -> list[str]:
    partes: list[str] = []
    if prob.get("degeneradas"):
        partes.append(f"{prob['degeneradas']} face(s) degenerada(s)")
    if furos:
        partes.append(f"{furos} furo(s) simples")
    if prob.get("arestas_abertas") and not furos:
        partes.append(f"{prob['arestas_abertas']} aresta(s) aberta(s)")
    if prob.get("arestas_nao_manifold"):
        partes.append(f"{prob['arestas_nao_manifold']} aresta(s) não-manifold")
    if prob.get("orientacao_invertida"):
        partes.append("normais invertidas")
    if prob.get("vertices_soltos"):
        partes.append(f"{prob['vertices_soltos']} vértice(s) solto(s)")
    return partes


def _detalhes_retoma_reparacao(pecas: list[dict] | None, *,
                               operacao: str = "reparar_pecas") -> dict:
    """Contexto para a interface oferecer «continuar sem reparar».

    O motor continua a falhar fechado (a malha original nunca é alterada):
    estes detalhes só identificam as peças em causa para a interface poder
    pedir de novo o mesmo 3MF sem as reparar, com a malha original intacta e
    pronto para o slicer tentar a reparação. Nunca substituem a validação.
    """
    limpas: list[dict] = []
    for p in pecas or []:
        if not isinstance(p, dict):
            continue
        limpas.append({
            "id": str(p.get("id") or ""),
            "membro": str(p.get("membro") or ""),
            "objeto": str(p.get("objeto") or ""),
            "nome": str(p.get("nome") or ""),
            "motivo": str(p.get("motivo") or p.get("nao_elegivel_motivo") or "")[:400],
        })
    # «Continuar sem reparar» só faz sentido se houver peças identificadas
    # (seletiva) ou se a operação recusada for a reparação simples.
    pode_retomar = bool(limpas) or operacao == "reparar"
    return {"reparacao_local_falhou": True,
            **({"continuar_sem_reparar": True} if pode_retomar else {}),
            "operacao": operacao, "pecas": limpas}


def _erro_reparacao_local(codigo: str, mensagem: str, peca: dict | None = None, *,
                          operacao: str = "reparar_pecas", motivo: str | None = None) -> ErroPreparacao:
    """Erro fail-closed com contexto para a interface oferecer retoma segura.

    A malha original nunca é alterada: o erro só acrescenta a identificação das
    peças em causa para que a interface possa pedir de novo o mesmo 3MF sem as
    reparar. Sem peça (reparação simples) o contexto fica sem lista.
    """
    if peca is not None and motivo:
        peca = {**peca, "motivo": motivo}
    detalhes = _detalhes_retoma_reparacao([peca] if peca else [], operacao=operacao)
    return ErroPreparacao(codigo, mensagem, detalhes)


def diagnosticar_pecas_3mf(membros) -> dict:
    """Diagnóstico das malhas individuais de um 3MF, sem alterar nada.

    Devolve ``{"pecas": [...], "total_triangulos": n, "motivo": ...}``. Cada
    peça indica o membro/objeto, nome, contagem de triângulos, problemas reais
    (faces degeneradas, furos simples, arestas abertas/não-manifold, normais
    invertidas) e se é ``elegivel`` para reparação seletiva. Peças com pintura
    ou atributos de cor/material por triângulo nunca são elegíveis (para não
    perder esses dados). Peças com arestas não manifold (partilhadas por mais
    de dois triângulos) também não são elegíveis: o reparador local leve não
    as resolve de forma determinística e ficam para o slicer ou para o CAD.

    O diagnóstico julga cada malha na mesma base topológica do reparador
    (vértices duplicados por coordenada são soldados; vértices soltos são
    apenas informação, não defeito) e exclui objetos/volumes auxiliares
    (modificadores, negativos, suporte) e objetos que não são impressos.
    """
    pecas: list[dict] = []
    total_tris = 0
    partes_aux = _partes_auxiliares_3mf(membros)
    alcancadas, houve_builds, alcance_completo = _alcance_pecas_3mf(membros, partes_aux)
    auxiliares_ignorados = 0
    orcamento = {"restante": _MAX_TRIANGULOS_DIAGNOSTICO_PECAS}
    motivo = None
    for info, dados in membros:
        nome = info.filename
        if not (nome.lower().endswith(".model") and not nome.startswith("_rels/")):
            continue
        try:
            objetos = _varrer_malhas_modelo(dados, nome, orcamento)
        except ErroPreparacao as e:
            motivo = f"Não foi possível analisar {nome}: {e.mensagem}"
            continue
        for obj in objetos:
            # Objetos/volumes auxiliares (modificadores, negativos, suporte)
            # não são peças impressas: não entram no diagnóstico de defeitos
            # nem na reparação seletiva.
            if _e_objeto_auxiliar(obj):
                auxiliares_ignorados += 1
                continue
            # Só peças alcançadas por itens de build. Um objeto solto que não
            # é impresso (p. ex. volume de suporte/modificador) não deve ser
            # marcado como defeituoso nem entrar na reparação seletiva.
            if (houve_builds and alcance_completo
                    and (nome, str(obj.get("id") or "")) not in alcancadas):
                auxiliares_ignorados += 1
                continue
            total_tris += int(obj.get("triangulos_total") or 0)
            if len(pecas) >= _MAX_PECAS_DIAGNOSTICO:
                motivo = f"Mais de {_MAX_PECAS_DIAGNOSTICO} peças: o diagnóstico ficou limitado às primeiras."
                continue
            id_peca = f"{nome}#{obj.get('id')}"
            pintura = bool(obj.get("pintura"))
            extras = sorted(obj.get("extras_tri") or [])
            limitado = bool(obj.get("limitado"))
            tris = obj.get("triangulos") or []
            malha = _malha_das_pecas(obj)
            if limitado:
                prob = {"degeneradas": 0, "arestas_abertas": 0, "arestas_nao_manifold": 0,
                        "vertices_soltos": 0, "orientacao_invertida": False, "volume_mm3": 0.0}
                furos = 0
                tem_problemas = False
                limitacao = f"acima do limite de diagnóstico de {_MAX_TRIANGULOS_DIAGNOSTICO_PECAS} triângulos no total"
            elif len(malha.triangulos) > _MAX_TRIANGULOS_REPARAR:
                prob = _problemas_de_peca(malha)
                furos = 0
                tem_problemas = _tem_defeito_real(prob)
                limitacao = f"tem {len(malha.triangulos)} triângulos, acima do limite de reparação de {_MAX_TRIANGULOS_REPARAR}"
            else:
                prob, soldada = _problemas_de_peca(malha, devolver_malha=True)
                try:
                    # Furos medidos na malha soldada, tal como o reparador a vê.
                    furos = len(_loops_fronteira(soldada.triangulos)) if soldada.triangulos else 0
                except Exception:
                    furos = 0
                tem_problemas = _tem_defeito_real(prob)
                limitacao = ""
            nao_manifold = int(prob.get("arestas_nao_manifold") or 0)
            # Arestas partilhadas por mais de dois triângulos não têm uma
            # resolução determinística no reparador local leve. A peça fica
            # visível no diagnóstico, mas não é elegível: pode ser levada ao
            # slicer (que tenta reparar) ou corrigida em CAD.
            elegivel = not pintura and not extras and not limitado \
                and len(malha.triangulos) <= _MAX_TRIANGULOS_REPARAR and bool(malha.triangulos) \
                and nao_manifold == 0
            nao_elegivel_motivo = None
            if nao_manifold:
                nao_elegivel_motivo = (
                    f"tem {nao_manifold} aresta(s) não manifold (partilhada(s) por mais de dois triângulos), "
                    "que a reparação local não consegue resolver de forma determinística; "
                    "pode ser levada ao slicer para este tentar reparar ou corrigida em CAD. A malha não é alterada")
            elif pintura:
                nao_elegivel_motivo = "tem pintura/cor por triângulo; a malha não é alterada para não perder a pintura"
            elif extras:
                nao_elegivel_motivo = f"tem atributos por triângulo ({', '.join(extras)}); a malha não é alterada"
            elif limitacao:
                nao_elegivel_motivo = limitacao
            elif not malha.triangulos:
                nao_elegivel_motivo = "não tem triângulos utilizáveis"
            pecas.append({
                "id": id_peca, "membro": nome, "objeto": str(obj.get("id") or ""),
                "nome": str(obj.get("nome") or ""), "tipo": str(obj.get("tipo") or "model"),
                "triangulos": int(len(malha.triangulos)), "triangulos_total": int(obj.get("triangulos_total") or 0),
                "vertices": len(malha.vertices),
                "tem_pintura": pintura, "atributos_por_triangulo": extras,
                "problemas": {
                    "degeneradas": int(prob.get("degeneradas") or 0),
                    "arestas_abertas": int(prob.get("arestas_abertas") or 0),
                    "furos_simples": int(furos),
                    "arestas_nao_manifold": int(prob.get("arestas_nao_manifold") or 0),
                    "vertices_soltos": int(prob.get("vertices_soltos") or 0),
                    "orientacao_invertida": bool(prob.get("orientacao_invertida")),
                },
                "problemas_texto": _descrever_problemas(prob, furos),
                "tem_problemas": tem_problemas,
                "elegivel": bool(elegivel),
                "nao_elegivel_motivo": nao_elegivel_motivo,
                "volume_mm3": round(float(prob.get("volume_mm3") or 0.0), 3),
            })
    return {"pecas": pecas, "total_triangulos": int(total_tris), "motivo": motivo,
            "auxiliares_ignorados": int(auxiliares_ignorados)}


def _elemento_vertices_xml(prefixo: str, malha: Malha) -> str:
    corpo = []
    for x, y, z in malha.vertices:
        corpo.append(f'<{prefixo}vertex x="{float(x):.9g}" y="{float(y):.9g}" z="{float(z):.9g}"/>')
    if not corpo:
        return f"<{prefixo}vertices/>"
    return f"<{prefixo}vertices>" + "".join(corpo) + f"</{prefixo}vertices>"


def _elemento_triangulos_xml(prefixo: str, malha: Malha) -> str:
    corpo = [f'<{prefixo}triangle v1="{int(a)}" v2="{int(b)}" v3="{int(c)}"/>' for a, b, c in malha.triangulos]
    if not corpo:
        return f"<{prefixo}triangles/>"
    return f"<{prefixo}triangles>" + "".join(corpo) + f"</{prefixo}triangles>"


def _bbox_malha(malha: Malha):
    return (min(p[0] for p in malha.vertices), min(p[1] for p in malha.vertices), min(p[2] for p in malha.vertices),
            max(p[0] for p in malha.vertices), max(p[1] for p in malha.vertices), max(p[2] for p in malha.vertices))


def aplicar_reparacao_pecas_3mf(membros, ids) -> tuple[list, dict]:
    """Repara só as peças indicadas num 3MF, deixando tudo o resto intacto.

    Reescreve apenas os elementos ``<vertices>``/``<triangles>`` das peças
    escolhidas (splicing por offsets do XML original); as restantes peças,
    pintura, atributos, transformações, placas e metadados ficam byte a byte
    iguais. Falha fechado: se nenhuma peça escolhida tiver defeito real, se
    alguma não for elegível (pintura/atributos) ou se a reparação degradar o
    volume/topologia, levanta ``ErroPreparacao`` e não devolve membros novos.
    """
    ids = ids if isinstance(ids, (list, tuple)) else []
    pedidos: list[str] = []
    for x in ids:
        if not isinstance(x, str) or not x.strip():
            raise ErroPreparacao("reparacao-pecas-invalida", "A lista de peças a reparar tem de conter identificadores válidos. Nada foi alterado.")
        if x not in pedidos:
            pedidos.append(x)
    if not pedidos:
        raise ErroPreparacao("reparacao-pecas-invalida", "Indica pelo menos uma peça para reparar. Nada foi alterado.")
    diag = diagnosticar_pecas_3mf(membros)
    por_id = {p["id"]: p for p in diag["pecas"]}
    total_antes = int(diag["total_triangulos"])
    total_depois = total_antes
    resultados: list[dict] = []
    substituicoes: dict[str, list[tuple[int, int, bytes]]] = {}
    vistos_membros = {info.filename: dados for info, dados in membros}
    for id_peca in pedidos:
        p = por_id.get(id_peca)
        if p is None:
            raise ErroPreparacao("reparacao-pecas-desconhecida",
                                 f"A peça {id_peca!r} não existe neste 3MF. Nada foi alterado.")
        if not p.get("elegivel"):
            raise _erro_reparacao_local(
                "reparacao-pecas-nao-elegivel",
                f"A peça {p.get('nome') or p.get('objeto')} não pode ser reparada com segurança: "
                + str(p.get("nao_elegivel_motivo") or "não é elegível") + ". Nada foi alterado.",
                p, motivo=str(p.get("nao_elegivel_motivo") or "não é elegível"))
        if not p.get("tem_problemas"):
            raise ErroPreparacao("reparacao-pecas-sem-defeito",
                                 f"A peça {p.get('nome') or p.get('objeto')} não tem defeitos de malha a reparar. Nada foi alterado.")
        dados = vistos_membros.get(p["membro"])
        if dados is None:
            raise ErroPreparacao("reparacao-pecas-desconhecida", "O membro da peça já não está no 3MF. Nada foi alterado.")
        objetos = _varrer_malhas_modelo(dados, p["membro"])
        obj = next((o for o in objetos if str(o.get("id")) == str(p["objeto"])), None)
        if obj is None or not obj.get("span_vertices") or not obj.get("span_triangles"):
            raise ErroPreparacao("reparacao-pecas-malha-em-falta",
                                 f"Não encontrei a malha da peça {p.get('nome') or p.get('objeto')} para reescrever. Nada foi alterado.")
        malha = _malha_das_pecas(obj)
        nova, r_rep = reparar_malha(malha)
        if nova is None:
            motivo_rep = str(r_rep.get("motivo") or "A reparação local não conseguiu deixar a malha válida.")
            raise _erro_reparacao_local(
                "reparacao-falhou",
                motivo_rep or f"A reparação da peça {p.get('nome') or p.get('objeto')} falhou. Nada foi alterado.",
                p, motivo=motivo_rep)
        # Volume/topologia: a malha reparada tem de ser válida; a caixa não
        # pode mudar; numa malha originalmente fechada o volume tem de ficar
        # dentro da janela de 5% (uma malha aberta com furo tem volume
        # enganador e o critério é a validação final de fecho/manifold).
        val = validar_malha(nova)
        if not val.get("valida"):
            raise _erro_reparacao_local(
                "reparacao-pecas-degradou",
                f"A reparação da peça {p.get('nome') or p.get('objeto')} não deixou a malha válida. Nada foi alterado.",
                p, motivo="A reparação local não deixou a malha válida.")
        try:
            bb_a = _bbox_malha(malha)
            bb_d = _bbox_malha(nova)
            diag_bb = max(1e-9, max(bb_a[3] - bb_a[0], bb_a[4] - bb_a[1], bb_a[5] - bb_a[2], 1.0))
            if any(abs(bb_a[i] - bb_d[i]) > 1e-6 * diag_bb for i in range(6)):
                raise _erro_reparacao_local(
                    "reparacao-pecas-degradou",
                    f"A reparação da peça {p.get('nome') or p.get('objeto')} alterou a caixa envolvente. Nada foi alterado.",
                    p, motivo="A reparação local alterou a caixa envolvente da peça.")
        except ErroPreparacao:
            raise
        except Exception:
            raise _erro_reparacao_local(
                "reparacao-pecas-degradou",
                f"Não foi possível confirmar a caixa envolvente da peça {p.get('nome') or p.get('objeto')}. Nada foi alterado.",
                p, motivo="Não foi possível confirmar a caixa envolvente da peça reparada.")
        prob_antes = _problemas(malha)
        vol_antes = abs(volume_assinado(malha))
        vol_depois = abs(volume_assinado(nova))
        fechada = int(prob_antes.get("arestas_abertas") or 0) == 0 and int(prob_antes.get("arestas_nao_manifold") or 0) == 0
        ratio = None
        if fechada and vol_antes > 1e-6:
            ratio = vol_depois / vol_antes
            if ratio < 0.95 or ratio > 1.05:
                raise _erro_reparacao_local(
                    "reparacao-pecas-degradou",
                    f"A reparação da peça {p.get('nome') or p.get('objeto')} degradou o volume "
                    f"(ratio {ratio:.3f}). Nada foi alterado.",
                    p, motivo=f"A reparação local degradou o volume (ratio {ratio:.3f}).")
        n_antes = len(malha.triangulos)
        n_depois = len(nova.triangulos)
        total_depois += (n_depois - int(p.get("triangulos_total") or n_antes))
        prefixo = obj.get("prefixo") or ""
        novo_v = _elemento_vertices_xml(prefixo, nova)
        novo_t = _elemento_triangulos_xml(prefixo, nova)
        sv = obj["span_vertices"]
        st = obj["span_triangles"]
        substituicoes.setdefault(p["membro"], []).extend([
            (int(sv[0]), int(sv[3]), novo_v.encode("utf-8")),
            (int(st[0]), int(st[3]), novo_t.encode("utf-8")),
        ])
        resultados.append({
            "id": id_peca, "membro": p["membro"], "objeto": p["objeto"], "nome": p.get("nome") or "",
            "triangulos_antes": n_antes, "triangulos_depois": n_depois,
            "vertices_antes": len(malha.vertices), "vertices_depois": len(nova.vertices),
            "volume_antes_mm3": round(vol_antes, 3), "volume_depois_mm3": round(vol_depois, 3),
            "volume_ratio": round(ratio, 4) if ratio is not None else None,
            "reparacao": r_rep,
        })
    novos = list(membros)
    for i, (info, dados) in enumerate(novos):
        subs = substituicoes.get(info.filename)
        if not subs:
            continue
        # Substituir de trás para a frente para os offsets não deslizarem.
        ordenadas = sorted(subs, key=lambda s: s[0], reverse=True)
        ultimo = len(dados) + 1
        for ini, fim, nova in ordenadas:
            if ini < 0 or fim > len(dados) or ini > fim or fim > ultimo:
                raise _erro_reparacao_local(
                    "reparacao-pecas-degradou",
                    "Não foi possível reescrever a malha da peça com segurança. Nada foi alterado.",
                    resultados[-1] if resultados else None,
                    motivo="Não foi possível reescrever a malha reparada com segurança.")
            ultimo = ini
            dados = dados[:ini] + nova + dados[fim:]
        try:
            leitura.validar_xml(dados, info.filename)
        except ErroPreparacao as e:
            raise _erro_reparacao_local(
                "reparacao-pecas-degradou",
                f"O XML da peça reparada ficou inválido ({e.mensagem}). Nada foi alterado.",
                resultados[-1] if resultados else None,
                motivo="O XML da peça reparada ficou inválido.")
        novos[i] = (info, dados)
    rel = {
        "tipo": "reparacao_pecas", "alterada": True,
        "pecas_reparadas": resultados,
        "pecas_nao_alteradas": max(0, len(diag["pecas"]) - len(resultados)),
        "antes": {"triangulos": total_antes}, "depois": {"triangulos": total_depois},
        "total_triangulos_3mf_antes": total_antes, "total_triangulos_3mf_depois": total_depois,
        "original_nao_alterado": True,
        "membros_alterados": sorted(substituicoes),
        "nota": "Só as peças escolhidas foram reparadas na cópia nova; as restantes peças, pintura, transformações e metadados ficam byte a byte iguais.",
    }
    return novos, rel


# ---------------------------------------------------------------------------
# reorganização de tabuleiros por cor
# ---------------------------------------------------------------------------

def _mat_3mf(texto: str | None) -> tuple[float, ...]:
    if not texto:
        return (1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0)
    v = [float(x) for x in str(texto).replace(",", " ").split()]
    if len(v) != 12:
        raise ValueError("matriz 3MF inválida")
    return (v[0], v[1], v[2], 0.0, v[3], v[4], v[5], 0.0, v[6], v[7], v[8], 0.0, v[9], v[10], v[11], 1.0)


def _mat_mul(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, ...]:
    return tuple(sum(a[i * 4 + k] * b[k * 4 + j] for k in range(4)) for i in range(4) for j in range(4))


def _ponto_mat(p, m):
    x, y, z = p
    return (x * m[0] + y * m[4] + z * m[8] + m[12],
            x * m[1] + y * m[5] + z * m[9] + m[13],
            x * m[2] + y * m[6] + z * m[10] + m[14])


def _translation(m):
    return (m[12], m[13], m[14])


def _com_translation(m, x, y, z):
    n = list(m)
    n[12], n[13], n[14] = x, y, z
    return tuple(n)


def _ler_modelos(z: zipfile.ZipFile, membros_info: dict[str, zipfile.ZipInfo]):
    """Lê todos os .model: objetos (malhas/components) e build itens."""
    objetos: dict[tuple[str, str], dict] = {}
    builds: dict[str, list[tuple[str, tuple]]] = {}
    modelos = [n for n in sorted(membros_info) if n.lower().endswith(".model") and not n.startswith("_rels/")]
    for membro in modelos:
        try:
            raiz = leitura.ler_xml_membro(z, membros_info[membro])
        except ErroPreparacao:
            continue
        for obj in (e for e in raiz.iter() if _local(e.tag) == "object"):
            oid = str(obj.get("id") or "")
            rec = {"vertices": [], "componentes": [], "pintado": False,
                   "nome": str(obj.get("name") or "")}
            for filho in obj:
                ln = _local(filho.tag)
                if ln == "mesh":
                    for parte in filho:
                        pl = _local(parte.tag)
                        if pl == "vertices":
                            for v in parte:
                                if _local(v.tag) == "vertex":
                                    try:
                                        rec["vertices"].append((float(v.get("x")), float(v.get("y")), float(v.get("z"))))
                                    except (TypeError, ValueError):
                                        pass
                        elif pl == "triangles":
                            for t in parte:
                                if _local(t.tag) != "triangle":
                                    continue
                                for ak in t.attrib:
                                    akl = _local(ak).lower()
                                    # Só a pintura de cor (paint_color/mmu) é
                                    # multicor; paint_supports, paint_seam, etc.
                                    # pintam suportes/costuras e não usam torre.
                                    if akl.startswith("paint_color") or "mmu" in akl:
                                        rec["pintado"] = True
                                try:
                                    rec.setdefault("triangulos", []).append((int(t.get("v1")), int(t.get("v2")), int(t.get("v3"))))
                                except (TypeError, ValueError):
                                    pass
                elif ln == "components":
                    for comp in filho:
                        if _local(comp.tag) != "component":
                            continue
                        path = ""
                        for k, v in comp.attrib.items():
                            if _local(k).lower() == "path":
                                path = (v or "").strip()
                        try:
                            mt = _mat_3mf(comp.get("transform"))
                        except ValueError:
                            mt = _mat_3mf(None)
                        rec["componentes"].append((str(comp.get("objectid") or ""), path, mt))
            objetos[(membro, oid)] = rec
        for b in (e for e in raiz.iter() if _local(e.tag) == "build"):
            itens = builds.setdefault(membro, [])
            for item in b:
                if _local(item.tag) != "item":
                    continue
                try:
                    mt = _mat_3mf(item.get("transform"))
                except ValueError:
                    mt = _mat_3mf(None)
                itens.append((str(item.get("objectid") or ""), mt))
    return objetos, builds


def _resolver_membro(atual: str, alvo: str, nomes: set[str]) -> str | None:
    if not alvo:
        return atual
    p = alvo.lstrip("/")
    if p in nomes:
        return p
    for cand in ("3D/" + p, "3D/Objects/" + p, "3D/Objects/" + Path(p).name):
        if cand in nomes:
            return cand
    # relativo à pasta do modelo atual
    base = atual.rsplit("/", 1)[0] if "/" in atual else ""
    rel = (base + "/" + p) if base else p
    if rel in nomes:
        return rel
    return None


def _bbox_objeto(objetos, nomes, membro: str, oid: str, matriz: tuple, pilha: tuple = ()) -> tuple | None:
    """Caixa envolvente (min, max) do objeto na transformação dada.

    Usa a matriz do item (``<item>``) e as transformações dos componentes
    (``<component>``), que é o que o Anycubic Slicer Next aplica. As matrizes
    de ``<part>`` em ``model_settings.config`` são metadados de origem do
    objeto e não deslocam a peça no fatiador (confirmado por fatiamento real).
    """
    chave = (membro, oid)
    rec = objetos.get(chave)
    if rec is None or chave in pilha or len(pilha) > 40:
        return None
    caixa = None
    if rec.get("vertices"):
        lo = [min(v[i] for v in rec["vertices"]) for i in range(3)]
        hi = [max(v[i] for v in rec["vertices"]) for i in range(3)]
        cantos = [(lo[0] if (m & 1) else hi[0], lo[1] if (m & 2) else hi[1], lo[2] if (m & 4) else hi[2]) for m in range(8)]
        pts = [_ponto_mat(c, matriz) for c in cantos]
        caixa = ([min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)])
    for oid_f, path, mt in rec.get("componentes") or []:
        alvo = _resolver_membro(membro, path, nomes)
        if alvo is None:
            continue
        b = _bbox_objeto(objetos, nomes, alvo, oid_f, _mat_mul(mt, matriz), (*pilha, chave))
        if b is not None:
            if caixa is None:
                caixa = b
            else:
                caixa = ([min(caixa[0][i], b[0][i]) for i in range(3)], [max(caixa[1][i], b[1][i]) for i in range(3)])
    return caixa


def _leitura_mesa(project_config: dict | None, mesa_mm=None) -> tuple[float | None, float | None, str]:
    """Devolve (largura, altura, origem) da mesa."""
    if mesa_mm and len(mesa_mm) >= 2:
        try:
            return float(mesa_mm[0]), float(mesa_mm[1]), "mesa configurada"
        except (TypeError, ValueError):
            pass
    cfg = project_config or {}
    area = cfg.get("printable_area")
    if isinstance(area, (list, tuple)) and area:
        xs, ys = [], []
        for ponto in area:
            try:
                s = str(ponto).lower().replace("x", " ").split()
                xs.append(float(s[0])); ys.append(float(s[1]))
            except (ValueError, IndexError):
                pass
        if xs and ys:
            return max(xs) - min(xs), max(ys) - min(ys), "printable_area do perfil do projeto"
    return None, None, "indisponível"


def _agrupar_por_cor(builds_main, ms_raiz, objetos, nomes, membro_main):
    """Devolve lista de itens com objectid, matriz, extruder e cor."""
    extr: dict[str, int] = {}
    if ms_raiz is not None:
        for obj in ms_raiz.findall("object"):
            oid = str(obj.get("id") or "")
            e = None
            for m in obj.findall("metadata"):
                if str(m.get("key") or "").lower() == "extruder":
                    try:
                        e = int(str(m.get("value") or "1"))
                    except ValueError:
                        e = 1
                    break
            if e is None:
                for part in obj.findall("part"):
                    for m in part.findall("metadata"):
                        if str(m.get("key") or "").lower() == "extruder":
                            try:
                                e = int(str(m.get("value") or "1"))
                            except ValueError:
                                e = 1
                            break
                    if e is not None:
                        break
            extr[oid] = e or 1
    itens = []
    for idx, (oid, mt) in enumerate(builds_main):
        itens.append({"idx": idx, "objectid": oid, "matriz": mt, "extruder": extr.get(oid, 1)})
    return itens


def _extrusores_do_objeto(ms_raiz) -> dict[str, set[int]]:
    """Extrusores usados por cada objeto (inclui partes pintadas/separadas)."""
    saida: dict[str, set[int]] = {}
    if ms_raiz is None:
        return saida
    for obj in ms_raiz.findall("object"):
        oid = str(obj.get("id") or "")
        usados: set[int] = set()
        for cont in [obj] + list(obj.findall("part")):
            for m in cont.findall("metadata"):
                if str(m.get("key") or "").lower() != "extruder":
                    continue
                try:
                    usados.add(int(str(m.get("value") or "1")))
                except ValueError:
                    pass
        if usados:
            saida[oid] = usados
    return saida


def _alturas_do_objeto(ms_raiz) -> dict[str, dict]:
    """Altura de camada efetiva e perfil variável declarados por objeto.

    O Bambu Studio/OrcaSlicer guarda em ``model_settings.config`` (por objeto)
    ``layer_height`` e, em 3MF com altura variável/adaptativa, perfis próprios
    (``layer_height_profile``/chaves equivalentes). Um objeto sem override usa
    a altura do projeto. Duas peças com perfis diferentes não podem partilhar
    um tabuleiro com torre de preparo.
    """
    saida: dict[str, dict] = {}
    if ms_raiz is None:
        return saida
    for obj in ms_raiz.findall("object"):
        oid = str(obj.get("id") or "")
        alturas: list[str] = []
        perfis: list[str] = []
        for cont in [obj] + list(obj.findall("part")):
            for m in cont.findall("metadata"):
                k = str(m.get("key") or "").lower()
                v = str(m.get("value") or "")
                if k == "layer_height" and v.strip():
                    alturas.append(v.strip())
                elif "layer_height" in k and k != "layer_height" and v.strip():
                    perfis.append(f"{k}={v.strip()}")
        if alturas or perfis:
            saida[oid] = {"altura": alturas[0] if alturas else "", "perfil": "|".join(sorted(set(perfis)))}
    return saida


def _nomes_do_objeto(ms_raiz) -> dict[str, str]:
    """Nome declarado em ``model_settings.config`` para cada objeto (se existir)."""
    saida: dict[str, str] = {}
    if ms_raiz is None:
        return saida
    for obj in ms_raiz.findall("object"):
        oid = str(obj.get("id") or "")
        for m in obj.findall("metadata"):
            if str(m.get("key") or "").lower() == "name":
                nome = str(m.get("value") or "").strip()
                if nome:
                    saida[oid] = nome
                break
    return saida


def _altura_normalizada(valor) -> str:
    try:
        return f"{float(str(valor).replace(',', '.')):.4f}"
    except (TypeError, ValueError):
        return str(valor or "").strip().lower()


def _perfil_camada(itens, idxs, alturas_obj, project_cfg) -> tuple:
    """Chave de compatibilidade de altura de camada para um conjunto de peças."""
    base = _altura_normalizada((project_cfg or {}).get("layer_height") or "")
    chaves = set()
    for i in idxs:
        it = itens[i]
        oid = str(it["objectid"])
        info = (alturas_obj or {}).get(oid) or {}
        alt = _altura_normalizada(info.get("altura")) if info.get("altura") else base
        perfil = str(info.get("perfil") or "")
        chaves.add((alt, perfil))
    return tuple(sorted(chaves))


def _objeto_pintado(objetos, nomes, membro: str, oid: str, pilha: tuple = ()) -> bool:
    """Verdadeiro se o objeto (ou algum componente) tem pintura por triângulo."""
    chave = (membro, oid)
    rec = objetos.get(chave)
    if rec is None or chave in pilha or len(pilha) > 40:
        return False
    if rec.get("pintado"):
        return True
    for oid_f, path, _mt in rec.get("componentes") or []:
        alvo = _resolver_membro(membro, path, nomes)
        if alvo is None:
            continue
        if _objeto_pintado(objetos, nomes, alvo, oid_f, (*pilha, chave)):
            return True
    return False


def _nome_objeto(objetos, nomes, membro: str, oid: str, pilha: tuple = ()) -> str:
    """Nome do objeto (ou do primeiro componente com nome), sem inventar."""
    chave = (membro, oid)
    rec = objetos.get(chave)
    if rec is None or chave in pilha or len(pilha) > 40:
        return ""
    if rec.get("nome"):
        return str(rec["nome"])
    for oid_f, path, _mt in rec.get("componentes") or []:
        alvo = _resolver_membro(membro, path, nomes)
        if alvo is None:
            continue
        nome = _nome_objeto(objetos, nomes, alvo, oid_f, (*pilha, chave))
        if nome:
            return nome
    return ""


def _altura_item(it, alturas_obj, project_cfg) -> str:
    """Chave de altura de camada efetiva de uma peça (override ou projeto)."""
    base = _altura_normalizada((project_cfg or {}).get("layer_height") or "")
    info = (alturas_obj or {}).get(str(it["objectid"])) or {}
    alt = _altura_normalizada(info.get("altura")) if info.get("altura") else base
    return f"{alt}|{str(info.get('perfil') or '')}"


def _altura_mm(camada) -> float | None:
    """Parte numérica (mm) da chave de altura de camada; ``None`` se não houver."""
    parte = str(camada or "").split("|", 1)[0].strip()
    if not parte:
        return None
    try:
        valor = float(parte.replace(",", "."))
    except (TypeError, ValueError):
        return None
    return valor if valor > 0 else None


def _altura_predominante(itens, project_cfg: dict | None = None) -> float | None:
    """Altura de camada mais frequente das peças (mm), para comparar no aviso 2D.

    Em empate ganha a altura do projeto (``layer_height``) se estiver entre as
    empatadas; senão a menor, para o resultado ser sempre determinístico.
    Sem alturas numéricas devolve ``None`` (não se inventa uma predominante).
    """
    contagem: dict[float, int] = {}
    for it in itens:
        valor = _altura_mm(it.get("altura_camada"))
        if valor is not None:
            contagem[valor] = contagem.get(valor, 0) + 1
    if not contagem:
        return None
    maximo = max(contagem.values())
    candidatas = sorted(v for v, n in contagem.items() if n == maximo)
    padrao = _altura_mm((project_cfg or {}).get("layer_height"))
    if padrao is not None and padrao in candidatas:
        return padrao
    return candidatas[0]


def _arestas_nao_manifold_objeto(objetos, nomes, membro: str, oid: str,
                                pilha: tuple = (), cache: dict | None = None) -> int | None:
    """Arestas não manifold de um objeto (malha direta ou soma dos componentes).

    Usa exatamente o critério de ``_problemas`` (arestas partilhadas por mais de
    dois triângulos). Objetos compostos somam as contagens das malhas dos
    componentes; as arestas entre componentes distintos não são soldadas.
    Devolve ``None`` quando o objeto não tem malha nem componentes legíveis
    (não se inventa uma contagem zero).
    """
    guarda = cache if isinstance(cache, dict) else {}
    chave = (membro, oid)
    if chave in guarda:
        return guarda[chave]
    rec = objetos.get(chave)
    if rec is None or chave in pilha or len(pilha) > 40:
        return None
    total = 0
    medido = False
    if rec.get("triangulos"):
        malha = _malha_das_pecas({"vertices": rec.get("vertices") or [],
                                   "triangulos": rec.get("triangulos") or []})
        if malha.triangulos:
            total += int(_problemas(malha).get("arestas_nao_manifold") or 0)
            medido = True
    for oid_f, path, _mt in rec.get("componentes") or []:
        alvo = _resolver_membro(membro, path, nomes)
        if alvo is None:
            continue
        n = _arestas_nao_manifold_objeto(objetos, nomes, alvo, oid_f, (*pilha, chave), guarda)
        if n is not None:
            total += n
            medido = True
    resultado = total if medido else None
    guarda[chave] = resultado
    return resultado


def _metadados_caixa(it: dict, altura_predominante: float | None = None) -> dict:
    """Marcadores objetivos de uma peça para a pré-visualização 2D (SVG).

    Só usa o que já foi calculado no motor a partir do 3MF: pintura de cor real
    (``paint_color``/``mmu``; ``paint_supports`` não conta), arestas não
    manifold, altura de camada efetiva e respetiva comparação com a
    predominante. Sem altura numérica não se inventa um valor.
    """
    altura = _altura_mm(it.get("altura_camada"))
    arestas = int(it.get("arestas_nao_manifold") or 0)
    diferente = bool(altura is not None and altura_predominante is not None
                     and abs(altura - altura_predominante) > 1e-6)
    return {
        "nome": str(it.get("nome") or ""),
        "nao_manifold": arestas > 0,
        "arestas_nao_manifold": arestas,
        "pintada": bool(it.get("pintado")),
        "altura_camada_mm": round(altura, 4) if altura is not None else None,
        "altura_camada_diferente": diferente,
    }


def _categorias_previa(*vistas) -> list[str]:
    """Categorias visuais presentes nas caixas/placas da pré-visualização 2D.

    Ordem fixa e determinística: ``normal``, ``nao_manifold``, ``pintada``,
    ``altura_diferente`` e ``zona_torre``. Só entram as que existem no
    ficheiro atual (a legenda da interface não mostra categorias ausentes).
    """
    presentes = {"normal": False, "nao_manifold": False, "pintada": False,
                 "altura_diferente": False, "zona_torre": False}
    for vista in vistas:
        for pl in vista or []:
            if not isinstance(pl, dict):
                continue
            if isinstance(pl.get("torre"), dict) and pl["torre"]:
                presentes["zona_torre"] = True
            for c in pl.get("caixas") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("nao_manifold") or int(c.get("arestas_nao_manifold") or 0) > 0:
                    presentes["nao_manifold"] = True
                if c.get("pintada"):
                    presentes["pintada"] = True
                if c.get("altura_camada_diferente"):
                    presentes["altura_diferente"] = True
                if not (c.get("nao_manifold") or int(c.get("arestas_nao_manifold") or 0) > 0
                        or c.get("pintada") or c.get("altura_camada_diferente")):
                    presentes["normal"] = True
    return [k for k in ("normal", "nao_manifold", "pintada", "altura_diferente", "zona_torre")
            if presentes[k]]


def _torre_do_projeto(project_cfg: dict | None) -> dict | None:
    """Configuração real da torre de preparo no projeto (sem inventar dados).

    Só devolve configuração quando ``enable_prime_tower`` está ativa e existem
    ``prime_tower_width``/``wipe_tower_x``/``wipe_tower_y`` reais no perfil.
    A pegada é medida a partir do G-code do Anycubic Slicer Next (largura
    configurada + brim dos dois lados; profundidade cresce com o número de
    filamentos, ~``prime_tower_rib_width`` mm por filamento + brim). Reserva-se
    um quadrado conservador com essa medida, para nunca deixar peça sobre a
    torre; não se usam valores inventados quando as chaves faltam.
    """
    cfg = project_cfg if isinstance(project_cfg, dict) else {}
    ativa = str(cfg.get("enable_prime_tower") or "").strip().lower() in ("1", "true", "yes", "on")
    if not ativa:
        return None
    try:
        largura = float(cfg.get("prime_tower_width"))
    except (TypeError, ValueError):
        return None
    try:
        brim = float(cfg.get("prime_tower_brim_width"))
    except (TypeError, ValueError):
        brim = 0.0
    xs = cfg.get("wipe_tower_x")
    ys = cfg.get("wipe_tower_y")
    if isinstance(xs, str):
        xs = [xs]
    if isinstance(ys, str):
        ys = [ys]
    if not isinstance(xs, (list, tuple)) or not xs or not isinstance(ys, (list, tuple)) or not ys:
        return None
    # Envelope medido no Anycubic Slicer Next (2 e 4 filamentos): em X a torre
    # ocupa ``prime_tower_width`` com o brim dos dois lados; em Y a torre é um
    # retângulo raso (~22 mm) com o brim. Reserva-se só o necessário, sem
    # inflacionar: são valores derivados das chaves reais do perfil.
    return {
        "ativa": True,
        "largura_mm": round(largura, 3),
        "brim_mm": round(brim, 3),
        "x": [x for x in xs],
        "y": [y for y in ys],
    }


def _torre_rect(torre: dict | None, indice_placa: int) -> dict | None:
    """Retângulo reservado (mm locais da placa) para a torre de preparo."""
    if not torre or not torre.get("ativa"):
        return None
    xs = torre.get("x") or []
    ys = torre.get("y") or []
    if not xs or not ys:
        return None
    i = max(0, int(indice_placa))
    try:
        wx = float(xs[i] if i < len(xs) else xs[-1])
        wy = float(ys[i] if i < len(ys) else ys[-1])
    except (TypeError, ValueError):
        return None
    largura = float(torre.get("largura_mm") or 0.0)
    brim = float(torre.get("brim_mm") or 0.0)
    if largura <= 0:
        return None
    # Medições reais: largura 30..50 / brim 0..5 dão uma pegada de
    # (largura + 2*brim + ~1..4 mm) x (22 + 2*brim + ~3 mm). Usa-se o limite
    # superior observado com 0,5 mm de folga, sem crescer com o nº de filamentos.
    return {"x_mm": round(wx - brim - 1.7, 3), "y_mm": round(wy - brim - 3.1, 3),
            "w_mm": round(largura + 2 * brim + 2.9, 3),
            "h_mm": round(18.6 + 2 * brim + 1.5, 3)}


def _retangulos_colidem(a: dict, b: dict, folga: float = 0.0) -> bool:
    return not (a["x_mm"] + a["w_mm"] + folga <= b["x_mm"] or
                b["x_mm"] + b["w_mm"] + folga <= a["x_mm"] or
                a["y_mm"] + a["h_mm"] + folga <= b["y_mm"] or
                b["y_mm"] + b["h_mm"] + folga <= a["y_mm"])


def _empacotar(itens, largura, altura, sep=SEPARACAO_SEGURA_MM, margem=MARGEM_MESA_MM,
               torre_para_placa=None):
    """Empacota itens (com bbox local) em tabuleiros de largura x altura.

    Devolve (lista de tabuleiros, None) ou (None, motivo). Cada tabuleiro é
    uma lista de (item_idx, pos_x, pos_y, w, h) com a caixa alinhada à margem.
    ``torre_para_placa(indice)`` devolve o retângulo interdito da torre de
    preparo desse tabuleiro (ou None). A zona interdita é alargada pela
    separação de segurança e nenhuma peça pode tocá-la; se não houver espaço,
    a função falha fechada.
    """
    util_w = largura - 2 * margem
    util_h = altura - 2 * margem
    if util_w <= 0 or util_h <= 0:
        return None, "A mesa não tem área útil depois de descontar as margens."
    limite_x = largura - margem
    limite_y = altura - margem

    def _bloqueio(indice):
        if torre_para_placa is None:
            return None
        try:
            r = torre_para_placa(indice)
        except Exception:
            return None
        if not isinstance(r, dict):
            return None
        try:
            return {"x_mm": float(r.get("x_mm")), "y_mm": float(r.get("y_mm")),
                    "w_mm": float(r.get("w_mm")), "h_mm": float(r.get("h_mm"))}
        except (TypeError, ValueError):
            return None

    ordem = sorted(itens, key=lambda it: (-it["bbox"][1], -it["bbox"][0], it["idx"]))
    tabuleiros: list[list] = []
    atual: list = []
    bloqueio = _bloqueio(0)
    x = y = margem
    row_h = 0.0
    for it in ordem:
        w, h = it["bbox"]
        if w > util_w + 1e-6 or h > util_h + 1e-6:
            return None, (f"A peça {it['objectid']} mede {w:.1f} × {h:.1f} mm e não cabe na mesa útil "
                          f"de {util_w:.1f} × {util_h:.1f} mm.")
        colocado = False
        while not colocado:
            if x > margem + 1e-9 and x + w > limite_x + 1e-6:
                y += row_h + sep
                x = margem
                row_h = 0.0
            if y + h > limite_y + 1e-6:
                if not atual:
                    return None, (f"A peça {it['objectid']} não cabe na mesa com a torre de preparo "
                                  "na posição configurada.")
                tabuleiros.append(atual)
                atual = []
                x = y = margem
                row_h = 0.0
                bloqueio = _bloqueio(len(tabuleiros))
                continue
            caixa = {"x_mm": x, "y_mm": y, "w_mm": w, "h_mm": h}
            if bloqueio is not None and _retangulos_colidem(caixa, bloqueio, folga=sep):
                direita = bloqueio["x_mm"] + bloqueio["w_mm"] + sep
                if direita + w <= limite_x + 1e-6:
                    x = direita
                    continue
                abaixo = bloqueio["y_mm"] + bloqueio["h_mm"] + sep
                if abaixo + h <= limite_y + 1e-6:
                    if x > margem + 1e-9 and atual:
                        y += row_h + sep
                        x = margem
                        row_h = 0.0
                    else:
                        y = max(y, abaixo)
                        x = margem
                        row_h = 0.0
                    continue
                if not atual:
                    return None, (f"A peça {it['objectid']} colidiria com a torre de preparo "
                                  f"({bloqueio['w_mm']:.1f} × {bloqueio['h_mm']:.1f} mm) e não há espaço livre.")
                tabuleiros.append(atual)
                atual = []
                x = y = margem
                row_h = 0.0
                bloqueio = _bloqueio(len(tabuleiros))
                continue
            atual.append((it["idx"], x, y, w, h))
            x += w + sep
            row_h = max(row_h, h)
            colocado = True
    if atual:
        tabuleiros.append(atual)
    # Validação estrita final: margens, dentro da mesa e sem colisão com a torre.
    erros = _validar_tabuleiros(tabuleiros, largura, altura, separacao=sep, margem=margem,
                               torre_para_placa=torre_para_placa)
    if erros:
        return None, " ".join(erros[:3])
    return tabuleiros, None


def _validar_tabuleiros(tabuleiros, largura, altura, *, separacao=SEPARACAO_SEGURA_MM,
                        margem=MARGEM_MESA_MM, torre_para_placa=None) -> list[str]:
    """Confere margens estritas, limites da mesa e colisões da torre."""
    erros: list[str] = []
    tol = 1e-3
    for k, tab in enumerate(tabuleiros):
        bloqueio = None
        if torre_para_placa is not None:
            try:
                bloqueio = torre_para_placa(k)
            except Exception:
                bloqueio = None
        for (idx, px, py, w, h) in tab:
            if (px < margem - tol or py < margem - tol
                    or px + w > largura - margem + tol or py + h > altura - margem + tol):
                erros.append(f"Peça {idx} fora das margens de {margem:.0f} mm no tabuleiro {k + 1}.")
            if isinstance(bloqueio, dict):
                caixa = {"x_mm": px, "y_mm": py, "w_mm": w, "h_mm": h}
                if _retangulos_colidem(caixa, bloqueio, folga=separacao):
                    erros.append(f"Peça {idx} colide com a torre de preparo no tabuleiro {k + 1}.")
    return erros


_PREVIA_MAX_CAIXAS = 600
_PREVIA_MARGEM_MM = 10.0


def _plates_originais(plates_orig, itens):
    """Agrupa os itens por placa original, preservando a ordem do build.

    Cada item fica na primeira placa que referencia o seu object_id; os itens
    sem placa (ou quando o ficheiro não declara placas) vão para uma placa
    implícita (``plater_id=None``) para o antes/depois continuar completo.
    """
    por_oid: dict[str, list[int]] = {}
    for it in itens:
        por_oid.setdefault(str(it["objectid"]), []).append(int(it["idx"]))
    usados: set[int] = set()
    saida: list[dict] = []
    for k, pl in enumerate(plates_orig, 1):
        pid = k
        for m in pl.findall("metadata"):
            if str(m.get("key") or "") == "plater_id":
                try:
                    pid = int(str(m.get("value") or k))
                except ValueError:
                    pid = k
                break
        oids: list[str] = []
        for mi in pl.findall("model_instance"):
            m = mi.find("metadata[@key='object_id']")
            if m is not None:
                oids.append(str(m.get("value") or ""))
        idxs: list[int] = []
        for oid in oids:
            for idx in por_oid.get(oid, []):
                if idx not in usados:
                    usados.add(idx)
                    idxs.append(idx)
        if idxs:
            saida.append({"plater_id": pid, "idxs": sorted(idxs)})
    restantes = sorted(i for i in range(len(itens)) if i not in usados)
    if restantes:
        # Ficheiro com uma única placa declarada mas sem <model_instance>:
        # não há ambiguidade — todas as peças estão nessa placa. Com várias
        # placas e itens sem dono, usa-se a placa implícita (plater_id=None)
        # em vez de adivinhar.
        if len(plates_orig) == 1 and not usados:
            pid = 1
            for m in plates_orig[0].findall("metadata"):
                if str(m.get("key") or "") == "plater_id":
                    try:
                        pid = int(str(m.get("value") or 1))
                    except ValueError:
                        pid = 1
                    break
            saida.append({"plater_id": pid, "idxs": restantes})
        else:
            saida.append({"plater_id": None, "idxs": restantes})
    if not saida and itens:
        saida.append({"plater_id": None, "idxs": list(range(len(itens)))})
    return saida


def _transicoes(itens, idxs) -> tuple[bool, int, list[int]]:
    """Misto, trocas de cor por tabuleiro e cores distintas (ordem do build).

    Uma transição é um par de peças consecutivas, na ordem do build dentro do
    mesmo tabuleiro, com índices de extrusor diferentes. É uma contagem
    determinística de mudanças de cor entre peças; não estima gramas de purga
    nem o tempo real do fatiador.
    """
    cores = [int(itens[i]["cor_indice"]) for i in idxs]
    distintos = sorted(set(cores))
    trocas = sum(1 for a, b in zip(cores, cores[1:]) if a != b)
    return len(distintos) > 1, trocas, distintos


def _impacto_reorganizacao(itens, plates, tabuleiros) -> dict:
    mistos_antes = trocas_antes = 0
    for p in plates:
        misto, trocas, _cores = _transicoes(itens, p["idxs"])
        mistos_antes += 1 if misto else 0
        trocas_antes += trocas
    mistos_depois = trocas_depois = 0
    for tab in tabuleiros:
        idxs = [t[0] for t in tab["itens"]]
        misto, trocas, _cores = _transicoes(itens, idxs)
        mistos_depois += 1 if misto else 0
        trocas_depois += trocas
    return {
        "tabuleiros_antes": len(plates),
        "tabuleiros_depois": len(tabuleiros),
        "pecas": len(itens),
        "mistos_antes": mistos_antes,
        "mistos_depois": mistos_depois,
        "mistos_eliminados": max(0, mistos_antes - mistos_depois),
        "trocas_antes": trocas_antes,
        "trocas_depois": trocas_depois,
        "trocas_eliminadas": max(0, trocas_antes - trocas_depois),
        "nota": "Contagem determinística de transições entre peças consecutivas no mesmo "
                "tabuleiro (ordem do build). Não inclui gramas de purga nem o tempo real do fatiador.",
    }


def _caixas_por_placa(itens, plates, largura, altura, margem: float = _PREVIA_MARGEM_MM,
                      altura_predominante: float | None = None, torre_para=None,
                      torre=None):
    """Caixas (mm, origem no canto da mesa) de cada placa original para o esquema 2D.

    Quando as posições originais caem fora da mesa (placas 2+ desenhadas em
    grelha global pelo slicer), a placa é normalizada para o canto da mesa
    (``ajustado=True``) só para a pré-visualização; o ficheiro não é alterado.
    Cada caixa leva os marcadores objetivos da peça (nome, pintura de cor,
    não-manifold, altura de camada vs. predominante); a placa original
    multicor leva a zona da torre, como o slicer a vai reservar.
    """
    saida = []
    for indice_placa, p in enumerate(plates):
        caixas = []
        for i in p["idxs"]:
            it = itens[i]
            (x0, y0, _z0), (x1, y1, _z1) = it["bbox_world"]
            caixas.append({"idx": i, "x": float(x0), "y": float(y0),
                           "w": max(0.0, float(x1) - float(x0)), "h": max(0.0, float(y1) - float(y0))})
        if not caixas:
            continue
        minx = min(c["x"] for c in caixas)
        maxx = max(c["x"] + c["w"] for c in caixas)
        miny = min(c["y"] for c in caixas)
        maxy = max(c["y"] + c["h"] for c in caixas)
        dx = dy = 0.0
        ajustado = False
        if minx < -0.001 or miny < -0.001 or maxx > largura + 0.001 or maxy > altura + 0.001:
            dx = margem - minx
            dy = margem - miny
            ajustado = True
        misto, trocas, distintos = _transicoes(itens, p["idxs"])
        boxes = []
        for c in caixas:
            it = itens[c["idx"]]
            boxes.append({**{
                "objeto": str(it["objectid"]), "cor": str(it["cor"] or ""),
                "cor_indice": int(it["cor_indice"]),
                "x_mm": round(c["x"] + dx, 2), "y_mm": round(c["y"] + dy, 2),
                "w_mm": round(c["w"], 2), "h_mm": round(c["h"], 2),
            }, **_metadados_caixa(it, altura_predominante)})
        multicor = bool(len(distintos) > 1 or any(itens[i].get("multicor") for i in p["idxs"]))
        torre_tab = None
        pid = p.get("plater_id")
        if multicor and callable(torre_para) and isinstance(pid, int) and pid > 0:
            # A lista wipe_tower_x/y do perfil é indexada pelo plater_id real
            # (1-based). Placa implícita (sem id) não mostra torre: não se
            # inventa uma posição que o ficheiro não declara.
            torre_tab = torre_para(pid - 1)
        elif multicor and isinstance(torre, dict) and torre.get("ativa"):
            torre_tab = torre
        saida.append({"plater_id": p["plater_id"], "mistos": misto, "trocas": trocas,
                      "cores": distintos, "cor": str(itens[p["idxs"][0]]["cor"] or ""),
                      "ajustado": ajustado, "caixas": boxes,
                      **({"torre": torre_tab} if isinstance(torre_tab, dict) else {}),
                      **({"multicor": True} if multicor else {})})
    return saida


def _caixas_reorganizadas(itens, tabuleiros, altura_predominante: float | None = None):
    saida = []
    for tab in tabuleiros:
        boxes = []
        for (idx, px, py, w, h) in tab["itens"]:
            it = itens[idx]
            boxes.append({**{"objeto": str(it["objectid"]), "cor": str(tab.get("cor") or ""),
                          "cor_indice": int(tab.get("cor_indice") or 0),
                          "x_mm": round(float(px), 2), "y_mm": round(float(py), 2),
                          "w_mm": round(float(w), 2), "h_mm": round(float(h), 2)},
                          **_metadados_caixa(it, altura_predominante)})
        saida.append({"plater_id": tab.get("plater_id"), "mistos": False, "trocas": 0,
                      "cores": [int(tab.get("cor_indice") or 0)], "cor": str(tab.get("cor") or ""),
                      "ajustado": False, "caixas": boxes,
                      **({"torre": tab["torre"]} if isinstance(tab.get("torre"), dict) else {}),
                      **({"altura_camada": tab["altura_camada"]} if tab.get("altura_camada") else {}),
                      **({"multicor": True} if tab.get("multicor") else {})})
    return saida


def _limitar_prevista(placas, max_caixas: int = _PREVIA_MAX_CAIXAS):
    """Corta as caixas a partir de ``max_caixas`` para o plano não crescer sem limite."""
    restante = max_caixas
    truncado = False
    saida = []
    for pl in placas:
        caixas = pl.get("caixas") or []
        if restante <= 0:
            truncado = True
            break
        if len(caixas) > restante:
            pl = dict(pl)
            pl["caixas"] = caixas[:restante]
            truncado = True
            saida.append(pl)
            restante = 0
            continue
        saida.append(pl)
        restante -= len(caixas)
    return saida, truncado


def _reorganizar_em_memoria(membros, *, mesa_mm=None, separacao_mm=SEPARACAO_SEGURA_MM,
                            margem_mm=MARGEM_MESA_MM, config_final: dict | None = None):
    """Calcula os novos membros e o relatório; devolve (membros, relatorio) ou (None, relatorio).

    ``config_final`` (quando conhecido) é a configuração que vai ficar no 3MF
    preparado: é dela que se lê a mesa, a torre de preparo e a altura de
    camada do projeto, não do perfil de origem. Sem ``config_final`` usa-se o
    ``project_settings.config`` do próprio 3MF.
    """
    rel: dict = {"ok": False, "educado": False}
    por_nome = {info.filename: (i, info, dados) for i, (info, dados) in enumerate(membros)}
    nomes = set(por_nome)
    if "3D/3dmodel.model" not in por_nome:
        rel["motivo"] = "O 3MF não tem o modelo principal 3D/3dmodel.model."
        return None, rel
    if "Metadata/model_settings.config" not in por_nome:
        rel["motivo"] = "O 3MF não tem Metadata/model_settings.config; sem metadados de objetos/placas não é possível reorganizar com segurança."
        return None, rel
    try:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zw:
            for info, dados in membros:
                zw.writestr(info, dados)
        buf.seek(0)
        z = zipfile.ZipFile(buf)
    except Exception:
        rel["motivo"] = "Não foi possível abrir os membros do 3MF em memória."
        return None, rel
    with z:
        membros_info = {info.filename: info for info, _d in membros}
        objetos, builds = _ler_modelos(z, membros_info)
        try:
            ms_raiz = leitura.ler_xml_membro(z, membros_info["Metadata/model_settings.config"])
        except ErroPreparacao as e:
            rel["motivo"] = f"model_settings.config ilegível: {e.mensagem}"
            return None, rel
    try:
        project_cfg = json.loads(zipfile.ZipFile(io.BytesIO(buf.getvalue())).read("Metadata/project_settings.config").decode("utf-8-sig"))
        if not isinstance(project_cfg, dict):
            project_cfg = {}
    except Exception:
        project_cfg = {}
    orig_cfg = project_cfg
    if isinstance(config_final, dict) and config_final:
        project_cfg = config_final
    largura, altura, origem_mesa = _leitura_mesa(project_cfg, mesa_mm)
    rel["mesa"] = {"largura_mm": largura, "altura_mm": altura, "origem": origem_mesa}
    if not largura or not altura:
        rel["motivo"] = "Não foi possível ler as dimensões da mesa (printable_area) do projeto nem recebi a mesa configurada."
        return None, rel
    itens_main = builds.get("3D/3dmodel.model") or []
    if not itens_main:
        rel["motivo"] = "O modelo principal não tem itens de build."
        return None, rel
    itens = _agrupar_por_cor(itens_main, ms_raiz, objetos, nomes, "3D/3dmodel.model")
    alturas_obj = _alturas_do_objeto(ms_raiz)
    extrusores_obj = _extrusores_do_objeto(ms_raiz)
    nomes_ms = _nomes_do_objeto(ms_raiz)
    cores = project_cfg.get("filament_colour") or []
    if isinstance(cores, str):
        cores = [cores]
    for it in itens:
        e = int(it["extruder"])
        it["cor"] = str(cores[e - 1]) if 0 < e <= len(cores) else ""
        it["cor_indice"] = e
        bbox_world = _bbox_objeto(objetos, nomes, "3D/3dmodel.model", it["objectid"], it["matriz"])
        if bbox_world is None:
            rel["motivo"] = f"Não foi possível medir a peça {it['objectid']} (objeto sem malha/componentes legíveis)."
            return None, rel
        it["bbox_world"] = bbox_world
        # Caixa local (com a rotação/escala do item, sem translação).
        bbox_local = _bbox_objeto(objetos, nomes, "3D/3dmodel.model", it["objectid"], _com_translation(it["matriz"], 0.0, 0.0, 0.0))
        if bbox_local is None:
            rel["motivo"] = f"Não foi possível medir a peça {it['objectid']}."
            return None, rel
        it["bbox"] = (max(0.0, bbox_local[1][0] - bbox_local[0][0]), max(0.0, bbox_local[1][1] - bbox_local[0][1]))
        it["bbox_min_local"] = (bbox_local[0][0], bbox_local[0][1])
        it["pintado"] = _objeto_pintado(objetos, nomes, "3D/3dmodel.model", it["objectid"])
        # Multicor real: pintura por triângulo ou partes do mesmo objeto com
        # extrusores diferentes. Só esses tabuleiros usam torre de preparo.
        it["multicor"] = bool(it["pintado"] or len(extrusores_obj.get(it["objectid"], set())) > 1)
        it["altura_camada"] = _altura_item(it, alturas_obj, project_cfg)
        # Diagnóstico visual 2D (v0.9.2 Fase 1): nome real, contagem de arestas
        # não manifold e pintura de cor já calculados pelo próprio motor.
        it["nome"] = str(nomes_ms.get(it["objectid"]) or "") or _nome_objeto(
            objetos, nomes, "3D/3dmodel.model", it["objectid"])
        it["arestas_nao_manifold"] = _arestas_nao_manifold_objeto(
            objetos, nomes, "3D/3dmodel.model", it["objectid"])
        if it["arestas_nao_manifold"] is None:
            # Objeto sem malha/componentes legíveis: conta como zero para o
            # marcador binário, mas o detalhe não inventa um número.
            it["arestas_nao_manifold"] = 0
        it["nao_manifold"] = bool(int(it["arestas_nao_manifold"]) > 0)
    altura_predominante = _altura_predominante(itens, project_cfg)
    cores_unicas = sorted({it["cor_indice"] for it in itens})
    rel["cores_por_indice"] = {str(e): (str(cores[e - 1]) if 0 < e <= len(cores) else "") for e in cores_unicas}
    rel["objetos"] = len(itens)
    rel["cores_distintas"] = len(cores_unicas)
    if len(cores_unicas) <= 1:
        rel["motivo"] = "Todas as peças têm a mesma cor: não há nada a reorganizar por cor."
        rel["sem_alteracao"] = True
        return None, rel
    # Empacotar por cor (um ou mais tabuleiros por cor), preservando os
    # metadados das placas originais dessa cor (filament_maps, ícones, ...).
    plates_orig = list(ms_raiz.findall("plate"))
    meta_por_cor: dict[int, dict[str, str]] = {}
    for pl in plates_orig:
        meta = {str(m.get("key") or ""): str(m.get("value") or "") for m in pl.findall("metadata")}
        ids_pl = [str(mi.find("metadata[@key='object_id']").get("value")) for mi in pl.findall("model_instance")
                  if mi.find("metadata[@key='object_id']") is not None]
        ext_pl = {it["extruder"] for it in itens if it["objectid"] in ids_pl}
        if len(ext_pl) == 1:
            e = next(iter(ext_pl))
            if e not in meta_por_cor:
                # Só metadados de mapeamento de filamento: os ícones das placas
                # originais (thumbnail_file, top_file, ...) ficariam errados
                # nos tabuleiros novos, por isso não são copiados.
                meta_por_cor[e] = {k: v for k, v in meta.items() if k in ("filament_map_mode", "filament_maps")}
    ident_orig: dict[str, list[tuple[str, str]]] = {}
    for pl in plates_orig:
        for mi in pl.findall("model_instance"):
            vals = {str(m.get("key") or ""): str(m.get("value") or "") for m in mi.findall("metadata")}
            oid_mi = vals.get("object_id")
            if oid_mi:
                ident_orig.setdefault(oid_mi, []).append(
                    (vals.get("instance_id", "0"), vals.get("identify_id") or ""))
    torre = _torre_do_projeto(project_cfg)
    # Um tabuleiro com torre de preparo (multicor: >1 extrusor ou pintura por
    # triângulo) tem de ter todas as peças com a mesma altura de camada; o
    # fatiador recusa o contrário. Separa-se por (cor, altura, pintura) para
    # que cada tabuleiro seja homogéneo e a torre só ocupe os multicor.
    perfis = sorted({it["altura_camada"] for it in itens})
    avisos_reorg: list[dict] = []
    multicores = [it for it in itens if it.get("multicor")]
    perfis_multicor = sorted({it["altura_camada"] for it in multicores})
    if torre and len(perfis_multicor) > 1:
        avisos_reorg.append({
            "codigo": "alturas-camada-separadas",
            "texto": ("Há peças multicor com alturas de camada diferentes (" + ", ".join(sorted({p.split('|')[0] or 'padrão' for p in perfis_multicor}))
                      + "). Num tabuleiro com torre de preparo o fatiador exige a mesma altura em todas as peças; "
                        "a reorganização separou-as em tabuleiros distintos."),
        })
    for pl in plates_orig:
        ids_pl = [str(mi.find("metadata[@key='object_id']").get("value")) for mi in pl.findall("model_instance")
                  if mi.find("metadata[@key='object_id']") is not None]
        pid = next((str(m.get("value")) for m in pl.findall("metadata") if str(m.get("key")) == "plater_id"), "?")
        do_pl = [it for it in itens if str(it["objectid"]) in ids_pl]
        if not do_pl:
            continue
        multicor_pl = len({it["extruder"] for it in do_pl}) > 1 or any(it["multicor"] for it in do_pl)
        alts_pl = sorted({it["altura_camada"].split("|")[0] or "padrão" for it in do_pl})
        if multicor_pl and len(alts_pl) > 1:
            avisos_reorg.append({
                "codigo": "conflito-altura-camada-original",
                "texto": (f"O tabuleiro original {pid} junta peças multicor com alturas de camada diferentes ("
                          + ", ".join(alts_pl) + "). O fatiador recusa uma torre de preparo com alturas mistas; "
                          "revê esse tabuleiro ou usa a reorganização por cor, que as separa."),
            })
    tabuleiros: list[dict] = []
    grupos: dict[tuple, list[dict]] = {}
    for it in itens:
        # Só os tabuleiros com pintura (multicor real, apesar de um só
        # extrusor base) precisam de torre; nesses, a altura de camada tem de
        # ser homogénea. Um tabuleiro monocor não usa torre e pode manter
        # várias alturas de camada, por isso não se separa.
        if it.get("multicor"):
            chave = (it["cor_indice"], it["altura_camada"], True)
        else:
            chave = (it["cor_indice"], "", False)
        grupos.setdefault(chave, []).append(it)
    for (cor_idx, _perfil, multicor), do_grupo in sorted(grupos.items()):
        def _torre_placa(indice, _multicor=multicor, _base=len(tabuleiros)):
            if not torre or not _multicor:
                return None
            return _torre_rect(torre, _base + indice)
        packs, motivo = _empacotar(do_grupo, largura, altura, sep=separacao_mm, margem=margem_mm,
                                   torre_para_placa=_torre_placa)
        if packs is None:
            rel["motivo"] = motivo
            return None, rel
        for pack in packs:
            torre_tab = _torre_rect(torre, len(tabuleiros)) if (torre and multicor) else None
            tabuleiros.append({"cor_indice": cor_idx, "cor": str(cores[cor_idx - 1]) if 0 < cor_idx <= len(cores) else "",
                               "itens": pack, "meta_orig": meta_por_cor.get(cor_idx, {}),
                               "torre": torre_tab, "multicor": bool(multicor),
                               "altura_camada": _perfil or None})
    if len(tabuleiros) <= 1:
        rel["motivo"] = "A reorganização não criaria tabuleiros separados por cor (as peças já cabem num só)."
        rel["sem_alteracao"] = True
        return None, rel
    # Disposição dos tabuleiros numa grelha como no OrcaSlicer/BambuStudio:
    # PartPlate.cpp usa ``LOGICAL_PART_PLATE_GAP = 1/5`` (passo = mesa * 1.2)
    # e ``compute_colum_count(n) = round/ceil(sqrt(n))``. O objeto é guardado
    # na grelha global (posição local do tabuleiro + origem do tabuleiro);
    # o código anterior usava passo = mesa (sem a folga de 20%), o que deixava
    # os objetos dos tabuleiros 2+ fora da área de cada tabuleiro no slicer.
    n = len(tabuleiros)
    colunas = int(math.ceil(math.sqrt(n)))
    passo_x = largura * 1.2
    passo_y = altura * 1.2
    for k, tab in enumerate(tabuleiros):
        tab["plater_id"] = k + 1
        col = k % colunas
        row = k // colunas
        tab["offset"] = (col * passo_x, -row * passo_y)
        tab["coluna"] = col
        tab["linha"] = row
    # Impacto e pré-visualização 2D (v0.9.1 Fase 2): contagens determinísticas
    # antes/depois e caixas por placa coloridas pelo extrusor, para o esquema
    # SVG local da revisão. Só leitura: não altera os membros.
    plates = _plates_originais(plates_orig, itens)
    impacto = _impacto_reorganizacao(itens, plates, tabuleiros)
    def _torre_original(indice):
        if not torre:
            return None
        xs = torre.get("x") or []
        ys = torre.get("y") or []
        if indice < 0 or indice >= len(xs) or indice >= len(ys):
            return None
        return _torre_rect(torre, indice)

    previa_antes = _caixas_por_placa(itens, plates, largura, altura,
                                     altura_predominante=altura_predominante,
                                     torre_para=_torre_original)
    previa_depois = _caixas_reorganizadas(itens, tabuleiros,
                                          altura_predominante=altura_predominante)
    previa_antes, trunc_antes = _limitar_prevista(previa_antes)
    previa_depois, trunc_depois = _limitar_prevista(previa_depois)
    previa = {
        "schema": 1, "unidade": "mm",
        "mesa": {"largura_mm": round(float(largura), 2), "altura_mm": round(float(altura), 2),
                 "origem": origem_mesa},
        "cores": {str(e): (str(cores[e - 1]) if 0 < e <= len(cores) else "") for e in cores_unicas},
        "antes": previa_antes, "depois": previa_depois,
        "truncado": bool(trunc_antes or trunc_depois),
        "max_caixas": _PREVIA_MAX_CAIXAS,
        "margem_mm": round(float(margem_mm), 2),
        "torre": ({"ativa": True, "largura_mm": torre["largura_mm"], "brim_mm": torre["brim_mm"],
                   "lado_mm": [_torre_rect(torre, 0)["w_mm"] if _torre_rect(torre, 0) else None,
                               _torre_rect(torre, 0)["h_mm"] if _torre_rect(torre, 0) else None]}
                  if torre else {"ativa": False}),
        "altura_predominante_mm": round(altura_predominante, 4) if altura_predominante is not None else None,
        "categorias": _categorias_previa(previa_antes, previa_depois),
        "avisos": avisos_reorg,
    }
    # Atualizar as translações dos itens de build.
    novas_translacoes: dict[int, tuple[float, float]] = {}
    novas_plates: dict[int, dict] = {}
    for tab in tabuleiros:
        for (idx, px, py, w, h) in tab["itens"]:
            it = itens[idx]
            bx, by = it["bbox_min_local"]
            ox, oy = tab["offset"]
            # A caixa local deve ficar com o mínimo em (px, py) dentro do tabuleiro.
            tx = ox + px - bx
            ty = oy + py - by
            novas_translacoes[idx] = (tx, ty)
            novas_plates.setdefault(tab["plater_id"], {"cor": tab["cor"], "cor_indice": tab["cor_indice"],
                                                       "objetos": [], "tabuleiro": tab})
            novas_plates[tab["plater_id"]]["objetos"].append((it["objectid"], it["idx"], it["extruder"]))
    # Construir novos membros: modelo principal + model_settings.
    novo_main, info_main, _dados_main = None, None, None
    i_main, info_main, dados_main = por_nome["3D/3dmodel.model"]
    raiz = leitura.validar_xml(dados_main, "3D/3dmodel.model")
    itens_xml = [e for e in raiz.iter() if _local(e.tag) == "item"]
    if len(itens_xml) != len(itens_main):
        rel["motivo"] = "O número de itens de build mudou durante a leitura; não reorganizo."
        return None, rel
    for it in itens:
        elem = itens_xml[it["idx"]]
        mt = it["matriz"]
        tx, ty = novas_translacoes[it["idx"]]
        tz = mt[14]
        base = list(mt)
        # Escrever a matriz 3MF (12 números: 3x3 em linhas + translação) a
        # partir da 4x4 interna. A leitura (_mat_3mf) e _ponto_mat usam a
        # convenção de vetor-linha do 3MF; a escrita tem de manter a mesma
        # ordem (m00 m01 m02 m10 …). A versão anterior transpunha a rotação,
        # o que trocava as peças rodadas para fora da área útil.
        vals = [base[0], base[1], base[2], base[4], base[5], base[6],
                base[8], base[9], base[10], tx, ty, tz]
        elem.set("transform", " ".join(f"{v:.9g}" for v in vals))
    if "}" in raiz.tag:
        ns = raiz.tag.split("}", 1)[0][1:]
        # preservar prefixos: registar namespace por prefixo do ficheiro
        for pref, uri in (("p", "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"),
                          ("BambuStudio", "http://schemas.bambulab.com/package/2021")):
            if f"xmlns:{pref}=" in dados_main.decode("utf-8", "ignore"):
                ET.register_namespace(pref, uri)
        ET.register_namespace("", ns)
    novo_modelo = ET.tostring(raiz, encoding="utf-8", xml_declaration=True)
    # model_settings: substituir só as <plate>.
    ms_bytes = por_nome["Metadata/model_settings.config"][2]
    ms_raiz2 = leitura.validar_xml(ms_bytes, "Metadata/model_settings.config")
    for p in list(ms_raiz2.findall("plate")):
        ms_raiz2.remove(p)
    assemble = ms_raiz2.find("assemble")
    for k in range(n):
        tab = tabuleiros[k]
        plate = ET.Element("plate")
        ET.SubElement(plate, "metadata", {"key": "plater_id", "value": str(tab["plater_id"])})
        # Nome do tabuleiro vazio, como nos 3MF reais do Bambu Studio/Anycubic:
        # um ``plater_name`` não vazio faz o Anycubic Slicer Next 2.0.0.8
        # fechar com falha (crash confirmado por fatiamento real). A cor fica
        # no ``filament_maps`` e nos objetos; o tabuleiro continua identificado
        # pelo número.
        ET.SubElement(plate, "metadata", {"key": "plater_name", "value": ""})
        ET.SubElement(plate, "metadata", {"key": "locked", "value": "false"})
        # Preservar o mapeamento de filamento das placas originais da cor
        # (formato real: "1 1 1 1"); só se não existir se usa o índice.
        meta_cor = tab.get("meta_orig") or {}
        ET.SubElement(plate, "metadata", {"key": "filament_map_mode",
                                          "value": str(meta_cor.get("filament_map_mode") or "Auto For Flush")})
        ET.SubElement(plate, "metadata", {"key": "filament_maps",
                                          "value": str(meta_cor.get("filament_maps") or tab["cor_indice"])})
        vistos_inst: dict[str, int] = {}
        for (oid, idx, ext) in novas_plates[tab["plater_id"]]["objetos"]:
            inst = vistos_inst.get(oid, 0)
            vistos_inst[oid] = inst + 1
            orig_lista = ident_orig.get(oid) or []
            orig_inst = orig_lista[inst] if inst < len(orig_lista) else ("0", "")
            mi = ET.SubElement(plate, "model_instance")
            ET.SubElement(mi, "metadata", {"key": "object_id", "value": str(oid)})
            ET.SubElement(mi, "metadata", {"key": "instance_id", "value": orig_inst[0]})
            if orig_inst[1]:
                ET.SubElement(mi, "metadata", {"key": "identify_id", "value": orig_inst[1]})
        if assemble is not None:
            ms_raiz2.insert(list(ms_raiz2).index(assemble), plate)
        else:
            ms_raiz2.append(plate)
    # Atualizar <assemble_item> (vista de montagem do Orca/Bambu): a
    # transformação de cada instância tem a mesma posição global X/Y que o
    # <item> de build, mantendo rotação/escala/Z próprios da vista de montagem.
    # O carregador Orca (bbs_3mf.cpp: _handle_start_assemble_item) lê este
    # elemento; deixá-lo com as coordenadas antigas tornava a vista de
    # montagem inconsistente com os tabuleiros novos.
    assemble2 = ms_raiz2.find("assemble")
    if assemble2 is not None:
        por_oid: dict[str, dict[str, ET.Element]] = {}
        for ai in assemble2.findall("assemble_item"):
            por_oid.setdefault(str(ai.get("object_id") or ""), {})[
                str(ai.get("instance_id") or "0")] = ai
        ocr: dict[str, int] = {}
        for it in itens:
            oid = str(it["objectid"])
            k_inst = ocr.get(oid, 0)
            ocr[oid] = k_inst + 1
            orig_lista = ident_orig.get(oid) or []
            inst_id = orig_lista[k_inst][0] if k_inst < len(orig_lista) else "0"
            ai = por_oid.get(oid, {}).get(str(inst_id))
            if ai is None or not ai.get("transform"):
                continue
            try:
                am = _mat_3mf(ai.get("transform"))
            except ValueError:
                continue
            tx, ty = novas_translacoes[it["idx"]]
            vals = [am[0], am[1], am[2], am[4], am[5], am[6], am[8], am[9], am[10],
                    tx, ty, am[14]]
            ai.set("transform", " ".join(f"{v:.9g}" for v in vals))
        # Os <offset> originais (0 0 0 no formato real do tanque) ficam intactos.
        _ = assemble2
    novo_ms = ET.tostring(ms_raiz2, encoding="utf-8", xml_declaration=True)
    novos = list(membros)
    novos[i_main] = (info_main, novo_modelo)
    i_ms, info_ms, _dms = por_nome["Metadata/model_settings.config"]
    novos[i_ms] = (info_ms, novo_ms)
    # Os ficheiros Metadata/plate_N.json guardam a caixa (bbox) da primeira
    # camada na disposição antiga. No 3MF reorganizado ficariam errados para
    # todos os tabuleiros; remove-se só essa cache derivada (nunca geometria,
    # perfis, G-code, pintura nem miniaturas PNG) e o slicer recalcula-a.
    _re_prev = re.compile(r"^Metadata/plate_\d+\.json$", re.I)
    _previstas = [(info, dados) for (info, dados) in novos if not _re_prev.match(info.filename)]
    novos = _previstas
    rel.update({
        "ok": True, "educado": True,
        "grelha": {"colunas": colunas, "passo_x_mm": passo_x, "passo_y_mm": passo_y,
                   "folga_logica": 0.2},
        "tabuleiros": [{"plater_id": t["plater_id"], "cor": t["cor"], "cor_indice": t["cor_indice"],
                        "objetos": len(t["itens"]),
                        "coluna": t.get("coluna"), "linha": t.get("linha"),
                        "offset_mm": [round(t["offset"][0], 3), round(t["offset"][1], 3)],
                        "dimensoes_mm": [
                            round(max((i[1] + i[3]) for i in t["itens"]) - min(i[1] for i in t["itens"]), 1) if t["itens"] else 0.0,
                            round(max((i[2] + i[4]) for i in t["itens"]) - min(i[2] for i in t["itens"]), 1) if t["itens"] else 0.0,
                            0.0]} for t in tabuleiros],
        "total_tabuleiros": len(tabuleiros),
        "separacao_mm": separacao_mm, "margem_mm": margem_mm,
        "impacto": impacto,
        "previa": previa,
        "original_nao_alterado": True,
        "nota": "A disposição original fica intacta no ficheiro de origem; a reorganização só é aplicada à cópia nova. "
                "Tabuleiros 2+ seguem a grelha global do slicer (passo = mesa × 1.2).",
    })
    return novos, rel


def reorganizar_tabuleiros_por_cor(origem: str | Path, destino: str | Path, *,
                                   mesa_mm=None, separacao_mm: float = SEPARACAO_SEGURA_MM,
                                   margem_mm: float = MARGEM_MESA_MM,
                                   config_final: dict | None = None) -> dict:
    """Escreve uma cópia nova do 3MF com os objetos agrupados por cor em tabuleiros.

    Nunca altera ``origem``. Se não for possível reorganizar com segurança,
    não escreve nada e devolve ``ok=False`` com ``motivo``.
    """
    origem = Path(origem)
    destino = Path(destino)
    if origem.resolve() == destino.resolve():
        raise ErroPreparacao("destino-igual-origem", "A reorganização nunca escreve por cima do ficheiro original.")
    z = zipfile.ZipFile(origem)
    membros = [(info, z.read(info.filename)) for info in z.infolist()]
    z.close()
    novos, rel = _reorganizar_em_memoria(membros, mesa_mm=mesa_mm, separacao_mm=separacao_mm,
                                         margem_mm=margem_mm, config_final=config_final)
    if not rel.get("ok") or novos is None:
        return rel
    tmp = destino.with_name(destino.name + ".tmp")
    with zipfile.ZipFile(tmp, "w") as zout:
        for info, dados in novos:
            zout.writestr(info, dados)
    os.replace(tmp, destino)
    rel["ficheiro"] = str(destino)
    return rel


def prever_reorganizacao(origem: str | Path, *, mesa_mm=None, separacao_mm: float = SEPARACAO_SEGURA_MM,
                         margem_mm: float = MARGEM_MESA_MM, config_final: dict | None = None) -> dict:
    """Calcula o resultado sem escrever nada (para mostrar na revisão)."""
    z = zipfile.ZipFile(origem)
    membros = [(info, z.read(info.filename)) for info in z.infolist()]
    z.close()
    _novos, rel = _reorganizar_em_memoria(membros, mesa_mm=mesa_mm, separacao_mm=separacao_mm,
                                          margem_mm=margem_mm, config_final=config_final)
    return rel


# ---------------------------------------------------------------------------
# API de alto nível: pré-visualização, normalização e aplicação das operações
# ---------------------------------------------------------------------------

_LIMITE_PREVIA_QEM = 20_000
_LIMITE_PREVIA_REPARAR = 60_000


def _ler_membros_zip(origem: str | Path) -> list[tuple[zipfile.ZipInfo, bytes]]:
    z = zipfile.ZipFile(origem)
    try:
        return [(info, z.read(info.filename)) for info in z.infolist() if not info.is_dir()]
    finally:
        z.close()


def _e_malha_simples(z, nomes: set[str], membros_info: dict[str, zipfile.ZipInfo]) -> tuple[str | None, str | None]:
    """Devolve (membro .model, motivo) quando o 3MF tem uma única malha direta sem cores."""
    modelos = [n for n in sorted(nomes) if n.lower().endswith(".model") and not n.startswith("_rels/")]
    if len(modelos) != 1:
        return None, "O 3MF tem vários ficheiros de modelo; simplificar/reparar só é seguro num 3MF com uma única malha direta."
    membro = modelos[0]
    try:
        raiz = leitura.ler_xml_membro(z, membros_info[membro])
    except ErroPreparacao as e:
        return None, e.mensagem
    if _local(raiz.tag) != "model":
        return None, "O membro principal não tem <model>."
    unit = str(raiz.get("unit") or "millimeter").lower()
    if unit not in ("millimeter", "micron", "centimeter", "inch", "foot", "meter"):
        return None, f"Unidade 3MF não suportada: {unit}."
    recursos = next((f for f in raiz if _local(f.tag) == "resources"), None)
    if recursos is None:
        return None, "O 3MF não tem <resources>."
    for filho in recursos:
        if _local(filho.tag) in ("basematerials", "colorgroup", "texture2d", "texture3d", "multiproperties", "composite"):
            return None, "O 3MF declara materiais/cores/texturas; a malha não é alterada para não perder dados do autor."
    objetos = [f for f in recursos if _local(f.tag) == "object"]
    if len(objetos) != 1:
        return None, "O 3MF tem vários objetos (peças ou modificadores); simplificar/reparar só é seguro com uma única malha direta."
    obj = objetos[0]
    for chave in obj.attrib:
        if _local(chave) not in ("id", "type", "name", "partnumber"):
            return None, f"O objeto 3MF tem atributos de cor/material/pintura ({_local(chave)}); a malha não é alterada."
    malha = next((f for f in obj if _local(f.tag) == "mesh"), None)
    if malha is None or any(_local(f.tag) == "components" for f in obj):
        return None, "O objeto 3MF não é uma malha direta (usa componentes); a malha não é alterada."
    for elem in malha.iter():
        for k in elem.attrib:
            kl = _local(k).lower()
            if "paint" in kl or "mmu_segmentation" in kl:
                return None, "O 3MF tem pintura/cor por triângulo; a malha não é alterada para não perder a pintura."
        if _local(elem.tag) == "triangle":
            extras = {_local(k) for k in elem.attrib} - {"v1", "v2", "v3"}
            if extras:
                return None, f"O 3MF tem atributos por triângulo ({', '.join(sorted(extras))}); a malha não é alterada."
    return membro, None


def _resumo_problemas(malha: Malha) -> tuple[dict, bool]:
    prob = _problemas(malha)
    problemas = bool(prob["degeneradas"] or prob["arestas_abertas"] or prob["arestas_nao_manifold"]
                     or prob["vertices_soltos"] or prob["orientacao_invertida"])
    return prob, problemas


def prever_operacoes(origem: str | Path, *, membros=None, mesa_mm=None, config_final: dict | None = None) -> dict:
    """Pré-visualizações para a revisão (não escreve nada).

    Para STL e 3MF simples calcula o que a reparação e cada nível de
    simplificação fariam (de forma estimada acima de um teto de triângulos).
    Para qualquer 3MF calcula ainda a reorganização por cor.
    """
    origem = Path(origem)
    tipo = origem.suffix.lower().lstrip(".")
    rel: dict = {"schema": 1, "tipo": tipo, "disponivel": False, "motivo": None,
                 "malha": {"disponivel": False, "motivo": None},
                 "reparacao": {"disponivel": False, "motivo": None},
                 "reparacao_pecas": {"disponivel": False, "pecas": [], "motivo": None},
                 "simplificacao": {"disponivel": False, "motivo": None, "niveis": {}},
                 "reorganizacao": None}
    if tipo == "3mf":
        try:
            if membros is None:
                membros = _ler_membros_zip(origem)
            nomes = {info.filename for info, _d in membros}
            membros_info = {info.filename: info for info, _d in membros}
            z_buf = io.BytesIO()
            with zipfile.ZipFile(z_buf, "w", zipfile.ZIP_DEFLATED) as zw:
                for info, dados in membros:
                    zw.writestr(info, dados)
            z_buf.seek(0)
            with zipfile.ZipFile(z_buf) as z:
                membro, motivo_simples = _e_malha_simples(z, nomes, membros_info)
            rel["reorganizacao"] = prever_reorganizacao(origem, mesa_mm=mesa_mm, config_final=config_final)
            if membro is None:
                # 3MF composto (várias peças/pintura): diagnóstico individual
                # de cada malha, só para mostrar quais têm problemas reais.
                try:
                    diag = diagnosticar_pecas_3mf(membros)
                except ErroPreparacao as e:
                    diag = {"pecas": [], "total_triangulos": 0, "motivo": e.mensagem}
                pecas = diag.get("pecas") or []
                defeito_elegivel = [p for p in pecas if p.get("elegivel") and p.get("tem_problemas")]
                rel["reparacao_pecas"] = {
                    "disponivel": bool(defeito_elegivel),
                    "pecas": pecas,
                    "total_pecas": len(pecas),
                    "com_problemas": sum(1 for p in pecas if p.get("tem_problemas")),
                    "elegiveis_com_defeito": [p["id"] for p in defeito_elegivel],
                    "motivo": diag.get("motivo") or (
                        None if defeito_elegivel else
                        ("As peças com problemas têm pintura/atributos por triângulo, arestas não manifold que a "
                         "reparação local não resolve, ou excedem os limites; a malha não é alterada para não perder dados. "
                         "As peças com arestas não manifold podem ser levadas ao slicer ou corrigidas em CAD."
                         if any(p.get("tem_problemas") for p in pecas) else
                         "Nenhuma peça tem problemas reais de malha (faces degeneradas, furos simples ou normais invertidas).")
                    ),
                }
        except (zipfile.BadZipFile, OSError, ErroPreparacao) as e:
            rel["motivo"] = f"Não foi possível ler o 3MF para pré-visualizar as operações: {e}"
            return rel
    else:
        membro, motivo_simples = None, None

    if tipo == "stl":
        try:
            from .malha import ler_stl
            malha = ler_stl(origem)
        except ErroPreparacao as e:
            rel["motivo"] = e.mensagem
            return rel
    else:
        if membro is None:
            rel["malha"]["motivo"] = motivo_simples
            rel["reparacao"]["motivo"] = motivo_simples
            rel["simplificacao"]["motivo"] = motivo_simples
            return rel
        try:
            malha = malha_de_3mf_simples(membros, membro)
        except ErroPreparacao as e:
            rel["malha"]["motivo"] = e.mensagem
            rel["reparacao"]["motivo"] = e.mensagem
            rel["simplificacao"]["motivo"] = e.mensagem
            return rel
    try:
        malha = normalizar(malha.vertices, malha.triangulos)
    except Exception:
        rel["motivo"] = "Não foi possível preparar a malha para análise."
        return rel
    n0 = len(malha.triangulos)
    prob, tem_problemas = _resumo_problemas(malha)
    val = validar_malha(malha)
    vol = abs(volume_assinado(malha))
    rel["malha"] = {
        "disponivel": True, "motivo": None, "triangulos": n0, "vertices": len(malha.vertices),
        "valida": bool(val.get("valida")), "erros": list(val.get("erros") or [])[:4],
        "degeneradas": prob["degeneradas"], "arestas_abertas": prob["arestas_abertas"],
        "arestas_nao_manifold": prob["arestas_nao_manifold"],
        "vertices_soltos": prob["vertices_soltos"],
        "orientacao_invertida": prob["orientacao_invertida"],
        "volume_mm3": round(vol, 3),
    }
    rel["disponivel"] = True
    # Reparação
    rep_rel = {"disponivel": False, "estimativa": False, "problemas_antes": prob,
               "triangulos_antes": n0, "triangulos_previstos": n0, "ficaria_valida": False, "motivo": None}
    base_simplificacao = None
    if tem_problemas and n0 <= _MAX_TRIANGULOS_REPARAR:
        if n0 > _LIMITE_PREVIA_REPARAR:
            rep_rel.update({"disponivel": True, "estimativa": True,
                            "motivo": "Malha grande: a contagem final só é conhecida ao aplicar."})
        else:
            try:
                nova_rep, r_rep = reparar_malha(malha)
                rep_rel["motivo"] = r_rep.get("motivo")
                if nova_rep is not None:
                    rep_rel["disponivel"] = True
                    rep_rel["triangulos_previstos"] = len(nova_rep.triangulos)
                    rep_rel["ficaria_valida"] = bool(validar_malha(nova_rep).get("valida"))
                    base_simplificacao = nova_rep
                else:
                    rep_rel["motivo"] = r_rep.get("motivo") or "A reparação não conseguiu deixar a malha válida."
            except Exception:
                rep_rel["motivo"] = "A reparação falhou ao ser calculada; nada será alterado."
    elif tem_problemas:
        rep_rel["motivo"] = f"A malha tem {n0} triângulos, acima do limite de reparação de {_MAX_TRIANGULOS_REPARAR}."
    else:
        rep_rel["motivo"] = "A malha já está limpa: não há nada a reparar."
    rel["reparacao"] = rep_rel
    # Simplificação
    base = base_simplificacao if base_simplificacao is not None else malha
    base_valida = bool(validar_malha(base).get("valida"))
    simp = {"disponivel": False, "motivo": None, "precisa_reparar": False, "estimativa": False, "niveis": {}}
    if not base_valida:
        simp["motivo"] = ("A malha não é fechada e manifold; a simplificação só é feita em malhas válidas."
                          + (" Podes ativar a reparação antes de simplificar." if rep_rel["disponivel"] else ""))
        simp["precisa_reparar"] = bool(rep_rel["disponivel"])
    elif n0 > _MAX_TRIANGULOS_SIMPLIFICAR:
        simp["motivo"] = f"A malha tem {n0} triângulos, acima do limite de simplificação de {_MAX_TRIANGULOS_SIMPLIFICAR}."
    elif n0 < 24:
        simp["motivo"] = "A malha já é demasiado pequena para simplificar."
    else:
        estimar = n0 > _LIMITE_PREVIA_QEM
        simp["estimativa"] = estimar
        n_base = len(base.triangulos)
        algum = False
        for nivel, info in NIVEIS_SIMPLIFICACAO.items():
            alvo = max(12, int(round(n_base * info["alvo"])))
            item = {"rotulo": info["rotulo"], "alvo": info["alvo"], "descricao": info["descricao"],
                    "triangulos_antes": n_base, "triangulos_previstos": alvo, "disponivel": False, "motivo": None}
            if alvo >= n_base * 0.98:
                item["motivo"] = "A malha já é demasiado pequena para simplificar neste nível."
            elif estimar:
                item.update({"disponivel": True, "estimativa": True,
                             "motivo": "Estimativa pelo alvo do nível; a contagem final e o volume só são confirmados ao aplicar."})
                algum = True
            else:
                try:
                    nova, r_s = simplificar_malha(base, nivel)
                except Exception:
                    r_s, nova = {"motivo": "A simplificação falhou ao ser calculada."}, None
                if nova is not None:
                    item.update({"disponivel": True, "triangulos_previstos": len(nova.triangulos),
                                 "reducao_percent": r_s.get("reducao_percent"),
                                 "volume_ratio": r_s.get("volume_ratio")})
                    algum = True
                else:
                    item["motivo"] = r_s.get("motivo") or "Não foi possível simplificar neste nível."
            simp["niveis"][nivel] = item
        simp["disponivel"] = algum
        if not algum and not simp["motivo"]:
            simp["motivo"] = "Não foi possível simplificar com segurança em nenhum nível."
        if simp["disponivel"]:
            simp["precisa_reparar"] = bool(rel["reparacao"]["disponivel"])
    rel["simplificacao"] = simp
    return rel


def normalizar_reorganizacao(valor, previa: dict | None) -> dict:
    """Valida o pedido de reorganização por cor contra a pré-visualização."""
    if valor in (None, False):
        return {"reorganizar": False}
    if valor is not True:
        raise ErroPreparacao("reorganizacao-invalida", "A opção de reorganizar tabuleiros tem de ser verdadeira ou falsa.")
    reorg = previa.get("reorganizacao") if isinstance(previa, dict) else None
    total = reorg.get("total_tabuleiros") if isinstance(reorg, dict) else None
    if (not isinstance(reorg, dict) or not reorg.get("ok")
            or not isinstance(total, int) or total < 2):
        motivo = (reorg or {}).get("motivo") if isinstance(reorg, dict) else None
        raise ErroPreparacao("reorganizacao-nao-disponivel",
                             "A reorganização por cor não está disponível para este ficheiro. "
                             + str(motivo or "Nada foi alterado."))
    return {"reorganizar": True}


def aplicar_operacoes_membros(membros, *, operacoes: dict, reorganizar: bool = False,
                              mesa_mm=None, separacao_mm: float = SEPARACAO_SEGURA_MM,
                              margem_mm: float = MARGEM_MESA_MM,
                              config_final: dict | None = None) -> tuple[list | None, dict]:
    """Aplica reparação/simplificação e/ou reorganização a membros de um 3MF em memória.

    ``membros`` é a lista ``[(ZipInfo, bytes)]`` da cópia original. Devolve
    ``(novos_membros, relatorio)``. Em caso de erro levanta ``ErroPreparacao``;
    a cópia original nunca é alterada.
    """
    operacoes = operacoes if isinstance(operacoes, dict) else {}
    fazer_malha = bool(operacoes.get("reparar") or operacoes.get("simplificar"))
    reparar_pecas = operacoes.get("reparar_pecas") or []
    rel: dict = {"ok": True, "alterada": False, "malha": None, "reorganizacao": None}
    novos = list(membros)
    if reparar_pecas:
        novos, r_pecas = aplicar_reparacao_pecas_3mf(novos, list(reparar_pecas))
        rel["reparacao_pecas"] = r_pecas
        rel["malha"] = {
            "membro": None, "alterada": True,
            "reparacao": {"ok": True, "pecas_reparadas": len(r_pecas["pecas_reparadas"]),
                          "modo": "por_peca"},
            "antes": {"triangulos": r_pecas["antes"]["triangulos"]},
            "depois": {"triangulos": r_pecas["depois"]["triangulos"]},
            "volume_depois_mm3": None,
            "volume_antes_mm3": None,
        }
        rel["alterada"] = True
    if fazer_malha:
        nomes = {info.filename for info, _d in membros}
        membros_info = {info.filename: info for info, _d in membros}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zw:
            for info, dados in membros:
                zw.writestr(info, dados)
        buf.seek(0)
        with zipfile.ZipFile(buf) as z:
            membro, motivo = _e_malha_simples(z, nomes, membros_info)
        if membro is None:
            raise ErroPreparacao("malha-3mf-nao-simples", "A reparação/simplificação não é possível neste 3MF: " + str(motivo or "malha não é simples.") + " Nada foi alterado.")
        malha = malha_de_3mf_simples(membros, membro)
        nova, r = aplicar_malha(malha, operacoes)
        rel["malha"] = {"membro": membro, **r}
        if r.get("alterada"):
            novos = reescrever_malha_3mf_simples(novos, membro, nova)
            rel["alterada"] = True
    if reorganizar:
        r_org_novos, r_org = _reorganizar_em_memoria(novos, mesa_mm=mesa_mm, separacao_mm=separacao_mm,
                                                      margem_mm=margem_mm, config_final=config_final)
        rel["reorganizacao"] = r_org
        if not r_org.get("ok") or r_org_novos is None:
            raise ErroPreparacao("reorganizacao-falhou",
                                 "A reorganização por cor não foi possível: " + str(r_org.get("motivo") or "sem alteração.") + " Nada foi alterado.")
        novos = r_org_novos
        rel["alterada"] = True
    return novos, rel


def aplicar_operacoes_stl(origem: str | Path, destino: str | Path, operacoes: dict) -> dict:
    """Aplica reparação/simplificação a um STL e escreve uma cópia nova."""
    from .malha import escrever_stl, ler_stl
    origem = Path(origem)
    destino = Path(destino)
    if origem.resolve() == destino.resolve():
        raise ErroPreparacao("destino-igual-origem", "A reparação/simplificação nunca escreve por cima do ficheiro original.")
    malha = ler_stl(origem)
    nova, r = aplicar_malha(malha, operacoes)
    r["origem"] = str(origem)
    r["destino"] = str(destino)
    r["ficheiro"] = str(destino)
    if r.get("alterada"):
        escrever_stl(nova, destino)
    return r


def normalizar_operacoes(operacoes, previa: dict | None) -> dict:
    """Valida as operações de malha pedidas contra a pré-visualização; falha fechado."""
    if operacoes is None:
        return {"reparar": False, "simplificar": None}
    if not isinstance(operacoes, dict):
        raise ErroPreparacao("operacoes-malha-invalidas", "As operações de malha têm de ser um objeto.")
    entrada = operacoes
    reparar = entrada.get("reparar")
    if reparar not in (None, False, True):
        raise ErroPreparacao("operacoes-malha-invalidas", "A opção de reparação tem de ser verdadeira ou falsa.")
    reparar = reparar is True
    pecas = entrada.get("reparar_pecas")
    if pecas is None:
        pecas = []
    elif not isinstance(pecas, (list, tuple)):
        raise ErroPreparacao("operacoes-malha-invalidas", "A lista de peças a reparar tem de ser uma lista de identificadores.")
    else:
        limpas = []
        for x in pecas:
            if not isinstance(x, str) or not x.strip() or len(x) > 400:
                raise ErroPreparacao("reparacao-pecas-invalida", "A lista de peças a reparar contém um identificador inválido. Nada foi alterado.")
            if x not in limpas:
                limpas.append(x)
        pecas = limpas
    if pecas and (reparar or str(entrada.get("simplificar") or "").strip()):
        raise ErroPreparacao("operacoes-malha-invalidas",
                             "Escolhe a reparação por peça (reparar_pecas) ou a reparação/simplificação simples, não ambas. Nada foi alterado.")
    if pecas:
        previa = previa if isinstance(previa, dict) else {}
        rp = previa.get("reparacao_pecas") if isinstance(previa.get("reparacao_pecas"), dict) else {}
        lista = rp.get("pecas") if isinstance(rp.get("pecas"), list) else []
        por_id = {p.get("id"): p for p in lista if isinstance(p, dict)}
        for id_peca in pecas:
            p = por_id.get(id_peca)
            if p is None:
                raise ErroPreparacao("reparacao-pecas-desconhecida",
                                     f"A peça {id_peca!r} não existe neste 3MF. Nada foi alterado.")
            if not p.get("elegivel"):
                raise _erro_reparacao_local(
                    "reparacao-pecas-nao-elegivel",
                    f"A peça {p.get('nome') or p.get('objeto')} não pode ser reparada com segurança: "
                    + str(p.get("nao_elegivel_motivo") or "não é elegível") + ". Nada foi alterado.",
                    p, motivo=str(p.get("nao_elegivel_motivo") or "não é elegível"))
            if not p.get("tem_problemas"):
                raise ErroPreparacao("reparacao-pecas-sem-defeito",
                                     f"A peça {p.get('nome') or p.get('objeto')} não tem defeitos de malha a reparar. Nada foi alterado.")
        return {"reparar": False, "simplificar": None, "reparar_pecas": list(pecas)}
    nivel = entrada.get("simplificar")
    if nivel in (None, False, ""):
        nivel = None
    else:
        nivel = str(nivel).strip().lower()
        if nivel not in NIVEIS_SIMPLIFICACAO:
            raise ErroPreparacao("simplificacao-invalida", "Nível de simplificação desconhecido. Usa Alta, Equilibrada ou Leve.")
    if not reparar and nivel is None:
        return {"reparar": False, "simplificar": None}
    previa = previa if isinstance(previa, dict) else {}
    if reparar:
        rep = previa.get("reparacao") if isinstance(previa.get("reparacao"), dict) else {}
        if not rep.get("disponivel"):
            raise ErroPreparacao("reparacao-nao-disponivel",
                                 "A reparação não está disponível para este ficheiro. "
                                 + str(rep.get("motivo") or "Nada foi alterado."))
    if nivel is not None:
        simp = previa.get("simplificacao") if isinstance(previa.get("simplificacao"), dict) else {}
        if not simp.get("disponivel"):
            raise ErroPreparacao("simplificacao-nao-disponivel",
                                 "A simplificação não está disponível para este ficheiro. "
                                 + str(simp.get("motivo") or "Nada foi alterado."))
        if simp.get("precisa_reparar") and not reparar and not bool((previa.get("malha") or {}).get("valida")):
            raise ErroPreparacao("reparacao-necessaria",
                                 "A malha não é válida: ativa primeiro a reparação e só depois a simplificação. Nada foi alterado.")
        item = (simp.get("niveis") or {}).get(nivel) if isinstance(simp.get("niveis"), dict) else None
        if not isinstance(item, dict) or not item.get("disponivel"):
            raise ErroPreparacao("simplificacao-nao-disponivel",
                                 "O nível de simplificação pedido não está disponível para este ficheiro. Nada foi alterado.")
    return {"reparar": reparar, "simplificar": nivel}


def aplicar_malha(malha: Malha, operacoes: dict) -> tuple[Malha, dict]:
    """Aplica reparação e/ou simplificação em memória, falhando fechado."""
    rel: dict = {"alterada": False, "reparacao": None, "simplificacao": None}
    nova = malha
    if operacoes.get("reparar"):
        candidata, r_rep = reparar_malha(nova)
        rel["reparacao"] = r_rep
        if candidata is None:
            if not r_rep.get("limpa"):
                raise _erro_reparacao_local(
                    "reparacao-falhou",
                    r_rep.get("motivo") or "A reparação falhou; nada foi alterado.",
                    None, operacao="reparar")
        else:
            nova = candidata
    if operacoes.get("simplificar"):
        candidata, r_s = simplificar_malha(nova, str(operacoes["simplificar"]))
        rel["simplificacao"] = r_s
        if candidata is None:
            raise ErroPreparacao("simplificacao-falhou", r_s.get("motivo") or "A simplificação falhou; nada foi alterado.")
        nova = candidata
    rel["alterada"] = nova is not malha
    rel["antes"] = {"triangulos": len(malha.triangulos), "vertices": len(malha.vertices)}
    rel["depois"] = {"triangulos": len(nova.triangulos), "vertices": len(nova.vertices)}
    rel["volume_antes_mm3"] = round(abs(volume_assinado(malha)), 3)
    rel["volume_depois_mm3"] = round(abs(volume_assinado(nova)), 3)
    return nova, rel


def auditar_reorganizacao(caminho: str | Path, esperado: dict | None) -> dict:
    """Confere que o 3MF reorganizado tem os tabuleiros/cores esperados."""
    esperado = esperado if isinstance(esperado, dict) else {}
    try:
        membros = _ler_membros_zip(caminho)
        nomes = {info.filename for info, _d in membros}
        membros_info = {info.filename: info for info, _d in membros}
        if "3D/3dmodel.model" not in nomes or "Metadata/model_settings.config" not in nomes:
            return {"ok": False, "erros": ["O 3MF reorganizado não tem o modelo principal ou os metadados de placas."]}
        z_buf = io.BytesIO()
        with zipfile.ZipFile(z_buf, "w", zipfile.ZIP_DEFLATED) as zw:
            for info, dados in membros:
                zw.writestr(info, dados)
        z_buf.seek(0)
        with zipfile.ZipFile(z_buf) as z:
            objetos, builds = _ler_modelos(z, membros_info)
            ms = leitura.ler_xml_membro(z, membros_info["Metadata/model_settings.config"])
            try:
                cfg = json.loads(z.read("Metadata/project_settings.config").decode("utf-8-sig")) if "Metadata/project_settings.config" in membros_info else {}
            except Exception:
                cfg = {}
        cores = cfg.get("filament_colour") if isinstance(cfg, dict) else []
        if isinstance(cores, str):
            cores = [cores]
        cores = cores or []
        extr: dict[str, int] = {}
        for obj in ms.findall("object"):
            oid = str(obj.get("id") or "")
            e = None
            # Cor base do objeto: o extrusor do próprio objeto tem prioridade;
            # só na ausência dele se lê o da primeira parte. Um objeto com
            # partes de vários extrusores continua a pertencer ao tabuleiro da
            # sua cor base (a torre é que o marca como multicor).
            for m in obj.findall("metadata"):
                if str(m.get("key") or "").lower() == "extruder":
                    try:
                        e = int(str(m.get("value") or "1"))
                    except ValueError:
                        e = 1
                    break
            if e is None:
                for part in obj.findall("part"):
                    for m in part.findall("metadata"):
                        if str(m.get("key") or "").lower() == "extruder":
                            try:
                                e = int(str(m.get("value") or "1"))
                            except ValueError:
                                e = 1
                            break
                    if e is not None:
                        break
            e = e or 1
            extr[oid] = e or 1
        vistas: dict[int, dict] = {}
        for p in ms.findall("plate"):
            pid = None
            for m in p.findall("metadata"):
                if str(m.get("key") or "") == "plater_id":
                    try:
                        pid = int(str(m.get("value")))
                    except ValueError:
                        pid = None
            if pid is None:
                continue
            inst_pares = []
            for mi in p.findall("model_instance"):
                oid_mi = inst_mi = None
                for m in mi.findall("metadata"):
                    if str(m.get("key") or "") == "object_id":
                        oid_mi = str(m.get("value"))
                    elif str(m.get("key") or "") == "instance_id":
                        inst_mi = str(m.get("value") or "0")
                if oid_mi is not None:
                    inst_pares.append((oid_mi, inst_mi or "0"))
            ids = [o for o, _i in inst_pares]
            exts = {extr.get(oid, 1) for oid in ids}
            vistas[pid] = {"plater_id": pid, "objetos": len(ids), "extrusores": sorted(exts),
                           "ids": ids, "pares": inst_pares}
        errores = []
        tab_esp = esperado.get("tabuleiros") if isinstance(esperado.get("tabuleiros"), list) else []
        # Posição real de cada tabuleiro (OrcaSlicer/BambuStudio): os objetos
        # estão na grelha global (origem do tabuleiro = col * mesa*1.2,
        # -row * mesa*1.2) e a caixa de cada peça tem de caber dentro do
        # retângulo [origem, origem+mesa] do seu tabuleiro.
        largura, altura, _origem = _leitura_mesa(cfg if isinstance(cfg, dict) else {})
        n_plates = len(vistas)
        colunas = int(math.ceil(math.sqrt(max(1, n_plates))))
        if largura and altura and n_plates:
            # Mapa por object_id -> placas onde aparece e instance_ids dessas placas.
            por_oid_placas: dict[str, set[int]] = {}
            for pid, v in vistas.items():
                for (oid, _inst) in v.get("pares") or []:
                    por_oid_placas.setdefault(str(oid), set()).add(pid)
            for pid, v in sorted(vistas.items()):
                k = pid - 1
                col = k % colunas
                row = k // colunas
                ox = col * largura * 1.2
                oy = -row * altura * 1.2
                pares_placa = set(v.get("pares") or [])
                inst_da_placa = {str(inst) for (_o, inst) in pares_placa}
                caixa = None
                ocorrencias: dict[str, int] = {}
                for idx, (oid, mt) in enumerate(builds.get("3D/3dmodel.model") or []):
                    k_oc = ocorrencias.get(str(oid), 0)
                    ocorrencias[str(oid)] = k_oc + 1
                    oid_s = str(oid)
                    placas_oid = por_oid_placas.get(oid_s) or set()
                    if len(placas_oid) == 1:
                        if pid not in placas_oid:
                            continue
                    else:
                        # Mesmo objeto repetido em várias placas: a ocorrência k
                        # corresponde ao instance_id k (numeração sequencial das
                        # instâncias no build).
                        if str(k_oc) not in inst_da_placa:
                            continue
                    b = _bbox_objeto(objetos, nomes, "3D/3dmodel.model", str(oid), mt)
                    if b is None:
                        continue
                    if caixa is None:
                        caixa = [b[0][0], b[0][1], b[1][0], b[1][1]]
                    else:
                        caixa = [min(caixa[0], b[0][0]), min(caixa[1], b[0][1]),
                                 max(caixa[2], b[1][0]), max(caixa[3], b[1][1])]
                if caixa is None:
                    continue
                tol = 1e-3
                if (caixa[0] < ox - tol or caixa[1] < oy - tol
                        or caixa[2] > ox + largura + tol or caixa[3] > oy + altura + tol):
                    errores.append(
                        f"O tabuleiro {pid} tem peças fora da área útil "
                        f"(caixa X=[{caixa[0]:.1f},{caixa[2]:.1f}] Y=[{caixa[1]:.1f},{caixa[3]:.1f}], "
                        f"esperado X=[{ox:.1f},{ox + largura:.1f}] Y=[{oy:.1f},{oy + altura:.1f}]).")
                v["caixa_global_mm"] = [round(x, 2) for x in caixa]
                v["origem_mm"] = [round(ox, 2), round(oy, 2)]
        if len(vistas) != len(tab_esp):
            errores.append(f"O 3MF reorganizado tem {len(vistas)} tabuleiro(s); eram esperados {len(tab_esp)}.")
        for t in tab_esp:
            pid = t.get("plater_id")
            v = vistas.get(pid)
            if v is None:
                errores.append(f"Falta o tabuleiro {pid} no 3MF reorganizado.")
                continue
            if v["objetos"] != t.get("objetos"):
                errores.append(f"O tabuleiro {pid} tem {v['objetos']} objeto(s); eram esperados {t.get('objetos')}.")
            if v["extrusores"] and v["extrusores"] != [int(t.get("cor_indice"))]:
                errores.append(f"O tabuleiro {pid} mistura cores ({v['extrusores']}); era esperada uma só cor.")
        total_itens = sum(len(v) for v in builds.values())
        if isinstance(esperado.get("objetos"), int) and total_itens != esperado["objetos"]:
            errores.append(f"O 3MF reorganizado tem {total_itens} item(ns) de impressão; eram esperados {esperado['objetos']}.")
        return {"ok": not errores, "erros": errores, "tabuleiros_encontrados": len(vistas)}
    except Exception as e:
        return {"ok": False, "erros": [f"Não foi possível auditar a reorganização ({type(e).__name__})."]}
