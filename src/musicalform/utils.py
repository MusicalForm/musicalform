"""Utility helpers shared across the musicalform library."""

from __future__ import annotations

import html
import json
from dataclasses import fields
from pathlib import Path
from typing import Tuple
from warnings import warn

from DHParser import RootNode
from DHParser.error import ERROR, has_errors, is_error
from DHParser.log import HistoryRecord
from DHParser.trace import resume_notices_on

from musicalform.cli.lcma_standardParser import compile_snippet, lcma_standardGrammar


def compact_repr(_cls=None, *, filter_none=True, filter_false=True, **kwargs):
    """A class decorator that modifies a dataclass's __repr__ to omit
    attributes based on custom rules. Specify fields that you want to
    omit based on a "value" or on ["value1", "value2"] as kwargs.

    Examples:

        @compact_repr                                   # omits None and False fields
        @compact_repr(filter_false=False)               # omits None fields
        @compact_repr(field_name="default")             # shows only non-default values
        @compact_repr(
            certainty=[
                CertaintyName.normal,
                CertaintyName.high,
            ],
        )                                               # shows only low certainty
    """

    ignore_rules = {}
    for field_name, ignore_values in kwargs.items():
        if isinstance(ignore_values, (list, tuple, set)) and not isinstance(ignore_values, str):
            ignore_rules[field_name] = list(ignore_values)
        else:
            ignore_rules[field_name] = [ignore_values]

    def decorator(cls):
        def custom_repr(self):
            parts = []
            for f in fields(self):
                if not f.repr:
                    continue

                value = getattr(self, f.name)

                # 1. Standard boolean and None filters (using 'is' to avoid matching 0 or empty strings)
                if filter_none and value is None:
                    continue
                if filter_false and value is False:
                    continue

                # 2. Custom kwargs filtering
                if value in ignore_rules.get(f.name, []):
                    continue

                parts.append(f"{f.name}={repr(value)}")

            return f"{self.__class__.__name__}({', '.join(parts)})"

        # Overwrite the default __repr__
        cls.__repr__ = custom_repr
        return cls

    # This allows the decorator to be used with or without parentheses
    if _cls is None:
        return decorator
    else:
        return decorator(_cls)


def concatenate_dict_values_recursively(specs) -> str:
    """Recursively concatenates dict values. Pass dict.values() iterator or some other iterator of
    strings and (nested) dicts."""
    result = ""
    for val in specs:
        if isinstance(val, str):
            result += val
        else:
            # assumes that val is dict
            result += concatenate_dict_values_recursively(val.values())
    return result


def concatenate_regex_results(name_list: list, strip=True) -> str:
    """Processes a list of regEx matches and returns the result.

    Example input:
        [[':RegExp', 'n'],
         [':RegExp', 'a'],
         [':RegExp', 'm'],
         [':RegExp', 'e']]
    """
    if strip:
        return "".join(character.strip() for (_, character) in name_list)
    return "".join(character for (_, character) in name_list)


def check_for_unhandled_keys(dct: dict, ignore_keys=(":Text", ":Whitespace")):
    if ignore_keys:
        if isinstance(ignore_keys, str):
            ignore_keys = {ignore_keys}
        else:
            ignore_keys = set(ignore_keys)
    else:
        ignore_keys = set()
    keys = ", ".join(repr(key) for key in dct.keys() if key not in ignore_keys)
    if keys:
        warn(f"Encountered unhandled keys: {keys!r}\n\t{dct}", UserWarning)


class LabelParseError(ValueError):
    """A form label that the grammar does not accept.

    Attributes:
        expression: The label as given.
        parsed_text: The text that the parser read, which is the label without spaces.
        errors: The DHParser errors.
    """

    def __init__(self, expression: str, parsed_text: str, errors: list):
        super().__init__(expression, parsed_text, errors)
        self.expression = expression
        self.parsed_text = parsed_text
        self.errors = errors

    def __str__(self) -> str:
        messages = [
            f"column {e.column}: {e.message}" if e.line == 1 else f"line {e.line}, column {e.column}: {e.message}"
            for e in self.errors
            if is_error(e.code)
        ]
        message = "; ".join(messages)
        if self.parsed_text != self.expression:
            message += f" (columns count in {self.parsed_text!r}, the label without spaces)"
        return message


def parse_expression(exp: str, remove_whitespace: bool = True) -> RootNode:
    """Parse a form label with the grammar.

    Raises:
        LabelParseError: If the parser reports an error.
    """
    parsed_text = exp.replace(" ", "") if remove_whitespace else exp
    T: Tuple[RootNode, list] = compile_snippet(parsed_text)
    result, errors = T
    if has_errors(errors, ERROR):
        raise LabelParseError(exp, parsed_text, errors)
    return result


