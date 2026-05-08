const API_BASE_URL = "http://127.0.0.1:8000";
const FOUR_K_SIZES = new Set(["16:9", "9:16", "2:1", "1:2", "21:9", "9:21"]);
const MAX_REFERENCES = 16;

const state = {
  mode: "text",
  references: [],
  taskId: null,
  pollTimer: null,
  busy: false,
};

const elements = {
  apiStatus: document.querySelector("#apiStatus"),
  form: document.querySelector("#generationForm"),
  systemPrompt: document.querySelector("#systemPrompt"),
  prompt: document.querySelector("#prompt"),
  size: document.querySelector("#size"),
  resolution: document.querySelector("#resolution"),
  referenceSection: document.querySelector("#referenceSection"),
  referenceCount: document.querySelector("#referenceCount"),
  imageUrlInput: document.querySelector("#imageUrlInput"),
  addUrlButton: document.querySelector("#addUrlButton"),
  imageFileInput: document.querySelector("#imageFileInput"),
  referenceList: document.querySelector("#referenceList"),
  validationNote: document.querySelector("#validationNote"),
  submitButton: document.querySelector("#submitButton"),
  clearButton: document.querySelector("#clearButton"),
  taskId: document.querySelector("#taskId"),
  taskStatus: document.querySelector("#taskStatus"),
  taskProgress: document.querySelector("#taskProgress"),
  progressBar: document.querySelector("#progressBar"),
  messageBox: document.querySelector("#messageBox"),
  resultGrid: document.querySelector("#resultGrid"),
  manualPollButton: document.querySelector("#manualPollButton"),
  modeButtons: document.querySelectorAll(".mode-button"),
};

function setApiStatus(text, className = "") {
  elements.apiStatus.textContent = text;
  elements.apiStatus.className = `status-pill ${className}`.trim();
}

function setMessage(text, isError = false) {
  elements.messageBox.textContent = text;
  elements.messageBox.classList.toggle("error", isError);
}

function validateOptions() {
  const isInvalid4k = elements.resolution.value === "4k" && !FOUR_K_SIZES.has(elements.size.value);
  elements.validationNote.textContent = isInvalid4k
    ? "4k 仅支持 16:9、9:16、2:1、1:2、21:9、9:21。"
    : "";
  elements.submitButton.disabled = state.busy || isInvalid4k;
  return !isInvalid4k;
}

function setBusy(busy) {
  state.busy = busy;
  elements.submitButton.disabled = busy || !validateOptions();
  elements.submitButton.textContent = busy ? "任务已提交，轮询中" : "提交生成任务";
}

function setMode(mode) {
  state.mode = mode;
  elements.modeButtons.forEach((button) => {
    button.classList.toggle("active", button.dataset.mode === mode);
  });
  elements.referenceSection.classList.toggle("visible", mode === "image");
}

function updateReferences() {
  elements.referenceCount.textContent = `${state.references.length} / ${MAX_REFERENCES}`;
  elements.referenceList.innerHTML = "";

  state.references.forEach((reference, index) => {
    const item = document.createElement("div");
    item.className = "reference-item";

    const image = document.createElement("img");
    image.src = reference.value;
    image.alt = "参考图";
    image.loading = "lazy";

    const label = document.createElement("span");
    label.textContent = reference.label;
    label.title = reference.value;

    const removeButton = document.createElement("button");
    removeButton.className = "icon-button";
    removeButton.type = "button";
    removeButton.textContent = "×";
    removeButton.title = "移除参考图";
    removeButton.addEventListener("click", () => {
      state.references.splice(index, 1);
      updateReferences();
    });

    item.append(image, label, removeButton);
    elements.referenceList.append(item);
  });
}

function addReference(value, label = value) {
  const trimmed = value.trim();
  if (!trimmed) {
    return;
  }
  if (state.references.length >= MAX_REFERENCES) {
    setMessage("参考图片最多支持 16 张。", true);
    return;
  }
  if (!/^https?:\/\//.test(trimmed) && !trimmed.startsWith("data:image/")) {
    setMessage("参考图片必须是 http(s) URL 或 data:image base64。", true);
    return;
  }
  state.references.push({ value: trimmed, label });
  updateReferences();
}

function fileToDataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(reader.error);
    reader.readAsDataURL(file);
  });
}

function buildPayload() {
  const payload = {
    system_prompt: elements.systemPrompt.value.trim() || null,
    prompt: elements.prompt.value.trim(),
    size: elements.size.value,
    resolution: elements.resolution.value,
  };

  if (state.mode === "image" && state.references.length > 0) {
    payload.image_urls = state.references.map((reference) => reference.value);
  }

  return payload;
}

async function requestJson(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail || body.message || body;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail, null, 2));
  }
  return body;
}

function resetTaskView() {
  state.taskId = null;
  stopPolling();
  elements.taskId.textContent = "尚未提交任务";
  elements.taskStatus.textContent = "待提交";
  elements.taskProgress.textContent = "0%";
  elements.progressBar.style.width = "0%";
  elements.resultGrid.innerHTML = "";
  elements.manualPollButton.disabled = true;
  setMessage("填写提示词后提交任务，图片完成后会展示在下方。");
}

