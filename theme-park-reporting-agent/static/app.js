// Sends the question to the Python server and renders the answer.
// I build the table from the JSON rows, nothing fancy on purpose.

const resultBox = document.getElementById("result");
const answerEl = document.getElementById("answer");
const sourceEl = document.getElementById("source");
const tableWrap = document.getElementById("table-wrap");
const sqlEl = document.getElementById("sql");

async function ask(question) {
  resultBox.hidden = false;
  answerEl.textContent = "Working on it...";
  sourceEl.textContent = "";
  tableWrap.innerHTML = "";
  sqlEl.textContent = "";

  const response = await fetch("/api/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const data = await response.json();

  answerEl.textContent = data.answer;
  sourceEl.textContent = data.source ? "Source: " + data.source : "";
  sqlEl.textContent = data.sql || "(no SQL ran)";

  // Follow-up options. Picking one asks the refined question.
  if (data.options && data.options.length) {
    data.options.forEach((option) => {
      const button = document.createElement("button");
      button.textContent = option.label;
      button.addEventListener("click", () => ask(option.question));
      tableWrap.appendChild(button);
    });
  }

  if (data.columns && data.columns.length) {
    const table = document.createElement("table");
    const head = table.insertRow();
    data.columns.forEach((name) => {
      const cell = document.createElement("th");
      cell.textContent = name;
      head.appendChild(cell);
    });
    data.rows.forEach((row) => {
      const tr = table.insertRow();
      row.forEach((value) => {
        const td = tr.insertCell();
        td.textContent = value === null ? "" : value;
      });
    });
    tableWrap.appendChild(table);
  }
}

document.querySelectorAll(".chips button").forEach((button) => {
  button.addEventListener("click", () => ask(button.dataset.q));
});

document.getElementById("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const question = document.getElementById("question").value.trim();
  if (question) ask(question);
});

// I show the mode up front: demo questions always work, free-form
// questions need an API key in .env.
fetch("/api/status")
  .then((r) => r.json())
  .then((data) => {
    const ready = data.llm_providers_ready;
    document.getElementById("mode").textContent = ready.length
      ? "Free-form questions ready (" + ready.join(", ") + "). Demo questions work offline."
      : "Offline demo mode: demo questions work, free-form questions need an API key in .env.";
  })
  .catch(() => {});
