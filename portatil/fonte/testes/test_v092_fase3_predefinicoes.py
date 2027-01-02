"""Testes da v0.9.2 — Fase 3: predefinições rápidas de 1 clique.

Cobrem:
- CRUD completo via serviço e via API HTTP (sessão/CSRF/origem);
- limite máximo estrito de 8 predefinições (a 9.ª é recusada, 409);
- validação fail-closed: nomes vazios/duplicados, payloads malformados,
  pacotes desconhecidos do otimizador e tentativa de injetar segredos;
- persistência e recarregamento a partir do disco (escrita atómica);
- exportar/importar definições JSON com predefinições e retrocompatibilidade
  estrita com um JSON v0.9.1 sem a secção de predefinições;
- aplicação fail-closed quando a impressora/perfil/bico está ausente do
  catálogo: nada é inventado e o motivo volta em ``ignorados``;
- UI segura (sem HTML dinâmico), CSS só com variáveis do tema e paridade
  PT/EN/FR (0 chaves vazias).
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
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base  # noqa: E402

WEB = RAIZ / "recursos" / "web"
IMPRESSORA = "Anycubic Kobra S1 Max"

from motor import caminhos  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from motor.otimizador_impressao import PACOTES, normalizar_pacotes  # noqa: E402
from servidor import definicoes, predefinicoes  # noqa: E402
from servidor import servico  # noqa: E402

PACOTES_IDS = [p[0] for p in PACOTES]
assert PACOTES_IDS == ["suportes", "enchimento", "multicor"], PACOTES_IDS


def _config_valida(impressora=IMPRESSORA, perfil=None, marca="anycubic", bico="0.4", **extra):
    cfg = {
        "impressora": impressora,
        "perfil_id": perfil or impressora,
        "marca_id": marca,
        "bico_mm": bico,
        "objetivo": "funcional",
        "tipo_peca": "funcional",
        "nota_utilizador": "teste da fase 3",
        "filamento": [
            {"indice": 1, "nome": "vermelho", "marca": "Anycubic", "cor": "#c83232", "material": "PLA"},
            {"indice": 2, "nome": "azul", "marca": "Anycubic", "cor": "#2855d8", "material": "PETG"},
            {"indice": 3, "nome": "", "marca": "", "cor": "", "material": ""},
            {"indice": 4, "nome": "", "marca": "", "cor": "", "material": ""},
        ],
        "reorganizacao": {"reorganizar": True},
        "reparacao": {"reparar": True, "pecas": ["peca-a"]},
        "abrir_no_slicer": False,
        "otimizador": {"suportes": True, "enchimento": False, "multicor": False},
    }
    # atalhos usados nos testes: marca_id, bico_mm, perfil_id e campos extra
    for k in ("marca_id", "bico_mm", "perfil_id"):
        if k in extra:
            cfg[k] = extra.pop(k)
    cfg.update(extra)
    return cfg


class _Base(unittest.TestCase):
    """Ambiente temporário isolado, com dados-base e assistente concluído."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-092f3-")
        self.dir = Path(self.tmp.name)
        self.dados = self.dir / "dados"
        self.dados.mkdir()
        self.regras = self.dados / "regras.yaml"
        copiar_dados_base(self.dados)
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
            "concluido": True,
            "impressora": "Anycubic Kobra S1 Max Combo + ACE 2 Pro",
            "impressora_id": IMPRESSORA,
            "marca": "Anycubic", "marca_id": "anycubic", "bico_mm": "0.4",
        }, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        caminhos._RESOLVIDO.clear()
        self.env.stop()
        self.tmp.cleanup()

    def _guardar(self, nome="Rápida", **mudancas):
        cfg = _config_valida(**mudancas)
        return predefinicoes.guardar({"nome": nome, **cfg})

    def _ficheiro(self) -> Path:
        return self.dados / "predefinicoes_rapidas.json"


class NormalizacaoPacotes(unittest.TestCase):
    def test_desligados_por_omissao(self):
        for valor in (None, False, "", []):
            with self.subTest(valor=valor):
                self.assertEqual(normalizar_pacotes(valor),
                                 {"suportes": False, "enchimento": False, "multicor": False})

    def test_objeto_omite_desconhecidas_desligadas(self):
        self.assertEqual(normalizar_pacotes({"suportes": True}),
                         {"suportes": True, "enchimento": False, "multicor": False})
        self.assertEqual(normalizar_pacotes({"multicor": True, "enchimento": True}),
                         {"suportes": False, "enchimento": True, "multicor": True})

    def test_lista_liga_so_os_indicados(self):
        self.assertEqual(normalizar_pacotes(["multicor"]),
                         {"suportes": False, "enchimento": False, "multicor": True})

    def test_recusa_desconhecidos_e_tipos_errados(self):
        for valor in ({"madeira": True}, {"suportes": "sim"}, {"suportes": 1}, ["x"],
                      {"Suportes": True}):
            with self.subTest(valor=valor), self.assertRaises(ErroPreparacao) as cm:
                normalizar_pacotes(valor)
            self.assertIn(cm.exception.codigo, ("otimizador-pacote-desconhecido", "otimizador-invalido"))


