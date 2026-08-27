import { createApiClient } from "./api-client.js";
import { loadRuntimeConfig } from "./config.js";
import {
  findJsonArtifact,
  findPreviewArtifact,
  renderErrorState,
  renderJobTimeline,
  renderResultArtifacts,
  renderUploadForm,
  renderWarnings,
} from "./components.js";

const POLL_INTERVAL_MS = 3000;
const ACTIVE_JOB_STORAGE_KEY = "dtm_sr.active_job_id";
const JOB_QUEUE_STORAGE_KEY = "dtm_sr.job_queue";

const state = {
  config: loadRuntimeConfig(),
  isSubmitting: false,
  job: null,
  queuedJobs: [],
  artifacts: null,
  metadata: null,
  qaReport: null,
  previewObjectUrl: null,
  isCancelingJob: false,
  isRetryingJob: false,
  cleanupResult: null,
  isCleaningTemporaryFiles: false,
  autoSaveOutputs: false,
  outputDirectoryHandle: null,
  outputDirectoryName: "",
  autoSaveStatus: "",
  isAutoSavingOutputs: false,
  autoSavedJobIds: new Set(),
  autoSavingJobIds: new Set(),
  isRefreshingQueue: false,
  artifactsJobId: null,
  error: null,
  pollHandle: null,
};

let apiClient = buildApiClient();

const uploadRoot = document.querySelector("#upload-root");
const timelineRoot = document.querySelector("#timeline-root");
const resultRoot = document.querySelector("#result-root");
const errorRoot = document.querySelector("#error-root");

let uploadFormRendered = false;

render();
restoreTrackedJob();

function buildApiClient() {
  return createApiClient(state.config.apiBaseUrl, state.config.apiToken);
}

function render() {
  if (!uploadFormRendered) {
    renderUploadForm(uploadRoot, state);
    attachUploadHandler();
    uploadFormRendered = true;
  }
  renderJobTimeline(timelineRoot, state.job, {
    isCanceling: state.isCancelingJob,
    isRetrying: state.isRetryingJob,
    queueItems: state.queuedJobs,
  });
  renderResultArtifacts(resultRoot, state.artifacts, apiClient, {
    metadata: state.metadata,
    qaReport: state.qaReport,
    previewUrl: state.previewObjectUrl,
    cleanupResult: state.cleanupResult,
    isCleaningTemporaryFiles: state.isCleaningTemporaryFiles,
    autoSave: {
      canChooseDirectory: Boolean(window.showDirectoryPicker),
      isEnabled: state.autoSaveOutputs,
      directoryName: state.outputDirectoryName,
      status: state.autoSaveStatus,
      isSaving: state.isAutoSavingOutputs,
    },
  });
  renderErrorState(errorRoot, state.error);
  attachCancelHandler();
  attachRetryHandler();
  attachQueueHandlers();
  attachDownloadHandlers();
  attachAutoSaveHandlers();
  attachCleanupHandler();
}

function attachQueueHandlers() {
  document.querySelectorAll("[data-select-job]").forEach((button) => {
    button.addEventListener("click", async () => {
      const jobId = button.getAttribute("data-select-job");
      const item = state.queuedJobs.find((candidate) => candidate.job_id === jobId);
      if (!item) return;
      state.job = item;
      await loadArtifactsForJob(item);
      render();
    });
  });
}

function attachRetryHandler() {
  const button = document.querySelector("[data-retry-job]");
  if (!button || !state.job?.job_id) return;

  button.addEventListener("click", async () => {
    state.isRetryingJob = true;
    state.error = null;
    render();
    try {
      state.job = await apiClient.retryJob(state.job.job_id);
      const queueIndex = state.queuedJobs.findIndex(
        (item) => item.job_id === state.job.job_id,
      );
      if (queueIndex >= 0) {
        state.queuedJobs[queueIndex] = {
          ...state.job,
          filename: state.queuedJobs[queueIndex].filename,
        };
      }
      state.artifacts = null;
      state.artifactsJobId = null;
      persistJobQueue();
      startPolling(state.job.job_id);
    } catch (error) {
      state.error = error;
    } finally {
      state.isRetryingJob = false;
      render();
    }
  });
}

function attachCancelHandler() {
  const button = document.querySelector("[data-cancel-job]");
  if (!button || !state.job?.job_id) return;

  button.addEventListener("click", async () => {
    state.isCancelingJob = true;
    state.error = null;
    render();

    try {
      state.job = await apiClient.cancelJob(state.job.job_id);
      if (state.job.status === "canceled") {
        stopPolling();
        state.artifacts = await apiClient.listArtifacts(state.job.job_id);
      }
    } catch (error) {
      state.error = error;
    } finally {
      state.isCancelingJob = false;
      render();
    }
  });
}

