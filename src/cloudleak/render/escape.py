"""One escaping function per output format.

Export values are untrusted. A resource ID, tag, service, account or file name can carry terminal escape
sequences, Markdown links and images, HTML, spreadsheet formulas, C1 controls or bidirectional overrides.
Every renderer passes untrusted text through the function for its format. Human-readable formats show
control characters visibly (``\\x1b``, ``\\u202e``) instead of deleting them, so a reader can see that the
value contained them; JSON keeps the exact value as a ``\\uXXXX`` escape.
"""

from __future__ import annotations

import html as _html
import json as _json
import re
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

# C0, DEL, C1, and the bidirectional embeddings, overrides and isolates that reorder displayed text.
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_CONTROL_EXCEPT_CSV_LAYOUT = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
_JSON_UNSAFE = re.compile("[\x7f-\x9f\u202a-\u202e\u2066-\u2069]")  # json.dumps already escapes C0
_MARKDOWN = re.compile(r"([\\`\[\]|])")
_XML_FORBIDDEN = re.compile("[\ud800-\udfff\ufffe\uffff]")  # not allowed anywhere in an XML 1.0 document
_NUMERIC = re.compile(r"^[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][+-]?[0-9]+)?$")


def _show(match: re.Match) -> str:
    code = ord(match[0])
    return f"\\x{code:02x}" if code <= 0xFF else f"\\u{code:04x}"


def visible(value: object) -> str:
    """Replace every control and bidirectional-override character with a visible escape."""
    return CONTROL.sub(_show, "" if value is None else str(value))


def text(value: object) -> str:
    """Terminal output. A newline inside a value cannot start a forged line."""
    return visible(value)


def text_lines(lines: list[str]) -> str:
    """Join renderer lines for a terminal, escaping each line's content."""
    return "".join(f"{text(line)}\n" for line in lines)


def markdown(value: object) -> str:
    """Markdown output: no link, image, raw HTML, code-span break-out or table-cell break-out."""
    return _MARKDOWN.sub(r"\\\1", visible(value)).replace("<", "&lt;")


def html(value: object) -> str:
    """HTML text and attribute values."""
    return _html.escape(visible(value), quote=True)


def csv_cell(value: object) -> str:
    """CSV: neutralize spreadsheet formulas (OWASP CSV injection) and show control characters.

    Tab, line feed and carriage return stay: CSV quoting represents them faithfully.
    """
    cell = _CONTROL_EXCEPT_CSV_LAYOUT.sub(_show, "" if value is None else str(value))
    if cell and cell[0] in "=+-@\t\r" and not _NUMERIC.match(cell):
        return "'" + cell
    return cell


def xml(value: object) -> str:
    """XML text and attribute values (JUnit)."""
    return _xml_escape(_XML_FORBIDDEN.sub(_show, visible(value)), {'"': "&quot;"})


def json_dumps(obj: Any, **kwargs: Any) -> str:
    """JSON that keeps every value exactly, with DEL, C1 and bidi controls as \\uXXXX escapes."""
    return _JSON_UNSAFE.sub(lambda m: f"\\u{ord(m[0]):04x}", _json.dumps(obj, **kwargs))
