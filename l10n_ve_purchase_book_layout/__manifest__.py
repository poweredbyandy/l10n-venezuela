{
    "name": "Venezuelan Purchase Book Layout",
    "summary": "Client column layout for the purchase book",
    "version": "18.0.1.0.1",
    "category": "Accounting/Localizations",
    "author": "andyengit, Odoo Community Association (OCA)",
    "maintainers": ["andyengit"],
    "website": "https://github.com/OCA/l10n-venezuela",
    "license": "AGPL-3",
    "countries": ["ve"],
    "depends": ["l10n_ve_reports"],
    "data": [
        "data/report_paperformat.xml",
        "data/purchase_book_columns.xml",
        "data/pdf_export_templates.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "l10n_ve_purchase_book_layout/static/src/book_report.xml",
            "l10n_ve_purchase_book_layout/static/src/purchase_book.scss",
        ],
        "l10n_ve_reports.assets_pdf_export": [
            "l10n_ve_purchase_book_layout/static/src/purchase_book_pdf.scss",
        ],
    },
    "installable": True,
    "application": False,
}
