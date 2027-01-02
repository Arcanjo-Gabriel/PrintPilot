"""Testes da v0.9.1 — Fase 2: impacto/pré-visualização, abertura segura e definições.

Cobrem:
- aviso de calibrações inativas no painel lateral antes de guardar as cores
  lidas do slicer (mesmo texto/tradução de Avançado > Bobinas e slots);
- impacto determinístico (tabuleiros mistos, trocas de cor) e dados da
  pré-visualização 2D da reorganização por cor, sem tocar no original;
- abertura controlada após ``slicer-crash-prevenido``: só com validação
  estrutural OK, original intacto, hash do 3MF conferido e validação do mesmo
  plano; qualquer desvio continua a falhar fechado;
- exportar/importar definições: JSON único sem segredos/tokens/histórico,
  validação rigorosa de slots/assistente/calibrações/presets/regras, backup
  automático, escrita atómica e nada alterado em caso de erro;
- rotas HTTP com sessão/CSRF;
- UI segura (sem innerHTML) e paridade PT/EN/FR das chaves novas.
"""

from __future__ import annotations

import copy
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import urllib.parse
import zipfile
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base, slots_vermelho_azul_anycubic  # noqa: E402

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-091f2-amb-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"
os.environ.pop("PREPARAR3MF_REGRAS", None)
os.environ.pop("DSH_3MF_REGRAS", None)
os.environ.pop("PREPARAR3MF_CALIBRACOES", None)
os.environ.pop("DSH_3MF_CALIBRACOES", None)

from motor import caminhos  # noqa: E402
from motor import malhas_avancado as ma  # noqa: E402
from motor.abrir import abrir_plano  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from servidor import definicoes  # noqa: E402

WEB = RAIZ / "recursos" / "web"
IMPRESSORA = "Anycubic Kobra S1 Max"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _nome_seguro(prefixo: str) -> str:
    return re.sub(r"[^a-z0-9]", "", prefixo.lower())


