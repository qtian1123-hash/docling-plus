const dropZone = document.querySelector("#drop-zone");
const fileInput = document.querySelector("#file-input");
const processing = document.querySelector("#processing");
const processingName = document.querySelector("#processing-name");
const errorPanel = document.querySelector("#error-panel");
const errorMessage = document.querySelector("#error-message");
const resultPanel = document.querySelector("#result-panel");
const resultStatus = document.querySelector("#result-status");
const resultName = document.querySelector("#result-name");
const resultSize = document.querySelector("#result-size");
const gateList = document.querySelector("#gate-list");

const allowedExtensions = new Set([
  "docx", "pdf", "pptx", "xlsx", "html", "htm", "png", "jpg", "jpeg", "tif", "tiff",
]);
const maxBytes = 200 * 1024 * 1024;
let currentJobId = null;

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function showOnly(target) {
  [dropZone, processing, errorPanel, resultPanel].forEach((node) => {
    node.hidden = node !== target;
  });
}

function showError(message) {
  errorMessage.textContent = message;
  showOnly(errorPanel);
}

function validateFile(file) {
  if (!file) return "没有读取到文件";
  const extension = file.name.includes(".") ? file.name.split(".").pop().toLowerCase() : "";
  if (!allowedExtensions.has(extension)) return `暂不支持 .${extension || "无扩展名"} 文件`;
  if (file.size === 0) return "文件为空";
  if (file.size > maxBytes) return "文件超过 200 MB 限制";
  return null;
}

function setDownload(id, url) {
  document.querySelector(id).href = url;
}

function renderResult(payload) {
  currentJobId = payload.job_id;
  const metrics = payload.metrics || {};
  const passed = payload.status === "pass";
  const extensionAt = payload.source.name.lastIndexOf(".");
  const displayName = extensionAt > 0 ? payload.source.name.slice(0, extensionAt) : payload.source.name;
  const extension = extensionAt > 0 ? payload.source.name.slice(extensionAt + 1).toUpperCase() : "文件";
  resultStatus.textContent = passed ? "质量检查通过" : "质量检查存在问题";
  resultStatus.classList.toggle("is-fail", !passed);
  resultName.textContent = displayName;
  resultSize.textContent = `${extension}，${formatBytes(payload.source.bytes)}，转换产物保存在本机临时目录`;
  document.querySelector("#metric-tables").textContent = metrics.table_count ?? 0;
  document.querySelector("#metric-nested").textContent = metrics.nested_table_count ?? 0;
  document.querySelector("#metric-records").textContent = metrics.record_layout_count ?? 0;
  const ratio = Number(metrics.text_preservation_ratio ?? 0);
  document.querySelector("#metric-preservation").textContent = `${(ratio * 100).toFixed(ratio === 1 ? 0 : 1)}%`;

  gateList.replaceChildren();
  (payload.gates || []).forEach((gate) => {
    const row = document.createElement("div");
    row.className = "gate-item";
    const name = document.createElement("span");
    name.textContent = `${gate.gate} ${gate.name}`;
    const status = document.createElement("b");
    status.textContent = gate.status === "pass" ? "通过" : "未通过";
    status.classList.toggle("fail", gate.status !== "pass");
    row.append(name, status);
    gateList.append(row);
  });

  setDownload("#download-package", payload.downloads.package);
  setDownload("#download-markdown", payload.downloads.markdown);
  setDownload("#download-qa", payload.downloads.qa);
  setDownload("#download-json", payload.downloads.json);
  setDownload("#download-index", payload.downloads.index);
  setDownload("#download-manifest", payload.downloads.manifest);
  showOnly(resultPanel);
}

async function convertFile(file) {
  const validation = validateFile(file);
  if (validation) {
    showError(validation);
    return;
  }

  processingName.textContent = file.name;
  showOnly(processing);
  const body = new FormData();
  body.append("file", file, file.name);
  try {
    const response = await fetch("/api/convert", { method: "POST", body });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "转换服务返回错误");
    renderResult(payload);
  } catch (error) {
    showError(error instanceof Error ? error.message : "转换失败，请检查文件后重试");
  }
}

async function resetWorkspace() {
  const jobId = currentJobId;
  currentJobId = null;
  fileInput.value = "";
  showOnly(dropZone);
  if (jobId) {
    try {
      await fetch(`/api/jobs/${jobId}`, { method: "DELETE" });
    } catch (_error) {
      // The server also clears temporary jobs when it exits.
    }
  }
}

["dragenter", "dragover"].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.add("is-dragging");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  dropZone.addEventListener(eventName, (event) => {
    event.preventDefault();
    dropZone.classList.remove("is-dragging");
  });
});

dropZone.addEventListener("drop", (event) => convertFile(event.dataTransfer.files[0]));
dropZone.addEventListener("click", () => fileInput.click());
dropZone.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});
fileInput.addEventListener("change", () => convertFile(fileInput.files[0]));
document.querySelector("#new-file").addEventListener("click", resetWorkspace);
document.querySelector("#error-reset").addEventListener("click", resetWorkspace);
