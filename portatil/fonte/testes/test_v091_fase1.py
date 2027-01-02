"""Testes da v0.9.1 — Fase 1: redesign visual, temas e personalização de cor.

Cobrem:
- versão interna 0.9.1 (sem pacotes finais nesta fase);
- persistência em assistente.json de ``tema`` (claro/escuro) e
  ``cor_destaque`` (verde/azul/laranja), com omissão claro/verde e leitura
  tolerante de valores antigos inválidos;
- validação estrita fail-closed no assistente e na rota HTTP dedicada
  ``/api/aparencia`` (sessão + CSRF; valor inválido não grava nada);
- injeção SSR dos atributos ``data-tema``/``data-cor`` no HTML inicial;
- presença das variáveis CSS dos temas e das 3 cores de destaque, da
  tipografia técnica sem serifa e monoespaçada para medidas;
- controlos no topo (botão de tema e 3 bolinhas de cor) e layout em duas
  colunas com painel lateral de estado (impressora/mesa, slots, histórico);
- ausência de recursos externos (100% offline) e DOM seguro nas funções novas;
- paridade PT/EN/FR das chaves novas.
"""

from __future__ import annotations

import http.client
import json
import os
import re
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

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-091f1-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import VERSAO  # noqa: E402
from motor.erros import ErroPreparacao  # noqa: E402
from servidor import assistente  # noqa: E402

WEB = RAIZ / "recursos" / "web"


