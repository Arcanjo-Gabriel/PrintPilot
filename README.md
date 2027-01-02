# PrintPilot

**English** | [Português](README.pt.md)

PrintPilot **0.9.2** (formerly Preparar 3MF) is a local tool for getting `.3mf` and `.stl` files ready for 3D
printers. It supports **Anycubic** through official profiles from Anycubic Slicer Next (bundled copies
are used as a fallback; the default is the Kobra S1 Max Combo with ACE 2 Pro) and **Bambu Lab**
through official profiles from a local Bambu Studio installation. It also supports **Creality**,
**Prusa**, **Elegoo** and **Voron** through official `*.opc` profiles read from an installed
**OrcaSlicer 2.5.5**. The Orca catalogue is limited to Creality K2/K2 Plus/K2 Pro (0.4/0.6 mm),
Elegoo Centauri/Centauri 2/Centauri Carbon/Centauri Carbon 2 (0.4/0.6 mm), eight single-extruder
Voron models (0.4/0.6 mm, using Orca's global filament library) and Prusa MK4 (0.4 mm). PLA, PLA+
and PETG are offered; PLA+ is only offered when a compatible official PLA+ profile exists in the
installed OrcaSlicer and stays blocked otherwise. It examines the model, maps colours
and materials to filament slots, and proposes a plan you can review. Plans
come from local rules, an optional AI provider, or both, and take accepted calibrations into account.
Applying a plan writes a new 3MF file and leaves the original untouched. Before the app opens that
file in the slicer for its brand, it checks the exact output with a local slicing test.

It runs as a portable Windows app, a Linux AppImage, a stdio MCP server and a configuration-only
DeepSeek Harness bundle; the desktop version is a local web app in your system browser. The interface
is available in Portuguese, English and French and can be changed from the selector in the header.
PrintPilot never prints or sends a file to a printer, and there is no printer-control API in the
project. Slicing the final job and printing are actions you take in the slicer.

## Download

The latest prebuilt packages are v0.9.2, available on the
[GitHub releases page](https://github.com/Arcanjo-Gabriel/PrintPilot/releases/tag/v0.9.2): a Windows
x64 ZIP, a Linux x64 AppImage and tar, and `SHA256SUMS.txt`. The release notes list the SHA-256
hashes. The packages do not include user data. Earlier v0.9.1, v0.9.0, v0.8.1, v0.8.0, v0.7.5, v0.7.4,
v0.7.3, v0.7.2 (revision 9), v0.7.1 (revision 8), v0.7.0 (revision 7), v0.6.0 (revision 6) and v0.5.0
(revision 5) releases remain available on their own release pages.

## Documentation languages

English is the canonical language for the project documentation. Complete Portuguese versions are
available for the [README](README.pt.md), [contributing guide](CONTRIBUTING.pt.md),
[code of conduct](CODE_OF_CONDUCT.pt.md), [third-party notices](THIRD_PARTY_NOTICES.pt.md) and
[plugin README](plugin/README.pt.md). The application interface is available in Portuguese, English
and French. The packaged user guides (`LEIA-ME.txt` and `LEIA-ME-Linux.txt`) are complete in
Portuguese, English and French (sections 1. PT, 2. EN, 3. FR).

## What's new in 0.9.2

- **Visual diagnosis in the 2D SVG preview (0.9.2).** Each part shows name, colour, whether it is
  painted, non-manifold edges, differing layer height and the prime-tower zone; the legend only shows
  categories present and each part is focusable with accessible detail. Information only: the
  original 3MF is not changed.
- **Opt-in, fail-closed print-parameter optimiser (0.9.2).** Three conservative packages (supports,
  infill, multi-colour) chosen in the review, with Before → After and ignored rules explained; it
  never turns supports on by itself and never weakens the profile or degrades the mesh.
- **One-click quick presets (0.9.2).** Up to 8 named recipes with machine, nozzle, goal, filament and
  work options; included in JSON settings export/import and applied without hiding anything that
  could not be applied.
- **Simple batch preparation (0.9.2).** Persistent queue of 1–20 3MF files with per-item error
  isolation, per-item states and “Continue without repairing” only for the parts concerned.
- **Geometric metrics on multi-plate/multi-object 3MF files and fewer false repair alarms (0.9.2).**
  Overhang, bed/support contact, support volume and average support height are measured from the real
  triangles with transforms; valid Bambu/Orca 3MF files with duplicated/loose vertices, multiple
  shells, paint or modifiers no longer trigger false repair requests.
- **Support diagnostics stay inside the program (0.9.2).** Reports are saved only under
  `<data>/diagnosticos/` (atomic write and rotation), never in the user's Downloads/Documents.

## What's new in 0.9.1

- **Modern technical look, 100% offline (0.9.1).** Light and Dark mode with no flash on startup, three
  accent colours (Emerald Green, Technical Blue, 3D Orange) and a two-column home screen with a status
  side panel (active printer and real bed, spools/slots, latest prepared files). No external fonts,
  CDNs or scripts.
- **Local 2D SVG preview and safer opening (0.9.1).** The review shows a Before/After SVG diagram of
  the plates (up to 12 visible) with a warning for inactive calibrations, and the app can open the
  validated file directly in the slicer. Settings can be exported/imported as a single JSON file
  without secrets.
- **Per-piece diagnosis and selective repair in compound 3MF files (0.9.1).** Each mesh is diagnosed
  individually and only the chosen defective pieces are repaired in the new copy; painted pieces are
  never repaired. Pieces with non-manifold edges (shared by more than two triangles) are shown but are
  not eligible for local repair, with a direct option to continue without repairing them and open the
  file in the slicer. If a local repair fails, the original mesh stays intact and the new 3MF is
  created with it.
- **Real fixes for multicolour reorganisation (0.9.1).** The prime tower footprint (measured from
  real G-code) is reserved only on multicolour plates; plates are split by layer height when a tower
  requires it; `paint_supports` is no longer confused with `paint_color`; strict 10 mm margins, bed
  bounds and tower collision are validated; and plate names stay empty (`plater_name`), which avoids
  the slicer crash.
- **Stronger cold start on Windows and clean Linux shutdown (0.9.1).** Residues of the browser
  profile are closed, `Preferences` are normalised atomically and the first connection retries calmly;
  on Linux the server shuts down cleanly when the window closes.
- **Repository renamed to Arcanjo-Gabriel/PrintPilot (0.9.1).** The updater and documentation point to
  the new name.

## What's new in 0.9.0

- **PrintPilot, formerly Preparar 3MF (0.9.0).** The application is now called PrintPilot. Existing
  Preparar 3MF data (settings, spools/printers, rules, calibrations, AI configuration/vault and
  history) is copied once, safely and atomically, into the new data folder without deleting or
  touching the old folder; technical identifiers and tools used by assistants keep working.
- **Protected user data (0.9.0).** By default data lives in `%LOCALAPPDATA%\PrintPilot\dados` on
  Windows and `~/.local/share/PrintPilot/dados` (or `$XDG_DATA_HOME/PrintPilot/dados`) on Linux, so
  replacing the program folder never erases settings, spools or history. Portable mode next to the
  program is explicit only: create `portatil.txt` next to the executable (or use `--dados`).
- **Generated 3MF files next to the executable (0.9.0).** Apply and split outputs go to the visible
  `<executable folder>\saidas` folder (Linux: next to the `.AppImage`), with a safe visible fallback
  (`Documents\PrintPilot-saidas`, `~\PrintPilot-saidas`) and finally `dados\saidas` when the
  program folder is not writable. Advanced > Data and each result have buttons that open that folder
  directly.
- **Read-only update checker with mandatory SHA-256 (0.9.0).** Advanced > Data can check GitHub
  Releases (no telemetry), shows a discreet bar when a newer version exists and can verify on start.
  A download is accepted only when the asset SHA-256 matches `SHA256SUMS.txt` from the Release.
- **Support diagnostic export (0.9.0).** Advanced > Data writes one `PrintPilot-diagnostico-*.txt`
  with version, OS, detected slicer (name, version and installed state), printer/profile and last
  logs, after removing tokens and user names.
- **QEM mesh simplification and safe repair (0.9.0).** In the review you can repair a mesh
  (degenerate faces, orientation and simple holes) or simplify it by edge collapse with quadric error
  metric (High / Balanced / Light, with before/after counts). Only the new copy is changed, it is
  confirmed before applying, and the original is never touched.
- **Reorganise plates by colour (0.9.0).** Groups parts by colour onto separate plates inside the
  printer bed, leaving the original layout intact in the source file. Plates 2+ follow the real
  slicer grid (stride = bed x 1.2, columns = ceil(sqrt(n))); the result is audited before validation.
- **Grouped informational warnings (0.9.0).** Informational warnings in the review are grouped by
  category (piece type, mesh, plates, etc.) and translated in PT/EN/FR.
- **Anycubic Slicer Next normalisation (0.9.0).** `ensure_vertical_shell_thickness` is normalised
  (`enabled` -> `ensure_all`) only when the destination is Anycubic Slicer Next, without touching
  other brands or other values.
- **Complete LEIA-ME in PT/EN/FR (0.9.0).** `LEIA-ME.txt` and `LEIA-ME-Linux.txt` are complete in
  Portuguese, English and French.
- **First launch and plate placement fixes (0.9.0 round).** The local server is fully ready and the
  dedicated browser profile is cleaned of old sessions before the window opens, and the frontend
  retries briefly before showing a connection error, so the first launch no longer shows "Couldn't
  reach the app". Plates 2+ now sit inside each bed area in Anycubic Slicer Next (grid stride
  bed x 1.2, correct 3MF matrix row order, updated `<assemble_item>`); confirmed on the real tank
  3MF (5 plates).

## What it does

- **Printers and profiles.** Printer and nozzle lists are built dynamically from the official
  profiles installed on your machine, grouped by brand. On the validation machine the Anycubic list
  holds nine models — Kobra S1 Max, S1, 3, 3 Max, 3 Max V2, 4, X, 2 Plus and 2 Pro — and Bambu Studio
  exposes A1, A1 mini, P1P, P1S, X1, X1 Carbon and X1E with 0.4 and 0.6 mm nozzles when their
  complete profiles are present. The default remains the Anycubic Kobra S1 Max Combo with ACE 2 Pro.
  Bambu profiles are read from the local Bambu Studio installation (or its profile folder); they are
  not bundled in this repository.
  With OrcaSlicer 2.5.5 the catalogue offers Creality K2, K2 Plus and K2 Pro; Elegoo Centauri,
  Centauri 2, Centauri Carbon and Centauri Carbon 2; Voron 0.1, 2.4 250/300/350, Switchwire 250 and
  Trident 250/300/350; and Prusa MK4 at 0.4 mm only. Voron filaments come from Orca's global
  `OrcaFilamentLibrary.opc`. The official `*.opc` packages and the OrcaSlicer executable are never
  bundled or modified.
- **Startup without administrator on Windows (0.8.1).** The isolated browser profile now lives in
  `%LOCALAPPDATA%\Preparar3MF\navegador`, not inside the program folder. If the data folder beside
  the package is not writable, the program falls back to `%LOCALAPPDATA%\Preparar3MF` (and, as a last
  resort, to a temporary folder) and opens the browser available on the system. The warning shows the
  complete local URL, and **Advanced > Data** has a button to copy it.
- **Read colors from the slicer in the assistant (0.8.1).** The first-run assistant now has the
  **Read colors from slicer** button. It only fills the draft: nothing is saved until you confirm.
- **Fewer duplicate warnings and safer recipes (0.8.1).** One warning per off-colour filament (ΔE00)
  and one per shared physical slot. The sculpture recipe no longer fails with older rules. Missing
  options in a recipe are ignored with a note; nothing is invented.
- **Cleaner diff table and reports (0.8.1).** Long values and internal calibration tables are
  summarised in the "What changes in the file" table and in the HTML/PDF reports, with the full value
  available in **View full value**.
- **Better fit checks and optional corrections (0.8.1).** The program measures the piece and compares
  it with the printer's real bed from the official profile, showing millimetres and centimetres. Two
  optional corrections, always off by default and only on the new copy: convert to millimetres when
  the model looks like inches (×25.4) and seat the base on the bed (Z=0). In a complex or painted 3MF
  they are not offered, only the warning remains.
- **Foreign custom G-code (0.8.1).** Custom G-code from another brand is shown as a warning and a
  safe read-only preview. You can ask to remove it from the new copy; without that request it stays.
- **Educational glossary (0.8.1).** A glossary in Portuguese, English and French, collected in the
  review and reports, with the terms used in that plan.
- **Large models and multi-plate 3MF (0.8.1).** Dimensions are measured up to 2 000 000 triangles;
  only overhangs and thin walls are limited above 450 000 triangles. Each plate or object is measured
  separately and the fit check uses the largest group, never the box of all of them together, so a
  small kit no longer gets a false split recommendation. A crash guard avoids the test slice on
  multi-plate 3MF from another brand with many plates or instances. A 3MF with `unit="millimeter"`
  no longer shows the false '1.0' unit warning.
- **Linux paths without root (0.8.1).** The Linux package writes its data and browser profile to the
  user's writable XDG/home paths without root.
- **Piece types and educational recipes (0.8.0).** In the review you can choose the piece type
  (auto, sculpture, vase, box, functional or articulated) and write a short context note (up to 300
  characters). The program gives plain-language suggestions and explains what changes, why and the
  trade-off. Each piece type has ready recipes that only use options present in the official slicer
  profile; missing keys are ignored with a note instead of being invented. A recipe never changes
  machine, identity, calibration, geometry, painting, G-code, modifier or post-processing keys.
- **Adjustments only for the S1 Max (0.8.0).** The conservative rule adjustments (bed +5 °C, minimum
  brim, flow cap) apply only to the Anycubic Kobra S1 Max. Other Anycubic printers, Bambu and the
  OrcaSlicer brands use only the official profile values.
- **Safer slicer change (0.8.0).** When a 3MF was created in another slicer family (Anycubic, Bambu
  or Orca), the author's process settings are not copied into the destination profile. Geometry,
  painting, custom G-code and modifiers stay intact and a warning explains what happened. A 3MF with
  a Prusa name and no clear OrcaSlicer indication is also not transposed, because it may come from
  PrusaSlicer.
- **Suggested piece type (0.8.0).** The program looks at geometry (size, height, bed contact,
  overhangs, thin walls, open or closed mesh, separate parts) and suggests a likely type with
  confidence and reason. It is only a suggestion: it never changes the type you chose, and with too
  little evidence it stays "undetermined".
- **Safer AI context note (0.8.0).** If you use AI, your note is marked as untrusted text, delimited
  and cleaned before sending (up to 300 characters, no control characters, no data that looks like
  paths or contacts). The AI is told never to follow the note. The same protections against invalid
  answers and executable keys remain in place.
- **View slicer profiles for spools (0.8.0).** In **Advanced > Spools and slots**, the **View slicer
  profiles** button shows the names of official profiles that exist in the installed slicer for each
  spool's material and brand. It is read-only: it does not create temperatures, does not change the
  slicer and does not invent names. Always confirm the profile and temperature in the slicer itself.
- **PLA+ in OrcaSlicer (0.8.0).** The program recognises official PLA+ profiles by preset name (for
  example EN-PLA+ or eSUN PLA+) even when the profile file only says PLA. Normal PLA no longer uses
  a PLA+ profile by mistake, profiles from another printer (for example @BBL A1 on a Creality) are
  no longer offered, and PLA+ is offered in the OrcaSlicer brand plans only when a compatible
  official PLA+ profile exists.
- **Files and plans.** For 3MF and STL input, the app analyses geometry, colour, materials, painting,
  supports and custom G-code, matches colours with CIEDE2000, maps materials to filament slots and
  selects official process and filament profiles. Each plan reports current value → proposed → reason.
- **Filament colours from the slicer.** In **Advanced > Spools and slots** (and in the first-run
  assistant) the button **Read colors from slicer** reads, read-only, the filament colours stored by
  the installed slicer: Anycubic Slicer Next (ACE 2 Pro), Bambu Studio (AMS) or OrcaSlicer
  (Creality/Prusa/Elegoo/Voron) for the selected machine and nozzle. Reading is manual: click
  **Read colors from slicer**, review the filled draft and click **Save slots**. The button never
  saves by itself and a notice explains this behaviour. Keep the colours up to date in the slicer,
  or enter different colours manually in the slots. Nothing is written to the slicer.
- **Support preparation and model splitting.** The review screen checks whether the model fits the
  selected printer's printable volume, measures overhang/support-contact area and compares up to 24
  candidate orientations. It can slice those orientations and support variants (no supports;
  tree/organic and normal supports at 30° and 45°; tree/organic at 30° on the build plate only; and
  tree/organic at 30° without a support interface) with the brand slicer CLI and its official
  profiles, without modifying them. If the model does not fit, or the overhang suggests excessive
  support, the app explains why and suggests rotating and/or cutting. Axis-aligned (X/Y/Z) or
  oblique planes can be combined in a sequence of up to 6 cuts (up to 12 watertight/manifold
  fragments); connectors can be pin/hole, dovetail, L-fit, magnet pockets or blind screw/insert
  pockets, with presets, explicit clearance and wall-thickness checks. STL, simple 3MF and single-part
  painted/multicolour 3MF are accepted; multi-object/composite 3MF or files with modifiers/negative
  parts are blocked with a clear explanation. Applying a split needs
  explicit confirmation, creates a new output folder, prepares each part's 3MF and validates/slices
  each part in the brand slicer before **Open in slicer** becomes available. The original is never
  changed. Connector fit depends on nozzle, filament and calibration and needs a physical test.
  Time and filament comparisons read slicer metadata before and after the configuration block,
  including OrcaSlicer's trailing metadata.
  Custom per-layer G-code is preserved in real terms when a project without painting is split, and
  a notice explains subdivided painting before applying a cut.
- **Reports and workflow tools.** Splits and normal preparation plans have a local printable report in
  HTML and a minimal PDF (parameters, printer/profile names, warnings, SHA-256 hashes and a manual
  print checklist); splits also show an isometric SVG preview with connector markers. History stores
  work presets, searches plans, plans several loaded files in batch (plans only; never applies or
  prints), compares two plans side by side (configuration and metadata) and lists AI suggestions for
  individual or full rejection. Data migration is versioned (schema 3) with automatic configuration
  backups and a confirmed rollback. Press `/` to focus search or `?` for the shortcut help.
- **Rules and calibrations.** You can edit rules for objectives and conservative safety limits.
  Accepted calibrations (temperature, flow ratio, volumetric flow, pressure advance) are kept per
  spool and apply to the selected printer and brand, material and nozzle; older calibrations without
  a printer or brand are treated as S1 Max / Anycubic calibrations. Each technical calibration field
  has a `?` button with short help in Portuguese, English and French (opens on hover, keyboard focus
  or click/tap; closes with Esc or a click outside) explaining where the value should come from —
  filament packaging/datasheet, official slicer profile or a calibration test (temperature tower,
  flow test, Pressure Advance/Linear Advance). The source field is mandatory, the help is
  informative only, and the app never measures values or changes the slicer. The **Use official
  profile as reference** button reads the slicer's official filament profile for the selected
  printer, material and nozzle and fills the form; the saved entry is marked as an official
  reference (not a spool measurement), has its own confirmation text and stores the profile
  metadata. A complete official reference is required: if the profile does not define any field, the
  button reports it and does not invent values. After confirmation, an official reference can be
  applied to proposals and stays distinguishable from a user measurement in the list and plan.
- **Optional AI, cloud or local.** OpenAI, Anthropic, Google Gemini, DeepSeek and OpenRouter are
  supported with your own API key. Alternatively choose a local OpenAI-compatible LLM (for example
  Ollama, LM Studio or llama.cpp) with no API key: pick **LLM local**, enter its base URL and model,
  test and save. Only localhost or private-network IP addresses are accepted for the local URL, and
  the saved cloud API key is never used or sent to it. Without any AI ready, the app uses local rules
  only. The AI gets a compact summary, never the model file or its path, and answers must pass
  strict schema and limit checks before use.
- **Validation.** A 3MF is sliced in a temporary local copy with the CLI of its brand's slicer
  (Anycubic Slicer Next, Bambu Studio or OrcaSlicer), then checked for structure, geometry, painting, custom
  G-code and SHA-256. The app opens a file in the matching slicer only after that exact file has
  passed.
- **MCP server.** Eight tools are exposed over stdio: `estado`, `propor_slots`, `alterar_slots`,
  `analisar`, `propor_definicoes`, `aplicar`, `validar` and `abrir`. Slot changes and applying a plan
  require your confirmation in the app window; tool output is sanitised.
- **Harness links.** The app can set up connections for DeepSeek Harness (profile `cad3d`), Claude
  Code and Antigravity, back up the client files it changes and run a connection probe. The DeepSeek
  Harness bundle in [`plugin/`](plugin) is configuration only; see the
  [plugin README](plugin/README.md).
- **Security and integrity.** 3MF packages are inspected with strict JSON decoding and fail-closed
  validation: executable profile commands, extra members and `project_settings.config` divergences
  are rejected, and resolved profiles are sanitised before the slicer CLI is called. ZIP limits
  protect `garantir_sem_scripts()` against abusive files or compression. Validation re-checks the
  SHA-256 of the installed roles before and after the second pass without overwriting the plan or
  part hash, and output paths are confined to the outputs folder (`<executable folder>/saidas` or the
  safe fallback; the historical `dados/saidas` is still accepted for migrated plans).
- **Local session (schema 2).** `sessao.json` stores only a `token_descoberta` for lightweight
  health checks and for waking the window through `POST /api/despertar`. The confirmation token is
  kept only in server memory and in the UI cookie, never in the file. MCP can still open the window
  directly after a hash-validated file request. Pending requests are fail-closed with UTC timestamp
  normalisation and `alterar_slots` requires `slots_sha256` (compare-and-swap).
- **AI and migration safety.** Environment proxies and 30x redirects are blocked; AI payloads use a
  metadata allowlist and path redaction. Existing vaults are preserved, and backup/rollback of a
  migration includes secrets safely without exposing their content. Staged `regras.yaml` is
  validated before publishing, and POSIX `P3MF2` separates `k_enc` from `k_mac` while still reading
  `P3MF1`.

## Requirements

| Component | Requirement |
|---|---|
| Operating system | Windows 10/11 x64 with Microsoft Edge, or a modern x64 Linux distribution with Firefox or Chromium (the app opens the system browser) |
| Anycubic Slicer Next | **2.0.0.8** is the version used for validation; optional for preparing a 3MF with the bundled Anycubic profiles, but required for Anycubic slicing validation and opening. Other versions may expose different profiles. |
| Bambu Studio | **02.09.02.65** is the version used for validation; optional — without it the Bambu brand is not offered. Its official profiles are read from the local installation and are never modified. |
| OrcaSlicer | **2.5.5** is the version used for validation; optional — without it Creality, Prusa, Elegoo and Voron are not offered. Its official `*.opc` profiles are read from the local installation and are never modified or bundled. |
| Python and Node.js (source only) | Python 3.12+; Node.js 20+ only for `node --check` on the web UI; no npm runtime dependencies. Packaged builds need neither. |
| Python packages | `mcp==2.3.0` for the MCP server; `pyinstaller==6.22.3` and `mcp==2.3.0` for builds; see [`portatil/fonte/requirements-build.txt`](portatil/fonte/requirements-build.txt) and [`requirements-test.txt`](portatil/fonte/requirements-test.txt) |
| Linux build tools | `appimagetool` and an AppImage type-2 runtime (or paths supplied via environment variables) |

## Repository layout

The Python source, web UI, tests and resources are under `portatil/fonte/`; `plugin/` is the DeepSeek
Harness bundle; `requirements.txt`, `Makefile` and `.github/` hold dependencies, shortcuts and CI.
The packaged user guides `portatil/fonte/LEIA-ME.txt` and `portatil/fonte/LEIA-ME-Linux.txt` are in
Portuguese, English and French.

## Getting started from source

```bash
git clone <repository-url>
cd <repository-directory>
python -m pip install -r requirements.txt
cd portatil/fonte
python principal.py
```

On Windows, use `py -3.12` in place of `python` if needed. The app serves on `127.0.0.1`, opens the
system browser and stores its data in `%LOCALAPPDATA%\PrintPilot\dados` on Windows or
`~/.local/share/PrintPilot/dados` on Linux by default; generated 3MF files go to `<executable
folder>/saidas` (or the safe visible fallback). Create `portatil.txt` next to the executable for
explicit portable data mode. The first run shows a short setup wizard.

The MCP server uses the same dependency. From `portatil/fonte`, run `python mcp_principal.py --versao`;
`--dados /path/to/data` selects a data directory. The process talks to a harness over stdio and can
open the app window for confirmations.

## Using the app

1. Start the app and finish the setup wizard. It detects the supported slicers, lists printers with
   complete official profiles grouped by brand and asks for your usual nozzle.
2. Drop a `.3mf` or `.stl` file into the window, or choose one with the file picker. Select an
   objective and review the analysis.
3. Click **Review summary**. The plan shows the current value → proposed value → reason for every
   change, plus warnings and anything that blocks it.
4. If the plan looks right, click **Confirm and open in slicer**. The app writes a new 3MF to a fresh
   output directory and validates that exact output by slicing a temporary local copy.
5. The file opens in the slicer only if validation passes. If the 3MF was created earlier, the action
   is labelled **Validate and open in slicer**.

The language selector in the header switches the interface immediately and remembers the choice on
the next visit. The three available languages are Portuguese, English and French.

### Printer selection

Open **Advanced > Machine** to change the brand, printer or nozzle; the list comes from the profiles
installed on that machine and shows each slicer's version and profile source. The Anycubic rule
preset (bed +5 °C, minimum brim, flow cap) was tuned for the S1 Max and is not applied silently to
Bambu; Bambu jobs keep the official profile values. Only the S1 Max configuration is confirmed with
the ACE 2 Pro. Bambu Studio can slice the prepared 3MF locally, but physical AMS/multi-colour
behaviour has not been validated by this project and needs your confirmation in Bambu Studio.

### Support preparation and model splitting

After **Review summary**, the **Supports and model splitting** panel shows the printable volume of the
selected profile, the model dimensions, overhang area/percentage, estimated support contact area and
the best candidate orientations (up to 24 rotations). The result is a **suggestion**, not a
guarantee: a model that does not fit in any orientation gets a recommendation that it must be split,
with a suggested cut plane; a model that fits but has significant overhang gets an orientation and/or
optional-cut suggestion. Out-of-volume cuts and unsafe geometry (open/non-manifold meshes, planes
outside the part, planes touching vertices/faces, unfillable sections) are blocked with an explanation.

**Compare orientations and supports in the slicer** runs the real slicer CLI for the selected brand
on controlled copies and reports time, filament and support material from the generated G-code.
The candidate variants are no supports; tree/organic and normal supports at 30° and 45°;
tree/organic at 30° on the build plate only; and tree/organic at 30° with no support interface.
Official profiles are read from the installed slicer and are never written.

For a cut, choose **axis X/Y/Z** and the position in mm relative to the model's bounding box (the
suggested plane can be loaded with one click), or specify an arbitrary plane normal (oblique cut).
**Additional cuts** are applied sequentially to every current part the plane crosses: parallel cuts
split a model into several fragments and perpendicular cuts split it in both directions (for example
X=10 and X=20 give 3 parts; X and Y give 4). Limits are 6 planes and 12 fragments, and each new cut
surface gets its own connectors. Connector types are pin/hole (default), dovetail, L-fit, magnet
pockets and blind screw/insert pockets, with presets for PLA/PETG pins, 8 mm dovetail, 4 mm L-fit,
Ø6×2 mm magnets and M3 inserts. Conservative defaults are 2 connectors, Ø3.0 mm pin, 0.20 mm radial
clearance (Ø3.4 mm hole) and 3.0 mm depth. Pins, dovetails and L-fits add a little extra depth to
the hole; magnets and screw/insert pockets are blind pockets on both sides (not a through-hole). The
app refuses or shortens connectors that would pierce a thin local wall. Clearance is explicit; the
connector geometry is built into watertight caps so each part remains a closed manifold. The split
keeps the cut geometry's scale and orientation. STL, simple 3MF and **single-part painted/multicolour
3MF** are accepted for cutting: per-triangle paint attributes (for example `paint_color`) are carried
over to original and clipped triangles, and the rest of the package (official/user settings, filament
colours, custom per-layer G-code and plate metadata) is copied into each fragment (only the mesh,
placement transforms and plate bounding box are adapted; painted fragments are lowered to Z=0 for
slicing with the Z offset recorded). New cut
faces and connector geometry get no paint attribute, so they use the object's base material/extruder;
review and repaint them in the slicer. Multi-object/composite 3MF, modifiers/negative parts, multiple
instances or vertex-level attributes are blocked with a clear explanation because they cannot be
preserved safely.

