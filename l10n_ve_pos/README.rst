Venezuela - Point of Sale
==========================

Módulo de localización venezolana para el Punto de Venta (POS).

Funcionalidades
---------------

* En compañías con país Venezuela (VE): la opción de facturar en la pantalla de pago queda siempre activa, no se puede desmarcar y no se descarga automáticamente el PDF de la factura al validar (la factura se genera en contabilidad).
* En las líneas del pedido, el nombre del producto incluye el indicador de alícuota: ``(E)`` exento, ``(G)`` 16%, ``(R)`` 8%, ``(S)`` 31%.
* El cambio de precio en el POS está bloqueado por defecto; se puede habilitar por producto con la opción ``Allow price change in POS`` (``l10n_ve_pos_allow_price_change``). Si además se requiere que ese producto sea de solo precio (cantidad fija en 1 y sin descuento), instalar ``l10n_ve_pos_price_only``.

Créditos
--------

* andyengit
* Odoo Community Association (OCA)
