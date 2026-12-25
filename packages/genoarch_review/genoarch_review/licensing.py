"""How an evidence item leaves the platform, by licence class (SL08 4.4): class D is id and link only, class C carries its CC BY-SA label.

A10 section 5 gives the four classes and says a class B resource must display its `attribution_req` string exactly; the item carries that string and
this module copies it without change. Class C's label text is the one SL08 4.4 names ("CC BY-SA").
"""

from __future__ import annotations

from typing import Any

from .models import S15Item

__all__ = ["CLASS_C_LABEL", "export_view", "attribution_lines"]

CLASS_C_LABEL = "CC BY-SA"


def export_view(item: S15Item) -> dict[str, Any]:
    """The item as it may leave: class D gives the key fields, the id (`item_key`) and the link only; every other class gives the value and label."""
    base: dict[str, Any] = {
        "item_key": item.key(),
        "stage": item.stage,
        "subject": item.subject,
        "predicate": item.predicate,
        "source": item.source,
        "licence_class": item.licence_class,
    }
    if item.licence_class == "D":
        base["link"] = item.link
        return base
    base["object"] = item.object_
    base["value"] = item.value
    base["label"] = item.label
    base["link"] = item.link
    if item.licence_class == "C":
        base["licence_label"] = CLASS_C_LABEL
    return base


def attribution_lines(items: tuple[S15Item, ...]) -> tuple[str, ...]:
    """The distinct attribution strings of the items, each exactly as the resource record gave it, in first-seen order."""
    seen: list[str] = []
    for item in items:
        if item.attribution is not None and item.attribution not in seen:
            seen.append(item.attribution)
    return tuple(seen)
