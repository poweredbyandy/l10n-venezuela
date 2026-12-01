1. Instale el módulo `l10n_ve_bank_auto_reconcile_oca` (requiere
   `l10n_ve_bank_reconcile_ref` instalado y la regla
   **VE: Match por referencia (pago ? factura)** activa con *Auto-validar*).
2. Abra la conciliación de un diario bancario
   (**Contabilidad → Diarios → BNC → Conciliar**).
3. Pulse **Conciliar automáticamente**: se encolan las líneas pendientes del
   diario y arranca la primera tanda.
4. **Ver cola** muestra las líneas que todavía esperan turno. El cron
   *Conciliación bancaria: procesar cola* continúa el trabajo cada día y se
   reprograma solo mientras queden pendientes.
5. En la búsqueda de líneas de extracto aparece el filtro **En cola**.

Cada línea se procesa en su propio savepoint: si la regla no encuentra un
candidato único, la línea se queda sin conciliar y sale de la cola.
