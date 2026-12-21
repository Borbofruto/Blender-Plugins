# SolidWorks Link (0.1.0 development)

Blender extension for direct disk-based SolidWorks parts and assemblies. No manual STEP exports, no send button in SolidWorks. Independent project, not endorsed by Dassault Systèmes.

**Status: unvalidated engineering prototype. Do not use on production scenes yet.** No Blender or SolidWorks execution was available during this initial commit. Upstream readers are vendored at pinned revisions; see THIRD_PARTY.md.

## Development workflow

Build from repository root (Blender 4.5 LTS or newer, target not certified):

    blender --command extension build --source-dir src/solidworks_link --output-dir dist

Install the resulting ZIP from disk in Blender Preferences. Save a disposable .blend first, then open N > SW Link. Link CAD writes immutable external mesh libraries to .swl_cache beside the .blend; Import CAD creates ordinary local meshes. Check Source detects changed/missing source and dependency files. Refresh / Rebuild reads the original files again. Make Local copies linked mesh data into the scene.

Quality is a visual circular-segment target mapped internally to tessellation tolerance; not an exact segment count for every curve. Per-part override is experimental. No feature-level tessellation yet.

## Known limitations (must be addressed before release)

- Exact geometry and assembly readers are reverse engineered, not universal SolidWorks compatibility. Assemblies need referenced parts accessible for exact geometry. Saved configurations are not verified; never assume geometry is from the correct configuration.
- Assembly source path/configuration identity and occurrence matching are provisional. Structural changes are refused rather than replacing the scene. Existing occurrence transforms are preserved on refresh; CAD placement changes are not yet propagated.
- Assembly builder may require upstream display geometry to parse even when part files are available. Optional fallback is explicit and may be stale. Exact part imports currently fail rather than silently fall back.
- External mesh library caching needs save/reopen, missing source and missing cache tests. Current implementation checks sources on load or manual request; no auto-rebuild on cache deletion, no automatic polling, no safe cache GC. File paths for dependencies currently absolute. Save As and relocation need work.
- Only object-level material slot restoration is attempted, and slot count can change. Manual UVs, face material mapping, custom normals after transform, and modifiers depending on topology are not certified.
- Refresh uses order-derived provisional identities and a coarse change heuristic, not robust CAD topology matching. Relink and Revert Update not implemented. Multi-body mapping and assembly transforms require local validation.
- No packaged release or root README release entry until tests pass. No Better Item changes.

See ../../docs/solidworks_link/CONTINUIDADE-IA.md for implementation priorities and acceptance tests.
