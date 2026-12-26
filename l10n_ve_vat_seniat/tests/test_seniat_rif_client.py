import base64
from unittest.mock import MagicMock, patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase

from ..models.seniat_rif_client import (
    SeniatApiError,
    new_captcha,
    normalize_rif,
    query_rif,
    query_taxpayer,
    validate_captcha,
)

CLIENT = "odoo.addons.l10n_ve_vat_seniat.models.seniat_rif_client"
WIZARD = "odoo.addons.l10n_ve_vat_seniat.wizard.seniat_rif_query_wizard"

RETENTION_NOTE = (
    "La condición de este contribuyente requiere la retención "
    "del 100 % del impuesto causado."
)

API_PAYLOAD = {
    "rif": "V284937780",
    "name": "ANDERSON JOSE ARMEYA LEON",
    "expired": False,
    "personalSignatures": [],
    "economicActivity": None,
    "condition": "CONTRIBUYENTE NO SUJETO",
    "retentionNote": RETENTION_NOTE,
}

MAPPED_RESULT = {
    "rif": "V284937780",
    "name": "ANDERSON JOSE ARMEYA LEON",
    "expired": False,
    "personal_signatures": [],
    "economic_activity": None,
    "condition": "CONTRIBUYENTE NO SUJETO",
    "retention_note": RETENTION_NOTE,
}


def _response(status=200, json_data=None, text="", content=b""):
    response = MagicMock()
    response.status_code = status
    response.json.return_value = json_data
    response.text = text
    response.content = content
    return response


class TestSeniatApiClient(TransactionCase):
    def test_normalize_rif(self):
        self.assertEqual(normalize_rif("v284937780"), "V284937780")
        self.assertEqual(normalize_rif("V-28.493.778-0"), "V284937780")
        self.assertEqual(normalize_rif("VE-V284937780"), "V284937780")
        self.assertEqual(normalize_rif("V12345678"), "V012345678")
        with self.assertRaises(ValueError):
            normalize_rif("284937780")

    def test_new_captcha(self):
        responses = [
            _response(text='"token-123"\n'),
            _response(content=b"\x89PNG-data"),
        ]
        with patch(f"{CLIENT}.requests.request", side_effect=responses) as mocked:
            captcha = new_captcha(self.env)
        self.assertEqual(captcha["token"], "token-123")
        self.assertEqual(captcha["image"], base64.b64encode(b"\x89PNG-data"))
        second_url = mocked.call_args_list[1].args[1]
        self.assertTrue(second_url.endswith("/captcha"))
        self.assertEqual(
            mocked.call_args_list[1].kwargs["params"], {"token": "token-123"}
        )

    def test_validate_captcha(self):
        with patch(
            f"{CLIENT}.requests.request", return_value=_response(json_data=True)
        ):
            self.assertTrue(validate_captcha(self.env, "tok", "abc234"))
        with patch(
            f"{CLIENT}.requests.request", return_value=_response(status=400)
        ):
            self.assertFalse(validate_captcha(self.env, "tok", "wrong1"))

    def test_query_taxpayer_ok(self):
        with patch(
            f"{CLIENT}.requests.request", return_value=_response(json_data=API_PAYLOAD)
        ) as mocked:
            data = query_taxpayer(self.env, "v-28493778-0", "tok")
        self.assertEqual(
            mocked.call_args.kwargs["params"],
            {"rif": "V284937780", "captchaToken": "tok"},
        )
        self.assertEqual(data["rif"], "V284937780")
        self.assertEqual(data["name"], "ANDERSON JOSE ARMEYA LEON")
        self.assertEqual(data["condition"], "CONTRIBUYENTE NO SUJETO")
        self.assertIn("100 %", data["retention_note"])
        self.assertEqual(data["personal_signatures"], [])
        self.assertIsNone(data["economic_activity"])
        self.assertFalse(data["expired"])

    def test_query_taxpayer_not_found(self):
        response = _response(
            status=404,
            json_data={
                "code": "RIF_INQUIRY_NOT_FOUND",
                "message": "No existe el contribuyente solicitado.",
            },
        )
        with patch(f"{CLIENT}.requests.request", return_value=response):
            self.assertIsNone(query_taxpayer(self.env, "V284937780", "tok"))

    def test_query_taxpayer_captcha_invalid(self):
        response = _response(
            status=400,
            json_data={
                "code": "RIF_INQUIRY_CAPTCHA_INVALID",
                "message": "El código no coincide con la imagen.",
            },
        )
        with patch(f"{CLIENT}.requests.request", return_value=response):
            with self.assertRaises(SeniatApiError) as ctx:
                query_taxpayer(self.env, "V284937780", "tok")
        self.assertEqual(ctx.exception.code, "RIF_INQUIRY_CAPTCHA_INVALID")
        self.assertEqual(ctx.exception.status, 400)

    def test_legacy_query_rif_requires_captcha(self):
        result = query_rif("V284937780")
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "captcha_required")

    def test_legacy_query_rif_with_token(self):
        with patch(
            f"{CLIENT}.requests.request", return_value=_response(json_data=API_PAYLOAD)
        ):
            result = query_rif("V284937780", captcha_token="tok", env=self.env)
        self.assertTrue(result["ok"])
        self.assertEqual(result["nombre"], "ANDERSON JOSE ARMEYA LEON")


