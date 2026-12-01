# OM Radar

Open research discovery workspace for operations management: five journals since 2000, scholar activity, topic trends, evidence-labelled model tags and a bounded SSRN watchlist.

Website: https://lingyaowang-chloe.github.io/

## Data and methodology

- 17,082 Crossref records in the initial 2000–2026 snapshot; MS, M&SOM, POM, OR and JOM.
- Scholar statistics measure this corpus, not lifetime output or research quality. Names are linked by curated aliases, ORCID or institution; uncertain name-only groups are hidden from rankings by default.
- 22 curated scholar profiles. SSRN records have separate dates and provenance. The daily Crossref search checks up to 40 recent candidates per author and conservatively matches identities. It cannot guarantee complete SSRN coverage or detect every revision.
- Nine full-text model/empirical reading notes. Other tags are explicitly preliminary. Public abstracts require reusable source rights.
- Bookmarks, follows and notes remain in each visitor's browser.

## Maintain

Edit profiles.json for reviewed author identities, ssrn-seed.json for verified SSRN dates and summaries, taxonomy.json for classification rules, and analyses.json for sourced full-text notes. The website has no personal owner identity in its interface.

```sh
python ingest.py --refresh
python sync_ssrn.py
node --test catalog.test.mjs discovery.test.mjs
node build.mjs
```

GitHub Actions publishes `_site` after tests pass and runs daily at 07:17 Asia/Shanghai (scheduling can be delayed). Failed journal ingestion prevents a new deployment. SSRN partial failures retain existing records and are visible in the coverage panel. Scheduled workflows in inactive public repositories may be paused by GitHub; check Actions periodically.

The private-raw directory is excluded from Git and publication. Only the explicit build allowlist is published. No API keys are required.
