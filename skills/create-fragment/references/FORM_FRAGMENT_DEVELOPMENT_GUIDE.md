# Form Fragment Development Guide

A form fragment is an input inside a page's Form Container: the page maps it to a field of the form's object, and Liferay writes the submitted value into that field of the new entry. Build a custom one only when no built-in form fragment fits (page-creation BUILTIN_CATALOG.md, Form Fragments), for example radio buttons or tiles instead of a dropdown. Everything below was verified on Liferay 2026.Q4.2. <!-- skill-rule create-fragment.form-input-when-needed -->

## `fragment.json`

```json
{"name": "Acme Priority Pills", "type": "input", "fieldTypes": ["select"], "htmlPath": "index.html", "cssPath": "index.css", "configurationPath": "configuration.json"}
```

- `type` is `"input"`. A fragment's type cannot change later; a new type needs a new fragment key.
- `fieldTypes` lists the field types the input fills. A page can map it only to object fields of these types: <!-- skill-rule create-fragment.form-input-field-types -->

| Field type | Object field types |
| --- | --- |
| `text`, `long-text` | Text, LongText |
| `number` | Integer, LongInteger, Decimal, PrecisionDecimal |
| `date`, `date-time` | Date, DateTime |
| `boolean` | Boolean |
| `select`, `multiselect` | Picklist, MultiselectPicklist |
| `relationship` | the field of a relationship to another object (lists its entries) |
| `html` | RichText |
| `file` | Attachment |

Liferay knows a few more (`email`, `phone-number`, `friendly-url`), but no object field has those types, so the page script cannot map such an input; `deploy_fragments.py` refuses unknown values. Built-in inputs exist for every row; a custom one changes how the input looks or behaves, not what it stores.

## HTML

Liferay passes the field to the fragment as `input`. The submitted form must contain one value under `input.name`:

```html
<fieldset class="acme-priority-pills form-group [#if input.errorMessage?has_content]has-error[/#if]">
	<legend class="[#if !input.showLabel]sr-only[/#if]">${htmlUtil.escape(input.label)}[#if input.required] *[/#if]</legend>
	[#list (input.attributes.options)![] as option]
		<label class="acme-priority-pills__option">
			<input type="radio" name="${input.name}" value="${htmlUtil.escape(option.value)}" [#if input.value?? && option.value == input.value]checked[/#if] [#if input.required]required[/#if] [#if input.readOnly]disabled[/#if] />
			<span>${htmlUtil.escape(option.label)}</span>
		</label>
	[/#list]
	[#if input.showHelpText && input.helpText?has_content]<p class="text-secondary">${htmlUtil.escape(input.helpText)}</p>[/#if]
	[#if input.errorMessage?has_content]<p class="text-danger" role="alert">${input.errorMessage}</p>[/#if]
</fieldset>
```

| Variable | Content |
| --- | --- |
| `input.name` | The name the submitted value must have (`ObjectField_<field>`). Put it on exactly one form control, or on a hidden input that script fills. |
| `input.label` | The label the page set, or the field's label. Escape it with `htmlUtil.escape`. |
| `input.showLabel` | Whether to show the label; hide it with `sr-only`, never remove it. |
| `input.required` | `true` when the object or the page makes the field required. |
| `input.readOnly` | `true` for a read-only field. |
| `input.value` | The current value, when there is one (`input.value??`). |
| `input.helpText`, `input.showHelpText` | The help text the page set, and whether to show it. |
| `input.errorMessage` | The validation message after a failed submit (`?has_content`). |
| `input.attributes.options` | For `select` and `multiselect`: the picklist entries, each with `value` (the key, submitted) and `label`. |
| `input.attributes.maxLength`, `input.attributes.disabled` | When Liferay sets them (`??`). |
| `fragmentElementId` | A unique id per placed fragment, for `id` and `for` attributes. |

A Boolean field submits `true` when checked (a checkbox with `name="${input.name}"`). A date field submits `YYYY-MM-DD`, a date-time field `YYYY-MM-DDTHH:MM`.

## Rules

- Escape every text Liferay passes (`htmlUtil.escape`), as in any fragment.
- Keep accessibility: a `label` or `legend` for every control, `role="alert"` on the error message.
- Style through the fragment's own class and Style Book tokens, like every fragment (SKILL.md, Styling).
- Editables and configuration work as in any fragment, but the label, help text and options come from `input`: do not duplicate them as editables.
- Test it on a page: place it in a Form Container mapped to a field of its type, submit the form, and read the new entry back through the object's API.
