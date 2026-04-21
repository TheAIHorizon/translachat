import { useState } from "react";
import type { ModelSpec } from "../lib/protocol";

const LANGUAGE_OPTIONS = [
  "English",
  "Chinese",
  "Spanish",
  "French",
  "Japanese",
  "Korean",
  "German",
  "Portuguese",
  "Russian",
  "Arabic",
  "Hindi",
  "Italian",
  "Dutch",
  "Turkish",
  "Vietnamese",
];

interface Props {
  models: ModelSpec[];
  defaultKeys: string[];
  initialName: string;
  initialRoom: string;
  initialReadingLang: string;
  initialSelectedKeys: string[];
  health: { engine: boolean; ollama: boolean; openai: boolean } | null;
  onJoin: (opts: { name: string; room: string; readingLang: string; modelKeys: string[] }) => void;
}

export default function RoomEntry(props: Props) {
  const { models, defaultKeys, initialName, initialRoom, initialReadingLang, initialSelectedKeys, health, onJoin } = props;
  const [name, setName] = useState(initialName);
  const [room, setRoom] = useState(initialRoom);
  const [readingLang, setReadingLang] = useState(initialReadingLang);
  const [modelKeys, setModelKeys] = useState<string[]>(
    initialSelectedKeys.length > 0 ? initialSelectedKeys : defaultKeys,
  );

  const toggle = (key: string) => {
    setModelKeys((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  };

  const randomRoom = () => {
    const adj = ["blue", "red", "swift", "quiet", "gold", "brave", "clever", "amber"];
    const noun = ["fox", "river", "stone", "bloom", "lantern", "quill", "shade", "ember"];
    const n = Math.floor(Math.random() * 99);
    setRoom(`${adj[Math.floor(Math.random() * adj.length)]}-${noun[Math.floor(Math.random() * noun.length)]}-${n}`);
  };

  const canSubmit =
    name.trim().length >= 1 && room.trim().length >= 1 && modelKeys.length >= 1;

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    onJoin({
      name: name.trim(),
      room: room.trim().toLowerCase(),
      readingLang,
      modelKeys,
    });
  };

  return (
    <div className="h-full flex items-center justify-center p-6">
      <form onSubmit={submit} className="w-full max-w-xl space-y-6 bg-slate-900/70 rounded-2xl p-8 shadow-xl border border-slate-800">
        <header className="space-y-1">
          <div className="flex items-baseline justify-between">
            <h1 className="text-3xl font-semibold tracking-tight text-white">TranslaChat</h1>
            <span className="text-xs uppercase tracking-wider text-slate-400">v0</span>
          </div>
          <p className="text-sm text-slate-300">Two-person translated chat. Local-first, no accounts.</p>
          {health && (
            <div className="pt-2 flex gap-2 text-[11px]">
              <BackendPill label="Engine" ok={health.engine} />
              <BackendPill label="Ollama" ok={health.ollama} />
              <BackendPill label="CoyoteGPT" ok={health.openai} />
            </div>
          )}
        </header>

        <div className="grid grid-cols-2 gap-4">
          <label className="space-y-1">
            <span className="text-xs uppercase tracking-wider text-slate-400">Your name</span>
            <input
              type="text"
              className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="Alice"
              autoFocus
            />
          </label>
          <label className="space-y-1">
            <span className="text-xs uppercase tracking-wider text-slate-400">I want to read in</span>
            <select
              className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              value={readingLang}
              onChange={(e) => setReadingLang(e.target.value)}
            >
              {LANGUAGE_OPTIONS.map((l) => (
                <option key={l}>{l}</option>
              ))}
            </select>
          </label>
        </div>

        <label className="block space-y-1">
          <span className="text-xs uppercase tracking-wider text-slate-400">Room code</span>
          <div className="flex gap-2">
            <input
              type="text"
              className="flex-1 rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
              value={room}
              onChange={(e) => setRoom(e.target.value)}
              placeholder="blue-fox-42"
            />
            <button
              type="button"
              onClick={randomRoom}
              className="rounded-lg bg-slate-700 hover:bg-slate-600 px-3 text-sm"
            >
              Random
            </button>
          </div>
          <span className="block text-[11px] text-slate-500 pt-1">
            Share the room code (or this page&apos;s URL) with the other person to join.
          </span>
        </label>

        <div className="space-y-2">
          <div className="text-xs uppercase tracking-wider text-slate-400">Translation models</div>
          <div className="grid grid-cols-1 gap-2">
            {models.map((m) => (
              <label
                key={m.key}
                className="flex items-center gap-3 rounded-lg border border-slate-800 bg-slate-950/50 px-3 py-2 text-sm cursor-pointer hover:border-slate-700"
              >
                <input
                  type="checkbox"
                  checked={modelKeys.includes(m.key)}
                  onChange={() => toggle(m.key)}
                />
                <span className="flex-1">{m.label}</span>
                <span className="text-[10px] uppercase text-slate-500">{m.provider}</span>
              </label>
            ))}
          </div>
        </div>

        <button
          type="submit"
          disabled={!canSubmit}
          className="w-full rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-40 disabled:cursor-not-allowed font-medium py-2.5"
        >
          Enter room
        </button>
      </form>
    </div>
  );
}

function BackendPill({ label, ok }: { label: string; ok: boolean }) {
  return (
    <span
      className={
        ok
          ? "inline-flex items-center gap-1 rounded-full bg-emerald-500/15 text-emerald-300 px-2 py-0.5"
          : "inline-flex items-center gap-1 rounded-full bg-slate-700/30 text-slate-400 px-2 py-0.5"
      }
    >
      <span className={ok ? "w-1.5 h-1.5 rounded-full bg-emerald-400" : "w-1.5 h-1.5 rounded-full bg-slate-500"} />
      {label}
    </span>
  );
}
