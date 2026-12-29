import { useEffect, useRef } from "react";
import * as Y from "yjs";
import type { Awareness } from "y-protocols/awareness";
import { MonacoBinding } from "y-monaco";
import Editor, { type Monaco, type OnMount } from "@monaco-editor/react";

// Style for remote user cursors / selections. Styles are injected once and key
// off CSS variables set per-user via `--remote-color` on the decoration class.
import "./monaco-remote.css";

interface Props {
  yText: Y.Text;
  awareness: Awareness;
  height?: number | string;
  language?: "markdown" | "plaintext";
  onSaveDebounced: () => void;
  saveDelayMs?: number;
  dark?: boolean;
}

export default function MonacoBlockEditor({
  yText,
  awareness,
  height = 120,
  language = "markdown",
  onSaveDebounced,
  saveDelayMs = 1500,
  dark = true,
}: Props) {
  const bindingRef = useRef<MonacoBinding | null>(null);
  const saveTimerRef = useRef<number | null>(null);

  const onMount: OnMount = (editor, monaco: Monaco) => {
    // Tailwind-ish dark theme for monaco to blend with the slate UI.
    monaco.editor.defineTheme("translachat-dark", {
      base: "vs-dark",
      inherit: true,
      rules: [],
      colors: {
        "editor.background": "#0b1220",
        "editor.foreground": "#e2e8f0",
        "editorLineNumber.foreground": "#334155",
        "editorCursor.foreground": "#a5b4fc",
        "editor.selectionBackground": "#3730a380",
        "editor.lineHighlightBackground": "#0f172a",
      },
    });
    monaco.editor.setTheme(dark ? "translachat-dark" : "vs");

    const model = editor.getModel();
    if (!model) return;

    bindingRef.current = new MonacoBinding(
      yText,
      model,
      new Set([editor]),
      awareness,
    );

    // Debounced "idle" callback — used to mirror text to Postgres.
    const scheduleSave = () => {
      if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
      saveTimerRef.current = window.setTimeout(() => {
        saveTimerRef.current = null;
        onSaveDebounced();
      }, saveDelayMs);
    };
    const dispose = model.onDidChangeContent(scheduleSave);

    // Cleanup is done by the effect unmount path, not here; react to editor
    // dispose via monaco's own teardown.
    editor.onDidDispose(() => {
      dispose.dispose();
    });
  };

  useEffect(() => {
    return () => {
      if (saveTimerRef.current !== null) window.clearTimeout(saveTimerRef.current);
      // Flush pending save on unmount
      if (saveTimerRef.current !== null) onSaveDebounced();
      try {
        bindingRef.current?.destroy();
      } catch {
        /* noop */
      }
      bindingRef.current = null;
    };
    // onSaveDebounced changes when deps change; we intentionally don't re-bind.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <Editor
      height={height}
      defaultLanguage={language}
      theme={dark ? "translachat-dark" : "vs"}
      onMount={onMount}
      options={{
        minimap: { enabled: false },
        lineNumbers: "off",
        glyphMargin: false,
        folding: false,
        fontSize: 13,
        fontFamily:
          "ui-sans-serif, system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial",
        scrollBeyondLastLine: false,
        wordWrap: "on",
        padding: { top: 8, bottom: 8 },
        overviewRulerBorder: false,
        renderLineHighlight: "none",
        scrollbar: { vertical: "hidden", horizontal: "hidden" },
      }}
    />
  );
}