class CRUDPredefinicoes(_Base):
    def test_criar_listar_renomear_eliminar(self):
        r = self._guardar()
        self.assertEqual(r["total"], 1)
        item = r["predefinicao"]
        self.assertEqual(item["nome"], "Rápida")
        self.assertTrue(item["id"])
        self.assertEqual(item["impressora"], IMPRESSORA)
        self.assertEqual(item["perfil_id"], IMPRESSORA)
        self.assertEqual(item["bico_mm"], "0.4")
        self.assertEqual(item["filamento"][0]["material"], "PLA")
        self.assertEqual(item["filamento"][0]["cor"], "#c83232")
        self.assertEqual(item["reorganizacao"], {"reorganizar": True})
        self.assertEqual(item["reparacao"], {"reparar": True, "pecas": ["peca-a"]})
        self.assertEqual(item["abrir_no_slicer"], False)
        self.assertEqual(item["otimizador"], {"suportes": True, "enchimento": False, "multicor": False})
        self.assertEqual(r["maximo"], 8)
        self.assertEqual(r["revisao"], 1)
        self.assertEqual(len(r["sha256"]), 64)

        estado = predefinicoes.estado()
        self.assertEqual(estado["total"], 1)
        self.assertEqual(estado["predefinicoes"][0]["id"], item["id"])

        r2 = predefinicoes.atualizar({"id": item["id"], "nome": "Outra"})
        self.assertEqual(r2["predefinicao"]["nome"], "Outra")
        self.assertEqual(r2["predefinicao"]["bico_mm"], "0.4")
        self.assertEqual(r2["predefinicao"]["criado_em"], item["criado_em"])
        self.assertEqual(r2["revisao"], 2)

        r3 = predefinicoes.remover(item["id"])
        self.assertEqual(r3["removidos"], 1)
        self.assertEqual(r3["total"], 0)
        self.assertEqual(predefinicoes.estado()["predefinicoes"], [])

    def test_persistencia_e_recarregamento_a_partir_do_disco(self):
        r = self._guardar(nome="Persistida", bico_mm="0.6")
        p = self._ficheiro()
        self.assertTrue(p.is_file())
        doc = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(doc["schema"], 1)
        self.assertEqual(doc["revisao"], 1)
        self.assertEqual(doc["predefinicoes"][0]["nome"], "Persistida")
        self.assertEqual(doc["predefinicoes"][0]["bico_mm"], "0.6")
        self.assertIn("atualizado_em", doc)
        # simula reinício do processo: caches limpos e nova leitura do disco
        caminhos._RESOLVIDO.clear()
        from motor import regras as _regras
        _regras.limpar_cache()
        estado = predefinicoes.estado()
        self.assertEqual(estado["total"], 1)
        self.assertEqual(estado["predefinicoes"][0]["id"], r["predefinicao"]["id"])
        self.assertEqual(estado["revisao"], 1)

    def test_escrita_atomica_nao_deixa_temporarios(self):
        self._guardar()
        self._guardar(nome="Segunda")
        self.assertEqual(sorted(p.name for p in self.dados.iterdir() if p.name.startswith("predefinicoes_rapidas")),
                         ["predefinicoes_rapidas.json"])

    def test_limite_estrito_de_oito_e_nona_recusada(self):
        ids = []
        for i in range(8):
            r = self._guardar(nome=f"Predefinição {i}")
            ids.append(r["predefinicao"]["id"])
        self.assertEqual(predefinicoes.estado()["total"], 8)
        antes = self._ficheiro().read_bytes()
        with self.assertRaises(ErroPreparacao) as cm:
            self._guardar(nome="A nona")
        self.assertEqual(cm.exception.codigo, "predefinicao-limite")
        self.assertIn("8", cm.exception.mensagem)
        self.assertEqual(self._ficheiro().read_bytes(), antes)
        self.assertEqual(predefinicoes.estado()["total"], 8)
        # eliminar uma volta a permitir criar
        predefinicoes.remover(ids[0])
        r = self._guardar(nome="A nona")
        self.assertEqual(r["total"], 8)
        self.assertEqual(predefinicoes.estado()["total"], 8)

    def test_nome_vazio_curto_tipo_errado_e_longo(self):
        for nome in ("", "   ", None, 123, "x" * 61, "nome\ncom controlo\x00"):
            with self.subTest(nome=nome), self.assertRaises(ErroPreparacao) as cm:
                self._guardar(nome=nome)
            self.assertIn(cm.exception.codigo, ("predefinicao-nome-invalido", "predefinicao-invalido"))
        self.assertEqual(predefinicoes.estado()["total"], 0)
        self.assertFalse(self._ficheiro().exists())

    def test_nome_duplicado_case_insensitive(self):
        self._guardar(nome="Impressão Rápida")
        antes = self._ficheiro().read_bytes()
        for nome in ("Impressão Rápida", "  impressão rápida  ", "IMPRESSÃO RÁPIDA"):
            with self.subTest(nome=nome), self.assertRaises(ErroPreparacao) as cm:
                self._guardar(nome=nome)
            self.assertEqual(cm.exception.codigo, "predefinicao-nome-duplicado")
        self.assertEqual(self._ficheiro().read_bytes(), antes)
        self.assertEqual(predefinicoes.estado()["total"], 1)

    def test_renomear_para_nome_de_outra_recusado(self):
        a = self._guardar(nome="A")["predefinicao"]
        self._guardar(nome="B")
        antes = self._ficheiro().read_bytes()
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.atualizar({"id": a["id"], "nome": "b"})
        self.assertEqual(cm.exception.codigo, "predefinicao-nome-duplicado")
        self.assertEqual(self._ficheiro().read_bytes(), antes)

    def test_atualizar_com_config_completa(self):
        pid = self._guardar()["predefinicao"]["id"]
        nova = _config_valida(impressora="Anycubic Kobra 2 Plus", perfil="Anycubic Kobra 2 Plus",
                              bico="0.4")
        nova.update({"id": pid, "nome": "Atualizada", "abrir_no_slicer": True,
                     "otimizador": {"multicor": True}, "reorganizacao": {"reorganizar": False}})
        r = predefinicoes.atualizar(nova)
        item = r["predefinicao"]
        self.assertEqual(item["nome"], "Atualizada")
        self.assertEqual(item["impressora"], "Anycubic Kobra 2 Plus")
        self.assertEqual(item["abrir_no_slicer"], True)
        self.assertEqual(item["otimizador"], {"suportes": False, "enchimento": False, "multicor": True})
        self.assertEqual(item["reorganizacao"], {"reorganizar": False})

    def test_atualizar_sem_config_exige_campos_obrigatorios(self):
        pid = self._guardar()["predefinicao"]["id"]
        antes = self._ficheiro().read_bytes()
        with self.assertRaises(ErroPreparacao):
            predefinicoes.atualizar({"id": pid, "impressora": "Outra"})
        self.assertEqual(self._ficheiro().read_bytes(), antes)

    def test_atualizar_remover_inexistente_e_id_invalido(self):
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.atualizar({"id": "nao-existe", "nome": "X"})
        self.assertEqual(cm.exception.codigo, "predefinicao-nao-encontrada")
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.remover("nao-existe")
        self.assertEqual(cm.exception.codigo, "predefinicao-nao-encontrada")
        for pid in ("", "com espaço", "../fora", 123, None):
            with self.subTest(pid=pid), self.assertRaises(ErroPreparacao) as cm:
                predefinicoes.remover(pid)
            self.assertEqual(cm.exception.codigo, "predefinicao-id-invalido")
        self.assertEqual(predefinicoes.estado()["total"], 0)

    def test_objetivo_personalizado_das_regras_e_aceite(self):
        r = self._guardar(nome="Objetivo próprio", objetivo="imprimir_ao_sol")
        self.assertEqual(r["predefinicao"]["objetivo"], "imprimir_ao_sol")
        r2 = self._guardar(nome="Com espaços", objetivo="peca exterior")
        self.assertEqual(r2["predefinicao"]["objetivo"], "peca exterior")

    def test_otimizador_desligado_por_omissao(self):
        cfg = _config_valida()
        cfg.pop("otimizador")
        cfg.pop("reorganizacao")
        cfg.pop("reparacao")
        cfg.pop("abrir_no_slicer")
        r = predefinicoes.guardar({"nome": "Omissão", **cfg})
        item = r["predefinicao"]
        self.assertEqual(item["otimizador"], {"suportes": False, "enchimento": False, "multicor": False})
        self.assertEqual(item["reorganizacao"], {"reorganizar": False})
        self.assertEqual(item["reparacao"], {"reparar": False, "pecas": []})
        self.assertEqual(item["abrir_no_slicer"], True)

    def test_pacotes_desconhecidos_e_valores_invalidos(self):
        casos = (
            {"madeira": True}, {"suportes": "sim"}, {"suportes": 1},
            {"suportes": True, "extra": False}, ["suportes"], "suportes",
        )
        for otim in casos:
            with self.subTest(otim=otim), self.assertRaises(ErroPreparacao) as cm:
                self._guardar(nome="Pacote", otimizador=otim)
            self.assertIn(cm.exception.codigo, ("predefinicao-pacote-invalido", "predefinicao-invalida"))
        self.assertEqual(predefinicoes.estado()["total"], 0)

    def test_segredos_rejeitados_em_qualquer_nivel(self):
        segredos = (
            {"api_key": "x"}, {"chave": "x"}, {"chave_ia": "x"}, {"token": "x"},
            {"segredo": "x"}, {"segredos": {"a": 1}}, {"password": "x"},
            {"ia_config": {"provider": "openai"}}, {"cofre": {"a": 1}},
            {"credenciais": "x"}, {"authorization": "Bearer x"},
        )
        antes_existe = self._ficheiro().exists()
        for extra in segredos:
            with self.subTest(extra=extra), self.assertRaises(ErroPreparacao) as cm:
                self._guardar(nome="Segredo", **extra)
            self.assertIn(cm.exception.codigo, ("predefinicao-segredo", "predefinicao-invalida"))
        # aninhado dentro de uma estrutura aceite
        cfg = _config_valida()
        cfg["reparacao"] = {"reparar": True, "pecas": ["peca"], "token": "x"}
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.guardar({"nome": "Aninhado", **cfg})
        self.assertIn(cm.exception.codigo, ("predefinicao-segredo", "predefinicao-invalida"))
        self.assertFalse(antes_existe)
        self.assertFalse(self._ficheiro().exists())

    def test_payloads_malformados_nao_alteram_estado(self):
        self._guardar(nome="Base")
        antes = self._ficheiro().read_bytes()
        base = {"nome": "X", **_config_valida()}
        casos = []

        def add(nome, fn):
            d = copy.deepcopy(base)
            fn(d)
            casos.append((nome, d))

        add("sem-campos", lambda d: d.pop("impressora"))
        add("sem-perfil", lambda d: d.pop("perfil_id"))
        add("sem-filamento", lambda d: d.pop("filamento"))
        add("impressora-int", lambda d: d.__setitem__("impressora", 1))
        add("impressora-vazia", lambda d: d.__setitem__("impressora", "   "))
        add("marca-invalida", lambda d: d.__setitem__("marca_id", "Anycubic;drop"))
        add("bico", lambda d: d.__setitem__("bico_mm", "0.3"))
        add("objetivo-vazio", lambda d: d.__setitem__("objetivo", "  "))
        add("objetivo-longo", lambda d: d.__setitem__("objetivo", "x" * 61))
        add("objetivo-tipo", lambda d: d.__setitem__("objetivo", 5))
        add("tipo-peca", lambda d: d.__setitem__("tipo_peca", "alien"))
        add("nota-longa", lambda d: d.__setitem__("nota_utilizador", "x" * 301))
        add("filamento-tipo", lambda d: d.__setitem__("filamento", {"a": 1}))
        add("filamento-5", lambda d: d["filamento"].append({"indice": 5, "nome": "", "marca": "", "cor": "", "material": ""}))
        add("filamento-material", lambda d: d["filamento"][0].__setitem__("material", "PLA++"))
        add("filamento-cor", lambda d: d["filamento"][0].__setitem__("cor", "vermelho"))
        add("filamento-indice", lambda d: d["filamento"][0].__setitem__("indice", 2))
        add("filamento-extra", lambda d: d["filamento"][0].__setitem__("x", 1))
        add("filamento-nome", lambda d: d["filamento"][0].__setitem__("nome", 5))
        add("reorganizacao-tipo", lambda d: d.__setitem__("reorganizacao", True))
        add("reorganizacao-campo", lambda d: d.__setitem__("reorganizacao", {"outro": True}))
        add("reorganizacao-valor", lambda d: d.__setitem__("reorganizacao", {"reorganizar": "sim"}))
        add("reparacao-tipo", lambda d: d.__setitem__("reparacao", []))
        add("reparacao-campo", lambda d: d.__setitem__("reparacao", {"reparar": True, "outro": []}))
        add("reparacao-valor", lambda d: d.__setitem__("reparacao", {"reparar": 1, "pecas": []}))
        add("reparacao-pecas-tipo", lambda d: d.__setitem__("reparacao", {"reparar": True, "pecas": "a"}))
        add("reparacao-peca-vazia", lambda d: d.__setitem__("reparacao", {"reparar": True, "pecas": [" "]}))
        add("reparacao-peca-duplicada", lambda d: d.__setitem__("reparacao", {"reparar": True, "pecas": ["a", "a"]}))
        add("abrir-tipo", lambda d: d.__setitem__("abrir_no_slicer", "sim"))
        add("campo-desconhecido", lambda d: d.__setitem__("extra", 1))
        add("id-na-criacao", lambda d: d.__setitem__("id", "forjado"))
        add("criado-em-na-criacao", lambda d: d.__setitem__("criado_em", "2020-01-01"))

        for nome, dados in casos:
            with self.subTest(caso=nome):
                with self.assertRaises(ErroPreparacao):
                    predefinicoes.guardar(dados)
                self.assertEqual(self._ficheiro().read_bytes(), antes, f"{nome} alterou o ficheiro")
        # não-objeto e lista
        for dados in ([], "x", 1, None):
            with self.subTest(dados=dados), self.assertRaises(ErroPreparacao):
                predefinicoes.guardar(dados)
        self.assertEqual(self._ficheiro().read_bytes(), antes)

    def test_ficheiro_corrompido_falha_fechado_e_nao_e_substituido(self):
        casos = (
            "{nao e json", "[]", '{"schema": 1, "revisao": 0, "predefinicoes": "x"}',
            '{"schema": 2, "revisao": 0, "predefinicoes": []}',
            '{"schema": 1, "revisao": -1, "predefinicoes": []}',
            '{"schema": 1, "revisao": 0, "predefinicoes": [{"nome": "x"}]}',
            json.dumps({"schema": 1, "revisao": 0,
                        "predefinicoes": [{"nome": "x", "id": "a", **_config_valida()}] * 9}),
        )
        for i, texto in enumerate(casos):
            with self.subTest(caso=i):
                self._ficheiro().write_text(texto, encoding="utf-8")
                antes = self._ficheiro().read_bytes()
                with self.assertRaises(ErroPreparacao) as cm:
                    predefinicoes.estado()
                self.assertEqual(cm.exception.codigo, "predefinicoes-corrompidas")
                with self.assertRaises(ErroPreparacao):
                    self._guardar(nome=f"X{i}")
                self.assertEqual(self._ficheiro().read_bytes(), antes)

    def test_assistente_preferencia_abrir_no_slicer(self):
        self.assertTrue(servico.assistente_publico()["assistente"]["abrir_no_slicer"])
        servico.guardar_assistente({"abrir_no_slicer": False})
        self.assertFalse(servico.assistente_publico()["assistente"]["abrir_no_slicer"])
        antes = (self.dados / "assistente.json").read_bytes()
        with self.assertRaises(ErroPreparacao) as cm:
            servico.guardar_assistente({"abrir_no_slicer": "sim"})
        self.assertEqual(cm.exception.codigo, "abrir-no-slicer-invalido")
        self.assertEqual((self.dados / "assistente.json").read_bytes(), antes)
        # formato antigo (sem a chave) mantém a abertura automática
        obj = json.loads((self.dados / "assistente.json").read_text(encoding="utf-8"))
        obj.pop("abrir_no_slicer", None)
        (self.dados / "assistente.json").write_text(json.dumps(obj), encoding="utf-8")
        self.assertTrue(servico.assistente_publico()["assistente"]["abrir_no_slicer"])


