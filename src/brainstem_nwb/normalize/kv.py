"""
Custom fields and repository links (``repository_links_json``).

A record carries two sorts of custom field. Its *free-form fields* are keys and values defined nowhere
(``free_form_fields``; ``extra_content_json`` in export format 2.x). Since export format 3.0 it can also hold
values of *extra fields*: each value is a record of its own that names its definition (``stem.extrafield``),
which gives the value a label, a type and, for numbers, a unit.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

# The order in which the server reads the value columns of an extra field value; exactly one is set.
_VALUE_COLUMNS = ("value_integer", "value_number", "value_boolean", "value_date", "value_text")


@dataclass(frozen=True)
class CustomField:
    """One custom value of a record: a free-form field, or the value of an extra field (``definition`` set)."""

    key: str
    value: str
    label: str | None = None
    unit: str | None = None
    value_type: str | None = None
    definition: str | None = None  # id of the extra field; None for a free-form field

    @property
    def name(self) -> str:
        """``key`` for a free-form field, ``Label (key)`` for an extra field."""
        if self.definition is None:
            return self.key
        if self.label and self.key:
            return f"{self.label} ({self.key})"
        return self.label or self.key or f"extra field {self.definition}"

    @property
    def value_with_unit(self) -> str:
        return f"{self.value} {self.unit}" if self.unit and self.value != "" else self.value

    def text(self) -> str:
        """``key: value`` for a free-form field, ``Label (key): value unit`` for an extra field."""
        return f"{self.name}: {self.value_with_unit}"

    def as_dict(self) -> dict[str, str]:
        """For the manifest: ``key`` and ``value``, and for an extra field what its definition says."""
        out = {"key": self.key, "value": self.value}
        for name in ("label", "unit", "value_type", "definition"):
            if getattr(self, name):
                out[name] = str(getattr(self, name))
        return out


def free_form_fields(raw: Any) -> list[CustomField]:
    """The free-form fields of a record (``free_form_fields``), in their stored order."""
    return [CustomField(key=key, value=value) for key, value in key_values(raw)]


def stored_value(fields: Mapping[str, Any]) -> Any:
    """
    The value of an extra field value record: the one value column that is set, else None.

    A whole number of the type Number is given as the server shows it: 4, not the 4.0 it is stored as.
    """
    for column in _VALUE_COLUMNS:
        value = fields.get(column)
        if value is None:
            continue
        if column == "value_number" and isinstance(value, float) and value.is_integer():
            return int(value)
        return value
    return None


def extra_field_value(value: Mapping[str, Any], definition: Mapping[str, Any] | None,
                      definition_id: str) -> CustomField:
    """
    One extra field value joined with its definition: key, label, unit and type come from the definition,
    the value from the column of its type. Without the definition only the value and the definition's id
    are known.
    """
    text = _text(stored_value(value))
    if definition is None:
        return CustomField(key="", value=text, definition=definition_id)
    return CustomField(
        key=str(definition.get("key") or ""), value=text, label=str(definition.get("label") or "") or None,
        unit=str(definition.get("unit") or "") or None, value_type=str(definition.get("value_type") or "") or None,
        definition=definition_id,
    )


def key_values(raw: Any) -> list[tuple[str, str]]:
    """
    Normalize free-form fields to ``(key, value)`` pairs in their stored order.

    BrainSTEM stores a dict of keys and values; a list of ``{"key", "value"}`` objects, the shape of the
    form that edits them, is read as well. Values that are not strings are written as compact JSON.
    """
    pairs: list[tuple[str, str]] = []
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        items = []
        for item in raw:
            if isinstance(item, dict) and "key" in item:
                items.append((item.get("key"), item.get("value")))
    else:
        return pairs
    for key, value in items:
        if key in (None, ""):
            continue
        pairs.append((str(key), _text(value)))
    return pairs


def repository_links(raw: Any) -> list[tuple[str, str]]:
    """Normalize repository links to ``(repository, url)`` pairs, skipping entries without a URL."""
    links: list[tuple[str, str]] = []
    if not isinstance(raw, list):
        return links
    for item in raw:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        if not url:
            continue
        links.append((str(item.get("repository") or "unspecified"), str(url)))
    return links


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
