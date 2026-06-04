const $ = (id) => document.getElementById(id);

const els = {
  statusBadge: $("statusBadge"),
  errorMsg: $("errorMsg"),
  inputDevice: $("inputDevice"),
  outputDevice: $("outputDevice"),
  samplerate: $("samplerate"),
  blocksize: $("blocksize"),
  channels: $("channels"),
  gain: $("gain"),
  gainValue: $("gainValue"),
  btnStart: $("btnStart"),
  btnStop: $("btnStop"),
  btnRefresh: $("btnRefresh"),
  recordEnabled: $("recordEnabled"),
  recordDir: $("recordDir"),
  btnPickFolder: $("btnPickFolder"),
  bufferSeconds: $("bufferSeconds"),
  windowSeconds: $("windowSeconds"),
  recordStatus: $("recordStatus"),
};

function setRunning(running) {
  els.statusBadge.textContent = running ? "运行中" : "已停止";
  els.statusBadge.className = `badge ${running ? "badge-running" : "badge-idle"}`;
  els.btnStart.disabled = running;
  els.btnStop.disabled = !running;
  els.inputDevice.disabled = running;
  els.outputDevice.disabled = running;
  els.samplerate.disabled = running;
  els.blocksize.disabled = running;
  els.channels.disabled = running;
  els.recordEnabled.disabled = running;
  els.recordDir.disabled = running;
  els.btnPickFolder.disabled = running;
  els.bufferSeconds.disabled = running;
  els.windowSeconds.disabled = running;
}

function updateRecordStatus(record) {
  if (!record) {
    els.recordStatus.textContent = "未录音";
    return;
  }
  if (!record.active) {
    els.recordStatus.textContent = record.config?.enabled
      ? "已启用，等待回环启动"
      : "本地录音已关闭";
    return;
  }
  const n = record.segments_written ?? 0;
  const last = record.last_segment_path;
  els.recordStatus.textContent = last
    ? `已写入 ${n} 个片段，最近：${last}`
    : `录音中，已写入 ${n} 个片段…`;
}

function showError(msg) {
  if (msg) {
    els.errorMsg.textContent = msg;
    els.errorMsg.classList.remove("hidden");
  } else {
    els.errorMsg.classList.add("hidden");
  }
}

function optionLabel(dev) {
  const def = dev.is_default ? " [默认]" : "";
  return `[${dev.id}] ${dev.name} (${dev.hostapi})${def}`;
}

function fillSelect(select, devices, defaultId) {
  select.innerHTML = "";
  const empty = document.createElement("option");
  empty.value = "";
  empty.textContent = "系统默认";
  select.appendChild(empty);

  for (const dev of devices) {
    const opt = document.createElement("option");
    opt.value = String(dev.id);
    opt.textContent = optionLabel(dev);
    if (dev.id === defaultId || (defaultId == null && dev.is_default)) {
      opt.selected = true;
    }
    select.appendChild(opt);
  }
}

async function loadDevices() {
  const res = await fetch("/api/devices");
  const data = await res.json();
  fillSelect(els.inputDevice, data.inputs);
  fillSelect(els.outputDevice, data.outputs);
}

async function refreshStatus() {
  const res = await fetch("/api/status");
  const data = await res.json();
  setRunning(data.running);
  if (data.error) showError(data.error);
  if (data.config) {
    if (data.config.input_device != null)
      els.inputDevice.value = String(data.config.input_device);
    if (data.config.output_device != null)
      els.outputDevice.value = String(data.config.output_device);
    if (data.config.samplerate)
      els.samplerate.value = data.config.samplerate;
    els.blocksize.value = data.config.blocksize;
    els.channels.value = String(data.config.channels);
    els.gain.value = data.config.gain;
    els.gainValue.textContent = data.config.gain.toFixed(2);
    const rc = data.config.record;
    if (rc) {
      els.recordEnabled.checked = rc.enabled;
      els.recordDir.value = rc.output_dir;
      els.bufferSeconds.value = rc.buffer_seconds;
      els.windowSeconds.value = rc.window_seconds;
    }
  }
  updateRecordStatus(data.record);
  if (data.running) startStatusPolling();
  else stopStatusPolling();
}

function getPayload() {
  const sr = els.samplerate.value.trim();
  return {
    input_device: els.inputDevice.value || null,
    output_device: els.outputDevice.value || null,
    samplerate: sr ? parseInt(sr, 10) : null,
    blocksize: parseInt(els.blocksize.value, 10),
    channels: parseInt(els.channels.value, 10),
    gain: parseFloat(els.gain.value),
    record: {
      enabled: els.recordEnabled.checked,
      output_dir: els.recordDir.value.trim(),
      buffer_seconds: parseFloat(els.bufferSeconds.value),
      window_seconds: parseFloat(els.windowSeconds.value),
    },
  };
}

async function pickRecordFolder() {
  showError(null);
  els.btnPickFolder.disabled = true;
  try {
    const res = await fetch("/api/pick-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        initial_dir: els.recordDir.value.trim() || null,
      }),
    });
    const data = await res.json();
    if (!data.ok) {
      showError(data.error || "无法打开文件夹选择对话框");
      return;
    }
    if (data.cancelled) return;
    els.recordDir.value = data.path;
  } catch (e) {
    showError(e.message);
  } finally {
    const running = els.btnStop.disabled === false;
    els.btnPickFolder.disabled = running;
  }
}

els.gain.addEventListener("input", () => {
  els.gainValue.textContent = parseFloat(els.gain.value).toFixed(2);
});

els.btnPickFolder.addEventListener("click", pickRecordFolder);

els.btnStart.addEventListener("click", async () => {
  showError(null);
  if (els.recordEnabled.checked && !els.recordDir.value.trim()) {
    showError("请先选择录音保存文件夹");
    return;
  }
  try {
    const res = await fetch("/api/start", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(getPayload()),
    });
    const data = await res.json();
    if (!data.ok) {
      showError(data.error || "启动失败");
      return;
    }
    setRunning(true);
    updateRecordStatus(data.record);
    if (data.running) startStatusPolling();
  } catch (e) {
    showError(e.message);
  }
});

let statusTimer = null;

function startStatusPolling() {
  stopStatusPolling();
  statusTimer = setInterval(async () => {
    try {
      const res = await fetch("/api/status");
      const data = await res.json();
      updateRecordStatus(data.record);
      if (!data.running) stopStatusPolling();
    } catch (_) {
      /* ignore */
    }
  }, 2000);
}

function stopStatusPolling() {
  if (statusTimer) {
    clearInterval(statusTimer);
    statusTimer = null;
  }
}

els.btnStop.addEventListener("click", async () => {
  stopStatusPolling();
  const res = await fetch("/api/stop", { method: "POST" });
  const data = await res.json();
  setRunning(false);
  showError(null);
  updateRecordStatus(data.record);
});

els.btnRefresh.addEventListener("click", loadDevices);

loadDevices();
refreshStatus();
