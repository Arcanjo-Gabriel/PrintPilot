"""Entrada do executável de consola MCP do PrintPilot 0.9.2.

Uso normal (pelo harness, por stdio)::

    PrintPilot-MCP.exe
    PrintPilot-MCP

O stdout é reservado ao protocolo MCP. Este entrypoint não faz prints em stdout
em execução normal; ``--versao`` escreve apenas no stderr. ``--dados`` permite
apontar a pasta de dados (equivalente a PREPARAR3MF_DADOS), útil em testes e
diagnóstico. Em produção o executável é irmão do ``PrintPilot.exe`` (Windows)
ou do ``PrintPilot``/AppImage (Linux), na mesma pasta.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _ler_argumentos(argv: list[str]) -> tuple[str, bool]:
    """Lê --dados e --versao sem argparse (nada é escrito no stdout)."""
    dados = ""
    versao = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--dados" and i + 1 < len(argv):
            dados = argv[i + 1]
            i += 2
            continue
        if arg.startswith("--dados="):
            dados = arg.split("=", 1)[1]
            i += 1
            continue
        if arg == "--versao":
            versao = True
            i += 1
            continue
        i += 1
    return dados, versao


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    dados, versao = _ler_argumentos(argv)
    if dados:
        os.environ["PREPARAR3MF_DADOS"] = str(Path(dados).expanduser().resolve())

    raiz = Path(__file__).resolve().parent
    if str(raiz) not in sys.path:
        sys.path.insert(0, str(raiz))

    try:
        if versao:
            # Consulta de versão não deve criar dados/tmp nem tocar em nada.
            from motor import VERSAO

            print(f"PrintPilot MCP {VERSAO}", file=sys.stderr)
            return 0
        # Redireciona temporários para dados/tmp ANTES de importar motor/servidor/ia.
        from motor.caminhos import configurar_temporarios

        configurar_temporarios()
        from mcp_servidor import servidor

        servidor.run("stdio")
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception as e:  # nunca escrever no stdout: pode ser o protocolo MCP
        print(f"PrintPilot MCP: erro ao arrancar ({type(e).__name__}).", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