class AssistenteAparencia(unittest.TestCase):
    """Persistência e validação no assistente (sem HTTP)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091-ap-")
        self.env = patch.dict(os.environ, {"PREPARAR3MF_DADOS": self.tmp.name})
        self.env.start()
        self.ficheiro = Path(self.tmp.name) / "assistente.json"

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_omissao_claro_e_verde(self):
        cfg = assistente.ler()
        self.assertEqual(cfg["tema"], "claro")
        self.assertEqual(cfg["cor_destaque"], "verde")
        self.assertFalse(self.ficheiro.exists(), "ler não deve criar o ficheiro")

    def test_guardar_persiste_tema_e_cor(self):
        assistente.guardar({"tema": "escuro", "cor_destaque": "azul"})
        self.assertTrue(self.ficheiro.is_file())
        gravado = json.loads(self.ficheiro.read_text(encoding="utf-8"))
        self.assertEqual(gravado["tema"], "escuro")
        self.assertEqual(gravado["cor_destaque"], "azul")
        # nova leitura (sem cache) confirma a persistência
        cfg = assistente.ler()
        self.assertEqual(cfg["tema"], "escuro")
        self.assertEqual(cfg["cor_destaque"], "azul")

    def test_guardar_aparencia_parcial_nao_mexe_no_resto(self):
        assistente.guardar({"tema": "escuro", "cor_destaque": "laranja"})
        antes = json.loads(self.ficheiro.read_text(encoding="utf-8"))
        res = assistente.guardar_aparencia({"cor_destaque": "azul"})
        self.assertTrue(res["ok"])
        self.assertEqual(res["aparencia"], {"tema": "escuro", "cor_destaque": "azul"})
        depois = json.loads(self.ficheiro.read_text(encoding="utf-8"))
        self.assertEqual(depois["tema"], "escuro")
        self.assertEqual(depois["cor_destaque"], "azul")
        self.assertEqual(depois["slicers_exe"], antes["slicers_exe"])
        self.assertEqual(depois["impressora_id"], antes["impressora_id"])

    def test_valor_invalido_falha_fechado_no_assistente(self):
        assistente.guardar({"tema": "claro", "cor_destaque": "verde"})
        antes = self.ficheiro.read_bytes()
        for dados, codigo in (
            ({"tema": "roxo"}, "tema-invalido"),
            ({"tema": "CLARO"}, "tema-invalido"),
            ({"tema": ""}, "tema-invalido"),
            ({"tema": None}, "tema-invalido"),
            ({"tema": 1}, "tema-invalido"),
            ({"cor_destaque": "vermelho"}, "cor-destaque-invalida"),
            ({"cor_destaque": "#ff0000"}, "cor-destaque-invalida"),
            ({"cor_destaque": "<script>"}, "cor-destaque-invalida"),
            ({"cor_destaque": ["azul"]}, "cor-destaque-invalida"),
            ({"tema": "escuro", "cor_destaque": "rosa"}, "cor-destaque-invalida"),
        ):
            with self.subTest(dados=dados):
                with self.assertRaises(ErroPreparacao) as ctx:
                    assistente.guardar(dados)
                self.assertEqual(ctx.exception.codigo, codigo)
        self.assertEqual(self.ficheiro.read_bytes(), antes, "nada pode ter sido gravado")

    def test_guardar_aparencia_valida_estritamente(self):
        for dados, codigo in (
            ({}, "aparencia-vazia"),
            ({"tema": "roxo"}, "tema-invalido"),
            ({"tema": None}, "tema-invalido"),
            ({"cor_destaque": "magenta"}, "cor-destaque-invalida"),
            ({"cor_destaque": "#00ff00"}, "cor-destaque-invalida"),
            ({"cor_destaque": None}, "cor-destaque-invalida"),
            ({"extra": "x"}, "aparencia-vazia"),
        ):
            with self.subTest(dados=dados):
                with self.assertRaises(ErroPreparacao) as ctx:
                    assistente.guardar_aparencia(dados)
                self.assertEqual(ctx.exception.codigo, codigo)
                self.assertFalse(self.ficheiro.exists(), "falha fechada não pode criar assistente.json")
        with self.assertRaises(ErroPreparacao):
            assistente.guardar_aparencia("nao-e-objeto")  # type: ignore[arg-type]

    def test_leitura_tolerante_de_preferencias_invalidas(self):
        self.ficheiro.write_text(json.dumps({
            "concluido": True, "tema": "desconhecido", "cor_destaque": "magenta",
        }), encoding="utf-8")
        cfg = assistente.ler()
        self.assertEqual(cfg["tema"], "claro")
        self.assertEqual(cfg["cor_destaque"], "verde")

    def test_deteccao_inclui_mesa_real_ou_motivo_sem_inventar(self):
        assistente.guardar({"impressora": "Anycubic Kobra S1 Max", "bico_mm": "0.4"})
        det = assistente.detetar()
        mesa = det.get("mesa")
        self.assertIsInstance(mesa, dict)
        if mesa.get("disponivel"):
            self.assertEqual((mesa["x_mm"], mesa["y_mm"], mesa["z_mm"]), (350.0, 350.0, 350.0))
        else:
            self.assertTrue(mesa.get("motivo"), "indisponível tem de explicar o motivo")

    def test_deteccao_nunca_rebenta_se_a_mesa_falhar(self):
        with patch("motor.suportes.volume_impressao", side_effect=RuntimeError("boom")):
            det = assistente.detetar()
        self.assertFalse(det["mesa"]["disponivel"])
        self.assertIn("motivo", det["mesa"])


class HTTPAparencia(unittest.TestCase):
    """Rota dedicada /api/aparencia com sessão/CSRF e HTML inicial."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="p3mf-091-http-")
        cls.env = patch.dict(os.environ, {
            "PREPARAR3MF_DADOS": cls.tmp.name,
            "PREPARAR3MF_HOME": str(Path(cls.tmp.name) / "home"),
            "DSH_HOME": str(Path(cls.tmp.name) / "dsh"),
            "PREPARAR3MF_IGNORAR_SLICER": "1",
        })
        cls.env.start()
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
        cls.ficheiro = Path(cls.tmp.name) / "assistente.json"

    @classmethod
    def tearDownClass(cls):
        try:
            cls.srv.httpd.shutdown(); cls.srv.httpd.server_close()
        finally:
            cls.env.stop(); cls.tmp.cleanup()

    def _req(self, metodo, rota, headers=None, corpo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.porta, timeout=60)
        h = dict(headers or {})
        if isinstance(corpo, (dict, list)):
            corpo = json.dumps(corpo).encode("utf-8"); h["Content-Type"] = "application/json"
        c.request(metodo, rota, body=corpo, headers=h)
        r = c.getresponse(); dados = r.read(); c.close()
        try:
            obj = json.loads(dados)
        except ValueError:
            obj = {"_bruto": dados}
        return r.status, obj, dados

    def test_1_get_e_post_exigem_sessao_e_csrf(self):
        st, obj, _ = self._req("GET", "/api/aparencia")
        self.assertEqual(st, 401)
        self.assertFalse(obj["ok"])
        st, _, _ = self._req("POST", "/api/aparencia", {}, {"tema": "escuro"})
        self.assertEqual(st, 401)
        st, _, _ = self._req("POST", "/api/aparencia", {"Cookie": self.cookie}, {"tema": "escuro"})
        self.assertEqual(st, 403)
        st, _, _ = self._req("POST", "/api/aparencia",
                             {"Cookie": self.cookie, "X-Preparar3mf": "1", "Origin": "http://evil.example"},
                             {"tema": "escuro"})
        self.assertEqual(st, 403)

    def test_2_defaults_e_guardar_pela_rota(self):
        st, obj, _ = self._req("GET", "/api/aparencia", {"Cookie": self.cookie})
        self.assertEqual(st, 200); self.assertTrue(obj["ok"])
        self.assertEqual(obj["aparencia"], {"tema": "claro", "cor_destaque": "verde"})
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {"tema": "escuro"})
        self.assertEqual(st, 200, obj); self.assertTrue(obj["ok"])
        self.assertEqual(obj["aparencia"], {"tema": "escuro", "cor_destaque": "verde"})
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {"cor_destaque": "laranja"})
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["aparencia"], {"tema": "escuro", "cor_destaque": "laranja"})
        st, obj, _ = self._req("GET", "/api/aparencia", {"Cookie": self.cookie})
        self.assertEqual(obj["aparencia"], {"tema": "escuro", "cor_destaque": "laranja"})
        gravado = json.loads(self.ficheiro.read_text(encoding="utf-8"))
        self.assertEqual(gravado["tema"], "escuro")
        self.assertEqual(gravado["cor_destaque"], "laranja")
        # repor omissão para os restantes testes
        self._req("POST", "/api/aparencia", self.post, {"tema": "claro", "cor_destaque": "verde"})

    def test_3_valores_invalidos_dao_400_e_nao_gravam(self):
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {"tema": "roxo"})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "tema-invalido")
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {"tema": "azul-claro"})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "tema-invalido")
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {"cor_destaque": "#ff0000"})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "cor-destaque-invalida")
        st, obj, _ = self._req("POST", "/api/aparencia", self.post, {})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "aparencia-vazia")
        # O POST inválido anterior não pode ter gravado nada: o tema continua o
        # último válido (claro, reposto no teste_2).
        gravado = json.loads(self.ficheiro.read_text(encoding="utf-8"))
        self.assertEqual(gravado["tema"], self._req("GET", "/api/aparencia", {"Cookie": self.cookie})[1]["aparencia"]["tema"])
        self.assertNotEqual(gravado.get("tema"), "roxo")

    def test_4_html_inicial_leva_atributos_guardados(self):
        self._req("POST", "/api/aparencia", self.post, {"tema": "escuro", "cor_destaque": "azul"})
        st, _, dados = self._req("GET", "/", {"Cookie": self.cookie})
        self.assertEqual(st, 200)
        html = dados.decode("utf-8")
        self.assertRegex(html, r'<html[^>]*data-tema="escuro"[^>]*data-cor="azul"')
        self.assertIn('id="btn-tema"', html)
        self.assertIn('id="seletor-cor"', html)
        self._req("POST", "/api/aparencia", self.post, {"tema": "claro", "cor_destaque": "verde"})

    def test_5_assistente_tambem_aceita_e_valida(self):
        st, obj, _ = self._req("POST", "/api/assistente", self.post, {"tema": "escuro", "cor_destaque": "azul"})
        self.assertEqual(st, 200, obj)
        self.assertEqual(obj["assistente"]["tema"], "escuro")
        self.assertEqual(obj["assistente"]["cor_destaque"], "azul")
        antes = self.ficheiro.read_bytes()
        st, obj, _ = self._req("POST", "/api/assistente", self.post, {"tema": "invalido"})
        self.assertEqual(st, 400, obj)
        self.assertEqual(obj["erro"]["codigo"], "tema-invalido")
        self.assertEqual(self.ficheiro.read_bytes(), antes)
        self._req("POST", "/api/assistente", self.post, {"tema": "claro", "cor_destaque": "verde"})


