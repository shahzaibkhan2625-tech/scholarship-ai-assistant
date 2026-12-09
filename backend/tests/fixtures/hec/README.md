# HEC fixtures

## Page-set fixtures (006 T630)

Public pages of `www.hec.gov.pk`, fetched read-only on 2026-12-10, one request per URL, no crawling (the pages first seen
in research R-1 and R-2 on 2026-12-09). Each file keeps only the `<main>` region (breadcrumb, side navigation, content)
or, for the listing, the card list. Scripts, styles, comments and hidden inputs are removed, line endings are LF and blank
lines are collapsed. Anchors are otherwise byte for byte as served.

All URLs are under `https://www.hec.gov.pk/english/scholarshipsgrants`.

| File | Source URL (path after the prefix) |
|---|---|
| `azs_intro.html` | `/lao/AZS/Pages/default.aspx` |
| `azs_eligibility.html` | `/lao/AZS/Pages/Eligibility-Criteria.aspx` |
| `azs_how_to_apply.html` | `/lao/AZS/Pages/How-to-Apply.aspx` |
| `nbs_intro.html` | `/NBS/Pages/default.aspx` |
| `ipfp_intro.html` | `/IPFP/Pages/default.aspx` |
| `lgsp_intro.html` | `/LGSP/Pages/default.aspx` |
| `hag_intro.html` | `/HAG/Pages/default.aspx` |
| `hec_listing_cards.html` | `/Pages/default.aspx` (the 37 program cards) |
| `fdp_listing_card.html` | `/Pages/default.aspx` (the one card whose intro is `/Pages/FDP.aspx`) |

## Listing fixtures (earlier features)

`listing.html`, `listing_a.html`, `listing_b_noise.html`, `listing_c_new_card.html`.
