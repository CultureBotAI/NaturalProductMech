# Tooling reference for agents

Detail moved out of [AGENTS.md](../../AGENTS.md) (read by Claude Code as
`CLAUDE.md`), whose rules apply to everything here. Read this page for the
id<->label gate; for one-line notes on the reporting, source-queue,
curation-queue, `new-history`, `chemical-map` and `text-map` recipes; before
interpreting or presenting the structure and text maps; before re-pinning claw,
re-vendoring an artifact or debugging a `vendored-sync` or
`tests/test_vendored_artifacts.py` failure; and before changing a dependency or
relying on the `chemistry` extra. Bare `just` lists every recipe with its
purpose.

## More commands

```bash
just report            # corpus, grounding, producer and BGC coverage statistics
just source-queue      # the ranked data-source queue and what is unverified in it
just docs-stats        # refresh the generated README statistics block
just report-label-drift  # the validate-products check, written to reports/label_drift.tsv without failing

just worklist          # the curation backlog by queue, ranked
just review-queue      # the same, exhaustive, for `curate-yaml-record`
just new-history       # scaffold a curation-history record (needs a claw checkout)

just chemical-map      # recompute the structure map (needs the chemical-map extra)
just check-text-map    # compare saved inputs with the corpus, no model needed
just text-map          # refresh the verified coordinates in the locked runtime
```

## The id<->label gate

`validate-products` is the one gate outside `just qc` that is meant to be:
it resolves ids through a multi-gigabyte ontology cache and runs in
`.github/workflows/label-correspondence.yaml`. What it checks, what it skips
and why — NCBITaxon above all — is in `conf/id_label_targets.yaml`.

## Structure and text maps

The [chemical structure map](../../pages/chemical-map.html) uses chiral
Morgan fingerprints and Tanimoto distance. The
[protein sequence map](../../pages/sequence-map.html) is separate. The [corpus map](../../pages/map.html) compares the text of
record descriptions, including filing pathways. Its build and check use
`src/naturalproductmech/text_map_inputs.py` to assemble those descriptions.

Run `just check-text-map` to count changed descriptions, additions and
removals. This check runs in `just qc` without loading model weights. It
fails for a damaged map, a different encoder or fewer than 95% of current
records with a point. Refresh to restore coverage or to reflect revised
descriptions in the coordinates.
The page uses live labels and filing pathways at the saved positions.

To refresh the text map, use `just text-map` with Python 3.13 and the
[locked runtime](https://github.com/CultureBotAI/culturebotai-claw/blob/main/src/kg_microbe_governance/artifacts/embedding-runtime/README.md)
in `conf/embedding-runtime`. The first run needs the
pinned BAAI/bge-large-en-v1.5 weights. With a populated cache, set
`HF_HUB_OFFLINE=1` to avoid network access. The optional `--device`
argument accepts `cpu`, `mps` or `cuda`. Keep the input text, reusable
vectors and projection under the ignored `.temp/text-map/` directory.
After editing descriptions, rerun `just text-map` from the repository root
to reuse unchanged vectors.
The command checks the full projection against the inputs and vectors,
rereads the records, then atomically replaces
`data/embeddings/corpus_map.json`. Run `just check-text-map` and
`just render` to verify the inputs and update the site. Rendering alone
keeps the saved projection date. The old `embed` recipes remain retired.

## Claw-vendored artifacts

`just qc` includes the claw vendored-sync check (`just vendored-sync` runs it
alone): NaturalProductMech is a governance consumer in claw's manifest, so the
checker verifies every governed file against the pinned claw revision. Offline,
`tests/test_vendored_artifacts.py` is the drift guard: it compares every
fleet-wide artifact, bytes and mode, against `scripts/.vendored_manifest.json`,
claw's manifest snapshotted at the pin. A re-pin is three things in one PR:
advance `scripts/.vendored_canon_ref`, re-snapshot the manifest, re-vendor any
artifact whose hash moved.

## The pinned environment

**The environment is pinned.** `uv.lock` is committed and both `just install`
and CI sync `--locked`, so a lock out of step with `pyproject.toml` fails
instead of being re-resolved. `just install` also pulls the `chemistry`
extra — the pinned RDKit the MIBiG extractor computes InChIKeys with — which
CI does not need and does not install. After changing a dependency, run `uv lock` and
commit the lockfile in the same PR; `verify-reproduction` only proves it
under the environment the lock names.
