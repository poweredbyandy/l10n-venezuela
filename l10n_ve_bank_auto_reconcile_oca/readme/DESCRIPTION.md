Conciliación bancaria por referencia **bajo demanda**, para Odoo Community.

Mientras `l10n_ve_bank_reconcile_ref` concilia automáticamente al importar el
extracto, este módulo permite decidir **cuándo** se ejecuta la conciliación:
las líneas se encolan y el cron del módulo las procesa en tandas de 100 líneas
o 30 segundos, para no bloquear el servidor con extractos grandes.

Es la versión Community de `l10n_ve_bank_auto_reconcile` (Enterprise), que usa
el widget de conciliación de `account_accountant`.
