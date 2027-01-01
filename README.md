# NaturalProductMech

Knowledge base of **individual natural product structures** — one record per
chemical structure made by a living organism, carrying who makes it, from which
gene cluster, what it does, and the evidence for all three.

NaturalProductMech is the biosynthetic-origin counterpart of
[AntibioticMech](https://github.com/CultureBotAI/AntibioticMech) (antimicrobial
compounds and their mechanisms),
[TraitMech](https://github.com/CultureBotAI/TraitMech) (traits),
[CultureMech](https://github.com/CultureBotAI/CultureMech) (growth media),
[MediaIngredientMech](https://github.com/CultureBotAI/MediaIngredientMech)
(ingredients), [HabitatMech](https://github.com/CultureBotAI/HabitatMech)
(habitats), [CellStructureMech](https://github.com/CultureBotAI/CellStructureMech)
(cell structures), [ProteinTraitsMech](https://github.com/CultureBotAI/proteintraitsmech)
(proteins) and [CommunityMech](https://github.com/CultureBotAI/CommunityMech)
(communities), and follows the curation pattern established by
[dismech](https://github.com/monarch-initiative/dismech): one YAML per entity,
ontology-grounded, evidence-backed, schema-validated, curated incrementally.

## Status: seeded from nine sources, pathway curation underway

**2026-09-09.** The corpus reproduces offline from committed inventories:
MIBiG (structures, producers, gene clusters), ChEBI (grounding, origins),
LOTUS and CyanoMetDB (cited occurrences), NCBI Taxonomy (name resolution),
NPClassifier (the filing pathway), PubChem BioAssay and BindingDB (measured
activities and targets), and AntibioticMech (antimicrobial classification and
cross-corpus links). Every record remains `SEEDED` until a curator signs off
identity, structure, filing class, and producer claims; partial
`biosynthetic_pathway` and `causal_graphs` curation is now underway. Owed work
is in [NEXT_TASKS.md](NEXT_TASKS.md).

Curated mechanisms can use inline graphs or exact-owner components referenced
by `causal_graph_refs`. Use the resolving reader for the complete mechanism;
see [curation](docs/CURATION.md#complete-mechanism-reads) for the data contract.

<!-- BEGIN GENERATED CORPUS STATS -->

```
records: 3136
unique InChIKeys: 3136
structures with undefined stereocentres: 1128

by pathway (the filing decision, computed):
  ALKALOIDS                             512
  AMINO_ACIDS_AND_PEPTIDES              661
  CARBOHYDRATES                         104
  FATTY_ACIDS                            87
  POLYKETIDES                           869
  SHIKIMATES_AND_PHENYLPROPANOIDS        64
  TERPENOIDS                            213
  UNCLASSIFIED                          626

by curation status:
  REVIEWED                               20
  SEEDED                               3116

by grounding status:
  EXACT                                 384
  MINTED                               2743
  REVIEW_NEEDED                           9

field coverage (records carrying at least one item):
  biosynthesis_origin                  3136
  producer_taxon_groups                3097
  occurrence_taxon_groups              2351
  producer_organisms                   3097
  occurrences                          2351
  biosynthetic_gene_clusters           3123
  biosynthetic_pathway                  216
  bioactivities                         174
  bioactivity_summary                   314
  molecular_targets                      35
  causal_graphs                         317
  related_records                       217
  discussions                           362

producer claims: 3441 (840 causal, 162 correlational)
  AXENIC_CULTURE                         14
  BGC_CHARACTERIZED                     826
  BGC_CORRELATED                        162
  SOURCE_ASSERTION                     2439

cluster link claims: 3456 (1362 demonstrated)
  CLUSTER_CORRELATED                    110
  CLUSTER_DEMONSTRATED                 1362
  CLUSTER_PREDICTED                       2
  CLUSTER_UNSTATED                     1982

records with a producer taxon also reported in a cited occurrence (publication independence not assessed): 739
records whose only origin evidence is a gene cluster with no named host: 27

These grade two different questions and they come apart. A producer
claim says this TAXON makes the compound; a cluster link says this
LOCUS does. Heterologous expression settles the second and leaves the
first exactly where the isolation report left it.
```

<!-- END GENERATED CORPUS STATS -->

Development uses Python 3.13 via `.python-version`; CI selects the same minor
explicitly and runs the full quality gate once. The package compatibility
floor remains declared in `pyproject.toml`.

```bash
just install        # uv sync --locked --extra dev --extra chemistry
just qc             # every local and CI quality gate
just seed           # dry run: what would be written, per pathway
just report         # corpus, grounding and origin-evidence coverage
just source-queue   # the ranked data-source queue
```

Nothing above touches the network.

| Document | What it is |
|---|---|
| [PLAN.md](PLAN.md) | Scope, schema design, the AntibioticMech join, milestones M0–M6 |
| [CLAUDE.md](CLAUDE.md) | Operational guidance for editing agents: commands, boundaries, invariants |
| [NEXT_TASKS.md](NEXT_TASKS.md) | Owed work, by issue, in the order it is worth doing |
| [docs/HARMONIZATION.md](docs/HARMONIZATION.md), [docs/CURATION.md](docs/CURATION.md) | Identity, merging and scope; decision semantics and evidence rules |
| [research/2026-09-07-natural-product-data-sources.md](research/2026-09-07-natural-product-data-sources.md) | The verified source landscape, with focused follow-up reports beside it |
| [curation/source_queue.tsv](curation/source_queue.tsv) | 43 sources, ranked — 9 adopted — with licence status and the gap each closes |
| [.claude/skills/](.claude/skills) | Local curation, review and maintenance workflows. See the [skills guide](AGENTS.md#skills). |
| [src/naturalproductmech/schema/](src/naturalproductmech/schema) | The LinkML schema, closed-validated |
| [conf/](conf) | Scope and the record budget, the producer-evidence grading, the adopted and staged sources, the sibling pin |

## The gap it fills

AntibioticMech answers what a compound does to a microbe and how the microbe
resists it. It has nowhere to say who *makes* erythromycin, from which gene
cluster, by which pathway. TraitMech says an organism produces antibiotics;
ProteinTraitsMech says what a polyketide synthase domain is. None of them says
which structure a given *Streptomyces* strain makes, from which locus, with
what evidence.

| Section of a record | Question it answers |
|---|---|
| `producer_organisms` | Which taxon biosynthesizes it, and how do we know? |
| `occurrences` | Where has it been found, and in whose paper? |
| `biosynthetic_gene_clusters` | Which cluster, in which genome, at which coordinates? |
| `biosynthetic_pathway` | Which enzymes, in which order? |
| `bioactivities` / `molecular_targets` | What does it do, measured how? |
| `causal_graphs` | How is it made, and how does it act? Every edge cited. |

## The two distinctions the corpus is built on

**One record is one chemical structure**, keyed on a Standard InChIKey. A
compound class is not a record. Neither is an extract, a fraction, an essential
oil or a herbal preparation — activity measured on a mixture is not evidence
about any constituent of it.

**Occurrence is not production.** A compound isolated from a sponge may be made
by its bacterial symbiont; one "found in" a plant extract may come from a
fungal endophyte. So `producer_organisms` requires biosynthesis-grade evidence
— a gene cluster with experimental support, heterologous expression, isotope
feeding, or production by an axenic culture — while `occurrences` requires a
cited isolation or detection report. The seeder never promotes one to the
other. That distinction is why LOTUS's 674,454 structure–organism–reference
triples are occurrences, and why MIBiG's per-locus evidence vocabulary is what
grades a producer claim.

## Sources

The first release seeds from six sources whose licences were verified against
their own terms pages on 2026-09-07:

| Source | Licence | Contributes |
|---|---|---|
| [MIBiG 4.0](https://mibig.secondarymetabolites.org/) | CC BY 4.0 | producers with NCBI taxid, gene clusters, cluster class, references |
| [ChEBI](https://www.ebi.ac.uk/chebi/) | CC BY 4.0 | identity, structures, specialized-metabolite roles |
| [LOTUS](https://lotus.nprod.net/) via Wikidata | CC0 | referenced occurrences |
| [NPClassifier](https://github.com/mwang87/NP-Classifier) | CC0 | the filing classification, computed from structure |
| [PubChem](https://pubchem.ncbi.nlm.nih.gov/) | public domain | structures the others lack |
| [CyanoMetDB](https://www.eawag.ch/en/department/uchem/projects/cyanometdb/) | CC BY 4.0 | curated cyanobacterial metabolites |

Measured bioactivity and molecular targets come from a fifth and sixth source,
both verified the same day: **BindingDB's own-curated subset** (CC BY 3.0, and
separable from its ChEMBL-derived records by a provenance column) and
**PubChem BioAssay** (public domain, recorded per depositor).

Excellent resources that **cannot** be seeded into a CC BY 4.0 corpus, and why:
NPAtlas (CC BY-NC from release 2024_09), Norine (CC BY-NC-SA), NP-MRD
(CC BY-NC), CMNPD (CC BY-NC-SA), NPBS Atlas (CC BY-NC), IMPPAT and DrugBank
(non-commercial), KNApSAcK (redistribution prohibited), ChEMBL, DrugCentral and
the Guide to PHARMACOLOGY (share-alike), ClassyFire/ChemOnt (bespoke terms),
MetaCyc (subscription), KEGG (not a public database). NPASS, the Therapeutic
Target Database and StreptomeDB state no licence at all, which is not the same
as permission, and CO-ADD reserves all rights while calling itself open-access.
COCONUT advertises CC0 over a collection that demonstrably contains rows from
several of the restricted sources above.

The full reasoning, with licence text quoted from each primary page, is in the
[research report](research/2026-09-07-natural-product-data-sources.md).

## Contributing

See the [native merge queue guide](docs/MERGE_QUEUE.md) for PR checks,
queue validation, and recovery when a queued change fails.

## Licence

Project-authored data, records, annotations, mappings, data exports and narrative
documentation are licensed under [CC BY 4.0](LICENSE-DATA). Project-authored
code, scripts, tests, schemas and website templates are licensed under
[BSD-3-Clause](LICENSE-CODE). See [LICENSE](LICENSE) for scope and attribution.

Third-party material retains its own licenses and notices. Preserve upstream
attribution and source-specific terms when redistributing a record or subset.
Previously released material remains available under its original license.
