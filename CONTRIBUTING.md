# Contributing to GCP Education Source Collector

Run `python -m pip install -r requirements.txt` and `python -m unittest discover -s tests -v` from the repository root.

For a bug report, provide your Python version, operating system, mode, a minimal fictional input, the observed status and the expected status. Include the PDF page number or HTML fragment when relevant. Remove personal details, credentials and unpublished records.

For parser changes, add a small synthetic example. For scoring changes, include both a relevant passage and a near miss. Keep automated tests independent of search engines. Explain any change to column names, cache identity or human review fields.

Open a pull request against main with the test command and result. Do not commit collected documents, review workbooks or cached results.