function attachUploadHandler() {
  const form = document.querySelector("#job-upload-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const files = Array.from(document.querySelector("#raster-file").files || []);
    const referenceFile = document.querySelector("#reference-dem-file")?.files?.[0] || null;
    if (!files.length) return;

    state.isSubmitting = true;
    const submitButton = form.querySelector('button[type="submit"]');
    if (submitButton) {
      submitButton.disabled = true;
      submitButton.textContent = "Enviando...";
    }
    state.error = null;
    state.metadata = null;
    state.qaReport = null;
    state.cleanupResult = null;
    state.autoSaveStatus = "";
    revokePreviewObjectUrl();
    render();

    try {
      const formData = new FormData(form);
      const demScaleOperation = String(
        formData.get("demScaleOperation") || "multiply",
      );

      const demScaleFactor = Number.parseInt(
        String(formData.get("demScaleFactor") || "1"),
        10,
      );

      if (!Number.isInteger(demScaleFactor) || demScaleFactor <= 0) {
        throw new Error("O fator de escala deve ser um número inteiro maior que zero.");
      }

      const demVerticalScale =
        demScaleOperation === "divide"
          ? 1 / demScaleFactor
          : demScaleFactor;
      const commonOptions = {
        referenceFile,
        sentinelTemporalStart: formData.get("sentinelTemporalStart"),
        sentinelTemporalEnd: formData.get("sentinelTemporalEnd"),
        sentinelMaxCloudCoverPercent: formData.get("sentinelMaxCloudCoverPercent"),
        demVerticalScale,
        demZeroIsNodata: formData.get("demZeroIsNodata") === "on",
      };
      for (const file of files) {
        const created = await apiClient.createJob(file, commonOptions);
        const queuedJob = {
          job_id: created.job_id,
          filename: file.name,
          status: created.status,
          progress: { current_step: "queued", percent: 10 },
        };
        state.queuedJobs.push(queuedJob);
        state.job ||= queuedJob;
        renderWarnings(errorRoot, created.warnings);
        persistJobQueue();
        render();
      }
      startQueuePolling();
    } catch (error) {
      state.error = error;
    } finally {
      state.isSubmitting = false;
      if (submitButton) {
        submitButton.disabled = false;
        submitButton.textContent = "Criar jobs em fila";
      }
      render();
    }
  });
}

function attachDownloadHandlers() {
  document.querySelectorAll("[data-download-link]").forEach((link) => {
    link.addEventListener("click", async (event) => {
      event.preventDefault();
      const downloadPath = link.getAttribute("data-download-path");
      const filename = link.getAttribute("data-filename") || link.getAttribute("download");
      try {
        const download = await apiClient.downloadBlob(downloadPath);
        triggerBrowserDownload(download.blob, download.filename || filename || "artifact.bin");
      } catch (error) {
        state.error = error;
        render();
      }
    });
  });
}

function attachAutoSaveHandlers() {
  const toggle = document.querySelector("[data-auto-save-toggle]");
  const chooseButton = document.querySelector("[data-choose-output-directory]");

  if (toggle) {
    toggle.addEventListener("change", () => {
      state.autoSaveOutputs = Boolean(toggle.checked);
      if (!state.autoSaveOutputs) {
        state.autoSaveStatus = "";
      } else if (!window.showDirectoryPicker) {
        state.autoSaveStatus = "Os artifacts serao baixados automaticamente pelo navegador.";
      }
      render();
    });
  }

  if (!chooseButton) return;

  chooseButton.addEventListener("click", async () => {
    if (!window.showDirectoryPicker) {
      state.autoSaveStatus = "Escolha de pasta local indisponivel neste navegador.";
      render();
      return;
    }

    try {
      state.outputDirectoryHandle = await window.showDirectoryPicker({ mode: "readwrite" });
      state.outputDirectoryName = state.outputDirectoryHandle?.name || "pasta selecionada";
      state.autoSaveStatus = "Pasta pronta para receber os artifacts quando o job terminar.";
    } catch (error) {
      if (error?.name !== "AbortError") {
        state.error = error;
      }
    } finally {
      render();
    }
  });
}

