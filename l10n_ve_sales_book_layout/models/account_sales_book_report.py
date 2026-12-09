# Part of Odoo. See LICENSE file for full copyright and licensing details.

import copy
import re

from odoo import fields, models
from odoo.tools.misc import format_date

_PERCENT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")

# Columns that are not part of the client spreadsheet.
_HIDDEN_LABELS = frozenset(
    {
        "move_type",
        "document_number",
        "transaction_type",
        "igtf",
        "tax_base_reduced_aliquot",
        "reduced_aliquot",
        "amount_reduced_aliquot",
        "tax_base_extend_aliquot",
        "extend_aliquot",
        "amount_extend_aliquot",
        "third_party_name",
        "third_party_vat",
        "third_party_total_sales_iva",
        "third_party_total_sales_not_iva",
        "third_party_tax_base_general_aliquot",
        "third_party_general_aliquot",
        "third_party_amount_general_aliquot",
        "third_party_tax_base_reduced_aliquot",
        "third_party_reduced_aliquot",
        "third_party_amount_reduced_aliquot",
        "third_party_tax_base_extend_aliquot",
        "third_party_extend_aliquot",
        "third_party_amount_extend_aliquot",
    }
)

_LEADING_LABELS = (
    "index",
    "document_date",
    "document_type",
    "vat",
    "partner_name",
    "invoice_number",
    "correlative",
    "credit_note_number",
    "debit_note_number",
    "number_invoice_affected",
    "total_sales_iva",
)

_TRAILING_LABELS = (
    "date_retention",
    "affected_invoice_date",
    "retention_affected_number",
    "number_retention",
    "iva_retained",
)

_RENAMES = {
    "index": "Nro. Operación",
    "document_date": (
        "Fecha Emisión de Factura, Nota de Débito, Crédito y "
        "Comprobantes de Retención de IVA"
    ),
    "document_type": "Tipo de documento",
    "partner_name": ("Nombre y Apellido, Denominación o Razón Social del Vendedor"),
    "invoice_number": "Número de Factura",
    "correlative": "Números de Control",
    "credit_note_number": "Números de Notas de Crédito",
    "debit_note_number": "Números de Notas de Débito",
    "number_invoice_affected": "Factura Afectada",
    "total_sales_iva": "Total Ventas",
    "total_sales_not_iva": "Exentas",
    "date_retention": "Fecha de Emisión Comprobante de Retención IVA",
    "affected_invoice_date": "Fecha de Emisión de Factura Afectada",
    "retention_affected_number": "Número de Factura Afectada por Retención de IVA",
    "number_retention": "Número de Comprobante de IVA",
    "iva_retained": "Retención de IVA del Comprador",
}

_GENERAL_LABELS = (
    "tax_base_general_aliquot",
    "general_aliquot",
    "amount_general_aliquot",
)

_RETENTION_SUMMARY_LABEL = "Retenciones IVA del período"

_COLUMN_TOTAL_LABELS = (
    "total_sales_iva",
    "tax_base_general_aliquot",
    "amount_general_aliquot",
    "iva_retained",
)

_BASE_LABELS = frozenset(
    {
        "tax_base_general_aliquot",
        "tax_base_reduced_aliquot",
        "tax_base_extend_aliquot",
    }
)
_RATE_LABELS = frozenset(
    {
        "general_aliquot",
        "reduced_aliquot",
        "extend_aliquot",
    }
)
_TAX_LABELS = frozenset(
    {
        "amount_general_aliquot",
        "amount_reduced_aliquot",
        "amount_extend_aliquot",
    }
)

_LAYOUT_VALUE_LABELS = frozenset(
    {
        "document_type",
        "invoice_number",
        "credit_note_number",
        "debit_note_number",
        "affected_invoice_date",
        "retention_affected_number",
        "date_retention",
        "number_retention",
        "iva_retained",
    }
)

# Amounts and document numbers that belong on the invoice row only.
_INVOICE_ONLY_LABELS = frozenset(
    {
        "invoice_number",
        "correlative",
        "credit_note_number",
        "debit_note_number",
        "number_invoice_affected",
        "total_sales_iva",
        "total_sales_not_iva",
        "tax_base_general_aliquot",
        "general_aliquot",
        "amount_general_aliquot",
        "tax_base_reduced_aliquot",
        "reduced_aliquot",
        "amount_reduced_aliquot",
        "tax_base_extend_aliquot",
        "extend_aliquot",
        "amount_extend_aliquot",
    }
)

# Fields that belong on the retention row only.
_RETENTION_ONLY_LABELS = frozenset(
    {
        "date_retention",
        "affected_invoice_date",
        "retention_affected_number",
        "number_retention",
        "iva_retained",
    }
)


