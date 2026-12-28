# KiCad-Library

Shared parts catalogue of the OpenDrone hardware line: one symbol library,
one footprint library, the 3D models, and the exact datasheet PDF for every
physical symbol. Board repositories pin it as the submodule
`hardware/KiCad-Library` under the nickname `OpenDrone`. This is a library,
not a board: there is no schematic, no ERC and no DRC here.

[README.md](README.md) is the human guide. It owns the layout table, the
usage modes, the path contract and the membership, datasheet and authoring
rules. Do not restate them; follow them.

## What an agent may change

- Symbols in `symbol/OpenDrone.kicad_sym` and footprints in
  `footprint/OpenDrone.pretty/`, through the KiCad editors or scripted after the
  [board rules](https://github.com/OpenDrone-hw/.github/blob/main/CONTRIBUTING.md#board-rules). Never
  text-edit `.kicad_sym` or `.kicad_mod`.
- Models in `3dmodel/`, referenced from footprints as
  `${OPENDRONE_LIB}/3dmodel/<file>`.
- PDFs in `datasheet/` and their entries in `datasheet/manifest.json`.
- `PARTS-USED.md` only through `tools/build-parts-index.py`; `pcm/` only
  through `tools/build-pcm.py`. Both files are generated.
- `ALTERNATES.md` by hand, keeping which rows have their datasheet read.

## Tools

Both run with system `python3` from the repository root and take no `--help`:
an unknown argument is ignored, and both write files.

| Command | Effect |
|---|---|
| `python3 tools/build-parts-index.py` | Rewrites `PARTS-USED.md` from the `.kicad_sch` files of every board repository checked out next to this one (it scans the parent directory, so it finds nothing from an isolated clone). Board stage comes from the `status-*` GitHub topic through `gh`, cached locally (gitignored) in `tools/.status-cache.json` for offline runs. |
| `python3 tools/build-parts-index.py --check` | Same, then lists what differs and exits 1 when a symbol is on no manufactured board or a manufactured non-generic part is missing from the catalogue. |
| `python3 tools/build-pcm.py <version>` | Writes `dist/OpenDrone-KiCad-Library_<version>.zip` (git-ignored) and rewrites `pcm/packages.json` and `pcm/repository.json`. With no argument it uses `1.0.0`. |

## Validation

Before every pull request, from the repository root:

```sh
python3 tools/build-parts-index.py --check   # from a checkout next to the board repos
```

plus the symbol, footprint and dangling-reference checks in the README
"Authoring" rule. A change to `pcm/` or `dist/` belongs only in a release
commit.

## By task

- Add a part from LCSC: confirm a board at `status-alpha` or beyond uses it (`PARTS-USED.md`, or the board's schematic). Bring the symbol, footprint and models from that board's `hardware/lib*` into the KiCad editors here; set the symbol's Footprint to `OpenDrone:<footprint>`, the LCSC number in a property named `LCSC`, and the model path to `${OPENDRONE_LIB}/3dmodel/<file>`. Then add the datasheet (next task) and run the checks.
- Add a datasheet: copy the PDF to `datasheet/<file>.pdf`, add a `documents` entry in `datasheet/manifest.json` with `symbols` and `source_url`, set each listed symbol's `Datasheet` field to `${OPENDRONE_LIB}/datasheet/<file>.pdf`.
