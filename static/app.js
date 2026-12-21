const modeInputs = document.querySelectorAll('input[name="input_mode"]');
const textPanel = document.getElementById("text-panel");
const filePanel = document.getElementById("file-panel");
const textInput = document.getElementById("text");
const fileInput = document.getElementById("document");
const fileName = document.getElementById("file-name");
const charCount = document.getElementById("char-count");
const form = document.getElementById("summary-form");
const submitButton = document.getElementById("submit-button");
const processingStatus = document.getElementById("processing-status");
const ocrButton = document.getElementById("ocr-button");
const ocrResult = document.getElementById("ocr-result");
const ocrOutput = document.getElementById("ocr-output");
const ocrError = document.getElementById("ocr-error");
const copyOcrTextButton = document.getElementById("copy-ocr-text");
const downloadSearchablePdfButton = document.getElementById("download-searchable-pdf");

function showOcrError(message) {
  ocrError.textContent = message;
  ocrError.hidden = false;
}

async function getOcrErrorMessage(response, fallback) {
  try {
    const result = await response.json();
    if (typeof result.error === "string") {
      return result.error;
    }
  } catch (error) {
    if (!(error instanceof SyntaxError)) {
      throw error;
    }
  }
  return fallback;
}

function updateInputMode() {
  const isFileMode = document.querySelector('input[name="input_mode"]:checked').value === "file";
  textPanel.hidden = isFileMode;
  filePanel.hidden = !isFileMode;
  textInput.disabled = isFileMode;
  fileInput.disabled = !isFileMode;
  ocrResult.hidden = true;
  ocrError.hidden = true;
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
  ocrResult.hidden = true;
  ocrOutput.value = "";
  ocrError.hidden = true;
});

ocrButton.addEventListener("click", async () => {
  ocrError.hidden = true;
  if (!fileInput.files.length) {
    showOcrError("Choose a PDF or image before running OCR.");
    return;
  }

  ocrButton.disabled = true;
  ocrButton.classList.add("is-processing");
  ocrButton.textContent = "Reading...";
  submitButton.disabled = true;
  processingStatus.textContent = "Reading the document with OCR. No summary will be generated.";

  try {
    const response = await fetch("/ocr/text", {
      method: "POST",
      body: new FormData(form),
    });
    if (!response.ok) {
      throw new Error(await getOcrErrorMessage(response, "Could not read the file."));
    }

    const result = await response.json();
    if (typeof result.text !== "string" || !result.text.trim()) {
      throw new Error("No readable text was found in the selected file.");
    }

    ocrOutput.value = result.text;
    ocrResult.hidden = false;
    processingStatus.textContent = "OCR complete. The recognized text is ready to copy.";
    ocrResult.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (error) {
    showOcrError(error instanceof Error ? error.message : "OCR could not read the file.");
    processingStatus.textContent = "OCR failed.";
  } finally {
    ocrButton.disabled = false;
    ocrButton.classList.remove("is-processing");
    ocrButton.textContent = "Automatic OCR";
    submitButton.disabled = false;
  }
});

copyOcrTextButton.addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(ocrOutput.value);
    processingStatus.textContent = "Recognized text copied to the clipboard.";
  } catch (_error) {
    ocrOutput.focus();
    ocrOutput.select();
    processingStatus.textContent = "Text selected. Copy it using Ctrl+C or your device's copy command.";
  }
});

downloadSearchablePdfButton.addEventListener("click", async () => {
  ocrError.hidden = true;
  if (!fileInput.files.length) {
    showOcrError("Choose a PDF or image before downloading the searchable PDF.");
    return;
  }

  downloadSearchablePdfButton.disabled = true;
  downloadSearchablePdfButton.classList.add("is-processing");
  downloadSearchablePdfButton.textContent = "Preparing PDF...";
  processingStatus.textContent = "Preparing a searchable PDF while preserving the original page appearance.";

  try {
    const response = await fetch("/ocr/pdf", {
      method: "POST",
      body: new FormData(form),
    });
    if (!response.ok) {
      throw new Error(await getOcrErrorMessage(response, "Could not create the searchable PDF."));
    }

    const pdf = await response.blob();
    const sourceName = fileInput.files[0].name.replace(/\.[^.]+$/, "") || "document";
    const downloadLink = document.createElement("a");
    const downloadUrl = URL.createObjectURL(pdf);
    downloadLink.href = downloadUrl;
    downloadLink.download = `${sourceName}-searchable.pdf`;
    document.body.appendChild(downloadLink);
    downloadLink.click();
    downloadLink.remove();
    window.setTimeout(() => URL.revokeObjectURL(downloadUrl), 1000);
    processingStatus.textContent = "Searchable PDF downloaded.";
  } catch (error) {
    showOcrError(error instanceof Error ? error.message : "Could not create the searchable PDF.");
    processingStatus.textContent = "Searchable PDF creation failed.";
  } finally {
    downloadSearchablePdfButton.disabled = false;
    downloadSearchablePdfButton.classList.remove("is-processing");
    downloadSearchablePdfButton.textContent = "Download searchable PDF";
  }
});

form.addEventListener("submit", () => {
  const isFileMode = document.querySelector('input[name="input_mode"]:checked').value === "file";
  submitButton.disabled = true;
  submitButton.classList.add("is-processing");
  submitButton.setAttribute("aria-busy", "true");
  submitButton.querySelector("span").textContent = isFileMode ? "Reading document..." : "Summarizing...";
  processingStatus.textContent = isFileMode
    ? "Reading the document. OCR runs automatically for images and scanned PDF pages."
    : "Summarizing pasted text.";
});
