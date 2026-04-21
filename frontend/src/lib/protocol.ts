// Wire protocol — mirrored manually from backend/app/schemas/ws.py and
// shared/protocol.ts. Keep all three in sync when changing the protocol.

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

export interface ChatMessage {
  id: string;
  room_id: string;
  user_uid: string;
  author_name: string;
  text: string;
  source_lang: string;
  ts: number;
  translations: Record<string, Translation[]>;
}

export type ClientToServer =
  | { type: "hello"; data: { user_uid: string; name: string; reading_lang: string; model_keys: string[]; room_token?: string | null } }
  | { type: "message"; data: { text: string; client_msg_id: string } }
  | { type: "typing"; data: { is_typing: boolean } }
  | { type: "retry"; data: { message_id: string; model_key: string } }
  | { type: "clear"; data: Record<string, never> }
  | { type: "setModels"; data: { model_keys: string[] } }
  | { type: "ping"; data: Record<string, never> };

export interface DocBlock {
  id: string;
  order: number;
  kind: string; // heading / paragraph / list_item / code_block / blockquote / thematic_break
  level: number | null;
  text: string;
  original_text?: string;
  auth_lang?: string | null;
  detected_lang?: string | null;
  edited_by_uid?: string | null;
  edited_at?: string | null;
  translations: Record<string, BlockTranslation>; // target_lang -> translation
}

export interface BlockTranslation {
  block_id?: string;
  target_lang: string;
  model_key: string;
  model_label: string;
  text: string;
  error?: string | null;
  latency_ms?: number | null;
}

export interface DocumentSummary {
  id: string;
  filename: string;
  mime?: string | null;
  original_lang?: string | null;
  bytes_in?: number;
  backend?: string;
  uploaded_by_name?: string;
  uploaded_by_uid?: string;
  created_at?: string;
  deleted?: boolean;
}

export interface FullDocument extends DocumentSummary {
  room_id: string;
  blocks: DocBlock[];
}

export type ServerToClient =
  | { type: "hello_ack"; data: { user_uid: string; room_code: string } }
  | { type: "peer"; data: Peer }
  | { type: "message"; data: ChatMessage }
  | { type: "translation"; data: { message_id: string; target_lang: string; translation: Translation } }
  | { type: "typing"; data: { user_uid: string; is_typing: boolean } }
  | { type: "history"; data: { messages: ChatMessage[] } }
  | { type: "cleared"; data: { by_uid: string } }
  | { type: "error"; data: { message: string; code?: string } }
  | { type: "pong"; data: { ts: number } }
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
