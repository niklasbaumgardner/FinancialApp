import { BaseDialog } from "./nb-base-dialog.mjs";
import { html } from "lit";
import "./nb-categories-select.mjs";
import "./nb-pending-transaction.mjs";
import "./budgets.mjs";

const currency = new Intl.NumberFormat(undefined, {
  style: "currency",
  currency: "USD",
});
export class AddTransactionModal extends BaseDialog {
  static properties = {
    budgets: { type: Array },
    categories: { type: Array },
    sharedUsers: { type: Array },
    pendingTransactions: { type: Array },
    pendingTabShown: { type: Boolean },
  };

  static queries = {
    dialog: "wa-dialog",
    form: "form",
    budgetsSelect: "#budgets-select",
    usersSelect: "#user-select",
    submitButton: "#add-transaction-button",
    nameInput: "#name",
    tabGroup: "wa-tab-group",
    pendingTabPanel: "#pending",
    refreshPendingButton: "#refresh-pending-transactions",
    pendingTransactionEls: { all: "nb-pending-transaction" },
  };

  get selectedBudget() {
    let currentBudgetId = this.budgetsSelect?.value;
    if (!currentBudgetId) {
      return null;
    }

    let budget = this.budgets.find((b) => b.id == currentBudgetId);
    return budget;
  }

  get showPendingTransactions() {
    return CURRENT_USER.credentials?.exists || this.pendingTransactions.length;
  }

  constructor() {
    super();

    this.pendingTransactions = [];
  }

  init() {
    this.budgets.sort((a, b) => a.name.localeCompare(b.name));

    document.addEventListener("BudgetsUpdated", this);
  }

  show() {
    super.show();

    const now = Date.now();
    const oneHour = 60 * 60 * 1000;
    if (this.previousOpen && now - this.previousOpen > oneHour) {
      this.handleRefreshPendingTransactionsClick();
    }
    this.previousOpen = now;
  }

  handleEvent(event) {
    switch (event.type) {
      case "BudgetsUpdated": {
        const { active } = event.detail;

        this.updateBudgets(active);
      }
    }
  }

  updateBudgets(budgets) {
    budgets.sort((a, b) => a.name.localeCompare(b.name));

    this.budgets = [];
    this.budgets = budgets;
    this.requestUpdate();
    this.updateComplete.then(() => {
      if (this.budgetsSelect.selectedOptions[0]?.updateDefaultLabel()) {
        this.budgetsSelect.selectionChanged();
      }
    });
  }

  reset() {
    this.submitButton.loading = false;
    this.submitButton.disabled = false;
    this.sharedUsers = [];
    this.form.reset();
    this.hide();
  }

  async handleTransactionAdd() {
    if (!this.form.reportValidity()) {
      return;
    }

    this.submitButton.loading = true;
    this.submitButton.disabled = true;

    let formData = new FormData(this.form);

    let response = await fetch(this.selectedBudget.add_transaction_url, {
      method: "POST",
      body: formData,
    });

    let { transaction } = await response.json();

    document.dispatchEvent(
      new CustomEvent("AddTransaction", {
        bubbles: true,
        composed: true,
        detail: { transaction },
      }),
    );
    document.dispatchEvent(
      new CustomEvent("UpdateBudgets", {
        bubbles: true,
      }),
    );

    this.reset();
  }

  async budgetChange() {
    if (!this.selectedBudget) {
      return;
    }

    let users = [this.selectedBudget.user];
    users.push(...this.selectedBudget.shared_users);
    users.sort((a, b) => a.username.localeCompare(b.username));
    this.sharedUsers = users;
  }

  openCategoriesModal() {
    document.querySelector("nb-category-modal").show();
  }

  budgetOptionsTemplate() {
    return this.budgets.map(
      (b) =>
        html`<wa-option value=${b.id}
          ><span>${b.name}</span> (${currency.format(b.total)})</wa-option
        >`,
    );
  }

  budgetsTemplate() {
    return html`<nb-combobox
      label="Select Budget"
      id="budgets-select"
      required
      @input=${this.budgetChange}
      >${this.budgetOptionsTemplate()}</nb-combobox
    >`;
  }

  sharedUsersOptionsTemplate() {
    if (!this.selectedBudget || !this.sharedUsers) {
      return null;
    }

    return this.sharedUsers.map(
      (u) =>
        html`<wa-option ?selected=${CURRENT_USER.id === u.id} value=${u.id}
          >${u.username}</wa-option
        >`,
    );
  }

  sharedUsersSelectTemplate() {
    return html`<nb-combobox
      id="user-select"
      label="Select user for this transaction"
      name="user"
      ?disabled=${!this.selectedBudget}
      required
      >${this.sharedUsersOptionsTemplate()}</nb-combobox
    >`;
  }

