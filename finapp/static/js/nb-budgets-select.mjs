import { html } from "lit";
import { ifDefined } from "lit/directives/if-defined.js";
import "./nb-combobox.mjs";
import { NikElement } from "./nik-element.mjs";
import { g } from "./global.mjs";

const currency = new Intl.NumberFormat(undefined, {
  style: "currency",
  currency: "USD",
});

export class BudgetsSelect extends NikElement {
  budgets = [];
  required = true;

  static properties = {
    budgets: { type: Array },
    value: { type: Array },
    selected: { type: String },
    size: { type: String },
    required: { type: Boolean },
  };

  static get queries() {
    return {
      select: "nb-combobox",
    };
  }

  get selectedBudget() {
    let currentBudgetId = this.value;
    if (!currentBudgetId) {
      return null;
    }

    let budget = this.budgets.find((b) => b.id === currentBudgetId);
    return budget;
  }

  get value() {
    return this.select?.value ?? this.selected;
  }

  async init() {
    let budgets = await g.budgets;
    this.budgets = budgets.active;
    this.requestUpdate();
    this.updateComplete.then(() => {
      if (this.select.selectedOptions[0]?.updateDefaultLabel()) {
        this.select.selectionChanged();
      }
    });

    addEventListener("BudgetsUpdated", this);
  }

  handleEvent(event) {
    switch (event.type) {
      case "BudgetsUpdated": {
        this.budgets = event.detail.active;
        this.requestUpdate();
        this.updateComplete.then(() => {
          if (this.select.selectedOptions[0]?.updateDefaultLabel()) {
            this.select.selectionChanged();
          }
        });
        break;
      }
    }
  }

  render() {
    return html`<nb-combobox
      label="Select Budget"
      name="budget"
      ?required=${this.required}
      size=${ifDefined(this.size)}
      >${this.budgets.map(
        (b) =>
          html`<wa-option value=${b.id} ?selected=${this.selected === b.id}
            ><span>${b.name}</span> (${currency.format(b.total)})</wa-option
          >`,
      )}</nb-combobox
    >`;
  }
}

customElements.define("nb-budgets-select", BudgetsSelect);
