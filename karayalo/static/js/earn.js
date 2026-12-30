// The calculator on the home page: your price times your days, and nothing else.
const form = document.querySelector("[data-earn]");
const { price, days } = form.elements;
const amount = (number) =>
  `${form.dataset.currency} ${number.toLocaleString(document.documentElement.lang)}`;

function update() {
  const count = Number(days.value);
  form.querySelector("[data-price]").textContent = amount(Number(price.value));
  form.querySelector("[data-days]").textContent = count;
  form.querySelector("[data-total]").textContent = amount(price.value * count);
}

form.addEventListener("input", update);
update();
