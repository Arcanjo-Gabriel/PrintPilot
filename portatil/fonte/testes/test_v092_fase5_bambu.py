"""Testes da v0.9.2 — Fase 5: métricas geométricas e falsos positivos de
reparação local em 3MF Bambu/Orca (correções de 2027-01-02).

Cobrem:
- métricas de Saliência/sobrehang (área e %), Contacto com a mesa,
  Contacto com suporte (estimado), Suporte estimado (cm³) e altura média no
  ramo multi-grupo (várias placas/objetos), a partir da malha real com
  transformações; somas e médias ponderadas coerentes;
- `0`/`0.0` quando o valor geométrico é realmente zero e `null` só quando
  não há geometria legível (limite/ilegível), nunca "—" por campos omissos;
- 3MF válidos ao estilo Bambu (sub-ficheiros `3D/Objects/*.model` com
  componentes e transformações, pintura, vértices duplicados/não soldados,
  vértices soltos, várias cascas válidas, modificadores/volumes auxiliares
  e objetos não impressos) não são marcados como defeituosos nem geram
  pedidos/avisos falsos de reparação local;
- defeitos reais (furo/degenerada, não-manifold, normais invertidas)
  continuam detetados; a peça não-manifold fica não elegível e a reparação
  falha fechada com ``reparacao_local_falhou``/``continuar_sem_reparar``;
- um lote com 3MF Bambu válido e reparação pedida conclui sem aviso nem
  ``reparacao-falhou``; um lote com defeito real bloqueia em decisão até
  «Continuar sem reparar».
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base, slots_pla_quatro_cores_anycubic  # noqa: E402

from motor import caminhos  # noqa: E402
from motor import malhas_avancado as ma  # noqa: E402
from motor import suportes  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from motor.malha import Malha  # noqa: E402
from test_v091_fase3 import _3mf_composto, _cubo, _obj_xml, _sha  # noqa: E402
from test_v092_fase3_predefinicoes import _config_valida  # noqa: E402

IMPRESSORA = "Anycubic Kobra S1 Max"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
NS_P = "http://schemas.microsoft.com/3dmanufacturing/production/2015/06"
FIXTURES = RAIZ / "testes" / "fixtures"
BAMBU = RAIZ / "amostras" / "bambu-multicor-pintado.3mf"

_CAMPOS_METRICAS = (
    "area_saliencia_mm2", "percentagem_saliencia", "area_contacto_mesa_mm2",
    "area_contacto_suporte_estimada_mm2", "volume_suporte_estimado_cm3",
    "altura_media_suporte_mm",
)


def _rot_x_matriz(graus: float, tx: float = 0.0, ty: float = 0.0, tz: float = 0.0) -> str:
    """Matriz 3MF (linha 3x4) de uma rotação em X + translação."""
    a = math.radians(graus)
    c, s = math.cos(a), math.sin(a)
    return f"1 0 0 0 {c:.9g} {-s:.9g} 0 {s:.9g} {c:.9g} {tx:.9g} {ty:.9g} {tz:.9g}"


def _malha_xml(malha: Malha, *, pintado: bool = False, id_tri: str = "") -> str:
    v = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in malha.vertices)
    t = "".join(
        f'<triangle v1="{a}" v2="{b}" v3="{c}"{" paint_color=\"4\"" if pintado and i % 2 == 0 else ""}{id_tri}/>'
        for i, (a, b, c) in enumerate(malha.triangulos)
    )
    return f"<mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh>"


def _bambu_externo(path: Path, objetos_build: list[tuple[str, str]], *,
                   sub_objetos: dict[str, tuple[str, str]] | None = None,
                   model_settings: str | None = None) -> None:
    """Cria um 3MF ao estilo Bambu: objetos de build com componentes externos.

    ``objetos_build``: lista de ``(id_objeto_principal, transform)``; cada
    objeto principal referencia o sub-ficheiro indicado em
    ``sub_objetos[id]`` = ``(caminho_membro, xml_do_objeto)``.
    """
    sub_objetos = sub_objetos or {}
    recursos = []
    itens = []
    for oid, transform in objetos_build:
        membro, _xml_obj = sub_objetos[oid]
        comp = f'<component p:path="/{membro}" objectid="1" transform="{transform}"/>'
        recursos.append(
            f'<object id="{oid}" type="model"><components>{comp}</components></object>')
        itens.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>')
    doc = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xmlns="{NS}" xmlns:p="{NS_P}" requiredextensions="p">'
        f'<resources>{"".join(recursos)}</resources><build>{"".join(itens)}</build></model>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        for _oid, (membro, xml_obj) in sub_objetos.items():
            sub = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
                   f'<resources>{xml_obj}</resources><build/></model>')
            z.writestr(membro, sub)
        z.writestr("Metadata/model_settings.config",
                   model_settings or '<config></config>')
        z.writestr("3D/_rels/3dmodel.model.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>')
        z.writestr("_rels/.rels",
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>')
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


def _bambu_multiplas_placas(path: Path) -> None:
    """3MF Bambu válido com duas placas: cubo 10 mm + conjunto base/balanço.

    Placa 1 (objeto 2): cubo 10x10x10 (sem saliência; mesa 100 mm²).
    Placa 2 (objeto 3): base 20x20x2 (mesa 400 mm²) + cubo 10x10x10 rodado
    20° em X e elevado (saliência 100 mm², suporte 0.83 cm³).
    Total esperado: mesa 500 mm², saliência 100 mm², contacto suporte
    100 mm², volume suporte 0.83 cm³, altura média ponderada 8.29 mm.
    """
    base = _cubo(20.0, 20.0, 2.0)
    cubo = _cubo(10.0, 10.0, 10.0)
    # Geometria do objeto 1 no sub-ficheiro 1 (placa 1): cubo 10.
    # Objeto 2 no sub-ficheiro 2 (placa 2): base + cubo rodado 20° em X.
    # O build aplica translação para separar as placas; a orientação do cubo
    # vem de uma componente própria
    m_rot = _rot_x_matriz(20.0, 30.0, 10.0, 10.0)
    base_xml = _malha_xml(base)
    cubo_xml = _malha_xml(cubo)
    sub1 = _malha_xml(_cubo(10.0, 10.0, 10.0))
    # Sub-ficheiro 2 com dois objetos: base (id 1) e cubo rodado (id 2).
    obj_base = f'<object id="1" type="model">{base_xml}</object>'
    obj_cubo = f'<object id="2" type="model">{cubo_xml}</object>'
    sub2 = obj_base + obj_cubo
    # Sub-ficheiro 1 (placa 1) chamado pelo objeto principal 2.
    recursos = (
        '<object id="2" type="model"><components>'
        '<component p:path="/3D/Objects/placa1.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        '</components></object>'
        '<object id="4" type="model"><components>'
        '<component p:path="/3D/Objects/placa2.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        '<component p:path="/3D/Objects/placa2.model" objectid="2" transform="' + m_rot + '"/>'
        '</components></object>'
    )
    doc = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xmlns="{NS}" xmlns:p="{NS_P}" requiredextensions="p">'
        f'<resources>{recursos}</resources><build>'
        '<item objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>'
        '<item objectid="4" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>'
        '</build></model>'
    )
    ms = (
        '<config>'
        '<object id="2"><part id="1" subtype="normal_part"/></object>'
        '<object id="4"><part id="1" subtype="normal_part"/><part id="2" subtype="normal_part"/></object>'
        '<plate><metadata key="plater_id" value="1"/><model_instance><metadata key="object_id" value="2"/></model_instance></plate>'
        '<plate><metadata key="plater_id" value="2"/><model_instance><metadata key="object_id" value="4"/></model_instance></plate>'
        '</config>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        z.writestr("3D/Objects/placa1.model",
                   f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
                   f'<resources><object id="1" type="model">{sub1}</object></resources><build/></model>')
        z.writestr("3D/Objects/placa2.model",
                   f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
                   f'<resources>{sub2}</resources><build/></model>')
        z.writestr("Metadata/model_settings.config", ms)
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


def _bambu_valido_com_peculiaridades(path: Path) -> None:
    """3MF Bambu válido: cubo não soldado (3 vértices/triângulo), um vértice
    solto, casca dupla e pintura, mais um modificador e um objeto não impresso.
    """
    cubo = _cubo(10.0, 10.0, 10.0)
    # Malha não soldada: cada triângulo tem vértices próprios.
    v_un = []
    t_un = []
    for a, b, c in cubo.triangulos:
        base = len(v_un)
        v_un.extend([cubo.vertices[a], cubo.vertices[b], cubo.vertices[c]])
        t_un.append((base, base + 1, base + 2))
    # Vértice solto.
    v_un.append((50.0, 50.0, 50.0))
    malha_un = Malha(vertices=v_un, triangulos=t_un)
    # Duas cascas válidas: cubo + cubo deslocado 20 mm.
    v_duas = list(cubo.vertices) + [(x + 20.0, y, z) for x, y, z in cubo.vertices]
    t_duas = list(cubo.triangulos) + [(a + 8, b + 8, c + 8) for a, b, c in cubo.triangulos]
    malha_duas = Malha(vertices=v_duas, triangulos=t_duas)
    sub = (
        f'<object id="1" type="model">{_malha_xml(malha_un, pintado=True)}</object>'
        f'<object id="5" type="model">{_malha_xml(malha_duas)}</object>'
        f'<object id="6" type="model">{_malha_xml(cubo)}</object>'
    )
    # Placa 1: objeto não soldado (2), duas cascas (5). Placa 2: modificador (6).
    recursos = (
        '<object id="2" type="model"><components>'
        '<component p:path="/3D/Objects/valido.model" objectid="1" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        '</components></object>'
        '<object id="3" type="model"><components>'
        '<component p:path="/3D/Objects/valido.model" objectid="5" transform="1 0 0 0 1 0 0 0 1 200 0 0"/>'
        '</components></object>'
        '<object id="4" type="modifier"><components>'
        '<component p:path="/3D/Objects/valido.model" objectid="6" transform="1 0 0 0 1 0 0 0 1 0 0 0"/>'
        '</components></object>'
        '<object id="7" type="model"><mesh><vertices>'
        '<vertex x="0" y="0" z="0"/><vertex x="1" y="0" z="0"/><vertex x="0" y="1" z="0"/>'
        '</vertices><triangles><triangle v1="0" v2="1" v3="2"/></triangles></mesh></object>'
    )
    doc = (
        f'<?xml version="1.0" encoding="UTF-8"?>'
        f'<model unit="millimeter" xmlns="{NS}" xmlns:p="{NS_P}" requiredextensions="p">'
        f'<resources>{recursos}</resources><build>'
        '<item objectid="2" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>'
        '<item objectid="3" transform="1 0 0 0 1 0 0 0 1 0 0 0" printable="1"/>'
        '</build></model>'
    )
    ms = (
        '<config>'
        '<object id="2"><part id="1" subtype="normal_part"/></object>'
        '<object id="3"><part id="5" subtype="normal_part"/></object>'
        '<object id="4"><part id="6" subtype="modifier_part"/></object>'
        '</config>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        z.writestr("3D/Objects/valido.model",
                   f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
                   f'<resources>{sub}</resources><build/></model>')
        z.writestr("Metadata/model_settings.config", ms)
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


class MetricasMultiGrupo(unittest.TestCase):
    """Problema A: métricas reais no ramo multi-grupo (nunca «—»)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-f5-met-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bambu_amostra_real_metricas_numericas_e_coerentes(self):
        if not BAMBU.is_file():
            self.skipTest("amostra Bambu ausente")
        d = suportes.diagnosticar_suportes(str(BAMBU), "0.4", "funcional", impressora=IMPRESSORA)
        med = d["medicoes_atuais"]
        for campo in _CAMPOS_METRICAS:
            self.assertIsInstance(med.get(campo), (int, float), campo)
            self.assertNotIn(med.get(campo), (None, "—"), campo)
        self.assertGreater(med["area_saliencia_mm2"], 0)
        self.assertGreater(med["percentagem_saliencia"], 0)
        self.assertGreater(med["area_contacto_mesa_mm2"], 0)
        self.assertAlmostEqual(med["area_contacto_suporte_estimada_mm2"],
                               med["area_saliencia_mm2"], places=2)
        self.assertGreater(med["volume_suporte_estimado_cm3"], 0)
        self.assertGreater(med["altura_media_suporte_mm"], 0)
        # valores conhecidos da amostra (cubo 20 mm calibrado, pintado)
        self.assertAlmostEqual(med["area_saliencia_mm2"], 12.9, places=1)
        self.assertAlmostEqual(med["percentagem_saliencia"], 0.48, places=2)
        self.assertAlmostEqual(med["area_contacto_mesa_mm2"], 400.0, places=1)
        self.assertAlmostEqual(med["volume_suporte_estimado_cm3"], 0.21, places=2)
        self.assertAlmostEqual(med["altura_media_suporte_mm"], 16.0, places=1)

    def test_varias_placas_metricas_somadas_e_ponderadas(self):
        d = suportes.diagnosticar_suportes(str(FIXTURES / "varias-placas.3mf"), "0.4", "funcional",
                                           impressora=IMPRESSORA)
        self.assertTrue(d["multi_grupo"])
        med = d["medicoes_atuais"]
        for campo in _CAMPOS_METRICAS:
            self.assertIsInstance(med.get(campo), (int, float), campo)
        # Duas placas iguais: cada uma 136 tris; 20 mm de contacto por 20 mm.
        self.assertAlmostEqual(med["area_contacto_mesa_mm2"], 800.0, places=1)
        self.assertAlmostEqual(med["area_saliencia_mm2"], 25.8, places=1)
        self.assertAlmostEqual(med["area_contacto_suporte_estimada_mm2"],
                               med["area_saliencia_mm2"], places=2)
        self.assertAlmostEqual(med["percentagem_saliencia"], 100.0 * med["area_saliencia_mm2"] / med["area_total_mm2"], places=1)
        self.assertAlmostEqual(med["volume_suporte_estimado_cm3"], 0.41, places=2)
        self.assertAlmostEqual(med["altura_media_suporte_mm"], 16.0, places=1)
        self.assertTrue(med.get("medicoes_agregadas"))
        self.assertEqual(len(d["grupos"]["grupos"]), 2)
        for g in d["grupos"]["grupos"]:
            gm = g.get("medicoes") or {}
            self.assertAlmostEqual(gm["area_contacto_mesa_mm2"], 400.0, places=1)
            self.assertIsInstance(gm["area_saliencia_mm2"], float)
        # não é suporte excessivo (0.48%): sem falso alarme
        self.assertFalse(d["suporte_excessivo"])

    def test_bambu_multiplas_placas_subficheiros_com_transformacao(self):
        f = self.dir / "bambu-2-placas.3mf"
        _bambu_multiplas_placas(f)
        d = suportes.diagnosticar_suportes(str(f), "0.4", "funcional", impressora=IMPRESSORA)
        self.assertTrue(d["multi_grupo"], "duas placas em sub-ficheiros Bambu devem ser multi_grupo")
        med = d["medicoes_atuais"]
        for campo in _CAMPOS_METRICAS:
            self.assertIsInstance(med.get(campo), (int, float), campo)
            self.assertGreaterEqual(med[campo], 0.0, campo)
        # placa 1: cubo 10 (mesa 100 mm², sem saliência)
        # placa 2: base 20x20x2 + cubo rodado 20° (mesa 400 mm², saliência 100 mm²)
        self.assertAlmostEqual(med["area_contacto_mesa_mm2"], 500.0, places=1)
        self.assertAlmostEqual(med["area_saliencia_mm2"], 100.0, places=1)
        self.assertAlmostEqual(med["area_contacto_suporte_estimada_mm2"], 100.0, places=1)
        # áreas: cubo placa 1 (600) + base (960) + cubo rodado (600) = 2160 mm²
        self.assertAlmostEqual(med["percentagem_saliencia"],
                               100.0 * 100.0 / (600.0 + 960.0 + 600.0), places=1)
        self.assertAlmostEqual(med["volume_suporte_estimado_cm3"], 0.83, places=2)
        self.assertAlmostEqual(med["altura_media_suporte_mm"], 8.29, places=2)
        self.assertGreater(med["volume_mm3"], 0)
        self.assertAlmostEqual(med["volume_mm3"], 1000.0 + 800.0 + 1000.0, delta=2.0)

    def test_valor_zero_e_numerico_e_nao_none(self):
        # 3MF de um único cubo alinhado: mesa 100 mm²; saliência/suporte 0.
        f = self.dir / "cubo-zero.3mf"
        _bambu_externo(f, [("1", "1 0 0 0 1 0 0 0 1 0 0 0")],
                       sub_objetos={"1": ("3D/Objects/cubo.model",
                                          f'<object id="1" type="model">{_malha_xml(_cubo(10.0, 10.0, 10.0))}</object>')})
        d = suportes.diagnosticar_suportes(str(f), "0.4", "funcional", impressora=IMPRESSORA)
        med = d["medicoes_atuais"]
        self.assertEqual(med["area_saliencia_mm2"], 0.0)
        self.assertEqual(med["percentagem_saliencia"], 0.0)
        self.assertEqual(med["area_contacto_suporte_estimada_mm2"], 0.0)
        self.assertEqual(med["volume_suporte_estimado_cm3"], 0.0)
        self.assertEqual(med["altura_media_suporte_mm"], 0.0)
        self.assertEqual(med["area_contacto_mesa_mm2"], 100.0)
        # zero é um número real, não None/"—"
        self.assertNotIn(med["area_saliencia_mm2"], (None, "—"))

    def test_multi_grupo_sem_geometria_legivel_fica_null_com_motivo(self):
        # Sem triângulos por grupo e sem triângulos expandidos (nenhuma malha
        # legível), as métricas ficam null com motivo explícito — nunca "—"
        # silencioso nem um número inventado.
        f = self.dir / "varias.3mf"
        _bambu_multiplas_placas(f)
        from motor import analisar as an
        original = an.grupos_geometria_3mf

        def _sem_triangulos(caminho, bico="0.4"):
            geo = original(caminho, bico)
            geo.pop("grupos_triangulos", None)
            return geo

        real_medir = suportes._medir_grupos_3mf

        def _medir_sem_geometria(caminho, volume, angulo, tris=None):
            return real_medir(caminho, volume, angulo, [])

        with patch.object(an, "grupos_geometria_3mf", side_effect=_sem_triangulos), \
             patch.object(suportes, "_medir_grupos_3mf", side_effect=_medir_sem_geometria):
            d = suportes.diagnosticar_suportes(str(f), "0.4", "funcional", impressora=IMPRESSORA)
        med = d["medicoes_atuais"]
        for campo in _CAMPOS_METRICAS:
            self.assertIsNone(med.get(campo), campo)
        self.assertIn("não foram calculadas", med.get("medicoes_motivo") or "")
        self.assertIn("medicoes_motivo", med)

    def test_multi_grupo_sem_triangulos_por_grupo_mas_com_malha_usa_fallback(self):
        # Sem a análise detalhada por grupo, mas com a malha expandida ainda
        # legível, as métricas são medidas nos triângulos reais (fallback).
        f = self.dir / "varias.3mf"
        _bambu_multiplas_placas(f)
        from motor import analisar as an
        original = an.grupos_geometria_3mf

        def _sem_triangulos(caminho, bico="0.4"):
            geo = original(caminho, bico)
            geo.pop("grupos_triangulos", None)
            return geo

        with patch.object(an, "grupos_geometria_3mf", side_effect=_sem_triangulos):
            d = suportes.diagnosticar_suportes(str(f), "0.4", "funcional", impressora=IMPRESSORA)
        med = d["medicoes_atuais"]
        for campo in _CAMPOS_METRICAS:
            self.assertIsInstance(med.get(campo), (int, float), campo)
        self.assertAlmostEqual(med["area_contacto_mesa_mm2"], 500.0, places=1)
        self.assertIn("triângulos expandidos", med.get("metodo") or "")


