"""Testes da v0.9.0 — Fase 1: rebrand PrintPilot, migração de dados e paridade.

Cobrem:
- rebrand: versão 0.9.0, nome visível PrintPilot (código, UI, MCP, LEIA-ME);
- migração Preparar3MF -> PrintPilot no Windows (LOCALAPPDATA), no Linux
  (XDG_DATA_HOME/home) e em modo portátil, copiando definições, bobinas,
  impressoras (assistente.json) e histórico, sem apagar a pasta antiga,
  com log em dados/logs/migracao-rebrand.log, atómica e idempotente;
- normalização de ensure_vertical_shell_thickness quando o destino é Anycubic
  Slicer Next (enabled -> ensure_all), sem tocar noutras marcas nem noutros
  valores;
- agrupamento dos avisos da revisão: categorias e tradução PT/EN/FR;
- paridade PT/EN/FR do catálogo de idiomas (TEXTOS e regras).
"""

from __future__ import annotations

import copy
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

_AMBIENTE = tempfile.TemporaryDirectory(prefix="p3mf-090-")
copiar_dados_base(Path(_AMBIENTE.name))
os.environ["PREPARAR3MF_DADOS"] = _AMBIENTE.name
os.environ["PREPARAR3MF_IGNORAR_SLICER"] = "1"

from motor import VERSAO  # noqa: E402
from motor import caminhos  # noqa: E402

WEB = RAIZ / "recursos" / "web"


def _criar_dados_antigos(raiz: Path) -> Path:
    """Cria uma pasta de dados Preparar3MF verdadeira (só ficheiros de utilizador)."""
    dados = raiz / "dados"
    dados.mkdir(parents=True, exist_ok=True)
    (dados / "slots.json").write_text(json.dumps([
        {"indice": 1, "nome": "preto", "marca": "Anycubic", "cor": "#000000", "material": "PLA"},
        {"indice": 2, "nome": "branco", "marca": "Anycubic", "cor": "#ffffff", "material": "PLA"},
        {"indice": 3, "nome": "", "marca": "", "cor": "", "material": ""},
        {"indice": 4, "nome": "", "marca": "", "cor": "", "material": ""},
    ]), encoding="utf-8")
    (dados / "regras.yaml").write_text("regras: teste\n", encoding="utf-8")
    (dados / "calibracoes.json").write_text(json.dumps({"schema": 3, "calibracoes": [
        {"id": "c1", "slot": 1, "nome": "minha calibração", "material": "PLA", "bico_mm": "0.4", "altura_mm": 0.2, "fluxo": 1.02}
    ]}), encoding="utf-8")
    (dados / "assistente.json").write_text(json.dumps({
        "concluido": True, "impressora": "Anycubic Kobra S1 Max", "impressora_id": "Anycubic Kobra S1 Max",
        "marca": "Anycubic", "marca_id": "anycubic", "bico": "0.4", "slicer": "Anycubic Slicer Next",
    }), encoding="utf-8")
    (dados / "presets_trabalho.json").write_text(json.dumps({"trabalho": {"bico": "0.4"}}), encoding="utf-8")
    (dados / "ia_config.json").write_text(json.dumps({"enabled": False, "provider": "openai"}), encoding="utf-8")
    for pasta in ("planos", "saidas", "validacoes", "relatorios", "trabalhos", "divisoes"):
        sub = dados / pasta / "um"
        sub.mkdir(parents=True, exist_ok=True)
        (sub / "ficheiro.json").write_text(json.dumps({"pasta": pasta}), encoding="utf-8")
    seg = dados / "segredos"
    seg.mkdir(exist_ok=True)
    (seg / "ia_chave.dpapi").write_bytes(b"segredo-de-teste")
    # não devem ser migrados:
    (dados / "navegador").mkdir(exist_ok=True)
    (dados / "navegador" / "perfil.txt").write_text("navegador", encoding="utf-8")
    (dados / "cache").mkdir(exist_ok=True)
    (dados / "cache" / "x.bin").write_text("cache", encoding="utf-8")
    (dados / "tmp").mkdir(exist_ok=True)
    (dados / "tmp" / "y.bin").write_text("tmp", encoding="utf-8")
    (dados / "logs").mkdir(exist_ok=True)
    (dados / "logs" / "antigo.log").write_text("log", encoding="utf-8")
    (dados / "sessao.json").write_text('{"porta": 1}', encoding="utf-8")
    (dados / "migracao.json").write_text('{"schema": 3}', encoding="utf-8")
    return dados


