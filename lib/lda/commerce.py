"""A commerce channel's payment methods, shared by deploy_catalog.py and deploy_microservice.py.

The headless commerce APIs have no endpoint for a channel's payment methods (CommercePaymentMethodGroupRel), so these
calls use JSON-WS, the only API that reads and writes them (checked on 2026.Q4.3).

deploy_microservice.py needs them because of a Liferay bug: when a payment integration client extension
(commercePaymentIntegration) is deactivated, on every shutdown and every redeploy, FunctionCommercePaymentIntegration
deletes the payment method with its key from every channel. Liferay comes back without it, and the catalog file that
listed it is the only record of how it was set up (restore_payment_methods). Tracked in #393 (Upstream: Liferay).
"""

import json
from pathlib import Path
from typing import NamedTuple

from lda.languages import language_id
from lda.rest import error_text, quote

CHANNEL = "/o/headless-commerce-admin-channel/v1.0"


class CommerceError(Exception):
    pass


def channel_group_id(liferay, channel_id):
    """The site group of a commerce channel, which holds its payment methods."""
    status, channel = liferay.request(
        "GET", f"/api/jsonws/commerce.commercechannel/get-commerce-channel?commerceChannelId={channel_id}"
    )
    if status != 200 or not isinstance(channel, dict):
        raise CommerceError(
            f"reading channel {channel_id} failed (HTTP {status}): {error_text(channel)}"
        )  # builder-only
    status, group = liferay.jsonws("group/get-group", companyId=channel["companyId"], groupKey=str(channel_id))
    if status != 200 or not isinstance(group, dict):
        raise CommerceError(
            f"reading the group of channel {channel_id} failed (HTTP {status}): {error_text(group)}"
        )  # builder-only
    return int(group["groupId"])


def payment_methods(liferay, group_id):
    """The channel's payment methods by their key (paymentIntegrationKey)."""
    status, data = liferay.jsonws(
        "commerce.commercepaymentmethodgrouprel/get-commerce-payment-method-group-rels", groupId=group_id
    )
    if status != 200 or not isinstance(data, list):
        raise CommerceError(
            f"reading the payment methods of the channel failed (HTTP {status}): {error_text(data)}"
        )  # builder-only
    return {m["paymentIntegrationKey"]: m for m in data}


def save_payment_methods(liferay, group_id, methods, default_language):
    """Adds or updates each catalog-file payment method ({engine, name, description, active, priority})."""
    present = payment_methods(liferay, group_id)

    def i18n(value):
        if isinstance(value, dict):
            return {language_id(k): v for k, v in value.items()}
        return {language_id(default_language): value or ""}

    for method in methods:
        engine = method["engine"]
        form = {
            "nameMap": json.dumps(i18n(method["name"])),
            "descriptionMap": json.dumps(i18n(method.get("description") or "")),
            "active": str(method.get("active", True)).lower(),
            "-imageFile": "",
            "priority": str(method.get("priority", 0)),
        }
        if engine in present:
            form["commercePaymentMethodGroupRelId"] = present[engine]["commercePaymentMethodGroupRelId"]
            action = "update-commerce-payment-method-group-rel"
        else:
            form.update({"groupId": group_id, "paymentIntegrationKey": engine, "typeSettings": ""})
            action = "add-commerce-payment-method-group-rel"
        status, data = liferay.request(
            "POST", f"/api/jsonws/commerce.commercepaymentmethodgrouprel/{action}", form=form
        )
        if status != 200 or not isinstance(data, dict):
            raise CommerceError(
                f"saving payment method '{engine}' failed (HTTP {status}): {error_text(data)}"
            )  # builder-only