function attachCleanupHandler() {
  const button = document.querySelector("[data-clean-temp-files]");
  if (!button) return;

  button.addEventListener("click", async () => {
    state.isCleaningTemporaryFiles = true;
    state.error = null;
    render();

    try {
      state.cleanupResult = await apiClient.cleanupTemporaryFiles();
    } catch (error) {
      state.error = error;
    } finally {
      state.isCleaningTemporaryFiles = false;
      render();
    }
  });
}

function startPolling(jobId) {
  const existing = state.queuedJobs.find((item) => item.job_id === jobId);
  if (!existing) {
    state.queuedJobs.push({ job_id: jobId, filename: jobId, status: "queued" });
  }
  persistJobQueue();
  startQueuePolling();
}

function startQueuePolling() {
  if (!state.queuedJobs.length) return;
  window.localStorage.setItem(ACTIVE_JOB_STORAGE_KEY, state.queuedJobs[0].job_id);
  stopPolling();
  state.pollHandle = window.setInterval(refreshQueue, POLL_INTERVAL_MS);
  refreshQueue();
}

function restoreTrackedJob() {
  const queryJobId = String(new URLSearchParams(window.location.search).get("job_id") || "").trim();
  try {
    const savedQueue = JSON.parse(window.localStorage.getItem(JOB_QUEUE_STORAGE_KEY) || "[]");
    if (Array.isArray(savedQueue)) {
      state.queuedJobs = savedQueue.filter((item) => item?.job_id);
    }
  } catch {
    state.queuedJobs = [];
  }
  const legacyJobId = String(window.localStorage.getItem(ACTIVE_JOB_STORAGE_KEY) || "").trim();
  const jobId = queryJobId || legacyJobId;
  if (jobId && !state.queuedJobs.some((item) => item.job_id === jobId)) {
    state.queuedJobs.push({ job_id: jobId, filename: jobId, status: "queued" });
  }
  if (state.queuedJobs.length) startQueuePolling();
}

function persistJobQueue() {
  const serializable = state.queuedJobs.map(({ job_id, filename, status }) => ({
    job_id,
    filename,
    status,
  }));
  window.localStorage.setItem(JOB_QUEUE_STORAGE_KEY, JSON.stringify(serializable));
}

function stopPolling() {
  if (state.pollHandle) {
    window.clearInterval(state.pollHandle);
    state.pollHandle = null;
  }
}

async function refreshQueue() {
  if (state.isRefreshingQueue) return;
  state.isRefreshingQueue = true;
  try {
    for (let index = 0; index < state.queuedJobs.length; index += 1) {
      const item = state.queuedJobs[index];
      if (!isTerminalStatus(item.status)) {
        const refreshed = await apiClient.getJob(item.job_id);
        state.queuedJobs[index] = { ...refreshed, filename: item.filename || item.job_id };
      }
    }
    persistJobQueue();

    const focus =
      state.queuedJobs.find((item) => item.status === "running") ||
      state.queuedJobs.find((item) => item.status === "queued") ||
      state.queuedJobs.at(-1);
    state.job = focus || null;
    if (focus) await loadArtifactsForJob(focus);

    for (const item of state.queuedJobs) {
      if (item.status === "succeeded" && !state.autoSavedJobIds.has(item.job_id)) {
        const artifacts = await apiClient.listArtifacts(item.job_id);
        void autoSaveArtifactsIfEnabled(item.job_id, artifacts);
      }
    }
    if (state.queuedJobs.every((item) => isTerminalStatus(item.status))) {
      stopPolling();
      window.localStorage.removeItem(ACTIVE_JOB_STORAGE_KEY);
    }
    render();
  } catch (error) {
    stopPolling();
    state.error = error;
    render();
  } finally {
    state.isRefreshingQueue = false;
  }
}

function isTerminalStatus(status) {
  return ["succeeded", "failed", "canceled"].includes(status);
}

async function loadArtifactsForJob(job) {
  if (!job || !isTerminalStatus(job.status)) {
    state.artifacts = null;
    state.artifactsJobId = null;
    state.metadata = null;
    state.qaReport = null;
    revokePreviewObjectUrl();
    return;
  }
  if (state.artifactsJobId === job.job_id) return;
  state.artifacts = await apiClient.listArtifacts(job.job_id);
  state.artifactsJobId = job.job_id;
  await loadResultReports(state.artifacts);
}

