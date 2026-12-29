import { useEffect, useMemo, useRef, useState } from "react";
import clsx from "clsx";
import * as Y from "yjs";
import type { Awareness } from "y-protocols/awareness";
import type { DocBlock, ModelSpec } from "../../lib/protocol";
import { deleteDocument, fetchDocument, revertBlock, translateBlock, updateBlock } from "../../lib/api";
import { useRoom } from "../../state/store";
import { getName, getOrCreateUid } from "../../lib/identity";
import { colorFromUid, openDocProvider, type DocProvider } from "../../lib/yjs";
import MonacoBlockEditor from "./MonacoBlockEditor";

interface Props {
  roomCode: string;
  readingLang: string;
  models: ModelSpec[];
  selectedKeys: string[];
  roomToken: string | null;
  onClose: () => void;
}

export default function DocPane({ roomCode, readingLang, models, selectedKeys, roomToken, onClose }: Props) {
  const store = useRoom();
  const docId = store.activeDocId;
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const mode = docId ? store.docViewMode[docId] ?? "original" : "original";

  useEffect(() => {
    if (!docId) return;
    if (store.documents[docId]?.blocks?.length) return;
    let alive = true;
    setLoading(true);
    setErr(null);
    fetchDocument(roomCode, docId)
      .then((d) => {
        if (alive) store.setFullDocument(d);
      })
      .catch((e) => alive && setErr(e.message ?? String(e)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docId, roomCode]);

  const doc = docId ? store.documents[docId] : null;

  const translatorKey = useMemo(() => {
    // Prefer a translation-capable model that's selected. If none, fall back to
    // the first selected model. If nothing selected, use the first model in the
    // catalog.
    const pref = selectedKeys.find((k) => k.includes("translategemma") || k.includes("aya") || k.includes("ministral") || k.includes("qwen"))
      ?? selectedKeys[0]
      ?? models[0]?.key;
    return pref ?? "";
  }, [models, selectedKeys]);

  const onTranslateBlock = async (blockId: string) => {
    if (!docId || !translatorKey) return;
    try {
      await translateBlock(roomCode, docId, blockId, readingLang, translatorKey);
      // The WS `block_translation` broadcast will update state; no-op here.
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  const myUid = useMemo(() => getOrCreateUid(), []);
  const myName = useMemo(() => getName() || "Anon", []);
  const myColor = useMemo(() => colorFromUid(myUid), [myUid]);

  // Yjs provider lifecycle — one Y.Doc per (room, docId). Seeded with the
  // current server-side block texts the first time we connect.
  const providerRef = useRef<DocProvider | null>(null);
  const [providerReady, setProviderReady] = useState(false);
  useEffect(() => {
    if (!docId || !doc) {
      setProviderReady(false);
      return;
    }
    const seeds = doc.blocks.map((b) => ({
      id: b.id,
      text: b.text,
      auth_lang: b.auth_lang ?? null,
    }));
    const prov = openDocProvider(roomCode, docId, seeds, {
      user: { uid: myUid, name: myName, color: myColor },
    });
    providerRef.current = prov;
    setProviderReady(true);
    return () => {
      prov.destroy();
      if (providerRef.current === prov) providerRef.current = null;
      setProviderReady(false);
    };
    // Doc may be refetched; only re-open when the doc id changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [docId]);

  const onSaveBlock = async (blockId: string, nextText: string) => {
    if (!docId) return;
    try {
      await updateBlock(roomCode, docId, blockId, nextText, readingLang, myUid, roomToken);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  /** Called by Monaco after edits have been idle for ~1.5s — mirror to Postgres. */
  const onSaveYText = async (blockId: string, yText: Y.Text) => {
    const next = yText.toString();
    // Skip if nothing changed vs. last known server value.
    const current = doc?.blocks.find((b) => b.id === blockId)?.text ?? "";
    if (next === current) return;
    await onSaveBlock(blockId, next);
  };

  const onRevertBlock = async (blockId: string) => {
    if (!docId) return;
    if (!confirm("Revert this block to the original imported text?")) return;
    try {
      await revertBlock(roomCode, docId, blockId, roomToken);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  const onDeleteDoc = async () => {
    if (!docId) return;
    if (!confirm(`Delete "${doc?.filename ?? docId}" for everyone?`)) return;
    try {
      await deleteDocument(roomCode, docId, roomToken);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <aside className="w-[min(46vw,640px)] border-l border-slate-800 bg-slate-950/60 flex flex-col">
      <header className="px-4 py-3 border-b border-slate-800 flex items-center gap-3">
        <DocPicker />
        <div className="flex-1 min-w-0">
          <div className="text-sm font-semibold truncate">
            {doc?.filename ?? "No document selected"}
          </div>
          <div className="text-[11px] text-slate-400 truncate">
            {doc ? `${doc.blocks?.length ?? 0} blocks · original ${doc.original_lang ?? "?"} · ${doc.backend}` : "Drop a file on the chat to add one"}
          </div>
        </div>
        {doc && (
          <>
            <ViewModeToggle
              value={mode}
              readingLang={readingLang}
              onChange={(m) => store.setDocViewMode(docId!, m)}
            />
            <button
              onClick={onDeleteDoc}
              className="text-[11px] text-slate-400 hover:text-rose-300"
            >
              delete
            </button>
          </>
        )}
        <button onClick={onClose} className="text-slate-400 hover:text-white text-sm">
          ✕
        </button>
      </header>

      <div className="flex-1 overflow-y-auto">
        {loading && <div className="p-6 text-xs text-slate-500">Loading document…</div>}
        {err && <div className="p-6 text-xs text-rose-300">{err}</div>}
        {!loading && !err && doc && (
          <div className="p-5 space-y-3 max-w-prose">
            {doc.blocks?.map((b) => (
              <BlockView
                key={b.id}
                block={b}
                mode={mode}
                readingLang={readingLang}
                translatorKey={translatorKey}
                yText={providerReady ? providerRef.current?.blockTexts.get(b.id) ?? null : null}
                awareness={providerReady ? providerRef.current?.provider.awareness ?? null : null}
                onTranslate={() => onTranslateBlock(b.id)}
                onRevert={() => onRevertBlock(b.id)}
                onYTextSaveDebounced={(y) => void onSaveYText(b.id, y)}
              />
            ))}
          </div>
        )}
      </div>
    </aside>
  );
}

function DocPicker() {
  const store = useRoom();
  const docs = Object.values(store.documentsIndex).sort((a, b) =>
    (b.created_at ?? "").localeCompare(a.created_at ?? ""),
  );
  if (docs.length === 0) return null;
  return (
    <select
      value={store.activeDocId ?? ""}
      onChange={(e) => store.setActiveDoc(e.target.value || null)}
      className="bg-slate-800 border border-slate-700 rounded px-2 py-1 text-xs max-w-[160px]"
      title="switch document"
    >
      {docs.map((d) => (
        <option key={d.id} value={d.id}>
          {d.filename}
        </option>
      ))}
    </select>
  );
}

function ViewModeToggle({
  value,
  readingLang,
  onChange,
}: {
  value: "original" | "reading";
  readingLang: string;
  onChange: (m: "original" | "reading") => void;
}) {
  return (
    <div className="flex rounded-md bg-slate-800 border border-slate-700 text-[11px] overflow-hidden">
      <button
        className={clsx("px-2 py-1", value === "original" ? "bg-slate-700 text-white" : "text-slate-300 hover:bg-slate-700/40")}
        onClick={() => onChange("original")}
      >
        original
      </button>
      <button
        className={clsx("px-2 py-1", value === "reading" ? "bg-slate-700 text-white" : "text-slate-300 hover:bg-slate-700/40")}
        onClick={() => onChange("reading")}
      >
        {readingLang}
      </button>
    </div>
  );
}

function BlockView({
  block,
  mode,
  readingLang,
  translatorKey,
  yText,
  awareness,
  onTranslate,
  onRevert,
  onYTextSaveDebounced,
}: {
  block: DocBlock;
  mode: "original" | "reading";
  readingLang: string;
  translatorKey: string;
  yText: Y.Text | null;
  awareness: Awareness | null;
  onTranslate: () => void;
  onRevert: () => Promise<void> | void;
  onYTextSaveDebounced: (yText: Y.Text) => void;
}) {
  const [editing, setEditing] = useState(false);

  const translation = block.translations?.[readingLang];
  const show =
    mode === "reading" && translation && translation.text
      ? { text: translation.text, lang: readingLang, meta: translation.model_label }
      : { text: block.text, lang: block.detected_lang ?? "original", meta: "" };

  const canEdit = block.kind !== "code_block" && block.kind !== "thematic_break";
  const isEdited = Boolean(block.edited_by_uid);
  const needsTranslateButton =
    mode === "reading" &&
    canEdit &&
    !translation?.text;

  // When Monaco+Yjs are wired, editing is live. Provider not ready yet? Fall
  // through to the read-only view below; the "edit" affordance won't show.
  if (editing && yText && awareness) {
    const estimatedLines = Math.max(2, (yText.toString().match(/\n/g)?.length ?? 0) + 2);
    const height = Math.min(24 * estimatedLines + 18, 420);
    return (
      <div className="group rounded-lg bg-slate-900/60 border border-indigo-700/60 p-1">
        <div className="flex items-center justify-between text-[10px] uppercase tracking-wider text-indigo-300 px-2 py-1">
          <span>
            editing · {block.kind}
            {block.level ? ` H${block.level}` : ""} · auth → {readingLang}
          </span>
          <button
            onClick={() => setEditing(false)}
            className="text-slate-400 hover:text-white"
          >
            done
          </button>
        </div>
        <MonacoBlockEditor
          yText={yText}
          awareness={awareness}
          height={height}
          onSaveDebounced={() => onYTextSaveDebounced(yText)}
        />
        <div className="px-2 pt-1 pb-0.5 text-[11px] text-slate-500">
          changes sync live to peers; saved to the server ~1.5 s after you stop typing
        </div>
      </div>
    );
  }

  const inner = renderBlockContent(block, show.text);

  return (
    <div
      className={clsx(
        "group rounded-lg px-1 -mx-1 py-0.5 transition",
        canEdit && "hover:bg-slate-900/40 cursor-text",
      )}
      onDoubleClick={() => {
        if (!canEdit || !yText || !awareness) return;
        setEditing(true);
      }}
    >
      {inner}
      {show.meta && (
        <div className="text-[10px] text-slate-500 mt-0.5">{show.meta}</div>
      )}
      <div className="flex items-center gap-2 mt-1 text-[10px] opacity-0 group-hover:opacity-100 transition-opacity">
        {canEdit && yText && awareness && (
          <button
            onClick={(e) => {
              e.stopPropagation();
              setEditing(true);
            }}
            className="px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 hover:bg-slate-700"
          >
            edit
          </button>
        )}
        {needsTranslateButton && (
          <button
            onClick={(e) => {
              e.stopPropagation();
              onTranslate();
            }}
            disabled={!translatorKey}
            className="px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 hover:bg-slate-700 disabled:opacity-40"
          >
            Translate to {readingLang}
          </button>
        )}
        {isEdited && (
          <>
            <span className="text-amber-400">edited</span>
            <button
              onClick={(e) => {
                e.stopPropagation();
                void onRevert();
              }}
              className="px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 hover:bg-rose-500/10 hover:text-rose-200"
            >
              revert
            </button>
          </>
        )}
      </div>
      {translation?.error && (
        <div className="text-[10px] text-rose-300 mt-0.5">error: {translation.error}</div>
      )}
    </div>
  );
}

function renderBlockContent(block: DocBlock, text: string) {
  const base = "whitespace-pre-wrap break-words";
  switch (block.kind) {
    case "heading": {
      const level = Math.min(Math.max(block.level ?? 1, 1), 6);
      const sizes = ["text-2xl", "text-xl", "text-lg", "text-base", "text-sm", "text-xs"];
      const size = sizes[level - 1];
      return <div className={`${size} ${base} font-semibold text-slate-100`}>{text}</div>;
    }
    case "list_item":
      return (
        <div className={`${base} text-sm text-slate-200 pl-4 relative before:content-['•'] before:absolute before:left-0 before:text-slate-500`}>
          {text}
        </div>
      );
    case "code_block":
      return (
        <pre className="text-xs bg-slate-900 border border-slate-800 rounded px-3 py-2 overflow-x-auto">
          <code>{text}</code>
        </pre>
      );
    case "blockquote":
      return (
        <div className={`${base} text-sm text-slate-300 border-l-2 border-slate-700 pl-3 italic`}>
          {text}
        </div>
      );
    case "thematic_break":
      return <hr className="border-slate-800" />;
    default:
      return <div className={`${base} text-sm text-slate-200 leading-relaxed`}>{text}</div>;
  }
}