class SalesBookReportCustomHandler(models.AbstractModel):
    _inherit = "account.sales.book.report.handler.oca"

    def _custom_options_initializer(self, report, options, previous_options):
        result = super()._custom_options_initializer(
            report, options, previous_options=previous_options
        )
        options["columns"] = self._layout_columns(options.get("columns") or [])
        options["sales_book_layout"] = True
        return result

    def _dynamic_lines_generator(
        self, report, options, all_column_groups_expression_totals, warnings=None
    ):
        lines = super()._dynamic_lines_generator(
            report,
            options,
            all_column_groups_expression_totals,
            warnings=warnings,
        )
        option_columns = options.get("columns") or []
        for _sequence, line in lines:
            self._fill_layout_line(report, options, option_columns, line)
        lines = self._split_invoice_and_retention_lines(report, options, lines)
        self._sort_detail_lines_by_invoice_date(report, options, lines)
        self._add_column_totals_line(report, options, lines)
        self._add_period_retention_summary(report, options, lines)
        self._compact_summary_columns(report, options, lines)
        return lines

    def _layout_columns(self, columns):
        ordered = []
        bucket = []
        current_key = None
        for column in columns:
            key = column.get("column_group_key")
            if bucket and key != current_key:
                ordered.extend(self._layout_column_group(bucket))
                bucket = []
            current_key = key
            bucket.append(column)
        if bucket:
            ordered.extend(self._layout_column_group(bucket))
        return ordered

    def _layout_column_group(self, columns):
        columns = [
            column
            for column in columns
            if column.get("expression_label") not in _HIDDEN_LABELS
        ]
        for column in columns:
            self._rename_layout_column(column)

        by_label = {column.get("expression_label"): column for column in columns}
        used = set()
        ordered = []

        def take(label):
            column = by_label.get(label)
            if column and label not in used:
                ordered.append(column)
                used.add(label)

        for label in _LEADING_LABELS:
            take(label)
        for label in _GENERAL_LABELS:
            take(label)
        take("total_sales_not_iva")
        for label in _TRAILING_LABELS:
            take(label)
        return ordered

    def _rename_layout_column(self, column):
        label = column.get("expression_label")
        if label in _RENAMES:
            column["name"] = _RENAMES[label]
            return
        percent = self._percent_from_name(column.get("name"))
        suffix = f" ({percent})" if percent else ""
        if label in _BASE_LABELS:
            column["name"] = f"Base imponible{suffix}"
        elif label in _RATE_LABELS:
            column["name"] = f"% Alícuota{suffix}"
        elif label in _TAX_LABELS:
            column["name"] = f"Total Impuesto{suffix}"

    def _percent_from_name(self, name):
        match = _PERCENT_RE.search(name or "")
        if not match:
            return ""
        return f"{match.group(1)}%"

    def _fill_layout_line(self, report, options, option_columns, line):
        if line.get("l10n_ve_summary") or not line.get("id"):
            return
        model_name, move_id = report._get_model_info_from_id(line["id"])
        if model_name != "account.move" or not move_id:
            return
        move = self.env["account.move"].browse(move_id)
        values = self._layout_column_values(move, options)
        columns = line.get("columns") or []
        for index, column in enumerate(columns):
            label = column.get("expression_label")
            if label not in values:
                continue
            column_data = (
                option_columns[index] if index < len(option_columns) else column
            )
            amount = label == "iva_retained"
            value = values[label] if amount else (values[label] or "")
            built = report._build_column_dict(value, column_data, options=options)
            # Keep this text. The export formatter skips a cell that already has a name.
            if amount:
                built["name"] = report.with_context(no_format=False).format_value(
                    options,
                    value,
                    "monetary",
                    format_params=built.get("format_params"),
                )
            else:
                built["name"] = value
            if label == "document_type":
                built["class"] = "l10n_ve_doc_fac"
            columns[index] = built
        # The line title is the document number. The layout prints that number
        # in Número de Factura, Nota de Crédito or Nota de Débito instead.
        line["name"] = ""

    def _add_column_totals_line(self, report, options, lines):
        """Bold sums under total sales, taxable base, tax and buyer IVA retention."""
        option_columns = options.get("columns") or []
        totals = dict.fromkeys(_COLUMN_TOTAL_LABELS, 0.0)
        insert_at = len(lines)
        for index, (_sequence, line) in enumerate(lines):
            if line.get("l10n_ve_summary"):
                insert_at = index
                break
            for label in _COLUMN_TOTAL_LABELS:
                totals[label] += self._line_amount(line, options, label)
        currency = self.env.company.currency_id
        columns = []
        for column in option_columns:
            label = column.get("expression_label")
            if label in totals:
                columns.append(
                    report._build_column_dict(
                        currency.round(totals[label]),
                        column,
                        options=options,
                    )
                )
            else:
                columns.append(report._build_column_dict(None, column, options=options))
        lines.insert(
            insert_at,
            (
                0,
                {
                    "id": report._get_generic_line_id(None, None, markup="total"),
                    "name": "",
                    "columns": columns,
                    "level": 2,
                    "unfoldable": False,
                    "class": "total",
                    "l10n_ve_column_total": True,
                },
            ),
        )

    def _compact_summary_columns(self, report, options, lines):
        """Keep summary amounts in the cells next to the row title on Excel export."""
        option_columns = options.get("columns") or []
        monetary_column = next(
            (
                column
                for column in option_columns
                if column.get("figure_type") == "monetary"
            ),
            None,
        )
        if not monetary_column:
            return
        for _sequence, line in lines:
            if not line.get("l10n_ve_summary_values"):
                continue
            packed = []
            for index, column in enumerate(line.get("columns") or []):
                if index >= len(option_columns):
                    break
                value = column.get("no_format")
                if isinstance(value, bool) or not isinstance(value, int | float):
                    continue
                packed.append(
                    report._build_column_dict(
                        value,
                        option_columns[index],
                        options=options,
                    )
                )
            retention_value = line["l10n_ve_summary_values"].get("retention_value")
            if isinstance(retention_value, int | float) and not isinstance(
                retention_value, bool
            ):
                packed.append(
                    report._build_column_dict(
                        retention_value,
                        monetary_column,
                        options=options,
                    )
                )
            line["columns"] = packed

    def _add_period_retention_summary(self, report, options, lines):
        """Show the period IVA retention total on the summary, as in the spreadsheet."""
        total = 0.0
        summary_lines = []
        for _sequence, line in lines:
            if line.get("l10n_ve_column_total"):
                continue
            if line.get("l10n_ve_summary_values"):
                summary_lines.append(line)
                continue
            if line.get("l10n_ve_summary"):
                continue
            total += self._line_amount(line, options, "iva_retained")
        if not summary_lines:
            return
        currency = self.env.company.currency_id
        formatted = report.format_value(options, currency.round(total), "monetary")
        for line in summary_lines:
            values = line["l10n_ve_summary_values"]
            values["retention_label"] = _RETENTION_SUMMARY_LABEL
            line_id = line.get("id") or ""
            if "resume_general" in line_id or "resume_total" in line_id:
                values["retention"] = formatted
                values["retention_value"] = currency.round(total)
            else:
                values["retention"] = ""

    def _line_amount(self, line, options, label):
        columns = line.get("columns") or []
        option_columns = options.get("columns") or []
        for index, column in enumerate(columns):
            if index >= len(option_columns):
                break
            if option_columns[index].get("expression_label") != label:
                continue
            value = column.get("no_format")
            if isinstance(value, int | float):
                return value
        return 0.0

    def _layout_column_values(self, move, options):
        number = move.name or ""
        kind = self._determinate_type_for_move(move)
        retention = self._get_retention_iva_values(move, options)
        values = {
            "document_type": "FAC",
            "invoice_number": number if kind not in ("NC", "ND") else "",
            "credit_note_number": number if kind == "NC" else "",
            "debit_note_number": number if kind == "ND" else "",
            "date_retention": retention.get("date_retention") or "",
            "number_retention": retention.get("number_retention") or "",
            "iva_retained": retention.get("iva_retained") or 0.0,
            "affected_invoice_date": "",
            "retention_affected_number": "",
        }
        has_retention = bool(
            values["date_retention"]
            or values["number_retention"]
            or values["iva_retained"]
        )
        if not has_retention:
            return values
        target = self._retention_affected_move(move)
        if target.invoice_date:
            values["affected_invoice_date"] = format_date(
                self.env, target.invoice_date, date_format="dd/MM/yyyy"
            )
        values["retention_affected_number"] = target.name or ""
        return values

    def _split_invoice_and_retention_lines(self, report, options, lines):
        """Show the invoice and its IVA retention as separate rows."""
        split_lines = []
        for sequence, line in lines:
            if line.get("l10n_ve_summary") or not line.get("id"):
                split_lines.append((sequence, line))
                continue
            move = self._move_from_line(report, line)
            invoice_date = (move.invoice_date or move.date) if move else None
            line["l10n_ve_doc_kind"] = "FAC"
            line["l10n_ve_sort_date"] = invoice_date
            retention_date = (
                self._earliest_retention_date(move, options) if move else None
            )
            has_retention = self._line_has_retention(line)
            outside = bool(move) and self._l10n_ve_move_outside_book_period(
                move, options
            )
            if has_retention and not outside:
                retention_line = copy.deepcopy(line)
            elif has_retention:
                retention_line = line
            else:
                retention_line = None
            if not (has_retention and outside):
                self._blank_columns(line, _RETENTION_ONLY_LABELS)
                split_lines.append((sequence, line))
            if not retention_line:
                continue
            self._apply_document_kind(retention_line, "RET")
            self._blank_columns(retention_line, _INVOICE_ONLY_LABELS)
            self._copy_column_name(retention_line, "date_retention", "document_date")
            retention_line["l10n_ve_sort_date"] = retention_date or invoice_date
            if retention_line is not line and move:
                retention_line["id"] = report._get_generic_line_id(
                    "account.move",
                    move.id,
                    markup="sales_book_retention",
                )
            split_lines.append((sequence, retention_line))
        return split_lines

    def _line_has_retention(self, line):
        if self._column_name(line, "date_retention"):
            return True
        if self._column_name(line, "number_retention"):
            return True
        amount = self._column_amount(line, "iva_retained")
        return bool(amount)

    def _apply_document_kind(self, line, kind):
        css = "l10n_ve_doc_fac" if kind == "FAC" else "l10n_ve_doc_ret"
        line["l10n_ve_doc_kind"] = kind
        for column in line.get("columns") or []:
            if column.get("expression_label") != "document_type":
                continue
            column["name"] = kind
            column["no_format"] = kind
            column["class"] = css
            break

    def _blank_columns(self, line, labels):
        for column in line.get("columns") or []:
            if column.get("expression_label") not in labels:
                continue
            column["name"] = ""
            column["no_format"] = None
            column["is_zero"] = True

    def _column_name(self, line, label):
        for column in line.get("columns") or []:
            if column.get("expression_label") == label:
                return column.get("name") or ""
        return ""

    def _column_amount(self, line, label):
        for column in line.get("columns") or []:
            if column.get("expression_label") != label:
                continue
            value = column.get("no_format")
            if isinstance(value, bool) or not isinstance(value, int | float):
                return 0.0
            return value
        return 0.0

    def _copy_column_name(self, line, source_label, target_label):
        text = self._column_name(line, source_label)
        for column in line.get("columns") or []:
            if column.get("expression_label") != target_label:
                continue
            column["name"] = text
            column["no_format"] = text
            break

    def _earliest_retention_date(self, move, options):
        if (
            not hasattr(move, "retention_iva_line_ids")
            or not move.retention_iva_line_ids
        ):
            return None
        ret_lines = (
            move.retention_iva_line_ids.filtered(
                lambda line: line.retention_id.state == "emitted"
            )
            if move.state == "posted"
            else move.retention_iva_line_ids
        )
        dates = []
        for ret_line in ret_lines:
            retention = ret_line.retention_id
            if (
                not retention
                or not retention.date
                or self._l10n_ve_skip_retention_line(retention, options, "sale")
            ):
                continue
            dates.append(retention.date)
        return min(dates) if dates else None

    def _sort_detail_lines_by_invoice_date(self, report, options, lines):
        """Order detail lines by the invoice emission date, oldest first."""
        split_at = len(lines)
        for index, (_sequence, line) in enumerate(lines):
            if line.get("l10n_ve_summary"):
                split_at = index
                break
        detail = lines[:split_at]
        detail.sort(key=lambda item: self._invoice_sort_key(report, item[1]))
        self._renumber_operation_index(report, options, detail)
        lines[:split_at] = detail

    def _invoice_sort_key(self, report, line):
        move = self._move_from_line(report, line)
        fallback = fields.Date.from_string("9999-12-31")
        sort_date = line.get("l10n_ve_sort_date")
        if not sort_date and move:
            sort_date = move.invoice_date or move.date
        return (
            sort_date or fallback,
            1 if line.get("l10n_ve_doc_kind") == "RET" else 0,
            move.id if move else 0,
        )

    def _move_from_line(self, report, line):
        line_id = line.get("id")
        if not line_id:
            return self.env["account.move"]
        model_name, move_id = report._get_model_info_from_id(line_id)
        if model_name != "account.move" or not move_id:
            return self.env["account.move"]
        return self.env["account.move"].browse(move_id)

    def _renumber_operation_index(self, report, options, detail_lines):
        option_columns = options.get("columns") or []
        index_at = next(
            (
                index
                for index, column in enumerate(option_columns)
                if column.get("expression_label") == "index"
            ),
            None,
        )
        if index_at is None:
            return
        for number, (_sequence, line) in enumerate(detail_lines, start=1):
            columns = line.get("columns") or []
            if index_at >= len(columns):
                continue
            built = report._build_column_dict(
                number, option_columns[index_at], options=options
            )
            built["name"] = str(number)
            columns[index_at] = built

    def _retention_affected_move(self, move):
        if getattr(move.journal_id, "is_debit", False):
            origin = getattr(move, "debit_origin_id", False)
            if origin:
                return origin
        origin = getattr(move, "reversed_entry_id", False)
        if origin:
            return origin
        return move
