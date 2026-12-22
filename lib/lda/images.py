"""Image sources for demo assets: AI generation (Gemini, OpenAI) and license-free stock photos (Pixabay, Openverse).

Every provider takes the same request and returns raw image bytes plus a source record; `produce` then crops the
image to the requested aspect ratio, resizes it and writes a compressed JPEG. The provider comes from the workspace
setting `images.provider` (lda.settings); keys come from .env. Checks never generate anything: they list models, send
an image request OpenAI rejects for its size (to see whether there is credit) or run one search, so they cost nothing.
"""

import base64
import json
import math
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from lda import settings

USER_AGENT = "LDA-image-script/1.0 (+https://github.com/lr-timbraun/liferay-demo-agents)"
TIMEOUT = 120
GENERATORS = ["gemini", "openai"]
STOCK = ["pixabay", "openverse"]
# Long edge of the final JPEG per size.
LONG_EDGE = {"1K": 1600, "2K": 2400}
JPEG_QUALITY = 82
# Stock photos: the smallest acceptable long edge, and how many search results to download at most.
MIN_STOCK_EDGE = 800
MAX_STOCK_DOWNLOADS = 8
SOURCES_DIR = Path("liferay/image-sources")
GEMINI_ASPECTS = {"1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9"}


class ProviderError(Exception):
    """A provider could not deliver an image; the message says why (never contains a key)."""


@dataclass
class Request:
    prompt: str  # what to show, for generators
    query: str  # search words, for stock photos
    aspect: str = "16:9"
    size: str = "1K"
    pick: int = 1  # which stock search result to use, 1 = best


@dataclass
class Result:
    data: bytes
    source: dict = field(default_factory=dict)


def parse_aspect(aspect):
    """ "16:9" -> (16, 9); raises ValueError for anything else."""
    try:
        width, height = (int(part) for part in str(aspect).split(":"))
    except ValueError:
        raise ValueError(f"aspect ratio '{aspect}' is not W:H, e.g. 16:9") from None  # builder-only
    if width <= 0 or height <= 0:
        raise ValueError(f"aspect ratio '{aspect}' is not W:H, e.g. 16:9")  # builder-only
    return width, height


def target_size(aspect, size):
    """The final (width, height) for an aspect ratio and a size: the long edge from LONG_EDGE."""
    width, height = parse_aspect(aspect)
    edge = LONG_EDGE[size]
    if width >= height:
        return edge, round(edge * height / width)
    return round(edge * width / height), edge


def openai_size(aspect, size="1K"):
    """A WIDTHxHEIGHT the GPT image models accept for an aspect ratio: both edges divisible by 16, the ratio between
    1:3 and 3:1, at least 655,360 pixels, the long edge at most 3840 (checked against the API in #379). The long edge
    is the one of the final JPEG (LONG_EDGE); the short edge is rounded up, so the image covers the target size and
    `to_jpeg` only crops it, never enlarges."""
    width, height = parse_aspect(aspect)
    edge = min(3840, LONG_EDGE[size])
    ratio = max(1 / 3, min(3, width / height))
    if ratio >= 1:
        w, h = edge, edge / ratio
    else:
        w, h = edge * ratio, edge
    w, h = max(16, math.ceil(w / 16) * 16), max(16, math.ceil(h / 16) * 16)
    while w * h < 655_360:
        w, h = w + 16 * (w >= h), h + 16 * (h > w)
    return f"{w}x{h}"


# --- HTTP -------------------------------------------------------------------------------------------------------


def _http(method, url, headers=None, body=None, timeout=TIMEOUT):
    """(status, bytes). Network errors become status 0 with the reason as bytes."""
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        url, data=data, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})}
    )
    if data is not None:
        request.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context()) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return 0, str(getattr(error, "reason", error)).encode()


