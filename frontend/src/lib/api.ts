import type { ModelSpec } from "./protocol";

export async function fetchModels(): Promise<{ models: ModelSpec[]; defaults: string[] }> {
  const res = await fetch("/api/models");
  if (!res.ok) throw new Error(`GET /api/models: ${res.status}`);
  return res.json();
}

export async function fetchHealth(): Promise<{
  ok: boolean;
  backends: { engine: boolean; ollama: boolean; openai: boolean };
}> {
  const res = await fetch("/health");
  if (!res.ok) throw new Error(`GET /health: ${res.status}`);
  return res.json();
}

export interface RoomInfo {
  code: string;
  persistent: boolean;
}

export async function fetchRoomInfo(code: string): Promise<RoomInfo> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}`);
  if (!res.ok) throw new Error(`GET room info: ${res.status}`);
  return res.json();
}

export async function persistRoom(
  code: string,
  passphrase: string,
  currentPassphrase?: string,
): Promise<{ token: string }> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/persist`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      passphrase,
      current_passphrase: currentPassphrase ?? null,
    }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `persist failed: ${res.status}`);
  }
  return res.json();
}

export async function unlockRoom(code: string, passphrase: string): Promise<{ token: string }> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/unlock`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ passphrase }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `unlock failed: ${res.status}`);
  }
  return res.json();
}

export async function deleteRoom(code: string, token: string): Promise<void> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}`, {
    method: "DELETE",
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error(`delete failed: ${res.status}`);
}

export function exportUrl(code: string, token: string, format: "md" | "json"): string {
  const q = new URLSearchParams({ token });
  return `/api/rooms/${encodeURIComponent(code)}/export.${format}?${q.toString()}`;
}

// ─── Documents (v2) ──────────────────────────────────────────────────

import type { DocumentSummary, FullDocument, BlockTranslation } from "./protocol";

export async function listDocuments(code: string): Promise<DocumentSummary[]> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/documents`);
  if (!res.ok) throw new Error(`list documents: ${res.status}`);
  const body = await res.json();
  return body.documents ?? [];
}

export async function fetchDocument(code: string, docId: string): Promise<FullDocument> {
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/documents/${docId}`);
  if (!res.ok) throw new Error(`fetch document: ${res.status}`);
  return res.json();
}

export async function uploadDocument(
  code: string,
  file: File,
  meta: { uploadedByUid: string; uploadedByName: string; readingLang: string },
  token: string | null,
): Promise<FullDocument> {
  const fd = new FormData();
  fd.append("file", file);
  fd.append("uploaded_by_uid", meta.uploadedByUid);
  fd.append("uploaded_by_name", meta.uploadedByName);
  fd.append("reading_lang", meta.readingLang);
  const headers: HeadersInit = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/documents`, {
    method: "POST",
    body: fd,
    headers,
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `upload failed: ${res.status}`);
  }
  return res.json();
}

export async function deleteDocument(code: string, docId: string, token: string | null): Promise<void> {
  const headers: HeadersInit = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(`/api/rooms/${encodeURIComponent(code)}/documents/${docId}`, {
    method: "DELETE",
    headers,
  });
  if (!res.ok) throw new Error(`delete failed: ${res.status}`);
}

export async function updateBlock(
  code: string,
  docId: string,
  blockId: string,
  text: string,
  authLang: string,
  editorUid: string,
  token: string | null,
): Promise<{ id: string; text: string; auth_lang: string }> {
  const headers: HeadersInit = { "Content-Type": "application/json" };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(
    `/api/rooms/${encodeURIComponent(code)}/documents/${docId}/blocks/${blockId}`,
    {
      method: "PATCH",
      headers,
      body: JSON.stringify({ text, auth_lang: authLang, editor_uid: editorUid }),
    },
  );
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `update failed: ${res.status}`);
  }
  return res.json();
}

export async function revertBlock(
  code: string,
  docId: string,
  blockId: string,
  token: string | null,
): Promise<{ id: string; text: string; auth_lang: string }> {
  const headers: HeadersInit = {};
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(
    `/api/rooms/${encodeURIComponent(code)}/documents/${docId}/blocks/${blockId}/revert`,
    { method: "POST", headers },
  );
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `revert failed: ${res.status}`);
  }
  return res.json();
}

export async function translateBlock(
  code: string,
  docId: string,
  blockId: string,
  targetLang: string,
  modelKey: string,
): Promise<BlockTranslation> {
  const res = await fetch(
    `/api/rooms/${encodeURIComponent(code)}/documents/${docId}/blocks/${blockId}/translate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_lang: targetLang, model_key: modelKey }),
    },
  );
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(detail.detail ?? `translate failed: ${res.status}`);
  }
  return res.json();
}
