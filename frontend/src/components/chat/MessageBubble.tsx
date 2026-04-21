import { useEffect, useState } from "react";
import clsx from "clsx";
import type { ChatMessage, Translation } from "../../lib/protocol";

interface Props {
  message: ChatMessage;
  myUid: string;
  myReadingLang: string;
  peerLangs: string[]; // reading langs of other peers (for sender-side preview)
  onRetry: (messageId: string, modelKey: string) => void;
}

export default function MessageBubble({ message, myUid, myReadingLang, peerLangs, onRetry }: Props) {
  const mine = message.user_uid === myUid;
  // Receiver: show translations in my reading language (what I need to understand).
  // Sender:   show translations in every peer's reading language (what peer sees).
  //           Falls back to any non-source language present on the message, so the
  //           sender still sees something even before `peer` events arrive.
  const langsToShow = mine
    ? (peerLangs.length > 0
        ? peerLangs
        : Object.keys(message.translations).filter((l) => l.toLowerCase() !== message.source_lang.toLowerCase()))
    : [myReadingLang];
  const groups = langsToShow
    .map((lang) => ({ lang, rows: message.translations[lang] ?? [] }))
    .filter((g) => g.rows.length > 0);
  console.debug(
    "[tc] MessageBubble msg=%s mine=%s source=%s myLang=%s peerLangs=%o keys=%o langsToShow=%o groups=%o",
    message.id.slice(0, 8), mine, message.source_lang, myReadingLang, peerLangs,
    Object.keys(message.translations), langsToShow, groups.map(g => `${g.lang}(${g.rows.length})`),
  );
  return (
    <div className={clsx("flex w-full", mine ? "justify-end" : "justify-start")}>
      <div className={clsx("max-w-[80%] space-y-1.5", mine ? "items-end" : "items-start")}>
        <div className={clsx("flex items-baseline gap-2 text-[11px] text-slate-400", mine && "justify-end")}>
          <span className="font-medium text-slate-300">{mine ? "You" : message.author_name}</span>
          <span>{formatTime(message.ts)}</span>
          <span className="uppercase">{message.source_lang}</span>
        </div>
        <div
          className={clsx(
            "rounded-2xl px-4 py-2.5 text-sm whitespace-pre-wrap break-words",
            mine ? "bg-indigo-500 text-white rounded-br-sm" : "bg-slate-800 text-slate-100 rounded-bl-sm",
          )}
        >
          {message.text}
        </div>

        {groups.length > 0 && (
          <div className="space-y-2 pl-0.5">
            {groups.map(({ lang, rows }) => (
              <div key={lang} className="space-y-1">
                {mine && (
                  <div className="text-[10px] uppercase tracking-wider text-slate-500">
                    {lang} · peer sees
                  </div>
                )}
                {rows.map((tr) => (
                  <TranslationRow
                    key={`${lang}:${tr.model_key}`}
                    tr={tr}
                    mine={mine}
                    onRetry={() => onRetry(message.id, tr.model_key)}
                  />
                ))}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function TranslationRow({ tr, mine, onRetry }: { tr: Translation; mine: boolean; onRetry: () => void }) {
  const hasError = Boolean(tr.error);
  const isEmpty = !tr.pending && !hasError && !tr.text.trim();
  const showRetry = hasError || isEmpty;
  return (
    <div
      className={clsx(
        "rounded-xl border px-3 py-1.5 text-xs",
        mine ? "border-indigo-800/60 bg-indigo-950/40" : "border-slate-800 bg-slate-900/60",
      )}
    >
      <div className="flex items-center justify-between gap-2 text-[10px] uppercase tracking-wider text-slate-400">
        <span className="truncate">{tr.model_label}</span>
        <span className="flex items-center gap-1.5">
          {tr.pending ? (
            <PendingCounter />
          ) : hasError ? (
            <span className="text-rose-400">error</span>
          ) : typeof tr.latency_ms === "number" ? (
            <span className="text-slate-500">{(tr.latency_ms / 1000).toFixed(1)}s</span>
          ) : null}
          {showRetry && (
            <button
              onClick={onRetry}
              className="text-slate-300 hover:text-white underline underline-offset-2"
            >
              retry
            </button>
          )}
        </span>
      </div>
      <div className="pt-1 text-[13px] text-slate-100 whitespace-pre-wrap break-words">
        {tr.pending ? (
          <span className="text-slate-400">
            Translating<span className="dot one">.</span>
            <span className="dot two">.</span>
            <span className="dot">.</span>
          </span>
        ) : hasError ? (
          <span className="text-rose-300">{tr.error}</span>
        ) : isEmpty ? (
          <span className="text-slate-500 italic">(empty)</span>
        ) : (
          tr.text
        )}
      </div>
    </div>
  );
}

function PendingCounter() {
  const [s, setS] = useState(0);
  useEffect(() => {
    const start = Date.now();
    const id = window.setInterval(() => setS((Date.now() - start) / 1000), 250);
    return () => window.clearInterval(id);
  }, []);
  return <span className="text-slate-500">{s.toFixed(1)}s</span>;
}

function formatTime(tsSec: number): string {
  const d = new Date(tsSec * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
