"""Unit tests for the image providers, the fallback order and the JPEG output (lib/lda/images.py, #372)."""

import json
from io import BytesIO

import pytest
from PIL import Image

from lda import images


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for variable in ("GEMINI_API_KEY", "OPENAI_API_KEY", "PIXABAY_API_KEY"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("LDA_HOME", str(tmp_path / "global"))
    (tmp_path / ".env").write_text("LIFERAY_HOST=https://demo.test\n", encoding="utf-8")
    (tmp_path / "liferay").mkdir()
    return tmp_path


def png(width, height, color=(200, 30, 30)):
    out = BytesIO()
    Image.new("RGB", (width, height), color).save(out, "PNG")
    return out.getvalue()


class Fake(images.Provider):
    def __init__(self, name, kind, result=None, error=None, configured=True):
        self.name, self.kind, self._result, self._error, self._configured = name, kind, result, error, configured
        self.calls = 0

    def configured(self):
        return self._configured

    def fetch(self, request):
        self.calls += 1
        if self._error:
            raise images.ProviderError(self._error)
        return images.Result(self._result, {"provider": self.name, "license": "test"})


def test_order_never_swaps_one_generator_for_another():
    configured = {"gemini": True, "openai": True, "pixabay": True, "openverse": True}
    assert images.order("gemini", configured) == ["gemini", "pixabay", "openverse"]
    assert images.order("openai", {**configured, "pixabay": False}) == ["openai", "openverse"]
    assert images.order("pixabay", configured) == ["pixabay", "openverse"]
    assert images.order("", configured) == ["pixabay", "openverse"]
    assert images.order("openverse", configured) == ["openverse", "pixabay"]


def test_fallback_to_stock_when_the_generator_fails(workspace):
    providers = {
        "gemini": Fake("gemini", "generator", error="HTTP 429: quota"),
        "openai": Fake("openai", "generator", result=png(10, 10)),
        "pixabay": Fake("pixabay", "stock", configured=False),
        "openverse": Fake("openverse", "stock", result=png(2000, 1500)),
    }
    request = images.Request("a hero", "office team", "16:9", "1K")
    record, failures = images.produce(request, "liferay/content/news/hero.jpg", "gemini", providers)
    assert record["provider"] == "openverse"
    assert failures == [("gemini", "HTTP 429: quota")]
    assert providers["openai"].calls == 0 and providers["pixabay"].calls == 0
    written = Image.open(workspace / "liferay/content/news/hero.jpg")
    assert written.format == "JPEG"
    assert written.size == (1600, 900)
    source = json.loads((workspace / "liferay/image-sources/content/news/hero.jpg.json").read_text(encoding="utf-8"))
    assert source["provider"] == "openverse" and source["width"] == 1600


def test_stock_needs_a_query(workspace):
    providers = {"openverse": Fake("openverse", "stock", result=png(100, 100))}
    record, failures = images.produce(images.Request("a prompt", ""), "liferay/x.jpg", "", providers)
    assert record is None
    assert failures == [("openverse", "no --query for a stock photo search")]


def test_crop_to_aspect_and_never_enlarge():
    data, size = images.to_jpeg(png(800, 800), "16:9", "1K")
    assert size == (800, 450)
    data, size = images.to_jpeg(png(3000, 1000), "1:1", "2K")
    assert size == (1000, 1000)
    data, size = images.to_jpeg(png(4000, 3000), "1:1", "1K")
    assert size == (1600, 1600)
    assert Image.open(BytesIO(data)).format == "JPEG"


@pytest.mark.parametrize("size", ["1K", "2K"])
@pytest.mark.parametrize("aspect", ["16:9", "1:1", "4:3", "3:2", "9:16", "21:9", "4:1", "1:8"])
def test_openai_sizes_follow_the_model_rules(aspect, size):
    width, height = (int(n) for n in images.openai_size(aspect, size).split("x"))
    assert width % 16 == 0 and height % 16 == 0
    assert 1 / 3 <= width / height <= 3
    assert width * height >= 655_360
    assert max(width, height) <= 3840


@pytest.mark.parametrize("size", ["1K", "2K"])
@pytest.mark.parametrize("aspect", ["16:9", "1:1", "4:3", "3:2", "9:16", "21:9"])
def test_openai_size_covers_the_target_size(aspect, size):
    """The generated image is at least as large as the final JPEG, so 2K is really 2K (#379: it was 1536 px)."""
    width, height = (int(n) for n in images.openai_size(aspect, size).split("x"))
    target_width, target_height = images.target_size(aspect, size)
    assert width >= target_width and height >= target_height
    assert max(width, height) == images.LONG_EDGE[size]


@pytest.mark.parametrize("aspect", ["16-9", "a:b", "0:1", ""])
def test_bad_aspect(aspect):
    with pytest.raises(ValueError):
        images.parse_aspect(aspect)


def test_placeholder_has_the_target_size():
    data, size = images.placeholder(["#0b5fff", "#003366"], "16:9", "1K")
    assert size == (1600, 900)
    assert Image.open(BytesIO(data)).getpixel((0, 0))[2] > 200


def test_errors_never_contain_the_key():
    raw = json.dumps({"error": {"message": "API key not valid: secret-123"}}).encode()
    assert "secret-123" not in images._error_text(400, raw, "secret-123")


def test_missing_key_is_reported_without_a_call(workspace):
    state, message = images.Gemini().check()
    assert state == "missing" and "GEMINI_API_KEY" in message
    assert images.Openverse().configured()
    assert not images.Pixabay().configured()


def test_source_path_mirrors_the_image_path(workspace):
    assert images.source_path("liferay/commerce/valves/bv-200.jpg").as_posix() == (
        "liferay/image-sources/commerce/valves/bv-200.jpg.json"
    )


def test_stock_results_smaller_than_the_minimum_are_skipped(monkeypatch):
    files = {"small": png(700, 394), "big1": png(1600, 1000), "big2": png(2000, 1200), "broken": b"<html>"}
    monkeypatch.setattr(images, "_http", lambda method, url, *a, **k: (200, files[url]))
    candidates = [(name, {"page": name}) for name in ("small", "broken", "big1", "big2")]
    assert images._usable(candidates, 1, "q", "16:9")[1] == {"page": "big1"}
    assert images._usable(candidates, 2, "q", "16:9")[1] == {"page": "big2"}
    with pytest.raises(images.ProviderError, match="2 smaller than"):
        images._usable(candidates, 3, "q", "16:9")


def test_size_is_checked_after_the_crop():
    assert images.cropped_edge((683, 1024), "1:1") == 683
    assert images.cropped_edge((4000, 3000), "16:9") == 4000
    assert images.cropped_edge((1000, 3000), "16:9") == 1000


def test_tall_images_keep_the_top():
    image = Image.new("RGB", (400, 1000), (0, 0, 0))
    for y in range(0, 200):
        for x in range(400):
            image.putpixel((x, y), (255, 255, 255))
    out = BytesIO()
    image.save(out, "PNG")
    data, size = images.to_jpeg(out.getvalue(), "1:1", "1K")
    assert size == (400, 400)
    assert Image.open(BytesIO(data)).getpixel((200, 10))[0] > 200  # the white top survives the crop


def test_provider_key_from_the_system_environment(workspace, monkeypatch):
    monkeypatch.setenv("PIXABAY_API_KEY", "pixabay-from-system")
    assert images.Pixabay().configured()
    assert images.Pixabay().key_origin() == "system environment"


def openai_answers(monkeypatch, generations):
    """Fakes the OpenAI API: the model exists, and the image request answers `generations` (status, body)."""
    calls = []

    def fake(method, url, headers=None, body=None, timeout=None):
        calls.append((method, url, body))
        if url.endswith("/images/generations"):
            return generations
        return 200, b'{"id": "gpt-image-2.5-sunburst"}'

    monkeypatch.setattr(images, "_http", fake)
    return calls


def test_openai_check_reports_an_account_without_credit(workspace, monkeypatch):
    """#379: listing a model works without credit; the free probe with an invalid size answers 429."""
    (workspace / ".env").write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")
    calls = openai_answers(monkeypatch, (429, b'{"error": {"message": "You have no credits remaining."}}'))
    state, message = images.PROVIDERS["openai"].check()
    assert state == "failed"
    assert "no credit" in message and "You have no credits remaining." in message
    # The probe never asks for an image OpenAI could generate.
    assert calls[-1][2]["size"] == "1x1"


@pytest.mark.parametrize(
    "generations",
    [
        (400, b'{"error": {"message": "Invalid size \'1x1\'."}}'),  # the answer with credit
        (200, b"{}"),  # anything unexpected leaves the check as it was without the probe
        (0, b"timed out"),
    ],
)
def test_openai_check_passes_with_credit(workspace, monkeypatch, generations):
    (workspace / ".env").write_text("OPENAI_API_KEY=sk-test\n", encoding="utf-8")
    openai_answers(monkeypatch, generations)
    assert images.PROVIDERS["openai"].check()[0] == "ok"
