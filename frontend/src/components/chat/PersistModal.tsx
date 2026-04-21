import { useState } from "react";

interface Props {
  mode: "first-time" | "rotate";
  onClose: () => void;
  onSubmit: (args: { passphrase: string; currentPassphrase?: string }) => Promise<void>;
}

export default function PersistModal({ mode, onClose, onSubmit }: Props) {
  const [current, setCurrent] = useState("");
  const [pp, setPp] = useState("");
  const [confirm, setConfirm] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const canSubmit =
    pp.length >= 6 && pp === confirm && (mode === "first-time" || current.length >= 1);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setBusy(true);
    setErr(null);
    try {
      await onSubmit({ passphrase: pp, currentPassphrase: mode === "rotate" ? current : undefined });
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
      setBusy(false);
      return;
    }
  };

  return (
    <Backdrop onClose={busy ? undefined : onClose}>
      <form onSubmit={submit} className="space-y-4 bg-slate-900 border border-slate-800 rounded-2xl p-6 w-[min(92vw,420px)]">
        <header>
          <h2 className="text-lg font-semibold">
            {mode === "first-time" ? "Keep this conversation" : "Change passphrase"}
          </h2>
          <p className="text-xs text-slate-400 pt-1">
            A passphrase unlocks this room from any browser. Stored as an argon2id hash — we can&apos;t recover it if you forget it.
          </p>
        </header>

        {mode === "rotate" && (
          <label className="block text-xs space-y-1">
            <span className="uppercase tracking-wider text-slate-400">Current passphrase</span>
            <input
              type="password"
              autoFocus
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
              className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm"
            />
          </label>
        )}

        <label className="block text-xs space-y-1">
          <span className="uppercase tracking-wider text-slate-400">New passphrase (min 6)</span>
          <input
            type="password"
            autoFocus={mode === "first-time"}
            value={pp}
            onChange={(e) => setPp(e.target.value)}
            className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm"
            minLength={6}
          />
        </label>

        <label className="block text-xs space-y-1">
          <span className="uppercase tracking-wider text-slate-400">Confirm</span>
          <input
            type="password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            className="w-full rounded-lg bg-slate-800 border border-slate-700 px-3 py-2 text-sm"
          />
        </label>

        {err && <div className="text-xs text-rose-300">{err}</div>}

        <div className="flex items-center justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} disabled={busy} className="text-xs px-3 py-2 text-slate-300 hover:text-white">
            Cancel
          </button>
          <button
            type="submit"
            disabled={!canSubmit || busy}
            className="rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-40 text-sm font-medium px-4 py-2"
          >
            {busy ? "…" : "Save"}
          </button>
        </div>
      </form>
    </Backdrop>
  );
}

function Backdrop({ children, onClose }: { children: React.ReactNode; onClose?: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}>{children}</div>
    </div>
  );
}