  setPendingTransactions(pendingTransactions) {
    this.pendingTransactionEls.forEach((el) => {
      el.deletePendingTransactionModal?.remove();
      el.deletePendingTransactionModal = null;
    });
    this.pendingTransactions = new Array(pendingTransactions.length).fill({});
    this.updateComplete.then(() => {
      this.pendingTransactions = pendingTransactions;
    });
  }

  async handleRefreshPendingTransactionsClick() {
    this.refreshPendingButton.loading = true;
    this.refreshPendingButton.disabled = true;

    let response = await fetch(API_SYNC_SIMPLEFIN_TRANSACTIONS_URL);
    let data = await response.json();

    let { pending_transactions } = data;
    this.setPendingTransactions(pending_transactions);

    document.dispatchEvent(
      new CustomEvent("UpdatePendingTransactions", {
        bubbles: true,
        composed: true,
        detail: { pendingTransactions: pending_transactions },
      }),
    );

    this.refreshPendingButton.loading = false;
    this.refreshPendingButton.disabled = false;
  }

  tabGroupTemplate() {
    if (this.showPendingTransactions) {
      return html`<wa-tab-group
        id="transactions-tab-group"
        @wa-tab-show=${(e) => {
          if (e.detail.name === "pending") {
            this.pendingTabShown = true;
          }
        }}
      >
        <wa-tab panel="new">New Transaction</wa-tab>
        <wa-tab panel="pending"
          >Pending Transactions (${this.pendingTransactions.length})</wa-tab
        >

        <wa-tab-panel name="new">${this.newTransactionTemplate()}</wa-tab-panel>
        <wa-tab-panel name="pending" id="pending"
          ><div class="wa-stack">
            <wa-button
              id="refresh-pending-transactions"
              appearance="outlined"
              variant="brand"
              @click=${this.handleRefreshPendingTransactionsClick}
              class="w-full"
              >Refresh Pending Transactions</wa-button
            >
            <div>${this.pendingTransactionsTemplate()}</div>
          </div></wa-tab-panel
        >
      </wa-tab-group>`;
    }

    return this.newTransactionTemplate();
  }

  newTransactionTemplate() {
    return html`<form class="wa-stack">
      <input
        name="return-transaction"
        type="text"
        class="hidden!"
        value="True"
        hidden
      />
      <div class="wa-stack">
        <wa-input
          label="Name"
          class="grow"
          type="text"
          id="name"
          name="name"
          placeholder="Spent too much?"
          autocomplete="niklas"
          required
        ></wa-input>
        <div class="wa-cluster flex-nowrap!">
          <wa-input
            label="Amount"
            class="grow min-w-[0]"
            type="number"
            step=".01"
            id="amount"
            name="amount"
            placeholder="0.00"
            autocomplete="niklas"
            required
          ></wa-input>
          <wa-input
            label="Date"
            class="grow min-w-min"
            type="date"
            id="date"
            name="date"
            value=${CURRENT_DATE}
            required
          ></wa-input>
        </div>
      </div>
      ${this.budgetsTemplate()} ${this.sharedUsersSelectTemplate()}
      <div>
        <nb-categories-select
          .categories=${this.categories}
        ></nb-categories-select>
        <wa-button
          appearance="plain"
          variant="brand"
          size="s"
          @click=${this.openCategoriesModal}
          >Create more categories</wa-button
        >
      </div>
    </form>`;
  }

  pendingTransactionsTemplate() {
    if (!this.pendingTabShown) {
      return;
    }

    return this.pendingTransactions.map(
      (t) =>
        html`<nb-pending-transaction
          .transaction=${t}
          .budgets=${this.budgets}
          .categories=${this.categories}
        ></nb-pending-transaction>`,
    );
  }

  footerTemplate() {
    return html`<div class="wa-cluster w-full" slot="footer">
      ${this.cancelButtonTemplate()}<wa-button
        id="add-transaction-button"
        class="grow"
        variant="brand"
        @click=${this.handleTransactionAdd}
        >Add Transaction</wa-button
      >
    </div>`;
  }

  render() {
    return html`<wa-dialog
      id="transactions-dialog"
      class=${this.showPendingTransactions ? "nb-tab-group-dialog" : ""}
      label="Add New Transaction"
      @wa-after-show=${this.handleDialogShow}
      @wa-hide=${this.handleWaHide}
      >${this.tabGroupTemplate()} ${this.footerTemplate()}
    </wa-dialog>`;
  }
}
customElements.define("nb-add-transaction", AddTransactionModal);
