const STATUS_LABELS = {
  empty: "Aguardando arquivo",
  validating: "Validando entrada",
  created: "Job criado",
  queued: "Na fila",
  running: "Processando",
  succeeded: "Concluído",
  failed: "Falha",
  canceled: "Cancelado",
};

const STEP_LABELS = {
  upload: "1. Enviar MDT",
  processing: "2. Acompanhar processamento",
  results: "3. Baixar resultados",
};

const PREVIEW_ARTIFACT_TYPES = new Set(["thumbnail", "hillshade", "preview", "result_thumbnail"]);

export function renderApiConfiguration(root, config) {
  root.innerHTML = `
    <section class="api-configuration" data-component="api-configuration">
      <p class="step-label">Configuração local</p>
      <h2>Conectar API local</h2>
      <p>
        Para execução local real, use a API em <code>http://127.0.0.1:8000/api/v1</code>
        e informe o token interno configurado no backend.
      </p>
      <form id="api-config-form">
        <label for="api-base-url">API_BASE_URL</label>
        <input
          id="api-base-url"
          name="apiBaseUrl"
          type="url"
          value="${escapeAttribute(config.apiBaseUrl)}"
          placeholder="http://127.0.0.1:8000/api/v1"
          required
        />
        <label for="api-token">Token local</label>
        <input
          id="api-token"
          name="apiToken"
          type="password"
          value="${escapeAttribute(config.apiToken)}"
          placeholder="dev-token"
          autocomplete="off"
        />
        <button type="submit">Salvar configuração</button>
      </form>
      <p class="microcopy">
        O token é mantido apenas no navegador local e enviado como
        <code>Authorization: Bearer &lt;token&gt;</code>.
      </p>
    </section>
  `;
}


export function renderUploadForm(root, state) {
  root.innerHTML = `
    <section class="upload-form" data-component="upload-form">
      <p class="step-label">${STEP_LABELS.upload}</p>
      <h2>Enviar MDT 30 m</h2>
      <p>
        Use um GeoTIFF ou COG com CRS, transform e nodata válidos. O serviço recusará
        entradas fora dos limites do MVP antes de criar custos de processamento.
      </p>
      <form id="job-upload-form">
        <label for="raster-file">Arquivos de entrada</label>
        <input
          id="raster-file"
          name="file"
          type="file"
          accept=".tif,.tiff"
          aria-label="Arquivo de entrada"
          multiple
          required
        />
        <p class="microcopy">Selecione um ou vários MDTs. Eles serão enviados e processados em fila, um por vez.</p>
        <label for="reference-dem-file">MDT de referencia para QA (opcional)</label>
        <input id="reference-dem-file" name="referenceFile" type="file" accept=".tif,.tiff" />
        <fieldset class="dem-options">
          <legend>Unidades e nodata do MDT</legend>
          <label for="dem-scale-factor">Fator de escala</label>

          <div class="scale-factor-row">
            <select
              id="dem-scale-operation"
              name="demScaleOperation"
              aria-label="Operação do fator de escala"
            >
              <option value="multiply" selected>×</option>
              <option value="divide">÷</option>
            </select>

            <input
              id="dem-scale-factor"
              name="demScaleFactor"
              type="number"
              min="1"
              step="1"
              value="1"
              required
            />
          </div>

          <p class="microcopy">
            Aplicado à altimetria antes de qualquer reamostragem ou inferência.
          </p>
          <label class="checkbox-row" for="dem-zero-is-nodata">
            <input id="dem-zero-is-nodata" name="demZeroIsNodata" type="checkbox" />
            Tratar valor zero como nodata
          </label>
        </fieldset>
        <div class="sentinel-options">
          <label for="sentinel-temporal-start">Início Sentinel-2</label>
          <input id="sentinel-temporal-start" name="sentinelTemporalStart" type="date" />
          <label for="sentinel-temporal-end">Fim Sentinel-2</label>
          <input id="sentinel-temporal-end" name="sentinelTemporalEnd" type="date" />
          <label for="sentinel-cloud-cover">Nuvens máximas (%)</label>
          <input
            id="sentinel-cloud-cover"
            name="sentinelMaxCloudCoverPercent"
            type="number"
            min="0"
            max="100"
            step="1"
            placeholder="30"
          />
        </div>
        <button type="submit" ${state.isSubmitting ? "disabled" : ""}>
          ${state.isSubmitting ? "Enviando fila..." : "Criar jobs em fila"}
        </button>
      </form>
      <p class="microcopy">
        O resultado é um MDT-SR 10 m derivado e experimental. Ele não é um MDT oficial,
        não substitui LiDAR e deve ser avaliado com o QA report.
      </p>
    </section>
  `;
}

