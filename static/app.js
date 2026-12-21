const modeInputs = document.querySelectorAll('input[name="input_mode"]');
const textPanel = document.getElementById("text-panel");
const filePanel = document.getElementById("file-panel");
const textInput = document.getElementById("text");
const fileInput = document.getElementById("document");
const fileName = document.getElementById("file-name");
const charCount = document.getElementById("char-count");
const form = document.getElementById("summary-form");
const submitButton = document.getElementById("submit-button");

function updateInputMode() {
  const isFileMode = document.querySelector('input[name="input_mode"]:checked').value === "file";
  textPanel.hidden = isFileMode;
  filePanel.hidden = !isFileMode;
  textInput.disabled = isFileMode;
  fileInput.disabled = !isFileMode;
}

modeInputs.forEach((input) => input.addEventListener("change", updateInputMode));
updateInputMode();

textInput.addEventListener("input", () => {
  const count = textInput.value.length;
  charCount.textContent = `${count.toLocaleString()} character${count === 1 ? "" : "s"}`;
});
textInput.dispatchEvent(new Event("input"));

fileInput.addEventListener("change", () => {
  fileName.textContent = fileInput.files.length ? fileInput.files[0].name : "";
});

form.addEventListener("submit", () => {
  submitButton.disabled = true;
  submitButton.querySelector("span").textContent = "Summarizing...";
});
