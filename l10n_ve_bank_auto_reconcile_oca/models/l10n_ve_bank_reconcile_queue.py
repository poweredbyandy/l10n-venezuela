# Copyright 2026 andyengit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import logging
import time

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

BATCH_LINE_LIMIT = 100
BATCH_SECONDS = 30


class L10nVeBankReconcileQueue(models.Model):
    _name = "l10n.ve.bank.reconcile.queue"
    _description = "Bank Reconcile Queue"
    _order = "statement_date, id"

    statement_line_id = fields.Many2one(
        comodel_name="account.bank.statement.line",
        string="Línea de extracto",
        required=True,
        ondelete="cascade",
        index=True,
    )
    company_id = fields.Many2one(
        related="statement_line_id.company_id",
        store=True,
        index=True,
    )
    journal_id = fields.Many2one(
        related="statement_line_id.journal_id",
        store=True,
    )
    statement_date = fields.Date(
        related="statement_line_id.date",
        store=True,
    )
    payment_ref = fields.Char(related="statement_line_id.payment_ref")
    partner_id = fields.Many2one(related="statement_line_id.partner_id")
    currency_id = fields.Many2one(related="statement_line_id.currency_id")
    amount = fields.Monetary(related="statement_line_id.amount")

    _sql_constraints = [
        (
            "statement_line_uniq",
            "unique(statement_line_id)",
            "La línea de extracto ya está en la cola.",
        ),
    ]

    @api.model
    def _cron_process_queue(self):
        """Procesa una tanda y reprograma el cron solo si quedan líneas."""
        entry = self.search([], limit=1)
        if not entry:
            return
        result = self._process_company_batch(entry.company_id)
        if result["remaining"] or self.search_count([]):
            self._trigger_next_batch()

    @api.model
    def _trigger_next_batch(self):
        cron = self.env.ref(
            "l10n_ve_bank_auto_reconcile_oca.ir_cron_bank_reconcile_queue",
            raise_if_not_found=False,
        )
        if cron:
            cron._trigger()

    @api.model
    def _reference_rules(self, company):
        """Reglas de conciliación por referencia activas de la compañía."""
        return self.env["account.reconcile.model"].search(
            [
                ("rule_type", "=", "invoice_matching"),
                ("company_id", "=", company.id),
                ("active", "=", True),
                ("match_ref_suffix_enabled", "=", True),
            ],
            order="sequence, id",
        )

    @api.model
    def _reconcile_line(self, line, rules):
        """Concilia la línea solo si la regla encuentra un único candidato."""
        if not rules or line.is_reconciled:
            return False
        res = rules._apply_rules(line, line._retrieve_partner())
        if not res or res.get("allow_auto_reconcile") is False:
            return False
        amls = res.get("amls")
        if not amls or len(amls) != 1:
            return False
        line._do_auto_reconcile(rules)
        line.invalidate_recordset(["is_reconciled"])
        return line.is_reconciled

    @api.model
    def _process_company_batch(self, company):
        """Concilia una tanda de la cola y luego la vacía.

        Procesa hasta BATCH_LINE_LIMIT líneas o 30 segundos de trabajo.
        """
        entries = self.with_company(company).search(
            [("company_id", "=", company.id)],
            order="statement_date, id",
        )
        rules = self._reference_rules(company)
        started = time.monotonic()
        processed = 0
        reconciled_count = 0
        for entry in entries:
            if (
                processed >= BATCH_LINE_LIMIT
                or time.monotonic() - started >= BATCH_SECONDS
            ):
                break
            try:
                line = entry.statement_line_id
                if line and not line.is_reconciled and line.state != "cancel":
                    try:
                        with self.env.cr.savepoint():
                            if self._reconcile_line(line, rules):
                                reconciled_count += 1
                    except UserError as error:
                        _logger.info(
                            "Statement line %s left for manual reconciliation: %s",
                            line.id,
                            error,
                        )
            finally:
                entry.unlink()
            processed += 1
        remaining = self.search_count([("company_id", "=", company.id)])
        _logger.info(
            "Bank reference reconcile batch company %s: processed %s, "
            "reconciled %s, remaining %s",
            company.id,
            processed,
            reconciled_count,
            remaining,
        )
        return {
            "processed": processed,
            "reconciled": reconciled_count,
            "remaining": remaining,
        }
