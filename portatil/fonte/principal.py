"""Entrada do PrintPilot 0.9.2 (janela + servidor local).

Duplo clique: garante os dados ao lado do programa, migra os dados antigos na
primeira abertura, arranca o servidor em 127.0.0.1 e abre a janela no browser
do sistema com um perfil isolado em ``dados/navegador``. Não abre o Slicer, não
fatia ao arrancar e nunca envia nada para a impressora.
"""

from __future__ import annotations

import argparse
import locale
import os
import sys
import tempfile
import time
from pathlib import Path


def _erro_arranque(msg: str, log_msg: str | None = None) -> None:
    """Mostra o erro de arranque de forma legível (nunca deixa janela cinzenta).

    Em Windows mostra uma caixa de mensagem, mesmo sem consola; em qualquer
    sistema guarda ainda o texto em ``dados/logs/arranque.log`` (se gravável)
    e no stderr. ``log_msg`` permite gravar no log uma versão sem o token de
    sessão (o URL da caixa pode conter o token para o utilizador o abrir).
    """
    try:
        from motor.caminhos import dados_dir
        pasta = dados_dir() / "logs"
        pasta.mkdir(parents=True, exist_ok=True)
        with (pasta / "arranque.log").open("a", encoding="utf-8") as f:
            f.write("ERRO DE ARRANQUE: " + str(log_msg if log_msg is not None else msg) + "\n")
    except Exception:
        pass
    try:
        if os.name == "nt" and (getattr(sys, "frozen", False) or not sys.stderr):
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, msg, "PrintPilot", 0x10)
            return
    except Exception:
        pass
    try:
        print(msg, file=sys.stderr)
    except Exception:
        pass


_NIVEL_INTEGRIDADE = None


