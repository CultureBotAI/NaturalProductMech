# Tooling reference for agents

Detail moved out of [AGENTS.md](../../AGENTS.md) (read by Claude Code as
`CLAUDE.md`), whose rules apply to everything here. Read this page for the
id<->label gate; for one-line notes on the reporting, source-queue,
curation-queue, `new-history`, `chemical-map` and `embed` recipes; before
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
just embed             # text-embed the corpus locally, then `just embed-map`
```

## The id<->label gate

`validate-products` is the one gate outside `just qc` that is meant to be:
it resolves ids through a multi-gigabyte ontology cache and runs in
`.github/workflows/label-correspondence.yaml`. What it checks, what it skips
and why — NCBITaxon above all — is in `conf/id_label_targets.yaml`.

## Structure and text maps

Two maps, and they answer different questions. `just chemical-map` is
structure only — chiral Morgan fingerprints and Tanimoto distance — so
proximity means *chemically similar*. `just embed` is a TEXT embedding of what
each record says, so proximity means *described similarly*: same pathway,
producer or activity. Neither substitutes for the other, and the pages say so.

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
