"""Testes da v0.9.2 — Fase 1: diagnóstico visual na pré-visualização 2D SVG.

Cobrem:
- metadados objetivos por peça na prévia (``nome``, ``pintada``,
  ``nao_manifold`` + contagem, ``altura_camada_mm`` e
  ``altura_camada_diferente`` face à altura predominante), sem inventar
  valores;
- pintura de cor (``paint_color``/``mmu``) distinta de ``paint_supports``;
- zona da torre identificada no tabuleiro multicor (antes e depois);
- categorias presentes no objeto ``previa`` (só as existentes);
- UI segura (sem HTML dinâmico) com estilos para os estados, legenda compacta
  por categorias presentes e detalhe em hover/foco;
- paridade PT/EN/FR e 0 chaves vazias.

Testes direcionados: só este módulo e os de pré-visualização/reorganização
afetados. Sem suite completa, sem slicer e sem pacotes.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base  # noqa: E402

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-092f1-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import malhas_avancado as ma  # noqa: E402

WEB = RAIZ / "recursos" / "web"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"
CHAVES_CAIXA = {
    "objeto", "cor", "cor_indice", "x_mm", "y_mm", "w_mm", "h_mm",
    "nome", "pintada", "nao_manifold", "arestas_nao_manifold",
    "altura_camada_mm", "altura_camada_diferente",
}


def _3mf(path: Path, objetos: list[dict], *, cores: tuple[str, ...] = ("#FF0000", "#00FF00"),
         pintura: dict | None = None, cfg_extra: dict | None = None,
         mesa: float = 250.0) -> None:
    """3MF mínimo com cubos; ``falha`` (índice 0..1) duplica um triângulo para criar
    uma aresta não manifold (partilhada por 3 triângulos)."""
    pintura = pintura or {}
    objs_xml, itens_xml, ms_objs = [], [], []
    for i, o in enumerate(objetos):
        oid = str(o.get("id", i + 1))
        w, h, dz = float(o.get("w", 20.0)), float(o.get("h", 20.0)), 10.0
        v = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>'
                    for x, y, z in ((0, 0, 0), (w, 0, 0), (w, h, 0), (0, h, 0),
                                    (0, 0, dz), (w, 0, dz), (w, h, dz), (0, h, dz)))
        faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
                 (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
        tris = []
        for k, (a, b, c) in enumerate(faces):
            extra = ' paint_color="4"' if (pintura.get(oid) and k == 0) else ""
            if o.get("suportes"):
                extra += ' paint_supports="8"'
            tris.append(f'<triangle v1="{a}" v2="{b}" v3="{c}"{extra}/>')
        if o.get("falha"):
            # Cópia do primeiro triângulo: a aresta (0,2) passa a ser usada por
            # 3 triângulos na mesma malha → aresta não manifold real.
            tris.append(f'<triangle v1="{faces[0][0]}" v2="{faces[0][1]}" v3="{faces[0][2]}"/>')
        nome = f' name="{o["nome"]}"' if o.get("nome") else ""
        objs_xml.append(f'<object id="{oid}" type="model"{nome}><mesh><vertices>{v}</vertices>'
                        f'<triangles>{"".join(tris)}</triangles></mesh></object>')
        tx, ty = o.get("transform", (20.0 + i * 30.0, 20.0))
        itens_xml.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {tx} {ty} 0" printable="1"/>')
        corpo = f'<metadata key="extruder" value="{int(o.get("cor", 1))}"/>'
        if o.get("camada"):
            corpo += f'<metadata key="layer_height" value="{o["camada"]}"/>'
        if o.get("nome_ms"):
            corpo += f'<metadata key="name" value="{o["nome_ms"]}"/>'
        ms_objs.append(f'<object id="{oid}">{corpo}</object>')
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
           f'<resources>{"".join(objs_xml)}</resources><build>{"".join(itens_xml)}</build></model>')
    ms = ('<?xml version="1.0" encoding="UTF-8"?><config>' + "".join(ms_objs) +
          '<plate><metadata key="plater_id" value="1"/><metadata key="plater_name" value=""/>'
          '<metadata key="filament_map_mode" value="Auto For Flush"/>'
          '<metadata key="filament_maps" value="1 2"/></plate></config>')
    cfg = {"filament_colour": list(cores),
           "printable_area": ["0x0", f"{mesa}x0", f"{mesa}x{mesa}", f"0x{mesa}"],
           "printable_height": "250", "layer_height": "0.2"}
    if cfg_extra:
        cfg.update(cfg_extra)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        z.writestr("Metadata/model_settings.config", ms)
        z.writestr("Metadata/project_settings.config", json.dumps(cfg))
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


def _torre(*, largura: str = "35", brim: str = "3", x: str = "60", y: str = "180") -> dict:
    return {"enable_prime_tower": "1", "prime_tower_width": largura,
            "prime_tower_brim_width": brim, "wipe_tower_x": [x], "wipe_tower_y": [y]}


class MetadadosPrevia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-092f1-meta-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _caixas(self, rel):
        return [c for pl in rel["previa"]["antes"] + rel["previa"]["depois"] for c in pl["caixas"]]

    def test_caixas_tem_os_metadados_objetivos_e_chaves_estaveis(self):
        f = self.dir / "m.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1, "camada": "0.08", "nome": "Suporte"},
                 {"id": 2, "w": 30, "h": 30, "cor": 2}],
             pintura={"1": True}, cfg_extra=_torre())
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        caixas = self._caixas(rel)
        self.assertTrue(caixas)
        for c in caixas:
            self.assertEqual(set(c), CHAVES_CAIXA)
            self.assertIsInstance(c["pintada"], bool)
            self.assertIsInstance(c["nao_manifold"], bool)
            self.assertIsInstance(c["arestas_nao_manifold"], int)
            self.assertIsInstance(c["altura_camada_diferente"], bool)
        obj1 = [c for c in caixas if c["objeto"] == "1"]
        self.assertTrue(obj1)
        self.assertTrue(all(c["pintada"] for c in obj1))
        self.assertTrue(all(c["altura_camada_mm"] == 0.08 for c in obj1))
        self.assertTrue(all(c["altura_camada_diferente"] for c in obj1))
        self.assertEqual(obj1[0]["nome"], "Suporte")
        # determinístico
        rel2 = ma.prever_reorganizacao(f)
        self.assertEqual(rel2["previa"], rel["previa"])

    def test_pintura_de_suportes_nao_marca_pintada(self):
        f = self.dir / "sup.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1, "suportes": True},
                 {"id": 2, "w": 30, "h": 30, "cor": 2}])
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        caixas = self._caixas(rel)
        self.assertTrue(all(not c["pintada"] for c in caixas))
        self.assertNotIn("pintada", rel["previa"]["categorias"])
        self.assertNotIn("zona_torre", rel["previa"]["categorias"])

    def test_nao_manifold_conta_arestas_e_marca_a_peca(self):
        f = self.dir / "nm.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1},
                 {"id": 2, "w": 30, "h": 30, "cor": 2}])
        # Duplicar o triângulo (0,2,1) do objeto 1: a aresta (0,2) passa a ser
        # partilhada por 3 triângulos → 1 aresta não manifold real.
        with zipfile.ZipFile(f) as z:
            membros = {n: z.read(n) for n in z.namelist()}
        doc = membros["3D/3dmodel.model"].decode("utf-8")
        alvo = '<triangle v1="0" v2="2" v3="1"/>'
        self.assertIn(alvo, doc)
        doc = doc.replace(alvo, alvo + alvo, 1)
        membros["3D/3dmodel.model"] = doc.encode("utf-8")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in membros.items():
                z.writestr(n, d)
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        caixas = self._caixas(rel)
        obj1 = [c for c in caixas if c["objeto"] == "1"]
        self.assertTrue(obj1)
        self.assertTrue(all(c["nao_manifold"] for c in obj1))
        self.assertTrue(all(c["arestas_nao_manifold"] > 0 for c in obj1))
        obj2 = [c for c in caixas if c["objeto"] == "2"]
        self.assertTrue(all(not c["nao_manifold"] and c["arestas_nao_manifold"] == 0 for c in obj2))
        self.assertIn("nao_manifold", rel["previa"]["categorias"])

    def test_altura_predominante_e_categorias(self):
        f = self.dir / "alt.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1, "camada": "0.08"},
                 {"id": 2, "w": 40, "h": 40, "cor": 1, "camada": "0.2"},
                 {"id": 3, "w": 30, "h": 30, "cor": 2}],
             pintura={"1": True, "2": True}, cfg_extra=_torre())
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        p = rel["previa"]
        self.assertEqual(p["altura_predominante_mm"], 0.2)
        self.assertEqual(p["categorias"], ["normal", "pintada", "altura_diferente", "zona_torre"])
        caixas = self._caixas(rel)
        obj1 = [c for c in caixas if c["objeto"] == "1"]
        obj2 = [c for c in caixas if c["objeto"] == "2"]
        self.assertTrue(all(c["altura_camada_diferente"] for c in obj1))
        self.assertTrue(all(not c["altura_camada_diferente"] for c in obj2))
        self.assertTrue(all(c["altura_camada_mm"] == 0.2 for c in obj2))

    def test_sem_altura_numerica_nao_se_inventa_predominante(self):
        f = self.dir / "sem.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1}, {"id": 2, "w": 30, "h": 30, "cor": 2}])
        # Remover o layer_height do projeto: não há altura numérica nenhuma.
        with zipfile.ZipFile(f) as z:
            membros = {n: z.read(n) for n in z.namelist()}
        cfg = json.loads(membros["Metadata/project_settings.config"])
        cfg.pop("layer_height", None)
        membros["Metadata/project_settings.config"] = json.dumps(cfg).encode("utf-8")
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in membros.items():
                z.writestr(n, d)
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        self.assertIsNone(rel["previa"]["altura_predominante_mm"])
        for c in self._caixas(rel):
            self.assertIsNone(c["altura_camada_mm"])
            self.assertFalse(c["altura_camada_diferente"])
        self.assertNotIn("altura_diferente", rel["previa"]["categorias"])
        self.assertIn("normal", rel["previa"]["categorias"])

    def test_torre_identificada_no_tabuleiro_multicor(self):
        f = self.dir / "torre.3mf"
        _3mf(f, [{"id": 1, "w": 40, "h": 40, "cor": 1}, {"id": 2, "w": 30, "h": 30, "cor": 2}],
             pintura={"1": True}, cfg_extra=_torre())
        rel = ma.prever_reorganizacao(f)
        self.assertTrue(rel.get("ok"), rel.get("motivo"))
        p = rel["previa"]
        self.assertTrue(p["torre"]["ativa"])
        self.assertIn("zona_torre", p["categorias"])
        antes = p["antes"][0]
        self.assertTrue(antes.get("multicor"))
        self.assertIn("torre", antes)
        com_torre = [pl for pl in p["depois"] if pl.get("torre")]
        sem_torre = [pl for pl in p["depois"] if not pl.get("torre")]
        self.assertTrue(com_torre)
        self.assertTrue(sem_torre)
        for pl in com_torre:
            self.assertEqual(pl["torre"], antes["torre"])


class LegendaEEstadosUI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        cls.index = (WEB / "index.html").read_text(encoding="utf-8")
        catalogo = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = catalogo.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = catalogo.index(";\n  const REGRAS", a)
        cls.textos = json.loads(catalogo[a:b])

    def _bloco(self, assinatura: str) -> str:
        inicio = self.app.index(assinatura)
        resto = self.app[inicio + len(assinatura):]
        m = re.search(r"\n(?:async )?function |\nconst |\nlet ", resto)
        return self.app[inicio:inicio + len(assinatura) + (m.start() if m else len(resto))]

    def test_rotulos_e_ordem_dos_estados(self):
        bloco = self._bloco("const ROTULOS_ESTADO_PREVIA")
        for chave in ("normal: 'Normal'", "nao_manifold: 'Não manifold'", "pintada: 'Pintada'",
                      "altura_diferente: 'Altura de camada diferente'", "zona_torre: 'Torre de preparo'"):
            self.assertIn(chave, bloco, chave)
        self.assertIn("['normal', 'nao_manifold', 'pintada', 'altura_diferente', 'zona_torre']", self.app)

    def test_estados_da_caixa_e_categorias_presentes(self):
        bloco = self._bloco("function estadosDaCaixaPrevia(")
        for trecho in ("c.nao_manifold === true", "c.arestas_nao_manifold", "c.pintada === true",
                       "c.altura_camada_diferente === true", "return estados.length ? estados : ['normal']"):
            self.assertIn(trecho, bloco, trecho)
        cat = self._bloco("function categoriasDaVistaPrevia(")
        self.assertIn("pl.torre && typeof pl.torre === 'object'", cat)
        self.assertIn("ORDEM_ESTADOS_PREVIA.filter((k) => presentes.has(k))", cat)
        leg = self._bloco("function legendaEstadosPrevia(")
        self.assertIn("Estados das peças:", leg)
        self.assertIn("ROTULOS_ESTADO_PREVIA", leg)
        self.assertIn("reorg-previa-estado-item", leg)
        self.assertIn("reorg-legenda-amostra", leg)
        self.assertNotIn("innerHTML", leg)

    def test_desenho_svg_com_estados_e_detalhe_acessivel(self):
        desenho = self._bloco("function desenharPlacaReorg(")
        for trecho in ("createElementNS(SVG_NS, 'svg')", "reorg-mesa", "reorg-caixa", "reorg-torre",
                       "reorg-caixa-nao-manifold", "reorg-caixa-marca-pintada",
                       "reorg-caixa-marca-altura-diferente", "reorg-padrao-erro-", "tabindex",
                       "role', 'img'", "aria-label", "pointerenter", "focus",
                       "pointerleave", "blur", "Detalhes da peça", "Passa o rato ou foca uma peça para ver os detalhes.",
                       "Arestas não manifold:", "Altura de camada:", "Nome:", "Cor:",
                       "createElementNS(SVG_NS, 'title')"):
            self.assertIn(trecho, desenho, trecho)
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
            self.assertNotIn(proibido, desenho, proibido)
        # atributos vindos do ficheiro são limitados a hex válido
        self.assertIn("corSegura(c.cor)", desenho)
        previa = self._bloco("function blocoPreviaReorganizacao(")
        self.assertIn("legendaEstadosPrevia(", previa)
        self.assertIn("categoriasDaVistaPrevia(", previa)
        self.assertIn("p.categorias", previa)
        self.assertIn("desenharPlacaReorg(pl, mesa, p.margem_mm)", previa)
        self.assertIn("preparar3mf:idioma", previa)

    def test_css_dos_estados_legivel_em_claro_e_escuro(self):
        for classe in (".reorg-caixa-nao-manifold", ".reorg-padrao-linha", ".reorg-caixa-marca-pintada",
                       ".reorg-caixa-marca-altura-diferente", ".reorg-torre-rotulo",
                       ".reorg-previa-detalhe",
                       ".reorg-estado-nao_manifold", ".reorg-estado-pintada",
                       ".reorg-estado-altura_diferente", ".reorg-amostra-normal",
                       ".reorg-amostra-nao_manifold", ".reorg-amostra-pintada",
                       ".reorg-amostra-altura_diferente", ".reorg-amostra-zona_torre"):
            self.assertIn(classe + " {", self.css, classe)
        self.assertIn(".reorg-previa-legendas-estado .reorg-previa-legenda {", self.css)
        inicio = self.css.index(".reorg-previa-placa-visual {")
        bloco = self.css[inicio:self.css.index("/* v0.9.1 Fase 3", inicio)]
        # sem cores fixas de texto/fundo: tudo por variáveis do tema
        for proibido in ("#ffffff", "#fff", "#000000", "#000"):
            self.assertNotIn(proibido, bloco.lower(), proibido)
        for var in ("var(--erro)", "var(--aviso)", "var(--tinta-forte)", "var(--superficie-2)",
                    "var(--linha-forte)", "var(--foco)"):
            self.assertIn(var, bloco, var)
        # o tema escuro define as variáveis usadas (o bloco não tem cores próprias)
        self.assertIn('[data-tema="escuro"] {', self.css)

    def test_paridade_pt_en_fr_e_zero_chaves_vazias(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertGreaterEqual(len(self.textos["en"]), 2600)
        for lang in ("en", "fr"):
            vazias = [k for k, v in self.textos[lang].items() if not str(v).strip()]
            self.assertEqual(vazias, [], f"{lang}: {vazias[:5]}")
        novas = ("Pré-visualização 2D do tabuleiro", "Normal", "Não manifold", "Pintada",
                 "Altura de camada diferente", "Estados das peças:", "Detalhes da peça",
                 "Passa o rato ou foca uma peça para ver os detalhes.", "Nome:", "Cor:",
                 "Altura de camada:", "Estado:", "Arestas não manifold:")
        for chave in novas:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                if chave != "Normal":  # «Normal» é igual nos três idiomas por desenho
                    self.assertNotEqual(self.textos["en"][chave], chave)
                    self.assertNotEqual(self.textos["fr"][chave], chave)

    def test_sem_recursos_externos_na_previa(self):
        for proibido in ("//cdn", "cdnjs", "unpkg", "googleapis"):
            self.assertNotIn(proibido, self.app)
            self.assertNotIn(proibido, self.css)
        self.assertNotIn("http://", self.index)
        self.assertNotIn("https://", self.index)


if __name__ == "__main__":
    unittest.main(verbosity=2)
