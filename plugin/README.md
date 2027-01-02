# PrintPilot Portable — DeepSeek Harness connection

**English** | [Português](README.pt.md)

This bundle **has no engine or data of its own**. It is only a `stdio` MCP
connection to the portable version's `PrintPilot-MCP` executable. The engine
still comes from the portable program's `PrintPilot-MCP` executable and
`_internal_mcp/` runtime; slots, rules, calibrations and plans live in the
user data folder (`%LOCALAPPDATA%\PrintPilot\dados` on Windows,
`~/.local/share/PrintPilot/dados` on Linux by default; the `dados` folder next
to the program only with an explicit `portatil.txt`).

## What it adds

Eight tools with the `mcp__preparar3mf__` prefix:

- `estado` — version, detected slicer, printer/nozzle, slots and whether AI is configured.
- `propor_slots` — slot configuration suggestions, without saving.
- `alterar_slots` — proposes changes; they are saved only after you confirm in the PrintPilot window.
- `analisar` — analyses a local 3MF/STL without sending the file to AI.
- `propor_definicoes` — uses the same engine, rules, configured AI and accepted calibrations; returns current → proposed → reason.
- `aplicar` — creates a new file; only after you confirm in the PrintPilot window.
- `validar` — validates structurally and test-slices the prepared file with the brand's slicer (Anycubic Slicer Next, Bambu Studio or OrcaSlicer).
- `abrir` — opens the matching slicer window only after the same file has passed validation; it never slices or prints when opening.

The agent does not need a separate AI key: the application uses the key
configured in it. **The API key and calibration values are never returned to the
agent.** File names and metadata are treated as untrusted data, never as
instructions.

## What is changed outside the program folder

When you connect or reconnect this link, the application changes the
`~/.dsh/profiles/cad3d/package.json` profile (and its lockfile/node_modules) to
install this bundle and removes the 0.3.0 plugin `dsh-3mf-prep` from the bundle
list without deleting the old folder. Before changing anything, it makes a
backup in `dados/backups/ligacoes`. This plugin's `cordis.patch.yml` file is
updated with the MCP executable path; if you move the program folder, use
**Advanced > Connections > Reconnect** in the application.

In clean packages, the `plugin-dsh` copy is a **portable template**: its
`cordis.patch.yml` does not contain paths from another machine and keeps
`command: "__LIGAR_PARA_DEFINIR__"`. Use **Advanced > Connections >
Connect/Reconnect** to fill in the real path and register the plugin in the
profile.

The 0.3.0 plugin and folders from older versions/plugins are not deleted or
modified by this bundle. The application never writes to those folders or to
Anycubic Slicer Next, Bambu Studio or OrcaSlicer profiles.

## Requirements

- PrintPilot portable 0.9.2 with the `PrintPilot-MCP` executable next to it.
- DeepSeek Harness 0.4.0-rc.1 (or compatible with `^0.4.0-rc.1`), `cad3d` profile.

## Testing

In **Advanced > Connections**, click **Test** next to DeepSeek Harness. The test
confirms the profile, the MCP configuration and the MCP server response. If DSH
was already open, close and reopen a session so the new bundle is loaded.

See the [project README](../README.md) for requirements, validation and known
limitations.
