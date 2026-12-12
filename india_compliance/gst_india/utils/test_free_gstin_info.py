from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, change_settings

from india_compliance.gst_india.utils.gstin_info import get_free_gstin_info


class TestFreeGSTINInfo(IntegrationTestCase):
    @change_settings("GST Settings", {"enable_api": 0, "sandbox_mode": 0, "autofill_party_info": 1})
    @patch("india_compliance.gst_india.utils.gstin_info.PublicAPI")
    @patch("india_compliance.gst_india.utils.gstin_info.get_tally_gstin_info")
    def test_free_lookup_without_subscription(self, lookup, paid_api):
        lookup.return_value = frappe._dict(
            gstin="24AAUPV7468F1ZW",
            lgnm="TEST BUSINESS",
            tradeNam="",
            ctb="Proprietorship",
            dty="Regular",
            sts="Active",
        )
        result = get_free_gstin_info("24AAUPV7468F1ZW")
        self.assertEqual(result.gst_category, "Registered Regular")
        self.assertEqual(result.legal_name, "TEST BUSINESS")
        paid_api.assert_not_called()

        lookup.return_value = None
        self.assertFalse(get_free_gstin_info("24AAUPV7468F1ZW"))
        paid_api.assert_not_called()

    @change_settings("GST Settings", {"enable_api": 0, "sandbox_mode": 0, "autofill_party_info": 0})
    @patch("india_compliance.gst_india.utils.gstin_info.get_tally_gstin_info")
    def test_disabled_lookup_does_not_call_provider(self, lookup):
        self.assertFalse(get_free_gstin_info("24AAUPV7468F1ZW"))
        lookup.assert_not_called()

    @patch("india_compliance.gst_india.utils.gstin_info.frappe.has_permission", return_value=False)
    @patch("india_compliance.gst_india.utils.gstin_info.get_tally_gstin_info")
    def test_no_create_permission(self, lookup, permission):
        with self.assertRaises(frappe.PermissionError):
            get_free_gstin_info("24AAUPV7468F1ZW", doctype="Supplier")
        lookup.assert_not_called()

    @patch("india_compliance.gst_india.utils.gstin_info.get_tally_gstin_info")
    def test_unrelated_doctype_is_rejected(self, lookup):
        with self.assertRaises(frappe.PermissionError):
            get_free_gstin_info("24AAUPV7468F1ZW", doctype="Sales Invoice")
        lookup.assert_not_called()
