import { useEffect, useMemo, useRef, useState } from "react";
import type { ModelSpec } from "../lib/protocol";
import { RoomWs } from "../lib/ws";
import { clearRoomToken, getOrCreateUid, newClientMsgId } from "../lib/identity";
import {
  deleteRoom, exportUrl, fetchDocument, fetchRoomInfo, listDocuments, persistRoom, uploadDocument,
} from "../lib/api";
import { useRoom } from "../state/store";
import MessageBubble from "../components/chat/MessageBubble";
import Composer from "../components/chat/Composer";
import ModelsBar from "../components/chat/ModelsBar";
import PersistModal from "../components/chat/PersistModal";
import DocPane from "../components/doc/DocPane";

interface Props {
  roomCode: string;
  name: string;
  readingLang: string;
  selectedKeys: string[];
  models: ModelSpec[];
  roomToken: string | null;
  onRoomTokenChange: (token: string | null) => void;
  onLeave: () => void;
  onModelsChange: (keys: string[]) => void;
}

export default function Chat(props: Props) {
  const {
    roomCode, name, readingLang, selectedKeys, models,
    roomToken, onRoomTokenChange, onLeave, onModelsChange,
  } = props;
  const store = useRoom();
  const wsRef = useRef<RoomWs | null>(null);
  const scrollerRef = useRef<HTMLDivElement>(null);
  const [persistent, setPersistent] = useState(false);
  const [persistModal, setPersistModal] = useState<null | "first-time" | "rotate">(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [docPaneOpen, setDocPaneOpen] = useState(true);

  const uid = useMemo(() => getOrCreateUid(), []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const info = await fetchRoomInfo(roomCode);
        if (alive) setPersistent(info.persistent);
      } catch {
        /* ignore */
      }
    })();
    return () => {
      alive = false;
    };
  }, [roomCode]);

  useEffect(() => {
    store.reset();
    store.setRoom(roomCode, uid);

    const ws = new RoomWs({
      roomCode,
      hello: {
        user_uid: uid,
        name,
        reading_lang: readingLang,
        model_keys: selectedKeys,
        room_token: roomToken ?? null,
      },
      handlers: {
        onStatus: (s) => store.setStatus(s),
        onMessage: (m) => {
          switch (m.type) {
            case "hello_ack":
              break;
            case "peer":
              store.upsertPeer(m.data);
              break;
            case "history":
              store.replaceHistory(m.data.messages);
              break;
            case "message":
              store.addMessage(m.data);
              break;
            case "translation":
              store.applyTranslation(m.data.message_id, m.data.target_lang, m.data.translation);
              break;
            case "typing":
              store.setTyping(m.data.user_uid, m.data.is_typing);
              break;
            case "cleared":
              store.clear();
              break;
            case "document":
              if (m.data.deleted) {
                store.removeDocumentById(m.data.id);
              } else {
                store.upsertDocumentSummary(m.data);
                if (!store.activeDocId) store.setActiveDoc(m.data.id);
              }
              break;
            case "block_translation":
              store.applyBlockTranslation(m.data.document_id, m.data);
              break;
            case "block_updated":
              store.applyBlockUpdate(m.data.document_id, m.data.id, {
                text: m.data.text,
                auth_lang: m.data.auth_lang ?? null,
                edited_by_uid: m.data.edited_by_uid ?? null,
                translations: m.data.translations,
              });
              break;
            case "error":
              if (m.data.code === "ROOM_GONE") {
                clearRoomToken(roomCode);
                onRoomTokenChange(null);
                onLeave();
              }
              if (m.data.code === "UNLOCK_REQUIRED") {
                clearRoomToken(roomCode);
                onRoomTokenChange(null);
                onLeave();
              }
              break;
          }
        },
      },
    });
    wsRef.current = ws;
    ws.connect();
    return () => {
      ws.close();
      wsRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomCode]);

  // Push model changes to the server when they change after the initial join.
  useEffect(() => {
    if (!wsRef.current) return;
    wsRef.current.send({ type: "setModels", data: { model_keys: selectedKeys } });
  }, [selectedKeys]);

  // Fetch existing documents when joining so both browsers are in sync.
  useEffect(() => {
    let alive = true;
    listDocuments(roomCode)
      .then(async (docs) => {
        if (!alive) return;
        for (const d of docs) store.upsertDocumentSummary(d);
        if (docs.length > 0 && !store.activeDocId) {
          const latest = docs[0];
          store.setActiveDoc(latest.id);
          try {
            const full = await fetchDocument(roomCode, latest.id);
            if (alive) store.setFullDocument(full);
          } catch {
            /* ignore */
          }
        }
      })
      .catch(() => {
        /* ignore */
      });
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomCode]);

  useEffect(() => {
    const el = scrollerRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [store.messages, store.typing]);

  const sendMessage = (text: string) => {
    wsRef.current?.send({
      type: "message",
      data: { text, client_msg_id: newClientMsgId() },
    });
  };

  const setTyping = (isTyping: boolean) => {
    wsRef.current?.send({ type: "typing", data: { is_typing: isTyping } });
  };

  const onRetry = (messageId: string, modelKey: string) => {
    wsRef.current?.send({ type: "retry", data: { message_id: messageId, model_key: modelKey } });
  };

  const onClear = () => {
    if (!confirm("Clear chat for everyone in this room?")) return;
    wsRef.current?.send({ type: "clear", data: {} });
  };

  const onDelete = async () => {
    if (!roomToken) return;
    if (!confirm(`Permanently delete room "${roomCode}" and all its history for everyone?`)) return;
    try {
      await deleteRoom(roomCode, roomToken);
    } catch (e) {
      alert(e instanceof Error ? e.message : String(e));
      return;
    }
    clearRoomToken(roomCode);
    onRoomTokenChange(null);
    onLeave();
  };

  const onPersistSubmit = async ({ passphrase, currentPassphrase }: { passphrase: string; currentPassphrase?: string }) => {
    const { token } = await persistRoom(roomCode, passphrase, currentPassphrase);
    onRoomTokenChange(token);
    setPersistent(true);
    setPersistModal(null);
  };

  const handleFiles = async (files: FileList | File[]) => {
    setUploadError(null);
    const list = Array.from(files);
    for (const f of list) {
      try {
        const doc = await uploadDocument(
          roomCode,
          f,
          { uploadedByUid: uid, uploadedByName: name, readingLang },
          roomToken,
        );
        store.setFullDocument(doc);
        store.setActiveDoc(doc.id);
        setDocPaneOpen(true);
      } catch (e) {
        setUploadError(e instanceof Error ? e.message : String(e));
      }
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer?.files?.length) {
      void handleFiles(e.dataTransfer.files);
    }
  };

  const hasDocs = Object.keys(store.documentsIndex).length > 0;

  const otherPeers = Object.values(store.peers).filter((p) => p.user_uid !== uid && p.online);
  const peerLangs = Array.from(
    new Set(
      Object.values(store.peers)
        .filter((p) => p.user_uid !== uid)
        .map((p) => p.reading_lang),
    ),
  );
  const anyoneTyping = Object.entries(store.typing).some(([u, t]) => t && u !== uid);

  return (
    <div
      className="h-full flex flex-col"
      onDragOver={(e) => {
        e.preventDefault();
        if (!dragOver) setDragOver(true);
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setDragOver(false);
      }}
      onDrop={onDrop}
    >
      <header className="border-b border-slate-800 bg-slate-900/60">
        <div className="max-w-6xl mx-auto flex items-center gap-3 px-4 py-3">
          <button onClick={onLeave} className="text-slate-400 hover:text-white text-sm">
            ← leave
          </button>
          <div className="flex-1 min-w-0">
            <div className="flex items-baseline gap-2 text-sm">
              <span className="font-semibold truncate">{roomCode}</span>
              <StatusBadge status={store.status} />
            </div>
            <div className="text-[11px] text-slate-400 truncate">
              You: <span className="text-slate-200">{name}</span> · reads {readingLang}
              {otherPeers.length > 0 && (
                <>
                  {" · peer: "}
                  <span className="text-slate-200">{otherPeers.map((p) => p.name).join(", ")}</span>
                  {" reads "}
                  <span className="text-slate-200">{otherPeers[0]?.reading_lang}</span>
                </>
              )}
            </div>
          </div>
          <FilePicker onFiles={(fl) => void handleFiles(fl)} />
          {hasDocs && (
            <button
              onClick={() => setDocPaneOpen((v) => !v)}
              className="rounded-full bg-slate-800 hover:bg-slate-700 text-xs px-3 py-1.5 border border-slate-700"
            >
              {docPaneOpen ? "hide doc" : "show doc"}
            </button>
          )}
          <ModelsBar models={models} selected={selectedKeys} onChange={onModelsChange} />
          <PersistMenu
            roomCode={roomCode}
            persistent={persistent}
            hasToken={Boolean(roomToken)}
            onSave={() => setPersistModal(persistent ? "rotate" : "first-time")}
            onClear={onClear}
            onDelete={onDelete}
            token={roomToken}
          />
        </div>
      </header>
      {persistModal && (
        <PersistModal
          mode={persistModal}
          onClose={() => setPersistModal(null)}
          onSubmit={onPersistSubmit}
        />
      )}

      {uploadError && (
        <div className="bg-rose-900/30 border-b border-rose-800 text-rose-200 text-xs px-4 py-2">
          Upload failed: {uploadError}{" "}
          <button onClick={() => setUploadError(null)} className="underline ml-2">dismiss</button>
        </div>
      )}
      {dragOver && (
        <div className="fixed inset-0 z-40 pointer-events-none flex items-center justify-center bg-indigo-500/10 border-4 border-dashed border-indigo-400/70">
          <div className="text-indigo-200 font-semibold">Drop to import as a shared document</div>
        </div>
      )}
      <div className="flex-1 flex overflow-hidden">
      <div ref={scrollerRef} className="flex-1 overflow-y-auto">
        <div className="max-w-5xl mx-auto p-4 space-y-4">
          {store.messages.length === 0 && (
            <div className="text-center text-slate-500 text-sm py-10">
              {otherPeers.length === 0
                ? "Share this page's URL with someone to start chatting."
                : "Say hi — type in any language."}
            </div>
          )}
          {store.messages.map((m) => (
            <MessageBubble
              key={m.id}
              message={m}
              myUid={uid}
              myReadingLang={readingLang}
              peerLangs={peerLangs}
              onRetry={onRetry}
            />
          ))}
          {anyoneTyping && (
            <div className="text-xs text-slate-400 pl-2">
              …typing<span className="dot one">.</span><span className="dot two">.</span><span className="dot">.</span>
            </div>
          )}
        </div>
      </div>
      {hasDocs && docPaneOpen && (
        <DocPane
          roomCode={roomCode}
          readingLang={readingLang}
          models={models}
          selectedKeys={selectedKeys}
          roomToken={roomToken}
          onClose={() => setDocPaneOpen(false)}
        />
      )}
      </div>
      <Composer
        disabled={store.status !== "open"}
        onSend={sendMessage}
        onTyping={setTyping}
      />
    </div>
  );
}

function FilePicker({ onFiles }: { onFiles: (files: FileList) => void }) {
  const id = "tc-file-picker";
  return (
    <>
      <label
        htmlFor={id}
        className="rounded-full bg-slate-800 hover:bg-slate-700 text-xs px-3 py-1.5 border border-slate-700 cursor-pointer"
        title="Add a document (PDF, DOCX, HTML, Markdown, TXT)"
      >
        + doc
      </label>
      <input
        id={id}
        type="file"
        className="hidden"
        accept=".pdf,.docx,.html,.htm,.md,.markdown,.txt,.png,.jpg,.jpeg,.webp,image/png,image/jpeg,image/webp,application/pdf,text/markdown,text/plain,text/html,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        onChange={(e) => {
          if (e.target.files?.length) {
            onFiles(e.target.files);
            e.target.value = "";
          }
        }}
      />
    </>
  );
}

