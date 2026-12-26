# Part of Odoo. See LICENSE file for full copyright and licensing details.
{
    "name": "Venezuela - RIF Widget en Punto de Venta",
    "summary": "Carga el widget RIF/CI en el formulario de cliente del POS",
    "website": "https://github.com/OCA/l10n-venezuela",
    "countries": ["ve"],
    "version": "18.0.1.0.0",
    "author": "andyengit, Odoo Community Association (OCA)",
    "maintainers": ["andyengit"],
    "category": "Point of Sale/Localizations",
    "depends": [
        "l10n_ve_pos",
        "l10n_ve_rif_widget",
    ],
    "assets": {
        "point_of_sale._assets_pos": [
            "l10n_ve_rif_widget/static/src/js/rif_field.js",
            "l10n_ve_rif_widget/static/src/xml/rif_field.xml",
            "l10n_ve_rif_widget/static/src/scss/rif_field.scss",
        ],
    },
    "auto_install": True,
    "license": "AGPL-3",
    "installable": True,
    "application": False,
}