export function renderJobTimeline(root, job, options = {}) {
  const status = job?.status || "empty";
  const percent = job?.progress?.percent || 0;
  const stagePercent = job?.progress?.stage_percent;
  const hasStageProgress = Number.isFinite(Number(stagePercent));
  const currentStep = job?.progress?.current_step || "Aguardando upload";
  const etaLabel = formatEta(job?.progress?.eta_seconds);
  const progressMessage = job?.progress?.message || "";
  const unitsLabel = formatUnits(job?.progress?.completed_units, job?.progress?.total_units);
  const canCancel = ["queued", "running"].includes(status);
  const canRetry = status === "failed" && isRetryableFailure(job?.failure_reason);

  root.innerHTML = `
    <section class="job-timeline" data-component="job-timeline" aria-live="polite">
      <p class="step-label">${STEP_LABELS.processing}</p>
      <h2>Acompanhar processamento</h2>
      ${renderJobQueueMarkup(options.queueItems || [], job?.job_id)}
      <ol class="timeline">
        ${timelineItem("created", status, "Upload recebido")}
        ${timelineItem("queued", status, "Na fila do worker")}
        ${timelineItem("running", status, "Processando stack e inferência")}
        ${timelineItem("succeeded", status, "Artefatos disponíveis")}
      </ol>
      ${renderProgressBar("Progresso global", percent, etaLabel)}
      ${hasStageProgress ? renderProgressBar("Etapa atual", Number(stagePercent), unitsLabel) : ""}
      <p><strong>Status:</strong> ${STATUS_LABELS[status] || status}</p>
      <p><strong>Etapa atual:</strong> ${escapeHtml(currentStep)}</p>
      ${progressMessage ? `<p><strong>Detalhe:</strong> ${escapeHtml(progressMessage)}</p>` : ""}
      ${renderFailureReasonMarkup(job?.failure_reason)}
      ${
        canCancel
          ? `<button type="button" data-cancel-job="true" ${options.isCanceling ? "disabled" : ""}>
              ${options.isCanceling ? "Cancelando..." : "Cancelar job"}
            </button>`
          : ""
      }
      ${
        canRetry
          ? `<button type="button" data-retry-job="true" ${options.isRetrying ? "disabled" : ""}>
              ${options.isRetrying ? "Reenfileirando..." : "Tentar novamente"}
            </button>`
          : ""
      }
    </section>
  `;
}

function isRetryableFailure(reason) {
  if (Boolean(reason?.retryable)) return true;
  if (reason?.code !== "INVALID_OUTPUT_RASTER") return false;
  return Array.isArray(reason?.details?.errors) &&
    reason.details.errors.some((item) => item?.code === "NO_VALID_PIXELS");
}

