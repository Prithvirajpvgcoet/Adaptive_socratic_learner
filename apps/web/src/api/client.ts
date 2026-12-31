import axios from "axios";
import type { CitationItem } from "../types";

export const API_BASE_URL = import.meta.env.VITE_API_URL ?? "/api";

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("socratic_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export async function streamTutorTurn(
  conceptId: number,
  message: string,
  onDelta: (chunk: string) => void,
  onDone: (meta: { citations: CitationItem[]; probe_count: number; hint_level: number }) => void,
  onError: (errMsg: string) => void
): Promise<void> {
  const token = localStorage.getItem("socratic_token");
  const resp = await fetch(`${API_BASE_URL}/tutor/turn/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ concept_id: conceptId, message, mode: "free" }),
  });

  if (!resp.ok || !resp.body) {
    onError(`Stream failed (HTTP ${resp.status})`);
    return;
  }

  const reader = resp.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n\n");
    buffer = lines.pop() ?? "";

    for (const block of lines) {
      const line = block.trim();
      if (!line.startsWith("data: ")) continue;
      const data = JSON.parse(line.slice(6));
      if (data.error) {
        onError(data.error);
        return;
      }
      if (data.delta) onDelta(data.delta);
      if (data.done) {
        onDone({
          citations: data.citations ?? [],
          probe_count: data.probe_count ?? 0,
          hint_level: data.hint_level ?? 0,
        });
      }
    }
  }
}

export * from "../types";
