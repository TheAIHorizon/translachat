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
  | { type: "hello"; data: { user_uid: string; name: string; reading_lang: string; model_keys: string[] } }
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
  | { type: "error"; data: { message: string } }
  | { type: "pong"; data: { ts: number } };