function renderJobQueueMarkup(queueItems, selectedJobId) {
  if (!queueItems.length) return "";
  const items = queueItems
    .map((item, index) => {
      const selected = item.job_id === selectedJobId;
      const status = STATUS_LABELS[item.status] || item.status || "Na fila";
      return `
        <li class="${selected ? "selected" : ""}">
          <button type="button" class="queue-job-button" data-select-job="${escapeAttribute(item.job_id)}">
            <span>${index + 1}. ${escapeHtml(item.filename || item.job_id)}</span>
            <small>${escapeHtml(status)}</small>
          </button>
        </li>`;
    })
    .join("");
  return `
    <section class="job-queue" aria-label="Fila de processamento">
      <h3>Fila (${queueItems.length})</h3>
      <ol>${items}</ol>
    </section>`;
}

function renderProgressBar(label, percent, detail = "") {
  const safePercent = clampPercent(percent);
  return `
    <div class="progress-row">
      <div class="progress-label">
        <strong>${escapeHtml(label)}</strong>
        <span>${escapeHtml(safePercent)}%${detail ? ` - ${escapeHtml(detail)}` : ""}</span>
      </div>
      <div class="progress" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${safePercent}">
        <span style="width: ${safePercent}%"></span>
      </div>
    </div>
  `;
}

function renderFailureReasonMarkup(reason) {
  if (!reason) return "";
  const details = reason.details ? JSON.stringify(reason.details) : "";
  return `
    <div class="failure-reason">
      <p><strong>Causa:</strong> ${escapeHtml(reason.code || "UNKNOWN_ERROR")}</p>
      <p>${escapeHtml(reason.message || "Falha sem mensagem registrada.")}</p>
      ${details ? `<pre>${escapeHtml(details)}</pre>` : ""}
    </div>
  `;
}

export function renderResultArtifacts(root, artifactsResponse, apiClient, previewContext = {}) {
  const artifacts = artifactsResponse?.artifacts || [];
  const artifactItems = artifacts.map((artifact) => renderArtifactItem(artifact, apiClient)).join("");

  root.innerHTML = `
    <section class="result-artifacts" data-component="result-artifacts">
      <p class="step-label">${STEP_LABELS.results}</p>
      <h2>Baixar resultados</h2>
      <p>
        Baixe o raster final, metadata técnica e QA report quando estiverem registrados.
        Downloads usam apenas o endpoint público de artefatos.
      </p>
      ${renderAutoSavePanelMarkup(previewContext.autoSave)}
      ${renderResultPreviewMarkup(artifacts, apiClient, previewContext.previewUrl)}
      ${renderMetadataPanelMarkup(previewContext.metadata, previewContext.qaReport)}
      ${renderCleanupPanelMarkup(previewContext.cleanupResult, previewContext.isCleaningTemporaryFiles)}
      <ul class="artifact-list">
        ${artifactItems || '<li class="empty-state">Nenhum artifact registrado ainda.</li>'}
      </ul>
    </section>
  `;
}

export function renderResultPreview(root, artifactsResponse, apiClient) {
  const artifacts = artifactsResponse?.artifacts || [];
  root.innerHTML = renderResultPreviewMarkup(artifacts, apiClient);
}

export function renderMetadataPanel(root, metadata, qaReport) {
  root.innerHTML = renderMetadataPanelMarkup(metadata, qaReport);
}

export function renderErrorState(root, error) {
  if (!error) {
    root.innerHTML = "";
    return;
  }

  const nextAction = nextActionForError(error);

  root.innerHTML = `
    <section class="error-state" data-component="error-state" role="alert">
      <h2>Não foi possível continuar</h2>
      <p><strong>Status HTTP:</strong> ${escapeHtml(error.status || "não informado")}</p>
      <p><strong>Código:</strong> ${escapeHtml(error.code || "UNKNOWN_ERROR")}</p>
      <p>${escapeHtml(error.message || "Erro inesperado.")}</p>
      <p><strong>Próxima ação:</strong> ${escapeHtml(nextAction)}</p>
    </section>
  `;
}