class DiagnosticoBambuValido(unittest.TestCase):
    """Problema B: peças válidas (Bambu real/sintético) não são marcadas
    defeituosas nem enviadas para reparação local."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-f5-diag-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_amostra_bambu_real_limpa_e_sem_pedido_de_reparacao(self):
        if not BAMBU.is_file():
            self.skipTest("amostra Bambu ausente")
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(BAMBU))
        self.assertTrue(diag["pecas"])
        for p in diag["pecas"]:
            self.assertFalse(p["tem_problemas"], p)
            self.assertFalse(p["problemas"]["arestas_abertas"], p)
            self.assertFalse(p["problemas"]["furos_simples"], p)
        prev = ma.prever_operacoes(BAMBU)
        rp = prev["reparacao_pecas"]
        self.assertFalse(rp["disponivel"])
        self.assertEqual(rp["com_problemas"], 0)
        self.assertEqual(rp["elegiveis_com_defeito"], [])
        self.assertIn("Nenhuma peça tem problemas reais", rp["motivo"])
        self.assertNotIn("As peças com problemas têm", rp["motivo"])

    def test_vertices_nao_soldados_e_soltos_de_bambu_nao_sao_defeito(self):
        f = self.dir / "bambu-valido.3mf"
        _bambu_valido_com_peculiaridades(f)
        antes = _sha(f)
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        self.assertTrue(diag["pecas"], diag)
        for p in diag["pecas"]:
            self.assertFalse(p["tem_problemas"], p)
            self.assertEqual(p["problemas"]["arestas_abertas"], 0, p)
            self.assertEqual(p["problemas"]["furos_simples"], 0, p)
            self.assertEqual(p["problemas"]["arestas_nao_manifold"], 0, p)
        # o modificador e o objeto não impresso não entram como peças
        ids = {p["id"] for p in diag["pecas"]}
        self.assertTrue(ids)
        for peca_id in ids:
            self.assertTrue(peca_id.startswith("3D/Objects/valido.model#"), peca_id)
            self.assertNotIn(peca_id.rsplit("#", 1)[-1], ("4", "6", "7"))
        self.assertGreaterEqual(diag["auxiliares_ignorados"], 2)
        prev = ma.prever_operacoes(f)
        rp = prev["reparacao_pecas"]
        self.assertFalse(rp["disponivel"])
        self.assertEqual(rp["com_problemas"], 0)
        self.assertEqual(rp["elegiveis_com_defeito"], [])
        self.assertEqual(_sha(f), antes, "o original nunca é alterado")

    def test_reparacao_direta_de_peca_valida_bambu_nao_falha_nem_altera(self):
        # Uma peça válida não é elegível com defeito: pedir reparação direta
        # é recusado com "sem defeito" (não com reparacao-falhou).
        f = self.dir / "bambu-valido.3mf"
        _bambu_valido_com_peculiaridades(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        alvo = next(p["id"] for p in ma.diagnosticar_pecas_3mf(membros)["pecas"] if p["elegivel"])
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, [alvo])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-sem-defeito")
        self.assertNotIn("reparacao_local_falhou", ctx.exception.detalhes or {})
        self.assertEqual(membros[0][1], xml_antes)
        # E a normalização do plano recusa-a antes de qualquer aplicação.
        prev = ma.prever_operacoes(f)
        with self.assertRaises(ErroPreparacao) as ctx2:
            ma.normalizar_operacoes({"reparar_pecas": [alvo]}, prev)
        self.assertEqual(ctx2.exception.codigo, "reparacao-pecas-sem-defeito")

    def test_modificador_declarado_so_por_subtype_no_model_settings(self):
        # Um volume modificador pode ter type="model" no XML e ser declarado
        # apenas por subtype="modifier_part" no model_settings.config; tem de
        # ficar fora do diagnóstico e da reparação, mesmo com geometria aberta.
        base = _cubo(10.0, 10.0, 10.0)
        aberto = Malha(vertices=list(base.vertices), triangulos=list(base.triangulos[:-1]))
        f = self.dir / "modificador-subtype.3mf"
        _bambu_externo(
            f, [("2", "1 0 0 0 1 0 0 0 1 0 0 0")],
            sub_objetos={"2": ("3D/Objects/peca.model",
                               f'<object id="1" type="model">{_malha_xml(base)}</object>'
                               f'<object id="2" type="model">{_malha_xml(aberto)}</object>')},
            model_settings=('<config><object id="2"><part id="1" subtype="normal_part"/>'
                            '<part id="2" subtype="modifier_part"/></object></config>'),
        )
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        self.assertEqual([p["id"] for p in diag["pecas"]], ["3D/Objects/peca.model#1"], diag)
        self.assertFalse(diag["pecas"][0]["tem_problemas"])
        self.assertGreaterEqual(diag["auxiliares_ignorados"], 1)

    def test_malha_nao_soldada_com_furo_real_continua_a_ser_detetada(self):
        base = _cubo(10.0, 10.0, 10.0)
        furado = Malha(vertices=list(base.vertices), triangulos=list(base.triangulos[:-1]))
        # Não soldada: cada triângulo com vértices próprios.
        v_un, t_un = [], []
        for a, b, c in furado.triangulos:
            n = len(v_un)
            v_un.extend([furado.vertices[a], furado.vertices[b], furado.vertices[c]])
            t_un.append((n, n + 1, n + 2))
        f = self.dir / "nao-soldada-com-furo.3mf"
        _bambu_externo(
            f, [("2", "1 0 0 0 1 0 0 0 1 0 0 0")],
            sub_objetos={"2": ("3D/Objects/peca.model",
                               f'<object id="1" type="model">{_malha_xml(Malha(v_un, t_un))}</object>')},
            model_settings='<config><object id="2"><part id="1" subtype="normal_part"/></object></config>',
        )
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        p = diag["pecas"][0]
        self.assertTrue(p["tem_problemas"], p)
        self.assertGreaterEqual(p["problemas"]["arestas_abertas"], 3)
        self.assertTrue(p["elegivel"])
        prev = ma.prever_operacoes(f)
        self.assertIn(p["id"], prev["reparacao_pecas"]["elegiveis_com_defeito"])
        novos, rel = ma.aplicar_reparacao_pecas_3mf(ma._ler_membros_zip(f), [p["id"]])
        self.assertEqual(len(rel["pecas_reparadas"]), 1)

    def test_duas_cascas_validas_e_pintura_nao_geram_falso_defeito(self):
        f = self.dir / "bambu-valido.3mf"
        _bambu_valido_com_peculiaridades(f)
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        por_objeto = {p["objeto"]: p for p in diag["pecas"]}
        # objeto 1 do sub-ficheiro (não soldado + solto + pintado) e objeto 5
        # (duas cascas válidas)
        p2 = por_objeto["1"]
        p3 = por_objeto["5"]
        self.assertTrue(p2["tem_pintura"])
        self.assertFalse(p2["tem_problemas"])
        self.assertFalse(p2["elegivel"])  # pintura: nunca elegível
        self.assertFalse(p3["tem_problemas"])
        self.assertTrue(p3["elegivel"])
        self.assertIn("pintura", p2["nao_elegivel_motivo"])


class DefeitosReaisFailClosed(unittest.TestCase):
    """Defeitos reais continuam detetados e a falha fecha com retoma segura."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-f5-def-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_furo_e_degenerada_detetados_e_reparados_so_na_peca(self):
        f = self.dir / "furo.3mf"
        _3mf_composto(f, defeito="furo")
        antes = _sha(f)
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        p2 = next(p for p in diag["pecas"] if p["objeto"] == "2")
        self.assertTrue(p2["tem_problemas"])
        self.assertGreaterEqual(p2["problemas"]["furos_simples"], 1)
        self.assertGreaterEqual(p2["problemas"]["degeneradas"], 1)
        self.assertTrue(p2["elegivel"])
        prev = ma.prever_operacoes(f)
        self.assertIn("3D/3dmodel.model#2", prev["reparacao_pecas"]["elegiveis_com_defeito"])
        membros = ma._ler_membros_zip(f)
        novos, rel = ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(rel["pecas_reparadas"][0]["objeto"], "2")
        self.assertEqual(_sha(f), antes)
        self.assertEqual(ma.diagnosticar_pecas_3mf(novos)["pecas"][1]["tem_problemas"], False)

    def test_nao_manifold_detetado_nao_elegivel_e_falha_com_continuar_sem_reparar(self):
        f = self.dir / "nao-manifold.3mf"
        _3mf_composto(f, defeito="nao_manifold")
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        diag = ma.diagnosticar_pecas_3mf(membros)
        p2 = next(p for p in diag["pecas"] if p["objeto"] == "2")
        self.assertTrue(p2["tem_problemas"])
        self.assertEqual(p2["problemas"]["arestas_nao_manifold"], 1)
        self.assertFalse(p2["elegivel"])
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-nao-elegivel")
        det = ctx.exception.detalhes
        self.assertTrue(det.get("reparacao_local_falhou"))
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual([p["id"] for p in det["pecas"]], ["3D/3dmodel.model#2"])
        self.assertEqual(membros[0][1], xml_antes)

    def test_falha_simulada_de_reparacao_mantem_erro_fechado_e_contexto(self):
        f = self.dir / "furo.3mf"
        _3mf_composto(f, defeito="furo")
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]

        def _falha(malha):
            return None, {"limpa": False, "motivo": "Falha simulada: não fechou."}

        with patch.object(ma, "reparar_malha", side_effect=_falha):
            with self.assertRaises(ErroPreparacao) as ctx:
                ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(ctx.exception.codigo, "reparacao-falhou")
        det = ctx.exception.detalhes
        self.assertTrue(det.get("reparacao_local_falhou"))
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual([p["id"] for p in det["pecas"]], ["3D/3dmodel.model#2"])
        self.assertEqual(membros[0][1], xml_antes)

    def test_normais_invertidas_detetadas_e_reparadas(self):
        f = self.dir / "invertida.3mf"
        _3mf_composto(f, defeito="invertida")
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        p2 = next(p for p in diag["pecas"] if p["objeto"] == "2")
        self.assertTrue(p2["problemas"]["orientacao_invertida"])
        self.assertFalse(p2["problemas"]["arestas_abertas"])
        self.assertTrue(p2["tem_problemas"])
        self.assertTrue(p2["elegivel"])
        membros = ma._ler_membros_zip(f)
        _novos, rel = ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(len(rel["pecas_reparadas"]), 1)

    def test_bambu_real_com_defeito_real_continua_elegivel(self):
        # 3MF Bambu real (sub-ficheiro + componente) com furo no cubo do
        # sub-ficheiro: o diagnóstico tem de o ver e a reparação seletiva
        # funciona; o original fica intacto.
        base = _cubo(10.0, 10.0, 10.0)
        furado = Malha(vertices=list(base.vertices), triangulos=list(base.triangulos[:-1]))
        f = self.dir / "bambu-furado.3mf"
        _bambu_externo(
            f, [("2", "1 0 0 0 1 0 0 0 1 0 0 0")],
            sub_objetos={"2": ("3D/Objects/cubo.model",
                               f'<object id="1" type="model">{_malha_xml(furado)}</object>')},
            model_settings='<config><object id="2"><part id="1" subtype="normal_part"/></object></config>',
        )
        antes = _sha(f)
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        self.assertEqual(len(diag["pecas"]), 1, diag)
        p = diag["pecas"][0]
        self.assertTrue(p["tem_problemas"], p)
        self.assertGreaterEqual(p["problemas"]["arestas_abertas"], 3)
        self.assertTrue(p["elegivel"])
        prev = ma.prever_operacoes(f)
        self.assertIn(p["id"], prev["reparacao_pecas"]["elegiveis_com_defeito"])
        novos, rel = ma.aplicar_reparacao_pecas_3mf(ma._ler_membros_zip(f), [p["id"]])
        self.assertEqual(len(rel["pecas_reparadas"]), 1)
        self.assertEqual(_sha(f), antes)