class AplicarPredefinicao(_Base):
    def _outra_impressora(self):
        from motor.impressoras import listar_disponiveis
        for x in listar_disponiveis():
            if x.get("id") != IMPRESSORA and x.get("marca_id") == "anycubic" and "0.4" in (x.get("bicos") or []):
                return x["id"]
        return None

    def test_aplicar_atualiza_assistente_slots_e_devolve_preferencias(self):
        outra = self._outra_impressora()
        self.assertTrue(outra)
        r = self._guardar(impressora=outra, perfil=outra, bico="0.4", nome="Outra máquina")
        pid = r["predefinicao"]["id"]
        (self.dados / "planos").mkdir()
        (self.dados / "planos" / "plano-1.json").write_text('{"plano_id":"plano-1"}', encoding="utf-8")
        antes_plano = (self.dados / "planos" / "plano-1.json").read_bytes()
        res = predefinicoes.aplicar(pid)
        self.assertTrue(res["aplicado"]["impressora"])
        self.assertTrue(res["aplicado"]["perfil"])
        self.assertTrue(res["aplicado"]["bico"])
        self.assertTrue(res["aplicado"]["marca"])
        self.assertTrue(res["aplicado"]["filamento"])
        self.assertTrue(res["aplicado"]["abrir_no_slicer"])
        self.assertEqual(res["ignorados"], [])
        ass = res["assistente"]["assistente"]
        self.assertEqual(ass["impressora_id"], outra)
        self.assertEqual(ass["bico_mm"], "0.4")
        self.assertEqual(ass["abrir_no_slicer"], False)
        self.assertEqual(res["slots"][0]["nome"], "vermelho")
        self.assertEqual(res["slots"][0]["cor"], "#c83232")
        self.assertEqual(res["slots"][1]["material"], "PETG")
        self.assertEqual(res["preferencias"]["objetivo"], "funcional")
        self.assertEqual(res["preferencias"]["tipo_peca"], "funcional")
        self.assertEqual(res["preferencias"]["nota_utilizador"], "teste da fase 3")
        self.assertEqual(res["preferencias"]["reorganizacao"], {"reorganizar": True})
        self.assertEqual(res["preferencias"]["reparacao"], {"reparar": True, "pecas": ["peca-a"]})
        self.assertEqual(res["preferencias"]["otimizador"],
                         {"suportes": True, "enchimento": False, "multicor": False})
        self.assertEqual(res["preferencias"]["abrir_no_slicer"], False)
        # o plano existente, o 3MF e o resto dos dados não são tocados
        self.assertEqual((self.dados / "planos" / "plano-1.json").read_bytes(), antes_plano)
        self.assertFalse((self.dados / "backups").exists())
        self.assertTrue((self.dados / "segredos").exists() is False)

        # assistente.json guarda a preferência de abertura no disco
        ass_disco = json.loads((self.dados / "assistente.json").read_text(encoding="utf-8"))
        self.assertIs(ass_disco["abrir_no_slicer"], False)
        # slots.json guarda o filamento no disco
        slots_disco = json.loads((self.dados / "slots.json").read_text(encoding="utf-8"))
        self.assertEqual(slots_disco[0]["nome"], "vermelho")
        self.assertEqual(slots_disco[1]["material"], "PETG")

    def test_aplicar_impressora_ausente_falha_fechado_sem_inventar(self):
        r = self._guardar(nome="Máquina fantasma", impressora="Impressora Fantasma",
                          perfil="Impressora Fantasma")
        pid = r["predefinicao"]["id"]
        antes = servico.assistente_publico()["assistente"]
        res = predefinicoes.aplicar(pid)
        self.assertFalse(res["aplicado"]["impressora"])
        self.assertFalse(res["aplicado"]["perfil"])
        self.assertFalse(res["aplicado"]["bico"])
        self.assertFalse(res["aplicado"]["marca"])
        # o filamento e a preferência de abertura continuam a ser aplicados
        self.assertTrue(res["aplicado"]["filamento"])
        self.assertTrue(res["aplicado"]["abrir_no_slicer"])
        campos = {x["campo"] for x in res["ignorados"]}
        self.assertIn("impressora", campos)
        self.assertIn("perfil", campos)
        self.assertIn("bico", campos)
        depois = servico.assistente_publico()["assistente"]
        self.assertEqual(depois["impressora_id"], antes["impressora_id"])
        self.assertEqual(depois["bico_mm"], antes["bico_mm"])
        self.assertEqual(depois["abrir_no_slicer"], False)
        # nada de valores inventados: a máquina não aparece em lado nenhum
        texto = (self.dados / "assistente.json").read_text(encoding="utf-8")
        self.assertNotIn("Impressora Fantasma", texto)

    def test_aplicar_perfil_ausente_nao_troca_a_maquina(self):
        r = self._guardar(nome="Perfil fantasma", perfil="Perfil Inexistente")
        pid = r["predefinicao"]["id"]
        antes = servico.assistente_publico()["assistente"]
        res = predefinicoes.aplicar(pid)
        self.assertFalse(res["aplicado"]["impressora"])
        self.assertFalse(res["aplicado"]["perfil"])
        self.assertFalse(res["aplicado"]["bico"])
        self.assertIn("perfil", {x["campo"] for x in res["ignorados"]})
        self.assertEqual(servico.assistente_publico()["assistente"]["impressora_id"], antes["impressora_id"])
        self.assertTrue(res["aplicado"]["filamento"])

    def test_aplicar_bico_indisponivel_nao_troca_impressora(self):
        from motor.impressoras import listar_disponiveis
        alvo = next((x for x in listar_disponiveis()
                     if x.get("marca_id") == "anycubic" and "0.6" not in (x.get("bicos") or [])
                     and "0.4" in (x.get("bicos") or [])), None)
        self.assertTrue(alvo)
        r = self._guardar(nome="Bico ausente", impressora=alvo["id"], perfil=alvo["id"], bico="0.6")
        res = predefinicoes.aplicar(r["predefinicao"]["id"])
        self.assertFalse(res["aplicado"]["impressora"])
        self.assertFalse(res["aplicado"]["bico"])
        self.assertIn("bico", {x["campo"] for x in res["ignorados"]})
        self.assertEqual(servico.assistente_publico()["assistente"]["impressora_id"], IMPRESSORA)

    def test_aplicar_marca_errada_nao_troca_a_maquina(self):
        r = self._guardar(nome="Marca errada", marca_id="bambu")
        pid = r["predefinicao"]["id"]
        res = predefinicoes.aplicar(pid)
        self.assertFalse(res["aplicado"]["impressora"])
        self.assertIn("impressora", {x["campo"] for x in res["ignorados"]})

    def test_aplicar_inexistente(self):
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.aplicar("nao-existe")
        self.assertEqual(cm.exception.codigo, "predefinicao-nao-encontrada")
        with self.assertRaises(ErroPreparacao) as cm:
            predefinicoes.aplicar(None)
        self.assertEqual(cm.exception.codigo, "predefinicao-id-invalido")

    def test_aplicar_nao_cria_nem_altera_ficheiros_de_planos_ou_originais(self):
        r = self._guardar()
        (self.dados / "planos").mkdir(exist_ok=True)
        (self.dados / "planos" / "p.json").write_text("{}", encoding="utf-8")
        (self.dados / "trabalhos").mkdir(exist_ok=True)
        (self.dados / "trabalhos" / "original.3mf").write_bytes(b"3MF-ORIGINAL-INTACTO")
        predefinicoes.aplicar(r["predefinicao"]["id"])
        self.assertEqual((self.dados / "trabalhos" / "original.3mf").read_bytes(), b"3MF-ORIGINAL-INTACTO")
        self.assertEqual((self.dados / "planos" / "p.json").read_text(encoding="utf-8"), "{}")


