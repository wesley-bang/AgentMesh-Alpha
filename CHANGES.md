# v0.1.0a1 · source candidate 2

Package version 0.1.0a1 targets Windows x64, Python 3.13.5 and Blender 5.3.1. This revision aligns the version and adds contribution and security guidance. Model code, reference data and validation rules are unchanged from candidate 1. Install from source. No wheels or model files are distributed.

- Added three fixed VRoid beta bodies and per-model Viewer forms. Rebuilds use local verified sources. The five models share the CLI and retain separate capabilities.
- Changed the original model to parameter contract v2. The v1 schema and frozen samples remain available for regression tests. Height 1.85 m is now within the input domain. The 80 reference cases sample that domain.
- Preserved the Studio model's 370 paired lip and toe contacts. The three related T poses retain exact source-specific seams and contact pairs, including hand contacts. Vivi preserves its eyelash alpha peak of 251. Matching counts alone cannot authorize a changed pair.
- Only the exact white short and long configurations with the reviewed source, geometry, rig, expression and measurement signatures can carry the raw Proportions exception. A change to height 1.651 m in either example fails validation. These limits protect the reviewed rest shapes.
- Seven reference builds report pose failures. No promise of arbitrary animation, game engine compatibility, unrestricted combinations or identical output across platforms. Linux is outside this candidate's verified target. Use Windows x64 and the pinned Blender release for exact comparisons.

On WSL the default GLB differs, the three related T poses fail normal checks and short and long lose their exceptions. Keep the original checks in place. See [security](SECURITY.md) and [contributing](CONTRIBUTING.md).