class TestSeniatRifQueryWizard(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.country_ve = cls.env.ref("base.ve")
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Proveedor de prueba",
                "vat": "V284937780",
                "country_id": cls.country_ve.id,
            }
        )
        cls.withholding = cls.env["account.withholding.type"].search(
            [("value", "=", 100.0)], limit=1
        )
        if not cls.withholding:
            cls.withholding = cls.env["account.withholding.type"].create(
                {"name": "Retención 100 % prueba", "value": 100.0}
            )
        cls.captcha_vals = {
            "token": "tok-1",
            "image": base64.b64encode(b"\x89PNG-data"),
        }

    def _new_wizard(self):
        with patch(f"{WIZARD}.new_captcha", return_value=self.captcha_vals):
            return self.env["seniat.rif.query.wizard"].create(
                {
                    "partner_id": self.partner.id,
                    "rif": "V284937780",
                }
            )

    def test_wizard_loads_captcha(self):
        wizard = self._new_wizard()
        self.assertEqual(wizard.captcha_token, "tok-1")
        self.assertTrue(wizard.captcha_image)
        self.assertFalse(wizard.captcha_error)

    def test_wizard_query_applies_data(self):
        wizard = self._new_wizard()
        wizard.captcha_code = "abc234"
        with patch(f"{WIZARD}.validate_captcha", return_value=True), patch(
            f"{WIZARD}.query_taxpayer", return_value=dict(MAPPED_RESULT)
        ):
            action = wizard.action_query()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(action["params"]["type"], "success")
        self.assertIn("ANDERSON JOSE ARMEYA LEON", action["params"]["message"])
        self.assertEqual(self.partner.name, "ANDERSON JOSE ARMEYA LEON")
        self.assertEqual(self.partner.withholding_type_id, self.withholding)

    def test_wizard_wrong_captcha(self):
        wizard = self._new_wizard()
        wizard.captcha_code = "wrong1"
        with patch(f"{WIZARD}.validate_captcha", return_value=False):
            with self.assertRaises(UserError):
                wizard.action_query()
        self.assertEqual(self.partner.name, "Proveedor de prueba")

    def test_wizard_not_found(self):
        wizard = self._new_wizard()
        wizard.captcha_code = "abc234"
        with patch(f"{WIZARD}.validate_captcha", return_value=True), patch(
            f"{WIZARD}.query_taxpayer", return_value=None
        ):
            action = wizard.action_query()
        self.assertEqual(action["params"]["type"], "warning")
        self.assertEqual(self.partner.name, "Proveedor de prueba")

    def test_wizard_expired_captcha_renews(self):
        wizard = self._new_wizard()
        wizard.captcha_code = "abc234"
        error = SeniatApiError(
            "El código venció.", code="RIF_INQUIRY_CAPTCHA_INVALID", status=400
        )
        with patch(f"{WIZARD}.validate_captcha", return_value=True), patch(
            f"{WIZARD}.query_taxpayer", side_effect=error
        ), patch(f"{WIZARD}.new_captcha", return_value=self.captcha_vals):
            action = wizard.action_query()
        self.assertEqual(action["params"]["type"], "warning")
        self.assertIn("next", action["params"])
        self.assertEqual(self.partner.name, "Proveedor de prueba")
