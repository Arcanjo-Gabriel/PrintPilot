"""Propor, Aplicar e Validar (Fase 2).

Propor não escreve no destino nem no original. Aplicar exige um plano já
proposto, volta a confirmar o hash do original e escreve apenas numa pasta
de saída nova. Validar compara o resultado com o plano e tenta fatiar uma
cópia local com as definições embutidas.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from .analisar import _ler_zip
from .calibracoes import CAMPOS as CAMPOS_CALIBRACAO, estado_calibracao_slot
from .caminhos import PROGRAMA, dados_dir
from .ciede2000 import ciede2000, hex_para_lab
from .cores import normalizar_cor
from .erros import ErroPreparacao
from .ficheiro import escrever_json_atomico
from .hashing import sha256_bytes, sha256_ficheiro
from .recomendacoes import BICOS, MATERIAIS, bloqueios_025_por_usos
from .regras import obter_regras
from .tipos_peca import ler_nota_utilizador, ler_tipo_peca, validar_nota_utilizador, validar_tipo_peca
from .tempo import agora_iso
from . import impressoras as _impressoras

RAIZ = PROGRAMA
CONFIG_MEMBRO = "Metadata/project_settings.config"
_BOOKKEEPING = {
    "different_settings_to_system", "inherits", "name", "from", "version", "setting_id",
    "filament_colour", "filament_colour_info", "printer_settings_id", "print_settings_id", "filament_settings_id",
    "printer_model", "printer_variant", "printer_technology", "filament_type", "filament_vendor",
    "print_compatible_printers", "print_compatible_printers_condition",
    "compatible_printers", "compatible_printers_condition",
    "compatible_machine_expression_group", "compatible_process_expression_group",
    "filament_ids", "default_filament_colour", "inherits_group",
    "app_full_name", "app_version", "host_type",
    "printhost_authorization_type", "printhost_ssl_ignore_revoke",
}
_MAQUINA_PREFIXOS = (
    "machine_", "printer_", "printable_", "curr_bed", "bed_", "extruder_", "auxiliary_fan",
    "support_chamber", "single_extruder", "filament_map", "wrapping_", "nozzle_diameter",
)
_FILAMENTO_PREFIXOS = (
    "filament_", "nozzle_temperature", "fan_", "slow_down", "pressure_advance", "temperature_",
    "supertack_", "cool_plate", "hot_plate", "textured_", "eng_plate", "idle_temperature",
    "chamber_", "flush_", "required_nozzle_", "mitigation_for_",
)
_TUNING_STL = {"textured_plate_temp", "textured_plate_temp_initial_layer", "filament_max_volumetric_speed",
               "filament_flow_ratio", "pressure_advance", "nozzle_temperature",
               "nozzle_temperature_initial_layer", "wall_loops", "top_shell_layers",
               "bottom_shell_layers", "sparse_infill_density", "brim_width",
               "seam_position", "elefant_foot_compensation", "spiral_mode"}
_BED_TEMP_KEYS = {"textured_plate_temp", "hot_plate_temp", "cool_plate_temp", "eng_plate_temp",
                  "textured_cool_plate_temp", "supertack_plate_temp"}


def _agora() -> str:
    return agora_iso()


def _sha_bytes(data: bytes) -> str:
    return sha256_bytes(data)


def _sha_file(path: Path) -> str:
    return sha256_ficheiro(path)


def _json_bytes(obj) -> bytes:
    return (json.dumps(obj, ensure_ascii=False, indent=4) + "\n").encode("utf-8")


def _escrever_json(path: Path, obj) -> None:
    escrever_json_atomico(path, obj, indent=4)


def _bloqueio(codigo: str, titulo: str, mensagem: str, passos: list[str] | None = None) -> dict:
    return {"codigo": codigo, "titulo": titulo, "mensagem": mensagem, **({"passos_desbloqueio": passos} if passos else {})}


def _acrescentar_bloqueio(lista: list[dict], b: dict) -> None:
    if not any(x.get("codigo") == b.get("codigo") for x in lista):
        lista.append(b)


def _aviso(codigo: str, mensagem: str, nivel: str = "aviso") -> dict:
    return {"codigo": codigo, "nivel": nivel, "mensagem": mensagem}


def _dedupe_avisos(avisos: list[dict]) -> list[dict]:
    """Remove avisos repetidos (mesmo código e mensagem) sem perder avisos legítimos.

    - Os agregados de cores/materiais (``slot-reutilizado``,
      ``slot-com-varias-cores``, ``mais-de-4-cores``, ``mistura-pla-petg``, …)
      aparecem uma só vez.
    - Um mesmo filamento fora do limite ΔE00 (``cor-pouco-proxima``) aparece
      uma só vez, mesmo que venha da análise e do mapeamento com redações
      diferentes: a chave é ``(código, índice do filamento)`` extraído da
      mensagem quando existe.
    - Os restantes repetem-se apenas se a mensagem for exatamente igual.
    """
    saida: list[dict] = []
    vistos: set = set()
    agregados = {"mistura-pla-petg", "mais-de-4-cores", "slot-reutilizado", "slot-com-varias-cores",
                 "impressora-nao-padrao", "multicolor-sem-ace-confirmado", "multicolor-ams-por-confirmar"}
    import re as _re

    def _filamento(msg) -> str:
        m = _re.search(r"filamento\s+(\d+)", str(msg or ""), _re.I)
        return m.group(1) if m else ""

    def _slot(msg) -> str:
        # "slot físico 2", "slot físico configurado 2" ou "mesmo slot 2"
        m = _re.search(r"slot(?:\s+f[ií]sico)?(?:\s+configurado)?\s+(\d+)", str(msg or ""), _re.I)
        return m.group(1) if m else ""

    for a in avisos or []:
        if not isinstance(a, dict):
            continue
        cod = a.get("codigo")
        msg = str(a.get("mensagem") or "")
        if cod == "cor-pouco-proxima":
            fil = _filamento(msg) or str(a.get("indice_filamento") or a.get("indice_origem") or "")
            chave = (cod, fil) if fil else (cod, msg)
        elif cod in ("slot-com-varias-cores", "slot-reutilizado"):
            # Os dois códigos descrevem o mesmo facto (mesmo slot físico com
            # mais de um filamento). Deduplica por slot: um aviso por slot.
            sl = _slot(msg)
            chave = ("slot-partilhado", sl) if sl else (cod,)
        elif cod in agregados:
            chave = (cod,)
        else:
            chave = (cod, msg)
        if chave in vistos:
            continue
        vistos.add(chave)
        saida.append(a)
    return saida


def _ler_membros(path: Path) -> list[tuple[zipfile.ZipInfo, bytes]]:
    z, _ = _ler_zip(path)
    try:
        membros = []
        for info in z.infolist():
            if info.is_dir():
                continue
            membros.append((info, z.read(info)))
        return membros
    finally:
        z.close()


def _ler_config_de_membros(membros: list[tuple[zipfile.ZipInfo, bytes]]) -> dict | None:
    for info, data in membros:
        if info.filename == CONFIG_MEMBRO:
            try:
                cfg = json.loads(data.decode("utf-8-sig"))
            except (UnicodeDecodeError, ValueError) as e:
                raise ErroPreparacao("config-ilegivel", "As definições internas do 3MF não são JSON legível; não são alteradas.") from e
            if not isinstance(cfg, dict):
                raise ErroPreparacao("config-invalida", "As definições internas do 3MF não são um objeto JSON.")
            return cfg
    return None


def _ler_config_3mf(path: Path) -> dict | None:
    return _ler_config_de_membros(_ler_membros(path))


def _nome_filamento_calibrado(marca_id: str, material: str, maquina: str) -> str:
    from ponte_slicer.marcas import obter_marca
    m = obter_marca(marca_id)
    return f"{m.nome} {material} (calibração do utilizador) @{maquina}"


def _profiles(material: str, bico: str, objetivo: str, impressora: str | None = None) -> tuple[str, str, str]:
    camada = f"{obter_regras()['stl']['objetivos'][objetivo]['camadas'][bico]:.2f}"
    nomes = _impressoras.perfis_para(impressora, bico, material, camada)
    return nomes["maquina"], nomes["processo"], nomes["filamento"]


def _owner(key: str) -> str:
    if key in _BOOKKEEPING:
        return "identidade"
    if key.startswith(_MAQUINA_PREFIXOS):
        return "maquina"
    if key.startswith(_FILAMENTO_PREFIXOS):
        return "filamento"
    return "processo"


def _autor_bambu_consistente(orig_cfg: dict | None) -> bool:
    """O 3MF de origem veio claramente do Bambu Studio/Orca compatível?

    Um projeto de outra marca (ou um fixture que mistura identificadores) não
    deve transpor valores de processo pensados para esse slicer, porque alguns
    são inválidos no perfil oficial de destino e o Bambu Studio rejeita o 3MF.
    """
    cfg = orig_cfg or {}
    printer = str(cfg.get("printer_settings_id") or "")
    model = str(cfg.get("printer_model") or "")
    app = str(cfg.get("app_full_name") or "")
    return (
        printer.casefold().startswith("bambu")
        and (not model or model.casefold().startswith("bambu"))
        and (not app or "bambu" in app.casefold())
    )


def _familia_slicer_cfg(cfg: dict | None) -> str | None:
    """Família de slicer que criou o 3MF (``anycubic``/``bambu``/``orca``).

    Usa os identificadores embutidos pelo slicer (``app_full_name``,
    ``printer_settings_id``, ``printer_model``). Se as fontes discordarem ou
    faltarem, devolve ``None`` (indeterminada) para o chamador falhar fechado
    e não transpor processo.

    Nomes de impressora começados por ``Prusa`` são ambíguos: o OrcaSlicer
    distribui perfis Prusa, mas o PrusaSlicer também usa esses nomes e os
    seus 3MF podem não trazer ``app_full_name``. Sem um indicador positivo
    de Orca, a origem fica indeterminada e o processo não é transposto.
    """
    cfg = cfg or {}
    if not isinstance(cfg, dict) or not cfg:
        return None
    app = str(cfg.get("app_full_name") or "").casefold()
    printer = str(cfg.get("printer_settings_id") or "").casefold()
    model = str(cfg.get("printer_model") or "").casefold()
    sinais: set[str] = set()
    if app:
        if "anycubic" in app:
            sinais.add("anycubic")
        elif "bambu" in app or "bbl" in app:
            sinais.add("bambu")
        elif "orca" in app:
            sinais.add("orca")
        else:
            # Aplicação desconhecida: não dá para confirmar a família.
            return None
    app_orca = "orca" in app
    if not app_orca and (printer.startswith(_PREFIXOS_PRUSA) or model.startswith(_PREFIXOS_PRUSA)):
        # Prusa sem app_full_name Orca: pode ser PrusaSlicer. Falha fechado.
        return None
    if printer:
        if printer.startswith("bambu"):
            sinais.add("bambu")
        elif printer.startswith("anycubic"):
            sinais.add("anycubic")
        elif printer.startswith(_PREFIXOS_ORCA) or (app_orca and printer.startswith(_PREFIXOS_PRUSA)):
            # Só marcas/impressoras que o OrcaSlicer/derivados distribuem são
            # indicador positivo da família Orca. Um nome desconhecido não é
            # assumido como Orca: falha fechado e não transpõe processo.
            sinais.add("orca")
        elif not (app or model):
            # Nem aplicação nem modelo identificam a família: indeterminada.
            return None
    if model:
        if model.startswith("bambu"):
            sinais.add("bambu")
        elif model.startswith("anycubic"):
            sinais.add("anycubic")
        elif model.startswith(_PREFIXOS_ORCA) or (app_orca and model.startswith(_PREFIXOS_PRUSA)):
            sinais.add("orca")
    if len(sinais) != 1:
        # Identidade mista ou ausente: falha fechado (não transpõe processo).
        return None
    return next(iter(sinais))


# Marcas que só o OrcaSlicer/derivados usam nestes nomes. «Prusa» fica à parte:
# ver _PREFIXOS_PRUSA e a verificação fail-closed em _familia_slicer_cfg.
_PREFIXOS_ORCA = ("creality", "elegoo", "voron")
_PREFIXOS_PRUSA = ("prusa",)


def normalizar_parametros_destino(cfg: dict, marca_id: str | None) -> dict:
    """Normaliza parâmetros específicos do slicer de destino (0.9.0).

    O Anycubic Slicer Next substitui o valor legado «enabled» de
    ``ensure_vertical_shell_thickness`` por «ensure_all» ao abrir o 3MF e mostra
    uma caixa de aviso. Normaliza-se só para Anycubic e só esse valor legado;
    as outras marcas e os outros valores ficam intactos. Devolve o próprio
    dicionário (modificado no lugar) para conveniência dos chamadores.
    """
    if isinstance(cfg, dict) and str(marca_id or "").strip().casefold() == "anycubic":
        if str(cfg.get("ensure_vertical_shell_thickness", "")).strip().lower() == "enabled":
            cfg["ensure_vertical_shell_thickness"] = "ensure_all"
    return cfg


def _normalizar_parametros_plano(plano: dict) -> dict:
    """Aplica normalizar_parametros_destino à configuração final de um plano."""
    try:
        interno = plano.get("_interno") or {}
        cfg = interno.get("config_final")
        opcoes = plano.get("opcoes") or {}
        marca = opcoes.get("marca_id") or _impressoras.marca_id(opcoes.get("impressora"))
        if isinstance(cfg, dict):
            normalizar_parametros_destino(cfg, marca)
    except Exception:
        pass
    return plano


def _familia_destino(marca_id: str | None) -> str | None:
    mid = str(marca_id or "").strip().casefold()
    if mid == "anycubic":
        return "anycubic"
    if mid == "bambu":
        return "bambu"
    if mid in ("creality", "prusa", "elegoo", "voron"):
        return "orca"
    return None


def _familia_origem(orig_cfg: dict | None) -> str | None:
    return _familia_slicer_cfg(orig_cfg)


def _compat_material(origem: str, destino: str) -> tuple[bool, str]:
    a, b = (origem or "").strip().upper(), (destino or "").strip().upper()
    if not b:
        return False, "o slot não tem material preenchido"
    if not a:
        return True, "o 3MF não declara material"
    if a == b:
        return True, ""
    compativeis = obter_regras()["materiais"]["compatibilidade"]
    if b in compativeis.get(a, []):
        return True, f"origem {a}, slot {b} (compatibilidade definida nas regras)"
    return False, f"origem {a}, slot {b}"


def _mapear_filamentos(orig_cfg: dict | None, rep: dict, slots: list[dict], bico: str,
                       impressora: str | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """Mapeia cada índice de filamento de origem para um slot da app.

    - Prefere slots cujo material é compatível com o material de origem.
    - Reutiliza slots quando há mais de 4 cores (4 slots configurados) e
      marca explicitamente os dois casos de duas cores no mesmo slot.
    - Só aplica calibração aceite se a marca e a cor da bobina coincidirem
      com as guardadas.
    """
    regras = obter_regras()
    limite_delta = regras["cor"]["delta_e_maximo"]
    marca_id = _impressoras.marca_id(impressora)
    info_marca = _impressoras.marca_info(marca_id)
    slot_ref = "slot da ACE" if marca_id == "anycubic" else "slot (AMS/slots configurados)"
    slicer_ref = "Slicer Next" if marca_id == "anycubic" else info_marca["slicer"]
    cfg = orig_cfg or {}
    cores = cfg.get("filament_colour") if isinstance(cfg.get("filament_colour"), list) else []
    tipos = cfg.get("filament_type") if isinstance(cfg.get("filament_type"), list) else []
    ids = cfg.get("filament_settings_id") if isinstance(cfg.get("filament_settings_id"), list) else []
    if not cores:
        if tipos:
            cores = [""] * len(tipos)
        elif ids:
            cores = [""] * len(ids)
        else:
            cores = [""]
    if len(cores) > 16:
        return [], [_bloqueio("demasiados-filamentos", "Demasiados filamentos", f"O 3MF declara {len(cores)} filamentos; o limite seguro desta fase é 16.")], []
    validos = []
    for s in slots:
        c = normalizar_cor(s.get("cor", ""))
        if c:
            validos.append({**s, "cor": c, "material": str(s.get("material", "")).strip().upper()})
    mapeamento, avisos, bloqueios = [], [], []
    sem_paleta = not bool(cfg.get("filament_colour"))
    if sem_paleta:
        escolhido = next((s for s in validos if s["material"]), None) or (validos[0] if validos else None)
        if escolhido is None:
            _acrescentar_bloqueio(bloqueios, _bloqueio("sem-slot-util", "Sem bobina para usar", f"O 3MF não tem paleta de filamentos. Preenche a cor e o material de pelo menos um {slot_ref} para eu poder escolher um perfil oficial."))
        for i in range(len(cores)):
            if escolhido is None:
                mapeamento.append({"indice_origem": i + 1, "cor_origem": "", "material_origem": "", "slot": None, "delta_e": None, "suficiente": None, "material_compativel": None})
            else:
                item = {
                    "indice_origem": i + 1, "cor_origem": "", "material_origem": "",
                    "slot": escolhido["indice"], "slot_nome": escolhido["nome"], "slot_cor": escolhido["cor"],
                    "slot_material": escolhido["material"], "delta_e": None, "suficiente": None,
                    "material_compativel": True, "nota": "3MF sem paleta: primeiro slot com material preenchido",
                }
                estado = estado_calibracao_slot(escolhido, escolhido["material"], bico, impressora=impressora)
                if estado["estado"] == "ativa":
                    item["calibracao"] = estado["calibracao"]
                elif estado["estado"] == "bobina-alterada":
                    avisos.append(_aviso("calibracao-bobina-alterada", f"Filamento {i + 1}: {estado['mensagem']} A calibração não foi aplicada."))
                mapeamento.append(item)
        if escolhido:
            avisos.append(_aviso("sem-paleta-no-3mf", f"O 3MF não declara cores de filamento; foi escolhido o slot {escolhido['indice']} ({escolhido['nome'] or 'sem nome'}) para o material e a cor.", "info"))
        return mapeamento, avisos, bloqueios
    if not validos:
        _acrescentar_bloqueio(bloqueios, _bloqueio("sem-cores-nos-slots", "Sem cores nos slots", f"O 3MF declara cores de filamento, mas nenhum {slot_ref} tem uma cor reconhecida. Preenche a cor dos slots usados antes de aplicar."))
    usados: dict[int, list[int]] = {}
    for i, cor_orig in enumerate(cores):
        mat_orig = str(tipos[i]).strip() if i < len(tipos) else ""
        item = {"indice_origem": i + 1, "cor_origem": str(cor_orig), "material_origem": mat_orig, "slot": None, "delta_e": None, "suficiente": None, "material_compativel": None}
        cor_norm = normalizar_cor(str(cor_orig))
        if not cor_norm:
            _acrescentar_bloqueio(bloqueios, _bloqueio(f"cor-origem-invalida-{i+1}", "Cor de origem inválida", f"O filamento {i+1} do 3MF declara uma cor inválida ({cor_orig!r}). Não consigo mapear sem adivinhar."))
            mapeamento.append(item); continue
        if not validos:
            mapeamento.append(item); continue
        try:
            lab = hex_para_lab(cor_norm)
            candidatos = [s for s in validos if _compat_material(mat_orig, s["material"])[0]] or validos
            melhor, dist = min(((s, ciede2000(lab, hex_para_lab(s["cor"]))) for s in candidatos), key=lambda p: p[1])
        except ValueError:
            _acrescentar_bloqueio(bloqueios, _bloqueio(f"cor-origem-invalida-{i+1}", "Cor de origem inválida", f"O filamento {i+1} do 3MF tem uma cor que não é possível comparar."))
            mapeamento.append(item); continue
        item.update({"slot": melhor["indice"], "slot_nome": melhor["nome"], "slot_cor": melhor["cor"], "slot_material": melhor["material"], "delta_e": round(dist, 2), "suficiente": dist <= limite_delta})
        if not melhor["material"]:
            _acrescentar_bloqueio(bloqueios, _bloqueio(f"material-slot-vazio-{melhor['indice']}", "Material do slot em falta", f"O filamento {i+1} foi associado ao slot {melhor['indice']}, mas esse slot não tem material. Escolhe PLA, PLA+ ou PETG."))
            item["material_compativel"] = False
        else:
            ok, nota = _compat_material(mat_orig, melhor["material"])
            item["material_compativel"] = ok
            if nota:
                item["nota_material"] = nota
            if not ok:
                _acrescentar_bloqueio(bloqueios, _bloqueio(f"material-incompativel-{i+1}", "Material incompatível", f"O filamento {i+1} declara {mat_orig or 'sem material'}, mas o slot escolhido pela cor é {melhor['material']} ({nota}). Corrige o material do slot ou a bobina; não aplico uma mistura incompatível."))
        if melhor["material"]:
            estado = estado_calibracao_slot(melhor, melhor["material"], bico, impressora=impressora)
            if estado["estado"] == "ativa":
                item["calibracao"] = estado["calibracao"]
            elif estado["estado"] == "bobina-alterada":
                avisos.append(_aviso(
                    "calibracao-bobina-alterada",
                    f"Filamento {i + 1}: {estado['mensagem']} A calibração guardada não foi aplicada; confirma a mudança de bobina no cartão de calibrações.",
                ))
        if dist > limite_delta:
            avisos.append(_aviso("cor-pouco-proxima", f"A cor {cor_norm} do filamento {i+1} está longe do slot {melhor['indice']} ({melhor['cor']}): ΔE00 {dist:.2f}, acima do limite configurado {limite_delta:g}. Podes continuar, mas confirma visualmente."))
        usados.setdefault(melhor["indice"], []).append(i)
        mapeamento.append(item)
    for slot_i, indices in usados.items():
        if len(indices) > 1:
            for i in indices:
                mapeamento[i]["slot_reutilizado"] = True
            avisos.append(_aviso(
                "slot-reutilizado",
                f"Os filamentos {', '.join(str(i + 1) for i in indices)} do 3MF foram associados ao mesmo slot físico {slot_i}; "
                "vão sair com a mesma cor do slot. Confirma se é intencional.",
                "aviso",
            ))
    materiais = {str(m.get("slot_material") or "").strip().upper() for m in mapeamento if m.get("slot") is not None}
    if materiais & {"PLA", "PLA+"} and "PETG" in materiais:
        avisos.append(_aviso(
            "mistura-pla-petg",
            f"Esta impressão mistura PLA/PLA+ com PETG no mesmo trabalho. Confirma no {slicer_ref} temperaturas, ventoinhas e torre de purga; os perfis são aplicados por filamento.",
            "aviso",
        ))
    return mapeamento, avisos, bloqueios


def _classificar_chaves(maquina: str, processo: str, filamentos: list[str], allkeys: list[str],
                        perfil_dir: str | None = None, marca: str | None = None) -> tuple[set[str], set[str], set[str], dict]:
    from ponte_slicer import cli as slicer_cli
    consultas = [
        {"kind": "machine", "name": maquina, "keys": allkeys},
        {"kind": "process", "name": processo, "printer": maquina, "keys": allkeys},
    ]
    vistos = set()
    unicos = []
    for nome in filamentos:
        if nome not in vistos:
            vistos.add(nome)
            unicos.append(nome)
            consultas.append({"kind": "filament", "name": nome, "printer": maquina, "keys": allkeys})
    lote = slicer_cli.consultar_lote(consultas, perfil_dir, marca=marca)
    res = lote["resultados"]
    chaves_maquina = set(res[0]) if isinstance(res[0], dict) else set()
    chaves_processo = set(res[1]) if isinstance(res[1], dict) else set()
    chaves_filamento: set[str] = set()
    for r in res[2:]:
        if isinstance(r, dict):
            chaves_filamento.update(r)
    return chaves_maquina, chaves_processo, chaves_filamento, lote


def _remover_chaves_perigosas(cfg: dict) -> list[str]:
    removidas = []

    def limpar(obj, prefixo=""):
        if isinstance(obj, dict):
            for k in list(obj.keys()):
                caminho = f"{prefixo}.{k}" if prefixo else k
                if str(k).lower() == "post_process":
                    obj.pop(k, None)
                    removidas.append(caminho)
                else:
                    limpar(obj[k], caminho)
        elif isinstance(obj, list):
            for i, x in enumerate(obj):
                limpar(x, f"{prefixo}[{i}]")

    limpar(cfg)
    return removidas


def _montar_diff_3mf(orig: dict | None, final: dict, maquina_keys: set[str], processo_keys: set[str], filamento_keys: set[str], mapeamento: list[dict]) -> dict:
    orig = orig or {}
    alteracoes, removidas, adicionadas, mantidas = [], [], [], []
    for k in sorted(set(orig) | set(final)):
        a, b = orig.get(k, None), final.get(k, None)
        if k in orig and k in final and a == b:
            mantidas.append(k)
            continue
        if k in orig and k not in final:
            if k.lower() == "post_process":
                motivo = "removida por segurança: pós-processamento executaria programas externos"
            elif k in maquina_keys or _owner(k) == "maquina":
                motivo = "definição da máquina de origem substituída pelo perfil oficial da impressora selecionada"
            elif k in filamento_keys or _owner(k) == "filamento":
                motivo = "definição de filamento de origem substituída pelo perfil oficial do material mapeado"
            else:
                motivo = "não suportada nos perfis oficiais de destino; preservada apenas no original"
            removidas.append({"chave": k, "valor_anterior": a, "motivo": motivo})
            continue
        if k not in orig and k in final:
            adicionadas.append({"chave": k, "valor": b, "motivo": "adicionada pelo perfil oficial da impressora selecionada para o bico/material escolhidos"})
            alteracoes.append({"chave": k, "de": None, "para": b, "categoria": "adicionada", "motivo": "adicionada pelo perfil oficial da impressora selecionada"})
            continue
        if k == "different_settings_to_system":
            motivo, cat = "recalculada para listar todas as alterações ao sistema oficial", "controlo"
        elif k == "printer_settings_id":
            motivo, cat = "máquina oficial da impressora selecionada", "maquina"
        elif k == "print_settings_id":
            motivo, cat = "processo oficial da impressora selecionada", "processo"
        elif k == "filament_settings_id":
            motivo, cat = "perfis oficiais dos materiais mapeados nos slots", "filamento"
        elif k in ("filament_colour", "filament_colour_info"):
            motivo, cat = "cores dos slots mapeados por CIEDE2000", "filamento"
        elif k in maquina_keys or _owner(k) == "maquina":
            motivo, cat = "definição da máquina de origem substituída pela oficial selecionada", "maquina"
        elif k in filamento_keys or _owner(k) == "filamento":
            motivo, cat = "definição de filamento substituída pelo perfil oficial do material do slot", "filamento"
        else:
            motivo, cat = "alteração necessária para carregar no perfil oficial selecionado", "processo"
        alteracoes.append({"chave": k, "de": a, "para": b, "categoria": cat, "motivo": motivo})
    return {"alteracoes": alteracoes, "adicionadas": adicionadas, "removidas": removidas, "mantidas": mantidas, "contagem": {"alteradas": len(alteracoes), "adicionadas": len(adicionadas), "removidas": len(removidas), "mantidas": len(mantidas)}}


def _valor_lista(cfg: dict, chave: str, indice: int):
    valor = cfg.get(chave)
    return valor[indice] if isinstance(valor, list) and indice < len(valor) else None


def _definir_lista(cfg: dict, chave: str, indice: int, valor, total: int) -> None:
    lista = cfg.get(chave)
    lista = list(lista) if isinstance(lista, list) else []
    while len(lista) < total:
        lista.append(None)
    lista[indice] = valor
    cfg[chave] = lista


def _texto_config(valor) -> str:
    if isinstance(valor, bool):
        return "true" if valor else "false"
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor)


def _mesmo_valor_config(a, b) -> bool:
    if a is None or b is None:
        return False
    try:
        return abs(float(a) - float(b)) <= 1e-9
    except (TypeError, ValueError):
        return str(a).strip() == str(b).strip()


def _aplicar_calibracoes_config(cfg: dict, base_cfg: dict, mapeamento: list[dict]) -> list[dict]:
    """Aplica calibrações aceites às listas do project_settings.config."""
    conflitos = []
    total = len(mapeamento)
    for i, m in enumerate(mapeamento):
        cal = m.get("calibracao")
        if not cal:
            continue
        for campo, (chave, rotulo, unidade, _min, _max) in CAMPOS_CALIBRACAO.items():
            valor = cal[campo]
            antigo = _valor_lista(base_cfg, chave, i)
            if not _mesmo_valor_config(antigo, valor):
                conflitos.append({
                    "indice_filamento": i + 1, "slot": cal["slot"], "campo": campo, "chave": chave,
                    "rotulo": rotulo, "unidade": unidade, "oficial": antigo, "calibracao": valor,
                    "origem": "calibracao_usuario", "calibracao_id": cal["id"],
                    "origem_calibracao": cal.get("origem") or "medicao",
                })
            _definir_lista(cfg, chave, i, _texto_config(valor), total)
            if campo == "pressure_advance" and "enable_pressure_advance" in cfg:
                _definir_lista(cfg, "enable_pressure_advance", i, "1", total)
    return conflitos


def _plano_3mf(caminho: Path, rep: dict, slots: list[dict], bico: str, objetivo: str, perfil_dir: str | None,
               impressora: str | None = None, tipo_peca: str = "auto", nota_utilizador: str = "") -> dict:
    from ponte_slicer import cli as slicer_cli
    plano_id = str(uuid.uuid4())
    base_imp = _impressoras.base_slicer(impressora) or _impressoras.IMPRESSORA_PADRAO
    marca_id = _impressoras.marca_id(base_imp)
    marca_info = _impressoras.marca_info(marca_id)
    slicer_curto = "Slicer Next" if marca_id == "anycubic" else marca_info["slicer"]
    opcoes = {"bico_mm": bico, "objetivo": objetivo, "slots": slots,
              "tipo_peca": tipo_peca, "nota_utilizador": nota_utilizador,
              "impressora": base_imp, "impressora_rotulo": _impressoras.rotulo(base_imp),
              "marca": marca_info["nome"], "marca_id": marca_id, "backend": marca_info["backend"],
              "slicer": marca_info["slicer"], "perfil_id": base_imp}
    bloqueios = [copy.deepcopy(b) for b in rep.get("bloqueios", [])]
    avisos = list(rep.get("avisos", []))
    if not _impressoras.suporta(base_imp, bico):
        _acrescentar_bloqueio(bloqueios, _bloqueio(
            "impressora-sem-perfil", "Impressora/bico sem perfis oficiais",
            f"A impressora {base_imp} não tem perfis oficiais completos para o bico {bico} mm. Escolhe outro bico ou outra impressora em Avançado > Máquina."))
    if marca_id == "bambu":
        avisos.append(_aviso(
            "impressora-nao-padrao",
            f"Impressora selecionada: {_impressoras.rotulo(base_imp)}. Os perfis oficiais são do Bambu Studio; os ajustes locais das regras (mesa +5 °C, brim, teto de fluxo) foram pensados para a Anycubic Kobra S1 Max e não são aplicados à Bambu. As calibrações só são aplicadas se foram guardadas para esta impressora. Confirma tudo no Bambu Studio.",
            "info"))
    elif base_imp != _impressoras.IMPRESSORA_PADRAO:
        avisos.append(_aviso(
            "impressora-nao-padrao",
            f"Impressora selecionada: {_impressoras.rotulo(base_imp)}. Os perfis oficiais são desta impressora; os ajustes das regras (mesa, brim, teto de fluxo) foram pensados para a Kobra S1 Max e as calibrações só são aplicadas se foram guardadas para esta impressora. Confirma tudo no {marca_info['slicer']}.",
            "info"))
    membros = _ler_membros(caminho)
    orig_cfg = _ler_config_de_membros(membros)
    protegidos = [{"nome": info.filename, "sha256": _sha_bytes(data), "tamanho": len(data)}
                  for info, data in membros if info.filename != CONFIG_MEMBRO]
    mapeamento, avisos_m, bloqueios_m = _mapear_filamentos(orig_cfg, rep, slots, bico, impressora=base_imp)
    avisos += avisos_m
    avisos = _dedupe_avisos(avisos)
    for b in bloqueios_m:
        _acrescentar_bloqueio(bloqueios, b)
    usos_025 = []
    for m in mapeamento:
        if m.get("slot") is None:
            continue
        slot_obj = next((s for s in slots if int(s.get("indice", 0)) == int(m["slot"])), {})
        usos_025.append({"slot": m["slot"], "material": m.get("slot_material", ""),
                         "marca": slot_obj.get("marca", ""), "cor": m.get("slot_cor", ""),
                         "nome": m.get("slot_nome", "")})
    for b in bloqueios_025_por_usos(bico, usos_025, impressora=base_imp):
        _acrescentar_bloqueio(bloqueios, b)
    if len({m.get("slot") for m in mapeamento if m.get("slot") is not None}) > 1:
        if marca_id == "bambu":
            avisos.append(_aviso(
                "multicolor-ams-por-confirmar",
                "O trabalho usa várias cores. Os perfis oficiais Bambu/AMS podem exigir sincronização de slots e calibração de fluxo no Bambu Studio; a compatibilidade física com o AMS não foi validada por esta aplicação. Confirma no Bambu Studio antes de imprimir.",
                "aviso"))
        elif marca_id == "anycubic":
            avisos.append(_aviso(
                "multicolor-sem-ace-confirmado",
                "O trabalho usa várias cores. O sistema ACE 2 Pro só está confirmado na configuração Kobra S1 Max; confirma no Slicer se esta impressora tem sistema multicor compatível. Caso contrário, o ficheiro pode exigir trocas manuais.",
                "aviso"))
        else:
            avisos.append(_aviso(
                "multicolor-orca-por-confirmar",
                f"O trabalho usa várias cores. O sistema multicor desta marca ({marca_info['slicer']}) não foi validado por esta aplicação; confirma a compatibilidade (por exemplo, CFS/MMU) e as trocas de filamento no {marca_info['slicer']}. Caso contrário, o ficheiro pode exigir trocas manuais.",
                "aviso"))
    if bloqueios or not mapeamento:
        return {
            "schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "3mf", "pode_aplicar": False,
            "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
            "opcoes": opcoes,
            "bloqueios": bloqueios, "avisos": avisos, "mapeamento_filamentos": mapeamento,
            "analise": rep, "diff": {"alteracoes": [], "adicionadas": [], "removidas": [], "mantidas": [], "contagem": {"alteradas": 0, "adicionadas": 0, "removidas": 0, "mantidas": 0}},
            "motivo_bloqueio": bloqueios[0]["mensagem"] if bloqueios else "Sem mapeamento de filamentos.",
        }
    try:
        maquina, processo, _ = _profiles("PLA", bico, objetivo, base_imp)
    except LookupError as e:
        _acrescentar_bloqueio(bloqueios, _bloqueio("perfil-oficial-indisponivel", "Perfis oficiais indisponíveis", str(e)))
        return {"schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "3mf", "pode_aplicar": False,
                "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
                "opcoes": opcoes, "bloqueios": bloqueios,
                "avisos": avisos, "mapeamento_filamentos": mapeamento, "analise": rep,
                "diff": {"alteracoes": [], "adicionadas": [], "removidas": [], "mantidas": [], "contagem": {"alteradas": 0, "adicionadas": 0, "removidas": 0, "mantidas": 0}}}
    filamentos_base: list[str] = []
    filamentos_finais: list[str] = []
    for m in mapeamento:
        mat = str(m.get("slot_material") or "").strip().upper()
        if mat not in MATERIAIS:
            _acrescentar_bloqueio(bloqueios, _bloqueio(f"material-oficial-desconhecido-{m['indice_origem']}", "Material sem perfil oficial", f"Não há perfil oficial instalado para {mat!r} no bico {bico}. Nada foi aplicado."))
            continue
        base_mat = _impressoras.material_base_para(base_imp, mat, bico)
        nome_base = _impressoras.filamento_para(base_imp, bico, base_mat)
        if not nome_base:
            _acrescentar_bloqueio(bloqueios, _bloqueio(f"material-oficial-desconhecido-{m['indice_origem']}", "Material sem perfil oficial", f"Não há perfil oficial instalado para {mat!r} no bico {bico} em {base_imp}. Nada foi aplicado."))
            continue
        filamentos_base.append(nome_base)
        if m.get("calibracao"):
            filamentos_finais.append(_nome_filamento_calibrado(marca_id, mat, maquina))
        else:
            filamentos_finais.append(nome_base)
    if bloqueios:
        return {"schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "3mf", "pode_aplicar": False,
                "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
                "opcoes": opcoes, "bloqueios": bloqueios,
                "avisos": avisos, "mapeamento_filamentos": mapeamento, "analise": rep,
                "diff": {"alteracoes": [], "adicionadas": [], "removidas": [], "mantidas": [], "contagem": {"alteradas": 0, "adicionadas": 0, "removidas": 0, "mantidas": 0}}}
    base_dir = dados_dir() / "cache" / "oficial" / plano_id
    try:
        res = slicer_cli.gerar_projeto_oficial(maquina, processo, filamentos_base, output_dir=base_dir, output_name="base", perfil_dir=perfil_dir, marca=marca_id)
        base_cfg = _ler_config_3mf(Path(res["editable_3mf"]))
        if not isinstance(base_cfg, dict) or not base_cfg:
            raise ErroPreparacao("base-oficial-vazia", f"A base oficial gerada pelo {marca_info['slicer']} não contém definições legíveis.")
    except ErroPreparacao as e:
        _acrescentar_bloqueio(bloqueios, _bloqueio("base-oficial-indisponivel", "Base oficial indisponível", e.mensagem))
        return {"schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "3mf", "pode_aplicar": False,
                "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
                "opcoes": opcoes, "bloqueios": bloqueios,
                "avisos": avisos, "mapeamento_filamentos": mapeamento, "analise": rep,
                "diff": {"alteracoes": [], "adicionadas": [], "removidas": [], "mantidas": [], "contagem": {"alteradas": 0, "adicionadas": 0, "removidas": 0, "mantidas": 0}}}
    finally:
        shutil.rmtree(base_dir, ignore_errors=True)
    allkeys = sorted(set(base_cfg) | set(orig_cfg or {}))
    chaves_maquina, chaves_processo, chaves_filamento, lote = _classificar_chaves(maquina, processo, filamentos_base, allkeys, perfil_dir, marca=marca_id)
    final_cfg = copy.deepcopy(base_cfg)
    cores_finais = [m["slot_cor"] for m in mapeamento]
    final_cfg["filament_colour"] = cores_finais
    if "filament_colour_info" in final_cfg:
        final_cfg["filament_colour_info"] = cores_finais
    # Preservar definições do autor que pertencem ao processo; substituir máquina/filamento.
    # Lote 2: só se transpõem chaves de processo quando a família de slicer de
    # origem coincide com a família de destino. Num 3MF de outra família (ou
    # com identidade indeterminada), valores como larguras de linha em % podem
    # ter outra semântica e tornar o projeto inválido no slicer de destino.
    familia_origem = _familia_origem(orig_cfg)
    familia_destino = _familia_destino(marca_id)
    preservar_autor = bool(orig_cfg) and familia_origem is not None and familia_origem == familia_destino
    if orig_cfg and not preservar_autor:
        slicer_destino = marca_info["slicer"]
        avisos.append(_aviso(
            "autor-processo-nao-transposto",
            f"O 3MF de origem não foi criado no {slicer_destino} (ou as definições de impressora não são dessa família de slicer). "
            f"As definições de processo do autor não foram transpostas para o perfil oficial de destino; "
            "a geometria, a pintura, o G-code personalizado e os modificadores foram preservados. "
            "Usa-se o perfil oficial + a receita do tipo de peça. Revê o diff.",
            "aviso"))
    for k, v in ((orig_cfg or {}).items() if preservar_autor else ()):
        if k in _BOOKKEEPING or k == "different_settings_to_system" or k in chaves_maquina or k in chaves_filamento:
            continue
        if k not in base_cfg:
            # Chave que o perfil oficial de destino não expõe (por exemplo,
            # opções específicas de outro slicer/marca): fica só registada em
            # removidas. Copiá-la com outro formato tornaria o 3MF inválido.
            continue
        if isinstance(base_cfg[k], list) != isinstance(v, list):
            if isinstance(base_cfg[k], list):
                v = [v]
            elif isinstance(v, list) and len(v) == 1:
                v = v[0]
            else:
                continue
        if isinstance(base_cfg[k], list) and isinstance(v, list) and len(base_cfg[k]) != len(v):
            # Listas por filamento/extrusor têm de manter o comprimento do perfil de destino.
            continue
        final_cfg[k] = copy.deepcopy(v)
    # Fotografia para a comparação antes/depois: perfil adaptado, ainda sem
    # calibração nem IA. A calibração e a IA são aplicadas por cima.
    cfg_antes = copy.deepcopy(final_cfg)
    _remover_chaves_perigosas(cfg_antes)
    # Lote 2: receita determinística por tipo de peça, limitada ao perfil
    # oficial e sempre antes da calibração aceite (que prevalece) e da IA.
    receita_info: dict | None = None
    if tipo_peca != "auto":
        from .receitas import aplicar_receita_em_config

        perfil_receita = {
            "oficial": {k: base_cfg.get(k) for k in base_cfg
                        if k in chaves_processo or _owner(k) == "processo"},
            "maquina": {k: base_cfg.get(k) for k in ("min_layer_height", "max_layer_height",
                                                       "nozzle_diameter", "printable_height")
                        if k in base_cfg},
            "marca_id": marca_id,
        }
        metricas = (rep.get("medicoes") or {}) if isinstance(rep, dict) else {}
        material_receita = ""
        for mapeado in mapeamento:
            material_receita = str(mapeado.get("slot_material") or "").strip().upper()
            if material_receita:
                break
        rec_res = aplicar_receita_em_config(final_cfg, tipo_peca, objetivo, material_receita,
                                            bico, perfil_receita, metricas)
        receita_info = {
            "tipo_peca": tipo_peca, "alteracoes": rec_res["aplicadas"],
            "ignoradas": rec_res["ignoradas"], "criterios": rec_res["criterios"],
        }
        for a in rec_res["avisos"]:
            avisos.append(_aviso(a.get("codigo", "receita"), a.get("mensagem", ""), a.get("nivel", "info")))
    conflitos_calibracao = _aplicar_calibracoes_config(final_cfg, base_cfg, mapeamento)
    # 0.9.0: normalização de parâmetros do slicer de destino (Anycubic Slicer Next).
    normalizar_parametros_destino(final_cfg, marca_id)
    final_cfg["filament_type"] = [str(m.get("slot_material") or "").strip().upper() for m in mapeamento]
    final_cfg["filament_settings_id"] = list(filamentos_finais)
    # Remover post_process também da base oficial (a chave existe, vazia, no
    # template). Se o autor a tivesse preenchido, o diff abaixo já a classifica
    # como removida por segurança; não a contar duas vezes.
    _remover_chaves_perigosas(final_cfg)
    # Recalcular different_settings_to_system contra o projeto oficial base.
    process_changes, filament_changes, machine_changes = set(), set(), set()
    for k, v in final_cfg.items():
        if k in _BOOKKEEPING or k == "different_settings_to_system":
            continue
        if k in base_cfg and base_cfg[k] == v:
            continue
        if k in chaves_maquina or _owner(k) == "maquina":
            machine_changes.add(k)
        elif k in chaves_filamento or _owner(k) == "filamento":
            filament_changes.add(k)
        else:
            process_changes.add(k)
    marcadores = [";".join(sorted(process_changes))] + [";".join(sorted(filament_changes))] * len(mapeamento) + [";".join(sorted(machine_changes))]
    final_cfg["different_settings_to_system"] = marcadores
    diff = _montar_diff_3mf(orig_cfg, final_cfg, chaves_maquina, chaves_processo, chaves_filamento, mapeamento)
    from .receitas import anotar_diff, explicacao_aviso

    origens_diff: dict[str, str] = {}
    for c in conflitos_calibracao:
        origens_diff[c["chave"]] = "calibracao_bobina"
    for a in (receita_info or {}).get("alteracoes") or []:
        origens_diff.setdefault(a["chave"], "regra_receita")
    anotar_diff(diff, origens_diff, padrao="perfil_oficial")
    for a in avisos:
        if isinstance(a, dict) and a.get("codigo") in (
                "autor-processo-nao-transposto", "vaso-espiral-nao-confirmado",
                "articulada-saliências", "receita-chave-ignorada",
                "tipo-provavel-sugerido"):
            a.setdefault("explicacao", explicacao_aviso(a["codigo"]))
    calibracoes_usadas = []
    for m in mapeamento:
        cal = m.get("calibracao")
        if cal:
            referencia_cal = str(cal.get("origem") or "medicao") == "referencia_oficial"
            calibracoes_usadas.append({
                "indice_filamento": m["indice_origem"], "slot": cal["slot"], "id": cal["id"],
                "nome": cal["nome"], "material": cal["material"], "bico_mm": cal["bico_mm"],
                "data": cal["data"], "fonte": cal["fonte"], "aceite": cal["aceite"],
                "origem": cal.get("origem") or "medicao",
                **({"perfil_oficial": cal["perfil_oficial"]} if cal.get("perfil_oficial") else {}),
            })
            avisos.append(_aviso(
                "calibracao-aplicada",
                (f"A referência oficial aceite do slot {cal['slot']} ({cal['nome']}) foi usada no filamento {m['indice_origem']}: {cal['fonte']} ({cal['data']}). Não é uma medição desta bobina."
                 if referencia_cal else
                 f"A calibração aceite do slot {cal['slot']} ({cal['nome']}) foi usada no filamento {m['indice_origem']}: {cal['fonte']} ({cal['data']})."),
                "info"))
            if str(m.get("slot_material") or "").upper() == "PLA+" and bico == "0.25":
                avisos.append(_aviso(
                    "plaper-025-calibrado",
                    (f"PLA+ 0.25 mm no filamento {m['indice_origem']} usa uma base oficial PLA 0.25 e a referência oficial aceite do slot {cal['slot']}; confirma o resultado no Slicer."
                     if referencia_cal else
                     f"PLA+ 0.25 mm no filamento {m['indice_origem']} usa uma base oficial PLA 0.25 e a calibração aceite do slot {cal['slot']}; confirma o resultado no Slicer."),
                    "info"))
        elif m.get("slot_material") == "PLA+":
            if marca_id == "anycubic":
                avisos.append(_aviso("filamento-pla-plus", "O slot mapeado é PLA+. O perfil oficial Anycubic PLA+ é usado; confirma no Slicer que o material e a temperatura correspondem à bobina real.", "info"))
            elif marca_id == "bambu":
                avisos.append(_aviso("filamento-pla-plus", f"O slot mapeado é PLA+. Foi usado o perfil oficial Bambu mapeado para PLA+; confirma no {marca_info['slicer']} que o material e a temperatura correspondem à bobina real.", "info"))
            else:
                avisos.append(_aviso("filamento-pla-plus", "O slot mapeado é PLA+. Foi usado um perfil oficial compatível com PLA+ do OrcaSlicer; confirma no OrcaSlicer que o material e a temperatura correspondem à bobina real.", "info"))
    if conflitos_calibracao:
        detalhes = "; ".join(f"filamento {c['indice_filamento']} {c['rotulo']}: oficial {c['oficial']} → calibração {c['calibracao']}" for c in conflitos_calibracao)
        if any(c.get("origem_calibracao") == "referencia_oficial" for c in conflitos_calibracao):
            avisos.append(_aviso("calibracao-difere-do-oficial", f"A referência oficial aceite difere do perfil oficial: {detalhes}. O plano usa a referência e mantém o oficial visível.", "aviso"))
        else:
            avisos.append(_aviso("calibracao-difere-do-oficial", f"A calibração aceite difere do perfil oficial: {detalhes}. O plano usa a calibração e mantém o oficial visível.", "aviso"))
    if marca_id == "anycubic":
        fonte_tipo = "perfis oficiais instalados" if lote.get("slicer_instalado") else "cópia incluída dos perfis (sem Slicer Next instalado)"
        fonte_slicer = (lote.get("slicer_versao") or "2.0.0.7") if lote.get("slicer_instalado") else "sem Slicer Next instalado"
    else:
        fonte_tipo = "perfis oficiais instalados" if lote.get("slicer_instalado") else "sem perfis oficiais instalados"
        fonte_slicer = (lote.get("slicer_versao") or "") if lote.get("slicer_instalado") else f"sem {marca_info['slicer']} instalado"
    plano = {
        "schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "3mf", "pode_aplicar": True,
        "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
        "opcoes": opcoes,
        "bloqueios": bloqueios, "avisos": avisos, "mapeamento_filamentos": mapeamento,
        "fonte": {"tipo": fonte_tipo, "slicer": fonte_slicer,
                  "fonte_perfis": lote.get("fonte_perfis"), "data_leitura": datetime.now().date().isoformat(), "maquina": maquina,
                  "processo": processo, "filamentos": filamentos_finais, "filamentos_base": filamentos_base, "calibracoes": calibracoes_usadas,
                  "marca": marca_info["nome"], "marca_id": marca_id, "backend": marca_info["backend"],
                  "slicer_nome": marca_info["slicer"], "perfil_id": base_imp,
                  "origem_perfis": lote.get("origem", "")},
        "diff": diff,
        **({"receita": receita_info} if receita_info is not None else {}),
        "resultado_previsto": {"printer_settings_id": maquina, "print_settings_id": processo, "filament_settings_id": filamentos_finais, "formato": "3MF editável com definições embutidas", "pintura_preservada": True, "gcode_personalizado_preservado": True, "modificadores_preservados": True},
        "calibracoes_usadas": calibracoes_usadas, "conflitos_calibracao": conflitos_calibracao,
        "analise": rep,
        "_interno": {
            "config_final": final_cfg, "membros_protegidos": protegidos,
            "config_antes": cfg_antes, "config_original": copy.deepcopy(orig_cfg or {}),
            "config_base_oficial": copy.deepcopy(base_cfg),
            "chaves": {"maquina": sorted(chaves_maquina), "processo": sorted(chaves_processo), "filamento": sorted(chaves_filamento)},
            "identidades": {"maquina": maquina, "processo": processo, "filamentos": filamentos_finais,
                            "marca_id": marca_id, "backend": marca_info["backend"], "slicer": marca_info["slicer"]},
            "config_original_presente": orig_cfg is not None,
        },
    }
    # v0.9.2 Fase 2: otimizador de parâmetros de impressão — só avaliação
    # (opt-in) para a revisão; nada é aplicado aqui.
    from .otimizador_impressao import avaliar_otimizador, familia_de_marca as _familia_otim

    pintura_tipos = ((rep.get("pintura") or {}).get("por_tipo") or {}) if isinstance(rep, dict) else {}
    cores_mapeadas = {str(m.get("slot_cor") or "").strip().casefold()
                      for m in mapeamento if str(m.get("slot_cor") or "").strip()}
    multicor = len(cores_mapeadas) > 1 or any(
        str(k or "").casefold().startswith("paint_color") or "mmu" in str(k or "").casefold()
        for k in (pintura_tipos or {}))
    plano["otimizador"] = avaliar_otimizador(
        final_cfg, familia=_familia_otim(marca_id),
        materiais=[m.get("slot_material", "") for m in mapeamento], multicor=multicor)
    return plano


def _plano_stl(caminho: Path, rep: dict, slots: list[dict], bico: str, objetivo: str, perfil_dir: str | None,
               impressora: str | None = None, tipo_peca: str = "auto", nota_utilizador: str = "") -> dict:
    plano_id = str(uuid.uuid4())
    base_imp = _impressoras.base_slicer(impressora) or _impressoras.IMPRESSORA_PADRAO
    marca_id = _impressoras.marca_id(base_imp)
    marca_info = _impressoras.marca_info(marca_id)
    slicer_curto = "Slicer Next" if marca_id == "anycubic" else marca_info["slicer"]
    opcoes = {"bico_mm": bico, "objetivo": objetivo, "slots": slots,
              "tipo_peca": tipo_peca, "nota_utilizador": nota_utilizador,
              "impressora": base_imp, "impressora_rotulo": _impressoras.rotulo(base_imp),
              "marca": marca_info["nome"], "marca_id": marca_id, "backend": marca_info["backend"],
              "slicer": marca_info["slicer"], "perfil_id": base_imp}
    bloqueios = [copy.deepcopy(b) for b in rep.get("bloqueios", [])]
    avisos = list(rep.get("avisos", []))
    avisos = _dedupe_avisos(avisos)
    rec = rep.get("recomendacoes_stl") or {}
    if not rec:
        _acrescentar_bloqueio(bloqueios, _bloqueio("sem-recomendacao", "Sem recomendação para STL", "Não foi possível obter definições oficiais para este STL."))
    elif not rec.get("disponivel"):
        _acrescentar_bloqueio(bloqueios, _bloqueio(rec.get("codigo", "recomendacao-indisponivel"), "Recomendação indisponível", rec.get("motivo", "Sem recomendação para STL."), rec.get("passos_desbloqueio")))
    overrides = {}
    alteracoes = []
    mantidas = []
    for ln in rec.get("linhas", []):
        k = ln.get("chave")
        if ln.get("alterado") and k in _TUNING_STL:
            v = ln.get("valor_config", ln.get("sugerido"))
            if k == "sparse_infill_density":
                v = f"{int(round(float(v)))}%"
            overrides[k] = v
            if ln.get("origem") == "calibracao_usuario":
                origen_uniforme = "calibracao_bobina"
            elif ln.get("origem") == "regra_receita":
                origen_uniforme = "regra_receita"
            else:
                origen_uniforme = "perfil_oficial"
            item = {"chave": k, "rotulo": ln.get("rotulo"), "de": ln.get("oficial"), "para": ln.get("sugerido"), "unidade": ln.get("unidade"), "motivo": ln.get("motivo"), "origem": origen_uniforme}
            if ln.get("explicacao"):
                item["explicacao"] = ln.get("explicacao")
            alteracoes.append(item)
        else:
            mantenida = {"chave": k, "rotulo": ln.get("rotulo"), "valor": ln.get("oficial"), "unidade": ln.get("unidade")}
            if ln.get("origem") == "calibracao_usuario":
                mantenida["origem"] = "calibracao_bobina"
            elif ln.get("origem") == "regra_receita":
                mantenida["origem"] = "regra_receita"
            if ln.get("revisar"):
                mantenida.update({"revisar": True, "motivo": ln.get("motivo")})
            mantidas.append(mantenida)
    # Linhas da receita (Lote 2) que não pertencem ao conjunto histórico
    # _TUNING_STL mas são opções de processo seguras e confirmadas no CLI.
    _TUNING_RECEITA_STL = {"layer_height", "seam_position", "brim_type", "enable_support",
                           "support_type", "spiral_mode", "fan_min_speed", "fan_max_speed"}
    for ln in rec.get("linhas", []):
        k = ln.get("chave")
        if k == "ventoinha" or ln.get("origem") != "regra_receita":
            continue
        if k not in _TUNING_RECEITA_STL:
            continue
        v = ln.get("valor_config", ln.get("sugerido"))
        if v is not None:
            overrides[k] = v
    # O CLI escolhe a variante de bico (HS/BRASS) e pode baixar a 1.ª camada
    # de 230 para 220 °C. Fixar as temperaturas oficiais lidas no perfil
    # mantém o projeto aplicado igual à tabela oficial apresentada.
    for ln in rec.get("linhas", []):
        k = ln.get("chave")
        if k in ("nozzle_temperature", "nozzle_temperature_initial_layer") and ln.get("sugerido") is not None:
            v = ln["sugerido"]
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            overrides[k] = v
    for bed_key in list(overrides.keys()):
        if bed_key not in _BED_TEMP_KEYS:
            continue
        # A tabela mostra uma só temperatura de mesa; aplicar às duas
        # (normal e primeira camada) evita a primeira camada ficar a 60 °C
        # quando a sugestão é 65 °C.
        overrides.setdefault(bed_key + "_initial_layer", overrides[bed_key])
    if rec.get("calibracao"):
        # O 0.25 PLA+ parte de um perfil oficial PLA; o tipo de filamento tem
        # de refletir o material real da bobina. As restantes chaves medidas
        # já vêm das linhas com origem calibracao_usuario.
        overrides["filament_type"] = rec.get("material") or rec["calibracao"].get("material")
        if "pressure_advance" in rec["calibracao"]:
            overrides["enable_pressure_advance"] = 1
    fonte = rec.get("fonte") or {}
    filamento_efetivo = (
        _nome_filamento_calibrado(marca_id, rec.get("material"), fonte.get("maquina"))
        if rec.get("calibracao") else fonte.get("filamento")
    )
    diff = {"tipo": "stl: novo projeto oficial da impressora selecionada; não existe configuração de autor para preservar", "alteracoes": alteracoes, "removidas": [], "mantidas": mantidas, "contagem": {"alteradas": len(alteracoes), "adicionadas": 0, "removidas": 0, "mantidas": len(mantidas)}}
    from .receitas import anotar_diff, explicacao_aviso

    origens_stl: dict[str, str] = {}
    for ln in rec.get("linhas", []):
        if ln.get("origem") == "calibracao_usuario":
            origens_stl[ln.get("chave")] = "calibracao_bobina"
        elif ln.get("origem") == "regra_receita":
            origens_stl[ln.get("chave")] = "regra_receita"
    anotar_diff(diff, origens_stl, padrao="perfil_oficial")
    for a in avisos:
        if isinstance(a, dict) and a.get("codigo") in (
                "autor-processo-nao-transposto", "vaso-espiral-nao-confirmado",
                "articulada-saliências", "receita-chave-ignorada",
                "tipo-provavel-sugerido"):
            a.setdefault("explicacao", explicacao_aviso(a["codigo"]))
    if bloqueios:
        return {"schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "stl", "pode_aplicar": False,
                "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
                "opcoes": opcoes, "bloqueios": bloqueios, "avisos": avisos,
                "recomendacoes_stl": rec, "diff": diff, "analise": rep,
                **({"receita": rec.get("receita")} if rec.get("receita") else {}),
                "calibracao": rec.get("calibracao"), "calibracoes_usadas": [rec["calibracao"]] if rec.get("calibracao") else [],
                "conflitos_calibracao": rec.get("conflitos_calibracao", [])}
    plano = {
        "schema": 1, "plano_id": plano_id, "criado_em": _agora(), "tipo": "stl", "pode_aplicar": True,
        "caminho_entrada": str(caminho), "sha256_original": rep["hashes"]["ficheiro_sha256"],
        "opcoes": opcoes,
        "bloqueios": bloqueios, "avisos": avisos, "recomendacoes_stl": rec, "diff": diff, "fonte": fonte,
        **({"receita": rec.get("receita")} if rec.get("receita") else {}),
        "calibracao": rec.get("calibracao"), "calibracoes_usadas": [rec["calibracao"]] if rec.get("calibracao") else [],
        "conflitos_calibracao": rec.get("conflitos_calibracao", []),
        "resultado_previsto": {"maquina": fonte.get("maquina"), "processo": fonte.get("processo"), "filamento": filamento_efetivo, "filamento_base": fonte.get("filamento"), "formato": f"3MF editável gerado pelo {slicer_curto} a partir do STL", "overrides": overrides},
        "analise": rep,
        "_interno": {"overrides": overrides, "maquina": fonte.get("maquina"), "processo": fonte.get("processo"), "filamentos": [fonte.get("filamento")], "filamento_efetivo": filamento_efetivo, "material": rec.get("material"), "slot_material": rec.get("slot_material"), "calibracao": rec.get("calibracao"), "marca_id": marca_id, "backend": marca_info["backend"], "slicer": marca_info["slicer"]},
    }
    from .otimizador_impressao import avaliar_otimizador, familia_de_marca as _familia_otim

    cfg_stl: dict = {}
    for ln in rec.get("linhas", []):
        k = ln.get("chave")
        if not k:
            continue
        v = ln.get("valor_config", ln.get("oficial"))
        if v is not None and v != "":
            cfg_stl[k] = v
    cfg_stl.update(overrides)
    plano["otimizador"] = avaliar_otimizador(
        cfg_stl, familia=_familia_otim(marca_id),
        materiais=[rec.get("material") or rec.get("slot_material") or ""], multicor=False)
    return plano


def propor(caminho: str, slots: list | None = None, bico: str = "0.4", objetivo: str = "funcional",
           perfil_dir: str | None = None, impressora: str | None = None,
           tipo_peca: str | None = None, nota_utilizador: str | None = None) -> dict:
    from .analisar import _normalizar_slots, analisar
    if not caminho:
        raise ErroPreparacao("caminho-vazio", "Não foi indicado nenhum ficheiro.")
    p = Path(caminho).expanduser().resolve()
    if not p.is_file():
        raise ErroPreparacao("ficheiro-inexistente", f"O ficheiro não existe: {p}")
    if p.suffix.lower() not in (".3mf", ".stl"):
        raise ErroPreparacao("extensao-nao-suportada", "Propor só aceita .3mf ou .stl.")
    bico = str(bico or "0.4").replace(",", ".")
    base_imp = _impressoras.base_slicer(impressora) or _impressoras.IMPRESSORA_PADRAO
    if bico not in BICOS:
        raise ErroPreparacao("bico-invalido", "Escolhe um bico de 0.25, 0.4 ou 0.6 mm.")
    objetivo = str(objetivo or "funcional")
    if objetivo not in obter_regras()["stl"]["objetivos"]:
        raise ErroPreparacao("objetivo-invalido", "Objetivo desconhecido.")
    tipo_peca = validar_tipo_peca(tipo_peca)
    nota_utilizador = validar_nota_utilizador(nota_utilizador)
    slots_norm = _normalizar_slots(slots)
    # Normalizar cores reconhecidas antes de as guardar no plano.
    for s in slots_norm:
        c = normalizar_cor(s["cor"])
        if c:
            s["cor"] = c
    rep = analisar(str(p), slots_norm, bico, objetivo, perfil_dir, impressora=base_imp,
                     tipo_peca=tipo_peca, nota_utilizador=nota_utilizador)
    plano = (_plano_3mf(p, rep, slots_norm, bico, objetivo, perfil_dir, impressora=base_imp,
                        tipo_peca=tipo_peca, nota_utilizador=nota_utilizador)
             if p.suffix.lower() == ".3mf"
             else _plano_stl(p, rep, slots_norm, bico, objetivo, perfil_dir, impressora=base_imp,
                             tipo_peca=tipo_peca, nota_utilizador=nota_utilizador))
    try:
        from .ajustes_geometria import anexar_diagnostico

        plano = anexar_diagnostico(plano, p, base_imp, bico)
    except Exception as e:  # o diagnóstico é informativo; nunca impede um plano já válido
        mensagem = e.mensagem if isinstance(e, ErroPreparacao) else f"erro interno ({type(e).__name__})"
        plano.setdefault("avisos", []).append(_aviso("cabimento-diagnostico-falhou", "Não foi possível verificar o cabimento na mesa: " + str(mensagem), "aviso"))
    if p.suffix.lower() == ".3mf":
        try:
            from .gcode_estrangeiro import avaliar, avisos_gcode_estrangeiro

            familia_origem = _familia_origem(_ler_config_3mf(p) or {})
            familia_destino = _familia_destino(_impressoras.marca_id(base_imp))
            info_g = avaliar(p, rep, familia_origem, familia_destino,
                             destino_rotulo=_impressoras.rotulo(base_imp))
            plano["gcode_estrangeiro"] = info_g
            codigos = {a.get("codigo") for a in plano.get("avisos", []) if isinstance(a, dict)}
            for a in avisos_gcode_estrangeiro(info_g):
                if a.get("codigo") not in codigos:
                    plano.setdefault("avisos", []).append(a)
        except Exception as e:  # informativo; nunca impede um plano já válido
            mensagem = e.mensagem if isinstance(e, ErroPreparacao) else f"erro interno ({type(e).__name__})"
            plano.setdefault("avisos", []).append(_aviso("gcode-estrangeiro-diagnostico-falhou", "Não foi possível inspecionar o G-code personalizado: " + str(mensagem), "aviso"))
    # 0.9.0 Fase 3: pré-visualização das operações de malha e da reorganização
    # por cor (só para a revisão; nunca altera o original nem bloqueia o plano).
    try:
        from .malhas_avancado import _leitura_mesa as _mesa_de_config, prever_operacoes

        mesa_mm = None
        cfg_final = (plano.get("_interno") or {}).get("config_final") or {}
        _w, _h, _origem_mesa = _mesa_de_config(cfg_final if isinstance(cfg_final, dict) else {})
        if _w and _h:
            mesa_mm = (_w, _h)
        plano["malhas_avancado"] = prever_operacoes(
            p, mesa_mm=mesa_mm, config_final=cfg_final if isinstance(cfg_final, dict) else None)
    except Exception as e:  # informativo; nunca impede um plano já válido
        mensagem = e.mensagem if isinstance(e, ErroPreparacao) else f"erro interno ({type(e).__name__})"
        plano["malhas_avancado"] = {
            "schema": 1, "tipo": p.suffix.lower().lstrip("."), "disponivel": False,
            "motivo": "Não foi possível calcular a pré-visualização das operações de malha: " + str(mensagem),
            "malha": {"disponivel": False, "motivo": mensagem},
            "reparacao": {"disponivel": False, "motivo": mensagem},
            "simplificacao": {"disponivel": False, "motivo": mensagem, "niveis": {}},
            "reorganizacao": None,
        }
    return plano


def _config_de_plano(plano: dict) -> dict:
    try:
        cfg = plano["_interno"]["config_final"]
    except (KeyError, TypeError):
        raise ErroPreparacao("plano-invalido", "O plano não contém as definições finais. Volta a clicar em Propor.")
    if not isinstance(cfg, dict):
        raise ErroPreparacao("plano-invalido", "As definições finais do plano são inválidas. Volta a clicar em Propor.")
    return cfg


def _escrever_perfis(dest_dir: Path, cfg: dict, ident: dict, chaves: dict, cores: list[str], materiais: list[str],
                     origem_maquina: str = "perfil oficial instalado no Anycubic Slicer Next 2.0.0.7",
                     slicer_ref: str = "Slicer") -> dict:
    pasta = dest_dir / "perfis"
    pasta.mkdir(parents=True, exist_ok=True)
    maquina_keys, processo_keys, filamento_keys = set(chaves.get("maquina", [])), set(chaves.get("processo", [])), set(chaves.get("filamento", []))
    arquivos = {}
    maquina_cfg = {k: cfg[k] for k in sorted(maquina_keys) if k in cfg}
    processo_cfg = {k: cfg[k] for k in sorted(processo_keys) if k in cfg}
    maq_file = pasta / "maquina.json"
    _escrever_json(maq_file, {"tipo": "maquina", "nome": ident["maquina"], "origem": origem_maquina, "configuracao": maquina_cfg})
    proc_file = pasta / "processo.json"
    _escrever_json(proc_file, {"tipo": "processo", "nome": ident["processo"], "origem": "perfil oficial + alterações indicadas no diff", "configuracao": processo_cfg})
    arquivos["maquina"] = maq_file.name
    arquivos["processo"] = proc_file.name
    filheaders = []
    for i, nome in enumerate(ident["filamentos"], 1):
        conf = {k: cfg[k] for k in sorted(filamento_keys) if k in cfg}
        if i - 1 < len(cores):
            conf["filament_colour"] = cores[i - 1]
        fn = pasta / f"filamento_{i}.json"
        _escrever_json(fn, {"tipo": "filamento", "indice": i, "nome": nome, "material_do_slot": materiais[i - 1] if i - 1 < len(materiais) else "", "cor_do_slot": cores[i - 1] if i - 1 < len(cores) else "", "origem": "perfil oficial de filamento + cor do slot mapeado", "configuracao": conf})
        filheaders.append({"indice": i, "nome": nome, "ficheiro": fn.name, "material": materiais[i - 1] if i - 1 < len(materiais) else "", "cor": cores[i - 1] if i - 1 < len(cores) else ""})
    indice = {"schema": 1, "nota": f"Estes ficheiros espelham os perfis efetivamente embutidos no 3MF preparado. Não são instalados no {slicer_ref}; o 3MF leva as definições para abrir diretamente.", "maquina": {"nome": ident["maquina"], "ficheiro": maq_file.name}, "processo": {"nome": ident["processo"], "ficheiro": proc_file.name}, "filamentos": filheaders}
    _escrever_json(pasta / "indice.json", indice)
    return indice


def _membros_protegidos_iguais(orig: list[dict], novo: list[tuple[zipfile.ZipInfo, bytes]]) -> tuple[bool, list[dict]]:
    mapa = {info.filename: _sha_bytes(data) for info, data in novo}
    erros = []
    for item in orig:
        if mapa.get(item["nome"]) != item["sha256"]:
            erros.append({"membro": item["nome"], "esperado": item["sha256"], "encontrado": mapa.get(item["nome"])})
    return not erros, erros


def _escrever_3mf(orig: Path, destino: Path, cfg_final: dict) -> None:
    membros = _ler_membros(orig)
    dados_cfg = _json_bytes(cfg_final)
    viu = False
    with zipfile.ZipFile(destino, "w") as zout:
        for info, data in membros:
            if info.filename == CONFIG_MEMBRO:
                zout.writestr(info, dados_cfg)
                viu = True
            else:
                zout.writestr(info, data)
        if not viu:
            zi = zipfile.ZipInfo(CONFIG_MEMBRO, date_time=(2026, 12, 26, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zout.writestr(zi, dados_cfg)


def _relatorio_plano(plano: dict) -> dict:
    return {k: v for k, v in plano.items() if k not in ("_interno", "analise")}


def _escrever_membros_com_cfg(membros: list[tuple[zipfile.ZipInfo, bytes]], cfg_final: dict, destino: Path) -> None:
    """Escreve um 3MF a partir de membros já preparados, substituindo só a configuração."""
    dados_cfg = _json_bytes(cfg_final)
    viu = False
    with zipfile.ZipFile(destino, "w") as zout:
        for info, data in membros:
            if info.filename == CONFIG_MEMBRO:
                zout.writestr(info, dados_cfg)
                viu = True
            else:
                zout.writestr(info, data)
        if not viu:
            zi = zipfile.ZipInfo(CONFIG_MEMBRO, date_time=(2026, 12, 26, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o600 << 16
            zout.writestr(zi, dados_cfg)


def _reescrever_config_3mf(path: Path, cfg: dict) -> None:
    """Substitui só project_settings.config num 3MF de trabalho, preservando o resto."""
    tmp = path.with_name(path.name + ".cfg-" + uuid.uuid4().hex[:8] + ".tmp")
    try:
        _escrever_3mf(path, tmp, cfg)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def aplicar(plano_path: str, saida_dir: str, perfil_dir: str | None = None, confirmacao: dict | None = None) -> dict:
    from ponte_slicer import cli as slicer_cli
    raw = Path(plano_path).read_bytes()
    sha_plano = hashlib.sha256(raw).hexdigest()
    try:
        plano = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        raise ErroPreparacao("plano-ilegivel", "Não foi possível ler o plano. Volta a clicar em Propor.") from e
    if not isinstance(plano, dict) or plano.get("schema") != 1 or not plano.get("plano_id"):
        raise ErroPreparacao("plano-invalido", "O ficheiro de plano não é válido. Volta a clicar em Propor.")
    if not plano.get("pode_aplicar"):
        motivo = (plano.get("bloqueios") or [{}])[0].get("mensagem") or "O plano tem bloqueios."
        raise ErroPreparacao("plano-bloqueado", f"Aplicar está bloqueado: {motivo}")
    if not isinstance(confirmacao, dict) or confirmacao.get("aplicar") is not True:
        raise ErroPreparacao("confirmacao-em-falta", "Aplicar exige a confirmação explícita do utilizador depois de ver o plano e o diff. Nada foi alterado.")
    if confirmacao.get("plano_id") != plano.get("plano_id"):
        raise ErroPreparacao("confirmacao-de-outro-plano", "A confirmação não pertence a este plano. Revê o plano e confirma de novo.")
    if confirmacao.get("sha256_plano") != sha_plano:
        raise ErroPreparacao("confirmacao-desatualizada", "O plano mudou depois de ter sido mostrado. Revê a versão atual e confirma de novo; nada foi alterado.")
    from .ajustes_geometria import (
        FATOR_POLEGADAS_MM, normalizar_correcoes, transformar_malha_stl, transformar_membros_3mf,
    )
    from .gcode_estrangeiro import normalizar_remocoes, remover_membros_gcode
    from .malhas_avancado import (
        _leitura_mesa as _mesa_de_config_malha, aplicar_operacoes_membros, aplicar_operacoes_stl,
        normalizar_operacoes, normalizar_reorganizacao,
    )
    correcoes = normalizar_correcoes(confirmacao.get("correcoes"), plano.get("cabimento"))
    remocoes = normalizar_remocoes(confirmacao.get("remocoes"), plano.get("gcode_estrangeiro"))
    remover_gcode = remocoes.get("gcode_personalizado_estrangeiro") is True
    previa_malha = plano.get("malhas_avancado") if isinstance(plano.get("malhas_avancado"), dict) else {}
    operacoes_malha = normalizar_operacoes(confirmacao.get("operacoes"), previa_malha)
    reorganizar = normalizar_reorganizacao(confirmacao.get("reorganizar"), previa_malha).get("reorganizar") is True
    fazer_malha = bool(operacoes_malha.get("reparar") or operacoes_malha.get("simplificar")
                       or operacoes_malha.get("reparar_pecas"))
    if reorganizar and plano.get("tipo") != "3mf":
        raise ErroPreparacao("reorganizacao-nao-disponivel", "A reorganização de tabuleiros por cor só está disponível em ficheiros 3MF. Nada foi alterado.")
    from .otimizador_impressao import aplicar_pacotes as _aplicar_otimizador, normalizar_otimizacao as _norm_otim

    otim_norm = _norm_otim(confirmacao.get("otimizador"), plano.get("otimizador"))
    otim_pacotes = list(otim_norm.get("pacotes") or [])
    entrada = Path(plano["caminho_entrada"])
    if not entrada.is_file():
        raise ErroPreparacao("original-desapareceu", "O ficheiro original já não está disponível. Volta a carregá-lo e a propor.")
    if _sha_file(entrada) != plano.get("sha256_original"):
        raise ErroPreparacao("original-alterado", "O ficheiro original mudou desde que foi proposto. Por segurança, volta a clicar em Propor.")
    final_dir = Path(saida_dir).expanduser().resolve()
    if final_dir.exists():
        raise ErroPreparacao("saida-existe", "A pasta de saída já existe. Não vou sobrescrever nada; usa outro plano.")
    final_dir.parent.mkdir(parents=True, exist_ok=True)
    stage = final_dir.with_name(final_dir.name + ".tmp-" + uuid.uuid4().hex[:8])
    stage.mkdir(parents=True, exist_ok=False)
    nome_saida = entrada.stem + "_preparado.3mf"
    opcoes = plano.get("opcoes") or {}
    marca_id = opcoes.get("marca_id") or _impressoras.marca_id(opcoes.get("impressora"))
    marca_info = _impressoras.marca_info(marca_id)
    slicer_ref = "Slicer" if marca_id == "anycubic" else marca_info["slicer"]
    slicer_vis = "Slicer Next" if marca_id == "anycubic" else marca_info["slicer"]
    fonte_plano = plano.get("fonte") or {}
    versao_fonte = str(fonte_plano.get("slicer") or "").strip()
    if versao_fonte.casefold().startswith(marca_info["slicer"].casefold()):
        origem_maquina = "perfil oficial instalado no " + versao_fonte
    elif versao_fonte and "sem " not in versao_fonte.casefold():
        origem_maquina = f"perfil oficial instalado no {marca_info['slicer']} {versao_fonte}"
    else:
        origem_maquina = f"perfil oficial instalado no {marca_info['slicer']}"
    try:
        resultado_extra = {}
        if plano["tipo"] == "3mf":
            cfg = _config_de_plano(plano)
            normalizar_parametros_destino(cfg, marca_id)
            otim_info = None
            if otim_pacotes:
                cfg, otim_info = _aplicar_otimizador(cfg, plano.get("otimizador"), otim_pacotes)
            interno = plano["_interno"]
            if otim_info is not None:
                interno["config_final"] = cfg
            if any(correcoes.values()) or remover_gcode or fazer_malha or reorganizar:
                interno = copy.deepcopy(interno)
                membros_orig = _ler_membros(entrada)
                membros_novos = membros_orig
                if any(correcoes.values()):
                    from .ajustes_geometria import eh_3mf_simples_seguro

                    verif = eh_3mf_simples_seguro(entrada)
                    if not verif.get("ok"):
                        raise ErroPreparacao("correcao-3mf-nao-segura", "As correções geométricas não são seguras neste 3MF"
                                             + (": " + str(verif.get("motivo")) if verif.get("motivo") else "") + ". Nada foi alterado.")
                    membros_novos, info_t = transformar_membros_3mf(
                        membros_novos, correcoes["escala_polegadas"], correcoes["assentar_mesa"], verif.get("modelo") or "3D/3dmodel.model")
                    _d0 = ((plano.get("analise") or {}).get("geometria") or {}).get("dimensoes_mm")
                    info_t["dimensoes_originais_mm"] = list(_d0) if isinstance(_d0, list) else None
                    info_t["z_min_original_mm"] = info_t.get("z_min_antes_mm")
                    resultado_extra["correcoes_geom"] = info_t
                if fazer_malha or reorganizar:
                    _cfg_m = plano.get("_interno", {}).get("config_final") if isinstance(plano.get("_interno"), dict) else None
                    _w_m, _h_m, _origem_m = _mesa_de_config_malha(_cfg_m if isinstance(_cfg_m, dict) else {})
                    if _w_m and _h_m:
                        mesa_mm = (_w_m, _h_m)
                    else:
                        mesa_mm = None
                        if reorganizar:
                            raise ErroPreparacao("reorganizacao-sem-mesa", "Não foi possível obter a mesa da impressora para reorganizar os tabuleiros. Nada foi alterado.")
                    membros_novos, info_m = aplicar_operacoes_membros(
                        membros_novos, operacoes=operacoes_malha, reorganizar=reorganizar, mesa_mm=mesa_mm,
                        config_final=_cfg_m if isinstance(_cfg_m, dict) else None)
                    resultado_extra["malhas_avancado"] = info_m
                    if info_m.get("reorganizacao") and info_m["reorganizacao"].get("ok"):
                        resultado_extra["malhas_avancado"]["reorganizacao"]["mesa"] = {
                            "largura_mm": _w_m, "altura_mm": _h_m, "origem": _origem_m}
                if remover_gcode:
                    membros_novos, info_r = remover_membros_gcode(membros_novos)
                    resultado_extra["remocoes_gcode"] = info_r
                _escrever_membros_com_cfg(membros_novos, cfg, stage / nome_saida)
                # Os membros protegidos passam a ser os da cópia já preparada
                # (transformada, simplificada/reparada, reorganizada e/ou sem
                # G-code estrangeiro); o validador comparará o resultado com
                # este estado confirmado.
                interno["membros_protegidos"] = [
                    {"nome": info.filename, "sha256": _sha_bytes(data), "tamanho": len(data)}
                    for info, data in membros_novos if info.filename != CONFIG_MEMBRO
                ]
                if any(correcoes.values()):
                    interno["correcoes_geom_aplicadas"] = dict(correcoes)
                if remover_gcode:
                    interno["remocoes_gcode_aplicadas"] = dict(remocoes)
                if fazer_malha or reorganizar:
                    interno["malhas_avancado_aplicadas"] = {
                        "operacoes": dict(operacoes_malha), "reorganizar": reorganizar,
                        "resultado": resultado_extra.get("malhas_avancado"),
                    }
                if otim_info is not None:
                    interno["otimizador_aplicado"] = copy.deepcopy(otim_info)
                resultado_extra["membros_protegidos_pos"] = copy.deepcopy(interno["membros_protegidos"])
            else:
                _escrever_3mf(entrada, stage / nome_saida, cfg)
            if otim_info is not None:
                resultado_extra["otimizador"] = otim_info
                resultado_extra["config_final"] = cfg
            cores = [m.get("slot_cor", "") for m in plano.get("mapeamento_filamentos", [])]
            materiais = [m.get("slot_material", "") for m in plano.get("mapeamento_filamentos", [])]
            perfis = _escrever_perfis(stage, cfg, interno["identidades"], interno["chaves"], cores, materiais,
                                      origem_maquina=origem_maquina, slicer_ref=slicer_ref)
            resultado_extra["perfis"] = perfis
        elif plano["tipo"] == "stl":
            interno = plano["_interno"]
            modelo_stl = entrada
            if any(correcoes.values()):
                modelo_stl = stage / "_modelo_corrigido.stl"
                info_t = transformar_malha_stl(entrada, modelo_stl, correcoes["escala_polegadas"], correcoes["assentar_mesa"])
                _d0 = ((plano.get("analise") or {}).get("geometria") or {}).get("dimensoes_mm")
                info_t["dimensoes_originais_mm"] = list(_d0) if isinstance(_d0, list) else None
                info_t["z_min_original_mm"] = info_t.get("z_min_antes_mm")
                resultado_extra["correcoes_geom"] = info_t
                interno = copy.deepcopy(interno)
                interno["correcoes_geom_aplicadas"] = dict(correcoes)
            if fazer_malha:
                alvo_malha = stage / "_modelo_malha.stl"
                info_m = aplicar_operacoes_stl(modelo_stl, alvo_malha, operacoes_malha)
                resultado_extra["malhas_avancado"] = info_m
                if info_m.get("alterada") and alvo_malha.is_file():
                    modelo_stl = alvo_malha
                interno = copy.deepcopy(interno)
                interno["malhas_avancado_aplicadas"] = {"operacoes": dict(operacoes_malha), "reorganizar": False, "resultado": info_m}
            maquina, processo, filamentos = interno["maquina"], interno["processo"], interno["filamentos"]
            slot_escolhido = next((m for m in plano["opcoes"]["slots"] if m.get("indice") == interno.get("slot_material")), None)
            cor = normalizar_cor((slot_escolhido or {}).get("cor", "")) or "#f2754e"
            overrides_stl = copy.deepcopy(interno.get("overrides") or {})
            if isinstance(overrides_stl, dict):
                normalizar_parametros_destino(overrides_stl, marca_id)
            otim_info = None
            if otim_pacotes:
                overrides_stl, otim_info = _aplicar_otimizador(overrides_stl, plano.get("otimizador"), otim_pacotes)
                if otim_info is not None:
                    resultado_extra["otimizador"] = otim_info
            res = slicer_cli.gerar_projeto_oficial(maquina, processo, filamentos, overrides=overrides_stl, modelo=modelo_stl, output_dir=stage, output_name="preparado", perfil_dir=perfil_dir, filament_colours=[cor], marca=marca_id)
            editavel = Path(res["editable_3mf"])
            if not editavel.is_file():
                raise ErroPreparacao("slicer-sem-projeto", f"O {slicer_vis} não deixou um projeto editável para guardar.")
            cfg = _ler_config_3mf(editavel)
            if not isinstance(cfg, dict):
                raise ErroPreparacao("slicer-sem-config", "O projeto gerado pelo Slicer não tem definições legíveis.")
            allkeys = sorted(cfg)
            chaves_maquina, chaves_processo, chaves_filamento, _ = _classificar_chaves(maquina, processo, filamentos, allkeys, perfil_dir, marca=marca_id)
            cfg["filament_colour"] = [cor]
            if "filament_colour_info" in cfg:
                cfg["filament_colour_info"] = [cor]
            filamento_efetivo = interno.get("filamento_efetivo") or filamentos[0]
            if interno.get("calibracao"):
                # A identidade visível no Slicer tem de dizer que o perfil é a
                # calibração aceite, não um perfil oficial não utilizado.
                cfg["filament_type"] = [interno.get("material") or cfg.get("filament_type", [""])[0]]
                cfg["filament_settings_id"] = [filamento_efetivo]
                _reescrever_config_3mf(editavel, cfg)
            perfis = _escrever_perfis(stage, cfg, {"maquina": maquina, "processo": processo, "filamentos": [filamento_efetivo]},
                                      {"maquina": sorted(chaves_maquina), "processo": sorted(chaves_processo), "filamento": sorted(chaves_filamento)}, [cor], [interno.get("material") or ""],
                                      origem_maquina=origem_maquina, slicer_ref=slicer_ref)
            # O CLI já fatiou este STL; guardar apenas estatísticas e remover o G-code de saída.
            resultado_extra["fatiamento_preliminar"] = {"ok": True, "elapsed_s": res.get("elapsed_s"), "printer": res.get("printer"), "process": res.get("process"), "filaments": res.get("filaments"), "plates": res.get("plates", []), "warnings": res.get("warnings", [])}
            (stage / editavel.name).replace(stage / nome_saida)
            try:
                (stage / "_modelo_corrigido.stl").unlink(missing_ok=True)
                (stage / "_modelo_malha.stl").unlink(missing_ok=True)
            except OSError:
                pass
            for p in list(stage.glob("preparado.gcode")) + list(stage.glob("preparado.gcode.3mf")):
                p.unlink(missing_ok=True)
            resultado_extra["perfis"] = perfis
        else:
            raise ErroPreparacao("tipo-plano-desconhecido", "O plano tem um tipo desconhecido.")
        # Relatório legível, com caminhos finais (ainda em stage).
        relatorio = {
            "schema": 1, "plano_id": plano["plano_id"], "aplicado_em": _agora(), "tipo": plano["tipo"],
            "arquivo_original": str(entrada), "hash_original_confirmado": plano["sha256_original"],
            "arquivo_saida_nome": nome_saida, "original_nao_alterado": True, "slicer_profiles_nao_escritos": True,
            "opcoes": plano["opcoes"], "fonte": plano.get("fonte"), "diff": plano.get("diff"),
            "correcoes_geom": resultado_extra.get("correcoes_geom"),
            "malhas_avancado": resultado_extra.get("malhas_avancado"),
            "otimizador": resultado_extra.get("otimizador"),
            "mapeamento_filamentos": plano.get("mapeamento_filamentos", []), "bloqueios": plano.get("bloqueios", []), "avisos": plano.get("avisos", []),
            "perfis": resultado_extra.get("perfis"), **({"fatiamento_preliminar": resultado_extra["fatiamento_preliminar"]} if "fatiamento_preliminar" in resultado_extra else {}),
            "verificacoes_visuais": [f"Abrir no {slicer_vis} e confirmar que a máquina e o bico escolhidos correspondem ao plano.", "Confirmar a orientação, a primeira camada, o brim e eventuais suportes.", "Em 3MF multicor, confirmar as cores dos objetos pintados; em 3MF com G-code personalizado, confirmar pausas/trocas de cor.", "Rever o diff e os avisos, sobretudo cores pouco próximas, materiais incompatíveis e valores oficiais contraditórios."],
        }
        relatorio["hashes"] = {"original_sha256": plano["sha256_original"], "saida_sha256": _sha_file(stage / nome_saida)}
        _escrever_json(stage / "relatorio_preparacao.json", relatorio)
        os.replace(stage, final_dir)
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return {"ok": True, "plano_id": plano["plano_id"], "tipo": plano["tipo"], **({"remocoes_gcode": resultado_extra["remocoes_gcode"]} if "remocoes_gcode" in resultado_extra else {}), "arquivo_saida": str(final_dir / nome_saida), "arquivo_saida_sha256": _sha_file(final_dir / nome_saida), "pasta_saida": str(final_dir), "perfis_dir": str(final_dir / "perfis"), "relatorio": str(final_dir / "relatorio_preparacao.json"), "perfis": resultado_extra.get("perfis"), **({"fatiamento_preliminar": resultado_extra["fatiamento_preliminar"]} if "fatiamento_preliminar" in resultado_extra else {}), **({"correcoes_geom": resultado_extra["correcoes_geom"]} if "correcoes_geom" in resultado_extra else {}), **({"malhas_avancado": resultado_extra["malhas_avancado"]} if "malhas_avancado" in resultado_extra else {}), **({"otimizador": resultado_extra["otimizador"]} if "otimizador" in resultado_extra else {}), **({"config_final": resultado_extra["config_final"]} if "config_final" in resultado_extra else {}), **({"membros_protegidos": resultado_extra["membros_protegidos_pos"]} if "membros_protegidos_pos" in resultado_extra else {})}


def _contem_post_process(obj) -> bool:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() == "post_process":
                if v not in (None, "", [], {}):
                    return True
            if _contem_post_process(v):
                return True
    elif isinstance(obj, list):
        return any(_contem_post_process(x) for x in obj)
    return False


def _verificar_malhas_avancado(plano: dict, rep: dict, saida: Path) -> dict:
    """Confere o ficheiro preparado contra as operações de malha confirmadas.

    Verifica: contagem de triângulos (antes/depois igual à registada),
    volume próximo do registado, e — quando houve reorganização por cor —
    que os tabuleiros do ficheiro final correspondem aos previstos.
    """
    reg = plano.get("malhas_avancado_aplicadas")
    if not isinstance(reg, dict):
        reg = (plano.get("_interno") or {}).get("malhas_avancado_aplicadas")
    if not isinstance(reg, dict):
        return {"aplicadas": False}
    ops = reg.get("operacoes") if isinstance(reg.get("operacoes"), dict) else {}
    reorg = reg.get("reorganizar") is True
    res = reg.get("resultado") if isinstance(reg.get("resultado"), dict) else {}
    info = res.get("malha") if isinstance(res.get("malha"), dict) else (res if "depois" in res else {})
    out: dict = {"aplicadas": True, "operacoes": ops, "reorganizar": reorg, "erros": []}
    depois = info.get("depois") if isinstance(info.get("depois"), dict) else {}
    geo = rep.get("geometria") if isinstance(rep.get("geometria"), dict) else {}
    tris_final = geo.get("triangulos")
    tris_esp = depois.get("triangulos")
    out["triangulos"] = {"esperado": tris_esp, "encontrado": tris_final}
    if tris_esp is not None and tris_final is not None and int(tris_esp) != int(tris_final):
        out["erros"].append(f"O número de triângulos do resultado não corresponde às operações confirmadas ({tris_esp} esperados, {tris_final} encontrados).")
    vol_esp = info.get("volume_depois_mm3")
    vol_final = None
    med = rep.get("medicoes") if isinstance(rep.get("medicoes"), dict) else {}
    if isinstance(med.get("volume_mm3"), (int, float)):
        vol_final = float(med["volume_mm3"])
    if vol_esp is not None and vol_final is not None and float(vol_esp) > 1e-9:
        ratio = vol_final / float(vol_esp)
        out["volume"] = {"esperado_mm3": round(float(vol_esp), 3), "encontrado_mm3": round(vol_final, 3), "ratio": round(ratio, 4)}
        if ratio < 0.95 or ratio > 1.05:
            out["erros"].append(f"O volume do resultado afastou-se do confirmado (ratio {ratio:.3f}).")
    if reorg:
        from .malhas_avancado import auditar_reorganizacao

        r_org = res.get("reorganizacao") if isinstance(res.get("reorganizacao"), dict) else {}
        aud = auditar_reorganizacao(saida, r_org)
        out["reorganizacao"] = aud
        if not aud.get("ok"):
            out["erros"].extend(aud.get("erros") or ["A reorganização por cor não confere com o confirmado."])
    out["ok"] = not out["erros"]
    return out


def validar(plano_path: str, arquivo_saida: str, validacao_dir: str, perfil_dir: str | None = None) -> dict:
    from .analisar import analisar
    from .ajustes_geometria import normalizar_correcoes, verificar_transformacao
    from ponte_slicer import cli as slicer_cli
    plano = json.loads(Path(plano_path).read_text(encoding="utf-8"))
    correcoes_brutas = plano.get("correcoes_geom_aplicadas")
    if correcoes_brutas is None:
        correcoes_brutas = (plano.get("_interno") or {}).get("correcoes_geom_aplicadas")
    try:
        correcoes_g = normalizar_correcoes(correcoes_brutas, plano.get("cabimento"))
    except ErroPreparacao:
        correcoes_g = {"escala_polegadas": False, "assentar_mesa": False}
    com_correcao_geom = any(correcoes_g.values())
    from .gcode_estrangeiro import eh_membro_gcode_personalizado, membros_custom_presentes, normalizar_remocoes
    remocoes_brutas = plano.get("remocoes_gcode_aplicadas")
    if remocoes_brutas is None:
        remocoes_brutas = (plano.get("_interno") or {}).get("remocoes_gcode_aplicadas")
    try:
        remocoes_g = normalizar_remocoes(remocoes_brutas, plano.get("gcode_estrangeiro"))
    except ErroPreparacao:
        remocoes_g = {"gcode_personalizado_estrangeiro": False}
    com_remocao_gcode = remocoes_g.get("gcode_personalizado_estrangeiro") is True
    reg_malhas = plano.get("malhas_avancado_aplicadas")
    if reg_malhas is None:
        reg_malhas = (plano.get("_interno") or {}).get("malhas_avancado_aplicadas")
    com_malhas_avancado = isinstance(reg_malhas, dict) and bool(reg_malhas)
    _ops_m = (reg_malhas.get("operacoes") or {}) if isinstance(reg_malhas, dict) else {}
    ops_malha = bool(_ops_m.get("reparar") or _ops_m.get("simplificar") or _ops_m.get("reparar_pecas"))
    opcoes = plano.get("opcoes") or {}
    marca_id = opcoes.get("marca_id") or _impressoras.marca_id(opcoes.get("impressora"))
    marca_info = _impressoras.marca_info(marca_id)
    slicer_curto = "Slicer Next" if marca_id == "anycubic" else marca_info["slicer"]
    saida = Path(arquivo_saida)
    original = Path(plano["caminho_entrada"])
    erros, avisos = [], []
    estrutura: dict = {}
    if not saida.is_file():
        return {"ok": True, "valido": False, "estrutural": {"ok": False, "erros": ["O ficheiro preparado não existe."]}, "fatiamento": {"ok": False, "mensagem": "Não executado."}}
    try:
        sha_saida_antes = _sha_file(saida)
    except OSError:
        sha_saida_antes = None
        erros.append("Não foi possível ler o hash do ficheiro preparado.")
    sha_esperado = plano.get("saida_3mf_sha256")
    if (isinstance(sha_esperado, str) and sha_esperado and sha_saida_antes is not None
            and sha_saida_antes != sha_esperado):
        erros.append("O ficheiro preparado não corresponde ao SHA-256 registado no plano (SHA-256 diferente); foi alterado depois de Aplicar.")
    try:
        ha = _sha_file(original)
        if ha != plano.get("sha256_original"):
            erros.append("O ficheiro original mudou depois de Propor; o resultado já não corresponde ao plano.")
        else:
            estrutura["original_intacto"] = True
    except OSError:
        erros.append("O ficheiro original já não está acessível para confirmar o hash.")
    try:
        rep = analisar(str(saida), opcoes.get("slots") or [], opcoes.get("bico_mm") or "0.4", opcoes.get("objetivo") or "funcional", perfil_dir, impressora=opcoes.get("impressora"))
    except ErroPreparacao as e:
        return {"ok": True, "valido": False, "estrutural": {"ok": False, "erros": [e.mensagem]}, "fatiamento": {"ok": False, "mensagem": "Não executado: o 3MF gerado não é legível."}, "avisos": []}
    antes = plano.get("analise", {}).get("hashes", {})
    depois = rep.get("hashes", {})
    estrutura["tipo"] = plano["tipo"]
    if plano["tipo"] == "3mf":
        estrutura["hashes"] = {"geometria_antes": antes.get("geometria_sha256"), "geometria_depois": depois.get("geometria_sha256"), "pintura_antes": antes.get("pintura_sha256"), "pintura_depois": depois.get("pintura_sha256")}
        if com_correcao_geom and not ops_malha:
            transformacao = verificar_transformacao(plano.get("analise") or {}, rep, correcoes_g)
            estrutura["transformacao_geometrica"] = transformacao
            if not transformacao.get("ok"):
                erros.extend(transformacao.get("erros") or ["A transformação geométrica confirmada não corresponde ao resultado."])
        elif ops_malha:
            ver_m = _verificar_malhas_avancado(plano, rep, saida)
            estrutura["malhas_avancado"] = ver_m
            if com_correcao_geom:
                estrutura["transformacao_geometrica"] = {"ok": True, "nota": "Escala/assento confirmados no plano; a geometria foi depois reparada/simplificada, por isso a confirmação é feita por contagem de triângulos e volume."}
            if not ver_m.get("ok"):
                erros.extend(ver_m.get("erros") or ["As operações de malha confirmadas não correspondem ao resultado."])
        else:
            if depois.get("geometria_sha256") != antes.get("geometria_sha256"):
                erros.append("O hash da geometria mudou depois de Aplicar.")
            if com_malhas_avancado:
                ver_m = _verificar_malhas_avancado(plano, rep, saida)
                estrutura["malhas_avancado"] = ver_m
                if not ver_m.get("ok"):
                    erros.extend(ver_m.get("erros") or ["As operações de malha confirmadas não correspondem ao resultado."])
        if depois.get("pintura_sha256") != antes.get("pintura_sha256"):
            erros.append("O hash da pintura/suportes/costuras pintados mudou depois de Aplicar.")
        try:
            membros_novos = _ler_membros(saida)
            interno = plano.get("_interno") if isinstance(plano.get("_interno"), dict) else {}
            protegidos = interno.get("membros_protegidos")
            if isinstance(protegidos, list):
                iguais, difs = _membros_protegidos_iguais(protegidos, membros_novos)
                estrutura["membros_protegidos_iguais"] = iguais
                estrutura["membros_protegidos_total"] = len(protegidos)
                estrutura["membros_protegidos_verificados"] = True
                if com_correcao_geom and not iguais:
                    # Só um 3MF simples pode receber correções geométricas; o
                    # único membro que pode mudar é o modelo principal. Todos
                    # os restantes (metadados de placas, G-code, perfis, …)
                    # continuam byte a byte iguais.
                    from .ajustes_geometria import eh_3mf_simples_seguro as _seguro
                    seguro_antes = _seguro(original)
                    modelo_esperado = (seguro_antes or {}).get("modelo") if seguro_antes.get("ok") else None
                    difs_permitidos = [d for d in difs if modelo_esperado and d.get("membro") == modelo_esperado]
                    difs_proibidos = [d for d in difs if not (modelo_esperado and d.get("membro") == modelo_esperado)]
                    # Com remoção de G-code confirmada, os membros de G-code
                    # personalizado que desapareceram também são permitidos.
                    if com_remocao_gcode:
                        gcode_orig = {str(item.get("nome")) for item in protegidos if isinstance(item, dict)
                                      and eh_membro_gcode_personalizado(str(item.get("nome") or ""))}
                        difs_proibidos = [d for d in difs_proibidos if str(d.get("membro")) not in gcode_orig]
                    estrutura["membros_protegidos_iguais"] = not difs_proibidos
                    estrutura["membro_geometria_alterado"] = modelo_esperado if difs_permitidos else None
                    if difs_proibidos:
                        erros.append("Membros protegidos (pintura, modificadores, metadados de placas ou G-code) mudaram: " + ", ".join(d["membro"] for d in difs_proibidos[:8]))
                elif not iguais and com_remocao_gcode:
                    # Remoção de G-code confirmada: só os membros de G-code
                    # personalizado podem ter desaparecido; todos os outros
                    # membros protegidos têm de continuar iguais.
                    gcode_orig = {str(item.get("nome")) for item in protegidos if isinstance(item, dict)
                                  and eh_membro_gcode_personalizado(str(item.get("nome") or ""))}
                    difs_proibidos = [d for d in difs if str(d.get("membro")) not in gcode_orig]
                    estrutura["membros_protegidos_iguais"] = not difs_proibidos
                    if difs_proibidos:
                        erros.append("Membros protegidos (geometria, pintura, modificadores ou placas) mudaram: " + ", ".join(d["membro"] for d in difs_proibidos[:8]))
                elif not iguais:
                    erros.append("Membros protegidos (geometria, pintura, modificadores, metadados de placas ou G-code) mudaram: " + ", ".join(d["membro"] for d in difs[:8]))
                nomes_esperados = {str(item.get("nome")) for item in protegidos if isinstance(item, dict)}
                extras = sorted({info.filename for info, _ in membros_novos
                                 if info.filename != CONFIG_MEMBRO} - nomes_esperados)
                if extras:
                    erros.append("O 3MF preparado contém membros não previstos: " + ", ".join(extras[:8]))
                # Confirmar que não sobrou nenhum membro de G-code personalizado.
                restantes_custom = membros_custom_presentes(membros_novos) if com_remocao_gcode else []
                if com_remocao_gcode:
                    estrutura["gcode_personalizado_removido"] = not restantes_custom
                    estrutura["gcode_personalizado_restantes"] = restantes_custom
                    if restantes_custom:
                        erros.append("Ainda existem membros de G-code personalizado no 3MF preparado: " + ", ".join(restantes_custom[:8]))
            else:
                # Planos antigos sem a lista de membros protegidos: não é possível
                # detetar membros extra nem comparar byte a byte; a geometria, a
                # pintura, a identidade e a configuração continuam a ser validadas.
                estrutura["membros_protegidos_verificados"] = False
            cfg_novo = _ler_config_de_membros(membros_novos) or {}
            config_esperada = interno.get("config_final")
            if isinstance(config_esperada, dict) and config_esperada:
                estrutura["project_settings_confere"] = (cfg_novo == config_esperada)
                if cfg_novo != config_esperada:
                    erros.append("As definições internas (project_settings.config) do 3MF preparado divergem do plano confirmado.")
            if com_remocao_gcode:
                from .gcode_estrangeiro import referencias_aos_membros
                gcode_removidos = [str(item) for item in (plano.get("gcode_estrangeiro") or {}).get("membros", []) if isinstance(item, str)] if isinstance(plano.get("gcode_estrangeiro"), dict) else []
                orfas = referencias_aos_membros(saida, gcode_removidos)
                estrutura["gcode_referencias_orfas"] = orfas
                if orfas:
                    erros.append("O 3MF preparado mantém referências ao G-code personalizado removido: " + ", ".join(orfas[:8]))
            else:
                estrutura["project_settings_confere"] = False
        except ErroPreparacao as e:
            cfg_novo = {}
            erros.append(e.mensagem)
    else:
        g0, g1 = plano["analise"].get("geometria", {}), rep.get("geometria", {})
        estrutura["geometria_triangulos"] = {"antes": g0.get("triangulos"), "depois": g1.get("triangulos")}
        if com_correcao_geom and not ops_malha:
            # O STL preparado é um novo projeto gerado pelo slicer (o original
            # tem de continuar igual). Contra a geometria do original, a
            # transformação tem de ser exatamente a confirmada.
            # Com o slicer, o projeto é assentado na mesa (Z=0); sem slicer o
            # projeto puro preserva o Z transformado. Ambos são exatos.
            from .ajustes_geometria import _dims_e_caixa

            _dims0, _zmin0, _tr0, _un0 = _dims_e_caixa(plano.get("analise") or {})
            _fator = 25.4 if correcoes_g.get("escala_polegadas") else 1.0
            _z_orig = round(_zmin0 * _fator, 3) if _zmin0 is not None else None
            transformacao = verificar_transformacao(plano.get("analise") or {}, rep, correcoes_g,
                                                     z_min_final=0.0, permitir_rotacao_xy=True,
                                                     z_min_alternativo=(None if correcoes_g.get("assentar_mesa") else _z_orig))
            estrutura["transformacao_geometrica"] = transformacao
            if not transformacao.get("ok"):
                erros.extend(transformacao.get("erros") or ["A transformação geométrica confirmada não corresponde ao resultado."])
        elif ops_malha or com_malhas_avancado:
            ver_m = _verificar_malhas_avancado(plano, rep, saida)
            estrutura["malhas_avancado"] = ver_m
            if com_correcao_geom:
                estrutura["transformacao_geometrica"] = {"ok": True, "nota": "Escala/assento confirmados no plano; a geometria foi depois reparada/simplificada, por isso a confirmação é feita por contagem de triângulos e volume."}
            if not ver_m.get("ok"):
                erros.extend(ver_m.get("erros") or ["As operações de malha confirmadas não correspondem ao resultado."])
        elif g0.get("triangulos") != g1.get("triangulos"):
            erros.append(f"O número de triângulos mudou ({g0.get('triangulos')} → {g1.get('triangulos')}).")
        cfg_novo = _ler_config_3mf(saida) or {}
    esperado = plano.get("resultado_previsto", {})
    ident = {"printer_settings_id": cfg_novo.get("printer_settings_id"), "print_settings_id": cfg_novo.get("print_settings_id"), "filament_settings_id": cfg_novo.get("filament_settings_id")}
    estrutura["identidade"] = ident
    if ident.get("printer_settings_id") != esperado.get("printer_settings_id") and plano["tipo"] == "3mf":
        erros.append(f"Máquina selecionada inesperada: {ident.get('printer_settings_id')!r}, esperada {esperado.get('printer_settings_id')!r}.")
    if plano["tipo"] == "stl":
        if ident.get("printer_settings_id") != esperado.get("maquina"):
            erros.append(f"Máquina selecionada inesperada: {ident.get('printer_settings_id')!r}, esperada {esperado.get('maquina')!r}.")
    if _contem_post_process(cfg_novo):
        erros.append("O 3MF preparado contém um post_process ativo; o fatiamento de teste não será executado por segurança.")
    estrutura["gcode_personalizado_presente"] = bool(rep.get("gcode_personalizado", {}).get("presente"))
    estrutura["gcode_personalizado_total"] = rep.get("gcode_personalizado", {}).get("total", 0)
    estrutura["pintura_atributos"] = rep.get("pintura", {}).get("atributos", 0)
    estrutura["ok"] = not erros
    estrutura["erros"] = erros
    # Fatiamento local de teste, apenas se o estrutural passou e não há post_process.
    fatiamento: dict
    if erros:
        fatiamento = {"ok": False, "executado": False, "mensagem": "Não executado porque a validação estrutural encontrou erros."}
    else:
        try:
            vdir = Path(validacao_dir).expanduser().resolve()
            if vdir.exists() and any(vdir.iterdir()):
                vdir = vdir.with_name(vdir.name + "-" + uuid.uuid4().hex[:8])
            sha_antes_fatiar = _sha_file(saida)
            res = slicer_cli.fatiar_teste(saida, vdir, output_name="validacao", perfil_dir=perfil_dir, marca=marca_id, impressora=opcoes.get("impressora"))
            fatiamento = {"ok": True, "pasta": str(vdir), "printer": res.get("printer"), "process": res.get("process"), "filaments": res.get("filaments"), "plates": res.get("plates", []), "warnings": res.get("warnings", []), "marca_id": res.get("marca_id"), "slicer": res.get("slicer_nome")}
            # Confirmar que o fatiador não alterou o resultado.
            if _sha_file(saida) != sha_antes_fatiar:
                erros.append("O ficheiro preparado mudou durante o fatiamento de teste.")
        except ErroPreparacao as e:
            fatiamento = {"ok": False, "executado": False, "codigo": e.codigo,
                          "sem_slicer": e.codigo == "slicer-ausente",
                          "crash": bool(getattr(e, "detalhes", {}).get("crash") or e.codigo == "slicer-crash"),
                          "prevenido": e.codigo == "slicer-crash-prevenido",
                          "detalhes": dict(getattr(e, "detalhes", {}) or {}),
                          "mensagem": (f"Sem {slicer_curto} instalado: o ficheiro foi preparado, mas não houve fatiamento de teste. " + e.mensagem)
                          if e.codigo == "slicer-ausente" else e.mensagem}
    try:
        sha_saida_depois = _sha_file(saida)
    except OSError:
        sha_saida_depois = None
    if sha_saida_depois is not None:
        if sha_saida_antes is not None and sha_saida_depois != sha_saida_antes:
            if not any("mudou durante" in e for e in erros):
                erros.append("O ficheiro preparado mudou durante a validação; o resultado não é aceite.")
        if (isinstance(sha_esperado, str) and sha_esperado and sha_saida_depois != sha_esperado
                and not any("SHA-256" in e for e in erros)):
            erros.append("O ficheiro preparado não corresponde ao SHA-256 registado no plano (SHA-256 diferente).")
    estrutura["ok"] = not erros
    estrutura["erros"] = erros
    valido = estrutura["ok"] and fatiamento.get("ok", False)
    resultado = {"ok": True, "valido": valido, "plano_id": plano.get("plano_id"), "arquivo_saida": str(saida), "arquivo_saida_sha256": _sha_file(saida), "estrutural": estrutura, "fatiamento": fatiamento, "avisos": avisos + plano.get("avisos", []), "conferir_visualmente": [f"Máquina e bico selecionados no {slicer_curto} coincidem com o plano.", "Orientação, primeira camada, brim e suportes.", "Cores das peças pintadas e G-code personalizado (pausas/trocas de cor)."], "marca_id": marca_id, **({"correcoes_geom": correcoes_g} if com_correcao_geom else {}), **({"remocoes_gcode": remocoes_g} if com_remocao_gcode else {})}
    return resultado
