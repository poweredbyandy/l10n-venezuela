import logging

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.seniat_rif_client import (
    SeniatApiError,
    new_captcha,
    query_taxpayer,
    validate_captcha,
)

_logger = logging.getLogger(__name__)


class SeniatRifQueryWizard(models.TransientModel):
    _name = "seniat.rif.query.wizard"
    _description = "Consulta de RIF en el SENIAT"

    partner_id = fields.Many2one(
        "res.partner",
        string="Contacto",
        required=True,
        readonly=True,
        ondelete="cascade",
    )
    rif = fields.Char(string="RIF", readonly=True)
    captcha_token = fields.Char(readonly=True)
    captcha_image = fields.Binary(
        string="Código de verificación", readonly=True, attachment=False
    )
    captcha_code = fields.Char(
        string="Escribe el código",
        help="Las letras y números que ves en el recuadro.",
    )
    captcha_error = fields.Char(readonly=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if not res.get("partner_id"):
            if (
                self.env.context.get("active_model") == "res.partner"
                and self.env.context.get("active_id")
            ):
                res["partner_id"] = self.env.context["active_id"]
        if res.get("partner_id") and not res.get("rif"):
            partner = self.env["res.partner"].browse(res["partner_id"])
            res["rif"] = partner._l10n_ve_vat_seniat_rif_from_vat()
        return res

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if not record.captcha_token:
                record._l10n_ve_load_captcha()
        return records

    def _l10n_ve_load_captcha(self):
        self.ensure_one()
        try:
            captcha = new_captcha(self.env)
        except SeniatApiError as exc:
            _logger.warning(
                "l10n_ve_vat_seniat no se pudo cargar el captcha: %s", exc
            )
            self.write(
                {
                    "captcha_token": False,
                    "captcha_image": False,
                    "captcha_error": str(exc),
                    "captcha_code": False,
                }
            )
            return False
        self.write(
            {
                "captcha_token": captcha["token"],
                "captcha_image": captcha["image"],
                "captcha_error": False,
                "captcha_code": False,
            }
        )
        return True

    def _l10n_ve_reopen(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Consultar RIF en el SENIAT"),
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "target": "new",
            "context": self.env.context,
        }

    def _l10n_ve_notification(self, message, kind, next_action=None):
        params = {
            "title": _("SENIAT"),
            "message": message,
            "type": kind,
            "sticky": False,
        }
        if next_action:
            params["next"] = next_action
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": params,
        }

    def action_renew_captcha(self):
        self.ensure_one()
        self._l10n_ve_load_captcha()
        return self._l10n_ve_reopen()

    def action_query(self):
        self.ensure_one()
        if not self.captcha_token or not self.captcha_image:
            self._l10n_ve_load_captcha()
            return self._l10n_ve_notification(
                _(
                    "Se cargó un código de verificación nuevo. "
                    "Escribe el código del recuadro y vuelve a consultar."
                ),
                "warning",
                next_action=self._l10n_ve_reopen(),
            )
        code = (self.captcha_code or "").strip()
        if not code:
            raise UserError(_("Escribe el código de verificación."))
        try:
            valid = validate_captcha(self.env, self.captcha_token, code)
        except SeniatApiError as exc:
            raise UserError(str(exc)) from exc
        if not valid:
            raise UserError(
                _(
                    "El código no coincide con la imagen. "
                    "Revísalo y vuelve a intentarlo."
                )
            )
        try:
            result = query_taxpayer(self.env, self.rif, self.captcha_token)
        except SeniatApiError as exc:
            if exc.code in (
                "RIF_INQUIRY_CAPTCHA_INVALID",
                "RIF_INQUIRY_CAPTCHA_REQUIRED",
            ):
                self._l10n_ve_load_captcha()
                return self._l10n_ve_notification(
                    str(exc), "warning", next_action=self._l10n_ve_reopen()
                )
            if exc.status == 429:
                raise UserError(str(exc)) from exc
            if exc.status and exc.status >= 500:
                raise UserError(str(exc)) from exc
            raise UserError(str(exc)) from exc
        if result is None:
            return self._l10n_ve_notification(
                _("No existe el contribuyente solicitado para el RIF %s.") % self.rif,
                "warning",
            )
        summary = self.partner_id._l10n_ve_vat_seniat_apply_api_result(result)
        return self._l10n_ve_notification(summary, "success")
