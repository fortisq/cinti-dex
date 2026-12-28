# Cinti DEX — Schemas and Validation Contract

**Status:** Draft v0.1  
**Date:** 2026-11-21  
**Parent plan:** [`../GAME_TEMPLATE_PLAN.md`](../GAME_TEMPLATE_PLAN.md)  
**Scope:** Concrete data contracts for §5 (Blueprint), §13 (Completeness Audit), and §14 (Template Artefacts). No application code yet.

---

## 1. Files

| File | Purpose | Schema ID |
|---|---|---|
| `game-blueprint.schema.json` | Versioned source of truth for one game project | `cinti-dex.game-blueprint/1` |
| `completeness-audit.schema.json` | Green/amber/red gate report for a blueprint revision | `cinti-dex.completeness-audit/1` |
| `template-manifest.schema.json` | One immutable, published template version and its kit | `cinti-dex.template-manifest/1` |
| `../examples/pilot-blueprint.json` | Filled pilot blueprint (Unity third-person RPG) | — |
| `../examples/pilot-audit.json` | Green audit for the pilot blueprint | — |
| `../examples/amber-audit.json` | Amber audit with one active accepted gap | — |
| `../examples/pilot-template.json` | Manifest for the pilot template version | — |

All schemas use JSON Schema Draft 2020-12. All are closed by default (`additionalProperties: false`) except where an `x-` extension namespace is explicitly allowed. Unknown fields are errors, not silent data.

---

## 2. Validation layers

A document is only valid when **all five layers pass**. JSON Schema alone is never enough.

| Layer | Name | What it checks | Owner |
|---|---|---|---|
| 1 | Structural | Types, required fields, enums, patterns, formats | `jsonschema` |
| 2 | Referential | Every ID resolves; no orphans or duplicates | `server/blueprint.py` |
| 3 | Semantic / policy | Hard rules, gates, budgets, placeholders, `TBD` | `server/blueprint.py` |
| 4 | Reproducibility | Pinned versions, hashes, clean-machine build | Doctor + CI |
| 5 | Human | Visual targets, asset approval, release sign-off | Reviewer / owner |

Layers 1–3 are implemented in [`../PHASE1_IMPLEMENTATION.md`](../PHASE1_IMPLEMENTATION.md). Layer 4 and the UI are later slices.

Layer 1 can run on every save. Layers 2–3 run before generation and before publish. Layer 4 runs in the build harness. Layer 5 is recorded, never inferred.

### Layer 1 — structural

```powershell
python -m pip install jsonschema
python -c "import json, jsonschema; d=json.load(open(r'docs/examples/pilot-blueprint.json', encoding='utf-8')); s=json.load(open(r'docs/schemas/game-blueprint.schema.json', encoding='utf-8')); jsonschema.Draft202012Validator(s).validate(d); print('valid')"
```

A future `tools/validate.py` will wrap layers 1–3 in one command. Until then, the one-liner above checks layer 1; `server/blueprint.py` exposes layers 2–3 and the API documented in [`../PHASE1_IMPLEMENTATION.md`](../PHASE1_IMPLEMENTATION.md).

---

## 3. Extension and versioning rules

- The `$id` is immutable for a schema major version. Breaking changes ship as `/2` with a migration.
- Additive, optional fields may be added to `/1` only if old documents remain valid.
- Experimental fields must use the `x-` prefix (`x-studio-note`, `x-vendor`). They are preserved but never interpreted by DEX.
- Blueprint revisions are append-only. A change creates `revision + 1` with `parent_revision` pointing at the previous revision. Approved revisions are never edited in place.
- Published template versions are immutable. A new version starts as `draft`.
- Every generated file records the schema ID and the generator version that produced it.

### ID conventions

| Entity | Prefix | Pattern |
|---|---|---|
| Pillar | `P-` | `P-01` |
| Loop | `L-` | `L-01` |
| Feature | `F-` | `F-001` |
| Content row | — | free text area + type |
| Level | `LVL-` | `LVL-courtyard` |
| UI screen | `UI-` | `UI-01` |
| Art target | `ART-` | `ART-001` |
| Reference | `REF-` | `REF-001` |
| Asset | `AST-` | `AST-env-crate-a` |
| Asset gap | `GAP-` | `GAP-001` |
| Licence | `LIC-` | `LIC-cc0` |
| Milestone | `M-` | `M-01` |
| Risk | `R-` | `R-001` |
| Decision | `DEC-` | `DEC-001` |
| Test | `T-` | `T-001` |
| Audit | `AUD-` | `AUD-2026-11-21-01` |
| Audit check | `AUD-` | `AUD-001` |
| Accepted gap | `AGAP-` | `AGAP-001` |
| Template | `TPL-` | `TPL-unity-tps-rpg` |
| Release | `REL-` | `REL-0.1.0` |
| Report | `RPT-` | `RPT-0.1.0` |

