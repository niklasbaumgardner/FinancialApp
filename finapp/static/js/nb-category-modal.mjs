import { BaseDialog } from "./nb-base-dialog.mjs";
import { html } from "lit";
import "./nb-category.mjs";
import "./nb-radio.mjs";
import { VARIANT_COLOR_LIST } from "./theme.mjs";
import { g } from "./global.mjs";

function toUpper(string) {
  return string.charAt(0).toUpperCase() + string.slice(1);
}

export class CreateCategoryModal extends BaseDialog {
  existingCategories = [];

  static properties = {
    existingCategories: { type: Array },
  };

  static get queries() {
    return {
      dialog: "wa-dialog",
      form: "form",
      input: "wa-input",
      submitButton: "#submit-button",
      cancelButton: "#cancel-button",
    };
  }

  async init() {
    let c = await g.categories;
    this.existingCategories = c.categories;
    this.requestUpdate();

    addEventListener("CategoriesUpdated", this);
  }

  handleEvent(event) {
    switch (event.type) {
      case "CategoriesUpdated": {
        this.existingCategories = event.detail.categories;
        this.requestUpdate();
        break;
      }
    }
  }

  arraysEqual(arr1, arr2) {
    if (arr1 === arr2) return true;
    if (arr1 == null || arr2 == null) return false;
    if (arr1.length !== arr2.length) return false;

    let arr1Sorted = arr1.toSorted((a, b) => a.id - b.id);
    let arr2Sorted = arr2.toSorted((a, b) => a.id - b.id);

    for (let i = 0; i < arr1Sorted.length; ++i) {
      if (arr1Sorted[i].id !== arr2Sorted[i].id) return false;
    }
    return true;
  }

  async handleSubmitClick() {
    if (!this.form.reportValidity()) {
      return true;
    }

    this.submitButton.loading = true;
    this.submitButton.disabled = true;
    let formData = new FormData(this.form);

    let request = await fetch(CREATE_CATEGORY_URL, {
      method: "POST",
      body: formData,
    });
    let data = await request.json();

    this.submitButton.loading = false;
    this.submitButton.disabled = false;
    this.form.reset();

    g.requestCategories();
  }

  render() {
    return html`<wa-dialog
      label="Create a new category"
      @wa-after-show=${this.handleDialogShow}
    >
      <form>
        <div class="wa-stack">
          <wa-input
            id="name"
            label="Category name:"
            placeholder="Food"
            name="name"
            required
          ></wa-input>
          <div class="wa-stack gap-(--wa-space-xs)!">
            <div>Select a color: *</div>
            <div class="wa-cluster">
              ${VARIANT_COLOR_LIST.map(
                (color) =>
                  html`<nb-radio
                    name="color"
                    value=${color}
                    label=${toUpper(color)}
                  ></nb-radio>`,
              )}
            </div>
          </div>
          <wa-card
            ><div>Existing categories:</div>
            <div class="wa-cluster gap-(--wa-space-2xs)!">
              ${this.existingCategories.map(
                (c) =>
                  html`<nb-category .category=${c} editable></nb-category>`,
              )}
            </div></wa-card
          >
          <div class="wa-cluster w-full" slot="footer">
            <wa-button
              id="close-button"
              class="grow"
              appearance="outlined"
              data-dialog="close"
              >Cancel</wa-button
            >
            <wa-button
              id="submit-button"
              class="grow"
              variant="brand"
              @click=${this.handleSubmitClick}
              >Create category</wa-button
            >
          </div>
        </div>
      </form></wa-dialog
    >`;
  }
}

customElements.define("nb-category-modal", CreateCategoryModal);
