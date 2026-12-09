"""Docstring formatting utilities."""

import re
import textwrap

from griffe import Docstring, Parser

# Pre-compile regex patterns for better performance
_CODE_BLOCK_PATTERN = re.compile(r"(```[\s\S]*?```|`[^`]+`)")
_TYPE_ANNOTATION_PATTERN = re.compile(
    r"\b(dict|list|tuple|set|type|Optional|Union|Callable|TypeVar|Generic|Literal|Any)\["
)
_ANGLE_BRACKET_PATTERN = re.compile(r"<([^>]+)>")
_HTML_COMMENT_PATTERN = re.compile(r"<!--.*?-->", re.DOTALL)
_MARKDOWN_LINK_PATTERN = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_SENTENCE_END_PATTERN = re.compile(r"[.!?](?=\s|$)")
_ABBREVIATIONS = ("e.g", "i.e", "etc", "vs", "cf")


def docstring_summary(docstring: str, max_length: int = 160) -> str:
    """Return the first sentence of a docstring as plain text.

    Only the first paragraph is considered, after HTML comments are removed
    (e.g. ``<!-- # noqa -->``). Markdown links keep their text,
    inline code and bold markers are dropped, and whitespace is collapsed.
    Summaries longer than ``max_length`` are cut at a word boundary.

    Args:
        docstring: The raw docstring.
        max_length: The longest summary to return, in characters.

    Returns:
        The summary, or an empty string if the docstring has no prose.
    """
    if not docstring:
        return ""

    docstring = _HTML_COMMENT_PATTERN.sub("", docstring)
    paragraph = textwrap.dedent(docstring).strip().split("\n\n", 1)[0]
    text = " ".join(paragraph.split()).lstrip("#").strip()
    text = _MARKDOWN_LINK_PATTERN.sub(r"\1", text)
    text = text.replace("`", "").replace("**", "").strip()
    if not text:
        return ""

    for match in _SENTENCE_END_PATTERN.finditer(text):
        end = match.end()
        last_word = text[:end].rsplit(" ", 1)[-1].lower().rstrip(".!?")
        if last_word in _ABBREVIATIONS:
            continue
        text = text[:end]
        break

    if len(text) > max_length:
        text = text[: max_length - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    elif text[-1] not in ".!?":
        text += "."
    return text


def format_docstring_with_griffe(docstring: str, style: str = "google") -> str:
    """Format a docstring using Griffe for better structure.

    Args:
        docstring: The raw docstring text to format.
        style: The docstring style to parse. One of "google", "numpy", or "sphinx".
    """
    if not docstring:
        return ""

    try:
        dedented_docstring = textwrap.dedent(docstring).strip()
        doc = Docstring(dedented_docstring, lineno=1)
        sections = doc.parse(Parser(style))

        lines = []

        for section in sections:
            if section.kind.value == "text":
                # Main description
                lines.append(section.value.strip())
                lines.append("")

            elif section.kind.value == "parameters" and section.value:
                lines.append("**Args:**")
                for param in section.value:
                    name = param.name
                    desc = param.description if hasattr(param, "description") else ""
                    # Escape colons in the description to prevent Markdown definition list interpretation
                    desc = desc.replace(":", "\\:")
                    # Format as a list item
                    lines.append(f"- `{name}`: {desc}")
                lines.append("")

            elif section.kind.value == "attributes" and section.value:
                lines.append("**Attributes:**")
                for attr in section.value:
                    name = attr.name
                    desc = attr.description if hasattr(attr, "description") else ""
                    # Escape colons in the description to prevent Markdown definition list interpretation
                    desc = desc.replace(":", "\\:")
                    # Format as a list item
                    lines.append(f"- `{name}`: {desc}")
                lines.append("")

            elif section.kind.value == "returns" and section.value:
                lines.append("**Returns:**")
                # Returns can be a list of return values
                if hasattr(section.value, "__iter__"):
                    for ret in section.value:
                        desc = (
                            ret.description if hasattr(ret, "description") else str(ret)
                        )
                        lines.append(f"- {desc}")
                else:
                    desc = (
                        section.value.description
                        if hasattr(section.value, "description")
                        else str(section.value)
                    )
                    lines.append(desc)
                lines.append("")

            elif section.kind.value == "raises" and section.value:
                lines.append("**Raises:**")
                for exc in section.value:
                    name = exc.annotation if hasattr(exc, "annotation") else ""
                    desc = exc.description if hasattr(exc, "description") else ""
                    # Escape colons in the description to prevent Markdown definition list interpretation
                    desc = desc.replace(":", "\\:")
                    lines.append(f"- `{name}`: {desc}")
                lines.append("")

            elif section.kind.value == "examples" and section.value:
                lines.append("**Examples:**")
                lines.append("")
                # Examples section value is a list of tuples (kind, text)
                if isinstance(section.value, list):
                    for item in section.value:
                        if isinstance(item, tuple) and len(item) == 2:
                            _, text = item
                            lines.append(text.strip())
                        else:
                            lines.append(str(item).strip())
                else:
                    # Fallback for unexpected format
                    lines.append(str(section.value).strip())
                lines.append("")

        return "\n".join(lines)

    except ImportError:
        # Fall back to raw docstring if Griffe not available
        return docstring
    except Exception:  # noqa: BLE001 - griffe raises arbitrary errors on malformed docstrings
        # If parsing fails, return raw docstring
        return docstring


def escape_mdx_content(content: str) -> str:
    """Escape content for MDX to prevent parsing issues, but not inside code blocks."""
    # Split content by code blocks to avoid escaping inside them
    # Pattern matches both inline code (`...`) and code blocks (```...```)
    parts = []
    last_end = 0

    # Find all code blocks and inline code
    for match in _CODE_BLOCK_PATTERN.finditer(content):
        # Add the text before the code block (escaped)
        text_before = content[last_end : match.start()]
        if text_before:
            # Escape square brackets in type annotations outside code blocks
            text_before = _TYPE_ANNOTATION_PATTERN.sub(r"\1\\[", text_before)
            # Replace angle brackets with HTML entities to prevent MDX from parsing as tags
            text_before = _ANGLE_BRACKET_PATTERN.sub(r"&lt;\1&gt;", text_before)
            # Escape TODO: which can be interpreted as MDX directive
            text_before = text_before.replace("TODO:", "TODO\\:")
        parts.append(text_before)

        # Add the code block itself (unescaped)
        parts.append(match.group(0))

        last_end = match.end()

    # Add any remaining text after the last code block (escaped)
    remaining_text = content[last_end:]
    if remaining_text:
        remaining_text = _TYPE_ANNOTATION_PATTERN.sub(r"\1\\[", remaining_text)
        # Replace angle brackets with HTML entities to prevent MDX from parsing as tags
        remaining_text = _ANGLE_BRACKET_PATTERN.sub(r"&lt;\1&gt;", remaining_text)
        # Escape TODO: which can be interpreted as MDX directive
        remaining_text = remaining_text.replace("TODO:", "TODO\\:")
    parts.append(remaining_text)

    return "".join(parts)
