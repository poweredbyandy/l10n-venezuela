import {OrderSummary} from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import {patch} from "@web/core/utils/patch";

function isVenezuelaCompany(pos) {
    return (
        pos.company?.country_id?.code === "VE" ||
        pos.company?.account_fiscal_country_id?.code === "VE"
    );
}

patch(OrderSummary.prototype, {
    _l10nVeIsPriceOnlyLine(line) {
        return Boolean(line?.product_id?.l10n_ve_pos_allow_price_change);
    },
    async updateSelectedOrderline({key}) {
        const selectedLine = this.pos.get_order()?.get_selected_orderline();
        if (
            isVenezuelaCompany(this.pos) &&
            selectedLine &&
            this._l10nVeIsPriceOnlyLine(selectedLine) &&
            this.pos.numpadMode !== "price"
        ) {
            this.numberBuffer.reset();
            if (key === "Backspace") {
                this._setValue("remove");
            } else {
                this.pos.numpadMode = "price";
            }
            return;
        }
        return await super.updateSelectedOrderline(...arguments);
    },
    handleOrderLineQuantityChange(selectedLine) {
        if (
            isVenezuelaCompany(this.pos) &&
            this._l10nVeIsPriceOnlyLine(selectedLine)
        ) {
            this.numberBuffer.reset();
            this.pos.numpadMode = "price";
            return;
        }
        return super.handleOrderLineQuantityChange(...arguments);
    },
    async updateQuantityNumber() {
        const selectedLine = this.currentOrder.get_selected_orderline();
        if (
            isVenezuelaCompany(this.pos) &&
            this._l10nVeIsPriceOnlyLine(selectedLine)
        ) {
            this.numberBuffer.reset();
            this.pos.numpadMode = "price";
            return true;
        }
        return await super.updateQuantityNumber(...arguments);
    },
    _setValue(val) {
        const {numpadMode} = this.pos;
        const selectedLine = this.currentOrder.get_selected_orderline();
        if (selectedLine) {
            const root = selectedLine.combo_parent_id || selectedLine;
            const priceOnly = this._l10nVeIsPriceOnlyLine(root);
            if (isVenezuelaCompany(this.pos) && priceOnly && val === "remove") {
                this.currentOrder.removeOrderline(root);
                this.numberBuffer.reset();
                this.pos.numpadMode = "quantity";
                return;
            }
            if (
                isVenezuelaCompany(this.pos) &&
                priceOnly &&
                ["quantity", "discount"].includes(numpadMode)
            ) {
                this.numberBuffer.reset();
                this.pos.numpadMode = "price";
                return;
            }
        }
        return super._setValue(...arguments);
    },
});
