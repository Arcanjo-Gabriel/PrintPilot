"""Serviço da aplicação: planos, slots, calibrações, IA, aplicar/validar/abrir.

É a única camada que grava planos/saídas. O motor continua a ser quem decide
bloqueios, confirmação, preservação e abertura; aqui só se guardam os
resultados e se preparam os caminhos ao lado do executável.
"""

from __future__ import annotations

import json
import hashlib
import os
import re
import shutil
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ia.aplicacao import aplicar_ia_ao_plano
from ia.cliente import (
    AUSENTE, config_publica, guardar_config, ler_config, ler_json_ficheiro, pedir_ia, testar_conexao,
)
from motor import VERSAO
from motor.analisar import analisar
from motor.bloqueio import bloquear
from motor.caminhos import app_dir, backups_dir, cache_dir, logs_dir, temp_dir
from motor.calibracoes import (
    estado_calibracao_slot, guardar_calibracao, listar_calibracoes, remover_calibracao,
    valores_perfil_oficial,
)
from motor.impressoras import base_slicer, listar_disponiveis, marcas_disponiveis
from motor.caminhos import dados_base_dir, dados_dir, dentro_das_saidas, saidas_dir, saidas_legado_dir
from motor.comparacao import comparar_plano
from motor.cores import normalizar_cor
from motor.erros import ErroPreparacao
from motor.ficheiro import escrever_texto_atomico
from motor.abrir import abrir_plano
from motor.preparar import _sha_file, _escrever_json, aplicar, propor, validar
from motor.regras import _validar as validar_regras, caminho_regras, ler_yaml, limpar_cache as limpar_cache_regras, resumo_regras, obter_regras
from motor.tempo import agora_iso
from motor.tipos_peca import (
    ler_nota_utilizador, ler_tipo_peca, normalizar_metadados, rotulo_tipo_peca,
    validar_nota_utilizador, validar_tipo_peca,
)
from ponte_slicer import cli
from ponte_slicer.marcas import marca_de_impressora
from . import assistente, cores_slicer, escritas
from .listagem import listar_recentes
from .migracao import normalizar_slots

BICOS = ("0.25", "0.4", "0.6")
MATERIAIS = ("", "PLA", "PLA+", "PETG")
_ID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


# URL da sessão HTTP local em curso (definido por ServidorLocal.iniciar).
_SESSAO_HTTP_ATUAL: dict = {}

def _agora() -> str:
    return agora_iso()


def _id() -> str:
    return str(uuid.uuid4())


def _validar_id(valor: str, nome: str = "id") -> str:
    if not isinstance(valor, str) or not _ID.fullmatch(valor.strip()):
        raise ErroPreparacao("id-invalido", f"Identificador inválido ({nome}).")
    return valor.strip()


def _escrita_atomica(path: Path, texto: str) -> None:
    escrever_texto_atomico(path, texto)


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


# ---- trabalhos carregados -------------------------------------------------
def novo_trabalho_dir() -> tuple[str, Path]:
    tid = _id()
    p = (dados_dir() / "trabalhos" / tid).resolve()
    p.mkdir(parents=True, exist_ok=False)
    return tid, p


def nome_ficheiro_seguro(nome: str) -> str:
    nome = str(nome or "").replace("\\", "/")
    nome = nome.split("/")[-1]
    nome = "".join(ch for ch in nome if ch >= " " and ch != "\x7f").strip(" .")
    nome = re.sub(r'[<>:"|?*]', "_", nome)[:150]
    if not nome:
        raise ErroPreparacao("nome-invalido", "Nome de ficheiro inválido.")
    if Path(nome).suffix.lower() not in (".3mf", ".stl"):
        raise ErroPreparacao("extensao-nao-suportada", "Só são aceites ficheiros .3mf ou .stl.")
    return nome


def _pasta_trabalho(tid: str) -> Path:
    tid = _validar_id(tid, "trabalho")
    p = (dados_dir() / "trabalhos" / tid).resolve()
    if not p.is_dir():
        raise ErroPreparacao("trabalho-inexistente", "O ficheiro carregado já não está disponível; carrega-o de novo.")
    return p


def obter_trabalho(tid: str) -> dict:
    p = _pasta_trabalho(tid)
    ficheiros = [f for f in p.iterdir() if f.is_file() and f.suffix.lower() in (".3mf", ".stl")]
    if not ficheiros:
        raise ErroPreparacao("trabalho-inexistente", "O ficheiro carregado já não está disponível; carrega-o de novo.")
    f = ficheiros[0]
    return {"trabalho_id": tid, "nome": f.name, "caminho": str(f.resolve()), "tamanho_bytes": f.stat().st_size}


