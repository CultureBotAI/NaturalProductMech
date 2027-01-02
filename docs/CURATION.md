# Curation

## The decision file

`curation/decisions.tsv` is the curator's half of seeding. One row per source
concept, keyed by that concept's **minted identifier** — the stable
`naturalproductmech:<source>-<hash>` CURIE that appears in every record's
`source_concepts` block.

| Column | Meaning |
|---|---|
| `minted_identifier` | The key. Copy it from the record's `source_concepts` block, or from `just worklist`. |
| `source` / `source_id` / `source_label` | Context for a human reading the file. |
| `decision` | `GROUND` (use `identifier`), `EXCLUDE` (drop the concept), or `KEEP_MINTED`. |
| `identifier` | The CURIE to ground to. Required for `GROUND`. |
| `curator` / `date` / `rationale` | Who decided, when, and why. |

This is a reserved decision format, not an implemented seeder input. The current
seeder does **not** read `decisions.tsv`; adding a row does not change a record.
Use an implemented, tested harmonization path below, or add the appropriate
consumer before recording a new decision here.

## MIBiG structure corrections

`curation/mibig_structure_corrections.tsv` supports three narrow actions:
`REPLACE_WITH_CHEBI`, which replaces one uniquely owned MIBiG compound structure
with one unambiguous 3-star ChEBI default structure;
`SPLIT_SHARED_WITH_CHEBI`, which splits one false shared-structure MIBiG row
onto an unambiguous, unoccupied 3-star ChEBI default structure while leaving at
least one remaining MIBiG owner on the shared key; and
`REPLACE_SHARED_WITH_CHEBI`, which atomically replaces every MIBiG row sharing an
upstream structure key with the same unambiguous, unoccupied 3-star ChEBI default
structure when all rows in that shared group denote the identical compound (rejecting
partial group coverage, mixed actions on the same source key, or disagreeing target
chemistry). None of these actions modifies raw inventories, merges distinct existing
owners, or declares the old and new structures equal.

The `source_id` is `BGC accession:compound_index`. The two
`expected_*_row_sha256` values pin the **complete parsed source and target rows**,
including version, locus, names, xrefs, chemistry and empty fields. Compute these
with `naturalproductmech.curate.structure_corrections.row_digest`, not a hash of
the TSV line. Missing/duplicate rows, changed row content, ambiguous ChEBI keys,
or an already occupied destination key stop seeding. Every correction requires
a stable reference, curator, ISO date and rationale. `standard_inchi` and
`stereo_complete` are curator-supplied chemistry derived from the target SMILES
using the project's pinned RDKit and must be verified before adoption.

All original MIBiG xrefs are withheld and recorded in the correction note;
re-adopting any of them needs separate identity evidence. Occurrences, assays,
classification and sibling links join only on the corrected key. No old-key
claims are transferred. The correction appears separately as `CURATOR_INFERENCE`
on producer and BGC evidence and in a resolved source-conflict discussion.
That discussion is table-owned: old YAML answers never overwrite its current
citation or adjudication. A concurrent locus-evidence withdrawal is independently
validated against the untouched raw source, not against the replacement key.
The chemical structure names ChEBI as its source; the MIBiG source concept stays.
NPClassifier's extractor also consumes these corrections, so run its dry run
and one-call canary on the corrected structure before seeding.

Seeding refuses to overwrite an existing file with a different structure.
Correcting a curated owner requires an explicit, separately audited migration
through `write_validated_natural_product` (or the component bundle workflow):
re-audit each old claim, retain applicable graphs and history, append an event,
and update `PATHS.tsv` for the new identifier/path. Never relax the ordinary
same-key carry-forward rule. Canary, reproduction and full corpus gates still
apply. Corrections that would merge owners or relocate components need a
dedicated migration and are outside this narrow path.

## MIBiG locus-evidence overrides

`curation/mibig_locus_evidence_overrides.tsv` is for a narrower correction:
MIBiG sometimes cites a paper at entry level without migrating its experiment
into `loci[].evidence[].method`. A row in this table supplies those MIBiG
method names before the seeder grades both claims: enzymatic or heterologous
evidence upgrades only the locus link written to `biosynthetic_gene_clusters`,
while native knock-out or correlation evidence can also upgrade the
`producer_organisms` grade.