def _json(raw):
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def _error_text(status, raw, key=""):
    """A short reason for a failed call, with the key removed in case a provider echoes it."""
    body = _json(raw)
    message = ""
    if isinstance(body, dict):
        error = body.get("error")
        message = (error.get("message") if isinstance(error, dict) else error) or body.get("message") or ""
    if not message:
        message = raw.decode("utf-8", "replace")[:200] if isinstance(raw, bytes) else str(raw)[:200]
    message = " ".join(str(message).split())
    if key:
        message = message.replace(key, "<key>")
    return f"HTTP {status}: {message}" if status else f"no connection: {message}"


# --- providers --------------------------------------------------------------------------------------------------


class Provider:
    name = ""
    kind = ""  # generator | stock
    key_setting = ""  # registry key of its API key, "" when it needs none

    def key(self):
        """The API key from .env, or from the system environment when .env has none."""
        setting = settings.find(self.key_setting) if self.key_setting else None
        return settings.secret_value(setting)[0] if setting else ""

    def key_origin(self):
        setting = settings.find(self.key_setting) if self.key_setting else None
        return settings.secret_value(setting)[1] if setting else ""

    def key_variable(self):
        setting = settings.find(self.key_setting) if self.key_setting else None
        return setting.variable if setting else ""

    def configured(self):
        return not self.key_setting or bool(self.key())

    def check(self, model=None):
        """("ok" | "missing" | "failed", message). Costs nothing. `model`: check this model instead of the set one."""
        raise NotImplementedError

    def fetch(self, request):
        """A Result for the request, or ProviderError."""
        raise NotImplementedError


