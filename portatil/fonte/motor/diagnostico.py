"""Exportação de diagnóstico para suporte (0.9.0 Fase 2; 0.9.2: pasta interna).

Gera UM ficheiro de texto (``PrintPilot-diagnostico-<data>.txt``) pronto a
enviar para reportar um bug. Inclui versão, sistema operativo, versão do
slicer detetado, resumo da impressora/perfil ativo e os últimos logs de
arranque/erro com traceback.

O relatório é gravado **exclusivamente** na pasta própria do programa,
``<dados>/diagnosticos/`` (dados configurados por ``PREPARAR3MF_DADOS`` ou
pasta do utilizador). Nunca é escrito nem descarregado automaticamente para a
pasta Downloads/Transferências do utilizador. A rotação mantém no máximo
``MAXIMO_DIAGNOSTICOS`` ficheiros (os mais recentes; um ficheiro pedido com
nome explícito nunca é apagado pela rotação).

Privacidade (sempre aplicada antes de gravar):
- remove tokens de sessão e chaves (token=..., cookie p3mf_token, Bearer, etc.);
- substitui o nome de utilizador do Windows/Linux nos caminhos por
  ``<utilizador>`` (``C:\\Users\\<utilizador>\\...`` e ``/home/<utilizador>/...``);
- nunca lê nem inclui ficheiros 3MF, modelos, slots, calibrações, chaves de IA
  ou outros dados pessoais: só metadados e logs.
"""

from __future__ import annotations

import os
import platform
import re
import shutil
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from motor import VERSAO
from motor.caminhos import dados_dir, logs_dir, temp_dir
from motor.ficheiro import escrever_texto_atomico

_PADROES_TOKEN = [
    (re.compile(r"(token=)[A-Za-z0-9._~+/\-=]+", re.I), r"\1<removido>"),
    (re.compile(r"(p3mf_token=)[^;\"'\s]+", re.I), r"\1<removido>"),
    (re.compile(r"(Cookie\s*:\s*[^\n]*?p3mf_token=)[^;\"'\s]+", re.I), r"\1<removido>"),
    (re.compile(r"(Authorization\s*:\s*(?:Bearer|Basic)\s+)[A-Za-z0-9._~+/\-=]+", re.I), r"\1<removido>"),
    (re.compile(r"(X-Token\s*:\s*)[A-Za-z0-9._~+/\-=]+", re.I), r"\1<removido>"),
    (re.compile(r"(Bearer\s+)[A-Za-z0-9._~+/\-=]{8,}", re.I), r"\1<removido>"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"), "<chave-removida>"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{6,}"), "<jwt-removido>"),
    (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)[^\s\"',;]+"), r"\1<removido>"),
]

# Escapes para o nome de utilizador: Windows (<letra>:\Users\<x>),
# Linux (/home/<x>), macOS (/Users/<x>).
_PADRAO_USER = [
    (re.compile(r"(?i)([A-Za-z]:[\\/]+Users[\\/]+)([^\\/\s\"'<>:;|]+)"), r"\1<utilizador>"),
    (re.compile(r"(?i)(\\\\[^\\/\s]+[\\/]+Users[\\/]+)([^\\/\s\"'<>:;|]+)"), r"\1<utilizador>"),
    (re.compile(r"(/home/)([^/\s\"'<>:;|]+)"), r"\1<utilizador>"),
    (re.compile(r"(/Users/)([^/\s\"'<>:;|]+)"), r"\1<utilizador>"),
]


def limpar_privacidade(texto: str) -> str:
    """Remove tokens/chaves e substitui nomes de utilizador nos caminhos."""
    s = str(texto or "")
    for rx, sub in _PADROES_TOKEN:
        s = rx.sub(sub, s)
    for rx, sub in _PADRAO_USER:
        s = rx.sub(sub, s)
    # Nome de utilizador solto (sem caminho), só quando aparece em campos nossos.
    try:
        nome = os.environ.get("USERNAME") or os.environ.get("USER") or ""
        if len(nome) >= 3 and nome.casefold() not in ("user", "users", "administrator", "root"):
            s = re.sub(r"(?i)(utilizador\s*[:=]\s*)" + re.escape(nome) + r"\b", r"\1<utilizador>", s)
    except Exception:
        pass
    return s


def _ultimas_linhas(p: Path, max_linhas: int = 200, max_bytes: int = 256 * 1024) -> str:
    try:
        if not p.is_file():
            return ""
        tamanho = p.stat().st_size
        with p.open("rb") as f:
            if tamanho > max_bytes:
                f.seek(tamanho - max_bytes)
            raw = f.read(max_bytes)
        texto = raw.decode("utf-8", "replace")
        linhas = texto.splitlines()
        return "\n".join(linhas[-max_linhas:])
    except OSError:
        return ""


