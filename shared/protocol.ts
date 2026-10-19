// Wire protocol shared between backend (mirrored in app/schemas/ws.py)
// and frontend. Keep both in sync.

export interface ModelSpec {
  key: string;
  label: string;
  provider: "engine" | "ollama" | "openai";
  model: string;
}

export interface Peer {
  user_uid: string;
  name: string;
  reading_lang: string;
  online: boolean;
}

export interface Translation {
  model_key: string;
  model_label: string;
  text: string;
  target_lang: string;
  error?: string | null;
  latency_ms?: number | null;
  pending?: boolean;
}

export interface Message {
  id: string;
  room_id: string;
  user_uid: string;
  author_name: string;
  text: string;
  source_lang: string;
  ts: number;
  translations: Record<string, Translation[]>; // target_lang -> Translation[]
}

export type ClientToServer =
  | { type: "hello"; data: { user_uid: string; name: string; reading_lang: string; model_keys: string[]; room_token?: string | null } }
  | { type: "message"; data: { text: string; client_msg_id: string } }
  | { type: "typing"; data: { is_typing: boolean } }
  | { type: "retry"; data: { message_id: string; model_key: string } }
  | { type: "clear"; data: Record<string, never> }
  | { type: "setModels"; data: { model_keys: string[] } }
  | { type: "ping"; data: Record<string, never> };

export type ServerToClient =
  | { type: "hello_ack"; data: { user_uid: string; room_code: string } }
  | { type: "peer"; data: Peer }
  | { type: "message"; data: Message }
  | { type: "translation"; data: { message_id: string; target_lang: string; translation: Translation } }
  | { type: "typing"; data: { user_uid: string; is_typing: boolean } }
  | { type: "history"; data: { messages: Message[] } }
  | { type: "cleared"; data: { by_uid: string } }
  | { type: "error"; data: { message: string; code?: string } }
  | { type: "pong"; data: { ts: number } }
  // v2+ document frames — mirrored from ws.py's Envelope Literal; the server
  // emits them via broadcast_document / broadcast_block_translation /
  // broadcast_block_updated (ws/rooms.py), called from api/documents.py.
  | { type: "document"; data: DocumentSummary }
  | { type: "block_translation"; data: { document_id: string } & BlockTranslation }
  | {
      type: "block_updated";
      data: {
        document_id: string;
        id: string;
        text: string;
        auth_lang?: string | null;
        edited_by_uid?: string | null;
        translations?: Record<string, BlockTranslation>;
      };
    };

// ─── v2+ document frames ────────────────────────────────────────────
// DocumentSummary follows services/documents.py:get_document (and the
// { id, deleted } delete variant). DocBlock/BlockTranslation follow
// get_document's block list and the block-translation cache row.

export interface DocBlock {
  id: string;
  order: number;
  kind: string;
  level?: number | null;
  text: string;
  original_text?: string | null;
  auth_lang?: string | null;
  detected_lang?: string | null;
  edited_by_uid?: string | null;
  edited_at?: string | null;
  translations: Record<string, BlockTranslation>; // target_lang -> BlockTranslation
}

export interface BlockTranslation {
  block_id: string;
  target_lang: string;
  model_key: string;
  model_label: string;
  text: string;
  error?: string | null;
  latency_ms?: number | null;
}

export interface DocumentSummary {
  id: string;
  room_id: string;
  filename: string;
  mime?: string | null;
  original_lang?: string | null;
  bytes_in?: number | null;
  backend?: string | null;
  uploaded_by_name?: string | null;
  uploaded_by_uid?: string | null;
  created_at?: string | null;
  deleted?: boolean;
  blocks?: DocBlock[];
}
