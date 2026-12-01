La conciliación la hacen las reglas de conciliación con *Auto-validar*
marcado. Revise **Contabilidad → Configuración → Modelos de conciliación**:

- **VE: Match por referencia (pago ? factura)** (la crea
  `l10n_ve_bank_reconcile_ref`)
- Longitudes de sufijo, por ejemplo `6,4`
- Buscar en etiqueta y referencia
- Conciliar pagos antes que facturas

No hace falta activar ningún cron adicional: el botón lanza la primera tanda y
el cron del módulo se reprograma solo mientras queden líneas en la cola.