class CSSETemas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        cls.index = (WEB / "index.html").read_text(encoding="utf-8")
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")

    def test_variaveis_das_tres_cores_e_dos_temas(self):
        for var in ("--cor-principal", "--cor-principal-hover", "--cor-principal-suave", "--cor-principal-contraste"):
            self.assertIn(var, self.css, var)
        for cor in ("verde", "azul", "laranja"):
            self.assertIn(f'[data-cor="{cor}"]', self.css, cor)
        self.assertIn('[data-tema="escuro"]', self.css)
        self.assertIn('[data-tema="escuro"][data-cor="azul"]', self.css)
        self.assertIn('[data-tema="escuro"][data-cor="laranja"]', self.css)

    def test_cores_base_claro_e_escuro(self):
        for cor in ("#f4f6f8", "#ffffff", "#0f1419", "#171e26", "#1e2732"):
            self.assertIn(cor, self.css.lower(), cor)

    def test_tipografia_sem_serifa_e_mono_para_medidas(self):
        self.assertIn("Segoe UI Variable", self.css)
        self.assertIn("system-ui", self.css)
        self.assertIn("sans-serif", self.css)
        self.assertNotIn("Georgia", self.css)
        self.assertNotIn("Palatino", self.css)
        self.assertNotIn("Iowan", self.css)
        self.assertIn("var(--mono)", self.css)
        self.assertIn(".medida", self.css)
        self.assertIn(".lateral-linha .medida", self.css)

    def test_controlos_rapidos_no_topo(self):
        self.assertIn('id="btn-tema"', self.index)
        self.assertIn('id="seletor-cor"', self.index)
        self.assertEqual(self.index.count('data-cor-opcao="'), 3)
        for cor in ("verde", "azul", "laranja"):
            self.assertIn(f'data-cor-opcao="{cor}"', self.index)
        # aplica data-tema/data-cor no documento
        self.assertIn("raiz.setAttribute('data-tema'", self.app)
        self.assertIn("raiz.setAttribute('data-cor'", self.app)
        # guarda imediatamente ao clicar
        self.assertIn("guardarAparencia({ cor_destaque: cor })", self.app)
        self.assertIn("alternarTema", self.app)
        self.assertIn("'/api/aparencia'", self.app)

    def test_layout_duas_colunas_e_painel_lateral(self):
        self.assertIn('class="inicio-grelha"', self.index)
        self.assertIn('class="inicio-principal"', self.index)
        self.assertIn('id="inicio-lateral"', self.index)
        for ident in ("lateral-impressora", "lateral-slots", "lateral-historico"):
            self.assertIn(f'id="{ident}"', self.index, ident)
        self.assertIn("grid-template-columns: minmax(0, 1.55fr) minmax(300px, .85fr)", self.css)
        self.assertIn("@media (max-width: 860px)", self.css)
        # coluna única em janelas estreitas (colapso em qualquer bloco <=860px;
        # vive num override no fim do ficheiro, depois das regras base)
        blocos = [m.start() for m in re.finditer(r"@media \(max-width: 860px\)", self.css)]
        self.assertTrue(blocos, "sem media query <=860px")
        obrigatorio = [b for b in blocos
                       if re.search(r"\.inicio-grelha\s*\{\s*grid-template-columns:\s*1fr", self.css[b:b + 1400])]
        self.assertTrue(obrigatorio, "o layout tem de colapsar para uma coluna em <=860px")
        # e a regra base das duas colunas tem de estar definida
        self.assertRegex(self.css, r"\.inicio-grelha\s*\{\s*display:\s*grid;\s*grid-template-columns:")

    def test_painel_lateral_usa_dados_reais_e_dom_seguro(self):
        for trecho in ("renderLateralImpressora", "renderLateralSlots", "renderLateralHistorico",
                       "renderLateralInicio", "lerCoresDoSlicerLateral", "aplicarCoresDoSlicerLateral",
                       "estado.aparencia", "carregarPlanosInicio"):
            self.assertIn(trecho, self.app, trecho)
        for nome in ("renderLateralImpressora", "renderLateralSlots", "renderLateralHistorico",
                     "lerCoresDoSlicerLateral", "aplicarCoresDoSlicerLateral", "renderLateralInicio"):
            inicio = self.app.index(f"function {nome}(") if f"function {nome}(" in self.app else self.app.index(f"async function {nome}(")
            resto = self.app[inicio + 10:]
            m = re.search(r"\n(?:async )?function ", resto)
            bloco = self.app[inicio:inicio + 10 + (m.start() if m else len(resto))]
            for proibido in ("innerHTML", "outerHTML", "insertAdjacentHTML"):
                self.assertNotIn(proibido, bloco, f"{nome} não pode usar {proibido}")
        # ESCREVER nos slots exige confirmação do utilizador
        self.assertIn("Guardar as cores lidas nos slots?", self.app)
        self.assertIn("await pedirConfirmacao(", self.app)
        self.assertIn("Slots guardados com as cores lidas do slicer.", self.app)
        # botão de ler cores e atalho para histórico
        self.assertIn("Ler cores do slicer", self.app)
        self.assertIn("Últimos ficheiros preparados", self.app)

    def test_icones_svg_inline_sem_bibliotecas(self):
        self.assertIn("function icone(", self.app)
        self.assertIn("createElementNS", self.app)
        for nome in ("equilibrar", "resistencia", "acabamento", "velocidade", "impressora", "bobina", "historico"):
            self.assertIn(f"{nome}: [", self.app, nome)
        self.assertIn("h('span', { class: 'objetivo-icone'", self.app)


