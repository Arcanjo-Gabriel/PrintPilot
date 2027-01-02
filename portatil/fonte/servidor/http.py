"""Servidor HTTP local (127.0.0.1) com token de sessão.

- Escuta só em 127.0.0.1, porta escolhida pelo sistema.
- O **token de confirmação** (ações e decisões) vive só em memória e chega à
  janela pelo URL de arranque, sendo trocado por um cookie
  HttpOnly/SameSite=Strict. Nunca é escrito em ``sessao.json`` nem em logs.
- O **token de descoberta** (saúde leve e despertar) fica em ``sessao.json`` e
  só autoriza ``GET /api/saude?leve=1`` e ``POST /api/despertar``; não lista nem
  decide pendentes.
- POST exige o cabeçalho X-Preparar3mf: 1 (proteção CSRF) e origem local.
- Nenhuma rota envia para a impressora nem inicia impressões.
"""

from __future__ import annotations

import hmac
import json
import math
import os
import secrets
import socket
import threading
import time
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from motor import VERSAO
from motor.caminhos import dados_dir, dentro_das_saidas, recursos_dir
from motor.erros import ErroPreparacao
from motor.limites import MAX_FICHEIRO
from motor.tempo import agora_iso
from . import divisao as divisao_servico, ligacoes, pendentes, servico
from .migracao import migrar_dados

COOKIE = "p3mf_token"
WEB_DIR = recursos_dir() / "web"
_MAX_JSON = 2 * 1024 * 1024
# v0.9.1 Fase 2: a importação de definições aceita um documento JSON dentro do
# envelope do pedido; o limite de 2 MB continua a aplicar-se ao próprio
# ficheiro de definições (validado em servidor/definicoes.py). Aqui dá-se só
# margem para o envelope e para o formato alternativo em texto escapado.
_MAX_JSON_DEFINICOES = 4 * 1024 * 1024 + 64 * 1024
_ERROS_409 = {
    "confirmacao-em-falta", "confirmacao-desatualizada", "confirmacao-de-outro-plano", "plano-bloqueado",
    "confirmar-mudanca-bobina", "validacao-em-falta", "validacao-de-outro-plano", "validacao-estrutural-falhou",
    "validacao-fatiamento-falhou", "saida-alterada-desde-validar", "nao-aplicado", "abertura-fora-das-saidas",
    "pedido-ja-respondido", "pedido-expirado",
    "corte-fora-limites", "corte-inseguro", "conectores-sem-espaco", "conectores-parede-fina",
    "divisao-bloqueada", "preset-conflito",
    "predefinicao-limite", "predefinicao-nome-duplicado",
    "predefinicao-maquina-indisponivel",
    "lote-em-curso", "lote-concluido", "lote-cancelado", "lote-estado-invalido",
    "lote-item-sem-decisao", "lote-configuracao-indisponivel", "lote-configuracao-conflito",
}
_ERROS_404 = {"predefinicao-nao-encontrada", "lote-nao-encontrado",
              "lote-item-nao-encontrado"}
_ERROS_411 = {"tamanho-em-falta"}
_ERROS_413 = {"pedido-grande"}