class Gemini(Provider):
    name, kind, key_setting = "gemini", "generator", "images.gemini-key"
    base = "https://generativelanguage.googleapis.com/v1beta"

    def model(self):
        return settings.workspace_value("images.gemini-model")

    def check(self, model=None):
        model = model or self.model()
        if not self.key():
            return (
                "missing",
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment",
            )
        status, raw = _http("GET", f"{self.base}/models?pageSize=1000", {"x-goog-api-key": self.key()}, timeout=30)
        if status != 200:
            return "failed", f"key rejected or API unreachable ({_error_text(status, raw, self.key())})"
        models = {m.get("name", "").split("/")[-1] for m in _json(raw).get("models", [])}
        if model not in models:
            return "failed", f"model {model} is not available to this key (setting images.gemini-model)"
        return "ok", f"key from {self.key_origin()} works, model {model}"

    def fetch(self, request):
        if not self.key():
            raise ProviderError(
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment"
            )  # builder-only
        image_config = {"imageSize": request.size}
        if request.aspect in GEMINI_ASPECTS:
            image_config["aspectRatio"] = request.aspect
        body = {
            "contents": [{"parts": [{"text": request.prompt}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"], "imageConfig": image_config},
        }
        url = f"{self.base}/models/{self.model()}:generateContent"
        status, raw = _http("POST", url, {"x-goog-api-key": self.key()}, body)
        if status != 200:
            raise ProviderError(_error_text(status, raw, self.key()))
        for candidate in _json(raw).get("candidates", []):
            for part in (candidate.get("content") or {}).get("parts", []):
                inline = part.get("inlineData") or {}
                if inline.get("data") and not part.get("thought"):
                    return Result(
                        base64.b64decode(inline["data"]),
                        {
                            "provider": self.name,
                            "model": self.model(),
                            "prompt": request.prompt,
                            "license": "generated",
                        },
                    )
        reason = _json(raw).get("promptFeedback", {}).get("blockReason") or "the answer held no image"
        raise ProviderError(f"no image: {reason}")  # builder-only


class OpenAI(Provider):
    name, kind, key_setting = "openai", "generator", "images.openai-key"
    base = "https://api.openai.com/v1"

    def model(self):
        return settings.workspace_value("images.openai-model")

    def check(self, model=None):
        model = model or self.model()
        if not self.key():
            return (
                "missing",
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment",
            )
        status, raw = _http("GET", f"{self.base}/models/{model}", self._auth(), timeout=30)
        if status == 404:
            return "failed", f"model {model} is not available to this key (setting images.openai-model)"
        if status != 200:
            return "failed", f"key rejected or API unreachable ({_error_text(status, raw, self.key())})"
        # Listing a model works without credit. An image request with an invalid size costs nothing either way, and
        # OpenAI checks credit before the size: 429 without credit, 400 for the size with credit (seen live in #379).
        # Any other answer leaves the result "ok", as without this probe.
        status, raw = _http("POST", f"{self.base}/images/generations", self._auth(), self._probe(model), timeout=30)
        if status == 429:
            return "failed", f"no credit or rate limit ({_error_text(status, raw, self.key())})"
        return "ok", f"key from {self.key_origin()} works, model {model}"

    @staticmethod
    def _probe(model):
        """An image request OpenAI rejects without generating anything: the size is not divisible by 16."""
        return {"model": model, "prompt": "credit check", "size": "1x1", "n": 1}

    def _auth(self):
        return {"Authorization": f"Bearer {self.key()}"}

    def fetch(self, request):
        if not self.key():
            raise ProviderError(
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment"
            )  # builder-only
        body = {
            "model": self.model(),
            "prompt": request.prompt,
            "size": openai_size(request.aspect, request.size),
            "quality": "high" if request.size == "2K" else "medium",
            "output_format": "jpeg",
            "n": 1,
        }
        status, raw = _http("POST", f"{self.base}/images/generations", self._auth(), body)
        if status != 200:
            raise ProviderError(_error_text(status, raw, self.key()))
        data = (_json(raw).get("data") or [{}])[0].get("b64_json")
        if not data:
            raise ProviderError("no image: the answer held no b64_json")  # builder-only
        return Result(
            base64.b64decode(data),
            {"provider": self.name, "model": self.model(), "prompt": request.prompt, "license": "generated"},
        )


def _orientation(aspect):
    width, height = parse_aspect(aspect)
    return "square" if width == height else ("wide" if width > height else "tall")


def _orientation_of(hit):
    """The orientation of a search result from its width and height, "" when they are unknown."""
    width, height = hit.get("width") or 0, hit.get("height") or 0
    if not width or not height:
        return ""
    return "square" if abs(width - height) <= 0.05 * max(width, height) else ("wide" if width > height else "tall")


def cropped_edge(size, aspect):
    """The long edge of an image of `size` (width, height) after cropping it to the aspect ratio."""
    width, height = parse_aspect(aspect)
    wanted = width / height
    w, h = size
    w, h = (h * wanted, h) if w / h > wanted else (w, w / wanted)
    return round(max(w, h))


def _long_edge(data, aspect):
    """The long edge in pixels of downloaded image bytes once cropped to the aspect ratio, 0 for no image."""
    from PIL import Image

    try:
        with Image.open(BytesIO(data)) as image:
            return cropped_edge(image.size, aspect)
    except OSError:
        return 0


def _usable(candidates, pick, query, aspect):
    """Downloads stock search results in order and returns the `pick`-th one that is an image with a long edge of at
    least MIN_STOCK_EDGE: (bytes, source). Search results often link reduced copies, so the size is checked on the
    downloaded file, after the crop to the aspect ratio. Tries at most MAX_STOCK_DOWNLOADS files."""
    found, small, tried = 0, 0, 0
    for url, source in candidates:
        if tried >= MAX_STOCK_DOWNLOADS:
            break
        tried += 1
        status, data = _http("GET", url)
        if status != 200:
            continue
        if _long_edge(data, aspect) < MIN_STOCK_EDGE:
            small += 1
            continue
        found += 1
        if found == pick:
            return data, source
    raise ProviderError(  # builder-only
        f"no usable result {pick} for '{query}' ({tried} downloaded, {small} smaller than {MIN_STOCK_EDGE} px "
        f"once cropped to {aspect}): "
        "try other search words"
    )


class Pixabay(Provider):
    """Pixabay Content License: free to use without attribution; images are downloaded, never hotlinked."""

    name, kind, key_setting = "pixabay", "stock", "images.pixabay-key"
    base = "https://pixabay.com/api/"

    def _search(self, query, aspect, per_page=20, timeout=TIMEOUT):
        orientation = {"wide": "horizontal", "tall": "vertical"}.get(_orientation(aspect), "all")
        params = {
            "key": self.key(),
            "q": query[:100],
            "image_type": "photo",
            "orientation": orientation,
            "safesearch": "true",
            "per_page": per_page,
        }
        return _http("GET", f"{self.base}?{urllib.parse.urlencode(params)}", timeout=timeout)

    def check(self, model=None):
        if not self.key():
            return (
                "missing",
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment",
            )
        status, raw = self._search("office", "16:9", per_page=3, timeout=30)
        if status != 200:
            return "failed", f"key rejected or API unreachable ({_error_text(status, raw, self.key())})"
        return "ok", f"key from {self.key_origin()} works"

    def fetch(self, request):
        if not self.key():
            raise ProviderError(
                f"no key: add {self.key_variable()} to .env, the global settings file or the system environment"
            )  # builder-only
        status, raw = self._search(request.query, request.aspect)
        if status != 200:
            raise ProviderError(_error_text(status, raw, self.key()))
        candidates = [
            (
                hit["largeImageURL"],
                {
                    "provider": self.name,
                    "query": request.query,
                    "page": hit.get("pageURL", ""),
                    "creator": hit.get("user", ""),
                    "license": "Pixabay Content License (no attribution required)",
                },
            )
            for hit in _json(raw).get("hits", [])
        ]
        return Result(*_usable(candidates, request.pick, request.query, request.aspect))


class Openverse(Provider):
    """Openverse, restricted to CC0 and public domain: no attribution needed. No key; 100 requests a minute."""

    name, kind, key_setting = "openverse", "stock", ""
    base = "https://api.openverse.org/v1/images/"

    def _search(self, query, aspect, page_size=20, timeout=TIMEOUT):
        params = {
            "q": query[:200],
            "license": "cc0,pdm",
            "page_size": page_size,
        }
        return _http("GET", f"{self.base}?{urllib.parse.urlencode(params)}", timeout=timeout)

    def check(self, model=None):
        status, raw = self._search("office", "16:9", page_size=1, timeout=30)
        if status != 200:
            return "failed", f"search unreachable ({_error_text(status, raw)})"
        return "ok", "no key needed (CC0 and public domain photos only)"

    def fetch(self, request):
        status, raw = self._search(request.query, request.aspect)
        if status != 200:
            raise ProviderError(_error_text(status, raw))
        candidates = []
        for hit in _json(raw).get("results", []):
            # Illustrations and cut-outs (PNG with transparency) are no photos; many results have no category at all.
            if hit.get("mature") or hit.get("category") not in (None, "photograph"):
                continue
            if (hit.get("filetype") or "").lower() in ("png", "svg", "gif"):
                continue
            version = hit.get("license_version", "")
            license_name = "public domain" if hit.get("license") == "pdm" else f"CC0 {version}".strip()
            source = {
                "provider": self.name,
                "query": request.query,
                "page": hit.get("foreign_landing_url", ""),
                "creator": hit.get("creator") or "",
                "license": f"{license_name} (no attribution required)",
            }
            candidates.append((hit["url"], source, _orientation_of(hit) == _orientation(request.aspect)))
        # The search does not filter by aspect ratio (too few results would be left); the image is cropped anyway,
        # and results whose orientation already matches come first.
        candidates.sort(key=lambda candidate: not candidate[2])
        candidates = [(url, source) for url, source, _ in candidates]
        return Result(*_usable(candidates, request.pick, request.query, request.aspect))


PROVIDERS = {provider.name: provider for provider in (Gemini(), OpenAI(), Pixabay(), Openverse())}


def check_all():
    """{name: (state, message)} for every provider."""
    return {name: provider.check() for name, provider in PROVIDERS.items()}


def chosen():
    """The provider name from the workspace or the global settings, or "" when none is chosen."""
    return settings.choice("images.provider")[0]


def order(primary, configured=None):
    """The providers to try, in order: the chosen one, then stock photos (Pixabay when it has a key, then Openverse).
    A generator is never tried in place of another generator: each one costs money, and the user chose one."""
    configured = configured if configured is not None else {n: p.configured() for n, p in PROVIDERS.items()}
    names = [primary] if primary in PROVIDERS else []
    for stock in STOCK:
        if stock not in names and configured.get(stock):
            names.append(stock)
    return names


# --- output -----------------------------------------------------------------------------------------------------


def to_jpeg(data, aspect, size):
    """Crops the image to the aspect ratio (centered), shrinks it to the target size (never enlarges) and returns
    compressed JPEG bytes and the final (width, height)."""
    from PIL import Image  # Pillow; `--check` says how to install it when it is missing

    image = Image.open(BytesIO(data))
    image = image.convert("RGB")
    width, height = parse_aspect(aspect)
    current = image.width / image.height
    wanted = width / height
    if current > wanted:  # too wide: cut the sides
        new_width = round(image.height * wanted)
        left = (image.width - new_width) // 2
        image = image.crop((left, 0, left + new_width, image.height))
    elif current < wanted:  # too tall: cut mostly from the bottom, where faces and heads rarely are
        new_height = round(image.width / wanted)
        top = (image.height - new_height) // 4
        image = image.crop((0, top, image.width, top + new_height))
    target = target_size(aspect, size)
    if image.width > target[0]:
        image = image.resize(target, Image.LANCZOS)
    out = BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True, progressive=True)
    return out.getvalue(), image.size


def placeholder(colors, aspect, size):
    """A diagonal gradient between two colors (#rrggbb), without text, as JPEG bytes: for decorative slots only."""
    from PIL import Image

    width, height = target_size(aspect, size)
    start, end = (tuple(int(c.lstrip("#")[i : i + 2], 16) for i in (0, 2, 4)) for c in colors)
    small = Image.new("RGB", (64, 64))
    for x in range(64):
        for y in range(64):
            t = (x + y) / 126
            small.putpixel((x, y), tuple(round(s + (e - s) * t) for s, e in zip(start, end, strict=True)))
    image = small.resize((width, height), Image.BICUBIC)
    out = BytesIO()
    image.save(out, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return out.getvalue(), image.size


def source_path(image_path):
    """Where the source record of an image goes: liferay/image-sources/<image path relative to liferay/>.json."""
    path = Path(image_path)
    try:
        relative = path.resolve().relative_to(Path("liferay").resolve())
    except ValueError:
        relative = Path(*[p for p in path.parts if p not in ("..", "/", "\\") and not p.endswith(":")])
    return SOURCES_DIR / relative.parent / (relative.name + ".json")


def produce(request, out, primary, providers=None):
    """Fetches the image from the first provider in the fallback order that delivers, writes it as JPEG to `out` and
    its source record. Returns (source record, [(provider, error)] of the providers that failed before)."""
    providers = providers or PROVIDERS
    configured = {name: provider.configured() for name, provider in providers.items()}
    failures = []
    for name in order(primary, configured):
        provider = providers[name]
        if provider.kind == "stock" and not request.query:
            failures.append((name, "no --query for a stock photo search"))
            continue
        if provider.kind == "generator" and not request.prompt:
            failures.append((name, "no --prompt for image generation"))
            continue
        try:
            result = provider.fetch(request)
            jpeg, (width, height) = to_jpeg(result.data, request.aspect, request.size)
        except ProviderError as error:
            failures.append((name, str(error)))
            continue
        except OSError as error:  # Pillow cannot read what came back
            failures.append((name, f"not an image ({error})"))
            continue
        out = Path(out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(jpeg)
        record = {**result.source, "file": out.as_posix(), "width": width, "height": height}
        record_path = source_path(out)
        record_path.parent.mkdir(parents=True, exist_ok=True)
        record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        return record, failures
    return None, failures
