class Global {
  #categories = null;
  #budgets = null;

  constructor() {
    addEventListener("UpdateBudgets", this);
    addEventListener("UpdateCategories", this);

    this.#categories = this.#requestCategories();
    this.#budgets = this.#requestBudgets();
  }

  handleEvent(event) {
    if (event.type === "UpdateBudgets") {
      this.requestBudgets();
    } else if (event.type === "UpdateCategories") {
      this.requestCategories();
    }
  }

  get categories() {
    return this.#categories;
  }

  get budgets() {
    return this.#budgets;
  }

  async #requestBudgets() {
    const response = await fetch(GET_BUDGETS_URL);
    const { budgets, active, inactive } = await response.json();

    budgets.sort((a, b) => a.name.localeCompare(b.name));
    active.sort((a, b) => a.name.localeCompare(b.name));
    inactive.sort((a, b) => a.name.localeCompare(b.name));

    document.dispatchEvent(
      new CustomEvent("BudgetsUpdated", {
        bubbles: true,
        detail: { budgets, active, inactive },
      }),
    );

    return { budgets, active, inactive };
  }

  requestBudgets() {
    this.#budgets = this.#requestBudgets();
    return this.#budgets;
  }

  async #requestCategories() {
    const response = await fetch(GET_CATEGORIES_URL);
    const { categories, active, inactive } = await response.json();

    categories.sort((a, b) => a.name.localeCompare(b.name));
    active.sort((a, b) => a.name.localeCompare(b.name));
    inactive.sort((a, b) => a.name.localeCompare(b.name));

    document.dispatchEvent(
      new CustomEvent("CategoriesUpdated", {
        bubbles: true,
        detail: { categories, active, inactive },
      }),
    );

    return { categories, active, inactive };
  }

  requestCategories() {
    this.#categories = this.#requestCategories();
    return this.#categories;
  }
}

const g = new Global();
export { g };