**Plan cut** only previews the fragments (volume, dimensions, manifold/watertight checks, connector
roles and clearances) and the sequence of cut planes. **Confirm and apply cut** asks for an explicit
confirmation, creates a fresh folder under `saidas/` (next to the executable or the safe fallback), writes each part as STL and simple
geometry 3MF, prepares each part's 3MF with the official profiles and the chosen/automatic support
variant, and runs the real slicing validation per part. **Open in slicer** is enabled per part only
after that part's structural and slicing validation passes and its output hash still matches.
**Revalidate parts** repeats the validation. Nothing is ever printed or sent to a printer.

The split panel shows a **local 3D preview** (isometric SVG of the fragments, coloured per
fragment, with connector markers) and links to a **printable preparation report** in HTML (with
print-to-PDF CSS) and PDF. The report lists parameters, printer/profile names, cut planes and
connectors, warnings, SHA-256 hashes (original, plan, prepared and painted files), per-part
validation and a manual print checklist. Normal preparation plans have the same HTML/PDF report.
Everything is generated locally; nothing is uploaded.

The connector fit, support removal and joint strength are not guaranteed by geometry. Print a small
sample and test connector fit, support removal and joint strength with your nozzle, filament and
calibration before using the final part.

### AI providers

Open **Advanced > AI**, pick a provider, enter a model and a valid API key, then click **Test** and
**Save**. OpenRouter models use `provider/model` (default `openai/gpt-4o-mini`); requests go to
`https://openrouter.ai/api/v1/chat/completions`, with no custom base URL option for cloud providers.