def listar_trabalhos(limite: int = 50) -> list[dict]:
    """Ficheiros já carregados (para o modo lote e o histórico de trabalhos)."""
    raiz = dados_dir() / "trabalhos"
    if not raiz.is_dir():
        return []
    itens: list[dict] = []
    try:
        pastas = sorted((p for p in raiz.iterdir() if p.is_dir()),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return []
    for pasta in pastas[:max(1, min(200, int(limite or 50)))]:
        try:
            ficheiros = [f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in (".3mf", ".stl")]
            if not ficheiros:
                continue
            f = ficheiros[0]
            itens.append({
                "trabalho_id": pasta.name, "nome": f.name, "tamanho_bytes": f.stat().st_size,
                "carregado_em": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
            })
        except OSError:
            continue
    return itens


# ---- slots e regras -------------------------------------------------------
def ler_slots() -> list[dict]:
    p = dados_dir() / "slots.json"
    bruto = ler_json_ficheiro(p, AUSENTE, codigo="slots-corrompidos",
                              descricao="ficheiro de slots (slots.json)")
    if bruto is AUSENTE:
        bruto = []
    elif not isinstance(bruto, list):
        raise ErroPreparacao(
            "slots-corrompidos",
            "O ficheiro slots.json existe mas não contém uma lista; "
            "não foi substituído por valores por omissão.",
        )
    return normalizar_slots(bruto)


def hash_slots(slots) -> str:
    """Hash canónico do estado normalizado dos slots, para CAS de confirmações."""
    normal = normalizar_slots(slots)
    return hashlib.sha256(
        json.dumps(normal, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def guardar_slots(dados) -> list[dict]:
    if isinstance(dados, dict) and "slots" in dados:
        dados = dados.get("slots")
    if not isinstance(dados, list):
        raise ErroPreparacao("slots-invalidos", "Os slots têm de ser uma lista.")
    slots = normalizar_slots(dados)
    for s in slots:
        mat = str(s.get("material") or "").strip().upper()
        if mat not in MATERIAIS:
            raise ErroPreparacao("material-invalido", f"Material inválido no slot {s['indice']}: usa PLA, PLA+ ou PETG.")
        s["material"] = mat
        s["marca"] = str(s.get("marca") or "").strip()[:80]
        s["nome"] = str(s.get("nome") or "").strip()[:80]
        cor = str(s.get("cor") or "").strip()
        if cor:
            s["cor"] = normalizar_cor(cor) or cor[:32]
        else:
            s["cor"] = ""
    _escrita_atomica(dados_dir() / "slots.json", _json(slots))
    return slots


def ler_cores_do_slicer(impressora=None, bico=None, marca=None) -> dict:
    """Cores das bobinas lidas do slicer da marca (só leitura, nunca grava).

    Não altera ``slots.json`` nem qualquer pasta do Slicer. A UI mostra o
    resultado ao utilizador, que decide se o aplica e guarda.
    """
    try:
        cfg = None
        if not impressora:
            cfg = assistente.ler()
            impressora = cfg.get("impressora_id") or cfg.get("impressora")
        if not bico:
            try:
                cfg = cfg or assistente.ler()
                bico = cfg.get("bico_mm")
            except Exception:
                bico = None
        if not marca:
            try:
                cfg = cfg or assistente.ler()
                marca = cfg.get("marca_id") or "anycubic"
            except Exception:
                marca = "anycubic"
        return cores_slicer.ler_cores_slicer(impressora=impressora, bico=bico, marca=marca)
    except Exception as e:  # só leitura: falha fechado, nunca rebenta a rota
        return {"disponivel": False, "motivo": f"Não consegui ler as cores do slicer ({type(e).__name__}).", "slots": []}


def ler_perfis_bobina(impressora=None, bico=None, marca=None, material=None, marca_bobina=None) -> dict:
    """Perfis oficiais reais do slicer para a bobina/marca indicadas (só leitura).

    O utilizador escolhe a marca e o material na bobina; esta consulta mostra
    que perfis oficiais desse slicer correspondem a esse material/marca. Nada
    é escrito e nenhum valor de temperatura é inventado: os nomes vêm do
    slicer instalado/local e os valores continuam no próprio perfil.
    """
    try:
        from ponte_slicer import adaptadores

        if not impressora or not bico or not marca:
            cfg = assistente.ler()
            impressora = impressora or cfg.get("impressora_id") or cfg.get("impressora")
            bico = bico or cfg.get("bico_mm") or "0.4"
            marca = marca or cfg.get("marca_id") or "anycubic"
        return adaptadores.perfis_bobina(marca=marca, impressora=impressora, bico=bico or "0.4",
                                         material=material or "", marca_bobina=marca_bobina)
    except Exception as e:  # só leitura: falha fechado
        return {"disponivel": False, "motivo": f"Não consegui consultar os perfis do slicer ({type(e).__name__}).",
                "perfis": []}


def ler_regras_texto() -> dict:
    p = caminho_regras()
    if not p.is_file():
        raise ErroPreparacao("regras-ausentes", "O ficheiro de regras não existe.")
    texto = p.read_text(encoding="utf-8-sig")
    return {"texto": texto, "resumo": resumo_regras(obter_regras())}


def guardar_regras_texto(texto: str) -> dict:
    if not isinstance(texto, str) or not texto.strip():
        raise ErroPreparacao("regras-invalidas", "O texto das regras está vazio.")
    normal = validar_regras(ler_yaml(texto))
    _escrita_atomica(caminho_regras(), texto)
    limpar_cache_regras()
    return {"texto": texto, "resumo": resumo_regras(normal)}


def _slots_estado() -> list[dict]:
    return ler_slots()


def _impressora_atual() -> str:
    cfg = assistente.ler()
    return str(cfg.get("impressora_id") or cfg.get("impressora") or "")


def _validar_impressora(impressora) -> str | None:
    """Normaliza e valida uma impressora explícita contra o catálogo disponível.

    ``None``/vazio significa "usar a impressora do assistente" e devolve
    ``None``. Um valor reconhecido mas ausente do catálogo (perfis em falta) ou
    não reconhecido é rejeitado em vez de cair silenciosamente na omissão.
    """
    if impressora is None:
        return None
    if not isinstance(impressora, str):
        raise ErroPreparacao("impressora-nao-suportada", "A impressora indicada tem de ser texto.")
    bruto = impressora.strip()
    if not bruto:
        return None
    base = base_slicer(bruto)
    if not base:
        raise ErroPreparacao("impressora-nao-suportada", "Impressora não suportada nesta versão.")
    disponiveis = listar_disponiveis()
    if not any(isinstance(x, dict) and str(x.get("id") or "") == base for x in disponiveis):
        raise ErroPreparacao(
            "impressora-nao-suportada",
            f"A impressora {base} não está disponível com os perfis instalados nesta máquina.",
        )
    return base


def calibracoes_resumo() -> dict:
    slots = _slots_estado()
    cals = listar_calibracoes()
    estados = []
    for s in slots:
        mat = str(s.get("material") or "").strip().upper()
        if not mat:
            continue
        for bico in BICOS:
            e = estado_calibracao_slot(s, mat, bico, impressora=_impressora_atual())
            if e.get("estado") != "nenhuma":
                estados.append({"slot": s["indice"], "material": mat, "bico_mm": bico, **e})
    return {"slots": slots, "calibracoes": cals, "estados": estados, "regras": resumo_regras(obter_regras())}


def perfil_oficial_calibracao(material: str, bico_mm: str, impressora: str | None = None) -> dict:
    """Valores de referência do perfil oficial do slicer (leitura apenas)."""
    return valores_perfil_oficial(material, bico_mm, impressora or _impressora_atual())


def guardar_calibracao_api(dados: dict) -> dict:
    campos = dict(dados or {})
    campos.pop("id", None) if campos.get("novo") else None
    if not campos.get("id"):
        campos.setdefault("impressora", _impressora_atual())
    return guardar_calibracao(campos, slots=ler_slots())


# ---- planos ---------------------------------------------------------------
def _caminho_plano(pid: str) -> Path:
    return (dados_dir() / "planos" / (_validar_id(pid, "plano") + ".json")).resolve()


def carregar_plano(pid: str) -> dict:
    p = _caminho_plano(pid)
    try:
        plano = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ErroPreparacao("plano-inexistente", "O plano já não existe ou não é legível. Propõe de novo.") from e
    if not isinstance(plano, dict) or plano.get("plano_id") != pid:
        raise ErroPreparacao("plano-invalido", "O ficheiro de plano não é válido.")
    # Planos antigos não traziam marca/backend; a omissão histórica é Anycubic.
    op = plano.get("opcoes")
    if isinstance(op, dict):
        m = marca_de_impressora(op.get("impressora"), op.get("marca_id") or op.get("marca"))
        op.setdefault("marca", m.nome)
        op.setdefault("marca_id", m.id)
        op.setdefault("backend", m.backend)
        op.setdefault("slicer", m.slicer_nome)
        op.setdefault("perfil_id", op.get("impressora") or "")
        # Lote 1: planos antigos não traziam estes campos; assumem auto/"".
        # A leitura é tolerante (não grava nem sobe o schema).
        op["tipo_peca"] = ler_tipo_peca(op.get("tipo_peca"))
        op["nota_utilizador"] = ler_nota_utilizador(op.get("nota_utilizador"))
    fonte = plano.get("fonte")
    if isinstance(fonte, dict):
        m2 = marca_de_impressora(op.get("impressora") if isinstance(op, dict) else None,
                                 (op or {}).get("marca_id") if isinstance(op, dict) else None)
        fonte.setdefault("marca", m2.nome)
        fonte.setdefault("marca_id", m2.id)
        fonte.setdefault("backend", m2.backend)
        fonte.setdefault("slicer_nome", m2.slicer_nome)
    return plano


def salvar_plano(plano: dict) -> tuple[Path, str]:
    pid = _validar_id(str(plano.get("plano_id") or ""), "plano")
    plano["atualizado_em"] = _agora()
    plano["requer_confirmacao"] = True
    p = _caminho_plano(pid)
    _escrita_atomica(p, _json(plano))
    return p, _sha_file(p)


def plano_publico(plano: dict) -> dict:
    pub = {k: v for k, v in plano.items() if k != "_interno"}
    pub["requer_confirmacao"] = True
    return pub


def _anexar_sha(plano: dict, p: Path) -> dict:
    pub = plano_publico(plano)
    pub["sha256_plano"] = _sha_file(p)
    return pub


def estado() -> dict:
    erros_config: list[dict] = []
    avisos = [
        "O programa nunca envia para a impressora nem inicia impressões; a ordem de impressão é dada por ti no slicer.",
        "O original nunca é alterado; cada Aplicar cria uma nova pasta de saída.",
        "Os slicers suportados são lidos e chamados diretamente; os perfis oficiais instalados são usados sem escrita.",
    ]
    marcas = []
    try:
        marcas = marcas_disponiveis()
    except Exception:
        marcas = []
    slicers = {m.get("marca_id"): m for m in marcas if isinstance(m, dict)}
    slicer_padrao = cli.slicker_status()
    try:
        cfg_assistente = assistente.ler()
    except ErroPreparacao as e:
        cfg_assistente = {}
        erros_config.append({"codigo": e.codigo, "mensagem": e.mensagem, "ficheiro": "assistente.json"})
        avisos.append("O ficheiro assistente.json está corrompido ou ilegível; não foi substituído por valores por omissão.")
    try:
        ia_publica = config_publica()
    except ErroPreparacao as e:
        ia_publica = {
            "provider": None, "model": None, "enabled": False, "chave_guardada": False,
            "protecao_chave": "", "provedores": {}, "documentacao": {},
            "nota": "A configuração de IA não pôde ser lida; não foi substituída por valores por omissão.",
        }
        erros_config.append({"codigo": e.codigo, "mensagem": e.mensagem, "ficheiro": "ia_config.json"})
        avisos.append("O ficheiro ia_config.json está corrompido ou ilegível; não foi substituído por valores por omissão.")
    try:
        calibracoes_total = len(listar_calibracoes())
    except ErroPreparacao as e:
        calibracoes_total = 0
        erros_config.append({"codigo": e.codigo, "mensagem": e.mensagem, "ficheiro": "calibracoes.json"})
        avisos.append("O ficheiro calibracoes.json está corrompido ou ilegível; a contagem fica indisponível.")
    slicer_actual = slicers.get(cfg_assistente.get("marca_id")) or slicer_padrao
    return {
        "versao": VERSAO, "dados_dir": str(dados_dir()), "dados_base_dir": str(dados_base_dir()),
        "saidas_dir": str(saidas_dir()), "saidas_legado_dir": str(saidas_legado_dir()),
        "programa_dir": str(app_dir()), "cache_dir": str(cache_dir()), "tmp_dir": str(temp_dir()),
        "logs_dir": str(logs_dir()), "backups_dir": str(backups_dir()),
        "appimage": bool(os.environ.get("APPIMAGE")),
        "modo": "appimage" if os.environ.get("APPIMAGE") else ("portatil" if getattr(sys, "frozen", False) else "fonte"),
        "slicer": slicer_padrao, "ia": ia_publica,
        "marcas": marcas, "slicers": slicers, "slicer_atual": slicer_actual,
        "calibracoes_total": calibracoes_total,
        "assistente_concluido": bool(cfg_assistente.get("concluido")),
        "erros_config": erros_config,
        "nunca_imprime": True, "nunca_altera_original": True, "nunca_escreve_no_slicer": True,
        "avisos": avisos,
    }


def _url_local_arranque() -> str:
    """URL local da sessão em curso (com o token de confirmação), se conhecido.

    A página de Avançado > Dados mostra-o para o utilizador poder abrir a
    janela noutro browser. É o mesmo URL que o arranque usa; nunca é escrito em
    logs, planos ou sessao.json. Fora de uma sessão HTTP (testes/CLI) devolve "".
    """
    try:
        atual = _SESSAO_HTTP_ATUAL
        if isinstance(atual, dict) and atual.get("url_arranque"):
            return str(atual["url_arranque"])
    except Exception:
        pass
    return ""


def assistente_publico() -> dict:
    return assistente.publico()


def guardar_assistente(dados: dict) -> dict:
    return assistente.guardar(dados)


def aparencia_publica() -> dict:
    """Preferências de aparência (tema/cor de destaque) já normalizadas."""
    ap = assistente.preferencias_aparencia()
    return {"aparencia": ap, "tema": ap["tema"], "cor_destaque": ap["cor_destaque"]}


def guardar_aparencia(dados: dict) -> dict:
    """Guarda tema/cor_destaque com validação estrita (rota dedicada)."""
    return assistente.guardar_aparencia(dados)


def exportar_definicoes_api(dados: dict | None = None) -> dict:
    """Exporta as definições portáteis para um único JSON (sem segredos).

    O destino é sempre escolhido pelo servidor (Transferências/Documentos do
    utilizador); nunca aceita um caminho arbitrário vindo do cliente.
    """
    from . import definicoes
    if dados is not None and not isinstance(dados, dict):
        raise ErroPreparacao("pedido-invalido", "Pedido de exportação inválido.")
    return definicoes.exportar_definicoes()


def importar_definicoes_api(dados: dict) -> dict:
    """Importa definições a partir do conteúdo JSON enviado (validação fail-closed)."""
    from . import definicoes
    if not isinstance(dados, dict):
        raise ErroPreparacao("pedido-invalido", "Pedido de importação inválido.")
    conteudo = dados.get("definicoes")
    if isinstance(conteudo, (str, bytes)):
        return definicoes.importar_definicoes(conteudo)
    objeto = dados.get("documento") if isinstance(dados.get("documento"), dict) else None
    if objeto is None:
        raise ErroPreparacao("definicoes-invalidas", "Não recebi o conteúdo das definições a importar.")
    return definicoes.importar_definicoes(objeto)


# ---- predefinições rápidas de 1 clique (v0.9.2 Fase 3) --------------------

def predefinicoes_estado() -> dict:
    from . import predefinicoes
    return predefinicoes.estado()


def guardar_predefinicao(dados: dict) -> dict:
    from . import predefinicoes
    return predefinicoes.guardar(dados)


def atualizar_predefinicao(dados: dict) -> dict:
    from . import predefinicoes
    return predefinicoes.atualizar(dados)


def remover_predefinicao(pid) -> dict:
    from . import predefinicoes
    return predefinicoes.remover(pid)


def aplicar_predefinicao(pid) -> dict:
    from . import predefinicoes
    return predefinicoes.aplicar(pid)


# ---- preparação em lote (v0.9.2 Fase 4) -----------------------------------

def criar_lote(dados: dict) -> dict:
    from . import lote
    return lote.criar(dados)


def executar_lote(lote_id: str) -> dict:
    from . import lote
    return lote.executar(lote_id)


def obter_lote(lote_id: str) -> dict:
    from . import lote
    return lote.obter(lote_id)


def listar_lotes(limite: int = 50) -> dict:
    from . import lote
    return lote.listar(limite)


def continuar_sem_reparar_lote(lote_id: str, item_id) -> dict:
    from . import lote
    return lote.continuar_sem_reparar(lote_id, item_id)


def cancelar_lote(lote_id: str) -> dict:
    from . import lote
    return lote.cancelar(lote_id)


def limpar_lote(lote_id: str) -> dict:
    from . import lote
    return lote.limpar(lote_id)


def migracao_info() -> dict:
    p = dados_dir() / "migracao.json"
    obj = ler_json_ficheiro(p, AUSENTE, codigo="migracao-corrompida",
                            descricao="relatório de migração (migracao.json)")
    if obj is AUSENTE:
        return {}
    if not isinstance(obj, dict):
        raise ErroPreparacao(
            "migracao-corrompida",
            "O ficheiro migracao.json existe mas não contém um objeto JSON; "
            "não foi substituído por valores por omissão.",
        )
    return obj


def escritas_manifesto() -> dict:
    return escritas.manifesto()


def testar_ia(dados: dict) -> dict:
    """Testa a ligação à IA (API ou LLM local) sem gravar a chave. Devolve sempre um resultado simples."""
    if not isinstance(dados, dict):
        raise ErroPreparacao("ia-config-invalida", "Configuração de IA inválida.")
    provedor = str(dados.get("provider") or "").strip() or None
    modelo = str(dados.get("model") or "").strip() or None
    chave = dados.get("api_key")
    if not isinstance(chave, str) or not chave.strip():
        chave = None
    base_url = dados.get("base_url")
    if not isinstance(base_url, str) or not base_url.strip():
        base_url = None
    return testar_conexao(provedor=provedor, modelo=modelo, chave=chave, base_url=base_url)


def abrir_pasta_api(dados: dict) -> dict:
    if not isinstance(dados, dict):
        raise ErroPreparacao("pedido-invalido", "Pedido inválido.")
    tipo = str(dados.get("tipo") or "dados")
    if tipo == "saida":
        return escritas.abrir_pasta_saida(str(dados.get("plano_id") or ""))
    if tipo == "saidas":
        return escritas.abrir_pasta_saidas()
    if tipo == "dados":
        return escritas.abrir_pasta_dados()
    if tipo == "backups":
        p = backups_dir()
        p.mkdir(parents=True, exist_ok=True)
        return escritas.abrir_no_explorador(p)
    if tipo == "definicoes":
        # v0.9.1 Fase 2: abre a pasta onde o export de definições foi gravado
        # (pasta indicada pelo servidor, nunca um caminho arbitrário). Só
        # aceita a pasta de Transferências/Documentos do utilizador ou uma
        # pasta que contenha um export PrintPilot de definições.
        pasta = str(dados.get("pasta") or "").strip()
        if not pasta:
            raise ErroPreparacao("pasta-invalida", "Indica a pasta das definições.")
        p = Path(pasta).expanduser().resolve()
        if not p.is_dir():
            raise ErroPreparacao("pasta-inexistente", "Não encontrei a pasta das definições.")
        casa = Path.home().resolve()
        permitidas = {(casa / "Downloads").resolve(), (casa / "Documents").resolve()}
        tem_export = any(p.glob("PrintPilot-definicoes-*.json"))
        if p not in permitidas and not tem_export:
            raise ErroPreparacao("pasta-invalida", "A pasta indicada não é uma pasta de definições PrintPilot.")
        return escritas.abrir_no_explorador(p)
    if tipo == "diagnostico":
        # 0.9.2: os diagnósticos vivem exclusivamente em <dados>/diagnosticos.
        # Só essa pasta interna pode ser aberta (nunca Downloads/Documentos
        # nem um caminho arbitrário do cliente).
        from motor import diagnostico as _diag
        pasta = str(dados.get("pasta") or "").strip()
        if not pasta:
            raise ErroPreparacao("pasta-invalida", "Indica a pasta do diagnóstico.")
        p = Path(pasta).expanduser().resolve()
        if not p.is_dir():
            raise ErroPreparacao("pasta-inexistente", "Não encontrei a pasta do diagnóstico.")
        permitida = _diag.diagnosticos_dir().resolve()
        dentro = False
        try:
            p.relative_to(permitida)
            dentro = True
        except ValueError:
            dentro = False
        if not dentro:
            raise ErroPreparacao("pasta-invalida",
                                 "A pasta indicada não é a pasta interna de diagnósticos do PrintPilot.")
        return escritas.abrir_no_explorador(p)
    raise ErroPreparacao("pasta-invalida", "Tipo de pasta desconhecido.")


_CAMPOS_PESQUISA_PLANOS = (
    "nome_ficheiro", "plano_id", "marca", "objetivo", "bico_mm", "tipo", "ia", "criado_em",
    "tipo_peca", "nota_utilizador",
)


def _item_listagem_plano(p: Path) -> dict:
    try:
        pl = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as e:
        raise ErroPreparacao(
            "plano-corrompido",
            f"O ficheiro de plano {p.name} existe mas não é legível ou não contém JSON válido; "
            "não foi ignorado em silêncio. Corrige ou remove o ficheiro.",
        ) from e
    if not isinstance(pl, dict) or not pl.get("plano_id"):
        raise ErroPreparacao(
            "plano-corrompido",
            f"O ficheiro de plano {p.name} existe mas não tem a forma esperada (objeto com plano_id).",
        )
    return {
        "plano_id": pl["plano_id"], "criado_em": pl.get("criado_em"), "atualizado_em": pl.get("atualizado_em"),
        "tipo": pl.get("tipo"), "objetivo": (pl.get("opcoes") or {}).get("objetivo"),
        "bico_mm": (pl.get("opcoes") or {}).get("bico_mm"),
        "tipo_peca": ler_tipo_peca((pl.get("opcoes") or {}).get("tipo_peca")),
        "nota_utilizador": ler_nota_utilizador((pl.get("opcoes") or {}).get("nota_utilizador")),
        "marca": (pl.get("opcoes") or {}).get("marca") or (pl.get("fonte") or {}).get("marca") or "Anycubic",
        "marca_id": (pl.get("opcoes") or {}).get("marca_id") or (pl.get("fonte") or {}).get("marca_id") or "anycubic",
        "nome_ficheiro": ((pl.get("analise") or {}).get("ficheiro") or {}).get("nome", ""),
        "pode_aplicar": bool(pl.get("pode_aplicar")), "ia": (pl.get("ia") or {}).get("estado"),
        "aplicado": bool(pl.get("aplicado_em")), "validado": bool((pl.get("validacao") or {}).get("valido")),
        "aberto": bool(pl.get("aberto_em")),
    }


def listar_planos(limite: int = 30, q: str | None = None) -> list[dict]:
    d = dados_dir() / "planos"
    if not d.is_dir():
        return []
    return listar_recentes(d, limite, q, _CAMPOS_PESQUISA_PLANOS, _item_listagem_plano)


def obter_plano_publico(pid: str) -> dict:
    plano = carregar_plano(pid)
    p = _caminho_plano(pid)
    return _anexar_sha(plano, p)


def relatorio_plano(pid: str, formato: str = "html"):
    """Relatório HTML/PDF imprimível de um plano de preparação normal."""
    from motor.malha import caixa, ler_malha, validar_malha
    from motor.relatorio_prep import agora_iso, preview_dados, renderizar_relatorio

    plano = carregar_plano(pid)
    sha_plano = _sha_file(_caminho_plano(pid))
    op = plano.get("opcoes") or {}
    fonte = plano.get("fonte") or {}
    rel = None
    if plano.get("relatorio") and Path(plano["relatorio"]).is_file():
        try:
            rel = json.loads(Path(plano["relatorio"]).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            rel = None
    validacao = plano.get("validacao") or {}
    hashes = [("SHA-256 do ficheiro original", plano.get("sha256_original")),
              ("SHA-256 do plano", sha_plano)]
    if plano.get("saida_3mf_sha256"):
        hashes.append(("SHA-256 do 3MF preparado", plano["saida_3mf_sha256"]))
    if rel and isinstance(rel.get("hashes"), dict):
        for k, v in rel["hashes"].items():
            hashes.append((f"Relatório de aplicação — {k}", v))
    identificacao = [
        ("Plano", plano.get("plano_id")), ("Tipo", plano.get("tipo")),
        ("Trabalho / ficheiro", (plano.get("ficheiro_original") or {}).get("nome")
         or Path(str(plano.get("caminho_entrada") or "")).name),
        ("Criado em", plano.get("criado_em")), ("Aplicado em", plano.get("aplicado_em") or "—"),
        ("Pasta de saída", plano.get("pasta_saida") or "—"),
    ]
    pintura = (plano.get("analise") or {}).get("pintura") or {}
    sugestao_tipo = (plano.get("analise") or {}).get("sugestao_tipo") or {}
    cabimento = plano.get("cabimento") if isinstance(plano.get("cabimento"), dict) else {}
    dims_mm = cabimento.get("dimensoes_mm") if isinstance(cabimento.get("dimensoes_mm"), list) else None
    dims_cm = cabimento.get("dimensoes_cm") if isinstance(cabimento.get("dimensoes_cm"), list) else None
    mesa = cabimento.get("mesa") if isinstance(cabimento.get("mesa"), dict) else {}
    dim_info = []
    if dims_mm and len(dims_mm) == 3:
        dim_info.append(("Dimensões (mm)", " × ".join(f"{float(v):.1f}" for v in dims_mm)))
    if dims_cm and len(dims_cm) == 3:
        dim_info.append(("Dimensões (cm)", " × ".join(f"{float(v):.2f}" for v in dims_cm)))
    if mesa.get("disponivel"):
        dim_info.append(("Mesa real da impressora (mm)", f"{mesa.get('x_mm')} × {mesa.get('y_mm')} × {mesa.get('z_mm')}"))
    if cabimento.get("excede"):
        dim_info.append(("Cabe na mesa", "Não — excede em " + ", ".join(cabimento.get("excede") or [])))
    elif cabimento.get("cabe") is True:
        dim_info.append(("Cabe na mesa", "Sim (X, Y e Z)"))
    elif cabimento:
        dim_info.append(("Cabe na mesa", "Não foi possível confirmar: " + str(cabimento.get("motivo_cabimento") or "")))
    parametros = [
        *dim_info,
        ("Marca", op.get("marca")), ("Impressora", op.get("impressora_rotulo") or op.get("impressora")),
        ("Bico", f"{op.get('bico_mm')} mm"), ("Objetivo", op.get("objetivo")),
        ("Tipo de peça", rotulo_tipo_peca(op.get("tipo_peca"))),
        *([("Tipo provável (sugestão)", f"{rotulo_tipo_peca(sugestao_tipo.get('tipo_provavel'))} · confiança: {sugestao_tipo.get('confianca') or 'indeterminada'} · {sugestao_tipo.get('motivo') or ''}".strip())]
          if isinstance(sugestao_tipo, dict) and sugestao_tipo.get("tipo_provavel")
          and ler_tipo_peca(op.get("tipo_peca")) == "auto" else []),
        *([("Nota de contexto", ler_nota_utilizador(op.get("nota_utilizador")))]
          if ler_nota_utilizador(op.get("nota_utilizador")) else []),
        ("Suporte candidato", op.get("suporte_variante") or "—"),
        ("Estado IA", (plano.get("ia") or {}).get("estado") if isinstance(plano.get("ia"), dict) else None),
        ("Pintura/cores no original", f"{pintura.get('atributos', 0)} atributo(s)" if pintura else "—"),
        ("Ligação à impressora", "nenhuma — nunca imprime nem envia para a impressora"),
    ]
    perfis = [
        ("Tipo de perfis", fonte.get("tipo")), ("Slicer", fonte.get("slicer") or op.get("slicer")),
        ("Origem dos perfis", fonte.get("fonte_perfis") or "—"),
        ("Máquina", fonte.get("maquina") or op.get("impressora")),
        ("Processo", fonte.get("processo") or "—"),
        ("Filamentos", ", ".join(fonte.get("filamentos") or []) or "—"),
    ]
    avisos = []
    for a in list(plano.get("avisos") or []):
        if isinstance(a, dict) and a.get("mensagem") and a["mensagem"] not in avisos:
            avisos.append(a["mensagem"])
    if rel and isinstance(rel.get("avisos"), list):
        for a in rel["avisos"]:
            msg = a.get("mensagem") if isinstance(a, dict) else a
            if isinstance(msg, str) and msg not in avisos:
                avisos.append(msg)
    preview = None
    alvo = None
    if plano.get("saida_3mf") and Path(plano["saida_3mf"]).is_file():
        alvo = Path(plano["saida_3mf"])
    elif str(plano.get("caminho_entrada") or "").lower().endswith(".stl") and Path(str(plano["caminho_entrada"])).is_file():
        alvo = Path(plano["caminho_entrada"])
    if alvo is not None:
        try:
            malha, _meta = ler_malha(alvo)
            val = validar_malha(malha)
            (x0, y0, z0), (x1, y1, z1) = caixa(malha)
            preview = preview_dados({
                "partes": [{
                    "dimensoes_mm": {"x": round(x1 - x0, 3), "y": round(y1 - y0, 3), "z": round(z1 - z0, 3)},
                    "volume_mm3": round(val["volume_mm3"], 2), "papel_conectores": "modelo único",
                }],
            }, [malha], largura=640, altura=440)
        except Exception:
            preview = None
    checklist = [
        "Confirmar que o ficheiro original não foi alterado (SHA-256 acima).",
        "Abrir o 3MF preparado no slicer da marca e confirmar a máquina, o bico, o processo e os filamentos.",
        "Confirmar a orientação, a primeira camada, o brim e eventuais suportes.",
        "Em 3MF pintado/multicor, confirmar as cores dos objetos pintados.",
        "Em 3MF com G-code personalizado, confirmar pausas/trocas de cor e instruções personalizadas.",
        "Confirmar que nada foi impresso nem enviado para a impressora por esta aplicação.",
    ]
    alteracoes_rel = []
    diff = plano.get("diff") if isinstance(plano.get("diff"), dict) else {}
    rotulos_origem = {
        "perfil_oficial": "Perfil oficial", "regra_receita": "Receita determinística",
        "calibracao_bobina": "Calibração aceite da bobina", "ia_validada": "IA validada",
        "correcao_opcional": "Correção opcional pedida",
    }
    for item in (diff.get("alteracoes") or []):
        if not isinstance(item, dict):
            continue
        exp = item.get("explicacao") if isinstance(item.get("explicacao"), dict) else {}
        alteracoes_rel.append({
            "chave": item.get("rotulo") or item.get("chave") or "—",
            "chave_tecnica": item.get("chave") or "",
            "de": item.get("de"), "para": item.get("para"), "unidade": item.get("unidade") or "",
            "resumo_de": item.get("resumo_de") or "",
            "resumo_para": item.get("resumo_para") or "",
            "completo_de": item.get("completo_de") or "",
            "completo_para": item.get("completo_para") or "",
            "valor_longo": bool(item.get("valor_longo")),
            "tabela_interna": bool(item.get("tabela_interna")),
            "origem": rotulos_origem.get(str(item.get("origem") or ""), "Perfil oficial"),
            "origem_codigo": item.get("origem"),
            "o_que": exp.get("o_que") or "", "porque": exp.get("porque") or "",
            "compromisso": exp.get("compromisso") or "",
            "motivo": item.get("motivo") or "",
        })
    try:
        from motor.glossario import termos_relevantes_para_plano, termos_relevantes_para_texto

        gl = termos_relevantes_para_plano(plano)
        texto_rel = " ".join(str(x) for x in avisos) + " " + " ".join(f"{k} {v}" for k, v in parametros)
        for t in termos_relevantes_para_texto(texto_rel):
            if t not in gl:
                gl.append(t)
        if not gl:
            gl = []
        glossario_rel = gl[:10]
    except Exception:
        glossario_rel = []
    ctx = {
        "titulo": "Relatório de preparação",
        "subtitulo": f"{(plano.get('ficheiro_original') or {}).get('nome') or Path(str(plano.get('caminho_entrada') or '')).name} · plano {str(pid)[:8]}",
        "gerado_em": agora_iso(), "versao_app": VERSAO,
        "identificacao": identificacao, "parametros": parametros, "perfis": perfis,
        "glossario": glossario_rel,
        "cortes": [], "partes": [{
            "indice": 1, "papel": "3MF" if plano.get("tipo") == "3mf" else "STL",
            "dimensoes_mm": (preview["partes"][0].get("dimensoes_mm") if preview else None),
            "volume_mm3": (preview["partes"][0].get("volume_mm3") if preview else None),
            "validado": validacao.get("valido") is True,
            "tempo_s": None, "material_g": None,
            "arquivo_3mf": Path(plano["saida_3mf"]).name if plano.get("saida_3mf") else None,
        }],
        "hashes": hashes, "avisos": avisos, "checklist": checklist,
        "alteracoes": alteracoes_rel,
    }
    return renderizar_relatorio(ctx, preview, formato, f"relatorio_{str(pid)[:8]}")


# ---- presets de trabalho, lote, comparação, IA controlada e migração ------

CAMPOS_PRESET_TRABALHO = ("bico_mm", "objetivo", "impressora", "marca_id", "suporte_variante", "usar_ia",
                          "tipo_peca", "nota_utilizador")


def _caminho_presets_trabalho() -> Path:
    return dados_dir() / "presets_trabalho.json"


def _ler_documento_presets() -> dict:
    p = _caminho_presets_trabalho()
    obj = ler_json_ficheiro(p, AUSENTE, codigo="presets-corrompidos",
                            descricao="ficheiro de presets de trabalho (presets_trabalho.json)")
    if obj is AUSENTE:
        return {"schema": 1, "revisao": 0, "presets": [], "_originais": []}
    if not isinstance(obj, dict) or not isinstance(obj.get("presets"), list):
        raise ErroPreparacao(
            "presets-corrompidos",
            "O ficheiro de presets de trabalho existe mas não tem a forma esperada "
            "(objeto com a lista 'presets'); não foi substituído por valores por omissão.",
        )
    revisao = obj.get("revisao", 0)
    if isinstance(revisao, bool) or not isinstance(revisao, int) or revisao < 0:
        raise ErroPreparacao(
            "presets-corrompidos",
            "O ficheiro de presets de trabalho tem um número de revisão inválido; não foi substituído por valores por omissão.",
        )
    lista = obj["presets"]
    if any(not isinstance(x, dict) or not x.get("id") or not x.get("nome") for x in lista):
        raise ErroPreparacao(
            "presets-corrompidos",
            "O ficheiro de presets de trabalho contém uma entrada sem id/nome; não foi substituído por valores por omissão.",
        )
    # Lote 1: presets antigos não traziam tipo_peca/nota_utilizador. A vista
    # devolvida assume os valores por omissão; a forma original fica em
    # "_originais" para que gravar um preset nunca materialize defaults em
    # entradas antigas só por leitura.
    return {"schema": 1, "revisao": revisao, "presets": _vista_presets(lista),
            "_originais": lista}


def _vista_presets(lista: list[dict]) -> list[dict]:
    """Cópia de leitura dos presets com os defaults do Lote 1, sem mutar a origem."""
    vista: list[dict] = []
    for item in lista:
        copia = dict(item)
        op = copia.get("opcoes")
        if isinstance(op, dict):
            copia_op = dict(op)
            copia_op["tipo_peca"] = ler_tipo_peca(copia_op.get("tipo_peca"))
            copia_op["nota_utilizador"] = ler_nota_utilizador(copia_op.get("nota_utilizador"))
            copia["opcoes"] = copia_op
        vista.append(copia)
    return vista


def _sha_presets(revisao: int, lista: list[dict]) -> str:
    return hashlib.sha256(
        json.dumps({"revisao": revisao, "presets": lista}, ensure_ascii=False, sort_keys=True,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def estado_presets_trabalho() -> dict:
    """Lista os presets com a revisão/SHA canónicos para CAS pelo cliente."""
    doc = _ler_documento_presets()
    return {"presets": doc["presets"], "revisao": doc["revisao"],
            "sha256": _sha_presets(doc["revisao"], doc["presets"])}


def listar_presets_trabalho() -> list[dict]:
    return _ler_documento_presets()["presets"]


def _gravar_presets_trabalho(lista: list[dict], revisao: int) -> None:
    _escrita_atomica(_caminho_presets_trabalho(),
                     _json({"schema": 1, "revisao": int(revisao), "presets": lista,
                            "atualizado_em": _agora()}))


def _bloqueio_presets():
    return bloquear(f"presets:{_caminho_presets_trabalho().resolve()}", timeout=30.0,
                    descricao="presets de trabalho")


def _verificar_cas_presets(dados: dict, revisao: int, lista: list[dict]) -> None:
    cas_revisao = dados.get("revisao")
    cas_sha = dados.get("sha256")
    if cas_revisao is None and cas_sha is None:
        return
    atual_sha = _sha_presets(revisao, lista)
    ok = True
    if cas_revisao is not None:
        if isinstance(cas_revisao, bool):
            ok = False
        else:
            try:
                ok = ok and int(cas_revisao) == revisao
            except (TypeError, ValueError):
                ok = False
    if cas_sha is not None:
        ok = ok and str(cas_sha).strip().lower() == atual_sha
    if not ok:
        raise ErroPreparacao(
            "preset-conflito",
            "Os presets de trabalho mudaram entretanto; atualiza a lista antes de gravares. Nada foi alterado.",
            {"revisao": revisao, "sha256": atual_sha},
        )


def guardar_preset_trabalho(dados: dict) -> dict:
    if not isinstance(dados, dict):
        raise ErroPreparacao("pedido-invalido", "Pedido de preset inválido.")
    nome = str(dados.get("nome") or "").strip()
    if not (1 <= len(nome) <= 80):
        raise ErroPreparacao("preset-invalido", "Indica um nome para o preset (1 a 80 caracteres).")
    opcoes = dados.get("opcoes") if isinstance(dados.get("opcoes"), dict) else {}
    limpo: dict = {}
    for k in CAMPOS_PRESET_TRABALHO:
        if k not in opcoes or opcoes[k] is None:
            continue
        v = opcoes[k]
        if k == "bico_mm":
            v = str(v).replace(",", ".").strip()
            if v not in BICOS:
                raise ErroPreparacao("preset-invalido", "Bico inválido no preset (0.25, 0.4 ou 0.6).")
        elif k == "usar_ia":
            v = bool(v)
        elif k == "tipo_peca":
            v = validar_tipo_peca(v)
        elif k == "nota_utilizador":
            v = validar_nota_utilizador(v)
        else:
            v = str(v).strip()
            if len(v) > 200:
                raise ErroPreparacao("preset-invalido", "Um valor do preset é demasiado longo.")
        limpo[k] = v
    if not limpo:
        raise ErroPreparacao("preset-invalido", "O preset não tem opções de trabalho válidas.")
    pid = str(dados.get("id") or "").strip()
    if pid and len(pid) > 64:
        raise ErroPreparacao("preset-invalido", "Identificador de preset inválido.")
    with _bloqueio_presets():
        doc = _ler_documento_presets()
        lista = list(doc["presets"])
        crua = doc.get("_originais", lista)
        revisao = doc["revisao"]
        _verificar_cas_presets(dados, revisao, lista)
        existente = next((p for p in lista if p.get("id") == pid), None) if pid else None
        if existente is None:
            if any(str(p.get("nome") or "").casefold() == nome.casefold() for p in lista):
                raise ErroPreparacao("preset-duplicado", "Já existe um preset de trabalho com esse nome.")
            pid = pid or uuid.uuid4().hex[:12]
        agora = _agora()
        item = {
            "id": pid, "nome": nome, "opcoes": limpo,
            "criado_em": (existente or {}).get("criado_em") or agora, "atualizado_em": agora,
        }
        if existente is not None:
            crua = [item if p.get("id") == pid else p for p in crua]
        else:
            crua = list(crua) + [item]
        nova_revisao = revisao + 1
        _gravar_presets_trabalho(crua, nova_revisao)
    vista = _vista_presets(crua)
    preset_vista = next(p for p in vista if p.get("id") == pid)
    return {"preset": preset_vista, "presets": vista, "revisao": nova_revisao,
            "sha256": _sha_presets(nova_revisao, vista)}


def remover_preset_trabalho(pid: str, revisao=None, sha256=None) -> dict:
    dados = {}
    if revisao is not None:
        dados["revisao"] = revisao
    if sha256 is not None:
        dados["sha256"] = sha256
    with _bloqueio_presets():
        doc = _ler_documento_presets()
        vista = doc["presets"]
        crua = doc.get("_originais", vista)
        _verificar_cas_presets(dados, doc["revisao"], vista)
        novos_vista = [p for p in vista if p.get("id") != str(pid or "")]
        if len(novos_vista) == len(vista):
            raise ErroPreparacao("preset-inexistente", "O preset de trabalho indicado não existe.")
        novos_crua = [p for p in crua if p.get("id") != str(pid or "")]
        nova_revisao = doc["revisao"] + 1
        _gravar_presets_trabalho(novos_crua, nova_revisao)
    vista_final = _vista_presets(novos_crua)
    return {"removidos": len(vista) - len(novos_vista), "presets": vista_final,
            "revisao": nova_revisao, "sha256": _sha_presets(nova_revisao, vista_final)}


def propor_lote(trabalho_ids, bico: str = "0.4", objetivo: str = "equilibrado",
                usar_ia: bool = False, impressora: str | None = None,
                tipo_peca: str | None = None, nota_utilizador: str | None = None) -> dict:
    """Modo lote: propõe (sem aplicar) um plano por trabalho, com o mesmo bico/objetivo.

    Cada item é independente: uma falha num trabalho não impede os restantes.
    Nunca aplica, imprime, envia ou altera o original; a confirmação + SHA
    continua a ser exigida por plano no fluxo normal.
    """
    if not isinstance(trabalho_ids, list) or not trabalho_ids:
        raise ErroPreparacao("lote-invalido", "Indica pelo menos um trabalho para o modo lote.")
    if len(trabalho_ids) > 20:
        raise ErroPreparacao("lote-invalido", "O modo lote aceita no máximo 20 trabalhos por pedido.")
    tipo_peca, nota_utilizador = normalizar_metadados(tipo_peca, nota_utilizador)
    impressora_validada = _validar_impressora(impressora)
    itens: list[dict] = []
    for tid in trabalho_ids:
        tid_s = str(tid or "")
        try:
            t = obter_trabalho(tid_s)
            plano = propor_trabalho(tid_s, str(bico or "0.4"), str(objetivo or "equilibrado"), bool(usar_ia),
                                    impressora=impressora_validada, _validada=True,
                                    tipo_peca=tipo_peca, nota_utilizador=nota_utilizador)
            itens.append({
                "trabalho_id": tid_s, "nome": t["nome"], "ok": True,
                "plano_id": plano.get("plano_id"), "pode_aplicar": bool(plano.get("pode_aplicar")),
                "bloqueios": [b.get("codigo") for b in (plano.get("bloqueios") or []) if isinstance(b, dict)],
                "ia": (plano.get("ia") or {}).get("estado"),
            })
        except ErroPreparacao as e:
            itens.append({"trabalho_id": tid_s, "ok": False, "erro": {"codigo": e.codigo, "mensagem": e.mensagem}})
        except Exception as e:  # nunca deixar um item rebentar o lote inteiro
            itens.append({"trabalho_id": tid_s, "ok": False,
                          "erro": {"codigo": "erro-interno", "mensagem": f"Falha inesperada ({type(e).__name__})."}})
    return {
        "itens": itens, "total": len(itens), "ok": sum(1 for i in itens if i["ok"]),
        "falhas": sum(1 for i in itens if not i["ok"]),
        "nunca_aplicou": True,
        "nota": "Modo lote só propõe planos; cada plano tem de ser revisto e confirmado individualmente com o SHA.",
    }


def comparar_planos_lado_a_lado(pid_a: str, pid_b: str) -> dict:
    """Comparação lado a lado de dois planos (parâmetros, estado e configuração)."""
    from motor.preparar import _BOOKKEEPING

    a = carregar_plano(pid_a)
    b = carregar_plano(pid_b)

    def resumo(pl: dict) -> dict:
        op = pl.get("opcoes") or {}
        return {
            "plano_id": pl.get("plano_id"), "tipo": pl.get("tipo"), "criado_em": pl.get("criado_em"),
            "impressora": op.get("impressora"), "marca": op.get("marca"), "bico_mm": op.get("bico_mm"),
            "objetivo": op.get("objetivo"), "suporte_variante": op.get("suporte_variante"),
            "ia": (pl.get("ia") or {}).get("estado"), "pode_aplicar": bool(pl.get("pode_aplicar")),
            "aplicado": bool(pl.get("aplicado_em")), "validado": bool((pl.get("validacao") or {}).get("valido")),
            "bloqueios": [x.get("codigo") for x in (pl.get("bloqueios") or []) if isinstance(x, dict)],
            "n_avisos": len(pl.get("avisos") or []),
            "original_sha256": pl.get("sha256_original"),
            "saida_3mf_sha256": pl.get("saida_3mf_sha256"),
        }

    def config(pl: dict) -> dict:
        if pl.get("tipo") == "3mf":
            cfg = (pl.get("_interno") or {}).get("config_final")
            if isinstance(cfg, dict):
                return {k: v for k, v in cfg.items() if k not in _BOOKKEEPING and k != "different_settings_to_system"}
        ov = (pl.get("_interno") or {}).get("overrides")
        return dict(ov) if isinstance(ov, dict) else {}

    ca, cb = config(a), config(b)
    difs = []
    for k in sorted(set(ca) | set(cb)):
        va, vb = ca.get(k), cb.get(k)
        if va != vb:
            difs.append({"chave": k, "a": va, "b": vb})
    iguais = {
        "tipo": a.get("tipo") == b.get("tipo"),
        "impressora": (a.get("opcoes") or {}).get("impressora") == (b.get("opcoes") or {}).get("impressora"),
        "bico_mm": (a.get("opcoes") or {}).get("bico_mm") == (b.get("opcoes") or {}).get("bico_mm"),
        "objetivo": (a.get("opcoes") or {}).get("objetivo") == (b.get("opcoes") or {}).get("objetivo"),
        "original_sha256": a.get("sha256_original") == b.get("sha256_original"),
    }
    return {"a": resumo(a), "b": resumo(b), "iguais": iguais,
            "config_diferencas": difs[:300], "config_diferencas_total": len(difs)}


def rejeitar_sugestoes_ia(pid: str, chaves=None) -> dict:
    """Recalcula o plano de origem sem as sugestões da IA indicadas (ou sem nenhuma)."""
    plano = carregar_plano(pid)
    sugestoes = plano.get("ia_sugestoes")
    if not isinstance(sugestoes, dict) or not sugestoes:
        raise ErroPreparacao("ia-sem-sugestoes", "Este plano não tem sugestões de IA guardadas para rejeitar.")
    if chaves is None:
        restantes: dict = {}
    elif isinstance(chaves, (list, tuple, set)):
        rejeitar = {str(x) for x in chaves}
        restantes = {k: v for k, v in sugestoes.items() if k not in rejeitar}
    else:
        raise ErroPreparacao("pedido-invalido", "As chaves a rejeitar têm de ser uma lista de nomes.")
    fid = str((plano.get("ficheiro_original") or {}).get("trabalho_id") or "")
    if not fid:
        raise ErroPreparacao("ia-origem-desconhecida",
                             "O plano não guarda o trabalho de origem para recalcular sem as sugestões rejeitadas.")
    t = obter_trabalho(fid)
    op = plano.get("opcoes") or {}
    base = propor(t["caminho"], ler_slots(), str(op.get("bico_mm") or "0.4"),
                  str(op.get("objetivo") or "equilibrado"),
                  impressora=op.get("impressora") or _impressora_atual(),
                  tipo_peca=ler_tipo_peca(op.get("tipo_peca")),
                  nota_utilizador=ler_nota_utilizador(op.get("nota_utilizador")))
    motivos = plano.get("ia_motivos") if isinstance(plano.get("ia_motivos"), dict) else {}
    ia = {
        "estado": "ok" if restantes else "rejeitada",
        "ajustes": restantes,
        "motivos": {k: v for k, v in motivos.items() if k in restantes},
        "avisos": [], "consumo": None,
    }
    novo = aplicar_ia_ao_plano(base, ia)
    novo["plano_id"] = plano["plano_id"]
    novo["ficheiro_original"] = plano.get("ficheiro_original") or {"nome": t["nome"], "trabalho_id": fid}
    novo["rejeicao_ia"] = {
        "em": _agora(), "rejeitadas": sorted(set(sugestoes) - set(restantes)),
        "restantes": sorted(restantes),
    }
    p, _sha = salvar_plano(novo)
    return {"plano": _anexar_sha(novo, p), "rejeicao_ia": novo["rejeicao_ia"]}


def backup_migracao(motivo: str = "manual") -> dict:
    from . import migracao
    return migracao.criar_backup_migracao(dados_dir(), str(motivo or "manual"))


def rollback_migracao(confirmado: bool = False, backup: str | None = None) -> dict:
    from . import migracao
    return migracao.rollback_migracao(backup, confirmar=confirmado is True, destino=dados_dir())


def analisar_trabalho(tid: str, bico: str, objetivo: str) -> dict:
    t = obter_trabalho(tid)
    slots = ler_slots()
    res = analisar(t["caminho"], slots, str(bico or "0.4"), str(objetivo or "equilibrado"),
                   impressora=_impressora_atual())
    res["trabalho"] = {"trabalho_id": t["trabalho_id"], "nome": t["nome"]}
    return res


def _ia_fallback(codigo: str, mensagem: str) -> dict:
    cfg = ler_config()
    return {"estado": "fallback", "codigo": codigo, "mensagem": mensagem, "ajustes": {}, "motivos": {}, "avisos": [],
            "consumo": None, "fornecedor": cfg.get("provider"), "modelo": cfg.get("model"), "obtido_em": _agora()}


def propor_trabalho(tid: str, bico: str, objetivo: str, usar_ia: bool = True,
                    impressora: str | None = None, _validada: bool = False,
                    tipo_peca: str | None = None, nota_utilizador: str | None = None,
                    _slots=None, comparar: bool = True) -> dict:
    t = obter_trabalho(tid)
    # O lote passa o retrato validado dos seus filamentos sem tocar no
    # slots.json global; o fluxo unitário continua a ler os slots ativos.
    slots = normalizar_slots(_slots) if _slots is not None else ler_slots()
    tipo_peca, nota_utilizador = normalizar_metadados(tipo_peca, nota_utilizador)
    impressora_validada = impressora if _validada else _validar_impressora(impressora)
    imp = impressora_validada or _impressora_atual()
    base = propor(t["caminho"], slots, str(bico or "0.4"), str(objetivo or "equilibrado"),
                  impressora=imp, tipo_peca=tipo_peca, nota_utilizador=nota_utilizador)
    usar_ia = bool(usar_ia)
    if usar_ia and base.get("pode_aplicar"):
        try:
            ia = pedir_ia(base)
        except Exception as e:  # nunca deixar a IA impedir o plano por regras
            ia = _ia_fallback("ia-erro", f"A chamada à IA falhou ({type(e).__name__}); continuo só com as regras.")
        plano = aplicar_ia_ao_plano(base, ia)
    else:
        plano = base
        if not usar_ia:
            plano["ia"] = {"estado": "nao_solicitada", "codigo": "ia-nao-solicitada", "mensagem": "A IA não foi usada neste plano."}
        else:
            plano["ia"] = {"estado": "nao_executada", "codigo": "ia-plano-bloqueado", "mensagem": "O plano tem bloqueios; a IA não foi chamada."}
    if comparar:
        try:
            comp = comparar_plano(plano)
        except Exception as e:
            comp = {"disponivel": False, "executado": False, "motivo": f"A comparação de fatiamento falhou ({type(e).__name__}); o plano por regras mantém-se.", "antes": None, "depois": None, "diferenca": None}
    else:
        # A comparação é informativa e pode fatiar duas cópias; o lote não a
        # executa para não multiplicar fatiamentos nem abrir janelas.
        comp = {"disponivel": False, "executado": False,
                "motivo": "A comparação de fatiamento não é executada no modo lote.",
                "antes": None, "depois": None, "diferenca": None}
    plano["comparacao"] = comp
    if not comp.get("disponivel") and ("Sem Slicer" in str(comp.get("motivo") or "") or "Sem Bambu Studio" in str(comp.get("motivo") or "")):
        m = marca_de_impressora((plano.get("opcoes") or {}).get("impressora"), (plano.get("opcoes") or {}).get("marca_id"))
        codigo_aviso = "sem-slicer-next" if m.id == "anycubic" else "sem-slicer"
        if not any(a.get("codigo") == codigo_aviso for a in plano.get("avisos", []) if isinstance(a, dict)):
            texto = ("Sem Slicer Next instalado: o ficheiro foi preparado com os perfis incluídos, mas não houve fatiamento de teste nem comparação antes/depois."
                     if m.id == "anycubic" else
                     f"Sem {m.slicer_nome} instalado: o ficheiro foi preparado com os perfis oficiais, mas não houve fatiamento de teste nem comparação antes/depois.")
            plano.setdefault("avisos", []).append({
                "codigo": codigo_aviso, "nivel": "aviso", "mensagem": texto,
            })
    plano["ficheiro_original"] = {"nome": t["nome"], "trabalho_id": t["trabalho_id"]}
    p, sha = salvar_plano(plano)
    pub = _anexar_sha(plano, p)
    return pub


def aplicar_plano(pid: str, confirmado: bool, sha256_plano: str, correcoes=None, remocoes=None,
                  operacoes=None, reorganizar=None, otimizador=None) -> dict:
    with bloquear(f"plano:{_caminho_plano(pid).resolve()}", timeout=120.0, descricao="aplicação do plano"):
        return _aplicar_plano_sem_lock(pid, confirmado, sha256_plano, correcoes, remocoes, operacoes, reorganizar, otimizador)


def _anotar_remocao_gcode_no_diff(plano: dict, remocoes: dict, info: dict | None) -> None:
    """Regista a remoção do G-code personalizado estrangeiro em «o que muda no ficheiro»."""
    if not remocoes.get("gcode_personalizado_estrangeiro"):
        return
    diff = plano.setdefault("diff", {})
    alt = diff.setdefault("alteracoes", [])
    existentes = {item.get("chave") for item in alt if isinstance(item, dict)}
    info = info if isinstance(info, dict) else {}
    removidos = info.get("removidos") or []
    if "gcode_personalizado_estrangeiro_removido" in existentes:
        return
    antes_txt = f"{len(removidos)} membro(s) de G-code personalizado da marca original" if removidos else "G-code personalizado da marca original"
    alt.append({
        "chave": "gcode_personalizado_estrangeiro_removido", "rotulo": "G-code personalizado da marca original",
        "de": antes_txt, "para": "removido da cópia nova", "unidade": "",
        "motivo": "Remoção opcional pedida na revisão: o G-code vinha de outra família de slicer ou de origem indeterminada.",
        "origem": "correcao_opcional",
        "explicacao": {
            "o_que": "Os blocos de G-code personalizado da marca original foram retirados da cópia nova.",
            "porque": "Comandos escritos para outra marca ou impressora podem causar pausas estranhas ou falhas na impressora de destino.",
            "compromisso": "A geometria, a pintura, as placas e os perfis mantêm-se; o G-code de máquina do perfil oficial de destino não é afetado. O original não foi alterado.",
        },
    })
    diff["contagem"] = {
        "alteradas": len(alt),
        "adicionadas": len(diff.get("adicionadas") or []),
        "removidas": len(diff.get("removidas") or []),
        "mantidas": len(diff.get("mantidas") or []),
    }


def _anotar_correcoes_no_diff(plano: dict, correcoes: dict, info: dict | None) -> None:
    """Regista as correções geométricas aplicadas no resumo «o que muda no ficheiro»."""
    diff = plano.setdefault("diff", {})
    alt = diff.setdefault("alteracoes", [])
    existentes = {item.get("chave") for item in alt if isinstance(item, dict)}
    info = info if isinstance(info, dict) else {}
    if correcoes.get("escala_polegadas"):
        before = info.get("dimensoes_originais_mm") or []
        after = info.get("dimensoes_transformadas_mm") or []
        if "geometria_escala_polegadas" not in existentes:
            alt.append({
                "chave": "geometria_escala_polegadas", "rotulo": "Escala (polegadas para milímetros)",
                "de": " × ".join(f"{float(x):.1f}" for x in before) + " mm" if len(before) == 3 else "escala original",
                "para": " × ".join(f"{float(x):.1f}" for x in after) + " mm" if len(after) == 3 else "×25,4",
                "unidade": "", "motivo": "Correção opcional pedida na revisão: a peça parecia estar em polegadas; a cópia nova foi convertida (×25,4).",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "A geometria da cópia nova foi multiplicada por 25,4 para passar de polegadas para milímetros.",
                    "porque": "A maior dimensão era inferior a 10 mm, o que costuma indicar um erro de unidades.",
                    "compromisso": "O original não foi alterado; confirma as dimensões finais e o perfil do slicer.",
                },
            })
    if correcoes.get("assentar_mesa"):
        z0 = info.get("z_min_antes_mm")
        if "geometria_assentar_mesa" not in existentes:
            alt.append({
                "chave": "geometria_assentar_mesa", "rotulo": "Assento na mesa (Z=0)",
                "de": f"Z mínimo {float(z0):.2f} mm" if isinstance(z0, (int, float)) else "base fora de Z=0",
                "para": "Z mínimo 0,00 mm", "unidade": "",
                "motivo": "Correção opcional pedida na revisão: a cópia nova foi deslocada em Z para a base tocar na mesa.",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "A cópia nova foi deslocada verticalmente para o ponto mais baixo ficar em Z=0.",
                    "porque": "A base da peça estava fora da mesa (Z mínimo diferente de 0).",
                    "compromisso": "As dimensões em X, Y e Z mantêm-se; só a posição vertical mudou na cópia.",
                },
            })
    diff["contagem"] = {
        "alteradas": len(alt),
        "adicionadas": len(diff.get("adicionadas") or []),
        "removidas": len(diff.get("removidas") or []),
        "mantidas": len(diff.get("mantidas") or []),
    }


def _anotar_malhas_no_diff(plano: dict, operacoes: dict, reorganizar: bool, info: dict | None) -> None:
    """Regista reparação, simplificação e reorganização no resumo «o que muda»."""
    info = info if isinstance(info, dict) else {}
    diff = plano.setdefault("diff", {})
    alt = diff.setdefault("alteracoes", [])
    existentes = {item.get("chave") for item in alt if isinstance(item, dict)}
    malha = info.get("malha") if isinstance(info.get("malha"), dict) else {}
    r_rep = malha.get("reparacao") if isinstance(malha.get("reparacao"), dict) else {}
    if operacoes.get("reparar"):
        if "malha_reparacao" not in existentes:
            antes = malha.get("antes") or {}
            depois = malha.get("depois") or {}
            if r_rep.get("limpa"):
                de_txt, para_txt = "malha já limpa", "sem alteração (reparação não necessária)"
            else:
                de_txt = f"{antes.get('triangulos', '?')} triângulos, {antes.get('vertices', '?')} vértices"
                para_txt = f"{depois.get('triangulos', '?')} triângulos, {depois.get('vertices', '?')} vértices"
            alt.append({
                "chave": "malha_reparacao", "rotulo": "Reparação geométrica da malha", "de": de_txt, "para": para_txt,
                "unidade": "", "motivo": "Reparação opcional pedida na revisão: faces degeneradas, orientação e furos simples corrigidos só na cópia nova.",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "A malha da cópia nova foi limpa: faces degeneradas/duplicadas removidas, orientação corrigida e furos simples fechados.",
                    "porque": "A malha original tinha problemas que podiam gerar uma peça inválida ou falhas no fatiamento.",
                    "compromisso": "O ficheiro original nunca é alterado; confirma a peça no slicer antes de imprimir.",
                },
            })
    if operacoes.get("reparar_pecas"):
        if "malha_reparacao" not in existentes:
            rp = info.get("reparacao_pecas") if isinstance(info.get("reparacao_pecas"), dict) else {}
            pecas = rp.get("pecas_reparadas") if isinstance(rp.get("pecas_reparadas"), list) else []
            nomes = ", ".join(str(p.get("nome") or p.get("objeto") or "?") for p in pecas[:8])
            if len(pecas) > 8:
                nomes += f" (+{len(pecas) - 8})"
            antes = rp.get("antes") or {}
            depois = rp.get("depois") or {}
            alt.append({
                "chave": "malha_reparacao", "rotulo": "Reparação geométrica seletiva por peça",
                "de": f"{antes.get('triangulos', '?')} triângulos no 3MF",
                "para": f"{depois.get('triangulos', '?')} triângulos; peças reparadas: {nomes or '—'}",
                "unidade": "",
                "motivo": "Reparação seletiva pedida na revisão: só as peças escolhidas com defeitos reais foram reparadas na cópia nova; as restantes peças, pintura, transformações e metadados ficam intactos.",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "A malha de cada peça escolhida foi limpa (faces degeneradas removidas, orientação corrigida e furos simples fechados) e as restantes peças ficaram byte a byte iguais.",
                    "porque": "Num 3MF com várias peças, reparar só as que têm defeitos evita mexer na pintura e nos atributos das outras.",
                    "compromisso": "O ficheiro original nunca é alterado; confirma as peças reparadas no slicer antes de imprimir.",
                },
            })
    if operacoes.get("simplificar"):
        if "malha_simplificacao" not in existentes:
            antes = malha.get("antes") or {}
            depois = malha.get("depois") or {}
            nivel = str(operacoes.get("simplificar"))
            r_s = malha.get("simplificacao") if isinstance(malha.get("simplificacao"), dict) else {}
            alt.append({
                "chave": "malha_simplificacao", "rotulo": f"Simplificação da malha (nível {nivel})",
                "de": f"{antes.get('triangulos', '?')} triângulos" if antes else "geometria original",
                "para": f"{depois.get('triangulos', '?')} triângulos" if depois else "geometria simplificada",
                "unidade": "", "motivo": "Simplificação opcional pedida na revisão: menos triângulos mantendo a forma e o volume; só na cópia nova.",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "A malha da cópia nova foi simplificada por colapso de arestas com erro quadrático (QEM).",
                    "porque": "Reduzir o número de triângulos torna o ficheiro mais leve e mais rápido de fatiar.",
                    "compromisso": ("O volume ficou próximo do original" + (f" ({r_s.get('volume_ratio')})" if r_s.get("volume_ratio") is not None else "") + ". O original não foi alterado; verifica o detalhe no slicer."),
                },
            })
    if reorganizar:
        r_org = info.get("reorganizacao") if isinstance(info.get("reorganizacao"), dict) else {}
        if "tabuleiros_reorganizados" not in existentes:
            total = r_org.get("total_tabuleiros")
            cores = r_org.get("cores_distintas")
            alt.append({
                "chave": "tabuleiros_reorganizados", "rotulo": "Tabuleiros reorganizados por cor",
                "de": "disposição original", "para": f"{total} tabuleiro(s), {cores} cor(es)",
                "unidade": "", "motivo": "Reorganização opcional pedida na revisão: objetos agrupados por cor em tabuleiros separados.",
                "origem": "correcao_opcional",
                "explicacao": {
                    "o_que": "As peças foram agrupadas por cor (índice de extrusor) em tabuleiros próprios, dentro da mesa da impressora.",
                    "porque": "Separar as cores em tabuleiros evita trocas de filamento dentro da mesma placa.",
                    "compromisso": "A disposição original fica intacta no ficheiro de origem; confirma os tabuleiros no slicer.",
                },
            })
    diff["contagem"] = {
        "alteradas": len(alt),
        "adicionadas": len(diff.get("adicionadas") or []),
        "removidas": len(diff.get("removidas") or []),
        "mantidas": len(diff.get("mantidas") or []),
    }


def _anotar_otimizador_no_diff(plano: dict, otim_norm: dict, info: dict | None) -> None:
    """Regista no diff só os parâmetros que o otimizador mudou de facto."""
    info = info if isinstance(info, dict) else {}
    diff = plano.setdefault("diff", {})
    alt = diff.setdefault("alteracoes", [])
    existentes = {item.get("chave") for item in alt if isinstance(item, dict)}
    for a in info.get("alteracoes") or []:
        if not isinstance(a, dict) or not a.get("chave"):
            continue
        chave = str(a["chave"])
        if chave in existentes:
            continue
        alt.append({
            "chave": chave, "rotulo": a.get("rotulo") or chave,
            "de": a.get("antes"), "para": a.get("depois"),
            "unidade": a.get("unidade") or "",
            "motivo": a.get("motivo") or "Otimizador de parâmetros de impressão (opt-in).",
            "origem": "otimizador_impressao",
            "explicacao": {
                "o_que": "Parâmetro alterado só na cópia nova pelo pacote escolhido no otimizador.",
                "porque": a.get("motivo") or "",
                "compromisso": "O ficheiro original nunca é alterado; confirma o resultado no slicer antes de imprimir.",
            },
        })
        existentes.add(chave)
    diff["contagem"] = {
        "alteradas": len(alt),
        "adicionadas": len(diff.get("adicionadas") or []),
        "removidas": len(diff.get("removidas") or []),
        "mantidas": len(diff.get("mantidas") or []),
    }


def _aplicar_plano_sem_lock(pid: str, confirmado: bool, sha256_plano: str, correcoes=None, remocoes=None,
                            operacoes=None, reorganizar=None, otimizador=None) -> dict:
    plano = carregar_plano(pid)
    p = _caminho_plano(pid)
    if plano.get("aplicado_em"):
        raise ErroPreparacao("plano-ja-aplicado", "Este plano já foi aplicado. Pede um novo plano para criar outra saída; nada foi alterado.")
    sha_atual = _sha_file(p)
    if confirmado is not True:
        raise ErroPreparacao("confirmacao-em-falta", "Marca a confirmação depois de reveres o plano. Nada foi alterado.")
    if sha256_plano != sha_atual:
        raise ErroPreparacao("confirmacao-desatualizada", "O plano mudou depois de ter sido mostrado. Atualiza e revê antes de aplicar; nada foi alterado.")
    run = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    saida_dir = (saidas_dir() / pid / run).resolve()
    from motor.ajustes_geometria import normalizar_correcoes
    from motor.gcode_estrangeiro import normalizar_remocoes
    from motor.malhas_avancado import normalizar_operacoes, normalizar_reorganizacao
    correcoes_norm = normalizar_correcoes(correcoes, plano.get("cabimento"))
    remocoes_norm = normalizar_remocoes(remocoes, plano.get("gcode_estrangeiro"))
    previa_malha = plano.get("malhas_avancado") if isinstance(plano.get("malhas_avancado"), dict) else {}
    operacoes_norm = normalizar_operacoes(operacoes, previa_malha)
    reorganizar_norm = normalizar_reorganizacao(reorganizar, previa_malha).get("reorganizar") is True
    from motor.otimizador_impressao import normalizar_otimizacao

    otim_norm = normalizar_otimizacao(otimizador, plano.get("otimizador"))
    confirmacao = {"aplicar": True, "plano_id": pid, "sha256_plano": sha_atual}
    if any(correcoes_norm.values()):
        confirmacao["correcoes"] = dict(correcoes_norm)
    if any(remocoes_norm.values()):
        confirmacao["remocoes"] = dict(remocoes_norm)
    if any(operacoes_norm.get(k) for k in ("reparar", "simplificar", "reparar_pecas")):
        confirmacao["operacoes"] = dict(operacoes_norm)
    if reorganizar_norm:
        confirmacao["reorganizar"] = True
    if otim_norm.get("pacotes"):
        confirmacao["otimizador"] = {"pacotes": list(otim_norm["pacotes"])}
    res = aplicar(str(p), str(saida_dir), confirmacao=confirmacao)
    # Guardar cópia do plano confirmado na pasta de saída (sem _interno).
    try:
        _escrever_json(saida_dir / "plano_confirmado.json", plano_publico(plano))
    except OSError:
        pass
    try:
        # Se o plano foi alterado por fora durante o trabalho longo, não
        # sobrescrever esse estado e reconciliar a saída recém-publicada.
        if _sha_file(p) != sha_atual:
            raise ErroPreparacao(
                "confirmacao-desatualizada",
                "O plano mudou enquanto estava a ser aplicado. A saída nova foi removida e nada foi confirmado; revê o plano atual.",
            )
        plano["aplicado_em"] = _agora()
        plano["saida_3mf"] = res["arquivo_saida"]
        saida_gravada = Path(res["arquivo_saida"])
        sha_saida_gravada = (_sha_file(saida_gravada) if saida_gravada.is_file()
                             else res.get("arquivo_saida_sha256"))
        plano["saida_3mf_sha256"] = sha_saida_gravada
        plano["pasta_saida"] = res["pasta_saida"]
        plano["perfis_dir"] = res.get("perfis_dir")
        plano["relatorio"] = res.get("relatorio")
        plano["aplicacoes"] = list(plano.get("aplicacoes") or []) + [{
            "aplicado_em": plano["aplicado_em"], "saida_3mf": res["arquivo_saida"], "pasta_saida": res["pasta_saida"],
            "sha256": sha_saida_gravada,
        }]
        if any(correcoes_norm.values()):
            plano["correcoes_geom_aplicadas"] = dict(correcoes_norm)
            plano["correcoes_geom"] = res.get("correcoes_geom")
            if isinstance(res.get("membros_protegidos"), list):
                plano.setdefault("_interno", {})["membros_protegidos"] = res["membros_protegidos"]
            _anotar_correcoes_no_diff(plano, correcoes_norm, res.get("correcoes_geom"))
        if any(remocoes_norm.values()):
            plano["remocoes_gcode_aplicadas"] = dict(remocoes_norm)
            plano["remocoes_gcode"] = res.get("remocoes_gcode")
            if isinstance(res.get("membros_protegidos"), list):
                plano.setdefault("_interno", {})["membros_protegidos"] = res["membros_protegidos"]
            _anotar_remocao_gcode_no_diff(plano, remocoes_norm, res.get("remocoes_gcode"))
        if any(operacoes_norm.get(k) for k in ("reparar", "simplificar", "reparar_pecas")) or reorganizar_norm:
            info_m = res.get("malhas_avancado") if isinstance(res.get("malhas_avancado"), dict) else {}
            if isinstance(info_m.get("reparacao_pecas"), dict):
                info_m["reparacao_pecas"]["ok"] = bool(info_m["reparacao_pecas"].get("pecas_reparadas"))
            plano["malhas_avancado_aplicadas"] = {
                "operacoes": dict(operacoes_norm), "reorganizar": reorganizar_norm,
                "resultado": info_m,
            }
            if isinstance(res.get("membros_protegidos"), list):
                plano.setdefault("_interno", {})["membros_protegidos"] = res["membros_protegidos"]
            _anotar_malhas_no_diff(plano, operacoes_norm, reorganizar_norm, info_m)
        if otim_norm.get("pacotes"):
            info_o = res.get("otimizador") if isinstance(res.get("otimizador"), dict) else {}
            plano["otimizador_aplicado"] = {
                "pacotes": list(otim_norm["pacotes"]), "resultado": info_o,
            }
            if isinstance(res.get("config_final"), dict):
                plano.setdefault("_interno", {})["config_final"] = res["config_final"]
            _anotar_otimizador_no_diff(plano, otim_norm, info_o)
        for k in ("validacao", "validado_em", "aberto_em"):
            plano.pop(k, None)
        p, _ = salvar_plano(plano)
    except Exception:
        shutil.rmtree(saida_dir, ignore_errors=True)
        raise
    pub = _anexar_sha(plano, p)
    return {"resultado": res, "plano": pub}


def validar_plano(pid: str) -> dict:
    with bloquear(f"plano:{_caminho_plano(pid).resolve()}", timeout=180.0, descricao="validação do plano"):
        return _validar_plano_sem_lock(pid)


def _validar_plano_sem_lock(pid: str) -> dict:
    plano = carregar_plano(pid)
    p = _caminho_plano(pid)
    sha_inicial = _sha_file(p)
    saida = plano.get("saida_3mf")
    if not saida or not Path(saida).is_file():
        raise ErroPreparacao("nao-aplicado", "Aplica primeiro o plano; ainda não há um ficheiro preparado para validar.")
    try:
        saida_dir = Path(saida).expanduser().resolve()
        if not dentro_das_saidas(saida_dir):
            raise ValueError("fora das saídas")
    except (OSError, ValueError) as e:
        raise ErroPreparacao(
            "saida-fora-das-saidas",
            "Por segurança, só valido ficheiros preparados dentro da pasta de saídas do projeto.",
        ) from e
    if not saida_dir.is_file():
        raise ErroPreparacao("nao-aplicado", "Aplica primeiro o plano; ainda não há um ficheiro preparado para validar.")
    sha_esperado = plano.get("saida_3mf_sha256")
    sha_antes = _sha_file(saida_dir)
    if sha_esperado and sha_antes != sha_esperado:
        raise ErroPreparacao(
            "saida-alterada-desde-aplicar",
            "O 3MF preparado mudou depois de Aplicar e já não corresponde ao SHA-256 registado no plano. Volta a Aplicar.",
        )
    vdir = (dados_dir() / "validacoes" / pid / (datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6])).resolve()
    vdir.parent.mkdir(parents=True, exist_ok=True)
    res = validar(str(p), str(saida_dir), str(vdir))
    try:
        if _sha_file(p) != sha_inicial:
            raise ErroPreparacao(
                "confirmacao-desatualizada",
                "O plano mudou durante a validação. O resultado novo foi removido; volta a validar o plano atual.",
            )
        sha_validado = res.get("arquivo_saida_sha256")
        if _sha_file(saida_dir) != sha_antes or (sha_validado and sha_validado != sha_antes):
            raise ErroPreparacao(
                "saida-alterada-desde-validar",
                "O 3MF preparado mudou durante a validação. O resultado novo foi removido; volta a validar.",
            )
        if sha_esperado and sha_antes != sha_esperado:
            raise ErroPreparacao(
                "saida-alterada-desde-aplicar",
                "O 3MF preparado já não corresponde ao SHA-256 registado no plano. O resultado novo foi removido.",
            )
        plano["validacao"] = res
        plano["validado_em"] = _agora()
        plano.pop("aberto_em", None)
        p, _ = salvar_plano(plano)
    except Exception:
        shutil.rmtree(vdir, ignore_errors=True)
        raise
    return {"validacao": res, "plano": _anexar_sha(plano, p)}


def abrir_plano_api(pid: str) -> dict:
    with bloquear(f"plano:{_caminho_plano(pid).resolve()}", timeout=180.0, descricao="abertura do plano"):
        return _abrir_plano_api_sem_lock(pid)


def _abrir_plano_api_sem_lock(pid: str) -> dict:
    plano = carregar_plano(pid)
    p = _caminho_plano(pid)
    sha_inicial = _sha_file(p)
    res = abrir_plano(str(p))
    if _sha_file(p) != sha_inicial:
        raise ErroPreparacao(
            "confirmacao-desatualizada",
            "O plano mudou durante a abertura. O ficheiro foi aberto no slicer, mas o estado do plano não foi sobrescrito; revê o plano atual.",
        )
    plano["aberto_em"] = res.get("aberto_em") or _agora()
    plano["abertura"] = res
    p, _ = salvar_plano(plano)
    return {"abertura": res, "plano": _anexar_sha(plano, p)}
