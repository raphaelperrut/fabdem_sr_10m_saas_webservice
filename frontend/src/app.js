import { createApiClient } from "./api-client.js";
import {
  renderErrorState,
  renderJobTimeline,
  renderResultArtifacts,
  renderUploadForm,
  renderWarnings,
} from "./components.js";

const POLL_INTERVAL_MS = 3000;

const state = {
  isSubmitting: false,
  job: null,
  artifacts: null,
  error: null,
  pollHandle: null,
};

const apiClient = createApiClient(window.DTM_SR_API_BASE_URL || "/api/v1");
const uploadRoot = document.querySelector("#upload-root");
const timelineRoot = document.querySelector("#timeline-root");
const resultRoot = document.querySelector("#result-root");
const errorRoot = document.querySelector("#error-root");

render();

function render() {
  renderUploadForm(uploadRoot, state);
  renderJobTimeline(timelineRoot, state.job);
  renderResultArtifacts(resultRoot, state.artifacts, apiClient);
  renderErrorState(errorRoot, state.error);
  attachUploadHandler();
}

function attachUploadHandler() {
  const form = document.querySelector("#job-upload-form");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const file = document.querySelector("#raster-file").files[0];
    if (!file) return;

    state.isSubmitting = true;
    state.error = null;
    render();

    try {
      const created = await apiClient.createJob(file);
      state.job = {
        job_id: created.job_id,
        status: created.status,
        progress: { current_step: "queued", percent: 10 },
      };
      renderWarnings(errorRoot, created.warnings);
      startPolling(created.job_id);
    } catch (error) {
      state.error = error;
    } finally {
      state.isSubmitting = false;
      render();
    }
  });
}

function startPolling(jobId) {
  stopPolling();
  state.pollHandle = window.setInterval(() => refreshJob(jobId), POLL_INTERVAL_MS);
  refreshJob(jobId);
}

function stopPolling() {
  if (state.pollHandle) {
    window.clearInterval(state.pollHandle);
    state.pollHandle = null;
  }
}

async function refreshJob(jobId) {
  try {
    state.job = await apiClient.getJob(jobId);
    if (["succeeded", "failed", "canceled"].includes(state.job.status)) {
      stopPolling();
      state.artifacts = await apiClient.listArtifacts(jobId);
    }
    render();
  } catch (error) {
    stopPolling();
    state.error = error;
    render();
  }
}
