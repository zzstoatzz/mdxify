"""Tests for page titles and descriptions in generated frontmatter."""

import subprocess
import sys

import pytest
import yaml

from mdxify.formatter import docstring_summary
from mdxify.generator import generate_mdx
from mdxify.renderers import MarkdownRenderer, MDXRenderer, yaml_scalar


def _frontmatter(path):
    """Parse the YAML frontmatter block at the top of a generated page."""
    text = path.read_text()
    assert text.startswith("---\n")
    return yaml.safe_load(text.split("---\n", 2)[1])


def _module(name, docstring=""):
    return {
        "name": name,
        "docstring": docstring,
        "functions": [{"name": "f", "signature": "f()", "docstring": "", "line": 1}],
        "classes": [],
        "source_file": "/path/to/file.py",
    }


class TestDocstringSummary:
    def test_first_sentence(self):
        assert (
            docstring_summary("Interface for artifacts. Also more detail.")
            == "Interface for artifacts."
        )

    def test_only_first_paragraph(self):
        docstring = """
            Deploy CLI package
            entry point.

            Second paragraph.
        """
        assert docstring_summary(docstring) == "Deploy CLI package entry point."

    def test_skips_abbreviations(self):
        assert (
            docstring_summary("Helpers, e.g. for retries. More text.")
            == "Helpers, e.g. for retries."
        )

    def test_does_not_split_decimals(self):
        assert (
            docstring_summary("Added in 2.0 for clients. More.")
            == "Added in 2.0 for clients."
        )

    def test_strips_markdown(self):
        assert (
            docstring_summary("Use `flow` with [**the docs**](https://x.y/z).")
            == "Use flow with the docs."
        )

    def test_adds_period(self):
        assert docstring_summary("Utilities for flows") == "Utilities for flows."

    def test_truncates_long_text(self):
        summary = docstring_summary("word " * 100, max_length=40)
        assert len(summary) <= 40
        assert summary.endswith("…")
        assert not summary.endswith(" …")

    def test_skips_html_comments(self):
        assert (
            docstring_summary("<!-- # noqa -->\n\nModule containing the worker.")
            == "Module containing the worker."
        )
        assert docstring_summary("<!-- # noqa --> Worker module.") == "Worker module."

    @pytest.mark.parametrize("docstring", ["", "   \n  ", "``", "# ", "<!-- x -->"])
    def test_empty(self, docstring):
        assert docstring_summary(docstring) == ""


class TestYamlScalar:
    @pytest.mark.parametrize("value", ["artifacts", "__init__", "pkg.sub.mod"])
    def test_plain_values_stay_unquoted(self, value):
        assert yaml_scalar(value) == value

    @pytest.mark.parametrize(
        "value",
        [
            "yes",
            "null",
            'Say "hi": now # not a comment',
            "- leading dash",
            "back\\slash and unicode — ok",
            "line\nbreak",
        ],
    )
    def test_round_trips_through_yaml(self, value):
        assert yaml.safe_load(f"key: {yaml_scalar(value)}") == {"key": value}


@pytest.mark.parametrize("renderer", [MDXRenderer(), MarkdownRenderer()])
def test_frontmatter_includes_description(renderer):
    lines = renderer.frontmatter("t", "s", 'A "quoted": description.')
    assert yaml.safe_load("\n".join(lines[1:-2])) == {
        "title": "t",
        "sidebarTitle": "s",
        "description": 'A "quoted": description.',
    }


def test_defaults_are_unchanged(tmp_path):
    out = tmp_path / "pkg-server-events.mdx"
    generate_mdx(_module("pkg.server.events", "Event handling."), out)

    text = out.read_text()
    assert text.startswith("---\ntitle: events\nsidebarTitle: events\n---\n")
    assert "# `pkg.server.events`" in text


def test_full_title(tmp_path):
    out = tmp_path / "pkg-server-events.mdx"
    generate_mdx(_module("pkg.server.events"), out, full_titles=True)

    assert "# `pkg.server.events`" not in out.read_text()

    assert _frontmatter(out) == {
        "title": "pkg.server.events",
        "sidebarTitle": "events",
    }


def test_full_title_and_description_for_package_page(tmp_path):
    out = tmp_path / "pkg-server-__init__.mdx"
    generate_mdx(
        _module("pkg.server", "Server package: the API."),
        out,
        full_titles=True,
        descriptions=True,
    )

    assert _frontmatter(out) == {
        "title": "pkg.server",
        "sidebarTitle": "__init__",
        "description": "Server package: the API.",
    }


def test_description_fallback_without_docstring(tmp_path):
    out = tmp_path / "pkg-blocks-redis.mdx"
    generate_mdx(_module("pkg.blocks.redis"), out, descriptions=True)

    assert (
        _frontmatter(out)["description"]
        == "API reference for the pkg.blocks.redis module."
    )


def test_cli_flags(tmp_path):
    pkg = tmp_path / "mypkg"
    (pkg / "a").mkdir(parents=True)
    (pkg / "b").mkdir()
    (pkg / "__init__.py").write_text('"""My package."""')
    for sub in ("a", "b"):
        (pkg / sub / "__init__.py").write_text("")
        (pkg / sub / "events.py").write_text(
            f'"""Events for {sub}."""\n\ndef handle():\n    pass\n'
        )

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mdxify",
            "--all",
            "--root-module",
            "mypkg",
            "--no-update-nav",
            "--full-titles",
            "--descriptions",
        ],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr

    out_dir = tmp_path / "docs" / "python-sdk"
    pages = [_frontmatter(out_dir / f"mypkg-{sub}-events.mdx") for sub in "ab"]
    assert [(p["title"], p["description"]) for p in pages] == [
        ("mypkg.a.events", "Events for a."),
        ("mypkg.b.events", "Events for b."),
    ]
