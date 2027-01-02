PYTHON ?= python3
FONTE := portatil/fonte

.PHONY: static test test-noslicer build-windows build-linux clean

static:
	$(PYTHON) -m compileall -q $(FONTE)/motor $(FONTE)/servidor $(FONTE)/ia $(FONTE)/ponte_slicer $(FONTE)/ferramentas $(FONTE)/testes $(FONTE)/principal.py $(FONTE)/mcp_principal.py $(FONTE)/mcp_servidor.py $(FONTE)/mcp_janela.py
	node --check $(FONTE)/recursos/web/idiomas.js
	node --check $(FONTE)/recursos/web/divisao_numeros.js
	node --check $(FONTE)/recursos/web/app.js

# PrintPilot 0.9.2. Full integration suite: 57 modules, 1130 tests.
# Requires Anycubic Slicer Next 2.0.0.8 (CLI headless), mcp and the bundled
# Anycubic profile/reference resources; the 4 slicing modules add 55 tests
# (55/55 with Slicer Next 2.0.0.8). Without a slicer, 48 modules pass
# (1075 tests, 15 expected skips). Bambu/Orca tests skip when absent.
test:
	cd $(FONTE) && $(PYTHON) -m unittest discover -s testes

# Fast CI subset that does not call any slicer CLI: 53 modules, 1075 tests
# (0 failures, 15 expected skips) for PrintPilot 0.9.2.
test-noslicer:
	cd $(FONTE) && set -e; for pattern in test_abrir.py test_ambiente.py test_arranque_081.py test_cabimento_081.py test_concorrencia_071.py test_cores_slicer_074.py test_correcoes_071.py test_correcoes_ronda_090.py test_d8_071.py test_divisao_suportes.py test_f7_071.py test_fase5.py test_gcode_estrangeiro_081.py test_glossario_081.py test_ia.py test_ia_migracao_lote3a.py test_idiomas.py test_janela_073.py test_ligacoes_d7_071.py test_lote3_alargado.py test_lote3b_seguranca.py test_loteA_081.py test_loteB_081.py test_marcas.py test_mcp.py test_motor.py test_motor_p2_071.py test_orca.py test_portatil.py test_receitas_lote2.py test_refatoracao_f2_071.py test_seguranca_integridade_lote1.py test_servidor_p2_071.py test_slicers_cores_lote2a.py test_suportes_divisao_lote2b.py test_tipo_peca_lote1.py test_ui_071.py test_ui_073.py test_ui_074.py test_unidade_081.py test_v090_fase1.py test_v090_fase2.py test_v090_fase3.py test_v091_arranque_final.py test_v091_fase1.py test_v091_fase2.py test_v091_fase3.py test_v091_final_reorg.py test_v092_fase1_svg.py test_v092_fase2_otimizador.py test_v092_fase3_predefinicoes.py test_v092_fase4_lote.py test_v092_fase5_bambu.py; do \
		PREPARAR3MF_IGNORAR_SLICER=1 $(PYTHON) -m unittest discover -s testes -p "$$pattern"; \
	done

# Run on Windows. Linux/AppImage builds use the same script on Linux with
# APPIMAGETOOL and APPIMAGE_RUNTIME set (or placed under /opt/p3mf-lab).
build-windows:
	cd $(FONTE) && $(PYTHON) ferramentas/empacotar.py

build-linux:
	cd $(FONTE) && $(PYTHON) ferramentas/empacotar.py

clean:
	$(PYTHON) -c "import pathlib, shutil; root=pathlib.Path('.'); [shutil.rmtree(p, ignore_errors=True) for p in list(root.rglob('__pycache__'))+list(root.rglob('build-win'))+list(root.rglob('build-linux'))]"