class ExportarImportarPredefinicoes(_Base):
    def _semear_extras(self):
        (self.dados / "segredos").mkdir(exist_ok=True)
        (self.dados / "segredos" / "ia_chave.dpapi").write_bytes(b"SEGREDO-NAO-EXPORTAR")
        ass = json.loads((self.dados / "assistente.json").read_text(encoding="utf-8"))
        ass["ia_config"] = {"fornecedor": "nao-importar", "api_key": "SEGREDO-NAO-EXPORTAR"}
        (self.dados / "assistente.json").write_text(json.dumps(ass, ensure_ascii=False), encoding="utf-8")
        (self.dados / "logs").mkdir(exist_ok=True)
        (self.dados / "logs" / "app.log").write_text("TOKEN-SECRETO", encoding="utf-8")

    def _exportar(self, **kw):
        return definicoes.exportar_definicoes(destino=self.dir, **kw)

    def test_export_contem_predefinicoes_sem_segredos_nem_historico(self):
        self._semear_extras()
        pr = self._guardar(nome="Rápida")["predefinicao"]
        r = self._exportar()
        self.assertTrue(r["ok"], r.get("mensagem"))
        texto = Path(r["ficheiro"]).read_text(encoding="utf-8")
        doc = json.loads(texto)
        defs = doc["definicoes"]
        # contrato v0.9.1 das chaves de «definicoes» preservado
        self.assertEqual(set(defs), {"slots", "assistente", "calibracoes", "presets_trabalho", "regras"})
        self.assertIn("predefinicoes_rapidas", doc)
        self.assertEqual(doc["predefinicoes_rapidas"]["schema"], 1)
        lista = doc["predefinicoes_rapidas"]["predefinicoes"]
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0]["id"], pr["id"])
        self.assertEqual(lista[0]["nome"], "Rápida")
        self.assertEqual(lista[0]["otimizador"], {"suportes": True, "enchimento": False, "multicor": False})
        self.assertEqual(r["contagem"]["predefinicoes"], 1)
        for proibido in ("SEGREDO-NAO-EXPORTAR", "TOKEN-SECRETO", "ia_config", "segredos", "planos", "logs", "tokens"):
            self.assertNotIn(proibido, texto)
        self.assertNotIn("nao-importar", texto)

    def test_export_import_preferencia_abrir_no_slicer_do_assistente(self):
        servico.guardar_assistente({"abrir_no_slicer": False})
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        self.assertIs(doc["definicoes"]["assistente"]["abrir_no_slicer"], False)
        doc["definicoes"]["assistente"]["abrir_no_slicer"] = True
        res = definicoes.importar_definicoes(doc)
        self.assertTrue(res["ok"], res.get("mensagem"))
        self.assertIs(servico.assistente_publico()["assistente"]["abrir_no_slicer"], True)
        # tipo errado no campo da preferência é recusado antes de qualquer escrita
        doc["definicoes"]["assistente"]["abrir_no_slicer"] = "sim"
        antes = (self.dados / "assistente.json").read_bytes()
        with self.assertRaises(ErroPreparacao) as cm:
            definicoes.importar_definicoes(doc)
        self.assertEqual(cm.exception.codigo, "definicoes-invalidas")
        self.assertEqual((self.dados / "assistente.json").read_bytes(), antes)

    def test_import_v092_aplica_predefinicoes_e_incrementa_revisao(self):
        self._guardar(nome="Original")
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        doc["predefinicoes_rapidas"]["predefinicoes"][0]["nome"] = "Importada"
        doc["definicoes"]["slots"][0]["nome"] = "slot-importado"
        res = definicoes.importar_definicoes(json.dumps(doc, ensure_ascii=False))
        self.assertTrue(res["ok"], res.get("mensagem"))
        self.assertIn("predefinicoes_rapidas.json", res["aplicados"])
        self.assertEqual(res["contagem"]["predefinicoes"], 1)
        estado = predefinicoes.estado()
        self.assertEqual(estado["total"], 1)
        self.assertEqual(estado["predefinicoes"][0]["nome"], "Importada")
        self.assertEqual(estado["revisao"], 2)
        self.assertEqual(json.loads((self.dados / "slots.json").read_text(encoding="utf-8"))[0]["nome"], "slot-importado")
        # backup automático inclui o ficheiro anterior das predefinições
        bdir = Path(res["backup"])
        self.assertTrue((bdir / "predefinicoes_rapidas.json").is_file())
        self.assertEqual(json.loads((bdir / "predefinicoes_rapidas.json").read_text(encoding="utf-8"))["predefinicoes"][0]["nome"], "Original")

    def test_import_v091_sem_chave_preserva_as_atuais(self):
        self._guardar(nome="Atual")
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        doc.pop("predefinicoes_rapidas")
        antes = predefinicoes.estado()
        res = definicoes.importar_definicoes(json.dumps(doc, ensure_ascii=False))
        self.assertTrue(res["ok"], res.get("mensagem"))
        self.assertNotIn("predefinicoes_rapidas.json", res["aplicados"])
        self.assertIsNone(res["contagem"]["predefinicoes"])
        depois = predefinicoes.estado()
        self.assertEqual(depois["predefinicoes"], antes["predefinicoes"])
        self.assertEqual(depois["revisao"], antes["revisao"])

    def test_import_v091_bytes_e_string_sem_chave(self):
        self._guardar(nome="Atual")
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        doc.pop("predefinicoes_rapidas")
        res = definicoes.importar_definicoes(json.dumps(doc).encode("utf-8"))
        self.assertTrue(res["ok"])
        self.assertEqual(predefinicoes.estado()["total"], 1)

    def test_import_com_lista_vazia_valida_limpa_as_predefinicoes(self):
        self._guardar(nome="Existe")
        r = self._exportar()
        doc = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        doc["predefinicoes_rapidas"]["predefinicoes"] = []
        res = definicoes.importar_definicoes(doc)
        self.assertTrue(res["ok"], res.get("mensagem"))
        self.assertEqual(predefinicoes.estado()["total"], 0)
        self.assertEqual(res["contagem"]["predefinicoes"], 0)

    def test_import_invalido_falha_fechado_sem_alterar_predefinicoes(self):
        self._guardar(nome="Original")
        r = self._exportar()
        base = json.loads(Path(r["ficheiro"]).read_text(encoding="utf-8"))
        antes = self._ficheiro().read_bytes()
        valores_antes = {n: (self.dados / n).read_bytes() for n in ("slots.json", "assistente.json", "calibracoes.json")
                         if (self.dados / n).is_file()}

        def add(lista, fn):
            d = copy.deepcopy(base)
            fn(d)
            lista.append(d)

        casos = []
        add(casos, lambda d: d["predefinicoes_rapidas"].__setitem__("predefinicoes",
            d["predefinicoes_rapidas"]["predefinicoes"] * 9))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"].append(
            {**d["predefinicoes_rapidas"]["predefinicoes"][0], "id": "outra"}))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"].append(
            {**d["predefinicoes_rapidas"]["predefinicoes"][0], "nome": "Outro", "id": d["predefinicoes_rapidas"]["predefinicoes"][0]["id"]}))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0]["otimizador"].__setitem__("madeira", True))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0]["otimizador"].__setitem__("suportes", "sim"))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0].__setitem__("token", "abc"))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0]["filamento"][0].__setitem__("material", "PLA++"))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0].__setitem__("bico_mm", "0.3"))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0].__setitem__("nome", "  "))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0].__setitem__("abrir_no_slicer", "sim"))
        add(casos, lambda d: d["predefinicoes_rapidas"]["predefinicoes"][0].__setitem__("desconhecido", 1))
        add(casos, lambda d: d["predefinicoes_rapidas"].__setitem__("predefinicoes", "x"))
        add(casos, lambda d: d["predefinicoes_rapidas"].__setitem__("schema", 2))
        add(casos, lambda d: d["predefinicoes_rapidas"].__setitem__("revisao", True))
        add(casos, lambda d: d["predefinicoes_rapidas"].__setitem__("extra", 1))
        add(casos, lambda d: d["predefinicoes_rapidas"].pop("predefinicoes"))

        for i, doc in enumerate(casos):
            with self.subTest(caso=i):
                with self.assertRaises(ErroPreparacao):
                    definicoes.importar_definicoes(json.dumps(doc, ensure_ascii=False))
                self.assertEqual(self._ficheiro().read_bytes(), antes, f"caso {i} alterou predefinições")
                for n, b in valores_antes.items():
                    self.assertEqual((self.dados / n).read_bytes(), b, f"caso {i} alterou {n}")
        self.assertFalse((self.dados / "backups").exists(), "uma importação inválida não pode criar backup")

    def test_import_invalido_nao_aceita_secao_sem_marcador_ou_schema(self):
        self._guardar(nome="Original")
        antes = self._ficheiro().read_bytes()
        base = json.loads(self._exportar()["ficheiro"] and Path(self._exportar()["ficheiro"]).read_text(encoding="utf-8"))
        d1 = copy.deepcopy(base); d1["marcador"] = "outro"
        d2 = copy.deepcopy(base); d2["schema"] = 2
        for d in (d1, d2):
            with self.assertRaises(ErroPreparacao):
                definicoes.importar_definicoes(d)
        self.assertEqual(self._ficheiro().read_bytes(), antes)


