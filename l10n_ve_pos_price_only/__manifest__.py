# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    "name": "Venezuela - POS Price-Only Products",
    "summary": (
        "Restringe productos del POS a solo cambio de precio "
        "(cantidad fija en 1 y sin descuento)."
    ),
    "website": "https://github.com/OCA/l10n-venezuela",
    "countries": ["ve"],
    "version": "18.0.1.0.0",
    "author": "andyengit, Odoo Community Association (OCA)",
    "maintainers": ["andyengit"],
    "category": "Point of Sale/Localizations",
    "depends": [
        "l10n_ve_pos",
    ],
    "data": [],
    "assets": {
        "point_of_sale._assets_pos": [
            "l10n_ve_pos_price_only/static/src/**/*.esm.js",
        ],
    },
    "license": "AGPL-3",
    "installable": True,
    "application": False,
}
