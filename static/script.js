const fileInput = document.getElementById("fileInput");
const scanButton = document.getElementById("scanButton");
const scanStatus = document.getElementById("scanStatus");
const selectedFile = document.getElementById("selectedFile");
const reviewPanel = document.getElementById("reviewPanel");
const form = document.getElementById("passportForm");
const video = document.getElementById("video");
const canvas = document.getElementById("canvas");
const cameraPlaceholder = document.getElementById("cameraPlaceholder");
const skipButton = document.getElementById("skipButton");
let selectedFiles = [];
let batchQueue = [];
let batchIndex = 0;
let batchFailures = [];
let cameraStream = null;

function status(message, type="") {
  scanStatus.textContent = message;
  scanStatus.className = "status " + type;
}
fileInput.addEventListener("change", () => {
  const files = Array.from(fileInput.files);
  if (!files.length) return;
  selectedFiles = files;
  if (files.length === 1) {
    selectedFile.textContent = `Selected: ${files[0].name} (${(files[0].size/1024/1024).toFixed(2)} MB)`;
  } else {
    const names = files.slice(0, 3).map(f => f.name).join(", ");
    selectedFile.textContent =
      `Selected ${files.length} images: ${names}${files.length > 3 ? ` and ${files.length - 3} more` : ""}`;
  }
  scanButton.disabled = false;
  status("");
});
document.getElementById("cameraStart").addEventListener("click", async () => {
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"},audio:false});
    video.srcObject = cameraStream;
    video.hidden = false;
    cameraPlaceholder.hidden = true;
    document.getElementById("capture").disabled = false;
  } catch (e) {
    status("Camera access failed. Check browser permission or use image upload.", "error");
  }
});
document.getElementById("capture").addEventListener("click", () => {
  if (!video.videoWidth) return;
  canvas.width = video.videoWidth; canvas.height = video.videoHeight;
  canvas.getContext("2d").drawImage(video,0,0);
  canvas.toBlob(blob => {
    selectedFiles = [new File([blob], "passport-camera.jpg", {type:"image/jpeg"})];
    selectedFile.textContent = "Captured passport image ready to scan.";
    scanButton.disabled = false;
    status("");
  }, "image/jpeg", .94);
});
scanButton.addEventListener("click", async () => {
  if (!selectedFiles.length) return;
  scanButton.disabled = true;
  batchQueue = [];
  batchIndex = 0;
  batchFailures = [];
  // Each image goes to the same single-file /scan endpoint, so one bad image
  // is reported and skipped without affecting the rest of the batch.
  for (let i = 0; i < selectedFiles.length; i++) {
    const file = selectedFiles[i];
    status(selectedFiles.length > 1
      ? `Scanning image ${i + 1} of ${selectedFiles.length}: ${file.name}…`
      : "Processing image. Please wait…");
    try {
      const body = new FormData(); body.append("file", file);
      const response = await fetch("/scan", {method:"POST", body});
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail || "Scan failed.");
      batchQueue.push({name: file.name, data: result.data});
    } catch (error) {
      batchFailures.push(`${file.name} — ${error.message}`);
    }
  }
  scanButton.disabled = false;
  if (!batchQueue.length) {
    status("No image could be scanned. " + batchFailures.join(" · "), "error");
    return;
  }
  showCurrentResult();
});
function showCurrentResult(prefix = "") {
  const item = batchQueue[batchIndex];
  form.reset();
  fillForm(item.data);
  reviewPanel.hidden = false;
  reviewPanel.scrollIntoView({behavior:"smooth"});
  skipButton.hidden = batchQueue.length < 2;
  const notice = document.getElementById("mrzNotice");
  const valid = !!item.data.mrz_valid;
  const batchLine = batchQueue.length > 1
    ? `Batch scan: reviewing ${batchIndex + 1} of ${batchQueue.length} (${item.name}). `
    : "";
  notice.textContent = batchLine + (valid
    ? "MRZ check digits passed for the recognized fields. Still compare every value with the original passport."
    : "MRZ validation was not successful or the MRZ could not be read. Check the passport number, dates and names manually.");
  notice.className = "notice " + (valid ? "good" : "warning");
  document.getElementById("rawText").textContent =
    "MRZ TEXT:\n" + (item.data.mrz_text || "") + "\n\nFULL OCR TEXT:\n" + (item.data.raw_ocr_text || "");
  const failLine = batchFailures.length ? ` Failed: ${batchFailures.join(" · ")}` : "";
  status(prefix + (batchQueue.length > 1
      ? `${batchQueue.length} passport(s) scanned. Review and save each one, or press Skip to move on.`
      : "Scan completed. Review and correct the fields below.") + failLine,
    batchFailures.length ? "error" : "success");
}
const MONTHS = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12};
function _toISODate(text) {
  // Backend dates arrive as "DD Mon YYYY" (e.g. "29 Jan 2007"); HTML5 date
  // inputs need "YYYY-MM-DD". Return the input unchanged when it can't be parsed.
  const match = /^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})$/.exec(text);
  if (!match) return text;
  const month = MONTHS[match[2].toLowerCase()];
  if (!month) return text;
  return `${match[3]}-${String(month).padStart(2,'0')}-${String(match[1]).padStart(2,'0')}`;
}
function fillForm(data) {
  for (const [key,value] of Object.entries(data)) {
    const field = form.elements.namedItem(key);
    if (!field || typeof value !== "string") continue;
    // HTML5 date inputs require YYYY-MM-DD; convert DD Mon YYYY accordingly.
    field.value = (field.type === "date") ? _toISODate(value) : value;
  }
}
function advance(prefix = "") {
  batchIndex += 1;
  if (batchIndex < batchQueue.length) {
    showCurrentResult(prefix + "Now reviewing the next image. ");
  } else {
    const failLine = batchFailures.length ? ` Failed images: ${batchFailures.join(" · ")}` : "";
    batchQueue = [];
    batchIndex = 0;
    batchFailures = [];
    selectedFiles = [];
    fileInput.value = "";
    selectedFile.textContent = "No image selected";
    scanButton.disabled = true;
    reviewPanel.hidden = true;
    status(prefix + "All scanned images are processed." + failLine, "success");
    window.scrollTo({top:document.body.scrollHeight,behavior:"smooth"});
  }
}
skipButton.addEventListener("click", () => advance("Skipped. "));
form.addEventListener("submit", async event => {
  event.preventDefault();
  const saveButton = document.getElementById("saveButton");
  saveButton.disabled = true;
  const data = Object.fromEntries(new FormData(form).entries());
  data.verification_status = "Reviewed";
  try {
    const response = await fetch("/save", {
      method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Could not save.");
    await loadRecords();
    advance(`Saved passport ${data.passport_number}. `);
  } catch (error) {
    status(error.message + (batchQueue.length > 1 ? " Press Skip to continue with the next image." : ""), "error");
  } finally {
    saveButton.disabled = false;
  }
});
async function loadRecords() {
  const tbody = document.getElementById("recordsBody");
  try {
    const response = await fetch("/records");
    const result = await response.json();
    const records = result.records || [];
    tbody.innerHTML = "";
    if (!records.length) {
      tbody.innerHTML = '<tr><td colspan="6" class="empty">No passport records saved yet.</td></tr>';
    } else {
      records.slice().reverse().forEach(row => {
        const tr = document.createElement("tr");
        ["Passport Number","Full Name","Nationality","Date of Birth","Date of Expiry","Verification Status"].forEach(key => {
          const td = document.createElement("td"); td.textContent = row[key] || "—"; tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    }
    document.getElementById("recordCount").textContent = `${records.length} record(s) in Excel`;
  } catch {
    tbody.innerHTML = '<tr><td colspan="6" class="empty">Could not load records.</td></tr>';
  }
}
document.getElementById("refreshButton").addEventListener("click", loadRecords);
loadRecords();
