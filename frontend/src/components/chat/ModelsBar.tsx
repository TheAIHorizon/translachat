import { useState } from "react";
import clsx from "clsx";
import type { ModelSpec } from "../../lib/protocol";

interface Props {
  models: ModelSpec[];
  selected: string[];
  onChange: (keys: string[]) => void;
}

export default function ModelsBar({ models, selected, onChange }: Props) {
  const [open, setOpen] = useState(false);
  const toggle = (key: string) => {
    const next = selected.includes(key) ? selected.filter((k) => k !== key) : [...selected, key];
    onChange(next);
  };
  const byKey = new Map(models.map((m) => [m.key, m]));
  const providers = Array.from(new Set(selected.map((k) => byKey.get(k)?.provider).filter(Boolean))) as string[];
  return (
    <div className="relative">
      <button
        onClick={() => setOpen((v) => !v)}
        className="rounded-full bg-slate-800 hover:bg-slate-700 text-xs px-3 py-1.5 border border-slate-700 flex items-center gap-1.5"
        title={selected.map((k) => byKey.get(k)?.label ?? k).join(", ") || "no models"}
      >
        <span>{selected.length} model{selected.length === 1 ? "" : "s"}</span>
        {providers.length > 0 && (
          <span className="flex gap-1">
            {providers.map((p) => (
              <span key={p} className="text-[9px] uppercase bg-slate-700/60 px-1 rounded">
                {p === "openai" ? "remote" : p === "ollama" ? "local" : p}
              </span>
            ))}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 top-full mt-2 w-80 rounded-xl bg-slate-900 border border-slate-800 shadow-xl z-10 p-2 space-y-1">
          {models.map((m) => (
            <label
              key={m.key}
              className={clsx(
                "flex items-center gap-2 rounded-lg px-2 py-1.5 text-xs cursor-pointer",
                "hover:bg-slate-800",
              )}
            >
              <input type="checkbox" checked={selected.includes(m.key)} onChange={() => toggle(m.key)} />
              <span className="flex-1">{m.label}</span>
              <span className="text-[10px] uppercase text-slate-500">{m.provider}</span>
            </label>
          ))}
          <div className="pt-2 flex justify-end">
            <button onClick={() => setOpen(false)} className="text-[11px] text-slate-400 hover:text-white">
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
