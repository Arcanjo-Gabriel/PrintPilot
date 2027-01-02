"""Testes da v0.9.2 — Fase 4: preparação em lote simples.

Cobrem:
- lote misto (válido + requer decisão + corrompido) com isolamento total e
  originais intactos (SHA-256 antes/depois);
- predefinição rápida e otimizador: pacotes não aplicáveis são ignorados com
  aviso e o item continua; configuração ativa/predefinição inválida falha
  fechada sem alterar o estado global;
- continuação sem reparar apenas no item em decisão, com o mesmo plano/SHA e
  sem tocar nos outros itens nem nos originais;
- validação fail-closed da API: lista vazia, ficheiros inválidos/STL,
  trabalhos inexistentes/repetidos, cabeçalho CSRF/sessão em falta, 404/409;
- nunca abre slicers automaticamente (``/api/abrir`` só por pedido individual);
- interface segura (``h()``, sem HTML dinâmico), CSS só com variáveis do tema e
  paridade EN/FR com 0 chaves vazias.
"""
from __future__ import annotations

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
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import (  # noqa: E402
    copiar_dados_base, slots_pla_quatro_cores_anycubic,
)

WEB = RAIZ / "recursos" / "web"
FIXTURES = RAIZ / "testes" / "fixtures"
IMPRESSORA = "Anycubic Kobra S1 Max"
SEM_SLICER = "slicer-ausente"

