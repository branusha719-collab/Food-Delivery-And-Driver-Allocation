import { request, requestFile } from "./client.js";

export const getOverview = (days) => request("/api/analytics/overview", { params: { days } });

export const uploadData = (file, dataset, onProgress) => {
  const body = new FormData();
  body.append("file", file);
  body.append("dataset", dataset);
  return request("/api/data/upload", { method: "POST", body, onProgress });
};
export const listUploads = async () => (await request("/api/data/uploads"))?.items ?? [];
export const getTemplate = (dataset) => requestFile(`/api/data/template/${dataset}`);

export const createReport = (type) => request("/api/reports", { method: "POST", body: { type } });
export const listReports = async () => (await request("/api/reports"))?.items ?? [];
export const getReport = (id) => request(`/api/reports/${id}`);
export const getReportPdf = (id) => requestFile(`/api/reports/${id}/pdf`);

export const writeContent = (body) => request("/api/genai/content", { method: "POST", body });
export const askAssistant = (question, history = []) => request("/api/genai/assistant", { method: "POST", body: { question, history } });
