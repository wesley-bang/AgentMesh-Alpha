# Build and compare locally

Use a trusted Git checkout. Install Python 3.13.5 and [Blender 5.3.1](https://download.blender.org/release/Blender5.3/) for Windows x64. Run PowerShell at the repository root with Blender on PATH or set `BLENDER` to its executable. The Viewer reads the Git revision and requires the checkout. A wheel alone supplies the CLI and Python API.

```powershell
py -3.13 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -e .
& $py -m agentmesh list
& $py -m agentmesh inspect anime_female_01
& $py -m agentmesh fetch anime_female_01
& $py -m agentmesh build examples/default.json --offline --out output/first
& $py -m agentmesh validate --input output/first/character.blend
```

Open `output/first/character.blend` in Blender. The GLB uses metres and Y-up. The BLEND uses metres and Z-up. Keep the GLB paired with its own metadata. Use `--no-render` to skip PNGs. Use `--materials legacy` only for the original model and choose a new output directory.

### Fetch the other four sources and disconnect

```powershell
foreach ($id in 'anime_female_vita','anime_female_vivi','anime_female_victoria','stylized_female_western_01') {
    & $py -m agentmesh fetch $id
    if ($LASTEXITCODE) { throw "Fetch failed for $id" }
}
foreach ($name in 'vita','vivi','victoria','studio','short','long') {
    & $py -m agentmesh build "examples/catalog/$name.json" --offline --out "output/$name" --no-render
    if ($LASTEXITCODE) { throw "Build failed for $name" }
    & $py -m agentmesh validate --input "output/$name/character.blend"
    if ($LASTEXITCODE) { throw "Validation failed for $name" }
}
& $py -X utf8 -m tools.viewer.server prepare
& $py -X utf8 -m tools.viewer.server serve
```

Open the printed loopback URL in a WebGL2 browser. Compare the two presets, switch the right-hand model, change supported values and choose rebuild. Fixed models show no body fields. Camera changes affect both sides. For local import choose the matching GLB and metadata. Stop with Ctrl+C.

### Troubleshooting and checks

- Fetch verifies pinned bytes in `assets/source` under the current directory. If a host rejects a download, retry the same verified source later. Preserve any mismatched file for investigation. Never bypass a digest or substitute another asset.
- A failed command returns nonzero. Check the JSON, keep failed reports separate and use a fresh output name. Treat only trusted project BLENDs as inputs. Keep the server on loopback.
- For developer tests, install `jsonschema==4.26.0` and `ruff==0.17.7` into the same environment. Run `ruff check agentmesh tests` from that environment, then `& $py -m unittest discover -s tests -v` and `& $py -m unittest discover -s tests/parameters/am116 -v`. Set `AGENTMESH_INTEGRATION` and `AGENTMESH_CATALOG_INTEGRATION` to `1` for Blender integration with verified caches.
