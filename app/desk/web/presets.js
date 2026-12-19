// Showcase controls use choices delivered by the active session.
// The corresponding API validates the same allowlist before running any tools.
function presetSelect(field, choices, title) {
  const select = document.createElement("select");
  select.className = "preset-select";
  select.id = field.id;
  select.name = field.name;
  select.required = field.required;
  select.setAttribute("aria-label", title);
  select.add(new Option(title, ""));
  for (const text of choices) select.add(new Option(text, text));
  field.replaceWith(select);
  return select;
}

function lockIntake(form) {
  for (const el of form.querySelectorAll("input,textarea")) el.readOnly = true;
  const select = form.elements.sex;
  for (const option of select.options) option.disabled = !option.selected;
  form.querySelector(".hint").textContent = "仅可使用预设合成资料。请核对示例后再提交。";
}
export { presetSelect, lockIntake };