def _3mf_multicor(path: Path, cores: tuple[str, ...] = ("#FF0000", "#00FF00")) -> None:
    """3MF sintético com um cubo por cor na mesma placa (sem model_instance)."""
    c = "#FF0000"
    df = "#00FF00"
    n = len(cores)
    objs = []
    itens = []
    for i in range(n):
        oid = i + 1
        v = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>'
                    for x, y, z in ((0, 0, 0), (10, 0, 0), (10, 20, 0), (0, 20, 0),
                                    (0, 0, 10), (10, 0, 10), (10, 20, 10), (0, 20, 10)))
        t = "".join(f'<triangle v1="{a}" v2="{b}" v3="{c_}"/>' for a, b, c_ in (
            (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
            (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)))
        objs.append(f'<object id="{oid}" type="model"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>')
        itens.append(f'<item objectid="{oid}" transform="1 0 0 0 1 0 0 0 1 {50 + i * 100} 50 0" printable="1"/>')
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
           f'<resources>{"".join(objs)}</resources><build>{"".join(itens)}</build></model>')
    ms_objs = "".join(f'<object id="{i + 1}"><metadata key="extruder" value="{i + 1}"/></object>'
                      for i in range(n))
    asm = "".join(f'<assemble_item object_id="{i + 1}" instance_id="0" '
                  f'transform="1 0 0 0 1 0 0 0 1 {50 + i * 100} 50 0" offset="0 0 0"/>' for i in range(n))
    ms = ('<?xml version="1.0" encoding="UTF-8"?><config>' + ms_objs +
          '<plate><metadata key="plater_id" value="1"/></plate>'
          '<assemble>' + asm + '</assemble></config>')
    proj = json.dumps({"filament_colour": list(cores),
                       "printable_area": ["0x0", "250x0", "250x250", "0x250"],
                       "printable_height": "250"})
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        z.writestr("Metadata/model_settings.config", ms)
        z.writestr("Metadata/project_settings.config", proj)
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class ImpactoEPrevia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f2-reorg-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_impacto_deterministico_papeis_e_trocas(self):
        f = self.dir / "multi.3mf"
        _3mf_multicor(f, ("#FF0000", "#00FF00", "#0000FF"))
        antes = _sha(f)
        prev = ma.prever_reorganizacao(f)
        self.assertTrue(prev.get("ok"), prev.get("motivo"))
        self.assertEqual(_sha(f), antes, "prever não pode alterar o original")
        self.assertEqual(prev["total_tabuleiros"], 3)
        imp = prev["impacto"]
        self.assertEqual(imp["tabuleiros_antes"], 1)
        self.assertEqual(imp["tabuleiros_depois"], 3)
        self.assertEqual(imp["pecas"], 3)
        # 3 cores na mesma placa: 2 trocas consecutivas e 1 tabuleiro misto
        self.assertEqual(imp["mistos_antes"], 1)
        self.assertEqual(imp["mistos_depois"], 0)
        self.assertEqual(imp["mistos_eliminados"], 1)
        self.assertEqual(imp["trocas_antes"], 2)
        self.assertEqual(imp["trocas_depois"], 0)
        self.assertEqual(imp["trocas_eliminadas"], 2)
        self.assertIn("determinística", imp["nota"])
        self.assertIn("Não inclui gramas de purga", imp["nota"])
        # segunda chamada devolve o mesmo (determinístico)
        prev2 = ma.prever_reorganizacao(f)
        self.assertEqual(prev2["impacto"], imp)
        self.assertEqual(prev2["previa"], prev["previa"])

    def test_previa_mesa_cores_caixas_e_plater_id(self):
        f = self.dir / "multi.3mf"
        _3mf_multicor(f, ("#FF0000", "#00FF00"))
        prev = ma.prever_reorganizacao(f)
        p = prev["previa"]
        self.assertEqual(p["schema"], 1)
        self.assertEqual(p["unidade"], "mm")
        self.assertEqual(p["mesa"]["largura_mm"], 250.0)
        self.assertEqual(p["mesa"]["altura_mm"], 250.0)
        self.assertIn("origem", p["mesa"])
        self.assertEqual(p["cores"], {"1": "#FF0000", "2": "#00FF00"})
        # antes: uma placa real (plater_id 1), mista, com as duas peças
        self.assertEqual(len(p["antes"]), 1)
        pa = p["antes"][0]
        self.assertEqual(pa["plater_id"], 1)
        self.assertTrue(pa["mistos"])
        self.assertEqual(pa["trocas"], 1)
        self.assertEqual(pa["cores"], [1, 2])
        self.assertEqual(len(pa["caixas"]), 2)
        self.assertEqual(sorted(c["cor"] for c in pa["caixas"]), ["#00FF00", "#FF0000"])
        for c in pa["caixas"]:
            self.assertEqual(set(c), {"objeto", "cor", "cor_indice", "x_mm", "y_mm", "w_mm", "h_mm",
                                      "nome", "pintada", "nao_manifold", "arestas_nao_manifold",
                                      "altura_camada_mm", "altura_camada_diferente"})
            self.assertIn(c["cor_indice"], (1, 2))
            self.assertGreater(c["w_mm"], 0)
            self.assertGreater(c["h_mm"], 0)
        # depois: duas placas, uma por cor, sem mistos nem trocas
        self.assertEqual(len(p["depois"]), 2)
        self.assertEqual([x["plater_id"] for x in p["depois"]], [1, 2])
        for pl in p["depois"]:
            self.assertFalse(pl["mistos"])
            self.assertEqual(pl["trocas"], 0)
            self.assertEqual(len(pl["caixas"]), 1)
            self.assertEqual(pl["caixas"][0]["cor"], pl["cor"])
        self.assertFalse(p["truncado"])
        self.assertEqual(p["max_caixas"], 600)

    def test_placa_unica_com_model_instance_mantem_plater_id(self):
        """Placas reais com <model_instance>: o antes usa o plater_id declarado."""
        f = self.dir / "placa-mista.3mf"
        _3mf_multicor(f, ("#111111", "#222222"))
        # reescrever o model_settings para declarar uma única placa com as
        # duas instâncias (formato dos slicers reais)
        with zipfile.ZipFile(f) as z:
            membros = {n: z.read(n) for n in z.namelist()}
        ms = ('<?xml version="1.0" encoding="UTF-8"?><config>'
              '<object id="1"><metadata key="extruder" value="1"/></object>'
              '<object id="2"><metadata key="extruder" value="2"/></object>'
              '<plate><metadata key="plater_id" value="7"/><metadata key="plater_name" value="mista"/>'
              '<model_instance><metadata key="object_id" value="1"/><metadata key="instance_id" value="0"/></model_instance>'
              '<model_instance><metadata key="object_id" value="2"/><metadata key="instance_id" value="0"/></model_instance>'
              '</plate><assemble></assemble></config>')
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in membros.items():
                z.writestr(n, ms if n == "Metadata/model_settings.config" else d)
        prev = ma.prever_reorganizacao(f)
        self.assertTrue(prev.get("ok"), prev.get("motivo"))
        self.assertEqual(prev["previa"]["antes"][0]["plater_id"], 7)
        self.assertEqual(prev["impacto"]["mistos_antes"], 1)

    def test_limite_de_caixas_trunca_a_previa(self):
        placas = [{"plater_id": i, "mistos": False, "trocas": 0, "cores": [1], "cor": "#ffffff",
                   "ajustado": False, "caixas": [{"objeto": str(k)} for k in range(3)]}
                  for i in range(1, 6)]
        saida, truncado = ma._limitar_prevista(placas, max_caixas=4)
        self.assertTrue(truncado)
        self.assertEqual(sum(len(p["caixas"]) for p in saida), 4)
        saida, truncado = ma._limitar_prevista(placas, max_caixas=100)
        self.assertFalse(truncado)
        self.assertEqual(sum(len(p["caixas"]) for p in saida), 15)


