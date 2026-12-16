# AgentMesh Alpha v0.1.0a1

Build a character from JSON, edit the resulting BLEND and compare exported GLBs at the same scale in a local browser. Blender reopens the saved file, checks the resting mesh and imports the GLB again.

Start with the [quickstart](QUICKSTART.md), [agent instructions and automation example](AGENTS.md) or [release notes](CHANGES.md). This source-only alpha supports Windows x64 with Python 3.13.5 and Blender 5.3.1. Use that exact stack for fingerprint comparisons. WSL produces different output and rejects several builds. Linux and macOS are unsupported.

See [contributing](CONTRIBUTING.md) for tests and [security](SECURITY.md) for confidential reporting.

| Model ID | Body controls | Rig and expression data | Material modes |
|---|---|---|---|
| `anime_female_01` | 16 controls, A pose | 58 bones, 41 expressions | white, legacy |
| `anime_female_vita` | Fixed T pose | 60 bones, 41 keys, 15 semantic groups | white |
| `anime_female_vivi` | Fixed T pose | Same as Vita | white |
| `anime_female_victoria` | Fixed T pose | Same as Vita | white |
| `stylized_female_western_01` | Fixed stylized body and eyes | No rig, skinning or expressions | white |

Only the first model supports body Morph. Its v2 schema accepts height in metres from 1.30 to 2.00, 14 scale factors from 0.80 to 1.20 and cheek fullness from −1 to 1. Controls interact before final height normalization. Every combination must pass its own build. All four fixed models require omitted or empty parameters. Facial expression keys do not provide body controls.

White preserves UVs and neutral PBR regions. VRoid models keep white RGB masks with source alpha for facial detail. The Studio model has no image textures. Legacy retains original color for compatibility.

Read `quality.json` and the independent `validation.json`. Both should have empty `errors`, `passed` true and `roundtrip.passed` true. Preserve raw findings and any reviewed exceptions. Pose diagnostics can fail on a successful build. Only evaluate a build from a fresh output directory.

The framework and documentation use the MIT license. Keep the Three.js notice with the Viewer. Consult [asset rights](RIGHTS.md) before using derived data. Downloads, generated models and previews are separate from this source distribution.
