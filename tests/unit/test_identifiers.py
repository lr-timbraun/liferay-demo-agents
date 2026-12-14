"""Unit tests for the collision checks of code that uploads files at run time (#60)."""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))

from lda import custom_elements, identifiers  # noqa: E402

GUIDE = ROOT / "skills/api-usage/references/API_USAGE_GUIDE.md"


def warnings(code):
    return identifiers.upload_warnings({"src/Upload.jsx": code})


def test_original_file_name_warns():
    # Answered 409 on the second upload in the browser on 2026.Q4.3.
    found = warnings("const form = new FormData();\nform.append('file', file);\n")
    assert len(found) == 1
    assert found[0].startswith("src/Upload.jsx:2: uploads the file under the user's own file name")


def test_file_name_spelled_out_warns():
    assert len(warnings('form.append("file", upload.file, upload.file.name);')) == 1


def test_fixed_title_warns():
    found = warnings("form.append('document', JSON.stringify({viewableBy: 'Members', title: 'Receipt'}));")
    assert len(found) == 1 and "same title" in found[0]


def test_unique_name_and_no_title_pass():
    code = """
    const id = crypto.randomUUID();
    form.append('document', JSON.stringify({viewableBy: 'Members'}));
    form.append('file', file, `${id}-${file.name}`);
    """
    assert warnings(code) == []


def test_title_from_a_template_passes():
    assert warnings("form.append('document', JSON.stringify({title: `${file.name} (${erc})`}));") == []


def test_other_form_parts_pass():
    assert warnings("form.append('comment', text);\nform.append('fileName', name);") == []


def test_the_guide_example_passes():
    blocks = re.findall(r"```js\n(.*?)```", GUIDE.read_text(encoding="utf-8"), re.S)
    upload = next(b for b in blocks if "FormData" in b)
    assert warnings(upload) == []


def test_custom_element_sources_are_checked(tmp_path):
    src = tmp_path / "src" / "components"
    src.mkdir(parents=True)
    (src / "Upload.jsx").write_text("form.append('file', file);\n", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("form.append('file', file);\n", encoding="utf-8")
    found = custom_elements.upload_warnings(tmp_path)
    assert len(found) == 1 and found[0].startswith("src/components/Upload.jsx:1:")


def test_comments_are_ignored_but_urls_are_not():
    assert warnings("// never form.append('file', file)\n") == []
    found = warnings("fetch('https://x/o/documents');\nform.append('file', file); // TODO\n")
    assert len(found) == 1 and found[0].startswith("src/Upload.jsx:2:")


def test_argument_with_calls_warns():
    assert len(warnings("form.append('file', fragmentElement.querySelector('input').files[0]);")) == 1
    assert (
        len(
            warnings(
                "form.append('file', el.querySelector('input').files[0], el.querySelector('input').files[0].name);"
            )
        )
        == 1
    )
    assert warnings("form.append('file', pick(input), `${uuid()}-${name(input)}`);") == []
