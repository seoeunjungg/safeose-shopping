# Build the report

`report.tex` uses the ACM `acmart` class, `sigconf` double-column layout, identified authors, no invented ACM publication/DOI/copyright metadata. The bundled Tectonic engine used its official package cache's acmart v1.83. The finished report is `../../output/pdf/report.pdf` (four pages).

From this folder, with Tectonic installed:

```bash
tectonic -o ../../output/pdf report.tex
```

Initial compilation may download TeX dependencies. A standard TeX Live installation with acmart can also compile with XeLaTeX. Inspect all PDF pages after any change. The report uses recorded results; changing source does not rerun the experiments. The recorded clean-setup trial was a local snapshot clone, not a claim of a clean build from the subsequently published remote.