class RebrandPrintPilot(unittest.TestCase):
    def test_versao_e_nome_visivel(self):
        # A partir da v0.9.1 a versão interna avança; o nome visível mantém-se.
        self.assertEqual(VERSAO, "0.9.2")
        from motor import __doc__ as motor_doc
        self.assertIn("PrintPilot", motor_doc or "")

    def test_janela_e_interface_usam_printpilot(self):
        index = (WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("<title>PrintPilot</title>", index)
        self.assertIn("<h1>PrintPilot</h1>", index)
        self.assertNotIn("Preparar 3MF", index)
        app = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("PrintPilot", app)
        self.assertNotIn("Preparar3MF.exe", app)

    def test_leia_me_e_empacotador(self):
        for nome in ("LEIA-ME.txt", "LEIA-ME-Linux.txt"):
            s = (RAIZ / nome).read_text(encoding="utf-8")
            # Na v0.9.1 os LEIA-ME acompanham os pacotes finais da fase 3,
            # mantendo o histórico das novidades da 0.9.0.
            self.assertIn("PrintPilot 0.9.2", s)
            self.assertIn("NOVIDADES DA 0.9.0", s)
            self.assertNotIn("Preparar 3MF", s)
        emp = (RAIZ / "ferramentas" / "empacotar.py").read_text(encoding="utf-8")
        self.assertIn('NOME = "PrintPilot"', emp)
        self.assertIn('MCP = "PrintPilot-MCP"', emp)
        self.assertIn("PrintPilot-0.9.2-Windows-x64.zip", emp)
        self.assertIn("PrintPilot-0.9.2-x86_64.AppImage", emp)
        self.assertIn("PrintPilot-0.9.2-Linux-x64.tar.gz", emp)
        self.assertNotIn('NOME = "Preparar3MF"', emp)

    def test_identificadores_tecnicos_preservados(self):
        # O cabeçalho CSRF, o serverName MCP e a API JS ficam como estavam.
        for rel in ("principal.py", "servidor/http.py", "ferramentas/verificar_exe_windows.py"):
            s = (RAIZ / rel).read_text(encoding="utf-8")
            self.assertIn("X-Preparar3mf", s, rel)
        s = (RAIZ / "servidor/ligacoes.py").read_text(encoding="utf-8")
        self.assertIn('DSH_SERVER_NAME = "preparar3mf"', s)
        self.assertIn('DSH_PACOTE = "dsh-3mf-portable"', s)
        s = (RAIZ / "recursos/web/app.js").read_text(encoding="utf-8")
        self.assertIn("window.Preparar3MFIdioma", s)
        self.assertIn("window.Preparar3MFDivisaoNumeros", s)
        # O contexto/entropia do cofre da IA não mudou.
        s = (RAIZ / "ia/seguranca_chave.py").read_text(encoding="utf-8")
        self.assertIn(b"Preparar3MF/0.4.0/chave-ia".decode(), s)
        self.assertIn("Preparar3MF|0.4.0|chave-ia", s)

    def test_nome_visivel_nos_modulos_principais(self):
        for rel in ("principal.py", "mcp_servidor.py", "mcp_principal.py", "mcp_janela.py",
                    "motor/relatorio_prep.py", "motor/malha.py", "servidor/http.py"):
            s = (RAIZ / rel).read_text(encoding="utf-8")
            self.assertIn("PrintPilot", s, rel)
        # mcp_servidor: titulo da ferramenta de estado
        s = (RAIZ / "mcp_servidor.py").read_text(encoding="utf-8")
        self.assertIn('title="PrintPilot"', s)


class MigracaoRebrand(unittest.TestCase):
    def test_windows_localappdata_copia_e_preserva_antiga(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-w-") as d:
            base = Path(d) / "Local"
            antiga = base / "Preparar3MF"
            dados = _criar_dados_antigos(antiga)
            antes = {p.relative_to(dados).as_posix(): p.read_bytes() for p in dados.rglob("*") if p.is_file()}
            with patch.dict(os.environ, {"PREPARAR3MF_DADOS": "", "DSH_3MF_DADOS": ""}):
                res = caminhos.migrar_dados_legados(base=base, sistema="nt")
            self.assertTrue(res["migrada"], res)
            nova = base / "PrintPilot"
            for nome in ("slots.json", "regras.yaml", "calibracoes.json", "assistente.json",
                         "presets_trabalho.json", "ia_config.json"):
                self.assertTrue((nova / "dados" / nome).is_file(), nome)
            for pasta in ("planos", "saidas", "validacoes", "relatorios", "trabalhos", "divisoes"):
                self.assertTrue((nova / "dados" / pasta / "um" / "ficheiro.json").is_file(), pasta)
            self.assertTrue((nova / "dados" / "segredos" / "ia_chave.dpapi").is_file())
            # lixo/temporários não são migrados (a pasta logs só pode ter o
            # registo novo da migração, nunca o log antigo)
            for nome in ("navegador", "cache", "tmp"):
                self.assertFalse((nova / "dados" / nome).exists(), nome)
            self.assertFalse((nova / "dados" / "logs" / "antigo.log").exists())
            self.assertTrue((nova / "dados" / "logs" / "migracao-rebrand.log").is_file())
            self.assertFalse((nova / "dados" / "sessao.json").exists())
            # a pasta antiga nunca é apagada nem alterada
            self.assertTrue(antiga.is_dir())
            depois = {p.relative_to(dados).as_posix(): p.read_bytes() for p in dados.rglob("*") if p.is_file()}
            self.assertEqual(antes, depois)
            # log da migração
            log = (nova / "dados" / "logs" / "migracao-rebrand.log").read_text(encoding="utf-8")
            self.assertIn("migracao-rebrand", log)
            self.assertIn("modo=local", log)

    def test_linux_xdg_e_home(self):
        for base_tipo in ("xdg", "home"):
            with tempfile.TemporaryDirectory(prefix="p3mf-mig-l-") as d:
                if base_tipo == "home":
                    # XDG_DATA_HOME vazio -> ~/.local/share; usa-se base explícita
                    # para nunca tocar na pasta global real do utilizador.
                    base = Path(d) / "casa" / ".local" / "share"
                else:
                    base = Path(d) / "share"
                antiga = base / "Preparar3MF"
                _criar_dados_antigos(antiga)
                with patch.dict(os.environ, {"PREPARAR3MF_DADOS": "", "DSH_3MF_DADOS": ""}):
                    res = caminhos.migrar_dados_legados(base=base, sistema="posix")
                self.assertTrue(res["migrada"], res)
                self.assertTrue((base / "PrintPilot" / "dados" / "slots.json").is_file())
                self.assertTrue(antiga.is_dir())

    def test_base_local_linux_usa_xdg_ou_home(self):
        # _base_local não cria nem altera nada: só calcula a raiz.
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-base-") as d:
            with patch.dict(os.environ, {"XDG_DATA_HOME": str(Path(d) / "xdg")}):
                self.assertEqual(caminhos._base_local("posix"), Path(d) / "xdg")
            with patch.dict(os.environ, {"XDG_DATA_HOME": ""}):
                b = caminhos._base_local("posix")
                self.assertTrue(str(b).replace("\\", "/").endswith(".local/share"))
            with patch.dict(os.environ, {"LOCALAPPDATA": str(Path(d) / "Local")}):
                self.assertEqual(caminhos._base_local("nt"), Path(d) / "Local")

    def test_idempotente_e_nao_sobrescreve_pasta_nova(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-idem-") as d:
            base = Path(d)
            _criar_dados_antigos(base / "Preparar3MF")
            r1 = caminhos.migrar_dados_legados(base=base, sistema="nt")
            self.assertTrue(r1["migrada"], r1)
            # alterar um ficheiro novo e ver que uma segunda migração não o substitui
            alvo = base / "PrintPilot" / "dados" / "slots.json"
            alvo.write_text('[{"novo": true}]', encoding="utf-8")
            r2 = caminhos.migrar_dados_legados(base=base, sistema="nt")
            self.assertFalse(r2["migrada"])
            self.assertIn("nova-pasta-existe", r2["motivo"])
            self.assertEqual(alvo.read_text(encoding="utf-8"), '[{"novo": true}]')

    def test_sem_pasta_antiga_nao_cria_nada(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-none-") as d:
            base = Path(d)
            r = caminhos.migrar_dados_legados(base=base, sistema="nt")
            self.assertFalse(r["migrada"])
            self.assertFalse((base / "PrintPilot").exists())

    def test_modo_portatil_explicito_migra_dados_irmãos(self):
        # Modo portátil explícito: portatil.txt ao lado do novo executável.
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-port-") as d:
            base = Path(d)
            _criar_dados_antigos(base / "Preparar3MF-0.8.1")
            novo = base / "PrintPilot"
            novo.mkdir()
            (novo / "portatil.txt").write_text("modo portátil\n", encoding="utf-8")
            with patch.dict(os.environ, {"LOCALAPPDATA": str(base / "Local"), "PREPARAR3MF_DADOS": "",
                                         "DSH_3MF_DADOS": ""}):
                r = caminhos.migrar_dados_legados(sistema="nt", origem_app=novo)
            self.assertTrue(r["migrada"], r)
            self.assertTrue((novo / "dados" / "slots.json").is_file())
            self.assertTrue((base / "Preparar3MF-0.8.1" / "dados" / "slots.json").is_file())

    def test_sem_portatil_txt_nao_migra_dados_irmaos_para_a_pasta_do_programa(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-port2-") as d:
            base = Path(d)
            _criar_dados_antigos(base / "Preparar3MF-0.8.1")
            novo = base / "PrintPilot"
            novo.mkdir()
            local = base / "Local"
            with patch.dict(os.environ, {"LOCALAPPDATA": str(local), "PREPARAR3MF_DADOS": "",
                                         "DSH_3MF_DADOS": ""}):
                r = caminhos.migrar_dados_legados(sistema="nt", origem_app=novo)
            self.assertFalse(r.get("migrada") and r.get("modo") == "portatil")
            self.assertFalse((novo / "dados").exists())

    def test_windows_por_omissao_migra_para_localappdata_printpilot(self):
        # Por omissão os dados ficam em %LOCALAPPDATA%\PrintPilot\dados: uma
        # atualização que substitua a pasta do programa não perde nada.
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-wport-") as d:
            base = Path(d)
            local = base / "Local"
            _criar_dados_antigos(local / "Preparar3MF")
            app = base / "PrintPilot"
            app.mkdir()
            with patch.dict(os.environ, {"LOCALAPPDATA": str(local), "PREPARAR3MF_DADOS": "",
                                         "DSH_3MF_DADOS": ""}):
                res = caminhos.migrar_dados_legados(sistema="nt", origem_app=app)
            self.assertTrue(res["migrada"], res)
            self.assertEqual(Path(res["destino"]), local / "PrintPilot" / "dados")
            self.assertTrue((local / "PrintPilot" / "dados" / "slots.json").is_file())
            self.assertFalse((app / "dados").exists())
            self.assertTrue((local / "Preparar3MF").is_dir())

    def test_windows_portatil_explicito_recebe_dados_globais_antigos(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-wport2-") as d:
            base = Path(d)
            local = base / "Local"
            _criar_dados_antigos(local / "Preparar3MF")
            app = base / "PrintPilot"
            app.mkdir()
            (app / "portatil.txt").write_text("portátil\n", encoding="utf-8")
            with patch.dict(os.environ, {"LOCALAPPDATA": str(local), "PREPARAR3MF_DADOS": "",
                                         "DSH_3MF_DADOS": ""}):
                res = caminhos.migrar_dados_legados(sistema="nt", origem_app=app)
            self.assertTrue(res["migrada"], res)
            self.assertEqual(Path(res["destino"]), app / "dados")
            self.assertTrue((app / "dados" / "slots.json").is_file())
            self.assertTrue((local / "Preparar3MF").is_dir())

    def test_dados_explicitos_nao_migram(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-exp-") as d:
            with patch.dict(os.environ, {"PREPARAR3MF_DADOS": _AMBIENTE.name, "DSH_3MF_DADOS": ""}):
                r = caminhos.migrar_dados_legados()
            self.assertFalse(r["migrada"])
            self.assertEqual(r["motivo"], "dados-explicitos")

    def test_atomica_em_erro_nao_deixa_pasta_nova(self):
        with tempfile.TemporaryDirectory(prefix="p3mf-mig-err-") as d:
            base = Path(d)
            _criar_dados_antigos(base / "Preparar3MF")
            with patch.object(caminhos.os, "rename", side_effect=OSError("disco cheio")):
                r = caminhos.migrar_dados_legados(base=base, sistema="nt")
            self.assertFalse(r["migrada"])
            self.assertFalse((base / "PrintPilot").exists())
            # não ficam pastas de staging
            self.assertEqual([p.name for p in base.iterdir() if "migracao" in p.name], [])


class NormalizacaoSlicerAnycubic(unittest.TestCase):
    def _cfg(self, **extra):
        base = {"printer_settings_id": "Anycubic Kobra S1 Max 0.4 nozzle",
                "ensure_vertical_shell_thickness": "enabled"}
        base.update(extra)
        return base

    def test_normaliza_enabled_para_ensure_all_so_anycubic(self):
        from motor import preparar
        # usa a função de normalização diretamente (se existir)
        fn = getattr(preparar, "normalizar_parametros_destino", None)
        self.assertIsNotNone(fn, "falta a função de normalização")
        cfg = self._cfg()
        fn(cfg, "anycubic")
        self.assertEqual(cfg["ensure_vertical_shell_thickness"], "ensure_all")
        # outras marcas não são tocadas
        for marca in ("bambu", "creality", "prusa", "elegoo", "voron"):
            c = self._cfg()
            fn(c, marca)
            self.assertEqual(c["ensure_vertical_shell_thickness"], "enabled", marca)
        # outros valores não são tocados
        for valor in ("ensure_all", "ensure_moderate", "", None, "enabledx"):
            c = self._cfg(ensure_vertical_shell_thickness=valor)
            fn(c, "anycubic")
            self.assertEqual(c["ensure_vertical_shell_thickness"], valor if valor is not None else None)

    def test_plano_anycubic_normaliza_valor_legado(self):
        from motor import preparar
        plano = {
            "schema": 1, "plano_id": "p1", "tipo": "3mf", "pode_aplicar": True,
            "caminho_entrada": "x.3mf", "sha256_original": "0" * 64,
            "opcoes": {"impressora": "Anycubic Kobra S1 Max", "marca_id": "anycubic", "bico_mm": "0.4"},
            "avisos": [], "_interno": {"config_final": self._cfg()},
        }
        preparar._normalizar_parametros_plano(plano)
        self.assertEqual(plano["_interno"]["config_final"]["ensure_vertical_shell_thickness"], "ensure_all")
        # marca Bambu: não mexe
        plano2 = copy.deepcopy(plano)
        plano2["_interno"]["config_final"]["ensure_vertical_shell_thickness"] = "enabled"
        plano2["opcoes"]["marca_id"] = "bambu"
        plano2["opcoes"]["impressora"] = "Bambu Lab A1"
        preparar._normalizar_parametros_plano(plano2)
        self.assertEqual(plano2["_interno"]["config_final"]["ensure_vertical_shell_thickness"], "enabled")


class AvisosAgrupadosUI(unittest.TestCase):
    def test_app_js_tem_agrupamento_por_categoria_e_recolhivel(self):
        s = (WEB / "app.js").read_text(encoding="utf-8")
        for trecho in ("blocoAvisosRevisao", "avisos-agrupados", "avisos-criticos",
                       "Avisos informativos", "CATEGORIAS_AVISO", "Cor e slots",
                       "Geometria e limites", "Receitas e perfil"):
            self.assertIn(trecho, s)
        css = (WEB / "estilo.css").read_text(encoding="utf-8")
        self.assertIn(".avisos-agrupados", css)
        self.assertIn(".avisos-criticos", css)

    def test_categorias_e_traducao_pt_en_fr(self):
        s = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = s.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = s.index(";\n  const REGRAS", a)
        t = json.loads(s[a:b])
        for chave in ("Avisos informativos ({maquina})", "Mostrar avisos secundários", "Cor e slots",
                      "Geometria e limites", "Receitas e perfil", "Análise do ficheiro", "Outros avisos"):
            self.assertIn(chave, t["en"], chave)
            self.assertIn(chave, t["fr"], chave)
            self.assertTrue(t["en"][chave].strip())
            self.assertTrue(t["fr"][chave].strip())
            self.assertNotEqual(t["en"][chave], chave)
            self.assertNotEqual(t["fr"][chave], chave)


class ParidadeIdiomas090(unittest.TestCase):
    def _catalogo(self):
        s = (WEB / "idiomas.js").read_text(encoding="utf-8")
        a = s.index("const TEXTOS = ") + len("const TEXTOS = ")
        b = s.index(";\n  const REGRAS", a)
        return json.loads(s[a:b])

    def test_textos_pt_en_fr_paridade_total(self):
        t = self._catalogo()
        self.assertEqual(set(t.get("en", {})), set(t.get("fr", {})))
        self.assertGreater(len(t["en"]), 2400)
        for chave, valor in t["en"].items():
            self.assertTrue(valor.strip(), f"en vazio: {chave[:60]}")
        for chave, valor in t["fr"].items():
            self.assertTrue(valor.strip(), f"fr vazio: {chave[:60]}")

    def test_nome_printpilot_sem_nome_antigo_visivel(self):
        s = (WEB / "idiomas.js").read_text(encoding="utf-8")
        # O nome visível antigo já não aparece em nenhum texto de UI.
        self.assertNotIn("Preparar 3MF", s)

    def test_regras_en_fr_simétricas(self):
        s = (WEB / "idiomas.js").read_text(encoding="utf-8")
        i = s.index("const REGRAS")
        bloco = s[i:]
        # conta línguas no objeto REGRAS
        self.assertIn('"en": [', bloco)
        self.assertIn('"fr": [', bloco)
        import re
        en = bloco[bloco.index('"en": ['):]
        fr = bloco[bloco.index('"fr": ['):]
        self.assertGreater(len(re.findall(r'\[\s*"', en)), 100)
        self.assertGreater(len(re.findall(r'\[\s*"', fr)), 100)


if __name__ == "__main__":
    unittest.main()
