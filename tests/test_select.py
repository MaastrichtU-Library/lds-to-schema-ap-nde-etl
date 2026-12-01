from __future__ import annotations

from lds2apnde.select import select_items

from .conftest import API


def test_only_book_items_selected(source, config):
    selected = select_items(source, config)
    # Book items only: not license item 2214 (CC-License template), not the item set that uses the
    # Book template (900005), not the schema:Book item with another template (900004).
    assert [item.uri.removeprefix(API) for item in selected] == [
        "items/6343",
        "items/101000",
        "items/900001",
        "items/900002",
        "items/900003",
    ]
    assert all(item.template.label == "Book" for item in selected)
    assert selected[0].omeka_id == "6343"
