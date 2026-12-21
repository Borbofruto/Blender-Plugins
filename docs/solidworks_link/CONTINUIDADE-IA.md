# Continuidade técnica — SolidWorks Link

Branch: solidworks-link-dev. Source: src/solidworks_link. Keep Better Item and existing ZIPs untouched. This is a development prototype, not a validated release.

## User requirements (do not reinterpret)

- Blender selects native .SLDPRT/.SLDASM files on disk. SolidWorks is the only source of truth. No manual STEP, no push from SolidWorks, no mandatory running SolidWorks for import/refresh.
- Link: geometry external to the project .blend; local scene identity, transforms, materials, modifiers, mapping metadata; missing CAD should hide the linked geometry and report missing source. Cache is derived, not truth. Refresh on explicit request after a CAD save. Check source changes without automatically replacing scene. Assemblies must check all part dependencies.
- Import: local editable independent geometry. Make Local converts Link to Import.
- Quality per unique part in assembly and standalone part; visual controls (segment target/presets), not engineering accuracy UI. Feature-specific quality is future work; surface-specific control may be enough. Do not recreate feature history or use mesh subdivision as fake exact tessellation.
- Assemblies: saved occurrence hierarchy and transforms, repeated parts share mesh, configurations correctly distinguished. Missing/ambiguous parts or unsupported configs must be explicit, not silent substitutes.
- Refresh/relink: stage before mutation, preserve objects/scene work, warn for major geometry changes or wrong-file identity, user confirmation and rollback. UVs should be preserved when possible, not promised unconditionally.

## Start here tomorrow (local Codex)

1. Inspect committed code and upstream pinned readers; do not assume it works. Review backend.py and __init__.py for Blender API errors, object lifecycle, coordinate transforms, unit scale, cache persistence, local material overrides, and cleanup. Compile all Python files and run pure tests.
2. Create private local fixtures in a temporary folder (never commit CAD client assets): simple plate with hole and fillet; cylinder; multi-body part; assembly with two instances, rotated and mirrored component, nested assembly and two configurations. Use SolidWorks Save, then close it and read files from Blender.
3. Run upstream reader tests or equivalent direct calls first. Compare exact part geometry to SolidWorks dimensions and visual shading. Verify orientation/scale, normals, boundaries, hidden bodies. Use Blender background scripts plus actual GUI for file picker and refresh.
4. Replace provisional assembly matching: upstream swreader.Node lacks source/config/occurrence fields. Patch vendored reader with explicit attribution/diff or make adapter; carry swFileRef/full path, swID, configuration, parent occurrence, suppressed/hidden, and saved transforms. Resolve paths exact first, no ambiguous basename guessing; track subassembly source files too. Use independent part geometry and refuse unknown configuration unless user explicitly accepts a documented fallback. Test saved part modified without resaving parent assembly.
5. Fix staging/refresh first: source roots and occurrences should have stable identifiers, not enumeration order; match bodies conservatively. Preserve user transform offsets separately from CAD transforms, apply new CAD placements, reconcile added/deleted occurrences only after explicit confirmation. No partial mutation on exceptions. Implement relink using staged validation and retain previous revision. Current coarse signature is not sufficient for identity proof.
6. Fix cache lifecycle: external library per source revision/config/quality, shared among instances. Verify local object + linked mesh works with material slots. Cache must be regenerable on opening when absent, or provide clear Rebuild Cache; source missing hides even if cache exists. Use relative paths and support Save As/relocation. Never delete a shared library automatically. Avoid serializing local geometry in Link. Test Make Local and disable/re-enable. Use cheap stat checks followed by hashes only when needed.
7. Preserve object materials through local slots with stable mapping, generate CAD face attributes/UVs where available; store projection/UV override metadata separately. Report unmapped faces or UVs. Test re-tessellation with materials, camera, modifiers, manual UVs. Manual UV transfer is not an initial release guarantee.
8. Add UI for per-part quality (current dialog is rudimentary), refresh/relink, state and warnings. Verify quality changes affect polygon count and improve silhouette; avoid needless retessellation of other parts. Measure file size, RAM separately. Viewport/render quality split and surface/feature tessellation after core validation.

## Acceptance matrix (record actual evidence)

- Direct part and assembly import with SolidWorks closed; no STEP/export action.
- Exact geometry quality low vs high, monotonic triangle count on simple curved fixture, no new boundary cracks.
- Assembly repeated part shares mesh; per-part quality; nested assembly, mirrored transforms, unit scales; configuration mismatches explicit.
- Link save/reopen: local .blend does not contain generated mesh geometry, compare size to Import; cache absent and source missing behave safely.
- Save CAD hole edit, refresh only in Blender; cameras, transforms, material overrides survive. Save component without assembly save; detected.
- Wrong relink, structural change, failed parse, missing dependency: no silent overwrite, explicit warning and reversible behavior.
- Make Local: editable mesh, survives source/cache removal.
- Test Blender 4.5 LTS and user's installed version; build extension ZIP only once passing. Record tested versions, fixture details and pass/fail. Do not market as complete before evidence.

Commands:

    python -m unittest discover -s tests/solidworks_link -v
    python -m compileall -q src/solidworks_link
    blender --command extension build --source-dir src/solidworks_link --output-dir dist

No tests were run in initial ChatGPT GitHub-only environment. Do not conflate upstream tests with our results.