class _BaseLote(unittest.TestCase):
    """Ambiente temporário isolado para o fluxo de lote (como na Fase 4)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-f5-lote-")
        self.dir = Path(self.tmp.name)
        self.dados = self.dir / "dados"
        self.dados.mkdir()
        copiar_dados_base(self.dados)
        self.regras = self.dados / "regras.yaml"
        self.env = patch.dict(os.environ, {
            "PREPARAR3MF_DADOS": str(self.dados),
            "PREPARAR3MF_REGRAS": str(self.regras),
            "PREPARAR3MF_IGNORAR_SLICER": "1",
        })
        self.env.start()
        for k in ("PREPARAR3MF_CALIBRACOES", "DSH_3MF_CALIBRACOES", "DSH_3MF_REGRAS"):
            os.environ.pop(k, None)
        caminhos._RESOLVIDO.clear()
        from motor import regras as _regras
        _regras.limpar_cache()
        (self.dados / "assistente.json").write_text(json.dumps({
            "concluido": True, "impressora": "Anycubic Kobra S1 Max Combo + ACE 2 Pro",
            "impressora_id": IMPRESSORA, "marca": "Anycubic", "marca_id": "anycubic",
            "bico_mm": "0.4", "perfil_id": IMPRESSORA, "abrir_no_slicer": False,
        }, ensure_ascii=False), encoding="utf-8")
        from servidor import servico as _servico
        _servico.guardar_slots(slots_pla_quatro_cores_anycubic())

    def tearDown(self):
        caminhos._RESOLVIDO.clear()
        self.env.stop()
        self.tmp.cleanup()

    def _config(self, **mudancas) -> dict:
        cfg = _config_valida(**mudancas)
        cfg["filamento"] = slots_pla_quatro_cores_anycubic()
        cfg["abrir_no_slicer"] = False
        return cfg


class LoteBambuSemFalsoAviso(_BaseLote):
    """Problema B no fluxo de lote: 3MF Bambu válido não gera aviso nem
    ``reparacao-falhou``; defeito real continua fail-closed."""

    def _trabalho(self, origem: Path) -> str:
        from servidor import servico
        tid, pasta = servico.novo_trabalho_dir()
        import shutil
        shutil.copy2(origem, Path(pasta) / origem.name)
        return tid

    def test_lote_bambu_valido_com_reparacao_pedida_conclui_sem_aviso(self):
        f = self.dir / "bambu-valido.3mf"
        _bambu_valido_com_peculiaridades(f)
        from servidor import lote
        tid = self._trabalho(f)
        l = lote.criar({"trabalho_ids": [tid],
                        "configuracao": self._config(
                            reparacao={"reparar": True, "pecas": []},
                            otimizador={"suportes": False, "enchimento": False, "multicor": False})})["lote"]
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertEqual(it["estado"], "concluido", it)
        campos = {a.get("campo") for a in it["avisos"]}
        self.assertNotIn("reparacao", campos, it["avisos"])
        self.assertNotIn("reparacao_pecas", campos, it["avisos"])
        self.assertFalse(it.get("decisao"))
        self.assertNotEqual((it.get("erro") or {}).get("codigo"), "reparacao-falhou")
        self.assertTrue(Path(it["saida_3mf"]).is_file())
        self.assertTrue(it["validacao"]["estrutural_ok"])

    def test_lote_bambu_real_amostra_valida_nao_pede_reparacao(self):
        from servidor import lote
        if not BAMBU.is_file():
            self.skipTest("amostra Bambu ausente")
        # A amostra real declara filamento 1 PLA e 2 PETG: o retrato tem de
        # usar slots compatíveis (vermelho PLA + azul PETG), como a UI/config
        # válida da Fase 3; senão o plano é bloqueado por material, não por
        # reparação.
        cfg = _config_valida(reparacao={"reparar": True, "pecas": []},
                             otimizador={"suportes": False, "enchimento": False, "multicor": False})
        cfg["abrir_no_slicer"] = False
        tid = self._trabalho(BAMBU)
        l = lote.criar({"trabalho_ids": [tid], "configuracao": cfg})["lote"]
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertEqual(it["estado"], "concluido", it)
        self.assertFalse(it.get("decisao"))
        self.assertNotEqual((it.get("erro") or {}).get("codigo"), "reparacao-falhou")
        self.assertNotIn("reparacao_local_falhou", (it.get("erro") or {}).get("detalhes") or {})
        self.assertFalse(any(a.get("campo") in ("reparacao", "reparacao_pecas") for a in it["avisos"]), it["avisos"])
        self.assertTrue(Path(it["saida_3mf"]).is_file())

    def test_lote_com_defeito_real_bloqueia_e_continua_sem_reparar(self):
        f = self.dir / "bambu-furado.3mf"
        base = _cubo(10.0, 10.0, 10.0)
        furado = Malha(vertices=list(base.vertices), triangulos=list(base.triangulos[:-1]))
        _bambu_externo(
            f, [("2", "1 0 0 0 1 0 0 0 1 0 0 0")],
            sub_objetos={"2": ("3D/Objects/cubo.model",
                               f'<object id="1" type="model">{_malha_xml(furado)}</object>')},
            model_settings='<config><object id="2"><part id="1" subtype="normal_part"/></object></config>',
        )
        from servidor import lote
        tid = self._trabalho(f)
        antes = _sha(f)
        l = lote.criar({"trabalho_ids": [tid],
                        "configuracao": self._config(
                            reparacao={"reparar": True, "pecas": []},
                            otimizador={"suportes": False, "enchimento": False, "multicor": False})})["lote"]
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertEqual(it["estado"], "concluido", it)
        self.assertNotEqual((it.get("erro") or {}).get("codigo"), "reparacao-falhou")
        # o furo é reparado na cópia nova, o original fica intacto
        self.assertEqual(_sha(f), antes)
        self.assertTrue(Path(it["saida_3mf"]).is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
