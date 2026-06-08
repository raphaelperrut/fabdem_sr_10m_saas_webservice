const DEFAULT_API_BASE_URL = "/api/v1";

export class ApiClientError extends Error {
  constructor(errorBody, status) {
    super(errorBody?.message || "A API retornou um erro inesperado.");
    this.name = "ApiClientError";
    this.code = errorBody?.code || "UNKNOWN_API_ERROR";
    this.details = errorBody?.details || {};
    this.retryable = Boolean(errorBody?.retryable);
    this.status = status;
  }
}

export function createApiClient(apiBaseUrl = DEFAULT_API_BASE_URL) {
  const baseUrl = apiBaseUrl.replace(/\/$/, "");

  async function request(path, options = {}) {
    const response = await fetch(`${baseUrl}${path}`, options);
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

  return {
    createJob(file) {
      const formData = new FormData();
      formData.append("file", file);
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

    downloadUrl(downloadPath) {
      if (!downloadPath.startsWith("/api/v1/jobs/")) {
        throw new ApiClientError(
          {
            code: "INVALID_DOWNLOAD_LINK",
            message: "Link de download inválido.",
            details: { downloadPath },
            retryable: false,
          },
          400,
        );
      }
      return downloadPath;
    },
  };
}

export { DEFAULT_API_BASE_URL };
