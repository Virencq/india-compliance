from unittest.mock import Mock, patch

import frappe
import requests
from frappe.tests import IntegrationTestCase

from india_compliance.gst_india.api_classes.tally_public import (
    CACHE_TTL_SECONDS,
    LOOKUP_CACHE_PREFIX,
    get_tally_gstin_info,
)


class TestTallyPublicGSTIN(IntegrationTestCase):
    gstin = "24AAUPV7468F1ZW"
    cache_key = f"{LOOKUP_CACHE_PREFIX}{gstin}"

    def tearDown(self):
        frappe.cache.delete_value(self.cache_key)

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_maps_tally_response_to_gstn_shape(self, post):
        response = Mock(status_code=200)
        response.json.return_value = {
            "status": 1,
            "validation_status": "VALID",
            "legal_name": "NALIN VORA",
            "trade_name": "SHALIBHADRA METAL CORPORATION",
            "gstin_status": "Active",
            "registration_type": "Regular",
            "business_constitution": "Proprietorship",
            "registration_date": "01/07/2017",
            "address": "Plot No. 420, National Highway No. 8",
            "district": "Vadodara",
            "state": "Gujarat",
            "pincode": "391243",
        }
        post.return_value = response

        result = get_tally_gstin_info(self.gstin)

        post.assert_called_once_with(
            "https://tallysolutions.com/wp-content/themes/tally/api/gstin-serach-api.php",
            data={"gstin": self.gstin},
            timeout=4,
            allow_redirects=False,
        )
        self.assertEqual(result.gstin, self.gstin)
        self.assertEqual(result.lgnm, "NALIN VORA")
        self.assertEqual(result.tradeNam, "SHALIBHADRA METAL CORPORATION")
        self.assertEqual(result.ctb, "Proprietorship")
        self.assertEqual(result.dty, "Regular")
        self.assertEqual(result.sts, "Active")
        self.assertEqual(result.pradr.addr.bno, "Plot No. 420, National Highway No. 8")
        self.assertEqual(result.pradr.addr.dst, "Vadodara")
        self.assertEqual(result.pradr.addr.stcd, "Gujarat")
        self.assertEqual(result.pradr.addr.pncd, "391243")
        self.assertEqual(
            frappe.cache.get_value(self.cache_key)["lgnm"],
            "NALIN VORA",
        )

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_uses_one_day_cache(self, post):
        post.return_value = Mock(
            status_code=200,
            json=Mock(
                return_value={
                    "status": 1,
                    "validation_status": "VALID",
                    "legal_name": "TEST BUSINESS",
                    "gstin_status": "Active",
                    "registration_type": "Regular",
                }
            )
        )

        first = get_tally_gstin_info(self.gstin)
        second = get_tally_gstin_info(self.gstin)

        self.assertEqual(first.lgnm, second.lgnm)
        post.assert_called_once()
        self.assertEqual(CACHE_TTL_SECONDS, 60 * 60 * 24)

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_rejects_invalid_or_unavailable_response(self, post):
        post.return_value = Mock(
            status_code=200,
            json=Mock(return_value={"status": 0, "validation_status": "INVALID"})
        )
        self.assertIsNone(get_tally_gstin_info(self.gstin))

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_provider_failure_degrades_gracefully(self, post):
        post.side_effect = requests.Timeout("provider timeout")
        self.assertIsNone(get_tally_gstin_info(self.gstin))

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_redirect_is_not_followed(self, post):
        post.return_value = Mock(status_code=307)
        self.assertIsNone(get_tally_gstin_info(self.gstin))
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_malformed_fields_and_untrusted_status(self, post):
        post.return_value = Mock(status_code=200, json=Mock(return_value={
            "status": 1, "validation_status": "VALID", "legal_name": "Example",
            "pincode": 391243, "district": ["invalid"], "gstin_status": "<img onerror=alert(1)>",
        }))
        result = get_tally_gstin_info(self.gstin)
        self.assertEqual(result.pradr.addr.pncd, "391243")
        self.assertEqual(result.pradr.addr.dst, "")
        self.assertEqual(result.sts, "")

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_rejects_wrong_taxpayer(self, post):
        post.return_value = Mock(status_code=200, json=Mock(return_value={
            "status": 1, "validation_status": "VALID", "legal_name": "Example",
            "gstin": "29AAAAA0000A1Z5",
        }))
        self.assertIsNone(get_tally_gstin_info(self.gstin))

    @patch("india_compliance.gst_india.api_classes.tally_public.requests.post")
    def test_rejects_non_gstin_input(self, post):
        self.assertIsNone(get_tally_gstin_info("not-a-gstin"))
        post.assert_not_called()
