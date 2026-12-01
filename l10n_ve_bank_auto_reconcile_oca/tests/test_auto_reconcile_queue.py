# Copyright 2026 andyengit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.addons.l10n_ve_bank_auto_reconcile_oca.models import (
    l10n_ve_bank_reconcile_queue as batch_model,
)


@tagged("post_install", "-at_install")
class TestAutoReconcileQueue(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bank_journal = cls.company_data["default_journal_bank"]
        cls.queue = cls.env["l10n.ve.bank.reconcile.queue"]
        cls.statement_line_model = cls.env["account.bank.statement.line"]

    def _create_lines(self, count):
        return self.statement_line_model.create(
            [
                {
                    "date": "2026-09-01",
                    "journal_id": self.bank_journal.id,
                    "payment_ref": f"ref-{index}",
                    "amount": 10.0 + index,
                }
                for index in range(count)
            ]
        )

    def _queue_entries(self):
        return self.queue.search([("company_id", "=", self.company.id)])

    def test_button_enqueues_pending_lines(self):
        lines = self._create_lines(3)
        with patch.object(type(self.queue), "_trigger_next_batch"):
            action = lines.action_queue_ref_auto_reconcile()
        self.assertEqual(action["tag"], "display_notification")
        ordered = lines.sorted(key=lambda line: (line.date, line.id))
        self.assertEqual(self._queue_entries().statement_line_id, ordered)

    def test_second_click_processes_queue(self):
        lines = self._create_lines(2)
        with patch.object(type(self.queue), "_trigger_next_batch"):
            lines.action_queue_ref_auto_reconcile()
        with patch.object(type(self.queue), "_cron_process_queue") as cron_mock:
            action = lines.action_queue_ref_auto_reconcile()
        cron_mock.assert_called_once()
        self.assertEqual(action["tag"], "display_notification")
        self.assertEqual(len(self._queue_entries()), 2)

    def test_queue_filter(self):
        lines = self._create_lines(1)
        with patch.object(type(self.queue), "_trigger_next_batch"):
            lines.action_queue_ref_auto_reconcile()
        queued = self.statement_line_model.search(
            [("in_auto_reconcile_queue", "=", True), ("id", "in", lines.ids)]
        )
        self.assertEqual(queued, lines)

    def test_batch_stops_at_limit_and_keeps_the_rest(self):
        limit = batch_model.BATCH_LINE_LIMIT
        lines = self._create_lines(limit + 1)
        with patch.object(type(self.queue), "_trigger_next_batch"):
            lines.action_queue_ref_auto_reconcile()
        with patch.object(type(self.queue), "_reconcile_line", return_value=False):
            result = self.queue._process_company_batch(self.company)
        self.assertEqual(result["processed"], limit)
        self.assertEqual(result["remaining"], 1)
        ordered_ids = lines.sorted(key=lambda line: (line.date, line.id)).ids
        self.assertEqual(
            self._queue_entries().statement_line_id.ids, [ordered_ids[-1]]
        )

    def test_failed_reconcile_still_removes_queue_entry(self):
        lines = self._create_lines(1)
        with patch.object(type(self.queue), "_trigger_next_batch"):
            lines.action_queue_ref_auto_reconcile()
        with patch.object(
            type(self.queue), "_reconcile_line", side_effect=UserError("no match")
        ):
            result = self.queue._process_company_batch(self.company)
        self.assertEqual(result["processed"], 1)
        self.assertEqual(result["reconciled"], 0)
        self.assertFalse(self._queue_entries())

    def test_queue_ignores_cancelled_and_reconciled_lines(self):
        line = self._create_lines(1)
        pending = line._pending_reference_reconcile_lines()
        self.assertIn(line, pending)
