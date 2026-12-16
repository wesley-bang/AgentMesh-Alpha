# Rights and source matrix · Alpha 1

Keep the project MIT copyright, permission and warranty notice with code and documentation. Keep the independent Three.js MIT notice with the browser bundle. Asset data and derivatives follow the separate asset terms. See `LICENSE`, `LICENSES/ASSETS.md` and `catalog.json` in the source tree. The catalog supplies each exact original URL, acquisition metadata and SHA-256. No source binary, model, image, raw report or third-party installer is included.

| Scope | Author and origin | Distribution decision |
|---|---|---|
| Framework, tests and guides | AgentMesh contributors, 2026 | MIT, preserve notice |
| Viewer renderer | Three.js authors, [r180](https://github.com/mrdoob/three.js/tree/r180), adopted 2026-12-15 | MIT, selected modules and GLTFLoader bundled and minified with esbuild 0.25.10. Preserve `tools/viewer/web/vendor/LICENSE.three.txt`. Bundle SHA-256 `9ddba8d2adf1d6699ecfa0805cc99f86c6eb523f46d4be9be67be52b7394e2cf` |
| Original anime | pixiv Inc. / VRoid Project, HairSample_Female, UniGLTF 1.28 | Fetch exact CC0 sample. Clothing, shoes and hair removed, pose, skinning and proportions adapted. UVs and face layers preserved. Legacy keeps colors |
| Vita, Vivi, Victoria Rubin | pixiv Inc. / VRoid Project, beta samples 3, 2 and 4, respectively | Fetch exact CC0 samples. Fixed body selection, original split geometry, UVs, restored skin weights and neutral alpha materials |
| Stylized western | Julien Kaspar, Blender Studio, Human Base Meshes 1.4.1 | Only CC0 Body Female - Stylized with eyes. Orientation, scale and neutral materials adapted. Retain source contacts |
| Geometry-derived signatures and contact data | Selected assets above | Retain CC0 provenance with the reference data. No permission inferred for other files in any archive |

[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/legalcode.en) covers modification, commercial use and redistribution within the rights waived. No trademark, patent, privacy clearance or warranty follows. Project asset edits and previews are dedicated under CC0 to the extent of rights held. Recheck terms and signatures on every source change.

### VRoid

The [publisher's CC0 list](https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use) names HairSample_Female and the three beta avatar samples. The [mirror](https://github.com/madjin/vrm-samples/tree/e16eb187100149a315ad92c3c9968f1d5baa6c7d/vroid/beta) dated 2022-09-08 is third-party. Hash checks establish file identity only. Embedded authors are blank. Embedded title, CC0 and commercial Allow are checked at fetch. Original anime catalog acquisition 2026-12-15, original publication date unverified, SHA-256 `adfd242317aaabc773f31f7fff7b013979fbb5baa47e97427a78913d9cb4e979`. Family Hub records dated 2018-12-17, verified 2026-12-15.

| Sample and publisher | UniGLTF 1.24 source SHA-256 |
|---|---|
| [Vita · beta 3](https://vroid.pixiv.help/hc/en-us/articles/360014900113) | `f2bf78f28a24e2f75f5ca0b6c3b646654c394e4b03592dfaa0d0633ef0972b4d` |
| [Vivi · beta 2](https://vroid.pixiv.help/hc/en-us/articles/360014900273) | `eaf902e041a7a810f1423599ae75682f61184ab6ef0206da9a8ed9caa8ec3a9d` |
| [Victoria Rubin · beta 4](https://vroid.pixiv.help/hc/en-us/articles/360014900233) | `b1372131bdbf233f46320146d565f342a7e4f6f4b8f2aefb301f1a283ec07e1e` |

### Blender Studio

[Blender's demo page](https://www.blender.org/download/demo-files/) lists Human Base Meshes v1.4.1 under CC0. The [official directory](https://download.blender.org/demo/asset-bundles/human-base-meshes/) dates the ZIP to 2026-01-20. Acquired 2026-12-15. ZIP SHA-256 `811f43accbb31a88266d932f8f5563b2d13586fca0ba2693aad1f5fe582b3515`. Member `human_base_meshes_bundle.blend` SHA-256 `3c121505651140ceb4d69fd1d8923f7788ffadd81672f5be14845a5f2c75c137`. The adapter requires the embedded author and CC0. Exclude other collections and scripts.
