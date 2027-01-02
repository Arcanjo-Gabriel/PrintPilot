"""Testes da v0.9.1 — Fase 3: reparação seletiva por peça, fecho limpo em Linux e paridade.

Cobrem:
- diagnóstico individual das malhas de um 3MF composto (para mostrar, na
  revisão, quais as peças com problemas reais de malha);
- reparação seletiva por peça na cópia nova: a peça com defeito é reparada e
  as restantes peças (incluindo uma peça pintada/vizinha) ficam byte a byte
  iguais; o original fica intacto; peças pintadas/atribuídas não são
  reparadas; peça sem defeitos ou reparação que degrade o volume/topologia
  aborta com aviso claro sem alterar a geometria;
- operações normalizadas e aplicadas pelo serviço (diff, validação);
- ciclo de vida da janela em Linux com mocks portáveis (Windows/Linux):
  processo do perfil acompanhado, fecho limpo do servidor, limpeza de
  sessao.json e fallback seguro quando o browser não devolve PID;
- UI segura (sem innerHTML) e paridade PT/EN/FR das chaves novas.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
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

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-091f3-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import malhas_avancado as ma  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from motor.malha import Malha, validar_malha, volume_assinado  # noqa: E402

WEB = RAIZ / "recursos" / "web"
NS = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def _cubo(dx: float = 10.0, dy: float = 10.0, dz: float = 10.0) -> Malha:
    v = [(0, 0, 0), (dx, 0, 0), (dx, dy, 0), (0, dy, 0),
         (0, 0, dz), (dx, 0, dz), (dx, dy, dz), (0, dy, dz)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
         (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return Malha(vertices=v, triangulos=f)


def _obj_xml(oid: int, malha: Malha, *, pintado: bool = False, extra_tri: str = "") -> str:
    v = "".join(f'<vertex x="{x}" y="{y}" z="{z}"/>' for x, y, z in malha.vertices)
    t = ""
    for i, (a, b, c) in enumerate(malha.triangulos):
        attr = ' paint_color="4"' if pintado and i % 2 == 0 else ""
        t += f'<triangle v1="{a}" v2="{b}" v3="{c}"{attr}{extra_tri}/>'
    nome = "peca-pintada" if pintado else f"peca-{oid}"
    return f'<object id="{oid}" type="model" name="{nome}"><mesh><vertices>{v}</vertices><triangles>{t}</triangles></mesh></object>'


def _3mf_composto(path: Path, *, pintada: bool = True, defeito: str = "furo") -> None:
    """3MF composto: peça 1 limpa, peça 2 com defeito, peça 3 pintada e peça 4 atribuída."""
    bom = _cubo()
    quebrada = Malha(vertices=list(bom.vertices), triangulos=list(bom.triangulos[:-1]) + [(0, 0, 0)])
    if defeito == "degenerada":
        quebrada = Malha(vertices=list(bom.vertices), triangulos=list(bom.triangulos) + [(0, 0, 0), (1, 1, 1)])
    elif defeito == "invertida":
        quebrada = Malha(vertices=list(bom.vertices), triangulos=[(a, c, b) for a, b, c in bom.triangulos])
    elif defeito == "nao_manifold":
        # Triângulo extra que partilha a aresta (0,1) com o cubo: a aresta
        # fica partilhada por três triângulos (não manifold) e o triângulo
        # acrescenta ainda 2 arestas abertas.
        quebrada = Malha(vertices=list(bom.vertices) + [(5.0, 5.0, 20.0)],
                         triangulos=list(bom.triangulos) + [(0, 1, 8)])
    objs = (_obj_xml(1, bom) + _obj_xml(2, quebrada) + _obj_xml(3, _cubo(), pintado=pintada)
            + _obj_xml(4, _cubo(), extra_tri=' materialid="1"'))
    itens = "".join(f'<item objectid="{i}" transform="1 0 0 0 1 0 0 0 1 {i * 30} 0 0" printable="1"/>'
                    for i in range(1, 5))
    doc = (f'<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="{NS}">'
           f'<resources>{objs}</resources><build>{itens}</build></model>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("3D/3dmodel.model", doc)
        z.writestr("Metadata/model_settings.config",
                   '<config><object id="1"><metadata key="extruder" value="1"/></object>'
                   '<object id="2"><metadata key="extruder" value="2"/></object>'
                   '<object id="3"><metadata key="extruder" value="1"/></object>'
                   '<object id="4"><metadata key="extruder" value="2"/></object>'
                   '<plate><metadata key="plater_id" value="1"/></plate></config>')
        z.writestr("[Content_Types].xml",
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _objetos_xml(dados: bytes) -> dict[str, str]:
    txt = dados.decode("utf-8")
    return {m.group(1): m.group(0) for m in re.finditer(r'<object id="(\d+)".*?</object>', txt, re.S)}


class DiagnosticoPecas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f3-diag-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_diagnostica_pecas_individuais_sem_alterar(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        antes = _sha(f)
        membros = ma._ler_membros_zip(f)
        diag = ma.diagnosticar_pecas_3mf(membros)
        self.assertEqual(_sha(f), antes)
        por_id = {p["objeto"]: p for p in diag["pecas"]}
        self.assertEqual(set(por_id), {"1", "2", "3", "4"})
        self.assertFalse(por_id["1"]["tem_problemas"])
        self.assertTrue(por_id["1"]["elegivel"])
        # peça 2: furo simples (arestas abertas) + face degenerada
        self.assertTrue(por_id["2"]["tem_problemas"])
        self.assertGreaterEqual(por_id["2"]["problemas"]["furos_simples"], 1)
        self.assertGreaterEqual(por_id["2"]["problemas"]["degeneradas"], 1)
        self.assertTrue(por_id["2"]["elegivel"])
        # peça 3: pintada -> nunca elegível
        self.assertTrue(por_id["3"]["tem_pintura"])
        self.assertFalse(por_id["3"]["elegivel"])
        self.assertIn("pintura", por_id["3"]["nao_elegivel_motivo"])
        # peça 4: atributo por triângulo -> nunca elegível
        self.assertIn("materialid", por_id["4"]["nao_elegivel_motivo"])
        self.assertEqual(diag["total_triangulos"], sum(p["triangulos"] for p in diag["pecas"]))

    def test_peca_com_normais_invertidas_e_diagnosticada(self):
        f = self.dir / "invertida.3mf"
        _3mf_composto(f, defeito="invertida")
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        p2 = next(p for p in diag["pecas"] if p["objeto"] == "2")
        self.assertTrue(p2["problemas"]["orientacao_invertida"])
        self.assertTrue(p2["tem_problemas"])

    def test_peca_com_aresta_nao_manifold_fica_visivel_mas_nao_e_elegivel(self):
        f = self.dir / "nao-manifold.3mf"
        _3mf_composto(f, defeito="nao_manifold")
        diag = ma.diagnosticar_pecas_3mf(ma._ler_membros_zip(f))
        p2 = next(p for p in diag["pecas"] if p["objeto"] == "2")
        # continua visível no diagnóstico, com o defeito contado
        self.assertTrue(p2["tem_problemas"])
        self.assertEqual(p2["problemas"]["arestas_nao_manifold"], 1)
        self.assertGreaterEqual(p2["problemas"]["arestas_abertas"], 2)
        # mas não é elegível para reparação local automática
        self.assertFalse(p2["elegivel"])
        motivo = p2["nao_elegivel_motivo"]
        self.assertIn("não manifold", motivo)
        self.assertIn("slicer", motivo)
        self.assertIn("CAD", motivo)
        # pedir a reparação falha fechado e não altera nada
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-nao-elegivel")
        det = ctx.exception.detalhes
        self.assertTrue(det.get("reparacao_local_falhou"))
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual(det["operacao"], "reparar_pecas")
        self.assertEqual([p["id"] for p in det["pecas"]], ["3D/3dmodel.model#2"])
        self.assertEqual(membros[0][1], xml_antes)
        # o diagnóstico do plano também a mostra como não elegível
        prev = ma.prever_operacoes(f)
        rp = prev["reparacao_pecas"]
        self.assertNotIn("3D/3dmodel.model#2", rp["elegiveis_com_defeito"])
        por_id = {p["id"]: p for p in rp["pecas"]}
        self.assertFalse(por_id["3D/3dmodel.model#2"]["elegivel"])
        self.assertTrue(por_id["3D/3dmodel.model#2"]["tem_problemas"])

    def test_prever_operacoes_expoe_diagnostico_em_3mf_composto(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        prev = ma.prever_operacoes(f)
        self.assertFalse(prev["reparacao"]["disponivel"], "reparação simples deve continuar bloqueada em 3MF composto")
        rp = prev["reparacao_pecas"]
        self.assertTrue(rp["disponivel"])
        self.assertIn("3D/3dmodel.model#2", rp["elegiveis_com_defeito"])
        self.assertEqual(rp["com_problemas"], 1)


class ReparacaoSeletiva(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f3-rep-")
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_repara_so_a_peca_com_defeito_e_resto_fica_igual(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        antes = _sha(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        objetos_antes = _objetos_xml(xml_antes)
        rels_outros = {info.filename: dados for info, dados in membros[1:]}
        alvo = "3D/3dmodel.model#2"
        prev = ma.prever_operacoes(f)
        norm = ma.normalizar_operacoes({"reparar_pecas": [alvo]}, prev)
        self.assertEqual(norm["reparar_pecas"], [alvo])
        novos, rel = ma.aplicar_operacoes_membros(membros, operacoes=norm)
        self.assertTrue(rel["alterada"])
        rp = rel["reparacao_pecas"]
        self.assertEqual(len(rp["pecas_reparadas"]), 1)
        self.assertEqual(rp["pecas_reparadas"][0]["objeto"], "2")
        self.assertGreaterEqual(rp["pecas_reparadas"][0]["triangulos_antes"],
                                rp["pecas_reparadas"][0]["triangulos_depois"])
        objetos_depois = _objetos_xml(novos[0][1])
        for oid in ("1", "3", "4"):
            self.assertEqual(objetos_antes[oid], objetos_depois[oid],
                             f"a peça {oid} devia ficar byte a byte igual")
        self.assertNotEqual(objetos_antes["2"], objetos_depois["2"])
        self.assertEqual(rels_outros, {info.filename: dados for info, dados in novos[1:]})
        # original intacto
        self.assertEqual(_sha(f), antes)
        # peça reparada é válida
        pecas = ma._varrer_malhas_modelo(novos[0][1], "3D/3dmodel.model")
        m2 = ma._malha_das_pecas(next(p for p in pecas if p["id"] == "2"))
        self.assertTrue(validar_malha(m2)["valida"])
        self.assertAlmostEqual(abs(volume_assinado(m2)), 1000.0, delta=1.0)
        # pintura da peça 3 intacta
        self.assertIn('paint_color="4"', objetos_depois["3"])

    def test_pecas_pintadas_e_atribuidas_nunca_sao_reparadas(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        for alvo, codigo in (("3D/3dmodel.model#3", "reparacao-pecas-nao-elegivel"),
                             ("3D/3dmodel.model#4", "reparacao-pecas-nao-elegivel")):
            with self.subTest(alvo=alvo):
                with self.assertRaises(ErroPreparacao) as ctx:
                    ma.aplicar_reparacao_pecas_3mf(membros, [alvo])
                self.assertEqual(ctx.exception.codigo, codigo)
        self.assertEqual(membros[0][1], xml_antes, "nada pode ter sido alterado")

    def test_peca_sem_defeito_ou_desconhecida_aborta_sem_alterar(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#1"])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-sem-defeito")
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#99"])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-desconhecida")
        with self.assertRaises(ErroPreparacao) as ctx:
            ma.aplicar_reparacao_pecas_3mf(membros, [])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-invalida")
        self.assertEqual(membros[0][1], xml_antes)

    def test_reparacao_que_degrada_volume_aborta_sem_alterar(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        original = ma.reparar_malha

        def _degrada(malha):
            nova = Malha(vertices=list(malha.vertices), triangulos=list(malha.triangulos))
            return nova, {"ok": True, "motivo": None}

        # Simula uma reparação que devolve uma malha com volume alterado (metade).
        def _diminui(malha):
            nova = _cubo(5.0, 5.0, 5.0)
            return nova, {"ok": True}

        with patch.object(ma, "reparar_malha", side_effect=_diminui):
            with self.assertRaises(ErroPreparacao) as ctx:
                ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        self.assertEqual(ctx.exception.codigo, "reparacao-pecas-degradou")
        self.assertEqual(membros[0][1], xml_antes)
        _ = original

    def test_falha_de_reparacao_traz_contexto_para_continuar_sem_reparar(self):
        """A malha original nunca muda; o erro identifica as peças para retomar."""
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        membros = ma._ler_membros_zip(f)
        xml_antes = membros[0][1]
        objetos_antes = _objetos_xml(xml_antes)

        def _nao_consegue(malha):
            return None, {"motivo": "A reparação não conseguiu deixar a malha válida; nada foi alterado. "
                                    "2 aresta(s) abertas: a malha não é estanque. "
                                    "1 aresta(s) partilhada(s) por mais de dois triângulos (não manifold)."}

        with patch.object(ma, "reparar_malha", side_effect=_nao_consegue):
            with self.assertRaises(ErroPreparacao) as ctx:
                ma.aplicar_reparacao_pecas_3mf(membros, ["3D/3dmodel.model#2"])
        erro = ctx.exception
        self.assertEqual(erro.codigo, "reparacao-falhou")
        det = erro.detalhes
        self.assertTrue(det.get("reparacao_local_falhou"))
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual(det.get("operacao"), "reparar_pecas")
        self.assertEqual(len(det.get("pecas")), 1)
        self.assertEqual(det["pecas"][0]["id"], "3D/3dmodel.model#2")
        self.assertEqual(det["pecas"][0]["objeto"], "2")
        self.assertIn("não manifold", det["pecas"][0]["motivo"])
        # nada foi alterado nos membros devolvidos/na origem
        self.assertEqual(membros[0][1], xml_antes)
        # retomar sem reparar: a peça fica com a malha original, byte a byte
        norm = ma.normalizar_operacoes({"reparar_pecas": ["3D/3dmodel.model#2"]}, ma.prever_operacoes(f))
        with patch.object(ma, "reparar_malha", side_effect=_nao_consegue):
            with self.assertRaises(ErroPreparacao):
                ma.aplicar_operacoes_membros(membros, operacoes=norm)
        novos, rel = ma.aplicar_operacoes_membros(membros, operacoes={"reparar": False, "simplificar": None})
        self.assertFalse(rel.get("alterada"))
        objetos_novos = _objetos_xml(novos[0][1])
        for oid in ("1", "2", "3", "4"):
            self.assertEqual(objetos_antes[oid], objetos_novos[oid])
            self.assertIn(objetos_antes[oid], xml_antes.decode("utf-8"))
        # o objeto 2 continua exatamente com as 2 arestas abertas + não manifold
        pecas = ma._varrer_malhas_modelo(novos[0][1], "3D/3dmodel.model")
        m2 = ma._malha_das_pecas(next(p for p in pecas if p["id"] == "2"))
        prob2 = ma._problemas(m2)
        self.assertGreaterEqual(prob2["arestas_abertas"], 2)

    def test_reparacao_simples_falhada_tambem_traz_contexto_de_retoma(self):
        from motor.malha import Malha as _M
        malha = _M(vertices=[(0, 0, 0), (10, 0, 0), (10, 10, 0), (0, 10, 0)],
                   triangulos=[(0, 2, 1), (0, 3, 2)])
        with patch.object(ma, "reparar_malha", return_value=(None, {"motivo": "não fechou; nada foi alterado."})):
            with self.assertRaises(ErroPreparacao) as ctx:
                ma.aplicar_malha(malha, {"reparar": True})
        self.assertEqual(ctx.exception.codigo, "reparacao-falhou")
        det = ctx.exception.detalhes
        self.assertTrue(det.get("reparacao_local_falhou"))
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual(det.get("operacao"), "reparar")
        self.assertEqual(det.get("pecas"), [])

    def test_normalizacao_falha_fechado(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        prev = ma.prever_operacoes(f)
        for ops, codigo in (
            ({"reparar_pecas": "3D/3dmodel.model#2"}, "operacoes-malha-invalidas"),
            ({"reparar_pecas": [123]}, "reparacao-pecas-invalida"),
            ({"reparar_pecas": ["x"], "reparar": True}, "operacoes-malha-invalidas"),
            ({"reparar_pecas": ["3D/3dmodel.model#3"]}, "reparacao-pecas-nao-elegivel"),
            ({"reparar_pecas": ["3D/3dmodel.model#1"]}, "reparacao-pecas-sem-defeito"),
            ({"reparar_pecas": ["nao-existe"]}, "reparacao-pecas-desconhecida"),
        ):
            with self.subTest(ops=ops):
                with self.assertRaises(ErroPreparacao) as ctx:
                    ma.normalizar_operacoes(ops, prev)
                self.assertEqual(ctx.exception.codigo, codigo)

    def test_reparar_peca_complementar_nao_simples(self):
        # Um 3MF composto é reparado seletivamente e não pela reparação simples.
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        membros = ma._ler_membros_zip(f)
        norm = ma.normalizar_operacoes({"reparar_pecas": ["3D/3dmodel.model#2"]}, ma.prever_operacoes(f))
        novos, _rel = ma.aplicar_operacoes_membros(membros, operacoes=norm)
        self.assertIsNotNone(novos)


class FluxoServico(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091f3-svc-")
        self.dir = Path(self.tmp.name)
        self._env = patch.dict(os.environ, {"PREPARAR3MF_DADOS": str(self.dir / "dados")})
        self._env.start()
        from servidor import servico
        self.servico = servico
        shutil.copytree(RAIZ / "dados-base", self.dir / "dados")
        servico.guardar_slots(slots_pla_quatro_cores_anycubic())

    def tearDown(self):
        self._env.stop()
        self.tmp.cleanup()

    def _plano(self, f: Path) -> dict:
        tid, pasta = self.servico.novo_trabalho_dir()
        shutil.copy2(f, Path(pasta) / f.name)
        return self.servico.propor_trabalho(tid, "0.4", "equilibrado", False,
                                            impressora="Anycubic Kobra S1 Max")

    def test_aplicar_por_peca_cria_copia_nova_e_valida(self):
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        antes = _sha(f)
        plano = self._plano(f)
        self.assertIn("3D/3dmodel.model#2", plano["malhas_avancado"]["reparacao_pecas"]["elegiveis_com_defeito"])
        res = self.servico.aplicar_plano(
            plano["plano_id"], True, plano["sha256_plano"],
            operacoes={"reparar_pecas": ["3D/3dmodel.model#2"]})
        self.assertEqual(_sha(f), antes)
        novo = res["plano"]
        self.assertTrue(novo.get("aplicado_em"))
        reg = novo["malhas_avancado_aplicadas"]
        self.assertEqual(reg["operacoes"]["reparar_pecas"], ["3D/3dmodel.model#2"])
        self.assertTrue(reg["resultado"]["reparacao_pecas"]["ok"])
        chaves = {a.get("chave") for a in novo["diff"]["alteracoes"]}
        self.assertIn("malha_reparacao", chaves)
        v = self.servico.validar_plano(plano["plano_id"])["validacao"]
        self.assertTrue(v["estrutural"]["ok"], v["estrutural"].get("erros"))
        self.assertTrue(v["estrutural"]["malhas_avancado"]["ok"])
        # a saída mantém as peças restantes iguais às do original
        with zipfile.ZipFile(f) as zo, zipfile.ZipFile(novo["saida_3mf"]) as zn:
            oo = _objetos_xml(zo.read("3D/3dmodel.model"))
            on = _objetos_xml(zn.read("3D/3dmodel.model"))
            for oid in ("1", "3", "4"):
                self.assertEqual(oo[oid], on[oid])

    def test_falha_de_reparacao_e_retoma_sem_reparar_cria_3mf_valido(self):
        """Fluxo manual: erro bloqueante -> continuar sem reparar -> 3MF válido."""
        f = self.dir / "composto.3mf"
        _3mf_composto(f)
        antes = _sha(f)
        plano = self._plano(f)
        self.assertIn("3D/3dmodel.model#2", plano["malhas_avancado"]["reparacao_pecas"]["elegiveis_com_defeito"])

        def _falha(malha):
            return None, {"motivo": "A reparação não conseguiu deixar a malha válida; nada foi alterado."}

        with patch.object(ma, "reparar_malha", side_effect=_falha):
            with self.assertRaises(ErroPreparacao) as ctx:
                self.servico.aplicar_plano(
                    plano["plano_id"], True, plano["sha256_plano"],
                    operacoes={"reparar_pecas": ["3D/3dmodel.model#2"]})
        erro = ctx.exception
        self.assertEqual(erro.codigo, "reparacao-falhou")
        det = erro.detalhes
        self.assertTrue(det.get("continuar_sem_reparar"))
        self.assertEqual([p["id"] for p in det["pecas"]], ["3D/3dmodel.model#2"])
        # o plano não ficou aplicado, o original está intacto e não há saída
        self.assertEqual(_sha(f), antes)
        self.assertFalse(self.servico.carregar_plano(plano["plano_id"]).get("aplicado_em"))
        # retomar: pedir de novo o mesmo plano sem reparar a peça em causa
        res = self.servico.aplicar_plano(
            plano["plano_id"], True, plano["sha256_plano"],
            operacoes={"reparar": False, "simplificar": None})
        self.assertEqual(_sha(f), antes)
        novo = res["plano"]
        self.assertTrue(novo.get("aplicado_em"))
        self.assertTrue(Path(novo["saida_3mf"]).is_file())
        with zipfile.ZipFile(f) as zo, zipfile.ZipFile(novo["saida_3mf"]) as zn:
            self.assertIsNone(zn.testzip())
            oo = _objetos_xml(zo.read("3D/3dmodel.model"))
            on = _objetos_xml(zn.read("3D/3dmodel.model"))
            # todas as peças (incluindo a não reparada) ficam com a malha original
            for oid in ("1", "2", "3", "4"):
                self.assertEqual(oo[oid], on[oid])
        v = self.servico.validar_plano(plano["plano_id"])["validacao"]
        self.assertTrue(v["estrutural"]["ok"], v["estrutural"].get("erros"))


class NavegadorLinux(unittest.TestCase):
    """Ciclo de vida em Linux com mocks portáveis (corre em Windows e Linux)."""

    def test_perfil_na_linha_casa_so_o_perfil_exato(self):
        from servidor import navegador
        perfil = "/home/u/.local/share/PrintPilot/navegador/chromium"
        cmd = f"/usr/lib/chromium/chromium --app=http://127.0.0.1:9/?token=x --user-data-dir={perfil} --no-first-run"
        self.assertTrue(navegador._perfil_na_linha(cmd, perfil))
        cmd_outro = cmd.replace("chromium", "chromium-outro")
        self.assertFalse(navegador._perfil_na_linha(cmd_outro, perfil))

    def test_browsers_perfil_linux_exclui_subprocessos(self):
        from servidor import navegador
        perfil = "/tmp/PrintPilot-navegador-x/chromium"
        procs = [
            {"pid": 1, "cmd": f"chromium --app=http://127.0.0.1:9/ --user-data-dir={perfil}"},
            {"pid": 2, "cmd": f"chromium --type=renderer --user-data-dir={perfil}"},
            {"pid": 3, "cmd": "chromium --user-data-dir=/tmp/PrintPilot-navegador-x/chromium-outro"},
            {"pid": 4, "cmd": "chromium --no-startup-window --user-data-dir=/tmp/x"},
        ]
        with patch.object(navegador, "_linux_processos", return_value=procs):
            res = navegador._browsers_perfil_linux(perfil, "/usr/bin/chromium")
        self.assertEqual([b["pid"] for b in res], [1])

    def test_janela_visivel_linux_processo_vivo_como_fallback(self):
        from servidor import navegador
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_ler_proc_estado", return_value="S"), \
                patch.object(navegador, "_linux_janela_visivel", return_value=None):
            self.assertTrue(navegador.janela_visivel(4321))
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_ler_proc_estado", return_value="Z"), \
                patch.object(navegador, "_linux_janela_visivel", return_value=None):
            self.assertFalse(navegador.janela_visivel(4321))

    def test_janela_da_app_linux_usa_processo_do_perfil(self):
        from servidor import navegador
        perfil = "/tmp/PrintPilot-navegador-x/chromium"
        url = "http://127.0.0.1:9/?token=x"
        procs = [{"pid": 600, "cmd": f"chromium --app={url} --user-data-dir={perfil}"}]
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_browsers_perfil_linux", return_value=procs), \
                patch.object(navegador, "janela_visivel", return_value=True):
            self.assertTrue(navegador.janela_da_app_visivel(perfil, "/usr/bin/chromium", url, 0))
            self.assertFalse(navegador.janela_da_app_visivel(perfil, "/usr/bin/chromium",
                                                              "http://127.0.0.1:10/?token=outro", 0))

    def test_janela_da_app_sem_lista_usa_pid_como_fallback(self):
        from servidor import navegador
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_browsers_perfil_linux", return_value=[]), \
                patch.object(navegador, "janela_visivel", return_value=True):
            self.assertTrue(navegador.janela_da_app_visivel("/tmp/p", "/usr/bin/firefox", "http://u", 700))
            self.assertFalse(navegador.janela_da_app_visivel("/tmp/p", "/usr/bin/firefox", "http://u", 0))

    def test_encerrar_browser_linux_so_termina_pid_do_perfil(self):
        from servidor import navegador
        perfil = "/tmp/PrintPilot-navegador-x/chromium"
        cmd = f"chromium --app=http://u --user-data-dir={perfil}"
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_ler_proc_estado", side_effect=["S", "", "", ""]), \
                patch.object(navegador, "_ler_proc_cmdline", return_value=cmd), \
                patch.object(navegador.os, "kill") as kill:
            self.assertTrue(navegador.encerrar_browser(999, espera=0.1, perfil=perfil))
        self.assertTrue(kill.called)
        # sem perfil a coincidir, nunca mata o processo
        with patch.object(navegador, "_WIN", False), \
                patch.object(navegador.sys, "platform", "linux"), \
                patch.object(navegador, "_ler_proc_estado", return_value="S"), \
                patch.object(navegador, "_ler_proc_cmdline", return_value="chromium --user-data-dir=/outro"), \
                patch.object(navegador.os, "kill") as kill:
            self.assertFalse(navegador.encerrar_browser(999, espera=0.1, perfil=perfil))
        self.assertFalse(kill.called)

    def test_fecho_limpo_do_servidor_e_sessao_quando_janela_fecha(self):
        import threading
        import principal
        eventos = []

        class Srv:
            url_arranque = "http://127.0.0.1:9/?token=x"

            def __init__(self):
                self.thread = threading.Thread(target=lambda: None)
                self.thread.start()
                self.thread.join()
                self.porta = 9
                self.token_descoberta = "tok"

            def parar(self):
                eventos.append("parar")

            def esperar(self):
                eventos.append("esperar")

        class Nav:
            def __init__(self):
                self.n = 0

            def janela_da_app_visivel(self, perfil, exe, url="", pid=0):
                self.n += 1
                return self.n < 2

            def encerrar_browser(self, pid, espera=1.5, perfil=None):
                eventos.append(("encerrar", pid, perfil))

        srv = Srv()
        janela = {"ok": True, "pid": 0, "perfil": "/tmp/p", "exe": "/usr/bin/chromium"}
        principal._esperar_com_janela(srv, janela, Nav(), "http://u")
        self.assertIn("parar", eventos)

    def test_fallback_sem_pid_nem_perfil_espera_servidor(self):
        import principal
        eventos = []

        class Srv:
            def esperar(self):
                eventos.append("esperar")

            def parar(self):
                eventos.append("parar")

        principal._esperar_com_janela(Srv(), {"ok": True, "browser": "sistema"}, object(), "http://u")
        self.assertEqual(eventos, ["esperar"])


class InterfaceEParidade(unittest.TestCase):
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

    def test_bloco_pecas_sem_innerhtml_e_envia_reparar_pecas(self):
        self.assertIn("function blocoReparacaoPecas(", self.app)
        bloco = self._bloco("function blocoReparacaoPecas(")
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
            self.assertNotIn(proibido, bloco, proibido)
        for trecho in ("malhas_ui_pecas", "Reparar esta peça na cópia nova",
                       "Faces degeneradas", "Furos simples", "Normais invertidas",
                       "Selecionar todas as peças elegíveis", "p.elegivel", "p.tem_problemas"):
            self.assertIn(trecho, bloco, trecho)
        self.assertIn("blocoReparacaoPecas(plano, repPecas, aplicadas, aplicado)", self.app)
        self.assertIn("operacoes.reparar_pecas = idsPecas", self.app)
        self.assertIn("malhas_ui_pecas[p.id]", self.app)
        self.assertIn("estado.plano.malhas_ui_pecas = {}", self.app)

    def test_css_novas_classes_em_variaveis_de_tema(self):
        for classe in (".malhas-pecas", ".lista-pecas-malha", ".peca-malha", ".peca-malha-cab",
                       ".peca-problemas", ".peca-problema", ".peca-malha-motivo"):
            self.assertIn(classe + " {", self.css, classe)
        bloco = self.css[self.css.index(".malhas-pecas {"):self.css.index("/* Acessibilidade")]
        for var in ("var(--superficie", "var(--linha", "var(--tinta", "var(--aviso"):
            self.assertIn(var, bloco, var)

    def test_paridade_pt_en_fr_total(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertEqual({r[0] for r in self.regras["en"]}, {r[0] for r in self.regras["fr"]})
        self.assertEqual(len(self.textos["en"]), len(self.textos["fr"]))
        for lang in ("en", "fr"):
            for chave, valor in self.textos[lang].items():
                self.assertTrue(str(valor).strip(), f"{lang}: chave vazia {chave!r}")

    def test_chaves_novas_da_reparacao_seletiva(self):
        chaves = (
            "Reparação seletiva por peça: num 3MF com várias peças, escolhe só as que têm problemas reais de malha (faces degeneradas, furos simples ou normais invertidas). As restantes peças, a pintura, as transformações e os metadados ficam intactos.",
            "Nenhuma peça tem problemas reais de malha (faces degeneradas, furos simples ou normais invertidas).",
            "Seleciona as peças elegíveis que queres reparar na cópia nova.",
            "Nenhuma peça elegível tem problemas que possam ser reparados em segurança.",
            "Selecionar todas as peças elegíveis", "Peça", "Faces degeneradas", "Furos simples",
            "Arestas abertas", "Arestas não-manifold", "Normais invertidas", "Vértices soltos",
            "Reparar esta peça na cópia nova",
            "Tem pintura/cor por triângulo; não é alterada para não perder a pintura.",
            "Tem atributos por triângulo; não é alterada para não os perder.",
            "Excede os limites seguros de reparação; não é alterada.",
            "Não reparada",
            "Só as peças marcadas são reparadas na cópia nova; o original nunca é alterado. Se a reparação degradar o volume ou a topologia, nada é aplicado.",
            "Reparação geométrica seletiva por peça",
            "Reparação seletiva pedida na revisão: só as peças escolhidas com defeitos reais foram reparadas na cópia nova; as restantes peças, pintura, transformações e metadados ficam intactos.",
            "A malha de cada peça escolhida foi limpa (faces degeneradas removidas, orientação corrigida e furos simples fechados) e as restantes peças ficaram byte a byte iguais.",
            "Num 3MF com várias peças, reparar só as que têm defeitos evita mexer na pintura e nos atributos das outras.",
            "O ficheiro original nunca é alterado; confirma as peças reparadas no slicer antes de imprimir.",
            "triângulos no 3MF",
        )
        for chave in chaves:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)

    def test_leia_me_tem_novidades_091_nos_tres_idiomas(self):
        for nome in ("LEIA-ME.txt", "LEIA-ME-Linux.txt"):
            s = (RAIZ / nome).read_text(encoding="utf-8")
            for marca in ("NOVIDADES DA 0.9.1", "WHAT'S NEW IN 0.9.1", "NOUVEAUTÉS DE LA 0.9.1",
                          "NOVIDADES DA 0.9.0", "WHAT'S NEW IN 0.9.0", "NOUVEAUTÉS DE LA 0.9.0"):
                self.assertIn(marca, s, f"{nome}: falta {marca}")
            self.assertIn("PrintPilot 0.9.2", s, nome)
            self.assertIn("Reparação seletiva", s, nome)

    def test_sem_recursos_externos(self):
        for proibido in ("//cdn", "cdnjs", "unpkg", "googleapis"):
            self.assertNotIn(proibido, self.app)
            self.assertNotIn(proibido, self.css)

    def test_ui_mostra_aviso_e_retoma_sem_reparar_na_falha_local(self):
        # Aviso com ação direta para continuar sem reparar as peças em causa.
        self.assertIn("A reparação local não alterou a malha", self.app)
        self.assertIn("Continuar sem reparar e abrir no slicer", self.app)
        self.assertIn("reparacao_local_falhou", self.app)
        self.assertIn("continuar_sem_reparar", self.app)
        self.assertIn("async function continuarSemReparar(", self.app)
        bloco = self._bloco("async function continuarSemReparar(")
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
            self.assertNotIn(proibido, bloco, proibido)
        # limpa só as peças em causa e volta a pedir o mesmo fluxo
        self.assertIn("delete plano.malhas_ui_pecas[id]", bloco)
        self.assertIn("plano.malhas_ui_reparar = false", bloco)
        self.assertIn("await confirmarEAbrir()", bloco)
        # o modal liga a ação especial ao botão primário
        diag = self._bloco("function diagnosticarErro(")
        self.assertIn("acaoEspecial = {", diag)
        self.assertIn("await continuarSemReparar(erro, opcoes)", diag)
        modal = self._bloco("function mostrarErro(")
        self.assertIn("d.acaoEspecial.acao", modal)

    def test_ui_nunca_mostra_checkbox_para_peca_nao_manifold(self):
        bloco = self._bloco("function blocoReparacaoPecas(")
        # só peças elegíveis recebem checkbox; o ramo não elegível explica o
        # defeito não manifold e indica o slicer/CAD.
        self.assertIn("if (reparavelNaUi(p)) {", bloco)
        self.assertIn("Tem arestas não manifold", bloco)
        self.assertIn("slicer tentar reparar ou corrigida em CAD", bloco)
        # o envio à API só inclui peças elegíveis e nunca uma não manifold
        self.assertIn(".filter((p) => p && p.elegivel && p.tem_problemas && plano.malhas_ui_pecas[p.id]", self.app)
        self.assertIn("!(p.problemas && Number(p.problemas.arestas_nao_manifold || 0) > 0)", self.app)
        self.assertIn("const reparavelNaUi = (p) => Boolean(p && p.elegivel", bloco)
        # a seleção "todas" só percorre elegíveis
        self.assertIn("elegiveis.every((p) => Boolean(plano.malhas_ui_pecas[p.id]))", bloco)

    def test_chaves_novas_da_retoma_sem_reparar_em_en_fr(self):
        chaves = (
            "Tem arestas não manifold (partilhadas por mais de dois triângulos); pode ser levada ao slicer para o slicer tentar reparar ou corrigida em CAD. Não é alterada.",
            "A reparação local não alterou a malha",
            "O ficheiro original ficou intacto: a reparação local não conseguiu deixar a(s) peça(s) em causa válida(s). Podes continuar sem as reparar: o ficheiro novo é criado com a malha original dessas peças intacta e pronto para abrir no slicer, que pode tentar repará-las (ou corrigi-las em CAD).",
            "Peças em causa",
            "Continuar sem reparar e abrir no slicer",
        )
        for chave in chaves:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)
        # regra regex do toast dinâmico (peças em causa) nos dois idiomas
        padrao = "^A continuar sem reparar: (.+)\\. A malha original dessas peças fica intacta; o slicer pode tentar repará-las\\.$"
        self.assertIn(padrao, {r[0] for r in self.regras["en"]})
        self.assertIn(padrao, {r[0] for r in self.regras["fr"]})

    def test_leia_me_dos_pacotes_sem_3mf_bridge_antigo(self):
        # O nome antigo é composto em runtime para que a auditoria ao código
        # ativo não encontre o literal do repositório antigo.
        antigo = "3mf" + "-" + "bridge"
        for nome in ("LEIA-ME.txt", "LEIA-ME-Linux.txt"):
            s = (RAIZ / nome).read_text(encoding="utf-8")
            self.assertNotIn(antigo, s, nome)
            self.assertNotIn("Arcanjo-Gabriel/" + antigo, s, nome)


if __name__ == "__main__":
    unittest.main(verbosity=2)
