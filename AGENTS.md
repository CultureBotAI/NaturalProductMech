# CLAUDE.md

Operational guidance for editing agents; keep this the only instruction file.
Codex and Antigravity read it directly, Claude Code through the `CLAUDE.md` symlink.

## Repository purpose

NaturalProductMech is a LinkML knowledge base of **individual natural product
structures**: one generated YAML record per Standard InChIKey at
`data/natural_products/<np_pathway>/<slug>.yaml`, harmonized from
ChEBI (3-star entries bearing an allow-listed specialized-metabolite role),
MIBiG (active entries: structures, producers, gene clusters, graded by each
locus's experimental evidence) and LOTUS (cited occurrences, microbial taxa
first), with structures for uncovered concepts fetched from PubChem and the
filing classification computed by NPClassifier. The committed inventories in
`data/raw/` are the reproducible inputs.

Read these before changing domain behavior:

- [PLAN.md](PLAN.md) — scope, schema design, the AntibioticMech join, milestones.
- [README.md](README.md) — public model and generated statistics.
- [docs/HARMONIZATION.md](docs/HARMONIZATION.md) — identity, merging, scope,
  the producer/occurrence rule, the filing pathway.
- [docs/CURATION.md](docs/CURATION.md) — decision semantics and evidence rules.
- [NEXT_TASKS.md](NEXT_TASKS.md) — owed work, by issue.
- [research/2026-09-07-natural-product-data-sources.md](research/2026-09-07-natural-product-data-sources.md)
  — the verified source landscape.

## Authoritative commands

```bash
just                   # list every recipe with its purpose
just qc                # every local and CI quality gate
just test              # unit and corpus-integrity tests
just validate-all      # closed-schema validation of every record
just verify-reproduction # prove every record is what the seeder builds from data/raw/
just verify-corpus     # PATHS.tsv agrees with the filesystem, and the pathway pin holds
just provenance-check  # every committed inventory matches MANIFEST.yaml
just validate-products # id<->label gate through OAK; its own workflow, needs a cached ontology
just render            # regenerate the committed site under pages/
just render-check      # fail if pages/ is out of step with the corpus
just seed                       # dry run: what would be written, per pathway
just seed-canary <IDENTIFIER>   # one record — the `identifier` column of PATHS.tsv — then read it
just seed-apply [--prune]       # --prune only when stale records should be removed
```

`validate-products` is the one gate outside `just qc` that is meant to be.
[docs/agents/tooling.md](docs/agents/tooling.md) has its details, one-line notes
on the other recipes (`report`, `docs-stats`, `report-label-drift`,
`source-queue`, `worklist`, `review-queue`, `new-history`, `chemical-map`,
`embed`) and what separates the structure map from the text map: read it before
interpreting or presenting either map. Read
[docs/agents/upstream-refresh.md](docs/agents/upstream-refresh.md) before any
`extract-*` recipe, `data/raw/` inventory refresh or sibling-pin advance.

## Generated-file boundaries

**Never hand-edit a record.** `data/natural_products/` is generated from the
committed inventories plus curation decisions. Put source harmonization changes
in the extractor or seeder, and source corrections in the implemented curation
tables described in `docs/CURATION.md`. The reserved `curation/decisions.tsv`
format is not yet consumed by the seeder. `just verify-reproduction` rejects drift.

**Never write a record except through `write_validated_natural_product`.** It
runs closed-schema validation before writing. Every mutation must also append a
`CurationEvent` via `naturalproductmech.curate.curation_event.record_curation_event`.

**Read the complete mechanism.** Records may reference exact-owner components
through `causal_graph_refs`. Use `read_natural_product` for mechanism analysis;
use raw YAML for mutations and `write_validated_graph_bundle` for component
changes. Each changed artifact needs its own event. Both owners and components
retain the 64-KiB review limit. See `docs/CURATION.md` for storage, migration,
reader/writer distinctions and interruption recovery. Full validation, corpus
integrity and reproduction audits reject orphaned components.

