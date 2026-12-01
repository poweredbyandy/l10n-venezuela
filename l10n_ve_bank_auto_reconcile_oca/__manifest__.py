# Copyright 2026 andyengit
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

{
    "name": "Venezuela Bank Auto Reconcile (OCA)",
    "summary": "Conciliación bancaria por referencia en cola, solo al pulsar "
    "el botón (Community)",
    "version": "18.0.1.0.0",
    "category": "Accounting/Accounting",
    "author": "andyengit, Odoo Community Association (OCA)",
    "maintainer": "andyengit",
    "website": "https://github.com/OCA/l10n-venezuela",
    "license": "AGPL-3",
    "depends": [
        "account_statement_base",
        "l10n_ve_bank_reconcile_ref",
    ],
    "data": [
        "security/ir.model.access.csv",
        "security/l10n_ve_bank_reconcile_queue_security.xml",
        "data/ir_cron_data.xml",
        "views/l10n_ve_bank_reconcile_queue_views.xml",
        "views/account_bank_statement_line_views.xml",
    ],
    "installable": True,
    "application": False,
}
