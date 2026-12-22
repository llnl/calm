# CALM manual

The source is in `source/`. Standalone downloads live in `examples/`.
The Cu/Ni page links directly to the [in-memory](../examples/in_memory/)
and [project](../examples/with_project/) lessons and the project helper.
Run the following from the repository root in a Python 3.12 environment.
The build requires LaTeX with the `preview` and `stix2` packages and
`dvisvgm` on PATH.

```sh
python -m pip install -e ".[dev]"
python -m pip install -r engineering/ci/requirements-sphinx-py312.txt
python -m sphinx -j 1 -n -W --keep-going -b html -d build/doctrees sphinx-manual/source build/sphinx
python engineering/documentation/add_sphinx_redirects.py build/sphinx
python engineering/documentation/check_sphinx_links.py build/sphinx
MPLBACKEND=Agg python engineering/documentation/check_sphinx_examples.py
python -m http.server 8001 --bind 127.0.0.1 --directory build/sphinx
```

Use one Sphinx worker. Sphinx 8.2.3's parallel equation renderer can share
temporary files between workers. Rebuild into an empty output directory
when changing fonts or the LaTeX template.

Use fresh output directories. Redirect generation refuses to overwrite files.
The Sphinx signature directives read the public contract and runtime objects.
Update both the toctree in `source/index.rst` and `source/navigation.json`
when moving pages. Update `engineering/documentation/sphinx_redirects.json`
and `sphinx_fragments.json` when a legacy topic changes destination.

## Historical sources

The Markdown manual under `docs/` was retired at the transition from
`5d90e9c`. Its configuration is a text fixture under
`archive/documentation-notes/`. The historical Markdown contract and
offline tests preserve scientific examples and prior navigation evidence.
Only Sphinx produces the public manual. Figure generators still write to
`docs/assets/figures/`. Copy changed figures to `source/_static/figures/`
and check byte parity with the repository tests.

## GitHub Pages

Push and pull request checks build, validate and upload **review HTML only**.
For a local preview, extract `calm-pages-review` into a directory named
`calm` and serve its parent on loopback. Check `/calm/` and search,
equations, figures and downloads. Canonical links use
`https://llnl.github.io/calm/`. Source links use the workflow commit.

Before publishing, a repository administrator must confirm the Pages URL,
choose **Settings → Pages → Build and deployment → Source → GitHub Actions**
and restrict the **github-pages** environment to the trusted default branch.
Require deployment review and prevent self-approval where supported.
Confirm repository and organization policies permit Pages and OIDC.
Review any existing site and obtain publication approval before dispatch.

Only a maintainer with write access should run **Actions → Publish CALM manual
→ Run workflow**, selecting the reviewed default branch in `llnl/calm`.
The manual workflow rebuilds the selected revision. Its read-only job checks
the site and examples before packaging. Only the dependent environment job
can write Pages and request an identity token. Approve that job after checking
the SHA and build log. No personal token is required.

Confirm the deployment SHA and environment URL on the run. At that URL,
check the canonical link, a source link, search, a rendered strain equation,
a figure and a downloadable example. Open
`use/searches/?check=1#compare-search-limits-on-mg-and-zno` and verify that
the Mg/ZnO section opens with the query intact. JavaScript resolves moved
sections. Without it the fallback opens the topic page.