**Re-emitting an unchanged record must be byte-identical**, timestamp
included. The YAML emission contract in `tests/test_write_validated.py`
enforces it, and the seeder keeps the `curation_history` of a record whose
seeder-owned content is unchanged (#69): `just seed-apply` on an unchanged
corpus changes zero files.

**Edit site templates, not `pages/`.** Change
`src/naturalproductmech/templates/`, run `just render`, commit the regenerated
pages. `just render-check` is in the gate, so a hand-edited page fails CI.

**Do not edit `src/naturalproductmech/schema/mech_shared.yaml` or
`history.yaml` here.** They are vendored byte-identically across the Mech
repositories from claw (CultureBotAI/culturebotai-claw) and sha-pinned by the
schema tests; `just qc` (`just vendored-sync` alone) verifies every governed
file against the pinned claw revision. Read [docs/agents/tooling.md](docs/agents/tooling.md)
before re-pinning claw, re-vendoring an artifact, or debugging a
`vendored-sync` or `tests/test_vendored_artifacts.py` failure.

## Safe corpus workflow

**Canary before a bulk write, and before any paid or networked batch.** The
NPClassifier and PubChem BioAssay batches are the networked steps, one call per
structure: dry-run, then one real unit, then read the written row before the
batch. Same for seeding: `just seed`, `just seed-canary <IDENTIFIER>`, read
the file, then `just seed-apply`.

**The corpus has a size budget.** `conf/sources.yaml` declares
`producer_scope` (the taxon filter) and a record budget; `just seed` refuses to
exceed the budget. Widening scope is a recorded decision in a PR, not a side
effect of a refresh.

**Never rename a record file directly.** Change the identifier-to-slug row in
`data/natural_products/PATHS.tsv` and re-seed.

**Do not prune on a partial run.** `--prune` with `--only` or `--limit` is refused.

**The environment is pinned.** `uv.lock` is committed and both `just install`
and CI sync `--locked`. After changing a dependency, run `uv lock` and commit
the lockfile in the same PR. Read [docs/agents/tooling.md](docs/agents/tooling.md)
before changing dependencies or relying on the `chemistry` extra (RDKit).

**Treat extractor drift as evidence to inspect.** `data/raw/MANIFEST.yaml`
records the sha256 of every upstream file and every emitted inventory.
`just provenance-check` after any change to `data/raw/`.

## Skills

Repository workflows live in `.claude/skills/`, exposed at `.agents/skills/` for
Codex and Antigravity. None of the skills sends messages or mutates GitHub
without explicit authorization; `curate-yaml-record` edits a record only when
explicitly asked, and the review skills never do. Before running record or
category reviews, read [docs/record-reviews.md](docs/record-reviews.md).

- `add-natural-product` requires proof of one new structure, an asserted biological origin and a reproducible input.
- `review-open-issues` ranks the full queue. P0 covers errors that pass every gate, especially false
  production claims and computed classes presented as assertions.
- `source-queue` checks redistribution terms and the producer or occurrence scope of each candidate.
- `curate-yaml-record` checks identity, stereochemistry, producer, BGC and activity evidence before validated edits.
- `review-yaml-record` checks identity, sources, evidence placement and completeness, then reports
  needed corrections without editing the record.
- `review-yaml-category` checks membership, lump or split decisions and systemic follow-up.
- `naturalproductmech-evolve-workflow` maintains the recurring workflow profile and its optional schema extension.

Before grounding proteins, enzymes or complexes in `biosynthetic_pathway`, `molecular_targets`
or `causal_graphs`, read [add-proteins-to-graphs](.claude/skills/add-proteins-to-graphs/SKILL.md).
Use an exact `UniProtKB:<accession>` example only when the evidence supports that specific protein.
Follow [add-uniprot-protein-examples](.claude/skills/add-uniprot-protein-examples/SKILL.md) to verify
active accessions and groundings for `GENE`, `PROTEIN`, `ENZYME` and `PROTEIN_COMPLEX` in both
inline `causal_graphs` and components referenced through `causal_graph_refs`.

## Adopting a data source

Candidates live in `curation/source_queue.tsv`, ranked by the corpus gap they
close. The checker enforces: a source cannot be ADOPTED while its redistribution
terms are UNVERIFIED; a source with RESTRICTED, SHARE_ALIKE or NONCOMMERCIAL
terms cannot be seeded; a `compound → taxon` source must declare whether it
fills `producer_organisms` or `occurrences`. Adoption is a pull request that
adds the extractor path, the committed inventory, its manifest entry and its
`ATTRIBUTION.md` paragraph. The `source-queue` skill triages.

## Semantic invariants

- **A record is a structure.** No InChIKey, no record.
- **A record is admitted by an origin assertion**, never by a computed
  natural-product-likeness or structural resemblance.
- **A compound class, extract, fraction or preparation is never a record.**
- **Occurrence is not production.** `producer_organisms` requires
  biosynthesis-grade evidence; `occurrences` requires a citation; the seeder
  never promotes one to the other. Within `producer_organisms`,
  `BGC_CORRELATED` is not `BGC_CHARACTERIZED`: correlation between expression
  and production is a weaker claim than a knockout, and it stays marked as one.
- **The filing pathway is pinned, not recomputed.** `np_pathway` comes from a
  committed, version-pinned NPClassifier inventory and is locked per record in
  `PATHS.tsv`. A newer model that disagrees produces a `pathway-drift` worklist
  entry for a curator, never a silent directory move. The pin is enforced by
  `just verify-corpus` and the comparison by `just worklist --queue
  pathway-drift` (#43).
- **Computed is not asserted.** NPClassifier, ClassyFire and NP-likeness carry
  tool and version and never pose as a source assertion.
- **`np_pathway` is a filing decision, and it is computed.** It is
  NPClassifier's pathway, so it says which model version produced it. The
  asserted classifications live beside it in `bgc_class` (the gene cluster's,
  from MIBiG), `compound_classes` (the molecule's, where a source asserts one)
  and `ecological_roles`. Never drop a value because the filing class was
  assigned, and never present the filing class as an assertion.
- **Merge on InChIKey, with two exceptions** (ChEBI-internal collisions stay
  separate; two minted concepts sharing a structure are flagged, not merged).
  `stereo_complete` is recorded because this chemistry is where the InChIKey's
  limits bite.
- **Antimicrobial mechanism lives in AntibioticMech.** The join is a
  seeder-computed `related_records` link from a pinned inventory, never a copy.
- **Mechanism, producer, occurrence, BGC and activity claims require evidence;
  classification does not.**
- **A database assertion cites the database and says so.**
- **A value without units and method is not a measurement.**
- **`parent_compounds` means strictly broader**; `congener_of` means sibling;
  an xref means the same structure.

## Git workflow

Branch before the first edit. Open a PR for every change, including docs-only
changes. Review the diff as a separate adversarial pass and file findings as
issues. Do not merge without explicit approval. Delete branches after merge.