class _BasePlano(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f2-abrir-")
        self.dir = Path(self.tmp.name)
        self.saidas = self.dir / "saidas"
        self.pasta = self.saidas / "plano-1"
        self.pasta.mkdir(parents=True)
        self.saida = self.pasta / "novo.3mf"
        self.saida.write_bytes(b"3mf preparado de teste")
        self.sha = _sha(self.saida)
        self.original = self.dir / "original.3mf"
        self.original.write_bytes(b"3mf original de teste")
        self.sha_original = _sha(self.original)
        self.plano = {
            "schema": 1, "plano_id": "plano-1",
            "aplicado_em": "2026-12-26T22:00:00+00:00",
            "saida_3mf": str(self.saida),
            "caminho_entrada": str(self.original),
            "sha256_original": self.sha_original,
            "opcoes": {"impressora": IMPRESSORA, "marca_id": "anycubic"},
            "validacao": {
                "valido": False, "plano_id": "plano-1",
                "arquivo_saida": str(self.saida),
                "arquivo_saida_sha256": self.sha,
                "estrutural": {"ok": True, "original_intacto": True,
                               "membros_protegidos_verificados": True, "membros_protegidos_iguais": True},
                "fatiamento": {"ok": False, "prevenido": True, "codigo": "slicer-crash-prevenido",
                               "mensagem": "Evitado por segurança."},
            },
        }
        self.plano_path = self.pasta / "plano.json"
        self._gravar()

    def tearDown(self):
        self.tmp.cleanup()

    def _gravar(self, plano=None):
        self.plano_path.write_text(json.dumps(plano or self.plano, ensure_ascii=False), encoding="utf-8")

    def _abrir(self, plano=None):
        if plano is not None:
            self._gravar(plano)
        with patch("ponte_slicer.cli.abrir_no_slicer", return_value={"mensagem": "aberto"}) as abrir:
            res = abrir_plano(str(self.plano_path), raiz_saidas=self.saidas)
        return res, abrir

    def _erro(self, codigo, plano=None):
        if plano is not None:
            self._gravar(plano)
        with patch("ponte_slicer.cli.abrir_no_slicer") as abrir:
            with self.assertRaises(ErroPreparacao) as cm:
                abrir_plano(str(self.plano_path), raiz_saidas=self.saidas)
            abrir.assert_not_called()
        self.assertEqual(cm.exception.codigo, codigo, cm.exception.mensagem)


class AberturaSegura(_BasePlano):
    def test_abre_com_estrutural_ok_e_fatiamento_prevenido(self):
        res, abrir = self._abrir()
        abrir.assert_called_once_with(self.saida.resolve(), perfil_dir=None)
        self.assertTrue(res["ok"])
        self.assertTrue(res["nunca_impresso"])
        self.assertEqual(res["abertura_estrutural"]["prevenido"], True)
        self.assertEqual(res["abertura_estrutural"]["codigo"], "slicer-crash-prevenido")
        self.assertEqual(res["arquivo_sha256"], self.sha)

    def test_mesmo_caso_com_codigo_sem_flag_prevenido(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["fatiamento"] = {"ok": False, "codigo": "slicer-crash-prevenido"}
        res, abrir = self._abrir(p)
        self.assertTrue(res["ok"])
        abrir.assert_called_once()

    def test_nao_abre_se_o_3mf_mudou(self):
        self._gravar()
        self.saida.write_bytes(b"alterado")
        self._erro("saida-alterada-desde-validar")

    def test_nao_abre_sem_estrutural_ok(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["estrutural"]["ok"] = False
        self._erro("validacao-estrutural-falhou", p)

    def test_nao_abre_sem_original_intacto(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["estrutural"]["original_intacto"] = False
        self._erro("validacao-estrutural-falhou", p)

    def test_nao_abre_se_original_mudou(self):
        self.original.write_bytes(b"original alterado")
        self._erro("original-alterado")

    def test_nao_abre_se_membros_protegidos_mudaram(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["estrutural"]["membros_protegidos_iguais"] = False
        self._erro("validacao-estrutural-falhou", p)

    def test_fatiamento_falhado_normal_nao_abre(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["fatiamento"] = {"ok": False, "codigo": "slicer-crash", "mensagem": "fechou"}
        self._erro("validacao-em-falta", p)

    def test_validacao_de_outro_plano_nao_abre(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["plano_id"] = "outro"
        self._erro("validacao-de-outro-plano", p)

    def test_sem_hash_nao_abre(self):
        p = copy.deepcopy(self.plano)
        p["validacao"].pop("arquivo_saida_sha256")
        self._erro("validacao-sem-hash", p)

    def test_hash_invalido_nao_abre(self):
        p = copy.deepcopy(self.plano)
        p["validacao"]["arquivo_saida_sha256"] = "abc"
        self._erro("validacao-sem-hash", p)
        p = copy.deepcopy(self.plano)
        p["validacao"]["arquivo_saida_sha256"] = "0" * 64
        self._erro("saida-alterada-desde-validar", p)


class _DefinicoesBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f2-defs-")
        self.dir = Path(self.tmp.name)
        self.dados = self.dir / "dados"
        self.dados.mkdir()
        self.regras = self.dir / "regras.yaml"
        self.env = patch.dict(os.environ, {
            "PREPARAR3MF_DADOS": str(self.dados),
            "PREPARAR3MF_REGRAS": str(self.regras),
            "PREPARAR3MF_CALIBRACOES": "",
            "DSH_3MF_CALIBRACOES": "",
        })
        self.env.start()
        os.environ.pop("PREPARAR3MF_CALIBRACOES", None)
        os.environ.pop("DSH_3MF_CALIBRACOES", None)
        caminhos._RESOLVIDO.clear()
        self._semear()

    def tearDown(self):
        caminhos._RESOLVIDO.clear()
        self.env.stop()
        self.tmp.cleanup()

    def _semear(self):
        d = self.dados
        (d / "slots.json").write_text(json.dumps([
            {"indice": 1, "nome": "vermelho", "marca": "Anycubic", "cor": "#c83232", "material": "PLA"},
            {"indice": 2, "nome": "azul", "marca": "Anycubic", "cor": "#2855d8", "material": "PETG"},
            {"indice": 3, "nome": "", "marca": "", "cor": "", "material": ""},
            {"indice": 4, "nome": "", "marca": "", "cor": "", "material": ""},
        ], ensure_ascii=False), encoding="utf-8")
        (d / "assistente.json").write_text(json.dumps({
            "concluido": True, "impressora": IMPRESSORA, "impressora_id": IMPRESSORA,
            "marca": "Anycubic", "marca_id": "anycubic", "bico_mm": "0.4",
            "tema": "escuro", "cor_destaque": "azul", "verificar_atualizacoes": False,
            "slicers_exe": {"anycubic": "C:/slicer/AnycubicSlicerNext.exe"},
            "ia_config": {"fornecedor": "nao-importar"},
        }, ensure_ascii=False), encoding="utf-8")
        cal = {
            "id": "11111111-1111-1111-1111-111111111111",
            "slot": 1, "nome": "PLA vermelho", "material": "PLA", "bico_mm": "0.4",
            "impressora": IMPRESSORA, "marca": "anycubic", "origem": "medicao", "aceite": True,
            "fonte": "torre de temperatura", "data": "2026-12-01", "bobina_marca": "Anycubic",
            "bobina_cor": "#c83232", "bobina_nome": "vermelho",
            "temperatura_c": 215, "temperatura_primeira_camada_c": 220, "flow_ratio": 1.0,
            "fluxo_maximo_mm3_s": 12.0, "pressure_advance": 0.0,
        }
        (d / "calibracoes.json").write_text(json.dumps({"schema": 3, "calibracoes": [cal]}, ensure_ascii=False), encoding="utf-8")
        (d / "presets_trabalho.json").write_text(json.dumps({
            "schema": 1, "revisao": 2,
            "presets": [{"id": "p1", "nome": "Rápido", "criado_em": "2026-12-01T00:00:00Z",
                         "atualizado_em": "2026-12-01T00:00:00Z",
                         "opcoes": {"bico_mm": "0.4", "objetivo": "rapidez", "usar_ia": False,
                                    "tipo_peca": "funcional", "nota_utilizador": "teste"}}],
        }, ensure_ascii=False), encoding="utf-8")
        self.regras.write_text(
            (RAIZ / "dados-base" / "regras.yaml").read_text(encoding="utf-8"),
            encoding="utf-8")
        (d / "segredos").mkdir()
        (d / "segredos" / "ia_chave.dpapi").write_bytes(b"SEGREDO-NAO-EXPORTAR")
        (d / "logs").mkdir()
        (d / "logs" / "app.log").write_text("TOKEN-SECRETO", encoding="utf-8")
        (d / "planos").mkdir()
        (d / "planos" / "plano-1.json").write_text('{"plano_id":"plano-1"}', encoding="utf-8")

    def _exportar(self, **kw):
        return definicoes.exportar_definicoes(destino=self.dir, **kw)


class ExportarDefinicoes(_DefinicoesBase):
    def test_exporta_json_portatil_sem_segredos_nem_historico(self):
        r = self._exportar()
        self.assertTrue(r["ok"], r.get("mensagem"))
        self.assertTrue(Path(r["ficheiro"]).is_file())
        self.assertEqual(r["schema"], 1)
        self.assertTrue(r["nome"].startswith("PrintPilot-definicoes-"))
        texto = Path(r["ficheiro"]).read_text(encoding="utf-8")
        doc = json.loads(texto)
        self.assertEqual(doc["marcador"], "printpilot-definicoes")
        self.assertEqual(doc["schema"], 1)
        defs = doc["definicoes"]
        self.assertEqual(set(defs), {"slots", "assistente", "calibracoes", "presets_trabalho", "regras"})
        for proibido in ("SEGREDO-NAO-EXPORTAR", "TOKEN-SECRETO", "ia_config", "segredos", "planos", "logs", "tokens"):
            self.assertNotIn(proibido, texto)
        self.assertEqual(len(defs["slots"]), 4)
        self.assertEqual(defs["slots"][0]["cor"], "#c83232")
        self.assertEqual(defs["assistente"]["tema"], "escuro")
        self.assertEqual(defs["assistente"]["cor_destaque"], "azul")
        self.assertNotIn("ia_config", defs["assistente"])
        self.assertEqual(defs["assistente"]["slicers_exe"]["anycubic"], "C:/slicer/AnycubicSlicerNext.exe")
        self.assertEqual(len(defs["calibracoes"]["calibracoes"]), 1)
        self.assertEqual(defs["presets_trabalho"]["presets"][0]["nome"], "Rápido")
        self.assertIn("schema:", defs["regras"]["texto"])
        self.assertEqual(r["contagem"]["slots"], 4)
        self.assertEqual(r["contagem"]["calibracoes"], 1)
        self.assertEqual(r["contagem"]["presets"], 1)

    def test_exportar_nao_sobrescreve(self):
        r1 = self._exportar(nome="defs.json")
        r2 = self._exportar(nome="defs.json")
        self.assertTrue(r1["ok"] and r2["ok"])
        self.assertNotEqual(r1["ficheiro"], r2["ficheiro"])
        self.assertTrue(Path(r2["ficheiro"]).name.endswith("-2.json"))
        self.assertTrue(Path(r1["ficheiro"]).is_file())


class ImportarDefinicoes(_DefinicoesBase):
    def _doc(self, alterar=None):
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        if alterar:
            alterar(doc)
        return doc

    def _importar(self, doc):
        return definicoes.importar_definicoes(json.dumps(doc, ensure_ascii=False))

    def test_importa_aplica_e_faz_backup_automatico(self):
        def muda(d):
            d["definicoes"]["assistente"]["tema"] = "claro"
            d["definicoes"]["assistente"]["cor_destaque"] = "laranja"
            d["definicoes"]["slots"][0]["nome"] = "importado"
            d["definicoes"]["presets_trabalho"]["presets"][0]["nome"] = "Novo nome"
        doc = self._doc(muda)
        r = self._importar(doc)
        self.assertTrue(r["ok"], r.get("mensagem"))
        self.assertIn("slots.json", r["aplicados"])
        self.assertIn("assistente.json", r["aplicados"])
        self.assertIn("calibracoes.json", r["aplicados"])
        self.assertIn("presets_trabalho.json", r["aplicados"])
        self.assertIn("regras.yaml", r["aplicados"])
        self.assertEqual(r["aparencia"], {"tema": "claro", "cor_destaque": "laranja"})
        # slots e assistente aplicados
        slots = json.loads((self.dados / "slots.json").read_text(encoding="utf-8"))
        self.assertEqual(slots[0]["nome"], "importado")
        ass = json.loads((self.dados / "assistente.json").read_text(encoding="utf-8"))
        self.assertEqual(ass["tema"], "claro")
        self.assertEqual(ass["cor_destaque"], "laranja")
        self.assertEqual(ass["impressora"], IMPRESSORA)
        # presets: revisão incrementada e nome novo
        pres = json.loads((self.dados / "presets_trabalho.json").read_text(encoding="utf-8"))
        self.assertEqual(pres["revisao"], 3)
        self.assertEqual(pres["presets"][0]["nome"], "Novo nome")
        # backup automático com manifesto e os ficheiros anteriores
        self.assertTrue(r["backup"])
        bdir = Path(r["backup"])
        self.assertTrue(bdir.is_dir())
        self.assertTrue((bdir / "manifesto.json").is_file())
        for nome in ("slots.json", "assistente.json", "calibracoes.json", "presets_trabalho.json", "regras.yaml"):
            self.assertTrue((bdir / nome).is_file(), nome)
        self.assertEqual(json.loads((bdir / "slots.json").read_text(encoding="utf-8"))[0]["nome"], "vermelho")
        # segredos e histórico intactos
        self.assertEqual((self.dados / "segredos" / "ia_chave.dpapi").read_bytes(), b"SEGREDO-NAO-EXPORTAR")
        self.assertEqual((self.dados / "logs" / "app.log").read_text(encoding="utf-8"), "TOKEN-SECRETO")
        self.assertTrue((self.dados / "planos" / "plano-1.json").is_file())

    def test_importa_documento_ja_interpretado(self):
        doc = self._doc(lambda d: d["definicoes"]["slots"][0].__setitem__("nome", "dict"))
        r = definicoes.importar_definicoes(doc)
        self.assertTrue(r["ok"])
        self.assertEqual(json.loads((self.dados / "slots.json").read_text(encoding="utf-8"))[0]["nome"], "dict")
        # documento não-objeto ou fora do limite continua a falhar fechado
        with self.assertRaises(ErroPreparacao):
            definicoes.importar_definicoes([])
        grande = copy.deepcopy(doc)
        grande["definicoes"]["assistente"]["impressora"] = "x" * (definicoes.LIMITE_BYTES)
        with self.assertRaises(ErroPreparacao) as cm:
            definicoes.importar_definicoes(grande)
        self.assertEqual(cm.exception.codigo, "definicoes-grande")

    def test_importa_do_formato_bytes(self):
        doc = self._doc(lambda d: d["definicoes"]["slots"][0].__setitem__("nome", "bytes"))
        r = definicoes.importar_definicoes(json.dumps(doc, ensure_ascii=False).encode("utf-8"))
        self.assertTrue(r["ok"])
        self.assertEqual(json.loads((self.dados / "slots.json").read_text(encoding="utf-8"))[0]["nome"], "bytes")

    def test_falha_fechado_em_documentos_invalidos(self):
        base = self._doc()
        casos = []

        def add(nome, fn):
            d = copy.deepcopy(base)
            fn(d)
            casos.append((nome, d))

        add("json-invalido", lambda d: None)
        add("marcador", lambda d: d.__setitem__("marcador", "outro"))
        add("schema", lambda d: d.__setitem__("schema", 2))
        add("sem-definicoes", lambda d: d.pop("definicoes"))
        add("seccao-proibida", lambda d: d["definicoes"].__setitem__("segredos", {}))
        add("ia-na-definicoes", lambda d: d["definicoes"].__setitem__("ia_config", {}))
        add("logs", lambda d: d["definicoes"].__setitem__("logs", []))
        add("historico", lambda d: d["definicoes"].__setitem__("historico", []))
        add("slots-5", lambda d: d["definicoes"].__setitem__(
            "slots", d["definicoes"]["slots"] + [{"indice": 5, "nome": "", "marca": "", "cor": "", "material": ""}]))
        add("slot-material", lambda d: d["definicoes"]["slots"][0].__setitem__("material", "PLA++"))
        add("slot-cor", lambda d: d["definicoes"]["slots"][0].__setitem__("cor", "vermelho"))
        add("slot-tipo", lambda d: d["definicoes"]["slots"][0].__setitem__("nome", 123))
        add("assistente-tipo", lambda d: d["definicoes"].__setitem__("assistente", []))
        add("tema", lambda d: d["definicoes"]["assistente"].__setitem__("tema", "roxo"))
        add("cor-destaque", lambda d: d["definicoes"]["assistente"].__setitem__("cor_destaque", "#ff0000"))
        add("verificar-tipo", lambda d: d["definicoes"]["assistente"].__setitem__("verificar_atualizacoes", "sim"))
        add("bico", lambda d: d["definicoes"]["assistente"].__setitem__("bico_mm", "0.3"))
        add("calibracoes-tipo", lambda d: d["definicoes"].__setitem__("calibracoes", []))
        add("calibracao-nao-objeto", lambda d: d["definicoes"]["calibracoes"].__setitem__("calibracoes", ["x"]))
        add("calibracao-valor", lambda d: d["definicoes"]["calibracoes"]["calibracoes"][0].__setitem__("temperatura_c", 9999))
        add("calibracao-sem-aceite", lambda d: d["definicoes"]["calibracoes"]["calibracoes"][0].__setitem__("aceite", False))
        add("calibracao-duplicada", lambda d: d["definicoes"]["calibracoes"].__setitem__(
            "calibracoes", d["definicoes"]["calibracoes"]["calibracoes"] * 2))
        add("presets-tipo", lambda d: d["definicoes"].__setitem__("presets_trabalho", []))
        add("preset-sem-nome", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0].__setitem__("nome", ""))
        add("preset-id-duplicado", lambda d: d["definicoes"]["presets_trabalho"]["presets"].append(
            copy.deepcopy(d["definicoes"]["presets_trabalho"]["presets"][0])))
        add("preset-opcao-desconhecida", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0]["opcoes"].__setitem__("x", "y"))
        add("preset-bico", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0]["opcoes"].__setitem__("bico_mm", "0.3"))
        add("preset-usar-ia", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0]["opcoes"].__setitem__("usar_ia", "sim"))
        add("preset-tipo-peca", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0]["opcoes"].__setitem__("tipo_peca", "alien"))
        add("preset-nota-longa", lambda d: d["definicoes"]["presets_trabalho"]["presets"][0]["opcoes"].__setitem__("nota_utilizador", "x" * 301))
        add("regras-tipo", lambda d: d["definicoes"].__setitem__("regras", {"texto": 1}))
        add("regras-yaml", lambda d: d["definicoes"].__setitem__("regras", {"texto": "schema: [sem fechar"}))
        add("regras-yaml-invalido", lambda d: d["definicoes"].__setitem__("regras", {"texto": "schema: 1\nversao: 0\n"}))

        antes = {n: (self.dados / n).read_bytes() for n in ("slots.json", "assistente.json", "calibracoes.json", "presets_trabalho.json")}
        regras_antes = self.regras.read_bytes()
        for nome, doc in casos:
            with self.subTest(caso=nome):
                if nome == "json-invalido":
                    with self.assertRaises(ErroPreparacao):
                        definicoes.importar_definicoes("{nao e json")
                else:
                    with self.assertRaises(ErroPreparacao):
                        self._importar(doc)
                for n, b in antes.items():
                    self.assertEqual((self.dados / n).read_bytes(), b, f"{nome} alterou {n}")
                self.assertEqual(self.regras.read_bytes(), regras_antes, f"{nome} alterou regras")
        self.assertFalse((self.dados / "backups").exists(), "uma importação inválida não pode criar backup")

    def test_limite_de_tamanho(self):
        grande = " " * (definicoes.LIMITE_BYTES + 1)
        with self.assertRaises(ErroPreparacao) as cm:
            definicoes.importar_definicoes("{" + grande + "}")
        self.assertEqual(cm.exception.codigo, "definicoes-grande")

    def test_exportar_maiusculas_nao_exporta_chave_de_ia(self):
        # mesmo que assistente.json tenha campos extra, não saem no export
        r = self._exportar()
        texto = Path(r["ficheiro"]).read_text(encoding="utf-8")
        self.assertNotIn("nao-importar", texto)
        self.assertNotIn("SEGREDO", texto)


class HTTPDefinicoes(_DefinicoesBase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_srv = tempfile.TemporaryDirectory(prefix="p3mf-091f2-http-")
        cls.home = Path(cls.tmp_srv.name) / "home"
        cls.home.mkdir()
        (cls.home / "Downloads").mkdir()
        cls.env_srv = patch.dict(os.environ, {
            "PREPARAR3MF_DADOS": cls.tmp_srv.name,
            "PREPARAR3MF_HOME": str(cls.home),
            "HOME": str(cls.home),
            "USERPROFILE": str(cls.home),
            "DSH_HOME": str(Path(cls.tmp_srv.name) / "dsh"),
            "PREPARAR3MF_IGNORAR_SLICER": "1",
            "PREPARAR3MF_REGRAS": str(Path(cls.tmp_srv.name) / "regras.yaml"),
        })
        cls.env_srv.start()
        for k in ("PREPARAR3MF_CALIBRACOES", "DSH_3MF_CALIBRACOES"):
            os.environ.pop(k, None)
        caminhos._RESOLVIDO.clear()
        copiar_dados_base(Path(cls.tmp_srv.name))
        from motor import regras as _regras
        _regras.limpar_cache()
        from servidor.http import ServidorLocal
        cls.srv = ServidorLocal(port=0, abrir_browser=False)
        cls.srv.iniciar(abrir=False)
        c = http.client.HTTPConnection("127.0.0.1", cls.srv.porta, timeout=30)
        c.request("GET", "/?token=" + urllib.parse.quote(cls.srv.token))
        r = c.getresponse(); r.read()
        assert r.status == 303, r.status
        cls.cookie = r.getheader("Set-Cookie").split(";")[0]
        c.close()
        cls.post = {"Cookie": cls.cookie, "X-Preparar3mf": "1"}

    @classmethod
    def tearDownClass(cls):
        try:
            cls.srv.httpd.shutdown(); cls.srv.httpd.server_close()
        finally:
            cls.env_srv.stop(); cls.tmp_srv.cleanup()
            caminhos._RESOLVIDO.clear()
            from motor import regras as _regras
            _regras.limpar_cache()

    def _req(self, metodo, rota, headers=None, corpo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.porta, timeout=60)
        h = dict(headers or {})
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo, ensure_ascii=False).encode("utf-8"); h["Content-Type"] = "application/json"
        c.request(metodo, rota, body=corpo, headers=h)
        r = c.getresponse(); dados = r.read(); c.close()
        try:
            obj = json.loads(dados)
        except ValueError:
            obj = {"_bruto": dados}
        return r.status, obj, dados

    def test_rotas_exigem_sessao_e_csrf(self):
        for metodo, rota, corpo in (("GET", "/api/definicoes/exportar", None),
                                    ("POST", "/api/definicoes/exportar", {}),
                                    ("POST", "/api/definicoes/importar", {"definicoes": "{}"})):
            st, _, _ = self._req(metodo, rota, {}, corpo)
            self.assertEqual(st, 401, (metodo, rota))
        st, _, _ = self._req("POST", "/api/definicoes/exportar", {"Cookie": self.cookie}, {})
        self.assertEqual(st, 403)
        st, _, _ = self._req("POST", "/api/definicoes/importar", {"Cookie": self.cookie}, {"definicoes": "{}"})
        self.assertEqual(st, 403)
        st, _, _ = self._req("POST", "/api/definicoes/exportar",
                             {"Cookie": self.cookie, "X-Preparar3mf": "1", "Origin": "http://evil.example"}, {})
        self.assertEqual(st, 403)

    def test_exportar_e_importar_pela_rota(self):
        st, obj, _ = self._req("GET", "/api/definicoes/exportar", {"Cookie": self.cookie})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])
        self.assertTrue(str(Path(obj["ficheiro"]).resolve()).startswith(str(Path(self.home).resolve())),
                        "a exportação da rota tem de ficar no HOME temporário do teste, nunca no Downloads real")
        doc = json.loads(Path(obj["ficheiro"]).read_text(encoding="utf-8"))
        doc["definicoes"]["assistente"]["tema"] = "claro"
        doc["definicoes"]["assistente"]["cor_destaque"] = "laranja"
        st, obj, _ = self._req("POST", "/api/definicoes/importar", self.post, {"definicoes": json.dumps(doc)})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])
        self.assertEqual(obj["aparencia"], {"tema": "claro", "cor_destaque": "laranja"})
        # o mesmo documento enviado como objeto (caminho da UI) também importa
        doc["definicoes"]["assistente"]["cor_destaque"] = "azul"
        st, obj, _ = self._req("POST", "/api/definicoes/importar", self.post, {"documento": doc})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])
        # um envelope grande (mas com documento dentro do limite de 2 MB) chega
        # ao validador de definições em vez de ser cortado pelo limite genérico
        lixo = json.dumps({"marcador": "errado", "schema": 1, "definicoes": {"x": "y" * (1700 * 1024)}})
        st, obj, _ = self._req("POST", "/api/definicoes/importar", self.post, {"documento": json.loads(lixo)})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "definicoes-invalidas")
        # uma importação inválida devolve 400 e não altera
        antes = Path(self.tmp_srv.name, "slots.json").read_bytes()
        st, obj, _ = self._req("POST", "/api/definicoes/importar", self.post,
                               {"definicoes": json.dumps({"marcador": "errado"})})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "definicoes-invalidas")
        self.assertEqual(Path(self.tmp_srv.name, "slots.json").read_bytes(), antes)


