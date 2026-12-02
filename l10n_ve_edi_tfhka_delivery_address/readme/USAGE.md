1. Install `l10n_ve_edi_tfhka_delivery_address`.
2. Set a delivery address on the sale order (`partner_shipping_id`) that is
   different from the invoiced partner address.
3. Invoice the order and send it through TFHKA. The fiscal document shows
   `Observaciones` in its additional information. The value starts with
   `DIRECCION DE DESPACHO:` followed by the delivery address.
