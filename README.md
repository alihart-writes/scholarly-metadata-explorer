# Scholarly Metadata Explorer — remote edition
The Autonomous Archive / Ali Hart

**No personal access token, no API key, no dataset upload.** GitHub Actions streams the CC0 historical metadata from Figshare (2017-04-07), filters it, and publishes bounded results on GitHub Pages.

## Install on GitHub from iPhone
1. Create a public repository called `scholarly-metadata-explorer` or use the one you already created. Select main.
2. Extract the project ZIP. Upload only `index.html`, `search_metadata.py`, and optionally `README.md`, `.gitignore`, `.nojekyll` to the repository root. These are all small. Replace the old index if using the previous local reader. Do not upload the ZIP itself or the Figshare archives.
3. GitHub may hide folders beginning with a dot. On your repository's Code tab, select **Add file → Create new file**. In the filename box enter exactly `.github/workflows/search.yml` (GitHub creates the nested folders). Copy all text from the included root-level `search.yml` into the editor, then **Commit changes** to main. Do not merely upload search.yml to the root; the workflow must be in .github/workflows/.
4. Under **Settings → Pages**, select **GitHub Actions** as the Source. If you had selected Deploy from a branch previously, change it.
5. Go to **Actions → Search historical scholarly metadata → Run workflow**. Select main and choose **preview**, leaving query blank. Run it. This first deployment verifies that the source opens and publishes actual records.
6. Wait for both search and deploy jobs to turn green. Open the site at https://alihart-writes.github.io/scholarly-metadata-explorer/ (or your corresponding Pages URL).

## Search
In the same Actions workflow, click Run workflow:
- **mode**: contains (all words), exact (whole field), or preview (initial records).
- **query**: enter keywords or DOI, or leave blank for preview.
- **field**: leave blank for all metadata; use a header shown in the first preview if desired, e.g. DOI.
- **limit**: choose 50–1000 rows to publish.
- **full_scan**: off stops when the publication limit is hit; on counts beyond the stored records until source EOF (can be slow).

After the deployment succeeds, open or refresh the website. Filter those results locally and download TSV/JSON. The website links to the Actions workflow; it does not send workflow commands from anonymous visitors or ask for a token. GitHub provisions the ephemeral built-in permissions for the workflow. Only authorized repository collaborators can run workflows. Queries/results and workflow logs may be public. The latest successful deployment remains online until a new deployment replaces it. The earlier run's results are downloadable from its Actions artifact for up to seven days, subject to GitHub retention policy.

## Important limits
The script fetches the exact historical data version via Figshare API, then streams the single TSV.XZ file through Python's LZMA decoder. It does not need the RAR/SQL dump and does not hold the large decompressed dataset in memory or save it to disk. A query that matches few records may still stream the entire compressed archive; searches may be slow, may fail due to upstream network/service changes, and are limited to 180 minutes per search job. Full scans may hit the runner budget or time limit. The site publishes at most 1,000 matches and approximately 8 MiB of JSON row data per run. It is not an indexed database. No charge is promised for any GitHub plan; consult your Actions settings. The original archive has not been validated end-to-end here; first preview is the real-data integration test.

Source: Daniel Himmelstein & Stephen McLaughlin (2017), Figshare DOI https://doi.org/10.6084/m9.figshare.5231245.v1 (CC0 metadata). TimeAdded likely indicates modification date rather than first upload or publication.
