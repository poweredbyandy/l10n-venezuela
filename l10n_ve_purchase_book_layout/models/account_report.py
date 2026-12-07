# Part of Odoo. See LICENSE file for full copyright and licensing details.

import base64
import io

from PIL import Image

from odoo import models

_LOGO_HEIGHT = 100
_LOGO_MAX_WIDTH = 260


class AccountReport(models.Model):
    _inherit = "account.report"

    def export_to_pdf(self, options):
        if self._is_client_purchase_book():
            return super(
                AccountReport, self.with_context(l10n_ve_purchase_book_oficio=True)
            ).export_to_pdf(options)
        return super().export_to_pdf(options)

    def _inject_report_into_xlsx_sheet(self, options, workbook, sheet):
        super()._inject_report_into_xlsx_sheet(options, workbook, sheet)
        if not self._is_client_purchase_book():
            return
        self._insert_purchase_book_logo(sheet)
        self._widen_narrow_purchase_book_columns(sheet, options)

    def _widen_narrow_purchase_book_columns(self, sheet, options):
        """Give date and amount columns enough width to show their values."""
        last_col = len(options.get("columns") or [])
        for col in range(1, last_col + 1):
            width = 8.43
            try:
                width = sheet.col_info[col][0]
            except (AttributeError, KeyError, IndexError, TypeError):
                width = 8.43
            if width < 16:
                sheet.set_column(col, col, 16)

    def _is_client_purchase_book(self):
        purchase_book = self.env.ref(
            "l10n_ve_reports.purchases_book_report", raise_if_not_found=False
        )
        return bool(purchase_book) and self == purchase_book

    def _insert_purchase_book_logo(self, sheet):
        company = self.env.company
        if not company.logo:
            return
        image = self._purchase_book_logo_stream(company.logo)
        if not image:
            return
        sheet.set_row(0, 82)
        sheet.insert_image(
            0,
            0,
            "logo.png",
            {
                "image_data": image,
                "x_offset": 6,
                "y_offset": 4,
            },
        )
        # Keep the stream alive until the workbook is closed.
        sheet.purchase_book_logo_stream = image

    def _purchase_book_logo_stream(self, logo):
        try:
            raw = base64.b64decode(logo)
            image = Image.open(io.BytesIO(raw)).convert("RGBA")
        except (OSError, ValueError):
            return None
        width, height = image.size
        if not width or not height:
            return None
        scale = _LOGO_HEIGHT / height
        if width * scale > _LOGO_MAX_WIDTH:
            scale = _LOGO_MAX_WIDTH / width
        resized = image.resize(
            (max(int(width * scale), 1), max(int(height * scale), 1)),
            Image.Resampling.LANCZOS,
        )
        stream = io.BytesIO()
        resized.save(stream, format="PNG")
        stream.seek(0)
        return stream


class IrActionsReport(models.Model):
    _inherit = "ir.actions.report"

    def get_paperformat(self):
        if self.env.context.get("l10n_ve_purchase_book_oficio"):
            paperformat = self.env.ref(
                "l10n_ve_purchase_book_layout.paperformat_purchase_book_oficio",
                raise_if_not_found=False,
            )
            if paperformat:
                return paperformat
        return super().get_paperformat()