def _resumo_sistema() -> dict:
    return {
        "sistema": platform.system() or os.name,
        "versao_so": platform.release() or "",
        "plataforma": platform.platform() or "",
        "arquitetura": platform.machine() or "",
        "python": platform.python_version(),
        "versao_app": VERSAO,
    }


def _resumo_slicer_impressora() -> dict:
    """Só metadados (sem chaves nem calibrações); nunca falha."""
    info = {"impressora": "", "impressora_id": "", "marca": "", "slicer": "",
            "slicer_versao": "", "slicer_instalado": False, "bico_mm": "", "perfil_id": ""}
    try:
        from servidor import assistente
        cfg = assistente.ler()
        info.update({
            "impressora": str(cfg.get("impressora") or ""),
            "impressora_id": str(cfg.get("impressora_id") or ""),
            "marca": str(cfg.get("marca") or ""),
            "slicer": str(cfg.get("slicer") or ""),
            "bico_mm": str(cfg.get("bico_mm") or ""),
            "perfil_id": str(cfg.get("perfil_id") or ""),
        })
    except Exception:
        pass
    try:
        from servidor import assistente
        # 0.9.0: a função de deteção chama-se ``detetar`` (com «e»). A versão
        # anterior chamava ``detectar`` (com «c»), que não existe; a exceção
        # era engolida e slicer_versao/slicer_instalado ficavam vazios.
        fn = getattr(assistente, "detetar", None) or getattr(assistente, "detectar", None)
        det = fn() if callable(fn) else {}
        st = det.get("slicer") if isinstance(det, dict) else {}
        if isinstance(st, dict):
            info["slicer"] = str(st.get("slicer_nome") or info.get("slicer") or "")
            info["slicer_versao"] = str(st.get("versao") or "")
            info["slicer_instalado"] = bool(st.get("slicer_instalado"))
            if not info["slicer_instalado"] and st.get("exe_existe"):
                info["slicer_instalado"] = True
            if not info["slicer_versao"]:
                try:
                    for marca_st in (det.get("slicers") or {}).values():
                        if (isinstance(marca_st, dict)
                                and str(marca_st.get("marca_id") or "") == str(det.get("marca_id") or "")):
                            info["slicer_versao"] = str(marca_st.get("versao") or "")
                            if not info["slicer_instalado"]:
                                info["slicer_instalado"] = bool(marca_st.get("slicer_instalado"))
                            break
                except Exception:
                    pass
    except Exception:
        pass
    return info


def recolher_diagnostico(*, logs_extra: list[Path] | None = None) -> str:
    """Devolve o texto do diagnóstico já limpo de privacidade."""
    sis = _resumo_sistema()
    sl = _resumo_slicer_impressora()
    agora = datetime.now().astimezone().isoformat(timespec="seconds")
    partes: list[str] = []
    partes.append("PrintPilot — diagnóstico para suporte")
    partes.append("=" * 46)
    partes.append(f"Gerado em: {agora}")
    partes.append(f"Versão do PrintPilot: {VERSAO}")
    partes.append("")
    partes.append("[Sistema]")
    for k, v in sis.items():
        partes.append(f"{k}: {v}")
    partes.append("")
    partes.append("[Impressora e slicer detetado]")
    for k, v in sl.items():
        partes.append(f"{k}: {v if v is not None else ''}")
    partes.append("")
    partes.append("[Nota de privacidade]")
    partes.append("Tokens e chaves removidos; nome de utilizador substituído por <utilizador> nos caminhos. "
                  "Não inclui ficheiros 3MF, modelos, slots, calibrações nem dados pessoais.")
    partes.append("")

    logs = []
    try:
        base_logs = logs_dir()
    except Exception:
        base_logs = None
    if base_logs is not None and base_logs.is_dir():
        for nome in ("arranque.log", "erros.log", "migracao-rebrand.log"):
            p = base_logs / nome
            if p.is_file():
                logs.append((nome, _ultimas_linhas(p)))
    for p in (logs_extra or []):
        try:
            if Path(p).is_file():
                logs.append((Path(p).name, _ultimas_linhas(Path(p))))
        except OSError:
            pass
    if not logs:
        partes.append("[Logs]")
        partes.append("Sem logs de arranque/erro disponíveis.")
    else:
        for nome, conteudo in logs:
            partes.append(f"[Log: {nome}]")
            partes.append(conteudo.strip() or "(vazio)")
            partes.append("")
    texto = "\n".join(partes) + "\n"
    return limpar_privacidade(texto)


MAXIMO_DIAGNOSTICOS = 10
_PREFIXO = "PrintPilot-diagnostico-"


def diagnosticos_dir() -> Path:
    """Pasta interna onde os relatórios de diagnóstico são guardados."""
    return (dados_dir() / "diagnosticos").resolve()


