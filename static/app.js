const form = document.querySelector("#clean-form");
const fileInput = document.querySelector("#file-input");
const dropZone = document.querySelector("#drop-zone");
const dropTitle = document.querySelector("#drop-title");
const dropSubtitle = document.querySelector("#drop-subtitle");
const cleanButton = document.querySelector("#clean-button");
const statusMessage = document.querySelector("#status-message");
const results = document.querySelector("#results");
const statsGrid = document.querySelector("#stats-grid");
const tableScroll = document.querySelector("#table-scroll");
const previewCount = document.querySelector("#preview-count");
const downloadButton = document.querySelector("#download-button");

let latestDownload = null;

function showFile(file) {
  if (!file) return;
  dropTitle.textContent = file.name;
  dropSubtitle.textContent = `${(file.size / (1024 * 1024)).toFixed(2)} MB · ready to clean`;
  dropZone.classList.add("has-file");
  statusMessage.textContent = "";
  results.hidden = true;
}

fileInput.addEventListener("change", () => showFile(fileInput.files[0]));

for (const eventName of ["dragenter", "dragover"]) {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add("is-dragging");
  });
}

for (const eventName of ["dragleave", "drop"]) {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.remove("is-dragging");
  });
}

dropZone.addEventListener("drop", (event) => {
  const [file] = event.dataTransfer.files;
  if (!file) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  showFile(file);
});

function addStat(label, value, note) {
  const card = document.createElement("article");
  card.className = "stat-card";
  const title = document.createElement("span");
  title.className = "stat-label";
  title.textContent = label;
  const number = document.createElement("strong");
  number.className = "stat-value";
  number.textContent = value;
  const detail = document.createElement("span");
  detail.className = "stat-note";
  detail.textContent = note;
  card.append(title, number, detail);
  statsGrid.append(card);
}

function renderResults(result) {
  const stats = result.stats;
  statsGrid.replaceChildren();
  addStat("Rows", Number(stats.cleaned_rows).toLocaleString(), `${Number(stats.original_rows).toLocaleString()} before cleaning`);
  addStat("Duplicates removed", Number(stats.duplicates_removed).toLocaleString(), "Repeated rows removed");
  addStat("Blank cells", Number(stats.missing_after).toLocaleString(), `${Number(stats.missing_before).toLocaleString()} before missing-value cleanup`);
  addStat("Columns", Number(stats.cleaned_columns).toLocaleString(), "Ready to work with");

  tableScroll.replaceChildren();
  if (result.preview.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-preview";
    empty.textContent = "No rows remain with the selected cleanup options.";
    tableScroll.append(empty);
  } else {
    const table = document.createElement("table");
    const head = document.createElement("thead");
    const headerRow = document.createElement("tr");
    for (const column of result.columns) {
      const cell = document.createElement("th");
      cell.textContent = column;
      headerRow.append(cell);
    }
    head.append(headerRow);
    const body = document.createElement("tbody");
    for (const row of result.preview) {
      const rowElement = document.createElement("tr");
      for (const column of result.columns) {
        const cell = document.createElement("td");
        const value = row[column];
        cell.textContent = value === null || value === undefined ? "—" : String(value);
        rowElement.append(cell);
      }
      body.append(rowElement);
    }
    table.append(head, body);
    tableScroll.append(table);
  }
  previewCount.textContent = `· first ${result.preview.length} rows`;
  latestDownload = {
    url: result.download_url,
    name: result.download_name,
  };
  results.hidden = false;
  results.scrollIntoView({ behavior: "smooth", block: "start" });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!fileInput.files[0]) {
    statusMessage.textContent = "Choose a file before cleaning.";
    statusMessage.classList.add("is-error");
    fileInput.click();
    return;
  }

  const formData = new FormData(form);
  formData.set("file", fileInput.files[0]);
  cleanButton.disabled = true;
  cleanButton.classList.add("is-loading");
  cleanButton.querySelector(".button-label").textContent = "Cleaning your data…";
  statusMessage.textContent = "";
  statusMessage.classList.remove("is-error");
  results.hidden = true;

  try {
    const response = await fetch("/api/clean", { method: "POST", body: formData });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Something went wrong while cleaning this file.");
    renderResults(result);
    statusMessage.textContent = "Your cleaned data is ready to download.";
  } catch (error) {
    statusMessage.textContent = error.message || "Could not reach the server. Please try again.";
    statusMessage.classList.add("is-error");
  } finally {
    cleanButton.disabled = false;
    cleanButton.classList.remove("is-loading");
    cleanButton.querySelector(".button-label").textContent = "Clean my data";
  }
});

downloadButton.addEventListener("click", async () => {
  if (!latestDownload) return;
  downloadButton.disabled = true;
  try {
    const response = await fetch(latestDownload.url);
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.error || "The download is no longer available.");
    }
    const file = await response.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = latestDownload.name;
    document.body.append(link);
    link.click();
    window.setTimeout(() => {
      URL.revokeObjectURL(link.href);
      link.remove();
    }, 1000);
    statusMessage.textContent = "Download started. Your temporary file has been removed.";
  } catch (error) {
    statusMessage.textContent = error.message || "Could not download the cleaned file.";
    statusMessage.classList.add("is-error");
  } finally {
    downloadButton.disabled = false;
  }
});
