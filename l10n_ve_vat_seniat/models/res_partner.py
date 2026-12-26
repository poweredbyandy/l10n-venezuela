import logging
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .seniat_field_mapper import (
    extract_retention_percent_from_text,
    partner_vals_from_seniat_parsed,
)

_logger = logging.getLogger(__name__)

VE_CODE = "VE"
PORTAL_URL = "https://www.seniat.gob.ve/consultas/rif"
RIF_RE = re.compile(r"^[VEPJGC][0-9]{7,9}$")


class ResPartner(models.Model):
    _inherit = "res.partner"

    taxpayer_type = fields.Selection(
        inverse="_inverse_l10n_ve_vat_seniat_taxpayer_type",
    )

    def _inverse_l10n_ve_vat_seniat_taxpayer_type(self):
        return

    @api.model
    def _prepare_create_values(self, vals_list):
        # The RIF-driven classification (person nature, tax residence,
        # person type) is derived by l10n_ve_seniat for every create; the
        # legacy type_person_id shortcut that used to live here was
        # removed with the column deprecation (readme/DEPRECATED.md).
        return super()._prepare_create_values(vals_list)

    def _l10n_ve_vat_seniat_rif_from_vat(self):
        self.ensure_one()
        vat = (self.vat or "").strip().upper()
        if not vat:
            raise UserError(_("Indique el NIF/RIF en el contacto antes de consultar."))
        vat = vat.replace("-", "").replace(".", "").replace(" ", "")
        if vat.startswith("VE") and len(vat) > 2 and vat[2].isalpha():
            vat = vat[2:]
        if not RIF_RE.match(vat):
            raise UserError(
                _(
                    "El RIF no tiene un formato reconocible para la consulta SENIAT "
                    "(se espera letra V, E, J, P, G o C seguida de dígitos)."
                )
            )
        return vat

    def action_l10n_ve_vat_seniat_open_portal(self):
        self.ensure_one()
        if self.country_id and self.country_id.code != VE_CODE:
            raise UserError(
                _("El enlace al SENIAT solo aplica a contactos de Venezuela.")
            )
        return {
            "type": "ir.actions.act_url",
            "url": PORTAL_URL,
            "target": "new",
        }

    def action_l10n_ve_vat_seniat_query(self):
        self.ensure_one()
        if self.country_id and self.country_id.code != VE_CODE:
            raise UserError(
                _("La consulta SENIAT solo aplica a contactos de Venezuela.")
            )
        rif = self._l10n_ve_vat_seniat_rif_from_vat()
        return {
            "type": "ir.actions.act_window",
            "name": _("Consultar RIF en el SENIAT"),
            "res_model": "seniat.rif.query.wizard",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_partner_id": self.id,
                "default_rif": rif,
            },
        }

    def _l10n_ve_vat_seniat_apply_api_result(self, result):
        """Map an API taxpayer result onto the commercial partner.

        Return a human readable summary used by the wizard notification.
        """
        self.ensure_one()
        commercial = self.commercial_partner_id
        parsed = {
            "rif": result.get("rif"),
            "nombre": result.get("name"),
            "condicion": result.get("condition"),
            "seniat_tipo_contribuyente_label": result.get("condition"),
            "retencion": result.get("retention_note"),
            "seniat_retencion_pct_label": result.get("retention_note"),
        }
        vals = partner_vals_from_seniat_parsed(self.env, parsed)
        name = (result.get("name") or "").strip()
        if name:
            vals["name"] = name
        if vals:
            commercial.write(vals)
        commercial.invalidate_recordset(
            ["name", "taxpayer_type", "withholding_type_id", "display_name"]
        )

        condition = (result.get("condition") or "").strip() or _("No determinada")
        withholding = ""
        if commercial.withholding_type_id:
            withholding = commercial.withholding_type_id.display_name
        if not withholding:
            pct = extract_retention_percent_from_text(result.get("retention_note"))
            if pct is not None:
                withholding = "%s %%" % pct
        if not withholding:
            withholding = _("No determinado")

        lines = [
            _("Nombre: %s")
            % (name or commercial.name or commercial.display_name or ""),
            _("Condición: %s") % condition,
            _("Tipo de retención: %s") % withholding,
        ]
        if result.get("expired"):
            lines.append(_("El registro figura como vencido en el SENIAT."))
        return "\n".join(lines)