export function renderWarnings(root, warnings) {
  if (!warnings?.length) {
    return;
  }

  const items = warnings
    .map((warning) => `<li>${escapeHtml(warning.code)} — ${escapeHtml(warning.message)}</li>`)
    .join("");
  root.insertAdjacentHTML(
    "beforeend",
    `<aside class="warnings"><h3>Warnings iniciais</h3><ul>${items}</ul></aside>`,
  );
}

export function findPreviewArtifact(artifacts) {
  return artifacts.find((artifact) => {
    const type = String(artifact.type || "").toLowerCase();
    const filename = String(artifact.filename || "").toLowerCase();
    const contentType = String(artifact.content_type || "").toLowerCase();
    return (
      PREVIEW_ARTIFACT_TYPES.has(type) ||
      filename.includes("thumbnail") ||
      filename.includes("hillshade") ||
      contentType.startsWith("image/")
    );
  });
}

export function findJsonArtifact(artifacts, filename) {
  const expected = String(filename || "").toLowerCase();
  const expectedType = expected.includes("qa_report") ? "qa_report" : "metadata";
  return artifacts.find((artifact) => {
    const artifactFilename = String(artifact.filename || "").toLowerCase();
    const artifactType = String(artifact.type || "").toLowerCase();
    return artifactFilename === expected || artifactType === expectedType;
  });
}

export function isReportArtifact(artifact) {
  const type = String(artifact.type || "").toLowerCase();
  const filename = String(artifact.filename || "").toLowerCase();
  return type === "metadata" || type === "qa_report" || filename.endsWith("_metadata.json") || filename.endsWith("_qa_report.json");
}

function renderCleanupPanelMarkup(cleanupResult = null, isCleaning = false) {
  const summary = cleanupResult
    ? `<p class="microcopy">Limpeza concluída: ${escapeHtml(cleanupResult.deleted_file_count || 0)} arquivo(s) e ${escapeHtml(cleanupResult.deleted_dir_count || 0)} diretório(s) removidos.</p>`
    : `<p class="microcopy">Remove arquivos temporários remanescentes configurados no backend. Não apaga artifacts finais do job.</p>`;

  return `
    <section class="cleanup-panel" data-component="cleanup-panel">
      <h3>Limpeza operacional</h3>
      ${summary}
      <button type="button" data-clean-temp-files="true" ${isCleaning ? "disabled" : ""}>
        ${isCleaning ? "Limpando..." : "Limpar temporários"}
      </button>
    </section>
  `;
}

function renderAutoSavePanelMarkup(autoSave = {}) {
  const canChooseDirectory = Boolean(autoSave?.canChooseDirectory);
  const isEnabled = Boolean(autoSave?.isEnabled);
  const directoryName = autoSave?.directoryName || "";
  const status = autoSave?.status || "";
  const isSaving = Boolean(autoSave?.isSaving);
  const destinationLabel = "Baixar outputs automaticamente pelo navegador";

  return `
    <section class="auto-save-panel" data-component="auto-save-panel">
      <h3>Salvar automaticamente</h3>
      <label class="checkbox-row">
        <input
          type="checkbox"
          data-auto-save-toggle="true"
          ${isEnabled ? "checked" : ""}
        />
        <span>${escapeHtml(destinationLabel)}</span>
      </label>
      <button
        type="button"
        data-choose-output-directory="true"
        ${!isEnabled || !canChooseDirectory || isSaving ? "disabled" : ""}
      >
        ${
          canChooseDirectory
            ? directoryName
              ? "Trocar pasta"
              : "Selecionar pasta"
            : "Escolher pasta requer Chrome ou Edge"
        }
      </button>
      <p class="microcopy">
        ${escapeHtml(
          canChooseDirectory
            ? directoryName
              ? `Pasta selecionada: ${directoryName}`
              : "Selecione uma pasta antes do job terminar."
            : "O Firefox nao permite que uma aplicacao web escreva em uma pasta escolhida. Use Chrome/Edge para selecionar a pasta, ou configure a pasta de Downloads no navegador.",
        )}
      </p>
      ${status ? `<p class="microcopy">${escapeHtml(status)}</p>` : ""}
    </section>
  `;
}

