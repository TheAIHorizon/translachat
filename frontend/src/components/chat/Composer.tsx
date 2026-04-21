import { useEffect, useRef, useState } from "react";

interface Props {
  disabled?: boolean;
  onSend: (text: string) => void;
  onTyping: (isTyping: boolean) => void;
}

export default function Composer({ disabled, onSend, onTyping }: Props) {
  const [text, setText] = useState("");
  const typingRef = useRef(false);
  const stopTypingTimer = useRef<number | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    return () => {
      if (stopTypingTimer.current !== null) window.clearTimeout(stopTypingTimer.current);
      if (typingRef.current) onTyping(false);
    };
  }, [onTyping]);

  const emitTypingStart = () => {
    if (!typingRef.current) {
      typingRef.current = true;
      onTyping(true);
    }
    if (stopTypingTimer.current !== null) window.clearTimeout(stopTypingTimer.current);
    stopTypingTimer.current = window.setTimeout(() => {
      typingRef.current = false;
      onTyping(false);
    }, 2000);
  };

  const submit = () => {
    const t = text.trim();
    if (!t) return;
    onSend(t);
    setText("");
    if (typingRef.current) {
      typingRef.current = false;
      onTyping(false);
    }
    if (stopTypingTimer.current !== null) window.clearTimeout(stopTypingTimer.current);
  };

  return (
    <div className="border-t border-slate-800 bg-slate-900/60 p-3">
      <div className="flex gap-2 items-end">
        <textarea
          ref={textareaRef}
          rows={1}
          value={text}
          disabled={disabled}
          placeholder="Type in any language…"
          className="flex-1 resize-none rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 max-h-40"
          onChange={(e) => {
            setText(e.target.value);
            emitTypingStart();
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button
          onClick={submit}
          disabled={disabled || text.trim().length === 0}
          className="h-10 px-4 rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-40 disabled:cursor-not-allowed text-sm font-medium"
        >
          Send
        </button>
      </div>
    </div>
  );
}