async function loadResultReports(artifactsResponse) {
  const artifacts = artifactsResponse?.artifacts || [];
  const metadataArtifact = findJsonArtifact(artifacts, "metadata.json");
  const qaReportArtifact = findJsonArtifact(artifacts, "qa_report.json");
  const previewArtifact = findPreviewArtifact(artifacts);

  state.metadata = metadataArtifact
    ? await apiClient.downloadJson(metadataArtifact.links.download)
    : null;
  state.qaReport = qaReportArtifact
    ? await apiClient.downloadJson(qaReportArtifact.links.download)
    : null;
  state.previewObjectUrl = previewArtifact
    ? await loadPreviewObjectUrl(previewArtifact.links.download)
    : null;
}

async function autoSaveArtifactsIfEnabled(jobId, artifactsResponse) {
  const artifacts = autoSaveArtifactList(artifactsResponse?.artifacts || []);
  if (!state.autoSaveOutputs || !artifacts.length) return;
  if (state.autoSavedJobIds.has(jobId)) return;
  if (state.autoSavingJobIds.has(jobId)) return;
  const canChooseDirectory = Boolean(window.showDirectoryPicker);
  if (canChooseDirectory && !state.outputDirectoryHandle) {
    state.autoSaveStatus = "Escolha uma pasta para salvar automaticamente os artifacts.";
    render();
    return;
  }

  state.autoSavingJobIds.add(jobId);
  state.isAutoSavingOutputs = true;
  state.autoSaveStatus = canChooseDirectory
    ? `Salvando ${artifacts.length} artifact(s) na pasta selecionada...`
    : `Baixando automaticamente ${artifacts.length} artifact(s) pelo navegador...`;
  render();

  try {
    for (const artifact of artifacts) {
      const filename = safeFilename(artifact.filename || `${artifact.artifact_id || "artifact"}.bin`);
      if (canChooseDirectory) {
        const fileHandle = await state.outputDirectoryHandle.getFileHandle(filename, { create: true });
        await apiClient.downloadToFile(artifact.links.download, fileHandle);
      } else {
        const download = await apiClient.downloadBlob(artifact.links.download);
        triggerBrowserDownload(download.blob, download.filename || filename);
      }
    }
    state.autoSavedJobIds.add(jobId);
    state.autoSaveStatus = canChooseDirectory
      ? `${artifacts.length} artifact(s) salvos em ${state.outputDirectoryName}.`
      : `${artifacts.length} artifact(s) enviados para os downloads do navegador.`;
  } catch (error) {
    state.error = error;
    state.autoSaveStatus = "Falha ao salvar automaticamente. Os links de download continuam disponiveis.";
  } finally {
    state.autoSavingJobIds.delete(jobId);
    state.isAutoSavingOutputs = false;
    render();
  }
}

async function loadPreviewObjectUrl(downloadPath) {
  revokePreviewObjectUrl();
  const download = await apiClient.downloadBlob(downloadPath);
  return window.URL.createObjectURL(download.blob);
}

function revokePreviewObjectUrl() {
  if (state.previewObjectUrl) {
    window.URL.revokeObjectURL(state.previewObjectUrl);
    state.previewObjectUrl = null;
  }
}

function triggerBrowserDownload(blob, filename) {
  const objectUrl = window.URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => window.URL.revokeObjectURL(objectUrl), 0);
}

function safeFilename(filename) {
  return String(filename || "artifact.bin").replace(/[\\/:*?"<>|]+/g, "_");
}

function autoSaveArtifactList(artifacts) {
  return [...artifacts]
    .filter((artifact) => {
      const type = String(artifact.type || "").toLowerCase();
      const filename = String(artifact.filename || "").toLowerCase();
      if (type === "input_raster") return false;
      if (filename.includes("input") && filename.includes(".tif")) return false;
      if (type.includes("thumbnail") || filename.includes("thumbnail") || filename.includes("preview")) {
        return false;
      }
      return true;
    })
    .sort((left, right) => autoSavePriority(left) - autoSavePriority(right));
}

function autoSavePriority(artifact) {
  const type = String(artifact.type || "").toLowerCase();
  const filename = String(artifact.filename || "").toLowerCase();
  if (type === "mdt_sr_10m" || filename.endsWith("_sr_10m.tif") || filename.endsWith("_sr_10m.tiff")) return 0;
  if (type.includes("output") || filename.endsWith(".tif") || filename.endsWith(".tiff")) return 1;
  if (type === "metadata" || filename.endsWith("_metadata.json") || filename === "metadata.json") return 2;
  if (type === "qa_report" || filename.endsWith("_qa_report.json") || filename === "qa_report.json") return 3;
  return 10;
}