function renderResultPreviewMarkup(artifacts, apiClient, previewUrl = null) {
  const previewArtifact = findPreviewArtifact(artifacts);
  if (!previewArtifact) {
    return `
      <section class="result-preview empty-preview" data-component="result-preview">
        <h3>Preview simples</h3>
        <p>Preview ainda não disponível. Baixe o QA report antes de usar o raster final.</p>
      </section>
    `;
  }

  if (!previewUrl) {
    return `
      <section class="result-preview empty-preview" data-component="result-preview">
        <h3>Preview simples</h3>
        <p>Preview identificado, mas ainda não carregado. O download autenticado permanece disponível.</p>
      </section>
    `;
  }

  return `
    <section class="result-preview" data-component="result-preview">
      <h3>Preview simples</h3>
      <img src="${previewUrl}" alt="Preview leve do resultado por thumbnail ou hillshade" loading="lazy" />
      <p class="microcopy">
        Preview informativo gerado pelo backend. Não há ferramentas de edição cartográfica no MVP.
      </p>
    </section>
  `;
}

function renderMetadataPanelMarkup(metadata, qaReport) {
  const grid = extractGrid(metadata, qaReport);
  const warnings = extractWarnings(metadata, qaReport);
  const scientific = extractScientificValidation(metadata, qaReport);
  const areaLabel = grid.area_square_meters ? `${formatNumber(grid.area_square_meters)} m²` : "não registrado";
  const resolutionLabel = grid.resolution ? grid.resolution.join(" × ") : "não registrada";
  const crsLabel = grid.crs || "não registrado";
  const warningItems = warnings.map((warning) => `<li>${escapeHtml(warning)}</li>`).join("");

  return `
    <section class="metadata-panel" data-component="metadata-panel">
      <h3>Metadados essenciais</h3>
      <dl>
        <div><dt>Área</dt><dd>${escapeHtml(areaLabel)}</dd></div>
        <div><dt>Resolução</dt><dd>${escapeHtml(resolutionLabel)}</dd></div>
        <div><dt>CRS</dt><dd>${escapeHtml(crsLabel)}</dd></div>
        <div><dt>QA SR</dt><dd>${escapeHtml(scientific)}</dd></div>
      </dl>
      <aside class="warnings preview-warnings">
        <h4>Warnings antes do download</h4>
        <ul>${warningItems || "<li>Nenhum warning reportado.</li>"}</ul>
      </aside>
    </section>
  `;
}

function extractGrid(metadata, qaReport) {
  const grid = qaReport?.output?.grid || metadata?.output?.model_output?.target_grid || {};
  const resolution = Array.isArray(grid.resolution) ? grid.resolution.map(String) : null;
  const width = Number(grid.width || 0);
  const height = Number(grid.height || 0);
  const resolutionX = Number(grid.resolution?.[0] || 0);
  const resolutionY = Number(grid.resolution?.[1] || 0);
  const areaSquareMeters = width > 0 && height > 0 ? width * height * resolutionX * resolutionY : null;

  return {
    area_square_meters: areaSquareMeters,
    resolution,
    crs: grid.crs,
  };
}

function extractScientificValidation(metadata, qaReport) {
  const scientific =
    qaReport?.scientific_validation ||
    metadata?.scientific_validation ||
    metadata?.model?.metadata?.scientific_validation;
  if (!scientific?.available) return "nao calculado";
  const decision = scientific.decision || "sem decisao";
  const p95 = scientific.interpolation_difference?.bicubic?.p95_abs_delta_m;
  const samples = scientific.sample_count;
  const suffix = Number.isFinite(Number(p95))
    ? `; P95 vs bicubica ${Number(p95).toFixed(2)} m`
    : "";
  const sampleSuffix = Number.isFinite(Number(samples))
    ? `; ${formatNumber(samples)} amostras`
    : "";
  return `${decision}${suffix}${sampleSuffix}`;
}

