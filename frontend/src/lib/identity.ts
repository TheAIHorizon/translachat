// Stable per-browser user identity stored in localStorage.
// Never changes per-tab. Preserves sender-side message alignment across reloads.

const UID_KEY = "translachat.uid";
const NAME_KEY = "translachat.name";
const READING_LANG_KEY = "translachat.readingLang";
const MODEL_KEYS_KEY = "translachat.modelKeys";

function uuid(): string {
  if ("randomUUID" in crypto) return crypto.randomUUID();
  // Fallback for older browsers.
  return "u_" + Math.random().toString(36).slice(2) + Date.now().toString(36);
}

export function getOrCreateUid(): string {
  let v = localStorage.getItem(UID_KEY);
  if (!v) {
    v = uuid();
    localStorage.setItem(UID_KEY, v);
  }
  return v;
}

export function getName(): string {
  return localStorage.getItem(NAME_KEY) ?? "";
}

export function setName(n: string) {
  localStorage.setItem(NAME_KEY, n);
}

export function getReadingLang(): string {
  return localStorage.getItem(READING_LANG_KEY) ?? "English";
}

export function setReadingLang(v: string) {
  localStorage.setItem(READING_LANG_KEY, v);
}

export function getModelKeys(): string[] | null {
  const raw = localStorage.getItem(MODEL_KEYS_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as unknown;
    if (Array.isArray(parsed) && parsed.every((v) => typeof v === "string")) {
      return parsed as string[];
    }
  } catch {
    /* ignore */
  }
  return null;
}

export function setModelKeys(keys: string[]) {
  localStorage.setItem(MODEL_KEYS_KEY, JSON.stringify(keys));
}

export function newClientMsgId(): string {
  return "m_" + uuid();
}

// ─── Per-room unlock tokens (sessionStorage: cleared when the tab closes) ────

function tokenKey(roomCode: string): string {
  return `translachat.room.${roomCode.toLowerCase()}.token`;
}

export function getRoomToken(roomCode: string): string | null {
  try {
    return sessionStorage.getItem(tokenKey(roomCode));
  } catch {
    return null;
  }
}

export function setRoomToken(roomCode: string, token: string): void {
  try {
    sessionStorage.setItem(tokenKey(roomCode), token);
  } catch {
    /* noop */
  }
}

export function clearRoomToken(roomCode: string): void {
  try {
    sessionStorage.removeItem(tokenKey(roomCode));
  } catch {
    /* noop */
  }
}
