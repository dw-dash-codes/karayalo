// Suggests a deposit and shows what a three-day rental would cost.
const form = document.querySelector("[data-item-form]");
const { replacement_value: value, daily_price: price, deposit } = form.elements;
const example = form.querySelector("[data-example]");
const amount = (number) =>
  `${form.dataset.currency} ${number.toLocaleString(document.documentElement.lang)}`;

let suggested = deposit.value === "";
deposit.addEventListener("input", () => (suggested = deposit.value === ""));

function update() {
  if (suggested && Number(value.value) > 0) deposit.value = Math.round(value.value * 0.2);
  const complete = price.value !== "" && deposit.value !== "";
  example.hidden = !complete;
  if (!complete) return;
  example.querySelector("[data-rent]").textContent = amount(price.value * 3);
  example.querySelector("[data-deposit]").textContent = amount(Number(deposit.value));
}

form.addEventListener("input", update);
update();
