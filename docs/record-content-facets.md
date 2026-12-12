# Documentation in the compound catalogue

The main catalogue and eight filing-pathway lists let readers filter on which documentation sections appear on each detail page. The signed strip beside the compound name uses the same ordered features. These filters combine with existing catalogue controls and can be bookmarked.

| Detail section | Recorded | Not recorded |
|---|---:|---:|
| Cross-references | 2,459 | 677 |
| Identifier grounding note | 2,752 | 384 |
| Open questions | 351 | 2,785 |

These counts cover all 3,136 entries at `d9bf61621`. The grounding note describes the compound’s identifier mapping. The Open questions filter counts only discussions shown under that heading on the detail page. Each record was assessed for all three sections. A missing section describes the current record’s contents.

`scripts/adhoc/check_catalogue_sections.py` compares the signed cells with the source and the linked detail sections. Set `--url` to the local catalogue URL to exercise the filters in Chrome. The site generator verifies its pinned copy of the shared component in `src/naturalproductmech/claw_facets`.
