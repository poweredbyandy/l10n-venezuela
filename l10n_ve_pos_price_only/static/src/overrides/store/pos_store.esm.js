import {PosStore} from "@point_of_sale/app/store/pos_store";
import {patch} from "@web/core/utils/patch";

function isVenezuelaCompany(pos) {
    return (
        pos.company?.country_id?.code === "VE" ||
        pos.company?.account_fiscal_country_id?.code === "VE"
    );
}

patch(PosStore.prototype, {
    selectOrderLine(order, line) {
        super.selectOrderLine(...arguments);
        if (!isVenezuelaCompany(this)) {
            return;
        }
        if (line?.product_id?.l10n_ve_pos_allow_price_change) {
            this.numpadMode = "price";
        }
    },
});