| Column | Meaning |
|---|---|
| `minted_identifier` | The exact MIBiG compound row key from `source_concepts`. Use this rather than `source_id`, because a BGC can list several compounds. |
| `source` / `source_id` / `source_label` | Context for a human reading the file. |
| `locus_evidence_methods` | Pipe-separated MIBiG method names from `conf/producer_evidence.tsv`. |
| `curator` / `date` / `rationale` | Who decided, when, and why. |

The explicit `action` is `REPLACE` for these method corrections. Legacy callers
without an `action` key retain that behavior; an explicitly blank or unknown
action is rejected.

Use `WITHDRAW` only when source evidence is inapplicable to the named
taxon/locus, not merely because a method is missing. Replacement methods must
be empty. The row must carry a stable DOI, PMID or HTTPS `reference`, a
`rationale`, `curator`, `date`, `source: MIBIG` and `source_id`. It also pins
`expected_entry_version`, `expected_taxon_id`, `expected_genome_accession`,
`expected_locus_from`, `expected_locus_to`, `expected_standard_inchi_key` and
`expected_locus_evidence_methods` to the exact raw values. Missing/duplicate
targets or any source-context drift fail for inspection, including method
order changes. An upstream refresh must not silently inherit a stale exclusion.
Each pinned locus bound must be present, but may be explicitly empty when the
raw source leaves it unstated. Missing pins, whitespace and nonnumeric nonempty
bounds are rejected; empty pins still participate in exact source-drift checks.

Withdrawal is applied before lead-record selection. An empty applicable method
set grades the producer as `SOURCE_ASSERTION` and the cluster link as
`CLUSTER_UNSTATED`, not `CLUSTER_PREDICTED`. The original inventory remains
untouched; the original method names, qualification and curator attribution
travel in separate claim-level `CURATOR_INFERENCE` evidence for both producer
and cluster. The database's original citation stays `DATABASE_ASSERTION`.
This corrects BGC0000892 version 4: its experiments concern DSM50341, not the
BSR3 genome it lists. It does not relabel either strain or prove a native
protein mapping.

## MIBiG producer strain context

`curation/mibig_producer_strains.tsv` adds an inspected source's strain to one
producer claim, keyed by `BGC accession:compound_index`. It pins the complete
untouched source row with `expected_source_row_sha256`, computed with
`naturalproductmech.curate.structure_corrections.row_digest`. Each row requires
`strain`, a stable DOI/PMID/HTTPS `reference`, `curator`, ISO `date` and `rationale`.
Missing or duplicate source rows, unknown fields, invalid attribution and any
source drift stop seeding. A simultaneous structure replacement needs separate
adjudication and is rejected for a qualified producer unless `rationale`
explicitly names the replacement target `structure_source_id` (`CHEBI:...`).

The original database assertion, taxon identifier and evidence grade remain.
The qualification sets only `producer_organisms[].strain` and appends separate
claim-level `CURATOR_INFERENCE` evidence with citation, rationale, source pin and
curator attribution. It does not change a BGC's host, infer a strain taxon ID,
upgrade a grade or imply a species-wide experiment. Regenerate through the
normal canary and guarded seeder, then verify reproduction and full QC.

## MIBiG producer isolate context

`curation/mibig_producer_isolates.tsv` preserves a deposited `isolate` qualifier
without interpreting it as a cultured strain. Its fields and full-source-row
pinning match `mibig_producer_strains.tsv`, except `isolate` replaces `strain`.
The shared loader rejects missing/duplicate rows, unknown fields, invalid
attribution and source drift. A qualification must reach an emitted producer;
a simultaneous structure replacement requires separate adjudication.

The seeder appends `Deposited isolate: <value>.` to producer notes and separate
claim-level `CURATOR_INFERENCE` evidence containing the exact source citation,
row digest and curator rationale. It never populates `strain`, changes a taxon
or upgrades an evidence grade. The initial DEEP decisions cite DQ889941.1 and
DQ889942.1; they do not resolve either bryostatin congener or establish that
either deposited gene region independently produces the final compound.
Canary, guarded re-emission, reproduction and full QC are required.

