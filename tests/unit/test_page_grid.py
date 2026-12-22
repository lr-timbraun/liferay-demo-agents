"""Unit tests for Grid module sizes in page_assembly_api.py (#478).

Liferay stores a grid module without a size as full width, so the script sends each module without
'size' its share of the row for every viewport 'columnsPerRow' names.
"""

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    "page_assembly_api", ROOT / "skills/page-creation/scripts/page_assembly_api.py"
)
api = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(api)


def text(n):
    return {"id": f"text-{n}", "fragment": "BASIC_COMPONENT-paragraph", "editables": {"element-text": "<p>x</p>"}}


def module_sizes(grid):
    layout = {
        "site": "ACME_SITE",
        "page": "acme-page",
        "masterPage": "acme-master",
        "name": "Page",
        "friendlyUrl": "/benefits",
        "elements": [grid],
    }
    assembler = api.Assembler(layout, None)
    body = assembler.build()
    assert assembler.errors == []
    [element] = body["pageSpecifications"][0]["pageExperiences"][0]["pageElements"]
    return [
        {
            v["id"]: v["moduleViewportDefinition"]["size"]
            for v in module["pageElementDefinition"].get("moduleViewports", [])
        }
        for module in element["pageElements"]
    ]


def grid(count, **keys):
    return {"id": "row", "type": "Grid", "modules": [{"elements": [text(i)]} for i in range(count)], **keys}


def test_modules_without_size_share_the_row_of_each_viewport():
    sizes = module_sizes(grid(2, columnsPerRow={"Desktop": 2, "PortraitMobile": 1}))
    assert sizes == [{"Desktop": 6, "PortraitMobile": 12}] * 2


def test_without_columns_per_row_the_modules_share_one_desktop_row():
    assert module_sizes(grid(3)) == [{"Desktop": 4}] * 3


def test_a_number_sets_the_desktop_row():
    assert module_sizes(grid(4, columnsPerRow=2)) == [{"Desktop": 6}] * 4


def test_the_last_modules_of_a_row_take_the_rest_when_twelve_does_not_divide():
    assert [s["Desktop"] for s in module_sizes(grid(5))] == [2, 2, 2, 3, 3]
    assert [s["Desktop"] for s in module_sizes(grid(7, columnsPerRow=5))] == [2, 2, 2, 3, 3, 2, 2]


def test_a_module_with_its_own_size_keeps_it():
    row = grid(2, columnsPerRow=2)
    row["modules"][0]["size"] = {"Desktop": 8, "PortraitMobile": 12}
    row["modules"][1]["size"] = 4
    assert module_sizes(row) == [{"Desktop": 8, "PortraitMobile": 12}, {"Desktop": 4}]


@pytest.mark.parametrize("per_row, expected", [(1, [12]), (2, [6, 6]), (3, [4, 4, 4]), (4, [3] * 4), (6, [2] * 6)])
def test_every_full_row_adds_up_to_twelve(per_row, expected):
    assert [api.share_of_row(per_row, i) for i in range(per_row)] == expected
