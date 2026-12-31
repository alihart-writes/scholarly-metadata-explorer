# Scholarly Metadata Explorer
The Autonomous Archive · Ali Hart

A lightweight static reader for the historical scholarly metadata dataset deposited by Daniel Himmelstein and Stephen McLaughlin (2017), Figshare DOI [10.6084/m9.figshare.5231245](https://doi.org/10.6084/m9.figshare.5231245), marked CC0 in the deposit.

## GitHub Pages setup (no token)
1. Create a public repository named `scholarly-metadata-explorer` under your GitHub account/organization. Do not upload the multi-gigabyte dataset.
2. Extract the project ZIP and upload **the individual files at its root**, not the ZIP itself: index.html, style.css, app.js, worker.js, README.md, search_metadata.py, .gitignore and .nojekyll.
3. If the device hides .nojekyll, on GitHub click Add file → Create new file, name it `.nojekyll`, and commit it. Repeat for .gitignore if needed (contents below). 
4. In Settings → Pages choose Deploy from a branch, main, / (root), then Save. 
5. For the Autonomous Archive GitHub organization the expected URL is https://alihart-writes.github.io/scholarly-metadata-explorer/ after the deployment completes.

## Using the reader
- From the Figshare dataset, select the smaller `libgen-scimag-2017-04-07.tsv.xz` file (shown as 4.83 GB in the deposit screenshot). If you downloaded the all-files ZIP, extract it in Files and choose that XZ file.
- Open the Pages website, select the file, and click Preview to detect the headings and read the initial records. The demonstration records are synthetic, not source data.
- Search all fields or select a detected field. Exact search compares a whole field, case-insensitive. Multiple words in Contains mode may match different selected fields. The tool displays the first N matches in file order; enable the full scan option for an exact count, which can take a long time.
- Open a record's details to read all available metadata; export the displayed records to TSV. DOI links open publisher landing pages and Crossref metadata. This is a catalog, not an article PDF collection.
- Your file is scanned through the browser locally. It is never sent to GitHub by this tool. For XZ decoding, it loads pinned xz-decompress 0.2.3 from jsDelivr over the internet; TSV mode needs no external decoder. This CDN dependency is third-party code. iOS can suspend large file processing when the browser is backgrounded, and may run out of resources. Keep the page open; use the desktop fallback if it fails.
- No database is uploaded, no API token is needed, and no account is required to search.
- The RAR archive contains the original SQL dump of the same table. This reader uses the TSV representation instead and does not execute SQL.

## Local fallback: no third-party dependencies
On a computer with Python 3 installed, the included script can stream-search the .tsv.xz or the all-files ZIP without extracting the full TSV. The output must not already exist, to protect previous exports. Open the resulting small TSV in the Pages reader.
```sh
python3 search_metadata.py "/path/to/5231245.zip" "public health" --limit 500 --output matches.tsv
python3 search_metadata.py "/path/to/libgen-scimag-2017-04-07.tsv.xz" "10.1234/example" --field DOI --exact --output doi.tsv
python3 search_metadata.py "/path/to/libgen-scimag-2017-04-07.tsv.xz" --limit 100 --output first.tsv
```
Add --full to count all matching rows before finishing. The input remains unchanged. The browser and CLI expect header-bearing, standard TSV (quoted TSV supported); malformed rows stop with an error. The real multi-gigabyte archive has not been imported or validated here. Titles, authors, journal names and other fields can only be searched if present. TimeAdded is likely the last record modification date and does not establish first upload or publication date.

## Git ignore
Never commit these data files:
```
*.xz
*.rar
*.zip
*.sql
*.sqlite*
*.tsv
```

## Source and decoder
- Dataset: https://doi.org/10.6084/m9.figshare.5231245
- GitHub Pages size limits: https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits
- xz-decompress 0.2.3 (MIT): https://www.npmjs.com/package/xz-decompress
