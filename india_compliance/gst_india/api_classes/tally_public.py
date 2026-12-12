"""Unauthenticated Tally GSTIN lookup used for party/address autofill.

This is an unofficial public website endpoint, not a GSTN/GSP API. Keep the
request server-side and cache successful responses. This provider is used
only for independent party autofill, not authenticated GST services.
"""

import re

import frappe
import requests

from india_compliance.gst_india.utils import get_state

LOOKUP_CACHE_PREFIX = "tally_gstin_info:v2:"

TALLY_GSTIN_LOOKUP_URL = (
    "https://tallysolutions.com/wp-content/themes/tally/api/gstin-serach-api.php"
)
CACHE_TTL_SECONDS = 60 * 60 * 24
REQUEST_TIMEOUT_SECONDS = 4


def get_tally_gstin_info(gstin):
    """Return GSTN-shaped taxpayer data, or None when Tally cannot serve it."""
    if not isinstance(gstin, str) or not re.fullmatch(r"[0-9A-Z]{15}", gstin):
        return None

    cache_key = f"{LOOKUP_CACHE_PREFIX}{gstin}"
    cached = frappe.cache.get_value(cache_key)
    if cached:
        return frappe._dict(cached)

    try:
        response = requests.post(
            TALLY_GSTIN_LOOKUP_URL,
            data={"gstin": gstin},
            timeout=REQUEST_TIMEOUT_SECONDS,
            allow_redirects=False,
        )
        if response.status_code != 200:
            return None
        data = response.json()
    except (requests.RequestException, ValueError):
        # Do not log request bodies, provider payloads or taxpayer identifiers.
        frappe.logger("india_compliance").warning("Tally GSTIN lookup unavailable")
        return None

    if not isinstance(data, dict):
        return None

    status = data.get("status")
    is_success = status is True or status == 1 or status == "1"
    if not is_success or str(data.get("validation_status", "")).upper() != "VALID":
        return None

    def string_value(key):
        value = data.get(key)
        return value.strip()[:512] if isinstance(value, str) else ""

    legal_name = string_value("legal_name")
    trade_name = string_value("trade_name")
    if not (legal_name or trade_name):
        return None

    state = string_value("state") or string_value("state_name")
    if not state:
        state = get_state(gstin[:2]) or ""

    address = string_value("address")
    raw_pincode = data.get("pincode")
    pincode = str(raw_pincode).strip() if isinstance(raw_pincode, (str, int)) else ""
    if not re.fullmatch(r"[0-9]{6}", pincode):
        pincode = ""
    district = string_value("district") or string_value("city")
    returned_gstin = string_value("gstin")
    if returned_gstin and returned_gstin.upper() != gstin:
        return None

    status = string_value("gstin_status").casefold()
    status = {value.casefold(): value for value in (
        "Active", "Cancelled", "Suspended", "Inactive", "Provisional",
    )}.get(status, "")

    # Preserve the GSTN response shape expected by gstin_info._get_address().
    taxpayer = frappe._dict(
        gstin=gstin,
        lgnm=legal_name or trade_name,
        tradeNam=trade_name,
        ctb=string_value("business_constitution"),
        dty=string_value("registration_type"),
        sts=status,
        rgdt=string_value("registration_date"),
        pradr=frappe._dict(
            addr=frappe._dict(
                bno=address,
                dst=district,
                stcd=state,
                pncd=pincode,
            )
        ),
    )

    if not any((address, district, pincode)):
        taxpayer.pop("pradr", None)

    frappe.cache.set_value(
        cache_key,
        dict(taxpayer),
        expires_in_sec=CACHE_TTL_SECONDS,
    )
    return taxpayer
