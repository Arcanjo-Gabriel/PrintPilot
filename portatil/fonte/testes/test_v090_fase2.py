"""Testes da v0.9.0 — Fase 2: atualizações, SHA-256, offline e diagnóstico.

Todos com mocks de rede (sem internet real):
- deteção de versão mais recente (maior) e versão já atualizada;
- modo offline / GitHub sem resposta: estado calmo, nunca bloqueia;
- download com SHA-256 válido e inválido (não grava o ficheiro);
- escolha do pacote certo para Windows/Linux;
- diagnóstico: inclui versão, sistema, slicer e logs; remove tokens e nomes
  de utilizador; nunca inclui 3MF/modelos/segredos.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ambiente import copiar_dados_base  # noqa: E402

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-090f2-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import VERSAO, atualizacoes, diagnostico  # noqa: E402

WEB = RAIZ / "recursos" / "web"


def _release(tag="v0.9.2", *, prerelease=False, assets=None, body="# PrintPilot 0.9.3\n\n- Novidade de teste.\n"):
    return {
        "tag_name": tag, "name": f"PrintPilot {tag.lstrip('v')}", "draft": False,
        "prerelease": prerelease, "html_url": f"https://github.com/Arcanjo-Gabriel/PrintPilot/releases/tag/{tag}",
        "body": body, "assets": assets or [],
    }


def _assets():
    return [
        {"name": "PrintPilot-0.9.3-Windows-x64.zip", "browser_download_url": "mock://win.zip", "size": 10},
        {"name": "PrintPilot-0.9.3-x86_64.AppImage", "browser_download_url": "mock://app.AppImage", "size": 9},
        {"name": "PrintPilot-0.9.3-Linux-x64.tar.gz", "browser_download_url": "mock://lin.tar.gz", "size": 8},
        {"name": "SHA256SUMS.txt", "browser_download_url": "mock://somas", "size": 300},
    ]


class Atualizacoes(unittest.TestCase):
    def test_repositorio_aponta_para_printpilot(self):
        self.assertEqual(atualizacoes.REPOSITORIO, "Arcanjo-Gabriel/PrintPilot")
        self.assertEqual(atualizacoes.API_RELEASES,
                         "https://api.github.com/repos/Arcanjo-Gabriel/PrintPilot/releases")
        self.assertEqual(atualizacoes.URL_PAGINA,
                         "https://github.com/Arcanjo-Gabriel/PrintPilot/releases")

    def test_versao_mais_recente_detectada(self):
        # O asset escolhido depende do SO; o teste fixa Windows para ser igual
        # em Ubuntu e Windows (a escolha por sistema é testada à parte).
        with patch.object(atualizacoes, "_obter_json", return_value=[_release("v0.9.3", assets=_assets())]):
            r = atualizacoes.verificar_atualizacoes(sistema="windows")
        self.assertTrue(r["ok"])
        self.assertTrue(r["ha_atualizacao"])
        self.assertEqual(r["mais_recente"], "0.9.3")
        self.assertEqual(r["versao_atual"], VERSAO)
        self.assertIn("Novidade de teste", r["resumo"])
        self.assertEqual(r["asset"]["name"], "PrintPilot-0.9.3-Windows-x64.zip")

    def test_versao_ja_atualizada_nao_oferece(self):
        with patch.object(atualizacoes, "_obter_json", return_value=[_release("v0.9.0", assets=_assets())]):
            r = atualizacoes.verificar_atualizacoes()
        self.assertTrue(r["ok"])
        self.assertFalse(r["ha_atualizacao"])
        self.assertIsNone(r["asset"])

    def test_versao_mais_antiga_ignorada(self):
        with patch.object(atualizacoes, "_obter_json", return_value=[_release("v0.8.1", assets=_assets())]):
            r = atualizacoes.verificar_atualizacoes()
        self.assertFalse(r["ha_atualizacao"])

    def test_offline_estado_calmo(self):
        with patch.object(atualizacoes, "_obter_json", return_value=None):
            r = atualizacoes.verificar_atualizacoes()
        self.assertFalse(r["ok"])
        self.assertTrue(r["offline"])
        self.assertFalse(r["ha_atualizacao"])
        self.assertIn("offline", r["mensagem"].lower())

    def test_pre_lancamentos_ignorados_por_omissao(self):
        lista = [_release("v0.9.4", prerelease=True, assets=_assets()), _release("v0.9.3", assets=_assets())]
        with patch.object(atualizacoes, "_obter_json", return_value=lista):
            r = atualizacoes.verificar_atualizacoes()
        self.assertEqual(r["mais_recente"], "0.9.3")

    def test_escolha_pacote_linux(self):
        a = atualizacoes._assets_para_teste = _assets()
        with patch.object(atualizacoes, "_obter_json", return_value=[_release("v0.9.3", assets=a)]):
            r = atualizacoes.verificar_atualizacoes(sistema="linux")
        self.assertEqual(r["asset"]["name"], "PrintPilot-0.9.3-x86_64.AppImage")

    def test_comparacao_versoes(self):
        self.assertTrue(atualizacoes.versao_mais_recente("0.10.0", "0.9.0"))
        self.assertFalse(atualizacoes.versao_mais_recente("0.9.0", "0.9.0"))
        self.assertFalse(atualizacoes.versao_mais_recente("0.8.9", "0.9.0"))


class DownloadSha256(unittest.TestCase):
    def _preparar(self, sha_valido=True):
        dados = b"PK-pacote-de-teste" * 100
        import hashlib
        sha = hashlib.sha256(dados).hexdigest()
        if not sha_valido:
            sha = "0" * 64
        somas = f"{sha}  PrintPilot-0.9.3-Windows-x64.zip\n"

        def obter(url, timeout=15):
            if url.endswith("/releases?per_page=10"):
                return [_release("v0.9.3", assets=_assets())]
            if "/releases/tags/" in url:
                return _release("v0.9.3", assets=_assets())
            return None

        return dados, somas, sha, obter

    def test_download_sha256_valido_grava(self):
        dados, somas, sha, obter = self._preparar(True)
        with tempfile.TemporaryDirectory(prefix="p3mf-dl-") as d:
            with patch.object(atualizacoes, "_obter_json", side_effect=obter), \
                    patch.object(atualizacoes, "_bytes_asset", side_effect=lambda url, timeout=120, s=somas, dd=dados: (
                        s.encode() if url.endswith("somas") else dd)):
                r = atualizacoes.descarregar_atualizacao(destino=d, sistema="windows")
            self.assertTrue(r["ok"], r)
            self.assertTrue(r["verificado"])
            self.assertEqual(r["sha256"], sha)
            p = Path(r["ficheiro"])
            self.assertTrue(p.is_file())
            self.assertEqual(p.read_bytes(), dados)

    def test_download_sha256_invalido_nao_grava(self):
        dados, somas, sha, obter = self._preparar(False)
        with tempfile.TemporaryDirectory(prefix="p3mf-dl2-") as d:
            with patch.object(atualizacoes, "_obter_json", side_effect=obter), \
                    patch.object(atualizacoes, "_bytes_asset", side_effect=lambda url, timeout=120, s=somas, dd=dados: (
                        s.encode() if url.endswith("somas") else dd)):
                r = atualizacoes.descarregar_atualizacao(destino=d, sistema="windows")
            self.assertFalse(r["ok"])
            self.assertIn("SHA-256", r["mensagem"])
            self.assertEqual([p.name for p in Path(d).iterdir()], [])

    def test_download_sem_somas_da_release_nao_grava(self):
        dados, somas, sha, obter = self._preparar(True)
        with tempfile.TemporaryDirectory(prefix="p3mf-dl3-") as d:
            with patch.object(atualizacoes, "_obter_json", side_effect=obter), \
                    patch.object(atualizacoes, "_bytes_asset", side_effect=lambda url, timeout=120, s="", dd=dados: (
                        s.encode() if url.endswith("somas") else dd)):
                r = atualizacoes.descarregar_atualizacao(destino=d, sistema="windows")
            self.assertFalse(r["ok"])
            self.assertEqual([p.name for p in Path(d).iterdir()], [])

    def test_download_offline_falha_calmo(self):
        with patch.object(atualizacoes, "_obter_json", return_value=None):
            r = atualizacoes.descarregar_atualizacao(destino=tempfile.gettempdir())
        self.assertFalse(r["ok"])
        self.assertTrue(r.get("offline"))

    def test_parser_somas(self):
        texto = "abc" * 0 + ("a" * 64) + "  PrintPilot-0.9.3-Windows-x64.zip\n" + ("B" * 64) + " *outro.bin\n"
        m = atualizacoes._oleo_somas(texto)
        self.assertEqual(m["PrintPilot-0.9.3-Windows-x64.zip"], "a" * 64)
        self.assertEqual(m["outro.bin"], "b" * 64)


class DiagnosticoSuporte(unittest.TestCase):
    def test_limpeza_de_tokens_e_nomes(self):
        # Literais montados por concatenação para a auditoria do repositório
        # (github_audit) não os confundir com caminhos/chaves reais; os valores
        # em runtime são exatamente os mesmos.
        chave_falsa = "sk-" + "ABCDEFGHIJKLMNOPQRSTUV"
        utilizador_win = "Arcanjo"
        caminho_win = "C:\\" + "Users\\" + utilizador_win + "\\AppData\\Local\\PrintPilot\\dados\\logs\\arranque.log"
        caminho_win_fwd = "C:" + "/Users/joao/PrintPilot/foo.txt"
        texto = (
            "Servidor http://127.0.0.1:5000/?token=SEGREDO123 aberto\n"
            "Cookie: p3mf_token=OUTROSEGREDO; Path=/\n"
            "Authorization: Bearer abcdef1234567890xyz\n"
            "X-Token: tok123456789\n"
            "Chave " + chave_falsa + "\n"
            + caminho_win + "\n"
            + caminho_win_fwd + "\n"
            "/home/maria/.local/share/PrintPilot/dados\n"
            "utilizador: " + utilizador_win + "\n"
        )
        # A limpeza do nome de utilizador solto usa USERNAME/USER do ambiente;
        # fixa-se para o teste ser igual em qualquer máquina/runner CI.
        with patch.dict(os.environ, {"USERNAME": utilizador_win, "USER": utilizador_win}):
            limpo = diagnostico.limpar_privacidade(texto)
        for proibido in ("SEGREDO123", "OUTROSEGREDO", "abcdef1234567890xyz", "tok123456789",
                         chave_falsa, utilizador_win, "joao", "maria"):
            self.assertNotIn(proibido, limpo, proibido)
        self.assertIn("<utilizador>", limpo)
        self.assertIn("token=<removido>", limpo)

    def test_exporta_ficheiro_unico_com_campos_obrigatorios(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-diag-") as d:
            logs = Path(d) / "arranque.log"
            caminho_log = "C:\\" + "Users\\Fulano\\PrintPilot"
            logs.write_text("ERRO DE ARRANQUE: token=ABC123 em " + caminho_log + "\nTraceback (most recent call last):\n  boom\n", encoding="utf-8")
            res = diagnostico.exportar_diagnostico(destino=d, logs_extra=[logs])
            self.assertTrue(res["ok"], res)
            p = Path(res["ficheiro"])
            self.assertTrue(p.is_file())
            self.assertTrue(p.name.startswith("PrintPilot-diagnostico-"))
            texto = p.read_text(encoding="utf-8")
            self.assertIn("Versão do PrintPilot", texto)
            self.assertIn(VERSAO, texto)
            self.assertIn("[Sistema]", texto)
            self.assertIn("[Impressora e slicer detetado]", texto)
            self.assertIn("Traceback", texto)
            self.assertNotIn("ABC123", texto)
            self.assertNotIn("Fulano", texto)
            self.assertIn("<utilizador>", texto)
            self.assertIn("<removido>", texto)
            # não inclui 3MF nem modelos
            self.assertNotIn(".3mf", texto.lower())
            self.assertEqual(len(list(Path(d).glob("PrintPilot-diagnostico-*"))), 1)

    def test_omissao_grava_na_pasta_interna_e_nunca_em_downloads(self):
        # 0.9.2: sem destino, o diagnóstico vai para <dados>/diagnosticos e
        # nunca para a pasta Downloads/Transferências real do utilizador.
        with tempfile.TemporaryDirectory(prefix="p3mf-diag-int-") as d:
            dados = Path(d) / "dados"
            dados.mkdir()
            copiar_dados_base(dados)
            env = {"PREPARAR3MF_DADOS": str(dados), "PREPARAR3MF_HOME": str(Path(d) / "home"),
                   "DSH_3MF_DADOS": "", "PREPARAR3MF_IGNORAR_SLICER": "1"}
            with patch.dict(os.environ, env):
                from motor import caminhos
                caminhos._RESOLVIDO.clear()
                res = diagnostico.exportar_diagnostico()
                r2 = diagnostico.exportar_diagnostico(nome="PrintPilot-diagnostico-explicito.txt")
            self.assertTrue(res["ok"], res)
            alvo = Path(res["ficheiro"]).resolve()
            self.assertEqual(alvo.parent, (dados / "diagnosticos").resolve())
            self.assertTrue(alvo.is_file())
            self.assertNotIn("Downloads", str(alvo))
            self.assertNotIn("Transfer", str(alvo))
            self.assertEqual(res["pasta"], str((dados / "diagnosticos").resolve()))
            # chamada com nome explícito: fica na mesma pasta interna
            self.assertTrue(r2["ok"])
            self.assertEqual(Path(r2["ficheiro"]).parent, (dados / "diagnosticos").resolve())

    def test_rota_http_ignora_pasta_do_cliente(self):
        # A rota nunca aceita destino arbitrário do cliente; o serviço nem é
        # chamado com caminho. Garante-se no código da rota e no módulo.
        src = (RAIZ / "servidor" / "http.py").read_text(encoding="utf-8")
        bloco = src[src.index('if rota == "/api/diagnostico/exportar":'):]
        bloco = bloco[:bloco.index("return")]
        self.assertIn("diagnostico.exportar_diagnostico()", bloco)
        self.assertNotIn('dados.get("pasta")', bloco)
        self.assertIn("diagnosticos_dir", (RAIZ / "motor" / "diagnostico.py").read_text(encoding="utf-8"))

    def test_rotacao_limita_diagnosticos_internos(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-diag-rot-") as d:
            pasta = Path(d) / "diagnosticos"
            r = diagnostico.exportar_diagnostico(destino=pasta)
            self.assertTrue(r["ok"], r)
            for i in range(diagnostico.MAXIMO_DIAGNOSTICOS + 4):
                r = diagnostico.exportar_diagnostico(destino=pasta, nome=f"PrintPilot-diagnostico-rot-{i:02d}.txt")
                self.assertTrue(r["ok"], r)
            ficheiros = sorted(pasta.glob("PrintPilot-diagnostico-*.txt"))
            self.assertLessEqual(len(ficheiros), diagnostico.MAXIMO_DIAGNOSTICOS)
            self.assertIn(Path(r["ficheiro"]).name, {p.name for p in ficheiros})

    def test_trava_recusa_downloads_real(self):
        # A trava cobre Downloads/Transferências/Documentos reais do utilizador.
        with patch("pathlib.Path.home", return_value=Path(tempfile.gettempdir()) / "p3mf-casa-falsa"):
            alvo = Path(tempfile.gettempdir()) / "p3mf-casa-falsa" / "Downloads"
            self.assertTrue(diagnostico._pasta_pessoal_do_utilizador(alvo))
            r = diagnostico.exportar_diagnostico(destino=alvo)
            self.assertFalse(r["ok"])
            self.assertIn("Downloads", r["mensagem"])

    def test_nao_sobrescreve_diagnostico_existente(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-diag2-") as d:
            r1 = diagnostico.exportar_diagnostico(destino=d, nome="PrintPilot-diagnostico-fixo.txt")
            r2 = diagnostico.exportar_diagnostico(destino=d, nome="PrintPilot-diagnostico-fixo.txt")
            self.assertTrue(r1["ok"] and r2["ok"])
            self.assertNotEqual(r1["ficheiro"], r2["ficheiro"])
            self.assertTrue(Path(r1["ficheiro"]).is_file())
            self.assertTrue(Path(r2["ficheiro"]).is_file())

    def test_exportar_para_caminho_txt(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-diag3-") as d:
            alvo = Path(d) / "diag.txt"
            r = diagnostico.exportar_diagnostico(destino=alvo)
            self.assertTrue(r["ok"])
            self.assertEqual(Path(r["ficheiro"]), alvo)
            self.assertTrue(alvo.is_file())

    def test_logs_nunca_incluem_3mf(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-diag4-") as d:
            res = diagnostico.exportar_diagnostico(destino=d)
            texto = Path(res["ficheiro"]).read_text(encoding="utf-8")
            self.assertNotIn("PK\\x03\\x04", texto)
            self.assertIn("[Nota de privacidade]", texto)


class InterfaceFase2(unittest.TestCase):
    def test_barra_e_botoes_existem_na_ui(self):
        index = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("barra-atualizacao", index)
        self.assertIn("btn-atualizacao-descarregar", index)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        for trecho in ("Procurar atualizações", "Verificar atualizações ao iniciar",
                       "Exportar diagnóstico para suporte", "verificarAtualizacoesAoIniciar",
                       "btn-procurar-atualizacoes", "btn-exportar-diagnostico",
                       "/api/atualizacoes", "/api/diagnostico/exportar"):
            self.assertIn(trecho, app, trecho)

    def test_rotas_http_existem(self):
        s = (RAIZ / "servidor" / "http.py").read_text(encoding="utf-8")
        for rota in ("/api/atualizacoes", "/api/atualizacoes/descarregar",
                     "/api/atualizacoes/ao-iniciar", "/api/diagnostico/exportar"):
            self.assertIn(rota, s, rota)

    def test_strings_traduzidas_pt_en_fr(self):
        s = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = s.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = s.index(";\n  const REGRAS", a)
        t = json.loads(s[a:b])
        for chave in ("Procurar atualizações", "Exportar diagnóstico para suporte", "Depois",
                      "Verificar atualizações ao iniciar", "Diagnóstico para suporte"):
            self.assertIn(chave, t["en"], chave)
            self.assertIn(chave, t["fr"], chave)
            self.assertNotEqual(t["en"][chave], chave)
            self.assertNotEqual(t["fr"][chave], chave)

    def test_preferencia_no_assistente(self):
        from servidor import assistente
        cfg = assistente.ler()
        self.assertIn("verificar_atualizacoes", cfg)
        self.assertIs(cfg["verificar_atualizacoes"], True)


class DadosUtilizadorPorOmissao(unittest.TestCase):
    def test_padrao_usa_pasta_do_utilizador(self):
        # O módulo caminhos foi alterado na Fase 2 (dados por omissão no utilizador).
        s = (RAIZ / "motor" / "caminhos.py").read_text(encoding="utf-8")
        self.assertIn("def modo_portatil_explicito", s)
        self.assertIn("portatil.txt", s)
        self.assertIn("_dados_localappdata()", s)
        from motor import caminhos
        with tempfile.TemporaryDirectory(prefix="p3mf-df-") as d:
            # Windows usa LOCALAPPDATA; Linux usa XDG_DATA_HOME. Em ambos o
            # resultado tem de ser uma pasta do utilizador, nunca dados/ ao lado
            # do programa.
            posix = os.name != "nt"
            env = {"PREPARAR3MF_DADOS": "", "DSH_3MF_DADOS": "",
                   ("XDG_DATA_HOME" if posix else "LOCALAPPDATA"): str(Path(d) / "Local")}
            with patch.dict(os.environ, env):
                caminhos._RESOLVIDO.clear()
                with patch.object(caminhos, "app_dir", return_value=Path(d) / "app"), \
                        patch.object(caminhos, "modo_portatil_explicito", return_value=False):
                    alvo = caminhos.dados_dir()
            self.assertEqual(alvo.resolve(), (Path(d) / "Local" / "PrintPilot" / "dados").resolve())


if __name__ == "__main__":
    unittest.main()
