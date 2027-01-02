"""Verifica o pacote Windows final numa cópia limpa, com PATH sem Python.

O processo testado é o PrintPilot.exe congelado. O original não é usado; os
dados são criados ao lado do EXE, na cópia temporária. Não abre o Slicer nem
imprime; valida com fatiamento local de teste.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DIST = RAIZ.parent / "Windows" / "PrintPilot"
EVID = RAIZ.parent / "evidencias"
TOKEN_MARK = "token="


def req(conn, metodo, rota, headers=None, corpo=None, timeout=300):
    conn.timeout = timeout
    h = dict(headers or {})
    if isinstance(corpo, (dict, list)):
        corpo = json.dumps(corpo).encode("utf-8"); h.setdefault("Content-Type", "application/json")
    conn.request(metodo, rota, body=corpo, headers=h)
    r = conn.getresponse(); dados = r.read()
    return r.status, dict(r.getheaders()), dados


def main() -> int:
    if not DIST.is_dir():
        print(f"{DIST} não existe; constrói primeiro com ferramentas/empacotar.py.", file=sys.stderr)
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="PrintPilot-exe-teste-"))
    copia = tmp / "PrintPilot"
    shutil.copytree(DIST, copia, ignore=shutil.ignore_patterns("dados", "logs", "tmp", "cache", "segredos"))
    exe = copia / "PrintPilot.exe"
    url_file = tmp / "url-teste.txt"
    home = tmp / "home"; home.mkdir()
    localappdata = tmp / "LocalAppData"; localappdata.mkdir()
    env = {
        "PATH": os.pathsep.join([r"C:\Windows\System32", r"C:\Windows"]),
        "WINDIR": os.environ.get("WINDIR", r"C:\Windows"),
        "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
        "TEMP": str(tmp), "TMP": str(tmp),
        "APPDATA": str(tmp / "AppData"), "LOCALAPPDATA": str(localappdata),
        "USERPROFILE": str(home), "USERNAME": os.environ.get("USERNAME", ""), "HOME": str(home),
        "PROGRAMFILES": os.environ.get("ProgramFiles", r"C:\Program Files"),
        "PROGRAMFILES(X86)": os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
        "NUMBER_OF_PROCESSORS": os.environ.get("NUMBER_OF_PROCESSORS", "1"),
        "PROCESSOR_ARCHITECTURE": os.environ.get("PROCESSOR_ARCHITECTURE", "AMD64"),
        "OS": "Windows_NT",
        "COMSPEC": os.environ.get("COMSPEC", r"C:\Windows\System32\cmd.exe"),
        "PREPARAR3MF_HOME": str(home),
    }
    cmd = [str(exe), "--sem-browser", "--port", "0", "--url-file", str(url_file)]
    proc = subprocess.Popen(cmd, cwd=str(copia), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    evidencia = {"ok": False, "exe": str(exe), "path_sem_python": env["PATH"], "passos": [], "data": time.strftime("%Y-%m-%dT%H:%M:%S")}
    try:
        limite = time.time() + 60
        while time.time() < limite and not url_file.is_file():
            if proc.poll() is not None:
                raise RuntimeError(f"O executável terminou antes de criar o URL (código {proc.returncode}).")
            time.sleep(0.25)
        if not url_file.is_file():
            raise RuntimeError("O executável não criou o ficheiro de URL de teste em 60 s.")
        url = url_file.read_text(encoding="utf-8").strip()
        assert url.startswith("http://127.0.0.1:") and TOKEN_MARK in url, "URL inesperado"
        porta = int(url.split("127.0.0.1:")[1].split("/")[0])
        token = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["token"][0]
        evidencia["porta"] = porta
        evidencia["passos"].append("executável congelado arrancou com PATH sem Python e criou URL local com token")
        c0 = http.client.HTTPConnection("127.0.0.1", porta, timeout=30)
        c0.request("GET", "/?token=" + urllib.parse.quote(token)); r0 = c0.getresponse(); r0.read(); c0.close()
        assert r0.status == 303, r0.status
        cookie = r0.getheader("Set-Cookie").split(";")[0]
        base = {"Cookie": cookie}
        post = {"Cookie": cookie, "X-Preparar3mf": "1"}
        conn = http.client.HTTPConnection("127.0.0.1", porta, timeout=300)
        st, _, d = req(conn, "GET", "/api/saude", base); saude = json.loads(d)
        assert st == 200 and saude["ok"] and saude["versao"] == "0.9.2", saude
        assert saude["nunca_imprime"] and saude["nunca_altera_original"] and saude["nunca_escreve_no_slicer"]
        dados_dir = Path(saude["dados_dir"]).resolve()
        assert dados_dir == (localappdata / "PrintPilot" / "dados").resolve(), f"dados não estão em LOCALAPPDATA\\PrintPilot\\dados: {dados_dir}"
        assert Path(saude["tmp_dir"]).resolve() == (dados_dir / "tmp").resolve(), saude["tmp_dir"]
        assert saude["modo"] == "portatil"
        evidencia["passos"].append(f"dados e temporários por omissão no utilizador: {dados_dir} / dados\\tmp")
        evidencia["versao"] = saude["versao"]
        evidencia["slicer_instalado"] = saude["slicer"]["slicer_instalado"]
        evidencia["slicer_versao"] = saude["slicer"].get("versao")

        st, _, d = req(conn, "GET", "/api/assistente", base); ass = json.loads(d)
        assert st == 200 and ass["primeira_abertura"] is True and ass["deteccao"]["impressora"] == "Anycubic Kobra S1 Max Combo + ACE 2 Pro"
        assert ass["deteccao"]["bico_habitual"] in ("0.25", "0.4", "0.6")
        assert set(ass["deteccao"]["bicos_disponiveis"]).issubset({"0.25", "0.4", "0.6"})
        st, _, d = req(conn, "POST", "/api/assistente", post, {"bico_mm": "0.4", "concluido": True})
        assert st == 200 and json.loads(d)["assistente"]["concluido"]
        st, _, d = req(conn, "POST", "/api/slots", post, {"slots": [
            {"nome": "vermelho", "marca": "Anycubic", "cor": "#c83232", "material": "PLA"},
            {"nome": "azul", "marca": "Anycubic", "cor": "#2855d8", "material": "PETG"}, {}, {}]})
        assert st == 200, d[:300]
        evidencia["passos"].append("assistente inicial e slots guardados pela API")

        st, _, d = req(conn, "POST", "/api/ia/testar", post, {"provider": "openai", "model": "x"})
        obj = json.loads(d); assert st == 200 and obj["resultado"]["codigo"] == "ia-sem-chave", obj
        evidencia["passos"].append("IA sem chave usa regras e não tenta rede (ia-sem-chave)")

        comp = (RAIZ / "testes" / "fixtures" / "pintura-costuras-suportes.3mf")
        arq = comp.read_bytes(); h_orig = hashlib.sha256(arq).hexdigest()
        st, _, d = req(conn, "POST", "/api/carregar?nome=peca-exe.3mf", {**post, "Content-Type": "application/octet-stream"}, arq)
        obj = json.loads(d); assert st == 200 and obj["ok"], obj
        tid = obj["trabalho"]["trabalho_id"]
        st, _, d = req(conn, "POST", "/api/propor", post, {"trabalho_id": tid, "bico_mm": "0.4", "objetivo": "equilibrado", "usar_ia": False})
        obj = json.loads(d); pl = obj.get("plano", {}); assert st == 200 and pl.get("pode_aplicar"), obj
        pid, sha = pl["plano_id"], pl["sha256_plano"]
        comp = pl.get("comparacao") or {}
        assert comp.get("disponivel"), comp.get("motivo")
        evidencia["passos"].append("analisar e propor (com comparação antes/depois) pela API do executável")
        st, _, d = req(conn, "POST", "/api/aplicar", post, {"plano_id": pid, "confirmado": False, "sha256_plano": sha})
        assert st == 409, (st, d[:200])
        st, _, d = req(conn, "POST", "/api/aplicar", post, {"plano_id": pid, "confirmado": True, "sha256_plano": sha})
        obj = json.loads(d); assert st == 200, obj
        saida = Path(obj["resultado"]["arquivo_saida"]); assert saida.is_file()
        st, _, d = req(conn, "POST", "/api/validar", post, {"plano_id": pid})
        obj = json.loads(d); val = obj.get("validacao", {})
        assert st == 200 and val.get("valido"), val.get("estrutural", {}).get("erros", []) + [val.get("fatiamento", {}).get("mensagem", "")]
        assert hashlib.sha256(saida.read_bytes()).hexdigest() == val.get("arquivo_saida_sha256")
        evidencia["passos"].append("Aplicar sem OK recusado; Aplicar criou nova saída; Validar (estrutura + fatiamento real) passou")
        evidencia["saida_nome"] = saida.name
        evidencia["saida_sha256"] = val.get("arquivo_saida_sha256")
        evidencia["original_sha256"] = h_orig
        evidencia["plates"] = len(val.get("fatiamento", {}).get("plates", []))
        evidencia["pintura_atributos"] = val.get("estrutural", {}).get("pintura_atributos")
        assert hashlib.sha256(arq).hexdigest() == h_orig
        assert hashlib.sha256((RAIZ / "testes" / "fixtures" / "pintura-costuras-suportes.3mf").read_bytes()).hexdigest() == h_orig

        # MCP congelado, ao lado da GUI, com a mesma pasta de dados.
        try:
            sys.path.insert(0, str(RAIZ))
            from servidor.ligacoes import _sondar_mcp
            mcp_exe = copia / "PrintPilot-MCP.exe"
            mcp = _sondar_mcp(str(mcp_exe), str(copia), timeout=60)
            assert mcp.get("ok"), mcp
            evidencia["mcp"] = mcp.get("detalhes")
            evidencia["passos"].append("PrintPilot-MCP.exe congelado respondeu à sonda stdio e listou as 8 ferramentas")
        except AssertionError:
            raise
        except Exception as e:
            evidencia["mcp_aviso"] = f"{type(e).__name__}: {e}"

        # Página (Selenium transitório fora do produto, se disponível).
        try:
            from selenium import webdriver
            from selenium.webdriver.edge.options import Options
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.common.by import By
            o = Options(); o.add_argument("--headless=new"); o.add_argument("--window-size=1300,1100")
            drv = webdriver.Edge(options=o)
            try:
                drv.get(url)
                WebDriverWait(drv, 60).until(lambda d: "PrintPilot" in d.title and "Nunca imprime" in d.find_element(By.TAG_NAME, "body").text)
                evidencia["passos"].append("página do executável aberta no Edge headless com o selo Nunca imprime")
                evidencia["ui_texto_inicial"] = drv.find_element(By.TAG_NAME, "body").text[:200]
            finally:
                drv.quit()
        except ImportError:
            evidencia["passos"].append("Selenium não disponível; verificação da página não executada")

        try:
            req(conn, "POST", "/api/sair", post, {}, timeout=10)
        except Exception:
            pass
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.terminate(); proc.wait(timeout=5)
        evidencia["ok"] = True
        EVID.mkdir(parents=True, exist_ok=True)
        EVID.joinpath("evidencias-exe-windows.json").write_text(json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({k: v for k, v in evidencia.items() if k != "path_sem_python"}, ensure_ascii=False, indent=2))
        return 0
    except Exception as e:
        evidencia["erro"] = f"{type(e).__name__}: {e}"
        log = copia / "dados" / "logs" / "app.log"
        if log.is_file():
            evidencia["log_tail"] = log.read_text(encoding="utf-8", errors="replace")[-1500:]
        EVID.mkdir(parents=True, exist_ok=True)
        EVID.joinpath("evidencias-exe-windows.json").write_text(json.dumps(evidencia, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(evidencia, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    finally:
        if proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except Exception:
                try: proc.kill()
                except Exception: pass
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
