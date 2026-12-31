# Refreshing upstream and sibling inventories

Detail moved out of [AGENTS.md](../../AGENTS.md) (read by Claude Code as
`CLAUDE.md`). Read this page before running any `extract-*` recipe, refreshing
any upstream or sibling inventory in `data/raw/`, or advancing a sibling pin. The
canary, size-budget, provenance and partial-prune rules in AGENTS.md apply to
every command here; after a refresh, seed through `just seed`,
`just seed-canary <IDENTIFIER>` and `just seed-apply` as AGENTS.md describes.

For an upstream refresh, every source has a free `-dry` run and a writing run;
the two networked batches also have a one-call `-canary`. MIBiG is the anchor
and runs first.

```bash
just extract-mibig-dry          just extract-mibig
just extract-bindingdb-dry      just extract-bindingdb
just extract-taxonomy-dry       just extract-taxonomy
just extract-chebi-dry          just extract-chebi
just extract-lotus-dry          just extract-lotus
just extract-cyanometdb-dry     just extract-cyanometdb
just extract-npclassifier-dry   just extract-npclassifier-canary   just extract-npclassifier
just extract-bioassay-dry       just extract-bioassay-canary       just extract-bioassay
just extract-antibioticmech-dry just extract-antibioticmech     # refresh the pinned sibling inventory; --advance-pin to move it
just extract-pathwaymech-dry    just extract-pathwaymech        # rebuild the product inventory from pinned sibling records
```

`just extract-taxonomy` writes `data/raw/taxon_names.tsv`; run it before the ChEBI,
LOTUS and CyanoMetDB extractors, which consult it to resolve organisms their own
sources leave unidentified, and after `just extract-bindingdb`, whose committed
inventory it reads for target organisms. Its other names come from the ChEBI,
LOTUS and CyanoMetDB upstream files cached in `downloads/`, so on a cold cache
run those three `-dry` recipes first: they download without writing an inventory.
