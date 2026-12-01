# OM Radar

Open operations-management research discovery: 20 journals since 2000 (or journal inception), scholar activity, topic trends, evidence-labelled model notes, and seven bounded working-paper sources.

Website: https://lingyaowang-chloe.github.io/

## Coverage

Journal registry: `journals.json`; snapshot counts and date coverage: `manifest.json`. Twelve journals are UTD and eight are related journals. JoE means Journal of Econometrics; AEJ applied means Applied Economics. This is not the full UTD list.

Working sources: SSRN, arXiv, NBER, CEPR, IZA, selected author pages and selected PMLR conferences. `working-papers.json` records source checks, coverage, per-version dates and explicit version links. Same-title matches are candidates, not automatic merges. Errors retain previous records. Working and conference papers do not enter journal publication counts.

Author totals measure the selected corpus, not lifetime output or quality. Name-only identities are uncertain and hidden from rankings by default. arXiv namesakes require additional evidence before entering curated author profiles. The nine existing full-text notes remain separate from preliminary classification; unknown models and findings are never invented.

## Maintain

Edit `profiles.json` for curated scholars, `journals.json` for journals, `ssrn-seed.json` / `working-seed.json` for source-verified entries, `working-sources.json` for watched pages, `taxonomy.json` for classification and `analyses.json` for full-text notes. Public snapshot records seed updates when caches expire. No credentials are stored in data.

```sh
pip install -r requirements.txt
python ingest.py --refresh
python sync_ssrn.py
python sync_working.py
node --test catalog.test.mjs discovery.test.mjs working.test.mjs
python -m unittest -v test_working.py
node build.mjs
python -m http.server 8765 --bind 127.0.0.1 --directory _site
```

`ingest.py --full` rebuilds all history; ordinary refresh queries newly indexed records with a two-day overlap and checks the last fourteen publication days. JSON detail shards stay below 6 MB. GitHub Actions validates and publishes `_site` daily at 07:17 Asia/Shanghai (platform scheduling may delay). Journal failure prevents deployment; partial working-source failures publish clearly marked retained data. Check Actions if schedules are paused after inactivity.

Only the build allowlist is published. `private-cache/`, `private-raw/`, seed-maintenance files and raw working archives are not copied to `_site`. Visitor bookmarks, follows and notes stay in their own browser and are preserved across this upgrade.