def _numero_rota(dados: dict, chave: str, padrao, *, inteiro: bool = False):
    """Converte um campo numérico da rota; valores inválidos dão ErroPreparacao/400."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("pedido-invalido", "Pedido inválido.")
    valor = dados.get(chave)
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return padrao
    if isinstance(valor, bool):
        raise ErroPreparacao("pedido-invalido", f"O campo {chave} tem de ser numérico.")
    try:
        if inteiro:
            if isinstance(valor, float) and not valor.is_integer():
                raise ValueError("número fracionário")
            n = int(valor)
        else:
            n = float(str(valor).replace(",", ".").strip()) if isinstance(valor, str) else float(valor)
    except (TypeError, ValueError, OverflowError) as e:
        raise ErroPreparacao("pedido-invalido", f"O campo {chave} tem de ser numérico.") from e
    if not math.isfinite(n):
        raise ErroPreparacao("pedido-invalido", f"O campo {chave} tem de ser um número finito.")
    return n


def _agora() -> str:
    return agora_iso()


def _registar_erro(metodo: str, caminho: str, detalhe: str) -> None:
    try:
        p = dados_dir() / "logs" / "app.log"
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(f"{_agora()} {metodo} {caminho} :: {detalhe[:4000]}\n")
    except OSError:
        pass


class AplicacaoHTTP(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, endereco, handler, token: str, pasta_web: Path,
                 token_descoberta: str = "", url_arranque: str = ""):
        super().__init__(endereco, handler)
        self.token = token
        self.token_descoberta = token_descoberta or token
        self.url_arranque = url_arranque
        self.pasta_web = pasta_web
        self.porta = self.server_address[1]


class Handler(BaseHTTPRequestHandler):
    server_version = f"PrintPilot/{VERSAO}"
    sys_version = ""

    # Não registar a linha de pedido: o URL de arranque contém o token.
    def log_message(self, fmt, *args):  # noqa: D401
        return

    @property
    def app(self) -> AplicacaoHTTP:
        return self.server  # type: ignore[return-value]

    # ---- utilidades -----------------------------------------------------
    def _host_ok(self) -> bool:
        host = str(self.headers.get("Host") or "").strip().lower()
        if not host:
            return False
        porta = None
        if host.startswith("["):
            fim = host.find("]")
            if fim < 0:
                return False
            nome, resto = host[:fim + 1], host[fim + 1:]
            if resto:
                if not resto.startswith(":"):
                    return False
                porta = resto[1:]
        else:
            if host.count(":") > 1:
                return False
            nome, sep, valor = host.partition(":")
            if sep:
                porta = valor
        if nome not in ("127.0.0.1", "localhost", "[::1]"):
            return False
        if porta is not None:
            if not porta.isdigit():
                return False
            n = int(porta)
            if not (1 <= n <= 65535) or n != self.app.porta:
                return False
        return True

    def _origem_ok(self) -> bool:
        origem = str(self.headers.get("Origin") or "").strip().lower()
        if not origem:
            return True
        permitidas = {f"http://127.0.0.1:{self.app.porta}", f"http://localhost:{self.app.porta}"}
        return origem in permitidas

    def _token_de(self) -> str:
        tok = self.headers.get("X-Token")
        if tok:
            return tok.strip()
        for parte in (self.headers.get("Cookie") or "").split(";"):
            if "=" in parte:
                k, v = parte.strip().split("=", 1)
                if k == COOKIE:
                    return v.strip()
        return ""

    def _autorizado(self) -> bool:
        tok = self._token_de()
        return bool(tok) and hmac.compare_digest(tok, self.app.token)

    def _autorizado_descoberta(self) -> bool:
        tok = self._token_de()
        if not tok:
            return False
        return hmac.compare_digest(tok, self.app.token_descoberta) or hmac.compare_digest(tok, self.app.token)

    def _cookie(self, valor: str, max_age: int = 12 * 3600) -> str:
        return f"{COOKIE}={valor}; HttpOnly; SameSite=Strict; Path=/; Max-Age={max_age}"

    def _cors_seguro(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")

    def _enviar_json(self, status: int, obj) -> None:
        dados = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self._cors_seguro()
        self.end_headers()
        try:
            self.wfile.write(dados)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _enviar_erro(self, status: int, codigo: str, mensagem: str, detalhes=None) -> None:
        erro = {"codigo": codigo, "mensagem": mensagem}
        if detalhes:
            erro["detalhes"] = detalhes
        self._enviar_json(status, {"ok": False, "erro": erro})

    def _enviar_bytes(self, status: int, dados: bytes, content_type: str, nome_ficheiro: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(dados)))
        if nome_ficheiro:
            self.send_header("Content-Disposition", f'inline; filename="{nome_ficheiro}"')
        self._cors_seguro()
        self.end_headers()
        try:
            self.wfile.write(dados)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _erro_preparacao(self, e: ErroPreparacao) -> None:
        if e.codigo in _ERROS_409:
            status = 409
        elif e.codigo in _ERROS_404:
            status = 404
        elif e.codigo in _ERROS_411:
            status = 411
        elif e.codigo in _ERROS_413:
            status = 413
        else:
            status = 400
        self._enviar_erro(status, e.codigo, e.mensagem, e.detalhes)

    def _ler_json(self, max_bytes: int | None = None) -> dict:
        if self.headers.get("Transfer-Encoding") is not None:
            self.close_connection = True
            raise ErroPreparacao(
                "transfer-encoding-nao-suportado",
                "Transfer-Encoding não é suportado; envia o corpo JSON com um Content-Length válido.",
            )
        bruto_cl = self.headers.get("Content-Length")
        if bruto_cl is None or not str(bruto_cl).strip():
            self.close_connection = True
            raise ErroPreparacao("tamanho-em-falta", "O pedido precisa de um Content-Length válido.")
        texto_cl = str(bruto_cl).strip()
        if not texto_cl.isdigit():
            self.close_connection = True
            raise ErroPreparacao("content-length-invalido", "O cabeçalho Content-Length do pedido não é válido.")
        n = int(texto_cl)
        limite = _MAX_JSON if max_bytes is None else max_bytes
        if n > limite:
            self.close_connection = True
            raise ErroPreparacao("pedido-grande", "O corpo JSON do pedido é demasiado grande.")
        if n == 0:
            return {}
        bruto = self.rfile.read(n)
        if len(bruto) != n:
            self.close_connection = True
            raise ErroPreparacao("pedido-incompleto", "O corpo do pedido ficou incompleto.")
        try:
            obj = json.loads(bruto.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            raise ErroPreparacao("json-invalido", "O corpo do pedido não é JSON válido.") from e
        if not isinstance(obj, dict):
            raise ErroPreparacao("json-invalido", "O corpo do pedido tem de ser um objeto JSON.")
        return obj

    def _fechar_seguro(self) -> bool:
        if not self._host_ok():
            self._enviar_erro(403, "host-invalido", "Host não permitido neste servidor local.")
            return False
        if not self._autorizado():
            self._enviar_erro(401, "nao-autenticado", "Sessão sem token válido. Abre o URL indicado pelo programa.")
            return False
        return True

    def _post_guardas(self, *, descoberta: bool = False) -> bool:
        if descoberta:
            if not self._host_ok():
                self._enviar_erro(403, "host-invalido", "Host não permitido neste servidor local.")
                return False
            if not self._autorizado_descoberta():
                self._enviar_erro(401, "nao-autenticado", "Sessão sem token válido. Abre o URL indicado pelo programa.")
                return False
        elif not self._fechar_seguro():
            return False
        if not self._origem_ok() or self.headers.get("X-Preparar3mf") != "1":
            self._enviar_erro(403, "pedido-nao-confiavel", "Pedido recusado: origem ou cabeçalho de proteção inválido.")
            return False
        return True

    def _estatico(self, nome: str, content_type: str) -> None:
        p = (self.app.pasta_web / nome).resolve()
        try:
            p.relative_to(self.app.pasta_web.resolve())
        except ValueError:
            self._enviar_erro(404, "nao-encontrado", "Ficheiro não encontrado.")
            return
        if not p.is_file():
            self._enviar_erro(404, "nao-encontrado", "Ficheiro não encontrado.")
            return
        dados = p.read_bytes()
        if nome == "index.html":
            # v0.9.1: o tema e a cor de destaque guardados em assistente.json
            # seguem já no HTML inicial (atributos data-tema/data-cor no <html>),
            # para o primeiro pintar já usar a preferência sem piscar.
            dados = self._html_com_aparencia(dados)
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(dados)))
        self._cors_seguro()
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            self.wfile.write(dados)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def _html_com_aparencia(self, dados: bytes) -> bytes:
        try:
            from . import assistente as _assist
            ap = _assist.preferencias_aparencia()
        except Exception:
            ap = {"tema": "claro", "cor_destaque": "verde"}
        tema = str(ap.get("tema") or "claro")
        cor = str(ap.get("cor_destaque") or "verde")
        try:
            texto = dados.decode("utf-8")
        except UnicodeDecodeError:
            return dados
        # Só dois valores fechados chegam aqui (claro/escuro, verde/azul/laranja),
        # mas normaliza-se outra vez para nunca sair do conjunto.
        if tema not in ("claro", "escuro"):
            tema = "claro"
        if cor not in ("verde", "azul", "laranja"):
            cor = "verde"
        marca = "<html"
        pos = texto.find(marca)
        if pos < 0:
            return dados
        fim = texto.find(">", pos)
        if fim < 0:
            return dados
        etiqueta = texto[pos:fim]
        if "data-tema=" not in etiqueta:
            etiqueta = etiqueta + f' data-tema="{tema}"'
        if "data-cor=" not in etiqueta:
            etiqueta = etiqueta + f' data-cor="{cor}"'
        texto = texto[:pos] + etiqueta + texto[fim:]
        return texto.encode("utf-8")

    def _ficheiro_saida(self, pid: str) -> None:
        try:
            plano = servico.carregar_plano(pid)
        except ErroPreparacao as e:
            self._erro_preparacao(e); return
        saida = plano.get("saida_3mf")
        if not saida:
            self._enviar_erro(404, "nao-aplicado", "Ainda não há ficheiro preparado para descarregar.")
            return
        p = Path(saida).resolve()
        if not dentro_das_saidas(p):
            self._enviar_erro(403, "fora-das-saidas", "O ficheiro não está na pasta de saídas do programa.")
            return
        if not p.is_file() or p.suffix.lower() != ".3mf":
            self._enviar_erro(404, "saida-inexistente", "O ficheiro preparado já não existe.")
            return
        if plano.get("saida_3mf_sha256") and servico._sha_file(p) != plano["saida_3mf_sha256"]:
            self._enviar_erro(409, "saida-alterada", "O ficheiro preparado mudou depois de Aplicar. Aplica de novo.")
            return
        self.send_response(200)
        self.send_header("Content-Type", "model/3mf")
        self.send_header("Content-Length", str(p.stat().st_size))
        self.send_header("Content-Disposition", f'attachment; filename="{p.name}"')
        self._cors_seguro()
        self.end_headers()
        try:
            with p.open("rb") as fh:
                for bloco in iter(lambda: fh.read(1024 * 1024), b""):
                    self.wfile.write(bloco)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    # ---- GET ------------------------------------------------------------
    def do_GET(self):  # noqa: N802
        try:
            if not self._host_ok():
                self._enviar_erro(403, "host-invalido", "Host não permitido neste servidor local.")
                return
            u = urllib.parse.urlsplit(self.path)
            rota = urllib.parse.unquote(u.path)
            if rota == "/":
                q = urllib.parse.parse_qs(u.query)
                tok_q = (q.get("token") or [""])[0]
                if tok_q and hmac.compare_digest(tok_q, self.app.token):
                    # Troca o token do URL por cookie e limpa o URL.
                    self.send_response(303)
                    self.send_header("Set-Cookie", self._cookie(self.app.token))
                    self.send_header("Location", "/")
                    self.send_header("Content-Length", "0")
                    self._cors_seguro()
                    self.end_headers()
                    return
                if self._autorizado():
                    self._estatico("index.html", "text/html; charset=utf-8")
                    return
                corpo = ("<!doctype html><meta charset='utf-8'><title>PrintPilot</title>"
                         "<p>Servidor local protegido. Abre o URL completo indicado pelo programa (inclui o token de sessão).</p>")
                dados = corpo.encode("utf-8")
                self.send_response(401)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(dados)))
                self._cors_seguro()
                self.end_headers()
                self.wfile.write(dados)
                return
            if rota == "/app.js":
                self._estatico("app.js", "text/javascript; charset=utf-8"); return
            if rota == "/idiomas.js":
                self._estatico("idiomas.js", "text/javascript; charset=utf-8"); return
            if rota == "/divisao_numeros.js":
                self._estatico("divisao_numeros.js", "text/javascript; charset=utf-8"); return
            if rota == "/estilo.css":
                self._estatico("estilo.css", "text/css; charset=utf-8"); return
            if rota in ("/favicon.svg", "/favicon.ico"):
                self._estatico("favicon.svg", "image/svg+xml"); return
            if rota == "/api/saude":
                qs = urllib.parse.parse_qs(u.query, keep_blank_values=True)
                if str((qs.get("leve") or [""])[0]).strip().lower() in ("1", "true", "sim"):
                    # Saúde leve (descoberta/wake): aceita o token de
                    # descoberta e nunca expõe dados da aplicação.
                    if not self._autorizado_descoberta():
                        self._enviar_erro(401, "nao-autenticado", "Sessão sem token válido. Abre o URL indicado pelo programa.")
                        return
                    self._enviar_json(200, {
                        "ok": True, "leve": True, "versao": servico.VERSAO,
                        "pid": os.getpid(), "porta": self.app.porta,
                    })
                    return
            if not self._fechar_seguro():
                return
            if rota == "/api/saude":
                self._enviar_json(200, {"ok": True, **servico.estado()}); return
            if rota == "/api/assistente":
                self._enviar_json(200, {"ok": True, **servico.assistente_publico()}); return
            if rota == "/api/aparencia":
                self._enviar_json(200, {"ok": True, **servico.aparencia_publica()}); return
            if rota == "/api/definicoes/exportar":
                from . import definicoes as _defs
                res = _defs.exportar_definicoes()
                if not res.get("ok"):
                    raise ErroPreparacao("definicoes-exportar-falhou", str(res.get("mensagem") or "Não foi possível exportar as definições."))
                self._enviar_json(200, {"ok": True, **res}); return
            if rota == "/api/migracao":
                self._enviar_json(200, {"ok": True, "migracao": servico.migracao_info()}); return
            if rota == "/api/atualizacoes":
                # 0.9.0: verificação só de leitura da API oficial de Releases.
                # Não envia dados do utilizador nem telemetria; offline devolve
                # um estado calmo (nunca bloqueia o programa).
                try:
                    from motor import atualizacoes
                    info = atualizacoes.verificar_atualizacoes()
                except Exception as e:
                    info = {"ok": False, "offline": True, "versao_atual": VERSAO,
                            "ha_atualizacao": False, "mais_recente": None,
                            "mensagem": "Não foi possível verificar atualizações agora."}
                self._enviar_json(200, {"ok": True, "atualizacoes": info}); return
            if rota == "/api/url-local":
                # URL local da sessão (com token), só para a própria página
                # autenticada o mostrar/copiar em Avançado > Dados. Nunca vai
                # em /api/saude nem para logs.
                self._enviar_json(200, {"ok": True, "url_local": self.app.url_arranque,
                                        "endereco": f"http://127.0.0.1:{self.app.porta}/"}); return
            if rota == "/api/escritas":
                self._enviar_json(200, {"ok": True, "manifesto": servico.escritas_manifesto()}); return
            if rota == "/api/ligacoes":
                self._enviar_json(200, {"ok": True, **ligacoes.estado()}); return
            if rota == "/api/pendentes":
                self._enviar_json(200, {"ok": True, "pendentes": pendentes.listar()}); return
            if rota == "/api/slots":
                self._enviar_json(200, {"ok": True, "slots": servico.ler_slots()}); return
            if rota == "/api/slots/do-slicer":
                qs = urllib.parse.parse_qs(u.query)
                imp = (qs.get("impressora") or [""])[0] or None
                boc = (qs.get("bico") or qs.get("bico_mm") or [""])[0] or None
                marca_q = (qs.get("marca") or [""])[0] or None
                self._enviar_json(200, {"ok": True, **servico.ler_cores_do_slicer(impressora=imp, bico=boc, marca=marca_q)}); return
            if rota == "/api/slots/perfis-bobina":
                qs = urllib.parse.parse_qs(u.query)
                self._enviar_json(200, {"ok": True, **servico.ler_perfis_bobina(
                    impressora=(qs.get("impressora") or [""])[0] or None,
                    bico=(qs.get("bico") or qs.get("bico_mm") or [""])[0] or None,
                    marca=(qs.get("marca") or [""])[0] or None,
                    material=(qs.get("material") or [""])[0] or None,
                    marca_bobina=(qs.get("marca_bobina") or [""])[0] or None)}); return
            if rota == "/api/regras":
                self._enviar_json(200, {"ok": True, **servico.ler_regras_texto()}); return
            if rota == "/api/calibracoes/perfil-oficial":
                qs = urllib.parse.parse_qs(u.query)
                material = (qs.get("material") or [""])[0]
                bico = (qs.get("bico_mm") or qs.get("bico") or [""])[0]
                impressora = (qs.get("impressora") or [""])[0] or None
                self._enviar_json(200, {"ok": True, "perfil": servico.perfil_oficial_calibracao(material, bico, impressora)}); return
            if rota == "/api/calibracoes":
                self._enviar_json(200, {"ok": True, **servico.calibracoes_resumo()}); return
            if rota == "/api/ia/config":
                self._enviar_json(200, {"ok": True, "config": servico.config_publica()}); return
            if rota == "/api/planos":
                q = (urllib.parse.parse_qs(u.query).get("q") or [""])[0]
                self._enviar_json(200, {"ok": True, "planos": servico.listar_planos(q=q)}); return
            if rota == "/api/planos/comparar":
                qs = urllib.parse.parse_qs(u.query)
                a, b = (qs.get("a") or [""])[0], (qs.get("b") or [""])[0]
                if not a or not b:
                    raise ErroPreparacao("pedido-invalido", "Indica dois planos (a e b) para comparar.")
                self._enviar_json(200, {"ok": True, "comparacao": servico.comparar_planos_lado_a_lado(a, b)}); return
            if rota.startswith("/api/planos/"):
                resto = rota[len("/api/planos/"):]
                if resto.endswith("/relatorio.html") or resto.endswith("/relatorio.pdf"):
                    if resto.endswith("/relatorio.pdf"):
                        corpo, ctype, nome = servico.relatorio_plano(resto[:-len("/relatorio.pdf")], "pdf")
                    else:
                        corpo, ctype, nome = servico.relatorio_plano(resto[:-len("/relatorio.html")], "html")
                    self._enviar_bytes(200, corpo.encode("utf-8") if isinstance(corpo, str) else corpo, ctype, nome)
                    return
                pid = resto
                self._enviar_json(200, {"ok": True, "plano": servico.obter_plano_publico(pid)}); return
            if rota.startswith("/api/saida/"):
                self._ficheiro_saida(rota[len("/api/saida/"):]); return
            if rota.startswith("/api/trabalho/"):
                tid = rota[len("/api/trabalho/"):]
                self._enviar_json(200, {"ok": True, "trabalho": servico.obter_trabalho(tid)}); return
            if rota == "/api/divisoes":
                q = (urllib.parse.parse_qs(u.query).get("q") or [""])[0]
                self._enviar_json(200, {"ok": True, "divisoes": divisao_servico.listar(q=q)}); return
            if rota == "/api/presets":
                self._enviar_json(200, {"ok": True, **servico.estado_presets_trabalho()}); return
            if rota == "/api/predefinicoes":
                self._enviar_json(200, {"ok": True, **servico.predefinicoes_estado()}); return
            if rota == "/api/lotes":
                self._enviar_json(200, {"ok": True, **servico.listar_lotes()}); return
            if rota.startswith("/api/lotes/"):
                lid = rota[len("/api/lotes/"):]
                if lid and "/" not in lid:
                    self._enviar_json(200, {"ok": True, "lote": servico.obter_lote(lid)}); return
            if rota == "/api/trabalhos":
                self._enviar_json(200, {"ok": True, "trabalhos": servico.listar_trabalhos()}); return
            if rota.startswith("/api/divisao/"):
                resto = rota[len("/api/divisao/"):]
                if resto.endswith("/preview"):
                    self._enviar_json(200, {"ok": True, **divisao_servico.preview(resto[:-len("/preview")])}); return
                if resto.endswith("/relatorio.html") or resto.endswith("/relatorio.pdf"):
                    if resto.endswith("/relatorio.pdf"):
                        corpo, ctype, nome = divisao_servico.relatorio_preparacao(resto[:-len("/relatorio.pdf")], "pdf")
                    else:
                        corpo, ctype, nome = divisao_servico.relatorio_preparacao(resto[:-len("/relatorio.html")], "html")
                    self._enviar_bytes(200, corpo.encode("utf-8") if isinstance(corpo, str) else corpo, ctype, nome)
                    return
                did = resto
                self._enviar_json(200, {"ok": True, "divisao": divisao_servico.obter(did)}); return
            self._enviar_erro(404, "rota-desconhecida", "Rota desconhecida.")
        except ErroPreparacao as e:
            self._erro_preparacao(e)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:  # nunca devolver pilha ao cliente
            _registar_erro("GET", urllib.parse.urlsplit(self.path).path, traceback.format_exc())
            self._enviar_erro(500, "erro-interno", "Erro inesperado do servidor local. Nada foi enviado para a impressora.")

    # ---- POST -----------------------------------------------------------
    def do_POST(self):  # noqa: N802
        try:
            u = urllib.parse.urlsplit(self.path)
            rota = urllib.parse.unquote(u.path)
            if rota == "/api/despertar":
                if not self._post_guardas(descoberta=True):
                    return
                self._ler_json()
                try:
                    from .navegador import abrir_janela
                    janela = abrir_janela(self.app.url_arranque)
                except Exception:
                    janela = {"ok": False}
                ok = isinstance(janela, dict) and bool(janela.get("ok"))
                if not ok:
                    self._enviar_json(503, {
                        "ok": False,
                        "erro": {"codigo": "janela-nao-reaberta",
                                 "mensagem": "Não foi possível reabrir a janela do PrintPilot."},
                    })
                    return
                self._enviar_json(200, {"ok": True, "janela": {
                    "ok": True, "reutilizada": bool(janela.get("reutilizada")),
                    "motor": str(janela.get("motor") or ""),
                }})
                return
            if not self._post_guardas():
                return
            if rota == "/api/carregar":
                self._carregar(u.query); return
            if rota == "/api/definicoes/importar":
                dados = self._ler_json(max_bytes=_MAX_JSON_DEFINICOES)
            else:
                dados = self._ler_json()
            if rota == "/api/slots":
                self._enviar_json(200, {"ok": True, "slots": servico.guardar_slots(dados)}); return
            if rota == "/api/regras":
                self._enviar_json(200, {"ok": True, **servico.guardar_regras_texto(dados.get("texto", ""))}); return
            if rota == "/api/calibracoes":
                self._enviar_json(200, {"ok": True, "calibracao": servico.guardar_calibracao_api(dados)}); return
            if rota == "/api/calibracoes/remover":
                self._enviar_json(200, {"ok": True, "resultado": servico.remover_calibracao(str(dados.get("id") or ""))}); return
            if rota == "/api/ia/config":
                self._enviar_json(200, {"ok": True, "config": servico.guardar_config(dados)}); return
            if rota == "/api/ia/testar":
                self._enviar_json(200, {"ok": True, "resultado": servico.testar_ia(dados)}); return
            if rota == "/api/assistente":
                self._enviar_json(200, {"ok": True, **servico.guardar_assistente(dados)}); return
            if rota == "/api/aparencia":
                self._enviar_json(200, {"ok": True, **servico.guardar_aparencia(dados)}); return
            if rota == "/api/definicoes/exportar":
                self._enviar_json(200, {"ok": True, **servico.exportar_definicoes_api(dados)}); return
            if rota == "/api/definicoes/importar":
                self._enviar_json(200, {"ok": True, **servico.importar_definicoes_api(dados)}); return
            if rota == "/api/abrir-pasta":
                self._enviar_json(200, {"ok": True, **servico.abrir_pasta_api(dados)}); return
            if rota == "/api/atualizacoes/descarregar":
                # Descarga opt-in do pacote certo para o sistema atual, com
                # validação obrigatória do SHA-256 contra o SHA256SUMS.txt da
                # Release. A pasta de destino é escolhida pelo utilizador.
                from motor import atualizacoes
                pem = None
                if isinstance(dados, dict) and str(dados.get("pasta") or "").strip():
                    pem = str(dados.get("pasta")).strip()
                try:
                    res = atualizacoes.descarregar_atualizacao(destino=pem)
                except Exception:
                    res = {"ok": False, "mensagem": "Não foi possível descarregar a atualização agora."}
                self._enviar_json(200, {"ok": True, "resultado": res}); return
            if rota == "/api/atualizacoes/ao-iniciar":
                from servidor import assistente as _assist
                try:
                    ativar = bool(dados.get("ativar", True)) if isinstance(dados, dict) else True
                    _assist.guardar({"verificar_atualizacoes": ativar})
                    self._enviar_json(200, {"ok": True, "verificar_atualizacoes": ativar})
                except Exception:
                    self._enviar_json(200, {"ok": False, "mensagem": "Não foi possível guardar a preferência."})
                return
            if rota == "/api/diagnostico/exportar":
                from motor import diagnostico
                try:
                    # 0.9.2: o destino é sempre a pasta interna do programa
                    # (<dados>/diagnosticos). Ignora qualquer caminho vindo do
                    # cliente e nunca escreve em Downloads/Transferências.
                    res = diagnostico.exportar_diagnostico()
                except Exception:
                    res = {"ok": False, "mensagem": "Não foi possível exportar o diagnóstico."}
                self._enviar_json(200, {"ok": True, **res}); return
            if rota == "/api/ligacoes":
                res, est = ligacoes.executar(str(dados.get("harness") or ""), str(dados.get("acao") or ""), dados.get("confirmar") is True)
                self._enviar_json(200, {"ok": True, "resultado": res, "estado": est}); return
            if rota.startswith("/api/pendentes/"):
                pid = rota[len("/api/pendentes/"):]
                self._enviar_json(200, {"ok": True, "pedido": pendentes.decidir(str(pid), str(dados.get("decisao") or ""))}); return
            if rota == "/api/analisar":
                self._enviar_json(200, {"ok": True, "analise": servico.analisar_trabalho(
                    str(dados.get("trabalho_id") or ""), str(dados.get("bico_mm") or "0.4"), str(dados.get("objetivo") or "equilibrado"))}); return
            if rota == "/api/propor":
                self._enviar_json(200, {"ok": True, "plano": servico.propor_trabalho(
                    str(dados.get("trabalho_id") or ""), str(dados.get("bico_mm") or "0.4"),
                    str(dados.get("objetivo") or "equilibrado"), bool(dados.get("usar_ia", True)),
                    impressora=dados.get("impressora"),
                    tipo_peca=dados.get("tipo_peca"),
                    nota_utilizador=dados.get("nota_utilizador"))}); return
            if rota == "/api/aplicar":
                self._enviar_json(200, {"ok": True, **servico.aplicar_plano(
                    str(dados.get("plano_id") or ""), dados.get("confirmado") is True, str(dados.get("sha256_plano") or ""),
                    dados.get("correcoes") if isinstance(dados.get("correcoes"), dict) else None,
                    dados.get("remocoes") if isinstance(dados.get("remocoes"), dict) else None,
                    dados.get("operacoes") if isinstance(dados.get("operacoes"), dict) else None,
                    dados.get("reorganizar"),
                    dados.get("otimizador") if isinstance(dados.get("otimizador"), (dict, list)) else None)}); return
            if rota == "/api/validar":
                self._enviar_json(200, {"ok": True, **servico.validar_plano(str(dados.get("plano_id") or ""))}); return
            if rota == "/api/abrir":
                self._enviar_json(200, {"ok": True, **servico.abrir_plano_api(str(dados.get("plano_id") or ""))}); return
            if rota == "/api/suportes/diagnosticar":
                res = divisao_servico.diagnosticar_trabalho(
                    str(dados.get("trabalho_id") or ""), str(dados.get("bico_mm") or "0.4"),
                    str(dados.get("objetivo") or "funcional"),
                    _numero_rota(dados, "angulo_suporte_graus", 45), dados.get("impressora"))
                self._enviar_json(200, {"ok": True, "diagnostico": res}); return
            if rota == "/api/suportes/comparar":
                res = divisao_servico.comparar_trabalho(
                    str(dados.get("trabalho_id") or ""), str(dados.get("bico_mm") or "0.4"),
                    str(dados.get("objetivo") or "funcional"),
                    orientacoes=dados.get("orientacoes") if isinstance(dados.get("orientacoes"), list) else None,
                    variantes=dados.get("variantes") if isinstance(dados.get("variantes"), list) else None,
                    max_orientacoes=_numero_rota(dados, "max_orientacoes", 2, inteiro=True),
                    angulo_suporte_graus=_numero_rota(dados, "angulo_suporte_graus", 45),
                    impressora=dados.get("impressora"))
                self._enviar_json(200, {"ok": True, "comparacao": res}); return
            if rota == "/api/divisao/planear":
                self._enviar_json(200, {"ok": True, "divisao": divisao_servico.planear(dados)}); return
            if rota == "/api/divisao/aplicar":
                self._enviar_json(200, {"ok": True, **divisao_servico.aplicar_divisao(dados)}); return
            if rota == "/api/divisao/validar":
                self._enviar_json(200, {"ok": True, **divisao_servico.validar_divisao(dados)}); return
            if rota == "/api/divisao/abrir":
                self._enviar_json(200, {"ok": True, **divisao_servico.abrir_parte(dados)}); return
            if rota == "/api/predefinicoes":
                self._enviar_json(200, {"ok": True, **servico.guardar_predefinicao(dados)}); return
            if rota == "/api/predefinicoes/atualizar":
                self._enviar_json(200, {"ok": True, **servico.atualizar_predefinicao(dados)}); return
            if rota == "/api/predefinicoes/remover":
                self._enviar_json(200, {"ok": True, **servico.remover_predefinicao(dados.get("id"))}); return
            if rota == "/api/predefinicoes/aplicar":
                self._enviar_json(200, {"ok": True, **servico.aplicar_predefinicao(dados.get("id"))}); return
            if rota == "/api/lotes/criar":
                self._enviar_json(200, {"ok": True, **servico.criar_lote(dados)}); return
            if rota == "/api/lotes/executar":
                self._enviar_json(200, {"ok": True, **servico.executar_lote(dados.get("lote_id"))}); return
            if rota.startswith("/api/lotes/"):
                resto = rota[len("/api/lotes/"):]
                if "/" in resto:
                    lid, acao = resto.split("/", 1)
                    if acao == "continuar-sem-reparar":
                        item_id = dados.get("item_id") if "item_id" in dados else dados.get("id")
                        self._enviar_json(200, {"ok": True, **servico.continuar_sem_reparar_lote(lid, item_id)}); return
                    if acao == "cancelar":
                        self._enviar_json(200, {"ok": True, **servico.cancelar_lote(lid)}); return
                    if acao == "limpar":
                        self._enviar_json(200, {"ok": True, **servico.limpar_lote(lid)}); return
                self._enviar_erro(404, "rota-desconhecida", "Rota desconhecida."); return
            if rota == "/api/presets":
                self._enviar_json(200, {"ok": True, **servico.guardar_preset_trabalho(dados)}); return
            if rota == "/api/presets/remover":
                self._enviar_json(200, {"ok": True, **servico.remover_preset_trabalho(
                    str(dados.get("id") or ""), dados.get("revisao"), dados.get("sha256"))}); return
            if rota == "/api/lote/propor":
                self._enviar_json(200, {"ok": True, "lote": servico.propor_lote(
                    dados.get("trabalho_ids"), str(dados.get("bico_mm") or "0.4"),
                    str(dados.get("objetivo") or "equilibrado"), bool(dados.get("usar_ia", False)),
                    dados.get("impressora"),
                    tipo_peca=dados.get("tipo_peca"),
                    nota_utilizador=dados.get("nota_utilizador"))}); return
            if rota == "/api/ia/rejeitar":
                chaves = dados.get("chaves") if isinstance(dados.get("chaves"), list) else None
                self._enviar_json(200, {"ok": True, **servico.rejeitar_sugestoes_ia(
                    str(dados.get("plano_id") or ""), chaves)}); return
            if rota == "/api/migracao/backup":
                self._enviar_json(200, {"ok": True, "backup": servico.backup_migracao(str(dados.get("motivo") or "manual"))}); return
            if rota == "/api/migracao/rollback":
                self._enviar_json(200, {"ok": True, **servico.rollback_migracao(
                    dados.get("confirmado") is True, dados.get("backup") if isinstance(dados.get("backup"), str) else None)}); return
            if rota == "/api/sair":
                self._enviar_json(200, {"ok": True, "mensagem": "Servidor local a encerrar. Podes fechar o separador."})
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return
            self._enviar_erro(404, "rota-desconhecida", "Rota desconhecida.")
        except ErroPreparacao as e:
            self._erro_preparacao(e)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:
            _registar_erro("POST", urllib.parse.urlsplit(self.path).path, traceback.format_exc())
            self._enviar_erro(500, "erro-interno", "Erro inesperado do servidor local. Nada foi enviado para a impressora.")

    def _carregar(self, query: str) -> None:
        q = urllib.parse.parse_qs(query)
        nome_bruto = (q.get("nome") or [""])[0]
        try:
            nome = servico.nome_ficheiro_seguro(nome_bruto)
        except ErroPreparacao as e:
            self._erro_preparacao(e); return
        try:
            tamanho = int(self.headers.get("Content-Length") or "-1")
        except ValueError:
            tamanho = -1
        if tamanho <= 0:
            self._enviar_erro(411, "tamanho-em-falta", "O carregamento precisa de Content-Length e de um ficheiro não vazio.")
            return
        if tamanho > MAX_FICHEIRO:
            self._enviar_erro(413, "ficheiro-gigante", f"O ficheiro excede o limite de {MAX_FICHEIRO} bytes.")
            return
        tid, pasta = servico.novo_trabalho_dir()
        destino = pasta / nome
        restante = tamanho
        try:
            with destino.open("wb") as f:
                while restante > 0:
                    bloco = self.rfile.read(min(1024 * 1024, restante))
                    if not bloco:
                        raise ErroPreparacao("carregamento-incompleto", "O carregamento do ficheiro ficou incompleto. Tenta de novo.")
                    f.write(bloco)
                    restante -= len(bloco)
            info = servico.obter_trabalho(tid)
            self._enviar_json(200, {"ok": True, "trabalho": {"trabalho_id": info["trabalho_id"], "nome": info["nome"], "tamanho_bytes": info["tamanho_bytes"]}})
        except ErroPreparacao:
            try:
                destino.unlink(missing_ok=True); pasta.rmdir()
            except OSError:
                pass
            self._enviar_erro(400, "carregamento-incompleto", "O carregamento do ficheiro ficou incompleto. Tenta de novo.")
        except OSError:
            try:
                destino.unlink(missing_ok=True)
            except OSError:
                pass
            self._enviar_erro(500, "carregamento-falhou", "Não foi possível guardar a cópia de trabalho do ficheiro.")


class ServidorLocal:
    def __init__(self, port: int = 0, abrir_browser: bool = True):
        migrar_dados()
        self.token = secrets.token_urlsafe(32)
        self.token_descoberta = secrets.token_urlsafe(32)
        self.pasta_web = WEB_DIR
        self.httpd = AplicacaoHTTP(("127.0.0.1", int(port)), Handler, self.token, self.pasta_web,
                                   token_descoberta=self.token_descoberta)
        self.porta = self.httpd.porta
        self.abrir_browser = abrir_browser
        self.thread: threading.Thread | None = None
        self.janela: dict | None = None
        self.url = f"http://127.0.0.1:{self.porta}/"
        self.url_arranque = f"{self.url}?token={self.token}"
        self.httpd.url_arranque = self.url_arranque
        try:
            from . import servico as _servico
            _servico._SESSAO_HTTP_ATUAL.update({
                "url_arranque": self.url_arranque, "porta": self.porta, "token": self.token,
            })
        except Exception:
            pass

    def iniciar(self, abrir: bool | None = None) -> None:
        self.thread = threading.Thread(target=self.httpd.serve_forever, name="preparar3mf-http", daemon=True)
        self.thread.start()
        # Garante que o servidor já aceita ligações antes de o browser abrir:
        # uma ligação TCP de teste a 127.0.0.1 na porta efetiva (sem pedido HTTP
        # e sem token). Evita a janela abrir antes de o socket estar a escutar.
        try:
            import socket
            limite = time.monotonic() + 5.0
            while time.monotonic() < limite:
                if self.thread is not None and not self.thread.is_alive():
                    break
                s = None
                try:
                    s = socket.create_connection(("127.0.0.1", int(self.porta)), timeout=0.25)
                    break
                except OSError:
                    time.sleep(0.05)
                finally:
                    if s is not None:
                        try:
                            s.close()
                        except OSError:
                            pass
        except Exception:
            pass
        deve_abrir = self.abrir_browser if abrir is None else abrir
        if deve_abrir:
            try:
                from .navegador import abrir_janela
                self.janela = abrir_janela(self.url_arranque)
            except Exception:
                pass

    def esperar(self) -> None:
        try:
            self.thread.join() if self.thread else None
        except KeyboardInterrupt:
            self.httpd.shutdown()
        finally:
            self.httpd.server_close()

    def parar(self, timeout: float = 5.0) -> None:
        """Encerra o servidor local de forma idempotente (usado pela janela)."""
        fio = self.thread
        if fio is not None and fio.is_alive():
            try:
                self.httpd.shutdown()
            except Exception:
                pass
            try:
                fio.join(timeout)
            except Exception:
                pass
        try:
            self.httpd.server_close()
        except Exception:
            pass
        try:
            from . import servico as _servico
            if int(_servico._SESSAO_HTTP_ATUAL.get("porta") or 0) == int(self.porta):
                _servico._SESSAO_HTTP_ATUAL.clear()
        except Exception:
            pass
