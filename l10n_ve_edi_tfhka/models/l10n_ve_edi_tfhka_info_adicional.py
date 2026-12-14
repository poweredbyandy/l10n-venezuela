from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class L10nVeEdiTfhkaInfoAdicional(models.Model):
    _name = "l10n_ve.edi.tfhka.info.adicional"
    _description = "Información adicional TFHKA"
    _order = "journal_id, sequence, id"

    journal_id = fields.Many2one(
        "account.journal",
        string="Diario",
        required=True,
        ondelete="cascade",
        index=True,
    )
    sequence = fields.Integer(default=10)
    campo = fields.Char(
        string="Campo",
        required=True,
        help=(
            "Nombre exacto que se envía en el nodo infoAdicional de TFHKA "
            "(ej. DiasCredito, CodCliente)."
        ),
    )
    valor = fields.Char(
        string="Valor",
        required=True,
        help=(
            "Nombre técnico de un campo de account.move; su valor se envía "
            "como texto. Ej.: ref, invoice_date_due, invoice_payment_term_id."
        ),
    )

    _sql_constraints = [
        (
            "journal_campo_uniq",
            "unique(journal_id, campo)",
            "El campo debe ser único por diario.",
        ),
    ]

    @api.constrains("campo", "valor")
    def _check_campo_valor(self):
        move_fields = self.env["account.move"]._fields
        for config in self:
            if not (config.campo or "").strip():
                raise ValidationError(
                    _("El nombre del campo no puede estar vacío.")
                )
            field_name = (config.valor or "").strip()
            if not field_name:
                raise ValidationError(
                    _("Debe indicar el campo de account.move a enviar.")
                )
            field = move_fields.get(field_name)
            if not field:
                raise ValidationError(
                    _(
                        "El campo '%(field)s' no existe en account.move.",
                        field=field_name,
                    )
                )
            if field.type == "binary":
                raise ValidationError(
                    _(
                        "El campo '%(field)s' es binario y no puede enviarse "
                        "en infoAdicional.",
                        field=field_name,
                    )
                )
