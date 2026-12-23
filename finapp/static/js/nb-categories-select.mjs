import { html } from "lit";
import { ifDefined } from "lit/directives/if-defined.js";
import { Combobox } from "./nb-combobox.mjs";
import { NikElement } from "./nik-element.mjs";
import "./nb-category.mjs";
import { g } from "./global.mjs";

let sheetPromise;
function getCategorySheet() {
  sheetPromise ??= fetch(STATIC_FILE_MAP["nb-category"])
    .then((r) => r.text())
    .then((css) => {
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(css);
      return sheet;
    })
    .catch((e) => {
      sheetPromise = null;
      throw e;
    });
  return sheetPromise;
}
getCategorySheet();

export class BaseCombobox extends Combobox {
  constructor() {
    super();
    this.getTag = this.getTagFunction;
  }

  async connectedCallback() {
    super.connectedCallback();

    let categorySheet = await getCategorySheet();
    this.shadowRoot.adoptedStyleSheets = [
      categorySheet,
      ...this.shadowRoot.adoptedStyleSheets,
    ];
  }

  getTagFunction(slOption, index) {
    let nbCategory = slOption.querySelector("nb-category");

    return html`<nb-category
      .category=${nbCategory.category}
      removable
    ></nb-category>`;
  }

  handleTagRemove(event, directOption) {
    event.stopPropagation();

    if (this.disabled) return;

    this.valueHasChanged = true;
    this.hasInteracted = true;

    let option = directOption;
    if (!option) {
      const tagElement = event.target.closest("nb-category");
      if (tagElement) {
        const tagsContainer = this.shadowRoot?.querySelector('[part="tags"]');
        if (tagsContainer) {
          const allTags = Array.from(tagsContainer.children);
          const index = allTags.indexOf(tagElement);
          if (index >= 0 && index < this.selectedOptions.length) {
            option = this.selectedOptions[index];
          }
        }
      }
    }

    if (option) {
      this.toggleOptionSelection(option, false);

      // Emit after updating
      this.updateComplete.then(() => {
        this.dispatchEvent(
          new InputEvent("input", { bubbles: true, composed: true }),
        );
        this.dispatchEvent(
          new Event("change", { bubbles: true, composed: true }),
        );
      });
    }
  }
}

customElements.define("nb-base-combobox", BaseCombobox);

export class CategoriesSelect extends NikElement {
  static properties = {
    categories: { type: Array },
    value: { type: Array },
    selected: { type: Array },
    size: { type: String },
  };

  static get queries() {
    return {
      select: "nb-base-combobox",
    };
  }

  constructor() {
    super();

    this.categories = [];
  }

  get value() {
    let arrOfStrings = this.select?.value;
    if (arrOfStrings) {
      // Convert to array of ints
      return arrOfStrings;
    } else {
      return [];
    }
  }

  async init() {
    let categories = await g.categories;
    this.categories = categories.active;
    this.requestUpdate();

    addEventListener("CategoriesUpdated", this);
  }

  handleEvent(event) {
    switch (event.type) {
      case "CategoriesUpdated": {
        this.categories = event.detail.active;
        this.requestUpdate();
        break;
      }
    }
  }

  render() {
    return html`<nb-base-combobox
      label="Select Categories"
      name="categories"
      max-options-visible="0"
      size=${ifDefined(this.size)}
      multiple
      with-clear
      >${this.categories.map(
        (c) =>
          html`<wa-option
            value="${c.id}"
            ?selected=${this.selected?.includes(c.id)}
            ><nb-category .category=${c}></nb-category
          ></wa-option>`,
      )}</nb-base-combobox
    >`;
  }
}

customElements.define("nb-categories-select", CategoriesSelect);
