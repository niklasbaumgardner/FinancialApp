import { html } from "lit";
import { ifDefined } from "lit/directives/if-defined.js";
import "./nb-combobox.mjs";
import { NikElement } from "./nik-element.mjs";
import { g } from "./global.mjs";
import { repeat } from "lit/directives/repeat.js";

const currency = new Intl.NumberFormat(undefined, {
  style: "currency",
  currency: "USD",
});

export class BudgetsSelect extends NikElement {
  static properties = {
    budgets: { type: Array },
    value: { type: Array },
    selectedBudget: { type: String },
    selectedUser: { type: String },
    size: { type: String },
    required: { type: Boolean },
    withUsers: { type: Boolean, attribute: "with-users" },
    sharedUsers: { type: Array },
  };

  static get queries() {
    return {
      select: "nb-combobox",
      usersSelect: "#user-select",
    };
  }

  constructor() {
    super();

    this.budgets = [];
    this.required = true;
    this.sharedUsers = [];
  }

  get currentBudget() {
    let currentBudgetId = this.budgetValue;
    if (!currentBudgetId) {
      return null;
    }

    let budget = this.budgets.find((b) => b.id === currentBudgetId);
    return budget;
  }

  get budgetValue() {
    return this.select?.value ?? this.selectedBudget;
  }

  get currentUser() {
    let currentUserId = this.userValue;
    if (!currentUserId) {
      return null;
    }
  }

  get userValue() {
    return this.usersSelect?.value ?? this.selectedUser;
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

    if (this.selectedUser) {
      this.budgetChange();
    }

    addEventListener("BudgetsUpdated", this);
  }

  reset() {
    this.select.value = this.selectedBudget;
    if (this.withUsers) {
      this.usersSelect.value = this.selectedUser;
    }
    this.sharedUsers = [];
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

  async budgetChange() {
    if (!this.currentBudget) {
      return;
    }

    let users = [this.currentBudget.user, ...this.currentBudget.shared_users];
    users.sort((a, b) => a.username.localeCompare(b.username));

    const currentUserId = this.userValue ?? CURRENT_USER.id;
    const matchedUser =
      users.find((u) => u.id === currentUserId) ??
      users.find((u) => u.id === CURRENT_USER.id) ??
      users[0];

    const targetUserId = matchedUser?.id ?? "";
    this.sharedUsers = users;

    await this.updateComplete;

    if (this.usersSelect) {
      await this.usersSelect.updateComplete;
      this.usersSelect.value = targetUserId;
      this.usersSelect.inputValue = matchedUser?.username ?? "";
      this.usersSelect.updateFilteredOptions();

      const firstSelected = this.usersSelect.selectedOptions[0];
      if (firstSelected?.updateDefaultLabel()) {
        this.usersSelect.selectionChanged();
      }
    }
  }

  usersTemplate() {
    if (!this.withUsers) {
      return null;
    }

    const targetUserId = this.selectedUser ?? CURRENT_USER.id;

    return html`<nb-combobox
      id="user-select"
      label="Select user for this transaction"
      name="user"
      ?disabled=${!this.currentBudget}
      required
      >${this.sharedUsersOptionsTemplate(targetUserId)}</nb-combobox
    >`;
  }

  sharedUsersOptionsTemplate(targetUserId) {
    return this.sharedUsers.map(
      (u) =>
        html`<wa-option ?selected=${u.id === targetUserId} value=${u.id}
          >${u.username}</wa-option
        >`,
    );
  }

  render() {
    return html`<nb-combobox
        label="Select Budget"
        name="budget"
        ?required=${this.required}
        size=${ifDefined(this.size)}
        @input=${this.budgetChange}
        >${this.budgets.map(
          (b) =>
            html`<wa-option
              value=${b.id}
              ?selected=${this.selectedBudget === b.id}
              ><span>${b.name}</span> (${currency.format(b.total)})</wa-option
            >`,
        )}</nb-combobox
      >${this.usersTemplate()}`;
  }
}

customElements.define("nb-budgets-select", BudgetsSelect);
