"""Testes da v0.9.2 — Fase 2: otimizador de parâmetros de impressão (opt-in).

Cobrem:
- folga Z superior por altura de camada e material (PLA vs PETG vs desconhecido);
- nunca ligar suportes quando o 3MF original não os tem ativos;
- troca de grid/triangles/cubic para gyroid e preservação quando já é gyroid;
- poupança multicor ignorada em ficheiro monocor;
- mapa de chaves por família de slicer e tabela Antes → Depois;
- opt-in: sem seleção nada muda; escolhas inválidas falham fechado;
- UI web (bloco, checkboxes, tabela, payload) e paridade PT/EN/FR.

Só testes direcionados: este módulo e os de plano/aplicar/HTTP afetados.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base as _copiar_base, slots_pla_quatro_cores_anycubic  # noqa: E402

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-092f2-")
_copiar_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import otimizador_impressao as ot  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402

WEB = RAIZ / "recursos" / "web"
IMPRESSORA = "Anycubic Kobra S1 Max"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _cfg(**extra) -> dict:
    base = {
        "layer_height": "0.2", "enable_support": "1", "support_top_z_distance": "0.2",
        "support_interface_top_layers": "2", "support_interface_spacing": "0.5",
        "support_on_build_plate_only": "0", "sparse_infill_pattern": "grid",
        "brim_type": "auto_brim", "brim_width": "5", "brim_object_gap": "0.1",
        "outer_wall_speed": "200", "overhang_2_4_speed": "50", "flush_into_infill": "0",
        "enable_prime_tower": "1", "different_settings_to_system": [";old_key"],
    }
    base.update(extra)
    return base


# ---------------------------------------------------------------------------
# Regras puras
# ---------------------------------------------------------------------------

class FolgaZ(unittest.TestCase):
    def test_pla_110x_altura(self):
        self.assertEqual(ot.calcular_folga_z(0.2, "PLA"), 0.22)
        self.assertEqual(ot.calcular_folga_z(0.2, "PLA+"), 0.22)
        self.assertEqual(ot.calcular_folga_z(0.12, "PLA"), 0.13)

    def test_petg_mais_folgado_que_pla(self):
        z_pla = ot.calcular_folga_z(0.2, "PLA")
        z_petg = ot.calcular_folga_z(0.2, "PETG")
        self.assertEqual(z_petg, 0.25)
        self.assertGreater(z_petg, z_pla)
        self.assertEqual(ot.calcular_folga_z(0.28, "PETG"), 0.35)

    def test_material_desconhecido_fail_closed(self):
        for mat in ("ABS", "TPU", "ASA", "", None, "Nylon"):
            self.assertIsNone(ot.calcular_folga_z(0.2, mat), mat)

    def test_material_misto_fail_closed(self):
        self.assertIsNone(ot.calcular_folga_z(0.2, ["PLA", "PETG"]))

    def test_altura_invalida_fail_closed(self):
        for alt in (None, "", 0, -0.2, 0.01, 0.5, "abc"):
            self.assertIsNone(ot.calcular_folga_z(alt, "PLA"), alt)

    def test_limites_seguros(self):
        self.assertEqual(ot.calcular_folga_z(0.04, "PLA"), 0.06)  # mínimo absoluto
        self.assertEqual(ot.calcular_folga_z(0.32, "PLA"), 0.35)
        self.assertEqual(ot.calcular_folga_z(0.32, "PETG"), 0.40)  # teto PETG
        self.assertLessEqual(ot.calcular_folga_z(0.04, "PETG"), 0.40)


class Suportes(unittest.TestCase):
    def test_nao_liga_suportes_se_original_nao_tem(self):
        cfg = _cfg(enable_support="0", support_top_z_distance="0.2")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertFalse(sup["disponivel"])
        self.assertEqual(sup["alteracoes"], [])
        self.assertTrue(any("suportes" in i["motivo"].lower() for i in sup["ignoradas"]))
        self.assertNotIn("enable_support", {a["chave"] for a in av["alteracoes"]})
        self.assertEqual(cfg["enable_support"], "0")

    def test_suportes_ativos_ajusta_folga_interface_e_so_mesa(self):
        cfg = _cfg(enable_support="1", support_top_z_distance="0.2",
                   support_on_build_plate_only="0")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertTrue(sup["disponivel"], sup.get("motivo"))
        chaves = {a["chave"]: a for a in sup["alteracoes"]}
        self.assertEqual(chaves["support_top_z_distance"]["depois"], "0.22")
        self.assertEqual(chaves["support_top_z_distance"]["antes"], "0.2")
        self.assertEqual(chaves["support_on_build_plate_only"]["depois"], "1")
        # já com 2 camadas de interface e espaçamento 0.5 → espaço sobe a 0.6
        self.assertEqual(chaves["support_interface_spacing"]["depois"], "0.6")
        self.assertNotIn("support_interface_top_layers", chaves)  # já estava em 2

    def test_sem_material_nao_altera_folga_z_mas_ajusta_resto(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=[])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertTrue(sup["disponivel"])
        self.assertNotIn("support_top_z_distance", {a["chave"] for a in sup["alteracoes"]})
        self.assertTrue(any("Material não detetado" in i["motivo"] for i in sup["ignoradas"]))

    def test_sem_altura_de_camada_nao_altera_folga_z(self):
        cfg = _cfg(layer_height="")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertNotIn("support_top_z_distance", {a["chave"] for a in sup["alteracoes"]})
        self.assertTrue(any("Altura de camada" in i["motivo"] for i in sup["ignoradas"]))

    def test_material_desconhecido_ignora_folga_z_com_aviso(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["ABS"])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertNotIn("support_top_z_distance", {a["chave"] for a in sup["alteracoes"]})
        self.assertTrue(any("PLA/PETG" in i["motivo"] for i in sup["ignoradas"]))


class Preenchimento(unittest.TestCase):
    def test_grid_para_gyroid(self):
        for padrao in ("grid", "triangles", "cubic"):
            cfg = _cfg(sparse_infill_pattern=padrao)
            av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
            enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
            alt = {a["chave"]: a for a in enc["alteracoes"]}
            self.assertEqual(alt["sparse_infill_pattern"]["depois"], "gyroid", padrao)
            self.assertEqual(alt["sparse_infill_pattern"]["antes"], padrao)

    def test_ja_gyroid_e_preservado(self):
        cfg = _cfg(sparse_infill_pattern="gyroid")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
        self.assertNotIn("sparse_infill_pattern", {a["chave"] for a in enc["alteracoes"]})
        self.assertTrue(any("gyroid" in i["motivo"] for i in enc["ignoradas"]))

    def test_outro_padrao_nao_e_alterado(self):
        cfg = _cfg(sparse_infill_pattern="honeycomb")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
        self.assertNotIn("sparse_infill_pattern", {a["chave"] for a in enc["alteracoes"]})

    def test_brim_ativo_e_inativo(self):
        cfg = _cfg(brim_type="auto_brim", brim_width="5", brim_object_gap="0.1")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
        self.assertEqual({a["chave"]: a for a in enc["alteracoes"]}["brim_object_gap"]["depois"], "0.2")
        cfg2 = _cfg(brim_type="no_brim", brim_width="0")
        av2 = ot.avaliar_otimizador(cfg2, familia="orca", materiais=["PLA"])
        enc2 = next(p for p in av2["pacotes"] if p["id"] == "enchimento")
        self.assertNotIn("brim_object_gap", {a["chave"] for a in enc2["alteracoes"]})
        self.assertTrue(any("Brim não está ativo" in i["motivo"] for i in enc2["ignoradas"]))

    def test_velocidades_acima_do_limiar_sao_suavizadas(self):
        cfg = _cfg(outer_wall_speed="200", overhang_2_4_speed="50")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
        alt = {a["chave"]: a for a in enc["alteracoes"]}
        self.assertEqual(alt["outer_wall_speed"]["depois"], "120")
        self.assertNotIn("overhang_2_4_speed", alt)  # 50 <= 60 → mantém
        cfg2 = _cfg(outer_wall_speed="60", overhang_2_4_speed="90")
        av2 = ot.avaliar_otimizador(cfg2, familia="orca", materiais=["PLA"])
        alt2 = {a["chave"]: a for a in next(p for p in av2["pacotes"] if p["id"] == "enchimento")["alteracoes"]}
        self.assertEqual(alt2["overhang_2_4_speed"]["depois"], "60")
        self.assertNotIn("outer_wall_speed", alt2)

    def test_velocidades_seguras_nao_mudam(self):
        cfg = _cfg(outer_wall_speed="80", overhang_2_4_speed="30")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        enc = next(p for p in av["pacotes"] if p["id"] == "enchimento")
        self.assertNotIn("outer_wall_speed", {a["chave"] for a in enc["alteracoes"]})
        self.assertNotIn("overhang_2_4_speed", {a["chave"] for a in enc["alteracoes"]})


class Multicor(unittest.TestCase):
    def test_monocor_ignora_poupanca(self):
        cfg = _cfg(flush_into_infill="0", enable_prime_tower="1")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"], multicor=False)
        mc = next(p for p in av["pacotes"] if p["id"] == "multicor")
        self.assertFalse(mc["disponivel"])
        self.assertEqual(mc["alteracoes"], [])
        self.assertEqual(mc["ignoradas"], [])
        self.assertIn("monocor", str(mc["motivo"]).lower())
        self.assertNotIn("flush_into_infill", {a["chave"] for a in av["alteracoes"]})

    def test_multicor_ativa_purga_com_aviso(self):
        cfg = _cfg(flush_into_infill="0")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA", "PETG"], multicor=True)
        mc = next(p for p in av["pacotes"] if p["id"] == "multicor")
        self.assertTrue(mc["disponivel"])
        self.assertEqual(mc["alteracoes"][0]["chave"], "flush_into_infill")
        self.assertEqual(mc["alteracoes"][0]["depois"], "1")
        self.assertIn("brancas ou translúcidas", mc["aviso"])

    def test_multicor_ja_com_purga_nao_muda(self):
        cfg = _cfg(flush_into_infill="1")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA", "PETG"], multicor=True)
        mc = next(p for p in av["pacotes"] if p["id"] == "multicor")
        self.assertFalse(mc["disponivel"])
        self.assertEqual(mc["alteracoes"], [])


class MapaEFamilias(unittest.TestCase):
    def test_familia_orca_tem_as_chaves_confirmadas(self):
        m = ot.CHAVES_POR_FAMILIA["orca"]
        self.assertEqual(m["folga_z"], "support_top_z_distance")
        self.assertEqual(m["preenchimento"], "sparse_infill_pattern")
        self.assertEqual(m["purga"], "flush_into_infill")
        self.assertEqual(m["so_mesa"], "support_on_build_plate_only")

    def test_familia_prusa_usa_config_ini(self):
        m = ot.CHAVES_POR_FAMILIA["prusa"]
        self.assertEqual(m["suportes_ativos"], "support_material")
        self.assertEqual(m["folga_z"], "support_material_contact_distance")
        self.assertEqual(m["preenchimento"], "fill_pattern")
        self.assertEqual(m["purga"], "wipe_into_infill")
        self.assertNotIn("vel_saliencia", m)

    def test_familia_desconhecida_fail_closed(self):
        av = ot.avaliar_otimizador(_cfg(), familia="slicer-inexistente", materiais=["PLA"])
        self.assertFalse(av["disponivel"])
        self.assertEqual(av["alteracoes"], [])
        for p in av["pacotes"]:
            self.assertFalse(p["disponivel"])
        self.assertIn("desconhecida", av["motivo"])

    def test_chave_em_falta_no_perfil_e_ignorada(self):
        cfg = _cfg()
        del cfg["support_top_z_distance"]
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertNotIn("support_top_z_distance", {a["chave"] for a in sup["alteracoes"]})
        self.assertTrue(any("não suportada" in i["motivo"] or "em falta" in i["motivo"]
                            for i in sup["ignoradas"]))

    def test_marca_prusa_no_app_usa_familia_orca(self):
        # Neste programa a marca Prusa é suportada pelo OrcaSlicer (JSON).
        self.assertEqual(ot.familia_de_marca("prusa"), "orca")
        self.assertEqual(ot.familia_de_marca("anycubic"), "orca")
        self.assertEqual(ot.familia_de_marca("bambu"), "orca")
        self.assertEqual(ot.familia_de_marca("creality"), "orca")
        self.assertIsNone(ot.familia_de_marca("outro"))

    def test_tabela_antes_depois(self):
        cfg = _cfg(sparse_infill_pattern="grid", outer_wall_speed="200")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        linhas = [a for a in av["alteracoes"] if a["chave"] in ("sparse_infill_pattern", "outer_wall_speed")]
        self.assertEqual(len(linhas), 2)
        for a in linhas:
            self.assertIn("antes", a)
            self.assertIn("depois", a)
            self.assertIn("motivo", a)
            self.assertIn("antes_texto", a)
            self.assertIn("depois_texto", a)
            self.assertNotEqual(a["antes"], a["depois"])
        gy = next(a for a in linhas if a["chave"] == "sparse_infill_pattern")
        self.assertEqual((gy["antes"], gy["depois"]), ("grid", "gyroid"))
        self.assertTrue(gy["motivo"])


class OptInEAplicacao(unittest.TestCase):
    def test_sem_escolha_nada_muda(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        for valor in (None, False, [], {"pacotes": []}):
            norm = ot.normalizar_otimizacao(valor, av)
            self.assertEqual(norm, {"pacotes": []})
        cfg2, info = ot.aplicar_pacotes(cfg, av, [])
        self.assertEqual(cfg2, cfg)
        self.assertEqual(info["alteracoes"], [])

    def test_avaliacao_nao_altera_o_config(self):
        cfg = _cfg()
        antes = copy.deepcopy(cfg)
        ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"], multicor=True)
        self.assertEqual(cfg, antes)

    def test_aplicar_so_os_pacotes_escolhidos(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"], multicor=True)
        novo, info = ot.aplicar_pacotes(cfg, av, ["enchimento"])
        self.assertEqual(novo["sparse_infill_pattern"], "gyroid")
        self.assertEqual(novo["outer_wall_speed"], "120")  # também no pacote 2
        self.assertEqual(novo["support_on_build_plate_only"], "0")  # pacote 1 não escolhido
        self.assertEqual(novo["flush_into_infill"], "0")
        do_pacote = {a["chave"] for a in av["pacotes"][1]["alteracoes"]}
        outras = {a["chave"] for a in av["alteracoes"]} - do_pacote
        for k in outras:
            self.assertEqual(novo[k], cfg[k], k)
        ch = novo["different_settings_to_system"][0].split(";")
        self.assertIn("sparse_infill_pattern", ch)
        self.assertEqual(info["pacotes"], ["enchimento"])

    def test_pacote_desconhecido_falha_fechado(self):
        av = ot.avaliar_otimizador(_cfg(), familia="orca", materiais=["PLA"])
        with self.assertRaises(ErroPreparacao) as ctx:
            ot.normalizar_otimizacao(["inventado"], av)
        self.assertEqual(ctx.exception.codigo, "otimizador-pacote-desconhecido")

    def test_pacote_indisponivel_falha_fechado(self):
        cfg = _cfg(enable_support="0")
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"], multicor=False)
        with self.assertRaises(ErroPreparacao) as ctx:
            ot.normalizar_otimizacao(["suportes"], av)
        self.assertEqual(ctx.exception.codigo, "otimizador-pacote-indisponivel")
        with self.assertRaises(ErroPreparacao) as ctx2:
            ot.normalizar_otimizacao(["multicor"], av)
        self.assertEqual(ctx2.exception.codigo, "otimizador-pacote-indisponivel")

    def test_aplicar_recusa_se_o_perfil_mudou_desde_o_plano(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        cfg2 = copy.deepcopy(cfg)
        cfg2["sparse_infill_pattern"] = "gyroid"  # mudou entretanto
        with self.assertRaises(ErroPreparacao) as ctx:
            ot.aplicar_pacotes(cfg2, av, ["enchimento"])
        self.assertEqual(ctx.exception.codigo, "otimizador-desatualizado")

    def test_aplicar_recusa_chave_ausente(self):
        cfg = _cfg()
        av = ot.avaliar_otimizador(cfg, familia="orca", materiais=["PLA"])
        cfg2 = copy.deepcopy(cfg)
        del cfg2["sparse_infill_pattern"]
        with self.assertRaises(ErroPreparacao) as ctx:
            ot.aplicar_pacotes(cfg2, av, ["enchimento"])
        self.assertEqual(ctx.exception.codigo, "otimizador-chave-desconhecida")


class PrusaIni(unittest.TestCase):
    TEXTO = (
        "[print:Padrão]\n"
        "layer_height = 0.2\n"
        "support_material = 1\n"
        "support_material_contact_distance = 0.2\n"
        "support_material_interface_layers = 2\n"
        "support_material_interface_spacing = 0.5\n"
        "support_material_buildplate_only = 0\n"
        "fill_pattern = grid\n"
        "brim_width = 5\n"
        "brim_separation = 0.1\n"
        "external_perimeter_speed = 200\n"
        "wipe_into_infill = 0\n"
        "notas = manter esta linha\n"
    )

    def test_ler_e_reescrever_ini_preservando_resto(self):
        cfg = ot.ler_config_ini(self.TEXTO)
        self.assertEqual(cfg["fill_pattern"], "grid")
        av = ot.avaliar_otimizador(cfg, familia="prusa", materiais=["PLA"], multicor=False)
        sup = next(p for p in av["pacotes"] if p["id"] == "suportes")
        self.assertEqual({a["chave"]: a for a in sup["alteracoes"]}["support_material_contact_distance"]["depois"], "0.22")
        self.assertTrue(any("overhang" in str(i.get("chave")) or "Velocidade" in str(i.get("rotulo"))
                            for i in sup["ignoradas"] + next(p for p in av["pacotes"] if p["id"] == "enchimento")["ignoradas"]))
        novo, info = ot.aplicar_pacotes_ini(self.TEXTO, av, ["enchimento"])
        self.assertIn("fill_pattern = gyroid", novo)
        self.assertIn("brim_separation = 0.2", novo)
        self.assertIn("external_perimeter_speed = 120", novo)
        self.assertIn("notas = manter esta linha", novo)
        self.assertIn("support_material_contact_distance = 0.2", novo)  # pacote 1 não escolhido
        self.assertEqual(len([l for l in novo.splitlines() if l.startswith("fill_pattern")]), 1)


# ---------------------------------------------------------------------------
# UI + i18n
# ---------------------------------------------------------------------------

class UIOtimizador(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        catalogo = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = catalogo.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = catalogo.index(";\n  const REGRAS", a)
        cls.textos = json.loads(catalogo[a:b])

    def _bloco(self, assinatura: str) -> str:
        inicio = self.app.index(assinatura)
        resto = self.app[inicio + len(assinatura):]
        m = re.search(r"\n(?:async )?function |\nconst |\nlet ", resto)
        return self.app[inicio:inicio + len(assinatura) + (m.start() if m else len(resto))]

    def test_bloco_otimizador_seguro_e_opt_in(self):
        for nome in ("blocoOtimizadorImpressao", "valorOtimizador"):
            self.assertIn(f"function {nome}(", self.app)
        bloco = self._bloco("function blocoOtimizadorImpressao(")
        for trecho in ("Otimizador de parâmetros de impressão", "otimizador-titulo", "revisao-otimizador",
                       "desligado por omissão", "otimizador-pacotes", "otimizador-pacote",
                       "plano.otimizador_ui[p.id]", "type: 'checkbox'", "disabled: aplicado || !disp",
                       "Antes → Depois", "valor-atual", "valor-proposto", "Regras ignoradas:",
                       "otimizador-ignoradas", "p.aviso", "otimizador-aviso", "otimizador-indisponivel",
                       "p.descricao", "valorOtimizador"):
            self.assertIn(trecho, bloco, trecho)
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
            self.assertNotIn(proibido, bloco, proibido)
        self.assertIn("blocoOtimizadorImpressao(plano)", self.app)

    def test_payload_de_aplicar_so_envia_escolhidos_disponiveis(self):
        bloco = self._bloco("async function confirmarEAbrir(")
        for trecho in ("plano.otimizador", "plano.otimizador_ui", "p && p.disponivel",
                       "payloadAplicar.otimizador = { pacotes: escolhidosOtim }"):
            self.assertIn(trecho, bloco, trecho)
        # o otimizador é opcional: o payload base continua sem otimizador
        self.assertIn("const payloadAplicar = { plano_id: plano.plano_id, confirmado: true, sha256_plano: plano.sha256_plano };", self.app)

    def test_css_do_bloco_legivel_em_claro_e_escuro(self):
        for classe in (".bloco-otimizador .otimizador-pacotes", ".otimizador-pacote",
                       ".otimizador-indisponivel", ".otimizador-aviso",
                       ".otimizador-subtitulo", ".otimizador-ignoradas"):
            self.assertIn(classe + " {", self.css, classe)
        inicio = self.css.index(".bloco-otimizador .otimizador-pacotes {")
        bloco = self.css[inicio:self.css.index("/* v0.9.1 Fase 3", inicio)]
        for var in ("var(--linha)", "var(--superficie", "var(--tinta", "var(--aviso"):
            self.assertIn(var, bloco, var)
        for proibido in ("#ffffff", "#000000", "#fff", "#000"):
            self.assertNotIn(proibido, bloco.lower(), proibido)

    def test_paridade_pt_en_fr_e_zero_chaves_vazias(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertGreaterEqual(len(self.textos["en"]), 2650)
        for lang in ("en", "fr"):
            vazias = [k for k, v in self.textos[lang].items() if not str(v).strip()]
            self.assertEqual(vazias, [], f"{lang}: {vazias[:5]}")

    def test_textos_do_motor_traduzidos_nos_tres_idiomas(self):
        faltam = [k for k in ot.TEXTOS_UI if k not in self.textos["en"] or k not in self.textos["fr"]]
        self.assertEqual(faltam, [])
        for k in ot.TEXTOS_UI:
            self.assertTrue(str(self.textos["en"][k]).strip(), k)
            self.assertTrue(str(self.textos["fr"][k]).strip(), k)

    def test_chaves_novas_da_ui(self):
        for chave in ("Otimizador de parâmetros de impressão", "Não disponível:",
                      "Parâmetros que o otimizador vai mudar", "Regras ignoradas:",
                      "Otimizador de parâmetros (opt-in)",
                      "Opcional e desligado por omissão: escolhe só os pacotes que queres aplicar à cópia nova. "
                      "O ficheiro original fica intacto e cada parâmetro alterado aparece na tabela abaixo, com o motivo."):
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())


class IntegracaoPlanoAplicar(unittest.TestCase):
    """Plano real (perfis Anycubic incluídos, sem slicer): otimizador exposto e aplicado só na cópia."""

    def setUp(self):
        from servidor import servico

        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-092f2-int-")
        self.dir = Path(self.tmp.name)
        self._env = os.environ.get("PREPARAR3MF_DADOS")
        for n in ("slots.json", "regras.yaml", "calibracoes.json"):
            shutil.copy2(RAIZ / "dados-base" / n, self.dir / n)
        os.environ["PREPARAR3MF_DADOS"] = str(self.dir)
        os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"
        (self.dir / "planos").mkdir(exist_ok=True)
        servico.guardar_slots([
            {"nome": "vermelho", "marca": "Anycubic", "cor": "#c83232", "material": "PLA"},
            {"nome": "azul", "marca": "Anycubic", "cor": "#2855d8", "material": "PETG"}, {}, {}])
        self.servico = servico

    def tearDown(self):
        if self._env is None:
            os.environ.pop("PREPARAR3MF_DADOS", None)
        else:
            os.environ["PREPARAR3MF_DADOS"] = self._env
        self.tmp.cleanup()

    def _plano(self, f: Path) -> dict:
        tid, pasta = self.servico.novo_trabalho_dir()
        shutil.copy2(f, Path(pasta) / f.name)
        return self.servico.propor_trabalho(tid, "0.4", "funcional", False, impressora=IMPRESSORA)

    def test_plano_expoe_pacotes_opt_in_e_aplica_so_na_copia(self):
        f = self.dir / "pintura.3mf"
        shutil.copy2(RAIZ / "testes" / "fixtures" / "pintura-costuras-suportes.3mf", f)
        antes = f.read_bytes()
        plano = self._plano(f)
        self.assertTrue(plano.get("pode_aplicar"), plano.get("bloqueios"))
        o = plano["otimizador"]
        self.assertEqual(o["familia"], "orca")
        self.assertEqual(o["mapa_chaves"]["preenchimento"], "sparse_infill_pattern")
        disp = {p["id"] for p in o["pacotes"] if p["disponivel"]}
        self.assertIn("enchimento", disp)
        self.assertIn("multicor", disp)
        self.assertNotIn("suportes", disp)  # o fixture não tem suportes ativos
        self.assertNotIn("enable_support", {a["chave"] for a in o["alteracoes"]})
        # nada é aplicado sem escolha
        self.assertNotIn("otimizador_aplicado", plano)
        res = self.servico.aplicar_plano(plano["plano_id"], True, plano["sha256_plano"],
                                         otimizador={"pacotes": ["enchimento"]})
        self.assertEqual(f.read_bytes(), antes, "o original nunca pode mudar")
        novo = res["plano"]
        self.assertEqual(novo["otimizador_aplicado"]["pacotes"], ["enchimento"])
        info = res["resultado"]["otimizador"]
        alt = {a["chave"]: a for a in info["alteracoes"]}
        self.assertEqual(alt["sparse_infill_pattern"]["depois"], "gyroid")
        self.assertNotIn("flush_into_infill", alt)  # pacote multicor não escolhido
        with zipfile.ZipFile(novo["saida_3mf"]) as z:
            cfg = json.loads(z.read("Metadata/project_settings.config").decode("utf-8-sig"))
        for a in info["alteracoes"]:
            self.assertEqual(str(cfg[a["chave"]]), str(a["depois"]), a["chave"])
        self.assertEqual(str(cfg["flush_into_infill"]), "0")
        orig_ch = {a["chave"]: a for a in novo["diff"]["alteracoes"]}
        for a in info["alteracoes"]:
            self.assertEqual(orig_ch[a["chave"]].get("origem"), "otimizador_impressao")
        v = self.servico.validar_plano(plano["plano_id"])["validacao"]["estrutural"]
        self.assertTrue(v["ok"], v.get("erros"))

    def test_pacote_indisponivel_recusado_sem_tocar_no_original(self):
        f = self.dir / "pintura2.3mf"
        shutil.copy2(RAIZ / "testes" / "fixtures" / "pintura-costuras-suportes.3mf", f)
        antes = f.read_bytes()
        plano = self._plano(f)
        with self.assertRaises(ErroPreparacao) as ctx:
            self.servico.aplicar_plano(plano["plano_id"], True, plano["sha256_plano"],
                                       otimizador={"pacotes": ["suportes"]})
        self.assertEqual(ctx.exception.codigo, "otimizador-pacote-indisponivel")
        self.assertEqual(f.read_bytes(), antes)
        self.assertNotIn("otimizador_aplicado", self.servico.carregar_plano(plano["plano_id"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
