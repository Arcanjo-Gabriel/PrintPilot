"""Empacota o PrintPilot 0.9.2 para Windows portátil e Linux AppImage.

Uso (no sistema de destino, com PyInstaller + dependências de construção):
    python ferramentas/empacotar.py

Windows:
  portatil/Windows/PrintPilot/
    PrintPilot.exe          (GUI, sem consola)
    PrintPilot-MCP.exe      (consola, MCP por stdio)
    _internal/               runtime da GUI
    _internal_mcp/           runtime do MCP
    plugin-dsh/              cópia do plugin DSH (sem motor/dados; modelo
                             portátil sem caminhos absolutos de build)
    LEIA-ME.txt
  portatil/Windows/PrintPilot-0.9.2-Windows-x64.zip

Linux:
  portatil/Linux/PrintPilot-0.9.2-x86_64.AppImage
  portatil/Linux/PrintPilot-MCP + _internal_mcp/
  portatil/Linux/plugin-dsh/
  portatil/Linux/LEIA-ME-Linux.txt
  portatil/Linux/PrintPilot-0.9.2-Linux-x64.tar.gz

Os pacotes NÃO incluem dados, slots, calibrações, chaves, logs, planos nem
saídas. A pasta ``dados`` só nasce no primeiro arranque ao lado do programa.

No Linux, a construção do AppImage usa o runtime type 2 oficial atual (FUSE3)
e o appimagetool oficial. Podes indicar:
  APPIMAGETOOL=/caminho/appimagetool-x86_64.AppImage
  APPIMAGE_RUNTIME=/caminho/runtime-x86_64
ou usar os caminhos do laboratório em /opt/p3mf-lab/downloads.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PORTATIL = RAIZ.parent
SISTEMA = "Windows" if os.name == "nt" else "Linux"
NOME = "PrintPilot"
MCP = "PrintPilot-MCP"
CONTEUDO_GUI = "_internal"
CONTEUDO_MCP = "_internal_mcp"
SEP = ";" if os.name == "nt" else ":"
APPIMAGE_LAB = Path("/opt/p3mf-lab/downloads")


def _run(cmd: list[str], *, env: dict | None = None, timeout: int = 1800) -> None:
    print("+", " ".join(str(x) for x in cmd), flush=True)
    r = subprocess.run(cmd, env=env, timeout=timeout)
    if r.returncode != 0:
        raise SystemExit(f"Comando falhou ({r.returncode}): {' '.join(str(x) for x in cmd)}")


def _versao() -> str:
    sys.path.insert(0, str(RAIZ))
    from motor import VERSAO
    return VERSAO


def _limpar(p: Path) -> None:
    if p.exists():
        shutil.rmtree(p)


def _texto_plugin_config_portatil() -> str:
    # A cópia plugin-dsh do pacote é um modelo portátil: não grava caminhos da
    # máquina de build. A aplicação preenche command/cwd com o caminho real em
    # Avançado > Ligações > Ligar/Religar; o bundle canónico e o perfil deste
    # computador continuam a usar o caminho real.
    return (
        "# Ligação MCP do PrintPilot portátil.\n"
        "# Cópia portátil (modelo): não contém caminhos de nenhuma máquina.\n"
        "# O comando e o cwd são preenchidos pela aplicação em Avançado > Ligações >\n"
        "# Ligar/Religar, no computador onde o pacote for usado.\n"
        "- insert:\n"
        "    - id: preparar3mf-mcp\n"
        "      name: '@deepseek-ai/dsh-mcp-client'\n"
        "      config:\n"
        "        serverName: preparar3mf\n"
        "        transport: stdio\n"
        '        command: "__LIGAR_PARA_DEFINIR__"\n'
        "        args: []\n"
        '        cwd: ""\n'
        "        failOnStartupError: false\n"
        "        startupTimeoutMs: 15000\n"
        "        toolCallTimeoutMs: 900000\n"
        "        closeTimeoutMs: 5000\n"
    )


def _copiar_plugin(destino: Path) -> None:
    origem = RAIZ.parent.parent / "plugin"
    if not (origem / "package.json").is_file():
        raise SystemExit(f"A pasta do plugin DSH não existe: {origem}")
    dst = destino / "plugin-dsh"
    _limpar(dst)
    # HANDOFF.md é documentação interna com caminhos desta máquina; os pacotes
    # só levam os ficheiros públicos do plugin (metadados, READMEs, locale, ícone).
    shutil.copytree(origem, dst, ignore=shutil.ignore_patterns(
        "__pycache__", "*.pyc", "node_modules", "HANDOFF.md"
    ))
    (dst / "cordis.patch.yml").write_text(_texto_plugin_config_portatil(), encoding="utf-8")


def _flags_base_mcp() -> list[str]:
    # Não usar collect-all("mcp"): esse pacote inclui o CLI opcional (typer) e
    # pode falhar em ambientes de construção sem essas dependências. O servidor
    # stdio só precisa de mcp.server/shared e mcp_types.
    return [
        "--collect-submodules", "mcp.server",
        "--collect-submodules", "mcp.shared",
        "--collect-all", "mcp_types",
        "--hidden-import", "mcp.server.mcpserver",
        "--hidden-import", "mcp.server.stdio",
        "--collect-submodules", "motor",
        "--collect-submodules", "ponte_slicer",
        "--collect-submodules", "ia",
        "--collect-submodules", "servidor",
        "--hidden-import", "servidor.assistente",
        "--hidden-import", "servidor.escritas",
        "--hidden-import", "servidor.ligacoes",
        "--hidden-import", "servidor.pendentes",
        "--hidden-import", "servidor.sessao",
        "--hidden-import", "servidor.navegador",
        "--hidden-import", "servidor.migracao",
        "--hidden-import", "servidor.servico",
        "--hidden-import", "servidor.http",
    ]


def _flags_base_gui() -> list[str]:
    return [
        "--collect-submodules", "motor",
        "--collect-submodules", "ponte_slicer",
        "--collect-submodules", "ia",
        "--collect-submodules", "servidor",
        "--hidden-import", "servidor.assistente",
        "--hidden-import", "servidor.escritas",
        "--hidden-import", "servidor.ligacoes",
        "--hidden-import", "servidor.pendentes",
        "--hidden-import", "servidor.sessao",
        "--hidden-import", "servidor.navegador",
        "--hidden-import", "servidor.migracao",
        "--hidden-import", "servidor.servico",
        "--hidden-import", "servidor.http",
        "--exclude-module", "mcp",
        "--exclude-module", "mcp_types",
    ]


def _pyinstaller(nome: str, entrada: Path, dist: Path, work: Path, conteudo: str, console: bool, flags: list[str], icone: Path | None = None) -> None:
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir",
        "--name", nome, "--distpath", str(dist), "--workpath", str(work / nome),
        "--specpath", str(work), "--paths", str(RAIZ), "--contents-directory", conteudo,
        "--add-data", f"{RAIZ / 'recursos'}{SEP}recursos",
        "--add-data", f"{RAIZ / 'dados-base'}{SEP}dados-base",
    ]
    if console:
        cmd.append("--console")
    else:
        cmd.append("--windowed")
    if icone is not None and icone.is_file():
        cmd += ["--icon", str(icone)]
    cmd += flags
    cmd.append(str(entrada))
    _run(cmd)


def _mover_mcp(dist_mcp: Path, destino: Path) -> None:
    app = dist_mcp / MCP
    if not (app / (MCP + (".exe" if os.name == "nt" else ""))).is_file():
        raise SystemExit(f"Executável MCP não foi gerado em {app}")
    _limpar(destino / CONTEUDO_MCP)
    shutil.move(str(app / CONTEUDO_MCP), str(destino / CONTEUDO_MCP))
    exe = MCP + (".exe" if os.name == "nt" else "")
    shutil.copy2(app / exe, destino / exe)
    if os.name != "nt":
        os.chmod(destino / exe, 0o755)


def _limpar_pacote(destino: Path) -> None:
    for nome in ("dados", "segredos", "logs", "tmp", "cache", "planos", "saidas", "validacoes", "pendentes", "navegador", "ia_config.json", "ia_chave.dpapi", "ia_chave.posix", "sessao.json", "migracao.json", "ligacoes.json"):
        alvo = destino / nome
        if alvo.is_dir():
            shutil.rmtree(alvo)
        elif alvo.exists():
            alvo.unlink()


def empacotar_windows() -> None:
    ver = _versao()
    base = PORTATIL / "Windows"
    destino = base / NOME
    if (destino / "dados").exists():
        raise SystemExit(f"Há dados em {destino / 'dados'}; não vou apagá-los. Move-os antes de reconstruir.")
    base.mkdir(parents=True, exist_ok=True)
    _limpar(destino)
    work = RAIZ / "build-win"
    _limpar(work); work.mkdir(parents=True)
    icone = RAIZ / "recursos" / "app.ico"
    # GUI
    _pyinstaller(NOME, RAIZ / "principal.py", base, work, CONTEUDO_GUI, False, _flags_base_gui(), icone)
    # MCP (runtime separado _internal_mcp; exe ao lado da GUI)
    dist_mcp = work / "mcp-dist"
    _pyinstaller(MCP, RAIZ / "mcp_principal.py", dist_mcp, work, CONTEUDO_MCP, True, _flags_base_mcp(), icone)
    _mover_mcp(dist_mcp, destino)
    _copiar_plugin(destino)
    leia = RAIZ / "LEIA-ME.txt"
    if leia.is_file():
        shutil.copy2(leia, destino / "LEIA-ME.txt")
    # Limpeza defensiva: nunca empacotar dados.
    _limpar_pacote(destino)
    zip_path = base / f"{NOME}-{ver}-Windows-x64.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(destino.rglob("*")):
            if p.is_file():
                z.write(p, Path(NOME) / p.relative_to(destino))
    print("Windows:", zip_path)
    print("Pasta:", destino)


def _appimage_tool() -> Path:
    env = (os.environ.get("APPIMAGETOOL") or "").strip()
    cands = [Path(env)] if env else []
    cands += [Path("/opt/p3mf-lab/bin/appimagetool-x86_64.AppImage"), APPIMAGE_LAB / "appimagetool-x86_64.AppImage"]
    for p in cands:
        if p.is_file():
            return p
    raise SystemExit("appimagetool não encontrado. Define APPIMAGETOOL=/caminho/appimagetool-x86_64.AppImage.")


def _appimage_runtime() -> Path:
    env = (os.environ.get("APPIMAGE_RUNTIME") or "").strip()
    cands = [Path(env)] if env else []
    cands += [Path("/opt/p3mf-lab/runtime-x86_64"), APPIMAGE_LAB / "runtime-x86_64"]
    for p in cands:
        if p.is_file():
            return p
    raise SystemExit("runtime type 2 não encontrado. Define APPIMAGE_RUNTIME=/caminho/runtime-x86_64.")


def empacotar_linux() -> None:
    ver = _versao()
    base = PORTATIL / "Linux"
    base.mkdir(parents=True, exist_ok=True)
    work = RAIZ / "build-linux"
    _limpar(work); work.mkdir(parents=True)
    # GUI e MCP
    gui_dist = work / "gui-dist"
    _pyinstaller(NOME, RAIZ / "principal.py", gui_dist, work, CONTEUDO_GUI, True, _flags_base_gui())
    mcp_dist = work / "mcp-dist"
    _pyinstaller(MCP, RAIZ / "mcp_principal.py", mcp_dist, work, CONTEUDO_MCP, True, _flags_base_mcp())
    gui = gui_dist / NOME
    if not (gui / NOME).is_file():
        raise SystemExit("Executável GUI não foi gerado.")
    # AppDir
    appdir = work / "PrintPilot.AppDir"
    _limpar(appdir)
    (appdir / "usr" / "bin").mkdir(parents=True)
    shutil.copytree(gui, appdir / "usr" / "bin", dirs_exist_ok=True, ignore=shutil.ignore_patterns("dados"))
    os.chmod(appdir / "usr" / "bin" / NOME, 0o755)
    icon = RAIZ / "recursos" / "app.png"
    if icon.is_file():
        shutil.copy2(icon, appdir / "printpilot.png")
        shutil.copy2(icon, appdir / ".DirIcon")
    (appdir / "printpilot.desktop").write_text(
        "[Desktop Entry]\nType=Application\nName=PrintPilot\nComment=PrintPilot/STL para impressoras Anycubic, Bambu Lab, Creality, Prusa, Elegoo e Voron compatíveis\n"
        "Exec=PrintPilot\nIcon=printpilot\nTerminal=false\nCategories=Graphics;\n", encoding="utf-8")
    apprun = appdir / "AppRun"
    apprun.write_text("#!/bin/sh\nHERE=\"$(dirname \"$(readlink -f \"$0\")\")\"\nexec \"$HERE/usr/bin/PrintPilot\" \"$@\"\n", encoding="utf-8")
    os.chmod(apprun, 0o755)
    # AppImage (runtime type 2 atual; ferramenta oficial)
    appimage = base / f"{NOME}-{ver}-x86_64.AppImage"
    if appimage.exists():
        appimage.unlink()
    env = os.environ.copy()
    env["ARCH"] = "x86_64"
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"  # ferramenta de construção pode não ter FUSE no ambiente de build
    _run([str(_appimage_tool()), "--runtime-file", str(_appimage_runtime()), "--no-appstream", str(appdir), str(appimage)], env=env)
    os.chmod(appimage, 0o755)
    # Companheiro MCP fora do AppImage, na mesma pasta do AppImage.
    _mover_mcp(mcp_dist, base)
    _copiar_plugin(base)
    leia = RAIZ / "LEIA-ME-Linux.txt"
    if leia.is_file():
        shutil.copy2(leia, base / "LEIA-ME-Linux.txt")
    # Tar.gz opcional com AppImage + MCP + leia-me + plugin (sem dados).
    tar_path = base / f"{NOME}-{ver}-Linux-x64.tar.gz"
    if tar_path.exists():
        tar_path.unlink()
    with tarfile.open(tar_path, "w:gz") as tf:
        for nome in (appimage.name, MCP, CONTEUDO_MCP, "plugin-dsh", "LEIA-ME-Linux.txt"):
            p = base / nome
            if p.exists():
                tf.add(p, arcname=f"{NOME}-{ver}-Linux-x64/{nome}", filter=_sem_dados)
    print("AppImage:", appimage)
    print("Pacote:", tar_path)
    print("Pasta:", base)


def _sem_dados(ti):
    partes = Path(ti.name).parts
    if any(x in ("dados", "logs", "tmp", "cache", "segredos") for x in partes):
        return None
    return ti


def main() -> int:
    for obrigatorio in ("mcp_principal.py", "principal.py"):
        if not (RAIZ / obrigatorio).is_file():
            print(f"Falta {obrigatorio} em {RAIZ}", file=sys.stderr)
            return 2
    if SISTEMA == "Windows":
        empacotar_windows()
    else:
        empacotar_linux()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
