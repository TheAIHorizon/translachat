import { create } from "zustand";
import type {
  BlockTranslation, ChatMessage, DocumentSummary, FullDocument, Peer, Translation,
} from "../lib/protocol";

type Status = "idle" | "connecting" | "open" | "closed";

interface RoomState {
  status: Status;
  roomCode: string;
  myUid: string;
  peers: Record<string, Peer>;
  messages: ChatMessage[];
  typing: Record<string, boolean>; // user_uid -> is_typing

  documentsIndex: Record<string, DocumentSummary>;
  documents: Record<string, FullDocument>;
  activeDocId: string | null;
  docViewMode: Record<string, "original" | "reading">;

  setStatus: (s: Status) => void;
  setRoom: (code: string, myUid: string) => void;
  upsertPeer: (p: Peer) => void;
  addMessage: (m: ChatMessage) => void;
  replaceHistory: (msgs: ChatMessage[]) => void;
  applyTranslation: (messageId: string, targetLang: string, tr: Translation) => void;
  setTyping: (uid: string, isTyping: boolean) => void;

  upsertDocumentSummary: (d: DocumentSummary) => void;
  removeDocumentById: (id: string) => void;
  setFullDocument: (d: FullDocument) => void;
  setActiveDoc: (id: string | null) => void;
  setDocViewMode: (id: string, mode: "original" | "reading") => void;
  applyBlockTranslation: (docId: string, tr: BlockTranslation) => void;
  applyBlockUpdate: (
    docId: string,
    blockId: string,
    patch: { text: string; auth_lang?: string | null; edited_by_uid?: string | null; translations?: Record<string, BlockTranslation> },
  ) => void;

  clear: () => void;
  reset: () => void;
}

export const useRoom = create<RoomState>((set) => ({
  status: "idle",
  roomCode: "",
  myUid: "",
  peers: {},
  messages: [],
  typing: {},
  documentsIndex: {},
  documents: {},
  activeDocId: null,
  docViewMode: {},

  setStatus: (status) => set({ status }),
  setRoom: (roomCode, myUid) => set({ roomCode, myUid }),
  upsertPeer: (p) =>
    set((s) => ({ peers: { ...s.peers, [p.user_uid]: p } })),
  addMessage: (m) =>
    set((s) => {
      if (s.messages.some((x) => x.id === m.id)) return {};
      return { messages: [...s.messages, m] };
    }),
  replaceHistory: (msgs) => set({ messages: msgs }),
  applyTranslation: (messageId, targetLang, tr) =>
    set((s) => {
      console.debug(
        "[tc] applyTranslation msg=%s target=%s model=%s pending=%s text=%s err=%s",
        messageId.slice(0, 8), targetLang, tr.model_key, tr.pending, (tr.text || "").slice(0, 40), tr.error ?? "-",
      );
      const messages = s.messages.map((m) => {
        if (m.id !== messageId) return m;
        const rows = (m.translations[targetLang] ?? []).slice();
        const idx = rows.findIndex((r) => r.model_key === tr.model_key);
        if (idx >= 0) rows[idx] = tr;
        else rows.push(tr);
        return {
          ...m,
          translations: { ...m.translations, [targetLang]: rows },
        };
      });
      return { messages };
    }),
  setTyping: (uid, isTyping) =>
    set((s) => ({ typing: { ...s.typing, [uid]: isTyping } })),

  upsertDocumentSummary: (d) =>
    set((s) => ({ documentsIndex: { ...s.documentsIndex, [d.id]: d } })),
  removeDocumentById: (id) =>
    set((s) => {
      const { [id]: _, ...rest } = s.documentsIndex;
      const { [id]: __, ...docs } = s.documents;
      return {
        documentsIndex: rest,
        documents: docs,
        activeDocId: s.activeDocId === id ? null : s.activeDocId,
      };
    }),
  setFullDocument: (d) =>
    set((s) => ({
      documents: { ...s.documents, [d.id]: d },
      documentsIndex: { ...s.documentsIndex, [d.id]: d },
    })),
  setActiveDoc: (id) => set({ activeDocId: id }),
  setDocViewMode: (id, mode) =>
    set((s) => ({ docViewMode: { ...s.docViewMode, [id]: mode } })),
  applyBlockTranslation: (docId, tr) =>
    set((s) => {
      const doc = s.documents[docId];
      if (!doc) return {};
      const blocks = doc.blocks.map((b) => {
        if (b.id !== tr.block_id) return b;
        return {
          ...b,
          translations: { ...b.translations, [tr.target_lang]: tr },
        };
      });
      return { documents: { ...s.documents, [docId]: { ...doc, blocks } } };
    }),

  applyBlockUpdate: (docId, blockId, patch) =>
    set((s) => {
      const doc = s.documents[docId];
      if (!doc) return {};
      const blocks = doc.blocks.map((b) => {
        if (b.id !== blockId) return b;
        return {
          ...b,
          text: patch.text,
          auth_lang: patch.auth_lang ?? b.auth_lang,
          edited_by_uid: patch.edited_by_uid ?? null,
          translations: patch.translations ?? {},
        };
      });
      return { documents: { ...s.documents, [docId]: { ...doc, blocks } } };
    }),

  clear: () => set({ messages: [] }),
  reset: () =>
    set({
      status: "idle",
      roomCode: "",
      myUid: "",
      peers: {},
      messages: [],
      typing: {},
      documentsIndex: {},
      documents: {},
      activeDocId: null,
      docViewMode: {},
    }),
}));