def _pasta_pessoal_do_utilizador(pasta: Path) -> bool:
    """Verdadeiro se ``pasta`` estiver em Downloads/Documents/Transferências reais.

    É a trava de segurança da 0.9.2: mesmo que alguma chamada peça um destino
    explícito, o diagnóstico nunca é escrito na pasta pessoal do utilizador
    (Downloads/Transferências/Documentos). Os testes usam pastas temporárias,
    que não caem aqui.
    """
    try:
        alvo = Path(pasta).expanduser().resolve()
        casa = Path.home().resolve()
    except OSError:
        return False
    protegidas = []
    for nome in ("Downloads", "Transferências", "Documents"):
        protegidas.append((casa / nome).resolve())
    for base in protegidas:
        try:
            alvo.relative_to(base)
            return True
        except ValueError:
            continue
    return False


def _rodar_diagnosticos(pasta: Path, manter: str | None = None) -> None:
    """Mantém apenas os ``MAXIMO_DIAGNOSTICOS`` relatórios mais recentes.

    Só toca em ficheiros ``PrintPilot-diagnostico-*.txt`` criados pelo próprio
    programa dentro da pasta interna. O ficheiro acabado de criar (``manter``)
    nunca é removido, mesmo que a pasta já tivesse mais do que o limite.
    """
    try:
        ficheiros = sorted(
            (p for p in pasta.glob(_PREFIXO + "*.txt") if p.is_file()),
            key=lambda p: (p.stat().st_mtime_ns, p.name), reverse=True,
        )
    except OSError:
        return
    protegidos = {Path(manter).name} if manter else set()
    removidos = 0
    for p in ficheiros:
        if p.name in protegidos:
            continue
        if len(ficheiros) - removidos <= MAXIMO_DIAGNOSTICOS:
            break
        try:
            p.unlink()
            removidos += 1
        except OSError:
            pass


def exportar_diagnostico(destino: str | Path | None = None, *, nome: str | None = None,
                         logs_extra: list[Path] | None = None) -> dict:
    """Grava o diagnóstico num único ficheiro .txt limpo dentro do programa.

    Sem destino (o caso normal, incluindo a rota HTTP e a UI): grava em
    ``<dados>/diagnosticos/`` — nunca em Downloads/Transferências do
    utilizador. ``destino`` explícito só é aceite para chamadas internas
    (testes/CLI) e tem de ser uma pasta ou um caminho ``.txt``. Nunca
    sobrescreve um ficheiro existente (acrescenta -2, -3, …). Depois de gravar
    aplica rotação: no máximo ``MAXIMO_DIAGNOSTICOS`` ficheiros na pasta
    (mantém os mais recentes). Devolve ``ok``, ``ficheiro``, ``nome``,
    ``pasta``, ``bytes`` e ``mensagem``.
    """
    texto = recolher_diagnostico(logs_extra=logs_extra)
    agora = datetime.now().strftime("%Y%m%d-%H%M%S")
    nome_base = nome or f"{_PREFIXO}{agora}.txt"
    if not nome_base.lower().endswith(".txt"):
        nome_base += ".txt"
    # O nome é sempre um nome simples dentro da pasta escolhida (nunca
    # permite escapar para fora da pasta de diagnósticos).
    nome_base = Path(nome_base).name
    if destino is None:
        pasta = diagnosticos_dir()
    else:
        d = Path(destino).expanduser()
        if d.suffix.lower() == ".txt":
            pasta = d.parent
            nome_base = d.name
        else:
            pasta = d
    # 0.9.2: o diagnóstico nunca é escrito em Downloads/Transferências/
    # Documentos do utilizador. A pasta normal é <dados>/diagnosticos; um
    # destino explícito fora dela tem de ser temporário/controlado.
    if _pasta_pessoal_do_utilizador(pasta) and Path(pasta).resolve() != diagnosticos_dir():
        return {"ok": False, "pasta": str(pasta),
                "mensagem": "O diagnóstico só é guardado na pasta interna do PrintPilot (dados/diagnosticos); nunca em Downloads/Transferências."}
    alvo = pasta / nome_base
    try:
        pasta.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        return {"ok": False, "mensagem": f"Não consegui criar a pasta do diagnóstico ({e})."}
    n = 2
    while alvo.exists():
        alvo = pasta / f"{Path(nome_base).stem}-{n}.txt"
        n += 1
    try:
        escrever_texto_atomico(alvo, texto, encoding="utf-8", newline="\n")
    except OSError as e:
        return {"ok": False, "mensagem": f"Não consegui gravar o diagnóstico ({e})."}
    _rodar_diagnosticos(pasta, manter=alvo.name)
    return {"ok": True, "ficheiro": str(alvo), "nome": alvo.name, "pasta": str(pasta),
            "bytes": len(texto.encode("utf-8")),
            "mensagem": "Diagnóstico exportado. O ficheiro está pronto a enviar para o suporte."}