def _nivel_integridade() -> str:
    """Nível de integridade do processo atual: 'low', 'medium', 'high' ou ''.

    Usa ``whoami /groups`` (leitura apenas) para não depender de ctypes. Resultado
    em cache por processo. Em sistemas não-Windows devolve ''.
    """
    global _NIVEL_INTEGRIDADE
    if os.name != "nt":
        return ""
    if _NIVEL_INTEGRIDADE is not None:
        return _NIVEL_INTEGRIDADE
    nivel = ""
    try:
        import subprocess
        r = subprocess.run(["whoami", "/groups"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        txt = ((r.stdout or "") + "\n" + (r.stderr or "")).lower()
        if "low mandatory level" in txt:
            nivel = "low"
        elif "high mandatory level" in txt or "system mandatory level" in txt:
            nivel = "high"
        elif "medium mandatory level" in txt:
            nivel = "medium"
    except Exception:
        nivel = ""
    _NIVEL_INTEGRIDADE = nivel
    return nivel


def _idioma_arranque() -> str:
    """Escolhe pt/en/fr para a caixa de arranque, sem depender da página.

    Usa primeiro variáveis de ambiente explícitas (``PREPARAR3MF_IDIOMA``,
    ``LANGUAGE``/``LC_*``/``LANG``), depois o idioma da interface do Windows
    e, em último caso, o locale do processo. Por omissão: português.
    """
    for nome in ("PREPARAR3MF_IDIOMA", "LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = (os.environ.get(nome) or "").strip().lower()
        if v.startswith("pt"):
            return "pt"
        if v.startswith("en"):
            return "en"
        if v.startswith("fr"):
            return "fr"
    if os.name == "nt":
        try:
            import ctypes
            lang = int(ctypes.windll.kernel32.GetUserDefaultUILanguage())
            primario = lang & 0x3FF
            if primario == 0x16:
                return "pt"
            if primario == 0x09:
                return "en"
            if primario == 0x0C:
                return "fr"
        except Exception:
            pass
    try:
        loc = (locale.getdefaultlocale()[0] or "").lower()
        if loc.startswith("pt"):
            return "pt"
        if loc.startswith("en"):
            return "en"
        if loc.startswith("fr"):
            return "fr"
    except Exception:
        pass
    return "pt"


_MENSAGENS_JANELA = {
    "pt": (
        "O servidor local está pronto, mas não consegui abrir a janela do browser.\n\n"
        "Abre este endereço no Edge, Chrome ou Firefox (podes copiá-lo):\n"
        "{url}\n\n"
        "{detalhe}"
        "{nota}"
        "O servidor fica ativo até usares «Sair» na página."
    ),
    "en": (
        "The local server is ready, but I could not open the browser window.\n\n"
        "Open this address in Edge, Chrome or Firefox (you can copy it):\n"
        "{url}\n\n"
        "{detalhe}"
        "{nota}"
        "The server stays active until you use \u00abQuit\u00bb on the page."
    ),
    "fr": (
        "Le serveur local est prêt, mais je n'ai pas pu ouvrir la fenêtre du navigateur.\n\n"
        "Ouvre cette adresse dans Edge, Chrome ou Firefox (tu peux la copier) :\n"
        "{url}\n\n"
        "{detalhe}"
        "{nota}"
        "Le serveur reste actif jusqu'à ce que tu utilises \u00abQuitter\u00bb sur la page."
    ),
}

_NOTA_INTEGRIDADE_LOW = {
    "pt": ("Nota: o PrintPilot.exe está a correr a partir de uma pasta com permissões "
           "restritas (integridade baixa). Para a janela abrir sem esta limitação, extrai o ZIP "
           "para uma pasta normal (por exemplo Ambiente de Trabalho ou Transferências) e abre aí "
           "o PrintPilot.exe."),
    "en": ("Note: PrintPilot.exe is running from a folder with restricted permissions (low "
           "integrity). To open the window without this limitation, extract the ZIP to a normal "
           "folder (for example Desktop or Downloads) and run PrintPilot.exe from there."),
    "fr": ("Note : PrintPilot.exe s'exécute depuis un dossier aux permissions restreintes "
           "(intégrité basse). Pour que la fenêtre s'ouvre sans cette limitation, extrais le ZIP "
           "dans un dossier normal (par exemple Bureau ou Téléchargements) et ouvre-y "
           "PrintPilot.exe."),
}


def _mensagem_janela_nao_aberta(url: str, detalhe: str = "", idioma: str | None = None,
                                integridade_baixa: bool | None = None) -> str:
    """Mensagem calma com o URL local completo, em PT/EN/FR.

    Nunca manda procurar o URL em «Avançado > Dados» (essa página não está
    acessível quando a janela não abriu); mostra o endereço diretamente. Se o
    processo estiver em integridade baixa (pasta restrita), acrescenta uma nota
    curta a sugerir extrair o ZIP para uma pasta normal.
    """
    idi = idioma if idioma in _MENSAGENS_JANELA else _idioma_arranque()
    det = str(detalhe or "").strip()
    bloco = ("Detalhe: " + det[:300] + "\n\n") if det else ""
    if idi == "en":
        bloco = ("Detail: " + det[:300] + "\n\n") if det else ""
    elif idi == "fr":
        bloco = ("Détail : " + det[:300] + "\n\n") if det else ""
    if integridade_baixa is None:
        try:
            integridade_baixa = _nivel_integridade() == "low"
        except Exception:
            integridade_baixa = False
    nota = ((_NOTA_INTEGRIDADE_LOW[idi] + "\n\n") if integridade_baixa else "")
    return _MENSAGENS_JANELA[idi].format(url=str(url or ""), detalhe=bloco, nota=nota)


def _gravar_url_file(caminho: str, url: str) -> Path:
    """Grava o URL de arranque (contém token) de forma atómica.

    O URL é escrito num temporário na mesma pasta, sincronizado, com permissões
    0600 em POSIX, e só depois substitui o destino com ``os.replace``. No
    Windows ``os.chmod`` não restringe ACLs: a confidencialidade do ficheiro
    depende da ACL da pasta indicada pelo utilizador (por omissão, a pasta de
    dados ao lado do executável). O ficheiro nunca é criado por omissão e deve
    ser apagado depois de ser usado.
    """
    uf = Path(caminho).expanduser().resolve()
    uf.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=uf.name + ".", suffix=".tmp", dir=str(uf.parent))
    tmp_path = Path(tmp)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write((url or "") + "\n")
            f.flush()
            os.fsync(f.fileno())
        if os.name != "nt":
            os.chmod(tmp_path, 0o600)
        os.replace(tmp_path, uf)
        if os.name != "nt":
            try:
                os.chmod(uf, 0o600)
            except OSError:
                pass
    except Exception:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        raise
    return uf


def _token_sessao(s) -> str:
    """Token que identifica esta instância em ``sessao.json`` (descoberta)."""
    return str(getattr(s, "token_descoberta", "") or getattr(s, "token", "") or "")


def _esperar_servidor_pronto(srv, timeout: float = 6.0) -> bool:
    """Confirma que o servidor HTTP responde (saúde leve) antes de abrir a janela.

    Uma ligação TCP aceite não chega: o handler pode ainda não estar ativo.
    Usa ``GET /api/saude?leve=1`` com o token de descoberta (nunca o de
    confirmação) e espera até ``timeout`` segundos. Em falha devolve False e o
    arranque continua (a janela tenta de novo, o frontend tem retry curto).
    """
    import http.client
    from urllib.parse import quote

    token = str(getattr(srv, "token_descoberta", "") or "")
    porta = int(getattr(srv, "porta", 0) or 0)
    if not token or porta <= 0:
        return True
    limite = time.monotonic() + max(0.1, float(timeout))
    while time.monotonic() < limite:
        c = None
        try:
            c = http.client.HTTPConnection("127.0.0.1", porta, timeout=0.75)
            c.request("GET", "/api/saude?leve=1", headers={
                "Cookie": "p3mf_token=" + quote(token, safe=""),
                "X-Preparar3mf": "1",
                "Origin": f"http://127.0.0.1:{porta}",
            })
            r = c.getresponse()
            r.read(4096)
            if r.status == 200:
                return True
        except (OSError, ValueError, http.client.HTTPException):
            pass
        finally:
            if c is not None:
                try:
                    c.close()
                except OSError:
                    pass
        time.sleep(0.08)
    return False


def _despertar_servidor(porta: int, token: str, timeout: float = 30.0) -> dict:
    """Pede ao servidor vivo que reabra a janela (sem token de confirmação)."""
    import http.client
    import json
    from urllib.parse import quote

    c = None
    try:
        c = http.client.HTTPConnection("127.0.0.1", int(porta), timeout=timeout)
        c.request("POST", "/api/despertar", body=b"{}", headers={
            "Content-Type": "application/json",
            "Cookie": "p3mf_token=" + quote(token, safe=""),
            "X-Preparar3mf": "1",
            "Origin": f"http://127.0.0.1:{int(porta)}",
        })
        r = c.getresponse()
        corpo = r.read(1024 * 1024)
        if r.status != 200:
            return {"ok": False, "status": r.status}
        obj = json.loads(corpo.decode("utf-8"))
        if not isinstance(obj, dict) or not obj.get("ok"):
            return {"ok": False, "status": r.status}
        return {"ok": True, **obj}
    except (OSError, ValueError, http.client.HTTPException):
        return {"ok": False}
    finally:
        if c is not None:
            try:
                c.close()
            except OSError:
                pass


def _esperar_com_janela(srv, janela: dict, navegador_mod, url: str = "") -> None:
    """Mantém o servidor enquanto a janela do browser existir.

    Se a janela for fechada (ou o browser desaparecer), encerra o servidor
    local para não deixar um processo órfão no Gestor de Tarefas. Em Linux,
    quando o browser dedicado foi lançado com perfil isolado, a janela é
    acompanhada pelo processo/browser desse perfil (à semelhança do Windows);
    se o browser se tiver destacado ou delegado a uma instância existente,
    o fallback é o PID devolvido pelo lançamento. Quando o browser não
    devolve PID nem perfil (ex.: fallback do sistema), mantém o comportamento
    antigo de esperar apenas pelo servidor.
    """
    try:
        pid = int(janela.get("pid") or 0) if isinstance(janela, dict) else 0
    except (TypeError, ValueError):
        pid = 0
    perfil = str(janela.get("perfil") or "") if isinstance(janela, dict) else ""
    exe = str(janela.get("exe") or "") if isinstance(janela, dict) else ""
    usar_perfil = bool(perfil and exe and hasattr(navegador_mod, "janela_da_app_visivel"))
    if pid <= 0 and not usar_perfil:
        srv.esperar()
        return
    try:
        while True:
            fio = getattr(srv, "thread", None)
            if fio is not None and not fio.is_alive():
                break
            try:
                if usar_perfil:
                    viva = navegador_mod.janela_da_app_visivel(perfil, exe, url, pid)
                else:
                    viva = navegador_mod.janela_visivel(pid)
                if not viva:
                    break
            except Exception:
                # Se não for possível consultar a janela, continua a servir em
                # vez de encerrar por engano.
                time.sleep(0.5)
                continue
            time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            srv.parar()
        except Exception:
            pass
        try:
            if not usar_perfil and pid > 0:
                navegador_mod.encerrar_browser(pid, espera=1.5, perfil=perfil or None)
        except TypeError:
            try:
                if not usar_perfil and pid > 0:
                    navegador_mod.encerrar_browser(pid, espera=1.5)
            except Exception:
                pass
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="PrintPilot", description="PrintPilot/STL para impressoras Anycubic compatíveis (por omissão Kobra S1 Max + ACE 2 Pro)")
    parser.add_argument("--port", type=int, default=0, help="Porta local (0 = escolher uma livre)")
    parser.add_argument("--sem-browser", action="store_true", help="Não abrir a janela automática (mostra o URL; testes/diagnóstico)")
    parser.add_argument("--sem-reutilizar", action="store_true", help="Criar um servidor novo mesmo que já exista uma janela aberta")
    parser.add_argument("--dados", default="", help="Pasta de dados alternativa (por omissão, dados ao lado do executável)")
    parser.add_argument("--migrar-de", default="", help="Pasta de dados antiga a migrar se a pasta nova estiver vazia")
    parser.add_argument("--forcar-migracao", action="store_true", help="Substituir a configuração da pasta nova pelos dados da origem indicada")
    parser.add_argument("--url-file", default="", help="Só para testes/diagnóstico: gravar o URL de arranque (contém token) num ficheiro indicado")
    parser.add_argument("--versao", action="store_true", help="Mostrar versão")
    args = parser.parse_args(argv)

    if args.dados:
        os.environ["PREPARAR3MF_DADOS"] = str(Path(args.dados).expanduser().resolve())
    rooth = Path(__file__).resolve().parent
    if str(rooth) not in sys.path:
        sys.path.insert(0, str(rooth))

    # OPS-02: a consulta de versão é só leitura — nada de dados, tmp ou locks.
    if args.versao:
        from motor import VERSAO
        print(f"PrintPilot {VERSAO}")
        return 0

    try:
        # Migração de rebrand 0.9.0 (Preparar3MF -> PrintPilot): tem de correr
        # antes de configurar_temporarios(), que cria a pasta nova. Nunca
        # altera a pasta antiga e nunca impede o arranque.
        try:
            from motor.caminhos import migrar_dados_legados
            _mig_rebrand = migrar_dados_legados()
            if isinstance(_mig_rebrand, dict) and _mig_rebrand.get("migrada"):
                try:
                    from pathlib import Path as _P
                    _log_dir = _P(str(_mig_rebrand.get("destino") or "")) / "logs"
                    _log_dir.mkdir(parents=True, exist_ok=True)
                    with (_log_dir / "arranque.log").open("a", encoding="utf-8") as _f:
                        _f.write(
                            "migracao-rebrand: origem=" + str(_mig_rebrand.get("origem"))
                            + " destino=" + str(_mig_rebrand.get("destino"))
                            + " modo=" + str(_mig_rebrand.get("modo"))
                            + " ficheiros=" + str(_mig_rebrand.get("ficheiros")) + "\n")
                except OSError:
                    pass
        except Exception:
            _mig_rebrand = None
        # Redireciona temporários para dados/tmp o mais cedo possível.
        # Qualquer falha aqui tem de ser mostrada, não deixar uma janela cinzenta.
        from motor.caminhos import configurar_temporarios, dados_dir
        configurar_temporarios()
    except Exception as e:
        _erro_arranque(
            "Não foi possível preparar a pasta de trabalho temporária do PrintPilot "
            "(a pasta de dados não é gravável pelo utilizador). "
            "Copia o programa para uma pasta com escrita (por exemplo Documentos) ou "
            "abre-o como Administrador. Detalhe: " + f"{type(e).__name__}: {e}")
        return 1

    try:
        from servidor import assistente, navegador, pendentes, sessao
        from servidor.migracao import migrar_dados
        from servidor.http import ServidorLocal

        reutilizar = not args.sem_browser and not args.sem_reutilizar

        def _arrancar(escrever_sessao: bool):
            assistente.aplicar_ambiente()
            rel = migrar_dados(args.migrar_de or None, forcar=args.forcar_migracao)
            if rel.get("modo") == "migracao":
                try:
                    (dados_dir() / "logs").mkdir(parents=True, exist_ok=True)
                    with (dados_dir() / "logs" / "arranque.log").open("a", encoding="utf-8") as f:
                        f.write(f"migracao: origem={rel.get('origem')} tipo={rel.get('origem_tipo')} slots={rel.get('slots')} calibracoes={rel.get('calibracoes')} historico={bool((rel.get('historico') or {}).get('copiado'))}\n")
                except OSError:
                    pass
            pendentes.limpar_expirados()
            s = ServidorLocal(port=args.port, abrir_browser=False)
            s.iniciar(abrir=False)
            if escrever_sessao:
                tok = _token_sessao(s)
                if hasattr(sessao, "escrever_descoberta") and getattr(s, "token_descoberta", None):
                    sessao.escrever_descoberta(s.porta, s.token_descoberta)
                else:
                    # Compatibilidade com servidores simulados/fixtures antigos.
                    sessao.escrever(s.porta, tok)
            if args.url_file:
                # Pedido explícito de teste/diagnóstico. O ficheiro contém o token
                # de sessão; nunca é criado por omissão, nunca vai para logs e
                # deve ser apagado no fim.
                try:
                    _gravar_url_file(args.url_file, s.url_arranque)
                except Exception:
                    if escrever_sessao:
                        sessao.remover(porta=s.porta, token=_token_sessao(s), pid=os.getpid())
                    raise
            return s

        def _remover_sessao_obsoleta() -> None:
            # Remove só a sessão obsoleta que foi lida, nunca uma sessão nova
            # escrita entretanto por outra instância.
            stale = sessao.ler()
            if stale is not None:
                sessao.remover(porta=stale.get("porta"), token=sessao.token_descoberta(stale),
                               pid=stale.get("pid"))

        def _remover_sessao_do_servidor(s) -> None:
            # Só remove sessao.json se porta, token e PID forem os desta instância.
            try:
                with sessao.lock_instancia(timeout=5.0, descricao="encerramento da aplicação"):
                    sessao.remover(porta=s.porta, token=_token_sessao(s), pid=os.getpid())
            except Exception:
                sessao.remover(porta=s.porta, token=_token_sessao(s), pid=os.getpid())

        srv = None
        if not args.sem_browser:
            # CON-05: só uma instância normal decide/arranca/escreve sessao.json
            # de cada vez. O lock é libertado logo após o arranque/escrita.
            with sessao.lock_instancia(timeout=30.0):
                if reutilizar:
                    ativa = sessao.viva()
                    if ativa is not None:
                        if str(ativa.get("token") or ""):
                            # Sessão legada (schema 1): o ficheiro ainda tem o
                            # token de confirmação; reabre diretamente.
                            if args.url_file:
                                _gravar_url_file(args.url_file, sessao.url_arranque(ativa))
                            janela = navegador.abrir_janela(sessao.url_arranque(ativa))
                            ok = bool(janela.get("ok"))
                        else:
                            # Sessão atual: o token de confirmação está só na
                            # memória do servidor vivo; pedimos-lhe que reabra.
                            tok = sessao.token_descoberta(ativa)
                            res = _despertar_servidor(ativa.get("porta"), tok)
                            ok = bool(res.get("ok"))
                            if args.url_file:
                                _gravar_url_file(args.url_file, sessao.url(ativa))
                        if not ok:
                            _erro_arranque(
                                "Já existe uma janela do PrintPilot aberta, mas não consegui reabri-la.\n\n"
                                "Abre este endereço no browser: http://127.0.0.1:" + str(ativa.get("porta") or "") + "/\n"
                                "Se a janela antiga já não existir, fecha os processos do PrintPilot no Gestor de Tarefas e abre o programa outra vez.")
                            return 1
                        return 0
                    _remover_sessao_obsoleta()
                srv = _arrancar(True)
        else:
            srv = _arrancar(False)

        if args.sem_browser:
            print("PrintPilot — página local protegida (abre este URL no browser; contém o token de sessão):")
            print(srv.url_arranque)
            print("Ctrl+C ou o botão «Sair» na página encerram o servidor.")
            srv.esperar()
            return 0
        _esperar_servidor_pronto(srv)
        try:
            janela = navegador.abrir_janela(srv.url_arranque)
            if not janela.get("ok"):
                detalhe = str(janela.get("mensagem") or "")
                url_abrir = str(janela.get("url") or srv.url_arranque)
                idi = _idioma_arranque()
                baixa = _nivel_integridade() == "low"
                # A caixa mostra o URL completo (com token) para o utilizador o
                # abrir; o log guarda só o endereço base (sem token).
                _erro_arranque(
                    _mensagem_janela_nao_aberta(url_abrir, detalhe, idi, baixa),
                    log_msg=_mensagem_janela_nao_aberta(str(srv.url), detalhe, idi, baixa))
                # O servidor fica ativo: sem ele o URL mostrado seria inútil.
                # A página tem o botão «Sair» que encerra o servidor.
                try:
                    srv.esperar()
                except KeyboardInterrupt:
                    pass
                return 0
            _esperar_com_janela(srv, janela, navegador, srv.url_arranque)
            return 0
        finally:
            _remover_sessao_do_servidor(srv)
    except OSError as e:
        _erro_arranque(f"Não foi possível arrancar o servidor local: {e}")
        return 1
    except Exception as e:
        _erro_arranque(f"Erro ao arrancar o PrintPilot: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