---

## 4. Blueprint semantic rules (layer 2–3)

These are enforced in addition to the JSON Schema.

| Rule | Check |
|---|---|
| BP-001 | `revision` is greater than `parent_revision`; parent revision exists; approved revisions are immutable |
| BP-002 | Every referenced ID resolves: `milestone_id`, `feature_ids`, `acceptance_test_ids`, `asset_ids`, `reference_ids`, `level_ids`, `licence_id`, `generated` IDs, `release.report_id`, `report.release_id` |
| BP-003 | IDs are unique within each collection |
| BP-004 | Every feature's `milestone_id` resolves and that milestone lists the feature; each feature has one primary milestone. Release milestones may also list already-delivered features |
| BP-005 | Milestone `order` values are unique and contiguous from 1 |
| BP-006 | Every asset used by an approved milestone has `status: approved`, a licence, `placeholder: false`, and engine import settings |
| BP-007 | No owned text contains `TBD`, `TODO`, `FIXME`, or `???`. Deferred work must be an explicit gap or decision |
| BP-008 | `hard_cap >= soft_cap`; if `paid_jobs_enabled` is true every category has a hard cap greater than zero; paid provider routes require caps |
| BP-009 | Every role needed by the project has an approved provider route; NVIDIA free preview is the default |
| BP-010 | Every `must` feature has an approved art target or approved style reference |
| BP-011 | Every level has a non-empty brief, feature list, asset list, and target render path |
| BP-012 | A published release has a report, checksums for every artifact, passing build and release-gate tests, and zero placeholders |
| BP-013 | `source_only` generated assets are never referenced by a release, casting board, or approved asset |
| BP-014 | A published template has a completeness audit (green, or amber with active accepted gaps), one verified milestone, and a valid manifest |
| BP-015 | Each top-level section has a named owner in `ownership`; defaults to the project owner only with explicit acceptance |
| BP-016 | Engine, adapter, server, and toolchain values are exact pins; `latest`, `current`, `stable`, and `*` are rejected |
| BP-017 | `assembly` matches the blueprint engine; every ready capability names a selected module; dependencies and blockers are complete |

`source_only` and unapproved generated assets are the default because of the final-geometry rule (§2.1–2.3 of the plan).

---

## 5. Completeness audit — canonical checks

Every audit must contain exactly these 16 check IDs, with unique IDs. `severity` is `blocking` unless noted. A check may be `not_applicable` only with a recorded reason.

| Check | Category | Requirement | Evidence required |
|---|---|---|---|
| `AUD-001` | `features` | Every feature has a design note, owner, milestone, and acceptance test | Feature records + test IDs |
| `AUD-002` | `assets` | Every feature has cast assets or a generate/model/defer plan | Asset IDs or gap IDs |
| `AUD-003` | `licences` | Every asset has a licence and engine import plan | Licence IDs + import settings |
| `AUD-004` | `references` | Every visual pillar has approved references | Approved `REF-` / `ART-` records |
| `AUD-005` | `levels` | Every level has a scene brief and asset list | Level records |
| `AUD-006` | `server` | Every server feature has schema, reducer/endpoint, client, and security plan. N/A when `server_stack: none` | Server design note |
| `AUD-007` | `milestones` | Every milestone has a target render and definition of done | Milestone records |
| `AUD-008` | `providers` | Every required provider/model role is configured and approved | Provider routing |
| `AUD-009` | `budgets` | Project and category caps are set; paid jobs cannot run uncapped | Budget block |
| `AUD-010` | `toolchain` | Engine, adapter, server, and toolchain versions are pinned | `engine` block |
| `AUD-011` | `custom_tools` | Every user tool request is captured with an availability/licence answer | `custom.tools` + decisions |
| `AUD-012` | `tbd` | No unowned `TBD` remains | Full-text scan |
| `AUD-013` | `release_gate` | Release-gate rules are configured for the project | Release-gate config |
| `AUD-014` | `reports` | Project HQ / milestone / final report outputs are configured | Report config |
| `AUD-015` | `design` | Every implemented/verified feature has `design_brief_id`, `design_brief_revision`, and `design_skills` | Saved brief / revision design note |
| `AUD-016` | `assembly` | Every required gameplay capability has a module for the project engine. N/A when no assembly plan is recorded | `assembly` capability/module records |

### Status rules