## MIBiG claim-specific reference corrections

`curation/mibig_claim_references.tsv` corrects citation routing for one exact
MIBiG compound row. It requires `source_id` (`BGC:compound_index`), the complete
untouched row's `expected_source_row_sha256`, separate `producer_reference` and
`locus_reference`, an inspected `source_reference` supporting the selection,
`curator`, ISO `date` and `rationale`. Each reference must be a stable DOI, PMID
or HTTPS URL. Missing/duplicate rows, unknown fields, malformed attribution,
source drift, a withheld producer or an unemitted owner stop seeding. A
concurrent structure replacement requires separate adjudication and is rejected
unless `rationale` explicitly names the replacement target `structure_source_id`
(`CHEBI:...`).

Only the selected citation changes on the two claims. It remains
`DATABASE_ASSERTION`; a separate `CURATOR_INFERENCE` explains the routing and
preserves the original citation, source level and complete row pin. Raw
inventories and other corrections remain unchanged. This does not change a
taxon, locus coordinate, chemistry or evidence grade. The initial BGC0002527
decision routes its entry reference to its producer/locus instead of recycling
its compound-bioactivity reference. It does not claim independent full-text
verification or fix the extractor's generic selection for unreviewed rows.
Run a canary, reproduction and full QC after a reviewed decision.

## MIBiG chemical xref exclusions

`curation/mibig_xref_exclusions.tsv` withholds a reviewed nonexact PubChem or NPAtlas xref
from one MIBiG compound row. Each decision has `source_id` (`BGC:compound_index`),
`expected_source_row_sha256` (the complete untouched row's `row_digest`), literal
`xref` (`pubchem:<positive CID>` or `npatlas:NPA<six digits>`), stable `reference`,
`curator`, ISO `date` and `rationale`.
Missing or duplicate targets/decisions, malformed fields and source drift stop
seeding. The xref must actually occur in the pinned row. A concurrent structure
replacement is rejected for separate adjudication. If another row contributing
to the same owner reintroduces the excluded xref, seeding fails until all relevant
assertions have been reviewed. A decision must reach an emitted owner.

Raw inventories, owner identities, other xrefs and assay joins are unchanged.
The upstream assertion, source digest and curator's reason remain in a table-owned
`source-xref-exclusion-...` discussion, whose adjudication cannot be overwritten
by an old YAML answer. This narrow action does not establish a replacement xref,
merge owners or validate any assays. Canary, reproduction and full QC are required.

Historical NPAtlas structures can differ from the current unversioned entry.
An exact historical match is retained in the rationale but does not justify an
unqualified current xref. Withholding equivalence does not decide which source's
stereochemical assignment is experimentally correct.

## PubChem BioAssay row exclusions

`curation/pubchem_bioassay_exclusions.tsv` withholds one reviewed historical
assay row, keyed by exact `standard_inchi_key`, `cid` and `aid`. Each decision
requires the complete parsed row's `expected_source_row_sha256` (computed by
`row_digest`), a stable DOI/PMID/HTTPS `reference`, `curator`, ISO `date` and
`rationale`. Missing or ambiguous source rows, duplicate decisions, source
drift, invalid attribution and decisions without an emitted owner stop seeding.

The raw inventory remains unchanged. A table-owned
`source-bioassay-exclusion-<cid>-<aid>` discussion retains the source identity,
digest, citation and rationale; an old YAML answer cannot override it. Only the
reviewed row is withheld, before observation capping and activity summaries.
An xref exclusion alone does not remove historical assay rows. Conversely,
this table does not repair an xref, establish a replacement compound, or screen
other rows for identity or protocol validity. Source refreshes require renewed
adjudication if any pinned field changes. Canary, reproduction and full QC apply.

## Exact PubChem links and assay attribution