def catalog_payment_methods(workspace, keys):
    """(catalog file, channel ERC, default language, methods) for each catalog file under liferay/commerce whose
    channel lists one of the payment method keys; methods holds only those."""
    found = []
    for path in sorted(Path(workspace, "liferay", "commerce").glob("*/catalog.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        channel = data.get("channel") or {}
        methods = [m for m in channel.get("paymentMethods") or [] if m.get("engine") in keys]
        if methods and channel.get("erc"):
            language = (data.get("catalog") or {}).get("defaultLanguage", "en-US")
            found.append((path, channel["erc"], language, methods))
    return found


def missing_payment_methods(liferay, workspace, keys):
    """Read-only: ([(channel ERC, group id, default language, missing methods)], skipped) for the channels whose
    catalog file lists payment methods with these keys that Liferay deleted; skipped names, one line each, the
    channels that are not deployed yet. Raises CommerceError."""
    gaps, skipped = [], []
    for path, channel_erc, language, methods in catalog_payment_methods(workspace, keys):
        status, channel = liferay.get(f"{CHANNEL}/channels/by-externalReferenceCode/{quote(channel_erc)}")
        if status == 404:
            skipped.append(f"channel '{channel_erc}' ({path.parent.name}/catalog.json) is not deployed yet")
            continue
        if status != 200 or not isinstance(channel, dict):
            raise CommerceError(
                f"reading channel '{channel_erc}' failed (HTTP {status}): {error_text(channel)}"
            )  # builder-only
        group_id = channel_group_id(liferay, channel["id"])
        missing = [m for m in methods if m["engine"] not in payment_methods(liferay, group_id)]
        if missing:
            gaps.append((channel_erc, group_id, language, missing))
    return gaps, skipped


def restore_payment_methods(liferay, workspace, keys):
    """Puts back the payment methods with these keys on every channel whose catalog file lists them, when Liferay has
    deleted them (see the module docstring). A channel that does not exist yet is skipped: deploying its catalog adds
    the methods. Returns (restored, skipped), one line each; raises CommerceError."""
    restored = []
    gaps, skipped = missing_payment_methods(liferay, workspace, keys)
    for channel_erc, group_id, language, missing in gaps:
        save_payment_methods(liferay, group_id, missing, language)
        present = payment_methods(liferay, group_id)
        for method in missing:
            if method["engine"] not in present:
                raise CommerceError(
                    f"payment method '{method['engine']}' is still missing on channel '{channel_erc}'"
                )  # builder-only
            restored.append(f"payment method '{method['engine']}' on channel '{channel_erc}'")
    return restored, skipped


# ---- tax categories (#566) -----------------------------------------------------------------------------------------
# 2026.Q4 creates and updates tax categories with the headless channel API (POST .../tax-categories, PATCH
# .../tax-categories/by-externalReferenceCode/{erc}). On 2026.Q3 and the 2026.Q1 LTS that API is read-only (GET and
# export only, no ERC in its schema): there JSON-WS is the only API that writes them. Its CPTaxCategory carries the
# ERC; adding an ERC that exists fails with HTTP 500, so a category is looked up by ERC first (checked on 2026.Q1.16
# LTS).

TAX_CATEGORIES_API = f"{CHANNEL}/openapi.json"
TAX_JSONWS = "commerce.cptaxcategory"


PRICING_API = "/o/headless-commerce-admin-pricing/v2.0/openapi.json"
PRICE_ENTRY_BY_ERC = "/v2.0/price-entries/by-externalReferenceCode/{externalReferenceCode}"


class PriceEntrySupport(NamedTuple):
    puttable: bool  # a price entry is saved by its ERC with one PUT
    tiers_inline: bool  # its tier prices can go along in that body


def price_entry_support(get):
    """How this Liferay saves price entries. `get(path)` returns (status, data); an unreadable API counts as the
    2026.Q4 way (one PUT with the tier prices), so the script keeps its usual path and reports the real error there.

    The 2026.Q1 LTS has no PUT by ERC (only GET and PATCH). 2026.Q3 and the LTS require priceEntryId on every tier
    price, which a new entry does not have yet, so its tier prices are saved after it (#566).
    """
    status, data = get(PRICING_API)
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("paths"), dict):
        return PriceEntrySupport(True, True)
    tier = ((data.get("components") or {}).get("schemas") or {}).get("TierPrice") or {}
    return PriceEntrySupport(
        "put" in (data["paths"].get(PRICE_ENTRY_BY_ERC) or {}), "priceEntryId" not in (tier.get("required") or [])
    )


def tax_categories_writable(get):
    """True when the headless API creates tax categories. `get(path)` returns (status, data).

    Decided by what the instance offers, never by its release name. An unreadable API counts as writable, so the
    script keeps its usual path and reports the real error there."""
    status, data = get(TAX_CATEGORIES_API)
    if status != 200 or not isinstance(data, dict) or not isinstance(data.get("paths"), dict):
        return True
    return "post" in (data["paths"].get("/v1.0/tax-categories") or {})


def tax_category_by_erc(liferay, company_id, erc):
    """The JSON-WS tax category with this ERC, or None."""
    status, data = liferay.jsonws(f"{TAX_JSONWS}/get-cp-tax-categories", companyId=company_id)
    if status != 200 or not isinstance(data, list):
        raise CommerceError(f"reading the tax categories failed (HTTP {status}): {error_text(data)}")  # builder-only
    return next((t for t in data if t.get("externalReferenceCode") == erc), None)


def save_tax_category(liferay, company_id, erc, name, description):
    """Create or update a tax category through JSON-WS; returns (its id, 'created' or 'updated').

    name and description are {language id: text} maps (description may be None)."""
    stored = tax_category_by_erc(liferay, company_id, erc)
    maps = {"nameMap": json.dumps(name), "descriptionMap": json.dumps(description or {})}
    if stored:
        status, data = liferay.jsonws(
            f"{TAX_JSONWS}/update-cp-tax-category",
            externalReferenceCode=erc,
            cpTaxCategoryId=stored["CPTaxCategoryId"],
            **maps,
        )
        verb = "updated"
    else:
        status, data = liferay.jsonws(
            f"{TAX_JSONWS}/add-cp-tax-category", externalReferenceCode=erc, serviceContext="{}", **maps
        )
        verb = "created"
    if status != 200 or not isinstance(data, dict) or data.get("externalReferenceCode") != erc:
        raise CommerceError(f"saving tax category '{erc}' failed (HTTP {status}): {error_text(data)}")  # builder-only
    return int(data["CPTaxCategoryId"]), verb
