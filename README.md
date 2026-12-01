# Lingyao Wang · OM Radar

Personal academic homepage and operations-management research reading workspace.

- Homepage: https://LingyaoWang-Chloe.github.io/
- OM Radar: https://LingyaoWang-Chloe.github.io/radar.html

The initial catalogue contains 7,606 Crossref DOI records from MS, M&SOM, POM, OR and JOM, dated from 2020. Nine papers have evidence-based full-text reading notes. Unreviewed records are clearly labelled; keyword screening is not a verified methodological classification.

## For the owner

GitHub stores the website files and revision history. GitHub Pages publishes them. The Actions tab shows publication and data-update runs.

- Edit your profile in `index.html`.
- The main reading interface is `radar.html`, `app.mjs` and `site.css`.
- Curated reading notes and their source citations are in `analyses.json`.
- The five journal JSON files contain public bibliographic records.
- `ingest.py` refreshes the catalogue from Crossref without API keys.
- `.github/workflows/pages.yml` publishes changes and refreshes metadata daily at 07:17 Asia/Shanghai. GitHub scheduling can be delayed. Full-text analyses require separate evidence review.

Only permissively licensed abstracts are included verbatim. Other records link to publishers' original abstracts. Current author appointments are displayed only with verified academic source links. Private bookmarks and reading notes stay in each visitor's own browser.

## Local verification

Requires Python 3.12+ and Node.js 22+, with no third-party packages.

```sh
python ingest.py --refresh
node --test catalog.test.mjs
node build.mjs
python -m http.server 4173 --directory _site
```

The raw source-response cache in `private-raw/` is excluded from version control and publication. A failed refresh leaves the previously deployed website available.