Use the complete Standard InChIKey in `data/raw/pubchem_compound_keys.tsv`.
A missing key, a stereochemical difference or any other mismatch withholds
the CID xref. A historical assay also needs an exact match between its
stored key and the CID property. Keep the raw row, including its original
outcome and attribution. Never move a result to a different record based on
the CID alone. Apply this filter before the observation cap and summaries.
Existing row-specific exclusions still carry their original discussions.

For a refresh, collect the decimal CIDs from MIBiG `database_ids` and the
historical BioAssay `cid` column. Deduplicate and sort numerically. POST
`cid=` followed by the comma-separated list, without a final newline, to
[PubChem PUG REST](https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/property/InChIKey/JSON).
Require one returned property object per requested CID. Record `CID` and
`InChIKey` in numeric order as tab-separated UTF-8 with LF endings and the
existing header. An absent InChIKey is a quoted empty field. Keep the request
and response hashes, retrieval date, file hash, row and byte counts together
in the manifest. Review differences before reseeding. A repeated CID in the
property file is an error. Several local records can cite one CID in source
data, but only an exact owner can use it, irrespective of filename order.

The importer rechecks the live property before requesting new summaries.
A historical row for another key does not complete that request. AID 1195
version 1 is an administrative dose listing. The [EPA protocol](https://pubchem.ncbi.nlm.nih.gov/rest/pug/assay/aid/1195/description/JSON)
marks all listed substances active. Its archived description is
`reviews/evidence/20261013-gentamicin/artifacts/46f9fb85cc77d324-assay1195.json.gz`.
Keep these rows as dose metadata in the raw TSV only. Stop for review if the
protocol, version, depositor or expected listing fields change. Other assays
of type `Other` remain eligible. These checks confer no scientific review status.

## LOTUS occurrence exclusions

`curation/lotus_occurrence_exclusions.tsv` withholds one reviewed LOTUS triple,
keyed by exact `standard_inchi_key`, `taxon_id` and literal `reference_doi`.
Each row requires the complete parsed source row's `expected_source_row_sha256`
from `row_digest`, plus a stable `reference`, `curator`, ISO `date` and
`rationale`. Missing/duplicate targets, unknown fields, invalid attribution,
source drift and decisions without an emitted owner stop seeding.

Exclusion occurs before occurrence deduplication, capping and taxonomic-facet
derivation. The original inventory is unchanged; a table-owned
`source-lotus-exclusion-<source-digest>` discussion preserves the triple and
adjudication. Old YAML answers cannot overwrite it. Other source assertions,
taxa, citations, producer grades and chemistry remain unchanged. Withholding
one unsupported citation is not proof of universal absence from that taxon.
The first decision removes a geldanamycin assay-comparator association from
Humicola fuscoatra; it does not remove the paper's actual fungal metabolites.
Canary, reproduction and full QC remain required.

## Curated literature-backed ChEBI compounds

`curation/curated_compounds.tsv` seeds an unambiguous 3-star ChEBI compound
(`data/raw/chebi_structures.tsv`) that is not already owned by an active MIBiG
compound row, when primary literature establishes microbial biosynthesis by a
named taxon. Each row requires `chebi_id`, the complete parsed ChEBI row's
`expected_chebi_row_sha256` (computed with `row_digest`), RDKit-derived
`standard_inchi`, `standard_inchi_key` and `stereo_complete`, the producing
`taxon_id` and `taxon_label`, optional `strain`, `producer_evidence_basis`
(`BGC_CHARACTERIZED`, `ISOTOPE_FEEDING` or `AXENIC_CULTURE`), optional
`mibig_accession`, a stable DOI/PMID `reference`, `evidence_type`
(`PRIMARY_EXPERIMENT` or `REVIEW`), optional verbatim `snippet`, `notes`,
`curator` and ISO `date`. Missing or ambiguous ChEBI rows, ChEBI digest drift,
already-occupied InChIKeys, duplicate `(standard_inchi_key, taxon_id, strain, reference)`
claims, or inconsistent chemistry across multiple producer rows for the same
compound stop seeding. `extract_npclassifier.py` also includes structures from
this table.

## What a re-seed keeps, and what it overwrites

The corpus is generated, so a re-seed rebuilds every record. What it does *not*
do is discard the work a curator did on one. The following are carried forward
from the file, matched on the record's Standard InChIKey so a reused slug
cannot inherit another compound's curation:

| carried | why |
|---|---|
| `ecological_roles`, `biosynthetic_pathway`, `causal_graphs`, `causal_graph_refs` | M6 curation; the seeder does not produce them at all |
| `molecular_targets` items with `source: CURATOR` | explicit curator ownership; appended after freshly rebuilt imported targets |
| `curation_history` | the trail, and re-stamped only when seeder-owned content changed |
| `curation_status` when it is not `SEEDED` | only a curator moves a record off `SEEDED`, so only a curator can move it back |
| curator-owned fields on a `discussion` | the seeder raises the question, you answer it |
| whole `discussions` with `discussion_id: curator-<local-id>` | explicitly curator-owned questions, including their answers and evidence |

Curator molecular targets retain their evidence, examples and order only for
the same nonempty Standard InChIKey. Imported or unmarked target items are not
carried forward. Do not relabel an imported row as `CURATOR` to freeze stale
source data; author a separately evidenced claim. This does not permit copying
antimicrobial mechanisms from a linked AntibioticMech record. When adding the
first curator target to a record without imported targets, place the section
before curator pathway/graph sections and `curation_history`, then verify
reproduction.

On a source-generated discussion the seeder owns `discussion_id`, `kind` and
`prompt` — it re-raises the question each run — and everything else is yours: `status`,
`resolution_note`, `resolved_date`, `posed_by`, `rationale`, `evidence`,
`proposed_experiments`, `notes`. Matching is on `discussion_id`. A discussion
the seeder stops raising is dropped along with its answer, which is right: the
condition that prompted it is gone. The table-owned `source-structure-correction`
discussion is rebuilt entirely from its curation table, not an old YAML answer.

New curator-authored discussions must use the reserved `curator-` prefix plus
a nonempty local ID. These threads are retained in full, in their existing
relative order after source-generated discussions, even when resolved or
archived. Their IDs must be unique. The seeder must not generate IDs in this
namespace. An unprefixed custom question is not implicitly adopted: migrate
it explicitly through the guarded curation path after checking its ownership.
All discussion carry-forward requires the same Standard InChIKey; none crosses
a structure change. Put a new `discussions` section before `curation_history`
and run `just verify-reproduction` after a guarded write.

**Everything else on a record is the seeder's**, and editing it by hand will be
reverted on the next `just seed-apply` — and, since #85, reported by
`just verify-reproduction` before then. A label, a producer claim or a
classification that is wrong is a bug in an extractor, the seeder, or
`curation/decisions.tsv`; fixing it in the record fixes one row and leaves the
cause in place.

## Evidence rules

- Evidence sits on the **narrowest object it supports**. Every
  `ProducerOrganism`, `Occurrence`, `BiosyntheticGeneCluster`, `PathwayStep`,
  `BioactivityObservation`, `MolecularTarget`, `ClinicalStatusAssertion` and
  `CausalEdge` requires its own. Record-level `evidence` never satisfies that.
- A **database assertion is cited as one**. A MIBiG producer is
  `source: MIBIG` with the accession and `evidence_type: DATABASE_ASSERTION`;
  it does not become the isolation paper because MIBiG cites one.
- A `snippet` is a short verbatim passage, never a paraphrase.
- **A value without units and method is not a measurement.** A
  single-concentration screening hit is a percentage inhibition, not an MIC.
- **An assay run on an extract is not an observation about a constituent.**
- Preserve disagreement. Two candidate producers, a revised structure, a
  stereochemical reassignment: narrow the claim or open a `Discussion`.

## What may back a `bioactivity_summary` value

`bioactivity_summary` is derived and carries no evidence of its own, so it must
never float. Exactly one rule, and it is the same one everywhere:

1. a `bioactivities` item — a measurement, with units and method;
2. a `molecular_targets` item whose target implies that activity class;
3. a `related_records` link to a sibling corpus that carries the mechanism —
   this is how an antibacterial value is backed without duplicating
   AntibioticMech's target and resistance content;
4. a cited source assertion, such as MIBiG's own bioactivity labels.

No value without one of the four, and the record says which.

Imported PubChem observations retain the source outcome even when numeric.
Only explicit `Active` observations can contribute a positive activity class or
summary; `Inactive` stays `INACTIVE`. Other outcomes use `NOT_DETERMINED` with
their exact source label in evidence notes, not `INTERMEDIATE` susceptibility.
Unmapped endpoints such as `CC50`, `Potency` and `AC50` use `OTHER` and retain
their original names in evidence notes rather than being guessed to mean IC50
or EC50. Values, units, source evidence and the observation cap are unchanged.
Competing specific classes in an assay title leave the class unset. A verified,
title-pinned AID1650 exception identifies its cytotoxicity counterscreen, not
antiviral efficacy.

## What a REVIEWED record means

A record moves from `SEEDED` to `REVIEWED` when a curator has checked all of:

1. **Identity** — the structure is the compound the label names, and the ChEBI
   grounding, or the reason for a minted identity, is right.
2. **Structure** — SMILES, InChI, InChIKey and formula agree, at the
   stereochemical resolution the source actually determined. `stereo_complete`
   is honest.
3. **Filing and classification** — `np_pathway` matches its committed
   classification, and every asserted class and role is retained.
4. **Origin** — every producer claim carries evidence that shows biosynthesis
   by that taxon, at the `evidence_basis` it declares; every occurrence is
   cited; every gene cluster is active and names this compound.

A curated `causal_graph` is the goal state, not the entry requirement.

## The two errors this corpus is most likely to make

**Occurrence written as production.** A taxon that a paper only isolated the
compound *from* does not belong in `producer_organisms`. Watch for the
host–symbiont trap: sponge, tunicate, lichen and endophyte metabolites whose
real producer is a microorganism. When it is unresolved, that is a
`Discussion`, not a producer claim.

**A cluster grade read as a producer grade.** `BGC_CHARACTERIZED` on a
producer means evidence addressed *this organism*; `CLUSTER_DEMONSTRATED` on a
gene cluster means evidence addressed *this locus*. A record can carry the
second without the first, and 485 producer claims once carried the first on the
strength of the second. When curating, check which question the cited
experiment answered.

**Computed presented as asserted.** `np_pathway` and `np_classification` are
NPClassifier's output and say so, with the model version. Upgrading a
`BGC_CORRELATED` producer to `BGC_CHARACTERIZED` is the same error one level
down.

Neither is visible to any gate. That is what review is for.

## Writing a record

### Complete mechanism reads

Graphs can be inline in `causal_graphs` or referenced by ordered local IDs in
`causal_graph_refs`. Each reference resolves to
`data/causal_graphs/<StandardInChIKey>/<graph_id>.yaml`, a closed-schema
`CausalGraphDocument` with `record_id`, `standard_inchi_key`, `graph`, and its
own `curation_history`. Both owner identifiers must match the record exactly.
References are graph IDs, never arbitrary paths. Inline graphs precede referenced
graphs; IDs must be unique across both. Nodes and edges remain graph-local.

Read the owner AND every referenced component when reviewing a mechanism. Use
`naturalproductmech.graph_components.read_natural_product(path)` for reports,
rendering, or analysis. It resolves all graphs and fails on missing/invalid
components. Its expanded dictionary retains refs and is **read-only**: writing
it would duplicate graph IDs. Mutators and the seeder must load raw owner YAML.
The structure-only embedding and PubChem identity extractor deliberately read
raw owners because they do not consume mechanisms. The vendored label checker
reads components through its explicit `graph_component_nodes` config target.

### Graph component writes

Use components when complete evidence would exceed the 64-KiB owner limit.
Every component has the same 64-KiB limit; do not weaken qualifiers or drop
biology to fit. Split at coherent, independently reviewable graph boundaries,
not arbitrary line counts. Do not claim an inter-graph edge with a local node ID.

For a migration, preserve every graph object and the owner's existing history,
add refs before `curation_history`, and append a migration event to the owner.
Each component gets an event naming the original record and source commit so
the preserved parent history can be followed. Compare the resolved graphs to
the original objects, including evidence and snippets, and compare rendered
output. A storage migration alone must not change biology.

For a new or changed component, append `record_curation_event` to that component.
Append an owner event whenever the owner changes (including a new ref). Submit
raw owner and changed components to
`write_validated_graph_bundle(owner, record_path, components)` from
`naturalproductmech.graph_components`. It preflights the bundle's schema,
ownership, topology, sizes and append-only events before writes; ordinary write
failures roll back. It does not provide a multi-file filesystem transaction:
after interruption or power loss, inspect the worktree and run the complete
audit before retrying. Do not delete or detach components implicitly.
Preflight also rejects reassignment of an existing component to another owner,
even with an appended event. Distinct records sharing an InChIKey must use
distinct component graph IDs; an ownership transfer needs an explicit migration.

`just validate-strict <owner-path>` checks the owner and all its components.
Full `just validate-all`, `just verify-corpus`, and `just verify-reproduction`
also reject orphaned components. Reproduction carries refs and audits components;
it does not regenerate curator evidence from source inventories. Reseeding an
unchanged record must preserve owner AND component bytes.

### Inline record writes

Never hand-edit a record and never serialize one directly. Load the YAML, apply
only the reviewed changes, then finish with both repository helpers:

```python
from pathlib import Path

import yaml

from naturalproductmech.curate.curation_event import record_curation_event
from naturalproductmech.validation.write_validated import write_validated_natural_product

path = Path("data/natural_products/<np_pathway>/<slug>.yaml")
doc = yaml.safe_load(path.read_text(encoding="utf-8"))
assert doc["identifier"] == "<expected CURIE>"

# Apply only the source-checked curator-owned changes here.

record_curation_event(
    doc,
    curator="<actual agent identifier>",
    action="RECORD_CURATED",
    changes="Describe the exact evidence-backed changes and unresolved gaps.",
    llm_assisted=True,
)
write_validated_natural_product(doc, path)
```

`write_validated_natural_product` (via `canonicalize_top_level_keys`)
automatically orders top-level record and component keys to match
`scripts/seed_from_sources.py` and `scripts/check_reproduction.py` — placing
source-generated `discussions` before carried curator sections
(`biosynthetic_pathway`, `causal_graphs`, `causal_graph_refs`), curator-only
`discussions` (`discussion_id: curator-<local-id>`) after `causal_graph_refs`,
and `curation_history` last.

For obligate two-component or multi-subunit enzymatic steps that lack a
ComplexPortal entry (for example, the *Streptomyces venezuelae* `DesVII`/`DesVIII`
macrolide glycosyltransferase system, `UniProtKB:Q9ZGH7` + `UniProtKB:Q9ZGH8`),
ground `PathwayStep.enzyme_id` and `enzyme_label` to the primary catalytic
subunit (`UniProtKB:Q9ZGH7` / `DesVII`), name the auxiliary subunit in
`PathwayStep.notes`, and represent both subunits and their assembly explicitly in
`causal_graphs` (`ENZYME` / `PROTEIN` nodes with `PART_OF` / `BINDS` edges into a
`PROTEIN_COMPLEX` node).

If no substantive field changed, do not write and do not append an event.

## Opening a Discussion

`Discussion` and `Dataset` come from the vendored `mech_shared.yaml`, and their
field names are not guessable from prose — it is `discussion_id`, not
`local_id`, and `prompt` is required beside it. `tests/conftest.py` carries
schema-valid fixtures for both; copy those shapes rather than inventing one.

```yaml
discussions:
- discussion_id: curator-producer-attribution
  kind: CURATION_TODO          # OPEN_QUESTION | KNOWLEDGE_GAP | CONTROVERSY | ...
  status: OPEN                 # OPEN | UNDER_DISCUSSION | RESOLVED | ARCHIVED
  prompt: >-
    Is the sponge the producer, or its bacterial symbiont? The isolation report
    describes a whole-animal extract and does not distinguish them.
  rationale: >-
    Recorded as an occurrence rather than a producer claim until an axenic
    culture, a characterized cluster, or a feeding study separates them.
```

A discussion is for a concrete unresolved question whose answer would change
the record. It is not a placeholder for every empty optional field.
