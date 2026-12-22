import { NikElement } from "./nik-element.mjs";
import { html } from "lit";

export class Category extends NikElement {
  removable = false;

  static properties = {
    category: { type: Object },
    size: { type: String },
    removable: { type: Boolean },
    editable: { type: Boolean },
  };

  static queries = {
    saveButton: "#save-button",
    nameInput: "wa-input",
    activeSwitch: "wa-switch",
    form: "form",
  };

  handleRemoveClick() {
    this.dispatchEvent(
      new CustomEvent("wa-remove", {
        bubbles: true,
        cancelable: false,
        composed: true,
      }),
    );
  }

  handleInput() {
    let newName = this.nameInput.value.trim();
    this.saveButton.disabled = newName === this.category.name;
  }

  async handleSave() {
    this.saveButton.disabled = true;
    this.saveButton.loading = true;
    let newName = this.nameInput.value.trim();

    let formData = new FormData(this.form);

    try {
      let response = await fetch(this.category.edit_url, {
        method: "POST",
        body: formData,
      });

      await response.json();

      document.dispatchEvent(
        new CustomEvent("UpdateCategories", {
          bubbles: true,
        }),
      );

      this.category.name = newName;
      this.category.is_active = this.activeSwitch.checked;
    } catch (e) {
      console.log(e);
      document
        .querySelector("nb-alert-manager")
        .pushAlert("Something went wrong", "danger");
    }

    this.saveButton.loading = false;
  }

  editableTemplate() {
    return html`<form>
      <span class="tag ${this.category.color} wa-cluster" part="base">
        <wa-input
          name="name"
          @input=${this.handleInput}
          appearance="filled"
          size="xs"
          value=${this.category.name}
        ></wa-input>
        <wa-button
          id="save-button"
          size="xs"
          variant="brand"
          appearance="outlined"
          disabled
          @click=${this.handleSave}
          ><wa-icon label="Save" library="ion" name="save"></wa-icon></wa-button
        ><wa-switch
          @change=${this.handleSave}
          name="active"
          size="xs"
          ?checked=${this.category.is_active}
          >Active</wa-switch
        >
      </span>
    </form>`;
  }

  render() {
    if (this.editable) {
      return this.editableTemplate();
    }

    return html`<span class="tag ${this.category.color}" part="base"
      ><span>${this.category.name}</span>${this.removable
        ? html`
            <wa-button
              class="tag__remove"
              appearance="plain"
              @click=${this.handleRemoveClick}
              tabindex="-1"
              ><wa-icon
                name="system/close-large-line"
                library="remix"
                label="Remove"
              ></wa-icon
            ></wa-button>
          `
        : ""}</span
    >`;
  }
}
export default Category;

customElements.define("nb-category", Category);
