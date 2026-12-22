import json
import os
import re
from pathlib import Path

project = "CALM"
author = "CALM developers"
extensions = ["sphinx.ext.imgmath", "engineering.documentation.sphinx_api"]
imgmath_image_format = "svg"
imgmath_font_size = 14
imgmath_latex_preamble = r"\usepackage[notext]{stix2}"
imgmath_use_preview = True
html_theme = "pydata_sphinx_theme"
html_title = "CALM documentation"
html_static_path = ["_static"]
html_css_files = ["manual.css"]
html_theme_options = {
    "logo": {"text": "CALM"},
    "navbar_start": ["navbar-logo"],
    "navbar_center": [],
    "navbar_end": ["theme-switcher"],
    "navbar_align": "right",
    "show_toc_level": 2,
    "show_nav_level": 2,
    "secondary_sidebar_items": ["page-toc"],
    "footer_start": [],
    "footer_end": [],
}
html_sidebars = {"**": ["manual-nav.html"]}
html_baseurl = os.environ.get("CALM_SITE_URL", "")
html_context = {"default_mode": "light"}
repository = os.environ.get("CALM_REPO_URL", "")
revision = os.environ.get("CALM_SOURCE_REVISION", "")
if repository and re.fullmatch(r"[0-9a-f]{40}", revision):
    html_context["manual_source"] = (
        f"{repository.rstrip('/')}/blob/{revision}/sphinx-manual/source"
    )
html_show_sourcelink = False
html_show_sphinx = False
html_show_copyright = False
html_use_index = False
html_copy_source = False
highlight_language = "python"
templates_path = ["_templates"]

html_context["manual_sections"] = json.loads(
    (Path(__file__).parent / "navigation.json").read_text(encoding="utf-8")
)
html_js_files = [("figures.js", {"defer": "defer"})]
html_css_files.append("scientific.css")


# Sphinx 8.2.3 cannot load custom imgmath templates by absolute path.
# STIX supplies its own AMS symbols, so omit the duplicate symbol packages.
def setup(app):
    from sphinx.ext import imgmath
    from sphinx.util.template import LaTeXRenderer

    original = imgmath.generate_latex_macro

    def render_math_template(image_format, math, config, confdir):
        if image_format == "svg" and config.imgmath_use_preview:
            return LaTeXRenderer([Path(confdir) / "_templates"]).render(
                "stix-preview.tex.jinja",
                {
                    "fontsize": config.imgmath_font_size,
                    "baselineskip": round(config.imgmath_font_size * 1.2),
                    "preamble": config.imgmath_latex_preamble,
                    "tightpage": ",dvips,tightpage",
                    "math": math,
                },
            )
        return original(image_format, math, config, confdir)

    imgmath.generate_latex_macro = render_math_template