function extractWarnings(metadata, qaReport) {
  const warnings = qaReport?.warnings || metadata?.warnings || [];
  return warnings.map((warning) => {
    const code = warning.code || "WARNING";
    const message = warning.message || "Warning sem mensagem.";
    return `${code} — ${message}`;
  });
}

function timelineItem(step, status, label) {
  const isActive = status === step || (status === "running" && step === "running");
  const isDone = status === "succeeded" || doneSteps(status).includes(step);
  const cssClass = isActive ? "active" : isDone ? "done" : "pending";
  return `<li class="${cssClass}"><span>${label}</span></li>`;
}

function doneSteps(status) {
  if (status === "created") return ["created"];
  if (status === "queued") return ["created", "queued"];
  if (status === "running") return ["created", "queued", "running"];
  return [];
}

function renderArtifactItem(artifact, apiClient) {
  const downloadUrl = apiClient.downloadUrl(artifact.links.download);
  const filename = artifact.filename || "artifact.bin";

  return `
    <li>
      <strong>${escapeHtml(filename)}</strong>
      <span>${escapeHtml(artifact.type)} · ${formatBytes(artifact.size_bytes)}</span>
      <a
        href="${downloadUrl}"
        download="${escapeHtml(filename)}"
        data-download-link="true"
        data-download-path="${escapeAttribute(artifact.links.download)}"
        data-filename="${escapeAttribute(filename)}"
      >Baixar</a>
    </li>
  `;
}

function nextActionForError(error) {
  if (error.status === 401 || error.code === "UNAUTHENTICATED") {
    return "Informe o token local correto e verifique AUTH_REQUIRED/INTERNAL_AUTH_TOKENS no backend.";
  }
  if (error.status === 404 || error.code === "NOT_FOUND") {
    return "Verifique se a API base URL aponta para o backend correto e se o job/artifact ainda existe.";
  }
  if (error.status === 422 || error.code === "INVALID_REQUEST" || error.code === "INVALID_RASTER") {
    return "Corrija o arquivo ou os parâmetros enviados antes de criar um novo job.";
  }
  if (error.status >= 500) {
    return "Consulte os logs da API/worker local e tente novamente após corrigir a falha do serviço.";
  }
  if (error.retryable) {
    return "Revise a entrada e tente novamente. Se persistir, acompanhe o status do job.";
  }
  return "Corrija o arquivo ou escolha outro recorte antes de criar um novo job.";
}

function escapeAttribute(value) {
  return escapeHtml(value).replaceAll("`", "&#096;");
}

function formatBytes(sizeBytes) {
  if (sizeBytes < 1024) return `${sizeBytes} B`;
  if (sizeBytes < 1024 * 1024) return `${(sizeBytes / 1024).toFixed(1)} KB`;
  return `${(sizeBytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatNumber(value) {
  return new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 }).format(value);
}

function formatUnits(completedUnits, totalUnits) {
  if (completedUnits === null || completedUnits === undefined) return "";
  if (totalUnits === null || totalUnits === undefined) return "";
  return `${completedUnits}/${totalUnits}`;
}

function clampPercent(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return 0;
  return Math.max(0, Math.min(100, Math.round(number)));
}

function formatEta(etaSeconds) {
  if (etaSeconds === null || etaSeconds === undefined) return "";
  const seconds = Math.max(0, Math.round(Number(etaSeconds)));
  if (!Number.isFinite(seconds)) return "";
  if (seconds === 0) return "finalizando";
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return `~${minutes} min restantes`;
  const hours = Math.floor(minutes / 60);
  const remainingMinutes = minutes % 60;
  return remainingMinutes
    ? `~${hours} h ${remainingMinutes} min restantes`
    : `~${hours} h restantes`;
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
