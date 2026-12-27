import {PosOrderline} from "@point_of_sale/app/models/pos_order_line";
import {patch} from "@web/core/utils/patch";

function isVenezuelaCompany(order) {
    return (
        order?.company?.country_id?.code === "VE" ||
        order?.company?.account_fiscal_country_id?.code === "VE"
    );
}

function isVenezuelaPriceOnlyProduct(line) {
    return Boolean(line?.product_id?.l10n_ve_pos_allow_price_change);
}

patch(PosOrderline.prototype, {
    set_quantity(quantity, keep_price) {
        let qty = quantity;
        if (
            isVenezuelaCompany(this.order_id) &&
            isVenezuelaPriceOnlyProduct(this) &&
            !this.refunded_orderline_id
        ) {
            const quant =
                typeof quantity === "number"
                    ? quantity
                    : parseFloat(String(quantity || 0));
            if (!Number.isNaN(quant) && Math.abs(quant) > 1) {
                qty = Math.sign(quant) || 1;
            }
        }
        return super.set_quantity(qty, keep_price);
    },
    merge() {
        if (isVenezuelaCompany(this.order_id) && isVenezuelaPriceOnlyProduct(this)) {
            this.order_id.assert_editable();
            if (Math.abs(this.get_quantity()) !== 1) {
                this.set_quantity(Math.sign(this.get_quantity()) || 1, true);
            }
            return;
        }
        return super.merge(...arguments);
    },
});
