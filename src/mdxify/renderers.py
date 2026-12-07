"""Renderers for different output formats (MDX, Markdown)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from .formatter import escape_mdx_content
from .source_links import add_source_link_to_header

# Dotted module names such as ``mypackage.sub.__init__`` are safe as plain
# YAML scalars; anything else gets quoted.
_PLAIN_SCALAR = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
_YAML_KEYWORDS = frozenset(
    {"true", "false", "yes", "no", "on", "off", "y", "n", "null", "none"}
)


def yaml_scalar(value: str, *, always_quote: bool = False) -> str:
    """Return ``value`` as a YAML scalar, double-quoting it unless it is plain.

    JSON string syntax is a subset of YAML's double-quoted style, so
    ``json.dumps`` gives a correctly escaped value for any input.
    """
    if (
        not always_quote
        and _PLAIN_SCALAR.match(value)
        and value.lower() not in _YAML_KEYWORDS
    ):
        return value
    return json.dumps(value, ensure_ascii=False)


@dataclass(frozen=True)
class Renderer:
    name: str
    file_extension: str

    def escape(self, content: str) -> str:  # pragma: no cover - simple passthroughs
        return content

    def header_with_source(self, header: str, source_link: str | None) -> str:
        return header

    def frontmatter(
        self,
        title: str,
        sidebar_title: str | None = None,
        description: str | None = None,
    ) -> list[str]:
        lines = ["---", f"title: {yaml_scalar(title)}"]
        if sidebar_title:
            lines.append(f"sidebarTitle: {yaml_scalar(sidebar_title)}")
        if description:
            lines.append(f"description: {yaml_scalar(description, always_quote=True)}")
        lines.append("---")
        lines.append("")
        return lines


class MDXRenderer(Renderer):
    def __init__(self) -> None:
        super().__init__(name="mdx", file_extension="mdx")

    def escape(self, content: str) -> str:
        return escape_mdx_content(content)

    def header_with_source(self, header: str, source_link: str | None) -> str:
        return add_source_link_to_header(header, source_link)


class MarkdownRenderer(Renderer):
    def __init__(self) -> None:
        super().__init__(name="md", file_extension="md")

    def escape(self, content: str) -> str:
        # Markdown needs minimal escaping; pass through content as-is.
        return content

    def header_with_source(self, header: str, source_link: str | None) -> str:
        if not source_link:
            return header
        # Append a plain markdown link after the header
        return f"{header} [source]({source_link})"


def get_renderer(name: str) -> Renderer:
    name = (name or "mdx").lower()
    if name == "md":
        return MarkdownRenderer()
    return MDXRenderer()
