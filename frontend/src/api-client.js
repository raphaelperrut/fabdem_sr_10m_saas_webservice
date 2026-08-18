const DEFAULT_API_BASE_URL = "/api/v1";
const DEFAULT_API_TOKEN = "";

export class ApiClientError extends Error {
  constructor(errorBody, status) {
    super(errorBody?.message || messageForStatus(status));
    this.name = "ApiClientError";
    this.code = errorBody?.code || codeForStatus(status);
    this.details = errorBody?.details || {};
    this.retryable = Boolean(errorBody?.retryable);
    this.status = status;
  }
}

export function createApiClient(apiBaseUrl = DEFAULT_API_BASE_URL, apiToken = DEFAULT_API_TOKEN) {
  const baseUrl = normalizeBaseUrl(apiBaseUrl);
  const bearerToken = String(apiToken || "").trim();

  async function request(path, options = {}) {
    const response = await fetch(`${baseUrl}${path}`, withAuth(options, bearerToken));
    return parseResponse(response);
  }

  async function requestDownload(downloadPath) {
    const response = await fetch(resolveDownloadUrl(downloadPath, baseUrl), withAuth({}, bearerToken));
    return parseDownloadResponse(response);
  }

  async function requestDownloadToFile(downloadPath, fileHandle) {
    const response = await fetch(resolveDownloadUrl(downloadPath, baseUrl), withAuth({}, bearerToken));
    await writeDownloadResponseToFile(response, fileHandle);
  }

  return {
    createJob(file, options = {}) {
      const formData = new FormData();
      formData.append("file", file);
      if (options.referenceFile) {
        formData.append("reference_file", options.referenceFile);
      }
      appendOptional(formData, "sentinel_temporal_start", options.sentinelTemporalStart);
      appendOptional(formData, "sentinel_temporal_end", options.sentinelTemporalEnd);
      appendOptional(
        formData,
        "sentinel_max_cloud_cover_percent",
        options.sentinelMaxCloudCoverPercent,
      );
      appendOptional(formData, "dem_vertical_scale", options.demVerticalScale);
      formData.append("dem_zero_is_nodata", String(Boolean(options.demZeroIsNodata)));
      return request("/jobs", {
        method: "POST",
        body: formData,
      });
    },

    getJob(jobId) {
      return request(`/jobs/${encodeURIComponent(jobId)}`);
    },

    listArtifacts(jobId) {
      return request(`/jobs/${encodeURIComponent(jobId)}/artifacts`);
    },

    cancelJob(jobId) {
      return request(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" });
    },

    retryJob(jobId) {
      return request(`/jobs/${encodeURIComponent(jobId)}/retry`, { method: "POST" });
    },

    async downloadJson(downloadPath) {
      const response = await fetch(resolveDownloadUrl(downloadPath, baseUrl), withAuth({}, bearerToken));
      const contentType = response.headers.get("content-type") || "";

      if (!response.ok) {
        const payload = contentType.includes("application/json") ? await response.json() : {};
        throw new ApiClientError(payload.error, response.status);
      }

      if (!contentType.includes("application/json")) {
        throw new ApiClientError(
          {
            code: "UNEXPECTED_ARTIFACT_CONTENT_TYPE",
            message: "O artifact baixado não contém JSON válido.",
            details: { contentType },
            retryable: false,
          },
          422,
        );
      }

      return response.json();
    },

    downloadBlob(downloadPath) {
      return requestDownload(downloadPath);
    },

    downloadToFile(downloadPath, fileHandle) {
      return requestDownloadToFile(downloadPath, fileHandle);
    },

    cleanupTemporaryFiles() {
      return request("/maintenance/temporary-files/cleanup", { method: "POST" });
    },

    downloadUrl(downloadPath) {
      return resolveDownloadUrl(downloadPath, baseUrl);
    },
  };
}

function appendOptional(formData, fieldName, value) {
  const normalized = String(value || "").trim();
  if (normalized) {
    formData.append(fieldName, normalized);
  }
}

async function parseResponse(response) {
  const contentType = response.headers.get("content-type") || "";

  if (!response.ok) {
    const payload = contentType.includes("application/json") ? await response.json() : {};
    throw new ApiClientError(payload.error, response.status);
  }

  if (contentType.includes("application/json")) {
    return response.json();
  }

  return response.blob();
}

async function parseDownloadResponse(response) {
  const contentType = response.headers.get("content-type") || "";

  if (!response.ok) {
    const payload = contentType.includes("application/json") ? await response.json() : {};
    throw new ApiClientError(payload.error, response.status);
  }

  return {
    blob: await response.blob(),
    filename: filenameFromContentDisposition(response.headers.get("content-disposition")),
    contentType,
  };
}

async function writeDownloadResponseToFile(response, fileHandle) {
  const contentType = response.headers.get("content-type") || "";

  if (!response.ok) {
    const payload = contentType.includes("application/json") ? await response.json() : {};
    throw new ApiClientError(payload.error, response.status);
  }

  const writable = await fileHandle.createWritable();
  if (response.body?.pipeTo) {
    await response.body.pipeTo(writable);
    return;
  }

  try {
    await writable.write(await response.blob());
  } finally {
    await writable.close();
  }
}

function withAuth(options, bearerToken) {
  const headers = new Headers(options.headers || {});
  if (bearerToken) {
    headers.set("Authorization", `Bearer ${bearerToken}`);
  }
  return { ...options, headers };
}

function normalizeBaseUrl(apiBaseUrl) {
  const normalized = String(apiBaseUrl || DEFAULT_API_BASE_URL).trim() || DEFAULT_API_BASE_URL;
  return normalized.replace(/\/$/, "");
}

function resolveDownloadUrl(downloadPath, baseUrl) {
  const normalizedPath = String(downloadPath || "").trim();
  let resolved;

  try {
    resolved = new URL(normalizedPath);
  } catch {
    try {
      resolved = new URL(normalizedPath, originForBaseUrl(baseUrl));
    } catch {
      throw invalidDownloadLink(normalizedPath);
    }
  }

  if (!resolved.pathname.startsWith("/api/v1/jobs/")) {
    throw invalidDownloadLink(normalizedPath);
  }

  return resolved.toString();
}

function originForBaseUrl(baseUrl) {
  try {
    return new URL(baseUrl).origin;
  } catch {
    return window.location.origin;
  }
}

function invalidDownloadLink(downloadPath) {
  return new ApiClientError(
    {
      code: "INVALID_DOWNLOAD_LINK",
      message: "Link de download inválido.",
      details: { downloadPath },
      retryable: false,
    },
    400,
  );
}

function filenameFromContentDisposition(contentDisposition) {
  if (!contentDisposition) return null;
  const match = /filename="?([^";]+)"?/i.exec(contentDisposition);
  return match?.[1] || null;
}

function codeForStatus(status) {
  if (status === 401) return "UNAUTHENTICATED";
  if (status === 404) return "NOT_FOUND";
  if (status === 422) return "INVALID_REQUEST";
  if (status >= 500) return "SERVER_ERROR";
  return "UNKNOWN_API_ERROR";
}

function messageForStatus(status) {
  if (status === 401) return "Token local ausente ou inválido.";
  if (status === 404) return "Recurso não encontrado na API.";
  if (status === 422) return "A API recusou os dados enviados.";
  if (status >= 500) return "A API encontrou uma falha interna.";
  return "A API retornou um erro inesperado.";
}

export { DEFAULT_API_BASE_URL, DEFAULT_API_TOKEN, resolveDownloadUrl };