class HTTPPredefinicoes(_Base):
    @classmethod
    def setUpClass(cls):
        cls.tmp_srv = tempfile.TemporaryDirectory(prefix="p3mf-092f3-http-")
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
        for k in ("PREPARAR3MF_CALIBRACOES", "DSH_3MF_CALIBRACOES"):
            os.environ.pop(k, None)
        caminhos._RESOLVIDO.clear()
        copiar_dados_base(Path(cls.tmp_srv.name))
        (Path(cls.tmp_srv.name) / "assistente.json").write_text(json.dumps({
            "concluido": True, "impressora": "Anycubic Kobra S1 Max Combo + ACE 2 Pro",
            "impressora_id": IMPRESSORA, "marca": "Anycubic", "marca_id": "anycubic", "bico_mm": "0.4",
        }), encoding="utf-8")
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

    def _criar(self, nome, **mudancas):
        cfg = _config_valida(**mudancas)
        return self._req("POST", "/api/predefinicoes", self.post, {"nome": nome, **cfg})

    def test_rotas_exigem_sessao_e_csrf(self):
        for metodo, rota, corpo in (
            ("GET", "/api/predefinicoes", None),
            ("POST", "/api/predefinicoes", {}),
            ("POST", "/api/predefinicoes/atualizar", {}),
            ("POST", "/api/predefinicoes/remover", {}),
            ("POST", "/api/predefinicoes/aplicar", {}),
        ):
            st, _, _ = self._req(metodo, rota, {}, corpo)
            self.assertEqual(st, 401, (metodo, rota))
        for rota in ("/api/predefinicoes", "/api/predefinicoes/atualizar",
                     "/api/predefinicoes/remover", "/api/predefinicoes/aplicar"):
            st, _, _ = self._req("POST", rota, {"Cookie": self.cookie}, {})
            self.assertEqual(st, 403, rota)
            st, _, _ = self._req("POST", rota,
                                 {"Cookie": self.cookie, "X-Preparar3mf": "1", "Origin": "http://evil.example"}, {})
            self.assertEqual(st, 403, rota)
        st, obj, _ = self._req("GET", "/api/predefinicoes", {"Cookie": self.cookie})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])

    def test_crud_pela_api(self):
        st, obj, _ = self._criar("HTTP Rápida")
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["total"], 1)
        pid = obj["predefinicao"]["id"]
        self.assertEqual(obj["predefinicao"]["impressora"], IMPRESSORA)
        st, obj, _ = self._req("GET", "/api/predefinicoes", {"Cookie": self.cookie})
        self.assertEqual(st, 200)
        self.assertTrue(any(p["id"] == pid for p in obj["predefinicoes"]))
        self.assertEqual(obj["maximo"], 8)
        st, obj, _ = self._req("POST", "/api/predefinicoes/atualizar", self.post,
                               {"id": pid, "nome": "HTTP Renomeada"})
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["predefinicao"]["nome"], "HTTP Renomeada")
        st, obj, _ = self._req("POST", "/api/predefinicoes/atualizar", self.post,
                               {"id": pid, "nome": "HTTP Atualizada", **_config_valida(bico="0.6")})
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["predefinicao"]["bico_mm"], "0.6")
        st, obj, _ = self._req("POST", "/api/predefinicoes/remover", self.post, {"id": pid})
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["total"], 0)
        st, obj, _ = self._req("GET", "/api/predefinicoes", {"Cookie": self.cookie})
        self.assertEqual(st, 200)
        self.assertEqual(obj["total"], 0)

    def test_erros_400_404_409(self):
        st, obj, _ = self._criar("Válida")
        self.assertEqual(st, 200, obj)
        pid = obj["predefinicao"]["id"]
        # 400: payload malformado / nome vazio / pacote desconhecido
        casos = (
            {"nome": "", **_config_valida()},
            {"nome": "X"},
            {"nome": "Y", **_config_valida(), "otimizador": {"madeira": True}},
            {"nome": "Z", **_config_valida(bico="0.3")},
            {"nome": "W", **_config_valida(), "token": "abc"},
        )
        for corpo in casos:
            st, obj, _ = self._req("POST", "/api/predefinicoes", self.post, corpo)
            self.assertEqual(st, 400, (corpo, obj))
            self.assertFalse(obj["ok"])
            self.assertTrue(obj["erro"]["codigo"])
        # 409: nome duplicado
        st, obj, _ = self._criar("válida")
        self.assertEqual(st, 409, obj)
        self.assertEqual(obj["erro"]["codigo"], "predefinicao-nome-duplicado")
        # 404: atualizar/remover/aplicar inexistente
        for rota in ("/api/predefinicoes/atualizar", "/api/predefinicoes/remover",
                     "/api/predefinicoes/aplicar"):
            st, obj, _ = self._req("POST", rota, self.post, {"id": "nao-existe", "nome": "X"})
            self.assertEqual(st, 404, (rota, obj))
            self.assertEqual(obj["erro"]["codigo"], "predefinicao-nao-encontrada")
        # 409: nona predefinição
        for i in range(7):
            st, obj, _ = self._criar(f"HTTP {i}")
            self.assertEqual(st, 200, obj)
        st, obj, _ = self._criar("HTTP nona")
        self.assertEqual(st, 409, obj)
        self.assertEqual(obj["erro"]["codigo"], "predefinicao-limite")
        st, obj, _ = self._req("GET", "/api/predefinicoes", {"Cookie": self.cookie})
        self.assertEqual(obj["total"], 8)
        self._req("POST", "/api/predefinicoes/remover", self.post, {"id": pid})

    def test_corpo_json_invalido_e_nao_objeto(self):
        st, obj, _ = self._req("POST", "/api/predefinicoes", self.post, b"{nao e json")
        self.assertEqual(st, 400, obj)
        st, obj, _ = self._req("POST", "/api/predefinicoes", self.post, "[]")
        self.assertEqual(st, 400, obj)

    def test_aplicar_pela_api(self):
        st, obj, _ = self._criar("Aplicar HTTP", abrir_no_slicer=False)
        self.assertEqual(st, 200, obj)
        pid = obj["predefinicao"]["id"]
        st, obj, _ = self._req("POST", "/api/predefinicoes/aplicar", self.post, {"id": pid})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])
        self.assertTrue(obj["aplicado"]["filamento"])
        self.assertTrue(obj["aplicado"]["abrir_no_slicer"])
        self.assertEqual(obj["assistente"]["assistente"]["abrir_no_slicer"], False)
        self.assertEqual(obj["slots"][0]["nome"], "vermelho")
        self.assertEqual(obj["preferencias"]["reorganizacao"], {"reorganizar": True})
        self.assertEqual(obj["preferencias"]["otimizador"]["suportes"], True)
        self.assertIn("ignorados", obj)

    def test_aplicar_com_impressora_ausente_pela_api(self):
        st, obj, _ = self._criar("Fantasma HTTP", impressora="Impressora Fantasma",
                                  perfil="Impressora Fantasma")
        self.assertEqual(st, 200, obj)
        pid = obj["predefinicao"]["id"]
        st, obj, _ = self._req("POST", "/api/predefinicoes/aplicar", self.post, {"id": pid})
        self.assertEqual(st, 200, obj)
        self.assertTrue(obj["ok"])
        self.assertFalse(obj["aplicado"]["impressora"])
        campos = {x["campo"] for x in obj["ignorados"]}
        self.assertIn("impressora", campos)
        self.assertEqual(obj["assistente"]["assistente"]["impressora_id"], IMPRESSORA)
        self._req("POST", "/api/predefinicoes/remover", self.post, {"id": pid})