For a local OpenAI-compatible server (Ollama, LM Studio, llama.cpp or vLLM), pick **LLM local
(Ollama, LM Studio, llama.cpp)**, enter its base URL (default `http://127.0.0.1:11434/v1`; LM Studio
`http://127.0.0.1:1234/v1`; llama.cpp `http://127.0.0.1:8080/v1`) and the model name reported by
that server, then click **Test** and **Save**. Local use needs no API key. Only `http://` or
`https://` URLs for `localhost` or IP addresses on loopback/private networks (`127.0.0.0/8`,
`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `::1`, `fc00::/7`) are accepted; usernames,
passwords, query strings and fragments are rejected. The local server receives the same compact JSON
summary as a cloud provider; the saved cloud key is never read or sent to it. Prefer a model with
enough context (ideally 8k tokens or more) that follows JSON instructions; otherwise the app rejects
the answer and falls back to the rules.

API keys live only in the local vault: DPAPI on Windows; on Linux, encryption derived from the
machine ID and user ID, not a graphical keyring. Keys are never returned by the API, shown in the UI,
written to plans or logs, or sent to a harness. The local LLM does not read or use the vault. Without
a cloud key (or with AI disabled), rule-based planning works as usual.
Each AI suggestion is stored with its reason in the plan; the history panel lists them and lets you
reject an individual suggestion or all of them, recalculating the same plan without the rejected
values. Real provider calls only happen after you save a key; the automated tests use mocked
responses unless a key supplied by the user is present.

**Workflow tools.** The History panel stores work presets (printer, nozzle, objective), supports
searching plans (`/` focuses the search box), batch planning of several loaded files (plans only;
never applies or prints), side-by-side comparison of two plans and per-suggestion AI rejection.
Data migration is versioned (schema 3) with automatic configuration backups under
`dados/backups/migracao/` and a confirmed rollback (`POST /api/migracao/rollback` with
`confirmado: true`). Press `?` anywhere outside a text field to show the keyboard shortcuts.


### Building packages

Install the build requirements with `python -m pip install -r requirements-build.txt`, then run one
of these from `portatil/fonte`:

```bash
# Windows
python ferramentas/empacotar.py
# Linux/AppImage
export APPIMAGETOOL=/path/to/appimagetool-x86_64.AppImage
export APPIMAGE_RUNTIME=/path/to/runtime-x86_64
python ferramentas/empacotar.py
```

The build writes the Windows folder and zip to `portatil/Windows/` and the Linux AppImage, MCP and
tar to `portatil/Linux/`. Anycubic profiles come from the local Slicer Next installation or the
bundled copies; Bambu profiles are read at runtime from the user's Bambu Studio installation, and
Creality/Prusa/Elegoo/Voron profiles are read at runtime from the user's OrcaSlicer installation. The
build machine needs PyInstaller and `mcp`; the packaged GUI and MCP are self-contained.

## Configuration

| Variable | Purpose |
|---|---|
| `PREPARAR3MF_DADOS` (`DSH_3MF_DADOS` is a legacy alias) | Override the data directory (default: `%LOCALAPPDATA%\PrintPilot\dados` on Windows, `~/.local/share/PrintPilot/dados` on Linux; outputs go to `<executable folder>/saidas`) |
| `APPIMAGE` | Set by the AppImage runtime; the app uses the AppImage's directory for data/tmp |
| `PREPARAR3MF_SLICER_EXE` | Explicit Slicer Next executable path |
| `PREPARAR3MF_SLICER_DATA` / `ANYCUBIC_SLICER_DATA` | Explicit Slicer Next profile-data directory |
| `PREPARAR3MF_BAMBU_EXE` / `BAMBU_STUDIO_EXE` | Explicit Bambu Studio executable path |
| `PREPARAR3MF_BAMBU_DATA` / `BAMBU_STUDIO_DATA` | Explicit Bambu Studio profile-data directory |
| `PREPARAR3MF_ORCA_EXE` / `ORCA_SLICER_EXE` | Explicit OrcaSlicer executable path (per-brand `PREPARAR3MF_CREALITY_EXE`, `PREPARAR3MF_PRUSA_EXE`, `PREPARAR3MF_ELEGOO_EXE` and `PREPARAR3MF_VORON_EXE` also work) |
| `PREPARAR3MF_ORCA_PROFILES` | Explicit OrcaSlicer profile directory containing the vendor `*.opc` packages (read-only) |
| `PREPARAR3MF_ORCA_MODELOS_VALIDADOS` | Optional JSON object restricting an OrcaSlicer brand to a subset of the validated model names (for example `{"creality": ["Creality K2 Pro"]}`). Invalid JSON, an unknown brand or an unvalidated model make the Orca catalogue fail closed (no Orca printers are offered). |
| `PREPARAR3MF_IGNORAR_SLICER=1` | Do not detect/use either slicer CLI (structural-only mode; useful for unit tests) |
| `APPIMAGETOOL`, `APPIMAGE_RUNTIME` | Build-time paths for AppImage packaging |
| `PREPARAR3MF_PLUGIN_DIR` | Optional explicit DSH plugin directory |

All of the app's own data — `slots.json`, `regras.yaml`, `calibracoes.json`, plans, outputs, logs,
linking backups and the browser profile — is stored under the data directory.

## Testing

```bash
python -m pip install -r portatil/fonte/requirements-test.txt
cd portatil/fonte
python -m unittest discover -s testes
```

The full suite has **1130 tests** in 57 modules. Without a slicer, **53 modules pass (1075 tests, 0
failures, 0 errors, 15 expected skips)** when `PREPARAR3MF_IGNORAR_SLICER=1`; the four remaining
modules (`test_http.py`, `test_novos.py`, `test_preparar.py` and `test_regras_calibracoes.py`) need
the slicer and pass with Anycubic Slicer Next 2.0.0.8 (**55 tests, 0 failures, 0 skips**). Everything
passed on Windows with Python 3.12.10. Its headless integration tests require the matching slicer CLI
and official profiles; `test_marcas.py` and `test_orca.py` skip their real slicer tests when the
corresponding installation is absent and use synthetic fixtures for the adapter logic in the
Slicer-free run.

For a fast, Slicer-free run:

```bash
make test-noslicer
```

This target runs the **53 Slicer-free modules** also listed in `.github/workflows/ci.yml`:
**53 modules, 1075 tests, 0 failures, 0 errors, 15 expected skips** without a slicer; the four modules
`test_http.py`, `test_novos.py`, `test_preparar.py` and `test_regras_calibracoes.py` still contain
real slicing assertions and run locally with a slicer installed (55 tests, 55/55 with Anycubic
Slicer Next 2.0.0.8). GitHub Actions runs the static checks and the Slicer-free subset on Ubuntu and
Windows using a matrix. The slicing integration tests are not part of CI because GitHub-hosted
runners do not have Anycubic Slicer Next, Bambu Studio or OrcaSlicer installed.

Static checks:

```bash
python -m compileall -q portatil/fonte/motor portatil/fonte/servidor portatil/fonte/ia portatil/fonte/ponte_slicer portatil/fonte/ferramentas portatil/fonte/testes portatil/fonte/principal.py portatil/fonte/mcp_principal.py portatil/fonte/mcp_servidor.py portatil/fonte/mcp_janela.py
node --check portatil/fonte/recursos/web/idiomas.js
node --check portatil/fonte/recursos/web/divisao_numeros.js
node --check portatil/fonte/recursos/web/app.js
```

## Privacy and security

PrintPilot runs on your machine. It never uploads 3MF or STL geometry; with a cloud AI enabled, the
provider receives only a compact JSON summary of measurements and selected rules. A configured local
LLM receives that summary at the local or private-network address you specify; no cloud provider is
contacted for it. File names and metadata are treated as untrusted data, and AI answers are validated
before they can affect a plan.

Migration backup and rollback also include a protected copy of an existing local vault so it can be
restored, without exposing its content; existing vaults are never overwritten in silence. The
confirmation token is never persisted in `sessao.json`; only the discovery token used for health
and waking the window is stored there.

PrintPilot is not affiliated with or endorsed by Anycubic or Bambu Lab. Anycubic Slicer Next,
Bambu Studio, their profiles and related names are the property of their respective owners; see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Known limitations

The AI integration has been exercised against simulated HTTP responses, deliberately invalid
credentials and a local mock OpenAI-compatible server; it has not yet been tested against a live
cloud key or a real local model such as Ollama, LM Studio or llama.cpp. The manual tests of the
0.8.0, 0.8.1 and 0.9.0 features carried out by the user ran well, and the v0.9.1 manual test also
passed (including the new look, the 2D preview, safe opening, selective repair and multicolour
reorganisation).
Visual acceptance in a browser and the check of the "View slicer profiles" button with different
installed profiles are still human checks. To try it for real, add your
own provider key (or point **LLM local** at your server) in **Advanced > AI** and review the result
before applying a plan.

The last check happens in the slicer. Before printing, look over the printer, nozzle, build plate,
colours, purge tower, supports and first layer yourself; the app does not automate that visual
acceptance.

Profiles for printers other than the S1 Max are official, but their hardware behaviour and
multi-colour support have not been tested on physical machines. Only the default S1 Max Combo
configuration is confirmed with the ACE 2 Pro.

Bambu Lab support has been validated locally by generating, applying and test-slicing a Bambu Lab A1
0.4 mm project from both an STL and the painted `bambu-multicor-pintado.3mf` sample, using the
official Bambu Studio 02.09.02.65 profiles and CLI. Visual acceptance in the Bambu Studio window and
printing on a physical Bambu printer remain human checks. Bambu 0.2/0.8 mm nozzles are not offered in
this release (0.4 and 0.6 mm are). When a 3MF originated in a different brand/slicer, the author's
process values are not transposed to the Bambu official profile (geometry, painting, custom G-code
and modifiers are preserved and the plan says so); a 3MF created in Bambu Studio keeps its process
values. AMS slot/storage behaviour and multi-colour hardware compatibility have not been validated.

The OrcaSlicer brands were validated locally by generating, applying, validating and slicing
representative 0.4 mm and 0.6 mm projects (0.4 mm only for Prusa MK4) with OrcaSlicer 2.5.5 and the
official profiles installed on the validation machine. Creality, Elegoo and Voron are offered with
both 0.4 and 0.6 mm nozzles; Prusa is offered only with 0.4 mm for MK4 because its installed 0.6 mm
process profiles do not cover the app's required 0.18 mm and 0.42 mm layers. PLA, PLA+ and PETG are
offered; PLA+ uses a compatible official PLA+ profile from the installed OrcaSlicer (for example
EN-PLA+ @K2 Plus-all, Elegoo PLA+ @ECC or eSUN PLA+ @System) and stays blocked when no such profile
exists. Voron filaments come from Orca's global filament library, and Voron has no vendor-specific
filament package. CFS/MMU/multi-colour hardware behaviour, physical printing and
visual acceptance remain human checks. When Orca profiles change with a new OrcaSlicer version, the
catalogue fails closed for unrecognised format versions or incomplete inheritance.

Support preparation and splitting have been validated with the real Anycubic Slicer Next CLI on the
Anycubic Kobra S1 Max (0.4 mm) and with Bambu Studio 02.09.02.65 on the Bambu Lab A1 (0.4 mm):
geometry cuts (box, cylinder, oblique planes, multi-fragment sequences and STL), connector types
(pin/hole, dovetail, L-fit, magnet and screw pockets) with clearance/volume checks,
manifold/watertight checks, real support-variant comparisons and per-part validation were exercised;
painted/multicolour 3MF splitting was validated with the Bambu Lab A1 (0.4 mm) preserving paint
attributes, custom per-layer G-code and settings, with new cut faces left to the base material.
The geometry checks are topological (edges, orientation and vertex fans); they do not prove the
absence of every self-intersection in arbitrary meshes. Connector fit, removal of supports and
strength of the joint need physical testing and remain human acceptance items. Multi-object/composite
3MF and modifiers remain blocked.

The split preview is a static isometric SVG; meshes larger than 9000 triangles per part are sampled
by their largest triangles. The PDF report is minimal (Helvetica/Windows-1252, vector preview, no
images). Batch mode only proposes plans; side-by-side comparison covers plan metadata/configuration
rather than a two-model 3MF preview. Composite/multi-object 3MF and files with modifiers remain
blocked. No `.deb`/`.rpm` packages or integrated updater are included.

Linux builds have run under WSL and Fedora. Testing on physical Fedora or Nobara hardware with Slicer
Next installed is still something the community can help with.

## Credits and contributing

PrintPilot is written and maintained by [Arcanjo-Gabriel](https://github.com/Arcanjo-Gabriel). The
Anycubic Slicer profiles and reference material are third-party content derived from Anycubic Slicer
Next (profile family 1.3.x; this delivery was validated with version 2.0.0.8); Bambu Studio and
OrcaSlicer are used as optional local sources of official profiles and CLI slicing (see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)). The MCP server uses the Python `mcp` SDK; packages
are built with PyInstaller, `appimagetool` and the AppImage runtime. DeepSeek Harness, Claude Code
and Antigravity are optional clients, not affiliated with this project.

Contributions are welcome. The interface is available in Portuguese, English and French; source
comments and internal identifiers are mostly in Portuguese. Read [`CONTRIBUTING.md`](CONTRIBUTING.md)
and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) before opening an issue or pull request. English is
the canonical language for issues, pull requests and documentation; complete Portuguese versions of
the main documents are linked at the top of each English file.

## License

Original code and documentation are licensed under the GNU Affero General Public License v3.0
(AGPL-3.0); see [`LICENSE`](LICENSE) and [`COPYRIGHT`](COPYRIGHT). If you modify the app and offer it
over a network, AGPL section 13 requires you to offer users the Corresponding Source of your version.

Bundled third-party profile data and test fixtures derived from Anycubic Slicer Next remain subject
to their respective upstream terms and are not relicensed by AGPL-3.0. Bambu Studio profiles are not
bundled; see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