function StatusBadge({ status }: { status: string }) {
  const color =
    status === "open"
      ? "bg-emerald-500/15 text-emerald-300"
      : status === "connecting"
        ? "bg-amber-500/15 text-amber-300"
        : "bg-slate-700/40 text-slate-400";
  return <span className={`rounded-full text-[10px] uppercase tracking-wider px-2 py-0.5 ${color}`}>{status}</span>;
}

function PersistMenu(props: {
  roomCode: string;
  persistent: boolean;
  hasToken: boolean;
  onSave: () => void;
  onClear: () => void;
  onDelete: () => void;
  token: string | null;
}) {
  const { roomCode, persistent, hasToken, onSave, onClear, onDelete, token } = props;
  const [open, setOpen] = useState(false);
  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="rounded-full bg-slate-800 hover:bg-slate-700 text-xs px-3 py-1.5 border border-slate-700"
      >
        {persistent ? "saved ▾" : "save ▾"}
      </button>
      {open && (
        <div className="absolute right-0 top-full mt-2 w-56 rounded-xl bg-slate-900 border border-slate-800 shadow-xl z-10 p-1 text-sm">
          <button
            onClick={() => { setOpen(false); onSave(); }}
            className="w-full text-left px-3 py-2 rounded-lg hover:bg-slate-800"
          >
            {persistent ? "Change passphrase" : "Keep this conversation…"}
          </button>
          {persistent && hasToken && token && (
            <>
              <a
                href={exportUrl(roomCode, token, "md")}
                className="block px-3 py-2 rounded-lg hover:bg-slate-800"
                onClick={() => setOpen(false)}
                download
              >
                Export as Markdown
              </a>
              <a
                href={exportUrl(roomCode, token, "json")}
                className="block px-3 py-2 rounded-lg hover:bg-slate-800"
                onClick={() => setOpen(false)}
                download
              >
                Export as JSON
              </a>
            </>
          )}
          <div className="border-t border-slate-800 my-1" />
          <button
            onClick={() => { setOpen(false); onClear(); }}
            className="w-full text-left px-3 py-2 rounded-lg hover:bg-slate-800 text-slate-300"
          >
            Clear chat
          </button>
          {persistent && hasToken && (
            <button
              onClick={() => { setOpen(false); onDelete(); }}
              className="w-full text-left px-3 py-2 rounded-lg hover:bg-rose-500/10 text-rose-300"
            >
              Delete room…
            </button>
          )}
        </div>
      )}
    </div>
  );
}