def write_parse_log(exp: str, html_path: str | Path, remove_whitespace: bool = True) -> Path:
    """Write DHParser's parsing history of a form label to an HTML file.

    The file is the one that DHParser writes in debug mode. Its table lists every parser call with
    the position in the label, and its last rows show where the parse fails.

    Returns:
        The path of the HTML file.
    """
    parsed_text = exp.replace(" ", "") if remove_whitespace else exp
    grammar = lcma_standardGrammar()
    resume_notices_on(grammar)
    grammar(parsed_text)
    rows = [
        f"<h1>Parsing history of {html.escape(repr(parsed_text))}</h1>",
        "<table>",
        HistoryRecord.COLGROUP,
        HistoryRecord.HEADINGS,
        *(record.as_html_tr() for record in grammar.history__),
        "</table>",
    ]
    html_path = Path(html_path)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(
        HistoryRecord.HTML_LEAD_IN + "\n" + "\n".join(rows) + HistoryRecord.HTML_LEAD_OUT, encoding="utf-8"
    )
    return html_path


def parse_expression_as(exp, format):
    result = parse_expression(exp)
    return result.serialize(format)


def parse_expression_as_dict(exp: str) -> dict:
    json_str = parse_expression_as(exp, "jsondict")
    tree = json.loads(json_str)
    return tree


# ---------------------------------------------------------------------------
# Pretty-printing of reprs, formatted the way black formats a call
# ---------------------------------------------------------------------------

_CLOSERS = {"(": ")", "[": "]", "{": "}"}


def _parse_repr(text: str) -> list:
    """Split a repr into an item: a list of strings and groups ``(opener, items, closer)``.

    The items of a group are its comma-separated parts. A trailing comma, as in ``(x,)``,
    yields an empty last item. Quoted strings are kept whole.
    """
    pos = 0

    def parse_items(closer):
        nonlocal pos
        items = [[]]
        buffer = ""
        while pos < len(text):
            char = text[pos]
            if char in "'\"":
                end = pos + 1
                while end < len(text) and text[end] != char:
                    end += 2 if text[end] == "\\" else 1
                end += 1  # include the closing quote
                buffer += text[pos:end]
                pos = end
            elif char in _CLOSERS:
                if buffer:
                    items[-1].append(buffer)
                    buffer = ""
                pos += 1
                items[-1].append((char, parse_items(_CLOSERS[char]), _CLOSERS[char]))
            elif char == closer:
                pos += 1
                if buffer:
                    items[-1].append(buffer)
                return items
            elif char == "," and closer is not None:
                if buffer:
                    items[-1].append(buffer)
                    buffer = ""
                items.append([])
                pos += 1
                while pos < len(text) and text[pos] == " ":
                    pos += 1
            else:
                buffer += char
                pos += 1
        if closer is not None:
            raise ValueError("unbalanced brackets")
        if buffer:
            items[-1].append(buffer)
        return items

    (item,) = parse_items(None)
    return item


def _flat_group(group: tuple) -> str:
    opener, items, closer = group
    parts = [_flat_item(item) for item in items]
    if len(parts) > 1 and not parts[-1]:
        return opener + ", ".join(parts[:-1]) + "," + closer
    return opener + ", ".join(parts) + closer


def _flat_item(item: list) -> str:
    return "".join(segment if isinstance(segment, str) else _flat_group(segment) for segment in item)


def _format_item(item: list, indent: str, suffix: str, width: int) -> str:
    flat = _flat_item(item)
    if len(indent) + len(flat) + len(suffix) <= width:
        return flat
    groups = [i for i, segment in enumerate(item) if not isinstance(segment, str)]
    if not groups:
        return flat
    last = groups[-1]
    after_last = last + 1
    head, tail = _flat_item(item[:last]), _flat_item(item[after_last:])
    opener, items, closer = item[last]
    magic_trailing_comma = len(items) > 1 and not items[-1]
    items = [i for i in items if i]
    if not items:
        return flat
    inner_indent = indent + "    "
    inner = ", ".join(_flat_item(i) for i in items)
    if not magic_trailing_comma and len(inner_indent) + len(inner) <= width:
        return f"{head}{opener}\n{inner_indent}{inner}\n{indent}{closer}{tail}"
    lines = [inner_indent + _format_item(i, inner_indent, ",", width) + "," for i in items]
    return f"{head}{opener}\n" + "\n".join(lines) + f"\n{indent}{closer}{tail}"


def pretty_repr(obj, width: int = 120) -> str:
    """The repr of ``obj``, with line breaks and indentation the way black formats a nested call.

    A bracketed part that does not fit on its line is broken: its content goes on the next line,
    indented by four spaces, and if it still does not fit, each of its parts gets its own line with a
    trailing comma. The default width is the line length of the project's black configuration.
    """
    text = repr(obj)
    try:
        item = _parse_repr(text)
    except ValueError:
        return text
    if _flat_item(item) != text:
        return text
    return _format_item(item, "", "", width)
