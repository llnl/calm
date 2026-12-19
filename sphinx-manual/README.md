# CALM manual

The source is in `source/`, with downloadable scripts in `examples/`.
Run the following from the repository root in a Python 3.12 environment.
The build requires LaTeX with the `preview` and `stix2` packages and
`dvisvgm` on PATH.

```sh
python -m pip install -e ".[science,project,plot,dataframe]"
python -m pip install -r engineering/ci/requirements-sphinx-py312.txt
python -m sphinx -j 1 -n -W --keep-going -b html sphinx-manual/source build/sphinx
python engineering/documentation/check_sphinx_links.py build/sphinx
MPLBACKEND=Agg python engineering/documentation/check_sphinx_examples.py
python -m http.server 8001 --bind 127.0.0.1 --directory build/sphinx
```

Use one Sphinx worker. Sphinx 8.2.3's parallel equation renderer can share
temporary files between workers. Rebuild into an empty output directory
when changing fonts or the LaTeX template.

The Sphinx signature directives read the public CALM objects using
the same signature formatter used in MkDocs. Update a function or method
signature in Python. Keep scientific explanations and example output in
the manual. Reused MkDocs diagrams are copied under `source/_static/figures`
for the Sphinx build. Synchronize a reused asset if its source
figure changes.

When moving or adding a page, update both the toctree in `source/index.rst`
and the sidebar entries in `source/navigation.json`.

The GitHub Actions Sphinx check builds the manual, checks internal
links and assets, and runs every downloadable example in a fresh
directory. The job has no deployment step.


## Review the Pages artifact

Use the strict build above with an output directory named `calm` inside
a disposable staging directory. Set `CALM_SITE_URL` to the review URL
ending in `/calm/`, `CALM_REPO_URL` to the repository URL and
`CALM_SOURCE_REVISION` to the full commit SHA. Run the redirect generator
before checking links.

```sh
python engineering/documentation/add_sphinx_redirects.py /tmp/calm-review/calm
python engineering/documentation/check_sphinx_links.py /tmp/calm-review/calm
python -m http.server 8002 --bind 127.0.0.1 --directory /tmp/calm-review
```

Visit [the local Pages preview](http://127.0.0.1:8002/calm/). Check search,
figures, equations, downloads, source links, and legacy redirects at desktop
and mobile widths. The Sphinx workflow also produces a downloadable
`calm-pages-review` artifact. Extract it into the `calm/` directory. The review artifact uses the local
preview URL for canonical links. Rebuild with the approved canonical URL
before any publication.

Legacy redirects forward query strings and fragments. A fragment only lands
on a heading when its ID still exists on the destination page. The retired
datasets and campaigns guide points to the current scope page.

The retained MkDocs manual can be checked with
the following command after installing `.[docs,science]`.

```sh
NO_MKDOCS_2_WARNING=1 DISABLE_MKDOCS_2_WARNING=true python -m mkdocs build --strict
```