class UIEParidade(unittest.TestCase):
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

    def _bloco(self, assinatura: str) -> str:
        inicio = self.app.index(assinatura)
        resto = self.app[inicio + len(assinatura):]
        m = re.search(r"\n(?:async )?function |\nconst |\nlet ", resto)
        return self.app[inicio:inicio + len(assinatura) + (m.start() if m else len(resto))]

    def test_html_tem_o_bloco_na_tela_principal(self):
        self.assertIn('id="predefinicoes-rapidas"', self.html)
        self.assertIn('id="tela-inicio"', self.html)
        self.assertLess(self.html.index('id="predefinicoes-rapidas"'), self.html.index('id="tela-revisao"'))
        self.assertLess(self.html.index('src="/idiomas.js"'), self.html.index('src="/app.js"'))

    def test_funcoes_e_rotas_da_interface(self):
        for nome in ("renderPredefinicoesRapidas", "guardarPredefinicaoAtual", "aplicarPredefinicaoRapida",
                     "eliminarPredefinicaoRapida", "abrirDialogoPredefinicao", "carregarPredefinicoes",
                     "aplicarPredefinicoesCarregadas", "predefinicaoConfigAtual",
                     "aplicarPreferenciasAoPlano", "mensagensIgnoradosPredefinicao", "abrirNoSlicerAtivo"):
            self.assertIn(f"function {nome}(", self.app, nome)
        for rota in ("/api/predefinicoes", "/api/predefinicoes/atualizar",
                     "/api/predefinicoes/remover", "/api/predefinicoes/aplicar"):
            self.assertIn(rota, self.app, rota)
        self.assertIn("renderPredefinicoesRapidas()", self._bloco("function renderInicio("))
        inicial = self._bloco("async function carregarInicial(")
        self.assertIn("/api/predefinicoes", inicial)
        self.assertIn("predefinicoes._erro", inicial)

    def test_bloco_novo_sem_html_dinamico(self):
        for assinatura in ("function renderPredefinicoesRapidas(", "function abrirDialogoPredefinicao(",
                           "async function aplicarPredefinicaoRapida(", "async function guardarPredefinicaoAtual(",
                           "async function eliminarPredefinicaoRapida(", "function aplicarPreferenciasAoPlano(",
                           "function mensagensIgnoradosPredefinicao(", "function predefinicaoConfigAtual("):
            bloco = self._bloco(assinatura)
            for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
                self.assertNotIn(proibido, bloco, f"{assinatura} usa {proibido}")

    def test_aplicar_um_clique_e_opcoes_do_otimizador(self):
        bloco = self._bloco("async function aplicarPredefinicaoRapida(")
        for trecho in ("/api/predefinicoes/aplicar", "estado.assistente = r.assistente",
                       "estado.slots = normalizarSlotsLocais(r.slots)", "estado.objetivo =",
                       "estado.tipoPeca =", "estado.notaUtilizador =", "estado.preferencias =",
                       "aplicarPreferenciasAoPlano(estado.plano, estado.preferencias)",
                       "mensagensIgnoradosPredefinicao(ignorados)", "estado.predefinicoesAvisos = avisos",
                       "renderRevisao()", "renderObjetivosInicio()", "renderLateralInicio()"):
            self.assertIn(trecho, bloco, trecho)
        prefs = self._bloco("function aplicarPreferenciasAoPlano(")
        for trecho in ("malhas_ui_reorganizar", "malhas_ui_reparar", "malhas_ui_pecas",
                       "otimizador_ui", "p && p.disponivel", "querRep && !rep.disponivel",
                       "reorgDisp", "elegiveis", "arestas_nao_manifold", "campo: 'otimizador'"):
            self.assertIn(trecho, prefs, trecho)
        prefsAtuais = self._bloco("function predefinicaoPreferenciasAtuais(")
        for trecho in ("malhas_avancado_aplicadas", "otimizador_aplicado", "aplicadas.reorganizar",
                       "aplicadas.operacoes.reparar", "aplicadas.operacoes.reparar_pecas"):
            self.assertIn(trecho, prefsAtuais, trecho)
        cfg = self._bloco("function predefinicaoConfigAtual(")
        for campo in ("impressora,", "perfil_id: perfil,", "marca_id: marca,", "bico_mm: bico,",
                      "filamento: clonarSlots(estado.slots)", "reorganizacao:", "reparacao:",
                      "abrir_no_slicer:", "otimizador:"):
            self.assertIn(campo, cfg, campo)
        guardar = self._bloco("async function guardarPredefinicaoAtual(")
        for trecho in ("nome", "predefinicaoConfigAtual()", "estado.predefinicoesMaximo",
                       "O limite de 8 predefinições foi atingido"):
            self.assertIn(trecho, guardar, trecho)

    def test_limite_contagem_e_bloqueio_na_ui(self):
        bloco = self._bloco("function renderPredefinicoesRapidas(")
        for trecho in ("predefinicoesMaximo", "badge(`${lista.length}/${maximo}`", "const cheio = lista.length >= maximo",
                       "disabled: cheio ||", "O limite de 8 predefinições foi atingido",
                       "Guardar configuração atual", "Aplicar", "Renomear", "Eliminar"):
            self.assertIn(trecho, bloco, trecho)
        eliminar = self._bloco("async function eliminarPredefinicaoRapida(")
        self.assertIn("await pedirConfirmacao(", eliminar)
        self.assertIn("perigo: true", eliminar)
        self.assertLess(eliminar.index("await pedirConfirmacao("), eliminar.index("api('POST', '/api/predefinicoes/remover'"))
        for fn in ("async function aplicarPredefinicaoRapida(", "async function guardarPredefinicaoAtual(",
                   "async function eliminarPredefinicaoRapida("):
            self.assertIn("estado.fluxoAtivo || estado.aPreparar", self._bloco(fn), fn)
        self.assertIn("btnTentar.addEventListener('click'", bloco)
        self.assertIn("estado.predefinicoesCarregando = false", self._bloco("function renderPredefinicoesRapidas("))

    def test_preferencia_de_abertura_automatica(self):
        bloco = self._bloco("async function executarValidacaoEAbertura(")
        for trecho in ("opcoes = {}", "const abrirAutomatico = opcoes.abrirAutomatico !== false",
                       "if (!abrirAutomatico)", "marcarProgresso('abrir', 'pendente')",
                       "tipo: 'validado'", "api('POST', '/api/abrir'"):
            self.assertIn(trecho, bloco, trecho)
        self.assertLess(bloco.index("if (!abrirAutomatico)"), bloco.index("api('POST', '/api/abrir'"))
        tratar = self._bloco("function tratarResultadoFluxo(")
        self.assertIn("resultado.tipo === 'validado'", tratar)
        confirmar = self._bloco("async function confirmarEAbrir(")
        self.assertIn("abrirAutomatico: abrirNoSlicerAtivo()", confirmar)
        validar = self._bloco("async function validarResultado(")
        self.assertIn("abrirAutomatico: abrirNoSlicerAtivo()", validar)
        self.assertIn("abrir_no_slicer", self._bloco("async function guardarPreferenciaAbrirNoSlicer("))

    def test_preferencias_semeadas_em_novo_plano(self):
        bloco = self._bloco("async function reverResumo(")
        self.assertIn("if (estado.preferencias)", bloco)
        self.assertIn("aplicarPreferenciasAoPlano(estado.plano, estado.preferencias)", bloco)

    def test_css_so_com_variaveis_do_tema(self):
        for classe in (".predefinicoes-rapidas", ".predefinicoes-titulo", ".predefinicoes-lista",
                       ".predefinicao-item", ".predefinicao-resumo", ".predefinicao-marcas",
                       ".predefinicao-marca", ".predefinicao-acoes", ".predefinicoes-feedback",
                       ".predefinicoes-avisos", ".predefinicoes-erro", ".predefinicao-abrir",
                       ".predefinicao-estado-atual", ".predefinicao-estado-titulo",
                       ".predefinicao-guardar-linha", ".predefinicoes-limite"):
            self.assertIn(classe + " {", self.css, classe)
        inicio = self.css.index(".predefinicoes-rapidas {")
        bloco = self.css[inicio:self.css.index("/* Acessibilidade", inicio)]
        for var in ("var(--linha", "var(--superficie", "var(--tinta", "var(--aviso",
                    "var(--ok", "var(--erro", "var(--info"):
            self.assertIn(var, bloco, var)
        for proibido in ("#ffffff", "#000000", "#fff", "#000", "rgb("):
            self.assertNotIn(proibido, bloco.lower(), proibido)

    def test_paridade_e_chaves_novas_em_en_fr(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertEqual({r[0] for r in self.regras["en"]}, {r[0] for r in self.regras["fr"]})
        self.assertEqual(len(self.textos["en"]), len(self.textos["fr"]))
        for lang in ("en", "fr"):
            vazias = [k for k, v in self.textos[lang].items() if not str(v).strip()]
            self.assertEqual(vazias, [], f"{lang}: {vazias[:5]}")
        chaves = (
            "Predefinições rápidas", "Aplicar", "Renomear", "Eliminar", "Guardar configuração atual",
            "Nome da nova predefinição", "O limite de 8 predefinições foi atingido. Elimina uma predefinição antes de guardares outra.",
            "Abrir no slicer automaticamente depois de validar", "Sem abertura automática",
            "Abrir no slicer automaticamente", "Reorganizar tabuleiros", "Reparar a malha",
            "Reparação seletiva", "Multicor", "Predefinição aplicada.", "Predefinição guardada.",
            "Predefinição eliminada.", "Renomear ou atualizar predefinição",
            "Atualizar com a configuração atual", "Eliminar esta predefinição?",
            "Não consegui carregar as predefinições. Nada foi alterado.",
            "A máquina da predefinição não está disponível neste estado: impressora, perfil e bico ficaram como estavam.",
            "Não foi possível guardar o filamento: os slots ficaram como estavam.",
            "Reorganização de tabuleiros indisponível para este ficheiro: não foi ativada.",
            "Reparação da malha indisponível para este ficheiro: não foi ativada.",
            "Algumas peças da reparação seletiva não existem ou não são reparáveis neste ficheiro: essas ficaram por selecionar.",
            "Alguns pacotes do otimizador não estão disponíveis para este ficheiro: esses ficaram desligados.",
            "Predefinição aplicada, mas há opções por aplicar:",
            "Ficheiro validado. A abertura automática está desligada; usa «Abrir no slicer» para o abrires.",
            "Validar o ficheiro", "Confirmar e validar", "A aplicar…", "Tentar de novo",
        )
        for chave in chaves:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"])
                self.assertIn(chave, self.textos["fr"])
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)

    def test_sem_recursos_externos_nem_html_dinamico_no_bloco(self):
        inicio = self.app.index("/* ---------- v0.9.2 Fase 3: predefinições rápidas de 1 clique ---------- */")
        fim = self.app.index("function cartaoObjetivo(")
        bloco = self.app[inicio:fim]
        for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML", "//cdn", "cdnjs", "unpkg", "googleapis"):
            self.assertNotIn(proibido, bloco, proibido)


if __name__ == "__main__":
    unittest.main(verbosity=2)
