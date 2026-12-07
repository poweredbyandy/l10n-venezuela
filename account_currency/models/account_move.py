# Part of Odoo. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models
from odoo.tools import float_compare, float_round


class AccountMove(models.Model):
    _inherit = "account.move"

    invoice_currency_rate = fields.Float(recursive=True)
    l10n_ve_inverse_rate = fields.Float(
        string="Tasa de Cambio Inversa",
        compute="_compute_l10n_ve_inverse_rate",
        inverse="_inverse_l10n_ve_inverse_rate",
        store=True,
        readonly=False,
        help=(
            "Tasa de cambio inversa (inverse_rate) de la moneda de la factura "
            "para la fecha de la factura"
        ),
    )
    l10n_ve_currency_rate_outdated = fields.Boolean(
        string="Tasa de cambio desactualizada",
        compute="_compute_l10n_ve_currency_rate_outdated",
    )
    lines_with_rate_difference = fields.Boolean(
        string="Lines with exchange rate difference",
        compute="_compute_lines_with_rate_difference",
    )

    @api.depends(
        "state",
        "move_type",
        "currency_id",
        "company_currency_id",
        "invoice_currency_rate",
        "expected_currency_rate",
        "invoice_date",
        "country_code",
        "reversed_entry_id",
        "reversed_entry_id.invoice_currency_rate",
        "reversed_entry_id.currency_id",
    )
    def _compute_l10n_ve_currency_rate_outdated(self):
        for move in self:
            if (
                move.state != "draft"
                or move.move_type == "entry"
                or not move.currency_id
                or move.currency_id == move.company_currency_id
            ):
                move.l10n_ve_currency_rate_outdated = False
                continue
            if move._l10n_ve_refund_keeps_origin_currency_rate():
                move.l10n_ve_currency_rate_outdated = bool(
                    float_compare(
                        move.invoice_currency_rate,
                        move.reversed_entry_id.invoice_currency_rate,
                        precision_digits=6,
                    )
                )
                continue
            move.l10n_ve_currency_rate_outdated = bool(
                float_compare(
                    move.invoice_currency_rate,
                    move.expected_currency_rate,
                    precision_digits=6,
                )
            )

    @api.depends(
        "currency_id",
        "company_currency_id",
        "company_id",
        "invoice_date",
        "move_type",
        "reversed_entry_id",
        "reversed_entry_id.invoice_currency_rate",
        "reversed_entry_id.currency_id",
    )
    def _compute_invoice_currency_rate(self):
        # Credit notes keep the origin invoice rate. Exclude them from the
        # core compute: writing the expected rate first invalidates
        # `line_ids.currency_rate`, which resyncs the move lines with the
        # rate of the day and leaves the credit note unbalanced when that
        # rate differs from the origin invoice rate.
        refunds = self._l10n_ve_refunds_keeping_origin_rate().filtered(
            lambda move: move.reversed_entry_id.invoice_currency_rate
        )
        others = self - refunds
        res = (
            super(AccountMove, others)._compute_invoice_currency_rate()
            if others
            else None
        )
        for move in refunds:
            move.invoice_currency_rate = move.reversed_entry_id.invoice_currency_rate
        for move in others:
            if (
                not move.is_invoice(include_receipts=True)
                or not move.currency_id
                or move.currency_id == move.company_currency_id
                or move.invoice_currency_rate > 0
            ):
                continue
            rate = move._get_expected_currency_rate_at(
                move._get_invoice_currency_rate_date()
            )
            if rate > 0:
                move.invoice_currency_rate = rate
        return res

    @api.depends(
        "currency_id",
        "company_id",
        "company_currency_id",
        "invoice_currency_rate",
    )
    def _compute_l10n_ve_inverse_rate(self):
        for move in self:
            if not move.currency_id or not move.company_id:
                move.l10n_ve_inverse_rate = 0.0
                continue
            if move.currency_id == move.company_currency_id:
                move.l10n_ve_inverse_rate = 1.0
                continue
            rate = move.invoice_currency_rate or 0.0
            move.l10n_ve_inverse_rate = (1.0 / rate) if rate else 0.0

    def _inverse_l10n_ve_inverse_rate(self):
        # The document rate is applied in write(), after the invoice line
        # sync. Doing it here is overwritten when that sync restores the
        # previous rate.
        return

    def _l10n_ve_apply_inverse_rate(self):
        for move in self:
            if (
                not move.currency_id
                or not move.company_currency_id
                or move.currency_id == move.company_currency_id
            ):
                continue
            inverse = move.l10n_ve_inverse_rate or 0.0
            if not inverse:
                continue
            rate = 1.0 / inverse
            if not float_compare(move.invoice_currency_rate, rate, precision_digits=12):
                continue
            move.invoice_currency_rate = rate

    @api.depends("line_ids.has_rate_difference")
    def _compute_lines_with_rate_difference(self):
        for move in self:
            move.lines_with_rate_difference = any(
                move.invoice_line_ids.mapped("has_rate_difference")
            )

    @api.depends_context("lang")
    @api.depends(
        "invoice_line_ids.currency_rate",
        "invoice_line_ids.tax_base_amount",
        "invoice_line_ids.tax_line_id",
        "invoice_line_ids.price_total",
        "invoice_line_ids.price_subtotal",
        "invoice_payment_term_id",
        "partner_id",
        "currency_id",
        "invoice_line_ids.product_id",
    )
    def _compute_tax_totals(self):
        res = super()._compute_tax_totals()
        for move in self:
            if not move.tax_totals:
                continue
            totals = dict(move.tax_totals)
            if move.country_code == "VE":
                totals["same_tax_base"] = False
                company_currency = move.company_currency_id
                totals["display_in_company_currency"] = bool(
                    move.currency_id
                    and company_currency
                    and move.currency_id != company_currency
                )
                if move.currency_id:
                    totals["currency_name"] = move.currency_id.name
                if company_currency:
                    totals["company_currency_name"] = company_currency.name
                if company_currency and not totals.get("company_currency_id"):
                    totals["company_currency_id"] = company_currency.id
                for subtotal in totals.get("subtotals", []):
                    for tax_group in subtotal.get("tax_groups", []):
                        if tax_group.get("display_base_amount_currency") is False:
                            tax_group["display_base_amount_currency"] = tax_group.get(
                                "base_amount_currency", 0.0
                            )
                        if tax_group.get("display_base_amount") in (False, None):
                            tax_group["display_base_amount"] = tax_group.get(
                                "base_amount", 0.0
                            )
                move.tax_totals = totals
        return res

    @api.constrains("invoice_currency_rate")
    def _check_invoice_currency_rate(self):
        moves = self.filtered(lambda move: move.state != "draft")
        if moves:
            return super(AccountMove, moves)._check_invoice_currency_rate()

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [
            self._l10n_ve_drop_invalid_invoice_currency_rate_from_vals(dict(vals))
            for vals in vals_list
        ]
        records = super().create(vals_list)
        records._l10n_ve_ensure_draft_invoice_currency_rate()
        records._l10n_ve_lock_refund_rate_if_needed()
        return records

    def write(self, vals):
        inverse_edit = "l10n_ve_inverse_rate" in vals
        if "currency_id" in vals:
            vals = self._l10n_ve_vals_reset_manual_company_subtotals(vals)
        vals = self._l10n_ve_drop_invalid_invoice_currency_rate_from_vals(vals)
        res = super().write(vals)
        if inverse_edit:
            self._l10n_ve_apply_inverse_rate()
        self._l10n_ve_ensure_draft_invoice_currency_rate()
        if not self.env.context.get("l10n_ve_skip_refund_rate_lock") and {
            "invoice_date",
            "date",
            "currency_id",
            "reversed_entry_id",
        } & set(vals):
            self._l10n_ve_lock_refund_rate_if_needed()
        return res

    def refresh_invoice_currency_rate(self):
        refunds = self._l10n_ve_refunds_keeping_origin_rate()
        others = self - refunds
        res = None
        if others:
            res = super(AccountMove, others).refresh_invoice_currency_rate()
        refunds._l10n_ve_lock_refund_invoice_currency_rate_from_origin()
        return res

    @api.model
    def _l10n_ve_drop_invalid_invoice_currency_rate_from_vals(self, vals):
        if "invoice_currency_rate" not in vals:
            return vals
        if self and not all(move.state == "draft" for move in self):
            return vals
        vals = dict(vals)
        if vals["invoice_currency_rate"] <= 0:
            vals.pop("invoice_currency_rate", None)
        elif self._l10n_ve_vals_use_company_currency(vals):
            # A document in the company currency has no exchange rate. Keeping
            # a stale foreign rate forces every line balance and leaves the
            # move unbalanced ("The entry is not balanced.").
            vals.pop("invoice_currency_rate", None)
        return vals

    def _l10n_ve_vals_use_company_currency(self, vals):
        """Whether the currency resulting from ``vals`` is the company one."""
        currency = self.env["res.currency"]
        if vals.get("currency_id"):
            currency = currency.browse(vals["currency_id"])
        elif self:
            currency = self[:1].currency_id
        if not currency:
            return False
        if vals.get("company_id"):
            company_currency = (
                self.env["res.company"].browse(vals["company_id"]).currency_id
            )
        elif self:
            company_currency = self[:1].company_currency_id
        else:
            company_currency = self.env.company.currency_id
        return bool(company_currency) and currency == company_currency

    def _l10n_ve_vals_reset_manual_company_subtotals(self, vals):
        """Drop manual company-currency subtotals when the currency changes.

        Company amounts typed for the previous currency keep forcing the line
        ``balance``; once the document currency changes they no longer match
        the invoice totals and the move cannot be balanced.
        """
        new_currency_id = vals["currency_id"]
        commands = [
            (1, line.id, {"manually_price_subtotal_currency": False})
            for move in self
            if move.is_invoice(include_receipts=True)
            and move.state == "draft"
            and move.currency_id.id != new_currency_id
            for line in move.invoice_line_ids
            if line.manually_price_subtotal_currency
        ]
        if not commands:
            return vals
        vals = dict(vals)
        vals["invoice_line_ids"] = list(vals.get("invoice_line_ids") or []) + commands
        return vals

    def _l10n_ve_ensure_draft_invoice_currency_rate(self):
        moves = self.filtered(
            lambda move: move.state == "draft"
            and move.is_invoice(include_receipts=True)
            and move.currency_id
            and move.company_id
            and move.currency_id != move.company_currency_id
            and move.invoice_currency_rate <= 0
        )
        for move in moves:
            rate = move._get_expected_currency_rate_at(
                move._get_invoice_currency_rate_date()
            )
            if rate > 0:
                move.invoice_currency_rate = rate

    def _l10n_ve_refunds_keeping_origin_rate(self):
        return self.filtered(
            lambda move: move.move_type == "out_refund"
            and move.reversed_entry_id
            and move.currency_id != move.company_currency_id
            and move.reversed_entry_id.currency_id == move.currency_id
        )

    def _l10n_ve_lock_refund_rate_if_needed(self):
        self._l10n_ve_refunds_keeping_origin_rate()._l10n_ve_lock_refund_invoice_currency_rate_from_origin()

    def _l10n_ve_refund_keeps_origin_currency_rate(self):
        """Credit notes keep the origin invoice rate even on a later date."""
        self.ensure_one()
        origin = self.reversed_entry_id
        return bool(
            self.move_type == "out_refund"
            and self.country_code == "VE"
            and origin
            and self.currency_id
            and self.currency_id != self.company_currency_id
            and origin.currency_id == self.currency_id
            and origin.invoice_currency_rate
        )

    def _l10n_ve_lock_refund_invoice_currency_rate_from_origin(self):
        for move in self:
            origin = move.reversed_entry_id
            if (
                move.move_type != "out_refund"
                or not origin
                or move.currency_id == move.company_currency_id
                or origin.currency_id != move.currency_id
                or not origin.invoice_currency_rate
            ):
                continue
            origin_rate = origin.invoice_currency_rate
            if not float_compare(
                move.invoice_currency_rate,
                origin_rate,
                precision_digits=6,
            ):
                continue
            with move.env.protecting([move._fields["invoice_currency_rate"]], move):
                move.with_context(
                    check_move_validity=False,
                    l10n_ve_skip_refund_rate_lock=True,
                ).write({"invoice_currency_rate": origin_rate})
            move.invalidate_recordset(["l10n_ve_inverse_rate"])

    def _l10n_ve_to_company_abs_amount(self):
        self.ensure_one()
        if (
            self.move_type == "out_refund"
            and self.reversed_entry_id
            and self.currency_id != self.company_currency_id
            and self.country_code == "VE"
        ):
            return self._l10n_ve_refund_company_abs_amount_from_origin()
        lines = self.line_ids.filtered(
            lambda line: line.display_type
            in ("product", "tax", "rounding", "global_discount", "discount")
        )
        if lines:
            return abs(sum(lines.mapped("balance")))
        rp_lines = self.line_ids.filtered(
            lambda line: line.account_id.account_type
            in ("asset_receivable", "liability_payable")
        )
        if rp_lines:
            return abs(sum(rp_lines.mapped("balance")))
        return abs(self.amount_total_signed)

    def _l10n_ve_refund_company_abs_amount_from_origin(self):
        self.ensure_one()
        origin = self.reversed_entry_id
        company_cur = self.company_currency_id
        origin_total = abs(origin.amount_total)
        origin_company = origin._l10n_ve_to_company_abs_amount()
        if (
            self.currency_id == origin.currency_id
            and not self.currency_id.is_zero(origin_total)
            and not company_cur.is_zero(origin_company)
        ):
            ratio = abs(self.amount_total) / origin_total
            return company_cur.round(origin_company * ratio)
        origin_date = (
            origin.invoice_date or origin.date or fields.Date.context_today(self)
        )
        return company_cur.round(
            self.currency_id._convert(
                abs(self.amount_total),
                company_cur,
                self.company_id,
                origin_date,
            )
        )

    def _l10n_ve_to_company_abs_untaxed_amount(self):
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda line: line.display_type in ("product", "global_discount", "discount")
            or (line.display_type == "rounding" and not line.tax_repartition_line_id)
        )
        if lines:
            return abs(sum(lines.mapped("balance")))
        return abs(self.amount_untaxed_signed)

    def _l10n_ve_document_base_amount(self, line):
        qty = abs(line.quantity or 0.0)
        discount_factor = 1.0 - (line.discount or 0.0) / 100.0
        return qty * (line.price_unit or 0.0) * discount_factor

    def _l10n_ve_company_subtotal_unrounded_from_origin_line(self, line):
        raw_base = self._l10n_ve_document_base_amount(line)
        if line.currency_id == line.company_currency_id:
            return raw_base
        date = (
            line.move_id.invoice_date
            or line.move_id.date
            or fields.Date.context_today(self)
        )
        return line.currency_id._convert(
            raw_base,
            line.company_currency_id,
            line.company_id,
            date,
            round=False,
        )

    def _l10n_ve_company_price_unit_from_origin_line(self, line):
        if line.currency_id == line.company_currency_id:
            return line.price_unit
        qty = abs(line.quantity or 0.0)
        discount_factor = 1.0 - (line.discount or 0.0) / 100.0
        prec = self.env["decimal.precision"].precision_get("Product Price")
        if qty and discount_factor > 0.0 and line.balance:
            return float_round(
                abs(line.balance) / qty / discount_factor, precision_digits=prec
            )
        if line.price_unit_company_currency:
            return line.price_unit_company_currency
        if not qty:
            return line.price_unit_company_currency or 0.0
        if discount_factor <= 0.0:
            return 0.0
        subtotal = self._l10n_ve_company_subtotal_unrounded_from_origin_line(line)
        return float_round(subtotal / discount_factor / qty, precision_digits=prec)

    def _l10n_ve_find_origin_product_line_for_refund(self, credit_line):
        self.ensure_one()
        origin = self.reversed_entry_id
        if not origin:
            return self.env["account.move.line"]
        origin_products = origin.invoice_line_ids.filtered(
            lambda origin_line: origin_line.display_type == "product"
        )
        price_prec = self.env["decimal.precision"].precision_get("Product Price")
        qty_prec = self.env["decimal.precision"].precision_get(
            "Product Unit of Measure"
        )

        def _same_price(origin_line):
            return not float_compare(
                origin_line.price_unit or 0.0,
                credit_line.price_unit or 0.0,
                precision_digits=price_prec,
            )

        def _same_qty(origin_line):
            return not float_compare(
                abs(origin_line.quantity or 0.0),
                abs(credit_line.quantity or 0.0),
                precision_digits=qty_prec,
            )

        def _same_taxes(origin_line):
            return tuple(sorted(origin_line.tax_ids.ids)) == tuple(
                sorted(credit_line.tax_ids.ids)
            )

        candidates = origin_products.filtered(
            lambda origin_line: _same_taxes(origin_line)
            and _same_price(origin_line)
            and _same_qty(origin_line)
        )
        if len(candidates) == 1:
            return candidates
        if len(candidates) > 1:
            same_name = candidates.filtered(
                lambda origin_line: (origin_line.name or "") == (credit_line.name or "")
            )
            if len(same_name) == 1:
                return same_name
            same_seq = candidates.filtered(
                lambda origin_line: origin_line.sequence == credit_line.sequence
            )
            return same_seq[:1] or same_name[:1] or candidates[:1]
        candidates = origin_products.filtered(
            lambda origin_line: _same_taxes(origin_line) and _same_price(origin_line)
        )
        if len(candidates) == 1:
            return candidates
        if candidates:
            same_seq = candidates.filtered(
                lambda origin_line: origin_line.sequence == credit_line.sequence
            )
            return same_seq[:1] or candidates[:1]
        return self.env["account.move.line"]

    def _l10n_ve_company_subtotal_from_origin_line(self, line):
        if line.currency_id == line.company_currency_id:
            return abs(line.price_subtotal)
        return abs(line.balance)

    def _l10n_ve_company_price_unit_from_refund_line(self, origin_line, credit_line):
        origin_pu = self._l10n_ve_company_price_unit_from_origin_line(origin_line)
        origin_currency = origin_line.currency_id
        if origin_currency.is_zero(origin_line.price_unit):
            return origin_pu
        if credit_line.currency_id != origin_currency:
            return origin_pu
        if not float_compare(
            origin_line.price_unit,
            credit_line.price_unit,
            precision_rounding=origin_currency.rounding,
        ):
            return origin_pu
        return origin_pu * (credit_line.price_unit / origin_line.price_unit)

    def _l10n_ve_company_price_unit_from_foreign_unit(self, price_unit, rate=None):
        """Round foreign unit price to company currency like a native Bs document.

        ``pu_bs = round(pu_usd / invoice_currency_rate, Product Price)`` so the
        same list-price unit converted at the invoice rate matches a VES invoice.
        """
        self.ensure_one()
        if self.currency_id == self.company_currency_id:
            return price_unit or 0.0
        rate = rate if rate is not None else (self.invoice_currency_rate or 0.0)
        if not rate:
            return 0.0
        prec = self.env["decimal.precision"].precision_get("Product Price")
        return float_round((price_unit or 0.0) / rate, precision_digits=prec)

    def _l10n_ve_company_line_subtotal_from_foreign_unit(
        self, price_unit, quantity, discount=0.0, rate=None, taxes=None
    ):
        """Company subtotal from rounded company unit price (native Bs math)."""
        return self._l10n_ve_company_included_line_amounts(
            price_unit,
            quantity,
            discount=discount,
            rate=rate,
            taxes=taxes,
        )["base"]

    def _l10n_ve_company_included_line_amounts(
        self, price_unit, quantity, discount=0.0, rate=None, taxes=None, product=None
    ):
        """Company base and total for one foreign unit price.

        A price-included tax is already inside the unit. The company total is
        that unit converted at the invoice rate. The base is what a document in
        company currency would book for the same unit, so the tax is not added
        a second time.
        """
        self.ensure_one()
        company = self.company_currency_id
        company_pu = self._l10n_ve_company_price_unit_from_foreign_unit(
            price_unit, rate=rate
        )
        discount_factor = 1.0 - ((discount or 0.0) / 100.0)
        gross = company.round(company_pu * (quantity or 0.0) * discount_factor)
        tax_records = taxes or self.env["account.tax"]
        if not any(tax.price_include for tax in tax_records.flatten_taxes_hierarchy()):
            return {"base": gross, "total": gross}
        details = tax_records._get_tax_details(
            price_unit=company_pu * discount_factor,
            quantity=quantity or 0.0,
            precision_rounding=company.rounding,
            rounding_method=self.company_id.tax_calculation_rounding_method,
            product=product,
        )
        return {
            "base": company.round(details["total_excluded"]),
            "total": company.round(details["total_included"]),
        }

    def _l10n_ve_reapply_rate_from_prices(self):
        """Recompute taxes from the lines when only the rate changes.

        Odoo keeps the foreign tax and sets the company amount to
        ``foreign_tax / rate``. With extra price decimals that is not the
        percent of the company base. Recomputing from the prices keeps the
        foreign tax and applies the percent to the company base. A tax amount
        typed by hand stays on Odoo's path.
        """
        self.ensure_one()
        if not self.currency_id or self.currency_id == self.company_currency_id:
            return False
        manual_field = self.env["account.move.line"]._fields.get(
            "l10n_ve_manual_balance_active"
        )
        if not manual_field:
            return True
        return not any(
            line.l10n_ve_manual_balance_active
            for line in self.line_ids
            if line.tax_repartition_line_id
        )

    def _get_rounded_base_and_tax_lines(self, round_from_tax_lines=True):
        if (
            round_from_tax_lines == "reapply_currency_rate"
            and self._l10n_ve_reapply_rate_from_prices()
        ):
            round_from_tax_lines = False
        return super()._get_rounded_base_and_tax_lines(
            round_from_tax_lines=round_from_tax_lines
        )

    def _prepare_product_base_line_for_taxes_computation(self, product_line):
        base_line = super()._prepare_product_base_line_for_taxes_computation(
            product_line
        )
        self._l10n_ve_apply_rounded_foreign_price_unit(product_line, base_line)
        if (
            self.is_invoice(include_receipts=True)
            and self.currency_id != self.company_currency_id
            and product_line.display_type in ("product", "cogs")
            and not self.env.context.get("l10n_ve_unrounded_tax_base")
        ):
            company_pu = None
            if self.move_type in ("out_refund", "in_refund") and self.reversed_entry_id:
                origin_line = self._l10n_ve_find_origin_product_line_for_refund(
                    product_line
                )
                if origin_line:
                    company_pu = self._l10n_ve_company_price_unit_from_refund_line(
                        origin_line, product_line
                    )
                    origin_subtotal = abs(origin_line.balance or 0.0)
                    if origin_line.quantity:
                        company_total = self.company_currency_id.round(
                            origin_subtotal
                            * ((product_line.quantity or 0.0) / origin_line.quantity)
                        )
                    else:
                        company_total = self.company_currency_id.round(origin_subtotal)
                    base_line["l10n_ve_company_total_excluded"] = company_total
            if company_pu is None:
                company_pu = self._l10n_ve_company_price_unit_from_foreign_unit(
                    product_line.price_unit or 0.0
                )
            base_line["l10n_ve_company_price_unit"] = company_pu
        return base_line

    def _l10n_ve_apply_rounded_foreign_price_unit(self, product_line, base_line):
        """Keep foreign (USD) subtotal currency-rounded for document amounts.

        Company (Bs) amounts use ``l10n_ve_company_price_unit`` instead of
        dividing the foreign subtotal by the rate.
        """
        if self.env.context.get("l10n_ve_unrounded_tax_base"):
            return
        if not self.is_invoice(include_receipts=True):
            return
        if self.currency_id == self.company_currency_id:
            return
        if product_line.display_type not in ("product", "cogs"):
            return
        currency = base_line.get("currency_id") or self.currency_id
        quantity = base_line.get("quantity") or 0.0
        discount_factor = 1.0 - ((base_line.get("discount") or 0.0) / 100.0)
        if not quantity or discount_factor <= 0.0:
            return
        foreign_subtotal = currency.round(
            (product_line.price_unit or 0.0) * quantity * discount_factor
        )
        base_line["price_unit"] = foreign_subtotal / quantity / discount_factor
