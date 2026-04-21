import { useState } from "react";

interface Props {
  roomCode: string;
  onSubmit: (passphrase: string) => Promise<void>;
  onLeave: () => void;
}

export default function UnlockModal({ roomCode, onSubmit, onLeave }: Props) {
  const [pp, setPp] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pp) return;
    setBusy(true);
    setErr(null);
    try {
      await onSubmit(pp);
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm">
      <form onSubmit={submit} className="space-y-4 bg-slate-900 border border-slate-800 rounded-2xl p-6 w-[min(92vw,420px)]">
        <header>
          <h2 className="text-lg font-semibold">Enter passphrase</h2>
          <p className="text-xs text-slate-400 pt-1">
            Room <span className="font-mono text-slate-200">{roomCode}</span> is saved and requires a passphrase to unlock.
          </p>
        </header>
        <label className="block text-xs space-y-1">
          <span className="uppercase tracking-wider text-slate-400">Passphrase</span>
          <input
            type="password"
            autoFocus
            value={pp}
            onChange={(e) => setPp(e.target.value)}
            className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm"
          />
        </label>
        {err && <div className="text-xs text-rose-300">{err}</div>}
        <div className="flex items-center justify-between pt-2">
          <button type="button" onClick={onLeave} className="text-xs text-slate-400 hover:text-white">
            Leave room
          </button>
          <button
            type="submit"
            disabled={!pp || busy}
            className="rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-40 text-sm font-medium px-4 py-2"
          >
            {busy ? "…" : "Unlock"}
          </button>
        </div>
      </form>
    </div>
  );
}