function renderTask(task) {
  const progress = Number(task.progress ?? (task.status === "completed" ? 100 : 0));
  elements.taskId.textContent = task.id || state.taskId || "未知任务";
  elements.taskStatus.textContent = task.status || "unknown";
  elements.taskProgress.textContent = `${Math.max(0, Math.min(100, progress))}%`;
  elements.progressBar.style.width = `${Math.max(0, Math.min(100, progress))}%`;

  if (task.status === "completed") {
    stopPolling();
    setBusy(false);
    setMessage(`生成完成，共 ${task.image_urls.length} 张图片。`);
    renderImages(task.image_urls);
    return;
  }

  if (["failed", "cancelled", "canceled"].includes(task.status)) {
    stopPolling();
    setBusy(false);
    setMessage(task.error_message || "任务失败。", true);
    return;
  }

  setMessage(`任务处理中，状态：${task.status}。`);
}

function renderImages(urls) {
  elements.resultGrid.innerHTML = "";
  urls.forEach((url, index) => {
    const card = document.createElement("div");
    card.className = "result-card";

    const image = document.createElement("img");
    image.src = url;
    image.alt = `生成结果 ${index + 1}`;

    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    link.rel = "noreferrer";
    link.textContent = "打开图片";

    const actions = document.createElement("div");
    actions.className = "result-actions";

    const saveButton = document.createElement("button");
    saveButton.className = "save-button";
    saveButton.type = "button";
    saveButton.textContent = "保存到项目";
    saveButton.addEventListener("click", () => saveImage(url, index, saveButton));

    actions.append(link, saveButton);
    card.append(image, actions);
    elements.resultGrid.append(card);
  });
}

async function saveImage(url, index, button) {
  const originalText = button.textContent;
  button.disabled = true;
  button.textContent = "保存中";

  try {
    const saved = await requestJson("/api/images/save", {
      method: "POST",
      body: JSON.stringify({
        url,
        task_id: state.taskId,
        index,
      }),
    });
    button.textContent = "已保存";
    button.title = saved.path;
    setMessage(`已保存到 images/${saved.filename}`);
  } catch (error) {
    button.disabled = false;
    button.textContent = originalText;
    setMessage(error.message, true);
  }
}

async function pollTask() {
  if (!state.taskId) {
    return;
  }

  try {
    const task = await requestJson(`/api/tasks/${encodeURIComponent(state.taskId)}`);
    renderTask(task);
  } catch (error) {
    stopPolling();
    setBusy(false);
    setMessage(error.message, true);
  }
}

function startPolling() {
  stopPolling();
  state.pollTimer = window.setInterval(pollTask, 5000);
}

function stopPolling() {
  if (state.pollTimer) {
    window.clearInterval(state.pollTimer);
    state.pollTimer = null;
  }
}

async function submitGeneration(event) {
  event.preventDefault();
  if (!validateOptions()) {
    return;
  }

  const payload = buildPayload();
  if (!payload.prompt) {
    setMessage("请先输入提示词。", true);
    return;
  }

  elements.resultGrid.innerHTML = "";
  setBusy(true);
  setMessage("正在提交生成任务。");

  try {
    const submit = await requestJson("/api/generations", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    state.taskId = submit.task_id;
    elements.taskId.textContent = submit.task_id;
    elements.manualPollButton.disabled = false;
    elements.taskStatus.textContent = "submitted";
    elements.taskProgress.textContent = "0%";
    elements.progressBar.style.width = "0%";
    setMessage("任务已提交，正在轮询 DragonCode 任务状态。");
    await pollTask();
    startPolling();
  } catch (error) {
    setBusy(false);
    setMessage(error.message, true);
  }
}

async function checkHealth() {
  try {
    const health = await requestJson("/api/health");
    setApiStatus(health.api_key_configured ? "后端已连接" : "缺少 API Key", health.api_key_configured ? "ok" : "error");
  } catch {
    setApiStatus("后端未启动", "error");
  }
}

elements.modeButtons.forEach((button) => {
  button.addEventListener("click", () => setMode(button.dataset.mode));
});

elements.form.addEventListener("submit", submitGeneration);
elements.size.addEventListener("change", validateOptions);
elements.resolution.addEventListener("change", validateOptions);
elements.manualPollButton.addEventListener("click", pollTask);

elements.addUrlButton.addEventListener("click", () => {
  addReference(elements.imageUrlInput.value);
  elements.imageUrlInput.value = "";
});

elements.imageUrlInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    elements.addUrlButton.click();
  }
});

elements.imageFileInput.addEventListener("change", async (event) => {
  const files = Array.from(event.target.files || []);
  for (const file of files) {
    if (state.references.length >= MAX_REFERENCES) {
      setMessage("参考图片最多支持 16 张。", true);
      break;
    }
    const dataUrl = await fileToDataUrl(file);
    addReference(dataUrl, file.name);
  }
  elements.imageFileInput.value = "";
});

elements.clearButton.addEventListener("click", () => {
  elements.systemPrompt.value = "";
  elements.prompt.value = "";
  elements.size.value = "1:1";
  elements.resolution.value = "2k";
  state.references = [];
  updateReferences();
  validateOptions();
  resetTaskView();
});

setMode("text");
updateReferences();
validateOptions();
resetTaskView();
checkHealth();