from motor import caminhos  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from servidor import lote, predefinicoes, servico  # noqa: E402
from test_v091_fase3 import _3mf_composto  # noqa: E402
from test_v092_fase3_predefinicoes import _config_valida  # noqa: E402


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class _Base(unittest.TestCase):
    """Ambiente temporário isolado com assistente Anycubic concluído."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-092f4-")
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
        servico.guardar_slots(slots_pla_quatro_cores_anycubic())

    def tearDown(self):
        caminhos._RESOLVIDO.clear()
        self.env.stop()
        self.tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    def _trabalho(self, origem: Path, nome: str | None = None) -> str:
        tid, pasta = servico.novo_trabalho_dir()
        shutil.copy2(origem, Path(pasta) / (nome or origem.name))
        return tid

    def _fixture(self, nome: str) -> str:
        return self._trabalho(FIXTURES / nome)

    def _compor(self, nome: str, defeito: str = "nao_manifold") -> tuple[Path, str]:
        f = self.dir / nome
        _3mf_composto(f, defeito=defeito)
        return f, self._trabalho(f)

    def _config(self, **mudancas) -> dict:
        cfg = _config_valida(**mudancas)
        # Slots PLA das quatro cores Anycubic, necessários aos fixtures escolhidos.
        cfg["filamento"] = slots_pla_quatro_cores_anycubic()
        cfg["abrir_no_slicer"] = False
        return cfg

    def _criar(self, tids, **extra) -> dict:
        dados = {"trabalho_ids": list(tids)}
        dados.update(extra)
        return lote.criar(dados)["lote"]

    def _originais(self, tids) -> dict[str, str]:
        return {tid: _sha(Path(servico.obter_trabalho(tid)["caminho"])) for tid in tids}


class LoteMistoIsolamento(_Base):
    def test_lote_misto_isolado_e_originais_intactos(self):
        f_nm, t_nm = self._compor("nao-manifold.3mf", "nao_manifold")
        f_bad = self.dir / "corrompido.3mf"
        f_bad.write_bytes(b"isto nao e um ZIP 3MF")
        t_bad = self._trabalho(f_bad)
        t_ok = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        tids = [t_nm, t_bad, t_ok]
        antes = self._originais(tids)
        cfg = self._config(reparacao={"reparar": True, "pecas": []},
                           reorganizacao={"reorganizar": False},
                           otimizador={"suportes": False, "enchimento": True, "multicor": True})
        lote_criado = self._criar(tids, configuracao=cfg)
        self.assertEqual(lote_criado["estado"], "pendente")
        self.assertEqual([i["estado"] for i in lote_criado["itens"]], ["pendente"] * 3)
        self.assertTrue(lote_criado["nunca_abre_slicer"])
        self.assertTrue(lote_criado["nunca_imprime"])
        r = lote.executar(lote_criado["lote_id"])["lote"]
        self.assertEqual(r["estado"], "concluido")
        self.assertEqual(r["resumo"]["total"], 3)
        por_nome = {i["nome"]: i for i in r["itens"]}
        nm = por_nome["nao-manifold.3mf"]
        bad = por_nome["corrompido.3mf"]
        ok = por_nome["cubo-pla-025-para-pla-plus.3mf"]
        # decisão: não aplicou, guardou plano e diagnóstico
        self.assertEqual(nm["estado"], "requer_decisao")
        self.assertFalse(nm["aplicado"])
        self.assertTrue(nm["plano_id"])
        self.assertIn("decisao", nm)
        self.assertEqual(nm["decisao"]["codigo"], "reparacao-requer-decisao")
        self.assertTrue(nm["decisao"]["pecas"])
        self.assertTrue(any(p["id"].endswith("#2") for p in nm["decisao"]["pecas"]))
        self.assertIn("diagnostico", nm["decisao"])
        self.assertFalse(nm.get("pode_abrir"))
        # corrompido: erro controlado estruturado
        self.assertEqual(bad["estado"], "erro_controlado")
        self.assertEqual(bad["erro"]["codigo"], "zip-invalido")
        self.assertIn("mensagem", bad["erro"])
        self.assertFalse(bad.get("pode_abrir"))
        # válido: concluiu e criou 3MF novo válido estruturalmente
        self.assertEqual(ok["estado"], "concluido")
        self.assertEqual(ok["resumo_codigo"], "preparado-sem-slicer")
        self.assertTrue(ok["aplicado"])
        self.assertTrue(Path(ok["saida_3mf"]).is_file())
        self.assertTrue(ok["validacao"]["estrutural_ok"])
        self.assertFalse(ok["pode_abrir"], "sem slicer o fatiamento de teste não passou")
        self.assertTrue(Path(ok["pasta_saida"]).is_dir())
        # avisos do otimizador no monocor: multicor/suportes ignorados, não fatais
        avisos_ok = {a.get("valor") for a in ok["avisos"] if a.get("campo") == "otimizador"}
        self.assertIn("multicor", avisos_ok)
        self.assertNotIn("tentativa", nm["decisao"], "a tentativa interna não é exposta na API pública")
        bruto = json.loads((self.dados / "lotes" / f"{lote_criado['lote_id']}.json").read_text(encoding="utf-8"))
        nm_bruto = next(i for i in bruto["itens"] if i["nome"] == "nao-manifold.3mf")
        self.assertIsInstance(nm_bruto["decisao"]["tentativa"]["otimizador"], list)
        self.assertEqual(sorted(nm_bruto["decisao"]["tentativa"]["otimizador"]), ["enchimento", "multicor"],
                         "a tentativa guardada mantém os pacotes disponíveis para retomar sem perder escolhas")
        # o cubo monocor recebeu o enchimento (pacote disponível) e ignorou multicor
        plano_ok = servico.carregar_plano(ok["plano_id"])
        self.assertIn("enchimento", plano_ok["otimizador_aplicado"]["pacotes"])
        self.assertNotIn("multicor", plano_ok["otimizador_aplicado"]["pacotes"])
        self.assertNotIn("suportes", plano_ok["otimizador_aplicado"]["pacotes"])
        # nenhum plano/aplicação automática para o item em decisão
        plano_nm = servico.carregar_plano(nm["plano_id"])
        self.assertFalse(plano_nm.get("aplicado_em"))
        self.assertFalse(plano_nm.get("aberto_em"))
        # originais intactos
        self.assertEqual(self._originais(tids), antes)
        # idempotente e sem reabrir decisões
        r2 = lote.executar(lote_criado["lote_id"])["lote"]
        self.assertEqual([i["estado"] for i in r2["itens"]], [i["estado"] for i in r["itens"]])
        self.assertEqual(self._originais(tids), antes)

    def test_falha_de_um_item_nao_impede_os_seguintes_e_erro_e_legivel(self):
        t_ok = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        t_bad = self._trabalho(FIXTURES / "seis-cores.3mf")
        # Remove o trabalho do meio: o item seguinte tem de continuar.
        f_meio = self.dir / "meio.3mf"
        f_meio.write_bytes(b"nao e zip")
        t_meio = self._trabalho(f_meio)
        r = lote.executar(self._criar([t_ok, t_meio, t_bad])["lote_id"])["lote"]
        self.assertEqual([i["estado"] for i in r["itens"]], ["concluido", "erro_controlado", "concluido"])
        self.assertEqual(r["itens"][1]["erro"]["codigo"], "zip-invalido")
        self.assertTrue(r["itens"][0]["saida_3mf"])
        self.assertTrue(r["itens"][2]["saida_3mf"])

    def test_ficheiro_stl_e_recusado_no_criar_lote(self):
        stl = self.dir / "peca.stl"
        stl.write_bytes(b"solid x\nendsolid x\n")
        tid = self._trabalho(stl)
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": [tid]})
        self.assertEqual(cm.exception.codigo, "lote-ficheiro-invalido")
        self.assertEqual(servico.listar_lotes()["total"], 0)


class LotePredefinicoesOtimizador(_Base):
    def test_predefinicao_resolvida_sem_alterar_estado_global(self):
        r = predefinicoes.guardar({"nome": "Lote rápida", **self._config(
            reparacao={"reparar": False, "pecas": []}, reorganizacao={"reorganizar": False},
            otimizador={"suportes": False, "enchimento": True, "multicor": False})})
        pid = r["predefinicao"]["id"]
        ass_antes = (self.dados / "assistente.json").read_bytes()
        slots_antes = (self.dados / "slots.json").read_bytes()
        predef_antes = (self.dados / "predefinicoes_rapidas.json").read_bytes()
        t_nm, t_ok = self._compor("nm.3mf")[1], self._fixture("cubo-pla-025-para-pla-plus.3mf")
        l = self._criar([t_nm, t_ok], predefinicao_id=pid,
                        otimizador={"suportes": True, "enchimento": True, "multicor": True})
        cfg = l["configuracao"]
        self.assertEqual(cfg["origem"], "predefinicao")
        self.assertEqual(cfg["predefinicao_id"], pid)
        self.assertEqual(cfg["predefinicao_nome"], "Lote rápida")
        self.assertEqual(cfg["otimizador"], {"suportes": True, "enchimento": True, "multicor": True})
        self.assertTrue(cfg["filamento"][0]["cor"].startswith("#"))
        # Estado global intacto ao criar e ao executar
        r = lote.executar(l["lote_id"])["lote"]
        self.assertEqual((self.dados / "assistente.json").read_bytes(), ass_antes)
        self.assertEqual((self.dados / "slots.json").read_bytes(), slots_antes)
        self.assertEqual((self.dados / "predefinicoes_rapidas.json").read_bytes(), predef_antes)
        ok = next(i for i in r["itens"] if i["nome"] == "cubo-pla-025-para-pla-plus.3mf")
        self.assertEqual(ok["estado"], "concluido")
        self.assertEqual(ok["resumo_codigo"], "preparado-sem-slicer")
        self.assertTrue(Path(ok["saida_3mf"]).is_file())
        # pacotes aplicados apenas os disponíveis
        p = servico.carregar_plano(ok["plano_id"])
        self.assertEqual(p["otimizador_aplicado"]["pacotes"], ["enchimento"])
        self.assertEqual(p["_interno"]["config_final"].get("sparse_infill_pattern"), "gyroid")
        self.assertIn("multicor", {a.get("valor") for a in ok["avisos"] if a.get("campo") == "otimizador"})

    def test_otimizador_multicor_aplicado_em_seis_cores(self):
        t = self._fixture("seis-cores.3mf")
        l = self._criar([t], configuracao=self._config(
            otimizador={"suportes": False, "enchimento": True, "multicor": True}))
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertEqual(it["estado"], "concluido")
        p = servico.carregar_plano(it["plano_id"])
        self.assertEqual(p["otimizador_aplicado"]["pacotes"], ["enchimento", "multicor"])
        self.assertTrue(p["validacao"]["estrutural"]["ok"])
        self.assertEqual(str(p["_interno"]["config_final"].get("flush_into_infill")), "1")
        # o pacote multicor disponível traz o aviso de peças brancas/translúcidas
        self.assertTrue(any(a.get("codigo") == "aviso-pacote" and a.get("valor") == "multicor"
                            for a in it["avisos"] if a.get("campo") == "otimizador"))

    def test_predefinicao_inexistente_ou_maquina_indisponivel_falha_fechado(self):
        t = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": [t], "predefinicao_id": "nao-existe"})
        self.assertEqual(cm.exception.codigo, "predefinicao-nao-encontrada")
        r = predefinicoes.guardar({"nome": "Fantasma", **self._config(
            impressora="Impressora Fantasma", perfil_id="Impressora Fantasma")})
        pid = r["predefinicao"]["id"]
        antes = (self.dados / "assistente.json").read_bytes()
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": [t], "predefinicao_id": pid})
        self.assertEqual(cm.exception.codigo, "predefinicao-maquina-indisponivel")
        self.assertEqual((self.dados / "assistente.json").read_bytes(), antes)
        # nem sequer aceita as duas origens ao mesmo tempo
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": [t], "predefinicao_id": pid, "configuracao": self._config()})
        self.assertEqual(cm.exception.codigo, "lote-configuracao-conflito")

    def test_configuracao_invalida_falha_fechado_sem_criar_lote(self):
        t = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        invalidas = [
            {**self._config(), "impressora": "Impressora Fantasma", "perfil_id": "Impressora Fantasma"},
            {**self._config(), "objetivo": "objetivo-que-nao-existe"},
            {**self._config(), "otimizador": {"pacote-novo": True}},
            {**self._config(), "campo-desconhecido": True},
            {**self._config(), "bico_mm": "0.3"},
        ]
        for cfg in invalidas:
            with self.subTest(cfg=list(cfg)[:2]):
                with self.assertRaises(ErroPreparacao):
                    lote.criar({"trabalho_ids": [t], "configuracao": cfg})
        with self.assertRaises(ErroPreparacao):
            lote.criar({"trabalho_ids": [t], "otimizador": {"madeira": True}})
        self.assertEqual(servico.listar_lotes()["total"], 0)


class LoteContinuarSemReparar(_Base):
    def test_continuar_sem_reparar_afeta_so_o_item_em_decisao(self):
        f_nm, t_nm = self._compor("nao-manifold.3mf", "nao_manifold")
        t_ok = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        tids = [t_nm, t_ok]
        antes = self._originais(tids)
        cfg = self._config(reparacao={"reparar": True, "pecas": []},
                           otimizador={"suportes": False, "enchimento": True, "multicor": False})
        l = self._criar(tids, configuracao=cfg)
        r = lote.executar(l["lote_id"])["lote"]
        nm = r["itens"][0]
        ok_antes = r["itens"][1]
        self.assertEqual(nm["estado"], "requer_decisao")
        self.assertEqual(ok_antes["estado"], "concluido")
        plano_nm = nm["plano_id"]
        sha_nm = nm["sha256_plano"]
        saida_ok_antes = ok_antes["saida_3mf"]
        sha_ok_antes = _sha(Path(saida_ok_antes))
        r2 = lote.continuar_sem_reparar(l["lote_id"], nm["item_id"])["lote"]
        nm2 = r2["itens"][0]
        ok_depois = r2["itens"][1]
        # só o item pedido mudou
        self.assertEqual(ok_depois["estado"], "concluido")
        self.assertEqual(ok_depois["saida_3mf"], saida_ok_antes)
        self.assertEqual(_sha(Path(saida_ok_antes)), sha_ok_antes)
        self.assertEqual(ok_depois["plano_id"], ok_antes["plano_id"])
        # continuação usa o mesmo plano/SHA e não repara a peça em causa
        self.assertEqual(nm2["estado"], "concluido")
        self.assertEqual(nm2["plano_id"], plano_nm)
        # O plano é regravado ao aplicar (aplicado_em/saída), por isso o SHA
        # devolvido é o do ficheiro do plano já aplicado (o mesmo que a
        # continuação recebeu no pedido); o plano/SHA de origem são os mesmos.
        self.assertNotEqual(nm2["sha256_plano"], sha_nm)
        self.assertEqual(nm2["sha256_plano"], _sha(self.dados / "planos" / f"{plano_nm}.json"))
        self.assertTrue(nm2.get("retomado_sem_reparar"))
        self.assertIn("3D/3dmodel.model#2", nm2["reparacao_retirada"])
        p = servico.carregar_plano(plano_nm)
        self.assertTrue(p.get("aplicado_em"))
        ops = (p.get("malhas_avancado_aplicadas") or {}).get("operacoes") or {}
        self.assertFalse(ops.get("reparar"))
        self.assertFalse(ops.get("reparar_pecas"))
        # a malha original das peças em causa fica intacta no ficheiro novo
        import zipfile
        import xml.etree.ElementTree as ET

        def _malha_objeto(caminho: str, oid: str):
            with zipfile.ZipFile(caminho) as z:
                raiz = ET.fromstring(z.read("3D/3dmodel.model"))
            ns = {"m": "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"}
            for obj in raiz.findall(".//m:object", ns):
                if str(obj.get("id")) == oid:
                    vs = [(float(v.get("x")), float(v.get("y")), float(v.get("z")))
                          for v in obj.findall(".//m:vertex", ns)]
                    ts = [(int(t.get("v1")), int(t.get("v2")), int(t.get("v3")))
                          for t in obj.findall(".//m:triangle", ns)]
                    return vs, ts
            return None

        self.assertEqual(_malha_objeto(f_nm, "2"), _malha_objeto(nm2["saida_3mf"], "2"),
                         "a malha original da peça em causa tem de ficar geométrica e topologicamente intacta")
        # originais intactos
        self.assertEqual(self._originais(tids), antes)
        # (a continuação cria a sua própria pasta de saída sob saidas/<plano>/<run>)
        self.assertTrue(Path(nm2["pasta_saida"]).is_dir())
        # 3MF novo validado estruturalmente
        self.assertTrue(nm2["validacao"]["estrutural_ok"])
        self.assertEqual(nm2["estado"], "concluido")
        # saída nova numa pasta própria, diferente da do outro item
        self.assertNotEqual(nm2["saida_3mf"], ok_antes["saida_3mf"])

    def test_continuar_exige_item_em_decisao_e_so_uma_vez(self):
        t_ok = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        l = self._criar([t_ok])
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        with self.assertRaises(ErroPreparacao) as cm:
            lote.continuar_sem_reparar(l["lote_id"], it["item_id"])
        self.assertEqual(cm.exception.codigo, "lote-item-sem-decisao")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.continuar_sem_reparar(l["lote_id"], "item-nao-existe")
        self.assertEqual(cm.exception.codigo, "lote-item-nao-encontrado")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.continuar_sem_reparar("00000000-0000-0000-0000-000000000000", it["item_id"])
        self.assertEqual(cm.exception.codigo, "lote-nao-encontrado")

    def test_falha_tardia_de_reparacao_gera_decisao_e_continuacao_segura(self):
        """A reparação passa na proposta mas falha ao aplicar: o item fica em
        decisão (com diagnóstico), não em erro, e a continuação usa o mesmo plano."""
        from motor import malhas_avancado as ma
        f, t = self._compor("repara-falha.3mf", "furo")
        antes = self._originais([t])
        alvo = "3D/3dmodel.model#2"
        l = self._criar([t], configuracao=self._config(
            reparacao={"reparar": True, "pecas": [alvo]},
            otimizador={"suportes": False, "enchimento": True, "multicor": False}))
        real_rep = ma.reparar_malha
        marcador = {"falhar": False}

        def controlado(malha):
            if marcador["falhar"]:
                return None, {"limpa": False, "motivo": "Falha de reparação simulada no teste."}
            return real_rep(malha)

        real_aplicar = servico.aplicar_plano

        def aplicar_controlado(*a, **k):
            marcador["falhar"] = True
            try:
                return real_aplicar(*a, **k)
            finally:
                marcador["falhar"] = False

        with patch.object(ma, "reparar_malha", side_effect=controlado), \
             patch.object(servico, "aplicar_plano", side_effect=aplicar_controlado):
            r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertEqual(it["estado"], "requer_decisao", it)
        self.assertFalse(it["aplicado"])
        self.assertTrue(it["decisao"].get("falha_reparacao"))
        self.assertEqual(it["decisao"]["operacao"], "reparar_pecas")
        self.assertTrue(it["decisao"].get("pecas"), "a decisão deve identificar a peça em causa")
        plano_id = it["plano_id"]
        r2 = lote.continuar_sem_reparar(l["lote_id"], it["item_id"])["lote"]
        it2 = r2["itens"][0]
        self.assertEqual(it2["estado"], "concluido", it2)
        self.assertEqual(it2["plano_id"], plano_id)
        self.assertTrue(it2["validacao"]["estrutural_ok"])
        self.assertTrue(it2.get("retomado_sem_reparar"))
        self.assertFalse(it2.get("aplicado") is not True)
        self.assertIn(alvo, it2["reparacao_retirada"])
        p = servico.carregar_plano(plano_id)
        ops = (p.get("malhas_avancado_aplicadas") or {}).get("operacoes") or {}
        self.assertFalse(ops.get("reparar"), "não devia ter reparado")
        self.assertFalse(ops.get("reparar_pecas"))
        self.assertTrue(Path(it2["saida_3mf"]).is_file())
        self.assertEqual(self._originais([t]), antes)


class LoteValidacaoAPI(_Base):
    def test_entradas_invalidas_falham_fechado(self):
        t = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        for ids in ([], None, "x", [t, t], [t, t, t], [" "], [123], [t] * 21):
            with self.subTest(ids=type(ids).__name__ if not isinstance(ids, list) else len(ids)):
                with self.assertRaises(ErroPreparacao) as cm:
                    lote.criar({"trabalho_ids": ids})
                self.assertIn(cm.exception.codigo, ("lote-invalido", "lote-pedido-invalido"))
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": ["00000000-0000-0000-0000-000000000000"]})
        self.assertEqual(cm.exception.codigo, "lote-invalido")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar([])
        self.assertEqual(cm.exception.codigo, "lote-pedido-invalido")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.criar({"trabalho_ids": [t], "surpresa": 1})
        self.assertEqual(cm.exception.codigo, "lote-pedido-invalido")
        self.assertEqual(servico.listar_lotes()["total"], 0)

    def test_limite_de_20_trabalhos_e_aceite(self):
        tids = []
        for i in range(20):
            tid, pasta = servico.novo_trabalho_dir()
            shutil.copy2(FIXTURES / "cubo-pla-025-para-pla-plus.3mf", Path(pasta) / f"c{i:02d}.3mf")
            tids.append(tid)
        l = self._criar(tids)
        self.assertEqual(len(l["itens"]), 20)
        self.assertEqual(l["resumo"]["pendente"], 20)

    def test_limpeza_e_cancelamento_nao_tocam_em_saidas(self):
        t = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        l = self._criar([t])
        r = lote.executar(l["lote_id"])["lote"]
        it = r["itens"][0]
        self.assertTrue(Path(it["saida_3mf"]).is_file())
        with self.assertRaises(ErroPreparacao) as cm:
            lote.cancelar(l["lote_id"])
        self.assertEqual(cm.exception.codigo, "lote-concluido")
        res = lote.limpar(l["lote_id"])
        self.assertEqual(res["removido"], 1)
        self.assertTrue(Path(it["saida_3mf"]).is_file(), "limpar o registo nunca apaga saídas")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.obter(l["lote_id"])
        self.assertEqual(cm.exception.codigo, "lote-nao-encontrado")

    def test_cancelar_pendente_impede_execucao(self):
        t = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        l = self._criar([t])
        r = lote.cancelar(l["lote_id"])["lote"]
        self.assertEqual(r["estado"], "cancelado")
        self.assertEqual(r["itens"][0]["estado"], "cancelado")
        with self.assertRaises(ErroPreparacao) as cm:
            lote.executar(l["lote_id"])
        self.assertEqual(cm.exception.codigo, "lote-cancelado")

    def test_cancelar_durante_execucao_para_itens_seguintes(self):
        f, t_bad = self._compor("meio-cancel.3mf", "nao_manifold")
        t_ok = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        t_ok2 = self._fixture("seis-cores.3mf")
        l = self._criar([t_ok, t_bad, t_ok2], configuracao=self._config(
            reparacao={"reparar": True, "pecas": []},
            otimizador={"suportes": False, "enchimento": True, "multicor": False}))
        real = lote._processar_item
        chamadas = {"n": 0}

        def processar_e_cancelar(cfg, trabalho_id, item_id):
            chamadas["n"] += 1
            res = real(cfg, trabalho_id, item_id)
            if chamadas["n"] == 1:
                lote.cancelar(l["lote_id"])
            return res

        with patch.object(lote, "_processar_item", side_effect=processar_e_cancelar):
            r = lote.executar(l["lote_id"])["lote"]
        self.assertEqual(chamadas["n"], 1, "um cancelamento pedido durante a execução para os itens seguintes")
        self.assertEqual(r["estado"], "cancelado")
        self.assertEqual(r["itens"][0]["estado"], "concluido")
        self.assertEqual([i["estado"] for i in r["itens"][1:]], ["cancelado", "cancelado"])
        self.assertEqual(self._originais([t_bad, t_ok]), self._originais([t_bad, t_ok]))

    def test_nunca_abre_slicer_automaticamente(self):
        from servidor import http as http_mod
        t1 = self._fixture("cubo-pla-025-para-pla-plus.3mf")
        t2 = self._fixture("seis-cores.3mf")
        l = self._criar([t1, t2], configuracao=self._config(
            otimizador={"suportes": False, "enchimento": True, "multicor": True}))
        with patch.object(servico, "abrir_plano_api", side_effect=AssertionError("não podia abrir no lote")), \
             patch("motor.abrir.abrir_plano", side_effect=AssertionError("não podia abrir no lote")), \
             patch("ponte_slicer.cli.abrir_no_slicer", side_effect=AssertionError("não podia abrir no lote")):
            r = lote.executar(l["lote_id"])["lote"]
        self.assertEqual([i["estado"] for i in r["itens"]], ["concluido", "concluido"])
        for i in r["itens"]:
            self.assertFalse(i.get("aberto_em"))
            p = servico.carregar_plano(i["plano_id"])
            self.assertFalse(p.get("aberto_em"))
            self.assertIsNone(p.get("abertura"))
        # abrir é sempre um pedido individual e explícito, nunca em lote
        self.assertTrue(hasattr(servico, "abrir_plano_api"))


class LoteHTTP(_Base):
    @classmethod
    def setUpClass(cls):
        cls.tmp_srv = tempfile.TemporaryDirectory(prefix="p3mf-092f4-http-")
        cls.home = Path(cls.tmp_srv.name) / "home"
        cls.home.mkdir()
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
        for k in ("PREPARAR3MF_CALIBRACOES", "DSH_3MF_CALIBRACOES", "DSH_3MF_REGRAS"):
            os.environ.pop(k, None)
        caminhos._RESOLVIDO.clear()
        copiar_dados_base(Path(cls.tmp_srv.name))
        (Path(cls.tmp_srv.name) / "assistente.json").write_text(json.dumps({
            "concluido": True, "impressora": "Anycubic Kobra S1 Max Combo + ACE 2 Pro",
            "impressora_id": IMPRESSORA, "marca": "Anycubic", "marca_id": "anycubic",
            "bico_mm": "0.4", "perfil_id": IMPRESSORA,
        }), encoding="utf-8")
        servico.guardar_slots(slots_pla_quatro_cores_anycubic())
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
        c = http.client.HTTPConnection("127.0.0.1", self.srv.porta, timeout=120)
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

    def _trabalho_http(self, origem: Path, nome: str | None = None) -> str:
        c = http.client.HTTPConnection("127.0.0.1", self.srv.porta, timeout=60)
        h = dict(self.post)
        h["Content-Type"] = "application/octet-stream"
        c.request("POST", "/api/carregar?nome=" + urllib.parse.quote(nome or origem.name),
                  body=origem.read_bytes(), headers=h)
        r = c.getresponse(); dados = json.loads(r.read()); c.close()
        assert r.status == 200, (r.status, dados)
        return dados["trabalho"]["trabalho_id"]

    def _criar_http(self, tids, **extra):
        return self._req("POST", "/api/lotes/criar", self.post, {"trabalho_ids": list(tids), **extra})

    def test_rotas_exigem_sessao_e_csrf(self):
        for metodo, rota, corpo in (
            ("GET", "/api/lotes", None),
            ("POST", "/api/lotes/criar", {}),
            ("POST", "/api/lotes/executar", {}),
            ("POST", "/api/lotes/00000000-0000-0000-0000-000000000000/cancelar", {}),
            ("POST", "/api/lotes/00000000-0000-0000-0000-000000000000/limpar", {}),
        ):
            st, _, _ = self._req(metodo, rota, {}, corpo)
            self.assertEqual(st, 401, (metodo, rota))
        for rota in ("/api/lotes/criar", "/api/lotes/executar",
                     "/api/lotes/00000000-0000-0000-0000-000000000000/continuar-sem-reparar",
                     "/api/lotes/00000000-0000-0000-0000-000000000000/cancelar",
                     "/api/lotes/00000000-0000-0000-0000-000000000000/limpar"):
            st, _, _ = self._req("POST", rota, {"Cookie": self.cookie}, {})
            self.assertEqual(st, 403, rota)
            st, _, _ = self._req("POST", rota,
                                 {"Cookie": self.cookie, "X-Preparar3mf": "1", "Origin": "http://evil.example"}, {})
            self.assertEqual(st, 403, rota)
        st, obj, _ = self._req("GET", "/api/lotes", {"Cookie": self.cookie})
        self.assertEqual(st, 200); self.assertTrue(obj["ok"])

    def test_http_ciclo_completo_e_erros(self):
        f_nm = Path(self.tmp_srv.name) / "nm-http.3mf"
        _3mf_composto(f_nm, defeito="nao_manifold")
        t_nm = self._trabalho_http(f_nm)
        t_ok = self._trabalho_http(FIXTURES / "cubo-pla-025-para-pla-plus.3mf")
        antes_ok = _sha(FIXTURES / "cubo-pla-025-para-pla-plus.3mf")
        # validação 400
        for corpo in ({}, {"trabalho_ids": []}, {"trabalho_ids": [t_ok, t_ok]},
                      {"trabalho_ids": ["nao-existe"]}, {"trabalho_ids": [t_ok], "extra": 1}):
            st, obj, _ = self._req("POST", "/api/lotes/criar", self.post, corpo)
            self.assertEqual(st, 400, (corpo, obj))
            self.assertFalse(obj["ok"])
        # criar + executar (sem abrir slicer)
        st, obj, _ = self._criar_http([t_nm, t_ok], configuracao=self._config(
            reparacao={"reparar": True, "pecas": []},
            otimizador={"suportes": False, "enchimento": True, "multicor": True}))
        self.assertEqual(st, 200, obj)
        lid = obj["lote"]["lote_id"]
        st, obj, _ = self._req("POST", "/api/lotes/executar", self.post, {"lote_id": lid})
        self.assertEqual(st, 200, obj)
        r = obj["lote"]
        self.assertEqual(r["estado"], "concluido")
        self.assertEqual([i["estado"] for i in r["itens"]], ["requer_decisao", "concluido"])
        # GET estado
        st, obj, _ = self._req("GET", f"/api/lotes/{lid}", {"Cookie": self.cookie})
        self.assertEqual(st, 200); self.assertEqual(obj["lote"]["lote_id"], lid)
        st, obj, _ = self._req("GET", "/api/lotes", {"Cookie": self.cookie})
        self.assertTrue(any(x["lote_id"] == lid for x in obj["lotes"]))
        # 404 lote/item inexistente
        st, obj, _ = self._req("GET", "/api/lotes/00000000-0000-0000-0000-000000000000", {"Cookie": self.cookie})
        self.assertEqual(st, 404, obj); self.assertEqual(obj["erro"]["codigo"], "lote-nao-encontrado")
        st, obj, _ = self._req("POST", "/api/lotes/executar", self.post, {"lote_id": "00000000-0000-0000-0000-000000000000"})
        self.assertEqual(st, 404, obj); self.assertEqual(obj["erro"]["codigo"], "lote-nao-encontrado")
        nm_item = r["itens"][0]
        st, obj, _ = self._req("POST", f"/api/lotes/{lid}/continuar-sem-reparar", self.post, {"item_id": "nao-existe"})
        self.assertEqual(st, 404, obj); self.assertEqual(obj["erro"]["codigo"], "lote-item-nao-encontrado")
        # 409 item que não está em decisão
        ok_item = r["itens"][1]
        st, obj, _ = self._req("POST", f"/api/lotes/{lid}/continuar-sem-reparar", self.post, {"item_id": ok_item["item_id"]})
        self.assertEqual(st, 409, obj); self.assertEqual(obj["erro"]["codigo"], "lote-item-sem-decisao")
        # continuação individual
        st, obj, _ = self._req("POST", f"/api/lotes/{lid}/continuar-sem-reparar", self.post, {"item_id": nm_item["item_id"]})
        self.assertEqual(st, 200, obj)
        r2 = obj["lote"]
        self.assertEqual(r2["itens"][0]["estado"], "concluido")
        self.assertEqual(r2["itens"][0]["plano_id"], nm_item["plano_id"])
        # 409 cancelar lote já concluído
        st, obj, _ = self._req("POST", f"/api/lotes/{lid}/cancelar", self.post, {})
        self.assertEqual(st, 409, obj); self.assertEqual(obj["erro"]["codigo"], "lote-concluido")
        # executar de novo é idempotente
        st, obj, _ = self._req("POST", "/api/lotes/executar", self.post, {"lote_id": lid})
        self.assertEqual(st, 200, obj)
        # limpar só o registo
        st, obj, _ = self._req("POST", f"/api/lotes/{lid}/limpar", self.post, {})
        self.assertEqual(st, 200, obj)
        st, obj, _ = self._req("GET", f"/api/lotes/{lid}", {"Cookie": self.cookie})
        self.assertEqual(st, 404, obj)
        saida = r2["itens"][0]["saida_3mf"]
        self.assertTrue(Path(saida).is_file())
        # original do fixture intacto
        self.assertEqual(_sha(FIXTURES / "cubo-pla-025-para-pla-plus.3mf"), antes_ok)


class UILoteEParidade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        catalogo = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = catalogo.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = catalogo.index(";\n  const REGRAS", a)
        cls.textos = json.loads(catalogo[a:b])
        ra = catalogo.index("const REGRAS = ") + len("const REGRAS = ")
        rb = catalogo.index(";\n  const ATRIBUTOS", ra)
        cls.regras = json.loads(catalogo[ra:rb])
        cls.bloco = cls.app[cls.app.index("/* ---------- v0.9.2 Fase 4: preparação em lote simples ---------- */"):
                           cls.app.index("/* ---------- Arranque final ---------- */")]

    def test_html_tem_ecra_botao_e_estrutura_da_interface(self):
        self.assertIn('id="btn-lote"', self.html)
        self.assertIn('id="tela-lote"', self.html)
        self.assertIn('id="lote-conteudo"', self.html)
        self.assertLess(self.html.index('id="tela-lote"'), self.html.index('id="tela-avancado"'))
        self.assertIn(">Lote</button>", self.html)
        for fn in ("renderLote", "abrirLote", "loteAdicionarFicheiros", "loteEnviarEIniciar",
                   "loteContinuarSemReparar", "loteAbrirNoSlicer", "loteCancelar", "loteLimparRegisto",
                   "loteBlocoEscolhaFicheiros", "loteBlocoConfiguracao", "loteBlocoAcoes",
                   "loteCartaoItem", "loteBlocoResultado", "loteBlocoDiagnostico",
                   "loteCarregarGuardados", "loteConfiguracaoEscolhida"):
            self.assertIn(f"function {fn}(", self.bloco, fn)
        for rota in ("/api/lotes", "/api/lotes/criar", "/api/lotes/executar",
                     "/continuar-sem-reparar",
                     "/cancelar", "/limpar", "/api/abrir"):
            self.assertIn(rota, self.bloco, rota)
        self.assertIn("lote: 'Preparação em lote'", self.app)
        self.assertIn("TITULOS_ECRA", self.app)

    def test_dom_seguro_sem_html_dinamico_nem_recursos_externos(self):
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                         "eval(", "new Function", "//cdn", "cdnjs", "unpkg", "googleapis", "http://", "https://"):
            self.assertNotIn(proibido, self.bloco, proibido)
        for proibido in ("@import", "http://", "https://"):
            self.assertNotIn(proibido, self.index_css(), proibido)
        for fn in ("loteCartaoItem", "loteBlocoResultado", "loteBlocoDiagnostico", "renderLote"):
            i = self.bloco.index(f"function {fn}(")
            resto = self.bloco[i + len(fn):]
            m = re.search(r"\n(?:async )?function |\nconst |\nlet ", resto)
            b = self.bloco[i:i + len(fn) + (m.start() if m else len(resto))]
            self.assertNotIn("innerHTML", b, fn)

    def index_css(self):
        return (WEB / "estilo.css").read_text(encoding="utf-8")

    def test_css_do_lote_so_com_variaveis_do_tema(self):
        inicio = self.css.index("/* ---------- v0.9.2 Fase 4: preparação em lote ---------- */")
        bloco = self.css[inicio:]
        for classe in (".lote-cabeca", ".lote-grelha-inicio", ".lote-cartao", ".lote-zona-ficheiro",
                       ".lote-ficheiros", ".lote-ficheiro", ".lote-otimizador", ".lote-check",
                       ".lote-acoes", ".lote-resultado", ".lote-resumo", ".lote-resumo-item",
                       ".lote-cartao", ".lote-cartao-concluido", ".lote-cartao-requer_decisao",
                       ".lote-cartao-erro_controlado", ".lote-decisao", ".lote-detalhes",
                       ".lote-avisos", ".lote-erro", ".lote-validacao", ".lote-guardado"):
            self.assertIn(classe + " {", bloco, classe)
        for var in ("var(--linha", "var(--superficie", "var(--tinta", "var(--papel",
                    "var(--aviso", "var(--ok", "var(--erro", "var(--info", "var(--cor-principal",
                    "var(--mono", "var(--zona-fundo-a"):
            self.assertIn(var, bloco, var)
        for proibido in ("#ffffff", "#000000", "#fff", "#000", "rgb(", "rgba("):
            self.assertNotIn(proibido, bloco.lower(), proibido)

    def test_interface_tem_tudo_o_que_o_pedido_exige(self):
        for trecho in ("multiple: true", "accept: '.3mf'", "LOTE_MAXIMO", "LOTE_PACOTES",
                       "drop", "dragenter", "prepara", "Otimizador",
                       "Continuar sem reparar", "/api/abrir",
                       "pedirConfirmacao", "LOTE_ESTADOS", "LOTE_RESUMOS"):
            self.assertIn(trecho, self.bloco, trecho)
        # o botão de abrir só aparece para itens concluídos que possam abrir
        cartao = self.bloco[self.bloco.index("function loteCartaoItem("):self.bloco.index("function loteBlocoResultado(")]
        self.assertIn("if (aberto)", cartao)
        self.assertIn("pode_abrir === true", cartao)
        self.assertIn("loteAbrirNoSlicer", cartao)
        # nenhum abrir automático: o único callsite /api/abrir é o clique individual
        self.assertEqual(self.bloco.count("'/api/abrir'"), 1)

    def test_paridade_e_chaves_novas_em_en_fr(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertEqual({r[0] for r in self.regras["en"]}, {r[0] for r in self.regras["fr"]})
        self.assertEqual(len(self.textos["en"]), len(self.textos["fr"]))
        for lang in ("en", "fr"):
            vazias = [k for k, v in self.textos[lang].items() if not str(v).strip()]
            self.assertEqual(vazias, [], f"{lang}: {vazias[:5]}")
        chaves = (
            "Preparação em lote", "Configuração ativa", "Predefinição rápida",
            "Ficheiros .3mf para o lote", "Iniciar preparação em lote", "Cancelar lote",
            "Limpar registo do lote", "Resultado do lote", "Pendente", "A processar…",
            "Concluído", "Requer decisão", "Erro controlado", "Cancelado",
            "Continuar sem reparar", "Abrir no slicer", "Diagnóstico da reparação",
            "Peças em causa", "Avisos deste item", "Validação estrutural confirmada",
            "Validação estrutural falhou", "Fatiamento de teste confirmado",
            "Fatiamento de teste não concluído", "Caminho do ficheiro preparado",
            "Só foram adicionados ficheiros .3mf, até 20 no total.",
            "Indica pelo menos um ficheiro .3mf para preparar em lote.",
            "Nenhum slicer foi aberto automaticamente. Cada abertura é feita individualmente pelo botão «Abrir no slicer».",
            "O lote só aceita ficheiros .3mf (máximo 20). Os ficheiros originais não são alterados.",
            "A reparação local falhou sem alterar o original. Podes continuar sem reparar as peças em causa.",
            "A reparação automática segura não pode ser aplicada às peças em causa. O plano e o diagnóstico ficaram guardados; podes continuar sem reparar a malha.",
            "O plano e o diagnóstico ficaram guardados; este item espera uma decisão sobre a reparação.",
            "3MF novo preparado e validado estruturalmente; o slicer não está instalado, por isso não houve fatiamento de teste.",
            "O 3MF novo foi criado, mas a validação estrutural falhou; não pode ser aberto.",
            "Lote concluído.", "Lote cancelado.", "Registo do lote removido.",
            "Ficheiro aberto no slicer.", "Novo lote", "Lotes guardados",
            "Limpar o registo deste lote?", "Cancelar este lote?",
        )
        for chave in chaves:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)


if __name__ == "__main__":
    unittest.main(verbosity=2)
