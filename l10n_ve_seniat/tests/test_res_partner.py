# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo.exceptions import ValidationError
from odoo.tests import tagged

from .common import L10nVeSeniatCommon


@tagged("post_install", "-at_install")
class TestResPartner(L10nVeSeniatCommon):
    def test_compute_vat_prefix(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Test Partner",
                "country_id": self.env.ref("base.ve").id,
                "vat": "J12345678",
            }
        )
        self.assertEqual(partner.prefix_vat, "J")

    def test_taxpayer_type_ve_not_auto_set(self):
        partner = self.env["res.partner"].create(
            {"name": "Test Partner", "country_id": self.env.ref("base.ve").id}
        )
        self.assertFalse(partner.taxpayer_type)

    def test_taxpayer_type_ve_can_be_set_and_cleared(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Test Partner",
                "country_id": self.env.ref("base.ve").id,
                "taxpayer_type": "formal",
            }
        )
        self.assertEqual(partner.taxpayer_type, "formal")
        partner.write({"taxpayer_type": False})
        self.assertFalse(partner.taxpayer_type)

    def test_taxpayer_type_non_ve(self):
        partner = self.env["res.partner"].create(
            {"name": "Test Partner", "country_id": self.env.ref("base.us").id}
        )
        self.assertFalse(partner.taxpayer_type)

    def test_ve_vat_auto_prefix_on_create(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Cliente número",
                "country_id": self.env.ref("base.ve").id,
                "vat": "12345678",
            }
        )
        self.assertEqual(partner.vat, "V12345678")

    def test_ve_vat_auto_prefix_on_write(self):
        partner = self.env["res.partner"].create(
            {"name": "Cliente", "country_id": self.env.ref("base.ve").id}
        )
        partner.write({"vat": "12345678"})
        self.assertEqual(partner.vat, "V12345678")

    def test_ve_vat_auto_prefix_keeps_letter_prefix(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Jurídico",
                "country_id": self.env.ref("base.ve").id,
                "vat": "j12345678",
            }
        )
        self.assertEqual(partner.vat, "j12345678")

    def test_name_search_customer_mode(self):
        partners = (
            self.env["res.partner"]
            .with_context(res_partner_search_mode="customer")
            .name_search("Partner")
        )
        self.assertTrue(isinstance(partners, list))

    def test_name_search_supplier_mode(self):
        partners = (
            self.env["res.partner"]
            .with_context(res_partner_search_mode="supplier")
            .name_search("Partner")
        )
        self.assertTrue(isinstance(partners, list))

    def test_default_get_create_edit_prefills_vat_ve(self):
        defaults = (
            self.env["res.partner"]
            .with_context(default_name="J-12.345.678-9")
            .default_get(["name", "vat"])
        )
        self.assertEqual(defaults.get("vat"), "J-12.345.678-9")
        self.assertFalse(defaults.get("name"))

    def test_default_get_razon_social_no_prefill_vat(self):
        defaults = (
            self.env["res.partner"]
            .with_context(default_name="Venezolana de Envases C.A.")
            .default_get(["name", "vat"])
        )
        self.assertEqual(defaults.get("name"), "Venezolana de Envases C.A.")

    def test_check_taxpayer_type_country_constraint(self):
        partner = self.env["res.partner"].create(
            {"name": "US Partner", "country_id": self.env.ref("base.us").id}
        )
        with self.assertRaises(ValidationError) as cm:
            partner.taxpayer_type = "ordinary"
        self.assertIn("Venezuelan", str(cm.exception))

    def test_taxpayer_type_company_fiscal_ve_without_partner_country(self):
        ve = self.env.ref("base.ve")
        company = self.env["res.company"].create({"name": "Empresa VE nueva"})
        company.account_fiscal_country_id = ve
        partner = company.partner_id
        self.assertFalse(partner.country_id)
        partner.write({"taxpayer_type": "ordinary"})
        self.assertEqual(partner.taxpayer_type, "ordinary")

    def test_create_clears_taxpayer_type_without_country(self):
        partner = self.env["res.partner"].create(
            {
                "name": "Public-like partner",
                "country_id": False,
                "taxpayer_type": "ordinary",
            }
        )
        self.assertFalse(partner.taxpayer_type)

    def test_copy_public_user_for_new_company(self):
        company = self.env["res.company"].create({"name": "Website company"})
        public_user = self.env.ref("base.public_user").sudo()
        user = public_user.copy(
            {
                "name": f"Public user for {company.name}",
                "login": f"public-user@company-{company.id}.com",
                "company_id": company.id,
                "company_ids": [(6, 0, [company.id])],
            }
        )
        self.assertTrue(user.partner_id)
        self.assertFalse(user.partner_id.taxpayer_type)

    def test_create_website_for_new_company(self):
        if "website" not in self.env:
            self.skipTest("website is not installed")
        company = self.env["res.company"].create({"name": "Sitio web VE"})
        company.account_fiscal_country_id = self.env.ref("base.ve")
        website = self.env["website"].create(
            {"name": "Nuevo sitio", "company_id": company.id}
        )
        self.assertTrue(website.id)