- **green** — all checks `pass` or `not_applicable`; no accepted gaps.
- **amber** — every failing check is `accepted_gap` with a named acceptor, rationale, and future review date; no unaccepted failures.
- **red** — any check is `fail`, or an accepted gap is expired/revoked.

`summary` counts must equal the actual check list. `gate.can_generate` is true only for green or amber. `gate.can_publish_template` additionally requires no expired gap and at least one verified milestone (checked against the blueprint).

Accepted gaps are named, dated, and reviewable. They are never silent. A template or release may not be published with an expired gap.

**Implementation:** named acceptance, multi-round amber review, and approval are implemented in [`../ACCEPT_GAPS.md`](../ACCEPT_GAPS.md) and `server/blueprint.py`.

---

## 6. Template manifest — required kit

The manifest must list every path below with `required: true` (engine-specific alternatives shown with `|`). Extensions may vary (`.ps1`, `.py`, `.sh`) as long as the command name is stable.

### Always required

```text
AGENTS.md | CLAUDE.md
opencode.jsonc | .mcp.json
blueprint.json
template.json
CHANGELOG.md
LICENSE
.env.example
LICENSES.md
COSTS.md
docs/TASK.md
docs/KICKOFF.md
docs/PLAN.md
docs/TODO.md
docs/DEVLOG.md
docs/STATS.json
docs/DECISIONS.md
docs/DESIGN.md
docs/STYLE_BIBLE.md
docs/risks.md
docs/references/manifest.json
docs/concepts/
generated/
docs/assets/manifest.json
docs/assets/pipeline.md
docs/assets/LICENSES.md
docs/milestones/
reports/milestones/
reports/final/
releases/
tools/doctor
tools/build
tools/test
tools/capture
tools/report
tools/release-gate
scripts/installer
scripts/asset-normalize
scripts/engine-import
```

### Engine-specific

```text
src/        # Godot / generic
Assets/     # Unity / Unreal
crates/     # Bevy
server/     # required when engine.server_stack != none
```

### Manifest rules

- `version` is semver; published versions are immutable.
- `engine.version` is an exact patch version; `latest` is rejected.
- Every required file has a `description` and either a `sha256` or is covered by the kit checksum.
- `kit.sha256` and `checksums.path` must agree with the packaged kit and `SHA256SUMS`.
- `release_gate.must_be_green` is always `true`.
- `provenance` points at the project, blueprint revision, generator version, and generation time.
- `previews` must contain at least one image and one video before `status: published`.
- `known_limitations` is required content for a published template; an empty list is valid only with an explicit `x-no-known-limitations: true` marker.

### Template validation rules (implemented)

| Rule | Check |
|---|---|
| TPL-001 | Every required artefact group from §6 is present in `artefacts` |
| TPL-002 | `approved` needs an image preview; `published` also needs a video preview |
| TPL-003 | `published` requires `published_at` |

**Implementation:** promotion, kit generation, immutable published manifests, and the lifecycle are implemented in [`../TEMPLATES.md`](../TEMPLATES.md) and `server/templates.py`.

### Template lifecycle

```text
draft -> candidate -> approved -> published -> deprecated
```

Promotion to `candidate` requires a green/amber audit. Promotion to `approved` requires at least one successful milestone report and a working harness. Promotion to `published` requires immutable artifacts, checksums, previews, and a changelog.

---

## 7. Open items before implementation

These are intentionally not solved by the schemas and must be decided when Phase 1 starts:

1. ~~Validator implementation language and location~~ — implemented in `server/blueprint.py` (Python).
2. Where revision history lives: filesystem (`blueprint.json` + `revisions/`) vs SQLite.
3. Exact `release-gate` scanner ruleset (primitive/cube/capsule/plane detection, texture presence).
4. Whether `stats.json` is generated or authored, and its schema.
5. Report HTML/PDF template and whether PDF rendering ships in v1.
6. Migration runner for schema `/1` → future versions.
7. Signature/notarisation requirements for Windows builds.
8. Audit check ownership per persona (AI proposes, human accepts gaps).

---

## 8. Acceptance criteria for this schema round

- All three schemas parse as Draft 2020-12.
- The pilot blueprint, audit, amber audit, and template manifest validate against their schemas.
- Every §5 entity has a home: identity, engine, game, art, assets, production, custom, generated assets, templates, releases, reports.
- Every §13 checklist row maps to exactly one canonical `AUD-` check.
- Every §14 artefact is listed in the manifest requirements.
- No schema contains application logic; no document requires a running server to validate structurally.
- Wireframes in [`../UI_WIREFRAMES.md`](../UI_WIREFRAMES.md) use only persisted fields defined here; computed UI values are labelled as such.