class OfflineEParidade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = (WEB / "index.html").read_text(encoding="utf-8")
        cls.app = (WEB / "app.js").read_text(encoding="utf-8")
        cls.css = (WEB / "estilo.css").read_text(encoding="utf-8")
        catalogo = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = catalogo.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = catalogo.index(";\n  const REGRAS", a)
        cls.textos = json.loads(catalogo[a:b])

    def test_sem_recursos_externos_na_ui(self):
        for proibido in ("http://", "https://", "//cdn", "googleapis", "cdnjs", "unpkg", "<iframe", "@import"):
            self.assertNotIn(proibido, self.index, proibido)
        for proibido in ("//cdn", "cdnjs", "unpkg", "googleapis"):
            self.assertNotIn(proibido, self.app, proibido)
            self.assertNotIn(proibido, self.css, proibido)
        # scripts e estilos locais
        self.assertIn('src="/idiomas.js"', self.index)
        self.assertIn('src="/app.js"', self.index)
        self.assertIn('href="/estilo.css"', self.index)

    def test_paridade_pt_en_fr_total(self):
        self.assertEqual(set(self.textos["en"]), set(self.textos["fr"]))
        self.assertGreaterEqual(len(self.textos["en"]), 2500)
        vazias = [k for k, v in self.textos["en"].items() if not str(v).strip()]
        self.assertEqual(vazias, [])
        vazias = [k for k, v in self.textos["fr"].items() if not str(v).strip()]
        self.assertEqual(vazias, [])

    def test_chaves_novas_em_pt_en_fr(self):
        chaves = [
            "Aparência", "Tema", "Claro", "Escuro", "Cor de destaque",
            "Verde Esmeralda", "Azul Técnico", "Laranja 3D", "Alternar tema",
            "Impressora ativa", "Tamanho real da mesa", "Slicer detetado",
            "Bobinas e slots atuais", "Guardar nos slots", "Descartar",
            "Cores lidas do slicer", "Últimos ficheiros preparados",
            "Ainda não há ficheiros preparados.", "Ficheiro sem nome",
            "Guardar as cores lidas nos slots?",
            "Não foi possível guardar a aparência. A preferência anterior mantém-se.",
            "O tamanho da mesa não está declarado no perfil oficial; não invento valores. Confirma a máquina em Avançado > Máquina.",
        ]
        for chave in chaves:
            with self.subTest(chave=chave):
                self.assertIn(chave, self.textos["en"], chave)
                self.assertIn(chave, self.textos["fr"], chave)
                self.assertTrue(self.textos["en"][chave].strip())
                self.assertTrue(self.textos["fr"][chave].strip())
                self.assertNotEqual(self.textos["en"][chave], chave)
                self.assertNotEqual(self.textos["fr"][chave], chave)

    def test_versao_interna_091(self):
        self.assertEqual(VERSAO, "0.9.2")


if __name__ == "__main__":
    unittest.main()
