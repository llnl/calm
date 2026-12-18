# CALM Sphinx manual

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
for this side-by-side preview. Synchronize a reused asset if its source
figure changes.

When moving or adding a page, update both the toctree in `source/index.rst`
and the sidebar entries in `source/navigation.json`.

The GitHub Actions Sphinx check builds the manual, checks internal
links and assets, and runs every downloadable example in a fresh
directory. The job has no deployment step.