class UITestes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        catalogo = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = catalogo.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = catalogo.index(";\n  const REGRAS", a)
        cls.textos = json.loads(catalogo[a:b])
        ra = catalogo.index("const REGRAS = ") + len("const REGRAS = ")
        rb = catalogo.index(";\n  const ATRIBUTOS", ra)
        cls.regras = json.loads(catalogo[ra:rb])

    def _bloco(self, assinatura: str) -> str:
        inicio = self.app.index(assinatura)
        resto = self.app[inicio + len(assinatura):]
        m = re.search(r"\n(?:async )?function ", resto)
        return self.app[inicio:inicio + len(assinatura) + (m.start() if m else len(resto))]

    def test_aviso_calibracoes_inativas_no_painel_lateral_antes_de_guardar(self):
        bloco = self._bloco("async function aplicarCoresDoSlicerLateral(")
        for trecho in ("idsCalibAtivas(estado.slots, cals)", "idsCalibAtivas(draft, cals)",
                       "perdem", "Estas calibrações deixam de estar ligadas à bobina atual:",
                       "Podes confirmar a bobina em Calibrações depois de guardar.",
                       "await pedirConfirmacao(", "Guardar as cores lidas nos slots?"):
            self.assertIn(trecho, bloco, trecho)
        # o cálculo das calibrações perdidas acontece antes da confirmação
        self.assertLess(bloco.index("const perdem ="), bloco.index("await pedirConfirmacao("))
        self.assertLess(bloco.index("perdem.map(descricaoCalibCurta)"), bloco.index("await pedirConfirmacao("))
        # depois de guardar há toast de aviso com chave traduzida
        self.assertIn("Slots guardados com as cores lidas do slicer, mas há calibrações inativas.", bloco)
        # o aviso usa a mesma frase/tradução de Avançado > Bobinas e slots
        self.assertEqual(self.app.count("Estas calibrações deixam de estar ligadas à bobina atual:"), 2)

    def test_funcoes_impacto_e_previa_seguras_e_acessiveis(self):
        for nome in ("blocoImpactoReorganizacao", "blocoPreviaReorganizacao", "desenharPlacaReorg",
                     "validacaoAberturaEstrutural", "podeAbrirPlano"):
            self.assertIn(f"function {nome}(", self.app)
        for nome in ("blocoImpactoReorganizacao", "blocoPreviaReorganizacao", "desenharPlacaReorg"):
            bloco = self._bloco(f"function {nome}(")
            for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
                self.assertNotIn(proibido, bloco, f"{nome} não pode usar {proibido}")
        previa = self._bloco("function blocoPreviaReorganizacao(")
        for trecho in ("role: 'group'", "aria-pressed", "Antes (original)", "Depois (reorganizado por cor)",
                       "desenharPlacaReorg(pl, mesa, p.margem_mm)", "corSegura(cores[k])", "limpar(palco)"):
            self.assertIn(trecho, previa, trecho)
        desenho = self._bloco("function desenharPlacaReorg(")
        self.assertIn("createElementNS(SVG_NS, 'svg')", desenho)
        self.assertIn("altura - (yTopo + h)", desenho)  # y invertido do 3MF para SVG
        self.assertIn("reorg-mesa", desenho)
        self.assertIn("reorg-caixa", desenho)
        # alternância funcional
        self.assertIn("escolher('antes')", previa)
        self.assertIn("escolher('depois')", previa)

    def test_abertura_segura_no_resultado_e_historico(self):
        self.assertIn("prevenido === true || fat.codigo === 'slicer-crash-prevenido'", self.app)
        resultado = self._bloco("function renderResultado(")
        self.assertIn("validacaoAberturaEstrutural(validacao, plano)", resultado)
        self.assertIn("Fatiamento de teste evitado por segurança", resultado)
        self.assertIn("btn-resultado-abrir", resultado)
        self.assertIn("Abrir no slicer", resultado)
        pode = self._bloco("function podeAbrirPlano(")
        self.assertIn("validacaoAberturaEstrutural(v, plano)", pode)
        abrir = self._bloco("async function abrirResultado(")
        self.assertIn("validacaoAberturaEstrutural(plano.validacao, plano)", abrir)
        # o bloco de abertura segura não desativa o botão (ao contrário do branch de falha)
        inicio = resultado.index("if (aberturaEstrutural) {")
        fim = resultado.index("} else if (valido) {", inicio)
        trecho = resultado[inicio:fim]
        self.assertIn("btnAbrir.addEventListener('click', abrirResultado)", trecho)
        self.assertNotIn("disabled: true", trecho)

    def test_painel_dados_tem_exportar_e_importar_com_confirmacao(self):
        dados = self._bloco("function renderPainelDados(")
        for trecho in ("btn-exportar-definicoes", "btn-importar-definicoes", "input-importar-definicoes",
                       "Exportar definições", "Importar definições",
                       "accept: '.json,application/json'",
                       "api('POST', '/api/definicoes/exportar'", "api('POST', '/api/definicoes/importar'",
                       "Importar definições?", "await pedirConfirmacao(", "pedirConfirmacao({",
                       "backup automático", "aplicarAparenciaLocal(r.aparencia", "await carregarInicial()",
                       "{ documento }", "O ficheiro não contém JSON válido. Nada foi alterado."):
            self.assertIn(trecho, dados, trecho)
        self.assertLess(dados.index("await pedirConfirmacao("), dados.index("api('POST', '/api/definicoes/importar'"))

    def test_css_das_novas_classes_e_tema(self):
        for classe in (".reorg-impacto", ".reorg-impacto-linha", ".reorg-previa", ".reorg-previa-acoes",
                       ".reorg-previa-palco", ".reorg-previa-placa", ".reorg-previa-svg", ".reorg-mesa",
                       ".reorg-caixa", ".reorg-previa-legenda"):
            self.assertIn(classe + " {", self.css, classe)
        # cores da mesa/caixas vêm das variáveis de tema, sem cor fixa de fundo
        bloco = self.css[self.css.index(".reorg-previa {"):self.css.index("/* Acessibilidade", self.css.index(".reorg-previa {"))]
        self.assertIn("var(--superficie", bloco)
        self.assertIn("var(--tinta", bloco)
        self.assertIn("var(--linha", bloco)
        self.assertIn('[aria-pressed="true"]', bloco)

    def test_paridade_e_chaves_novas(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertEqual({r[0] for r in self.regras["en"]}, {r[0] for r in self.regras["fr"]})
        self.assertGreaterEqual(len(self.textos["en"]), 2550)
        for lang in ("en", "fr"):
            for chave, valor in self.textos[lang].items():
                self.assertTrue(str(valor).strip(), f"{lang}: chave vazia {chave!r}")
        for chave in (
            "Impacto da reorganização", "Tabuleiros mistos", "Trocas de cor", "Eliminados:",
            "Pré-visualização 2D dos tabuleiros", "Antes (original)", "Depois (reorganizado por cor)",
            "Cores dos extrusores:", "Misto", "Ajustado à mesa",
            "Fatiamento de teste evitado por segurança", "O que foi verificado",
            "Exportar definições", "Importar definições", "Definições do utilizador",
            "Importar definições?",
            "Slots guardados com as cores lidas do slicer, mas há calibrações inativas. Confirma-as em Avançado > Calibrações.",
            "O ficheiro é demasiado grande (máximo 2 MB). Nada foi alterado.",
        ):
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)

    def test_sem_recursos_externos(self):
        for proibido in ("//cdn", "cdnjs", "unpkg", "googleapis"):
            self.assertNotIn(proibido, self.app)
            self.assertNotIn(proibido, self.css)
        for proibido in ("innerHTML",):
            self.assertNotIn(proibido, self._bloco("function blocoImpactoReorganizacao("))
            self.assertNotIn(proibido, self._bloco("function blocoPreviaReorganizacao("))
            self.assertNotIn(proibido, self._bloco("function desenharPlacaReorg("))


if __name__ == "__main__":
    unittest.main(verbosity=2)
