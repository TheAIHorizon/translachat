import { useEffect, useState } from "react";
import type { ModelSpec } from "./lib/protocol";
import { fetchHealth, fetchModels, fetchRoomInfo, unlockRoom } from "./lib/api";
import {
  getModelKeys, getName, getReadingLang, getRoomToken, setModelKeys, setName, setReadingLang, setRoomToken,
} from "./lib/identity";
import RoomEntry from "./pages/RoomEntry";
import Chat from "./pages/Chat";
import UnlockModal from "./components/chat/UnlockModal";

type HealthState = {
  engine: boolean;
  ollama: boolean;
  openai: boolean;
} | null;

export default function App() {
  const [models, setModels] = useState<ModelSpec[]>([]);
  const [defaultKeys, setDefaultKeys] = useState<string[]>([]);
  const [selectedKeys, setSelectedKeys] = useState<string[]>([]);
  const [name, setNameState] = useState(getName());
  const [readingLang, setReadingLangState] = useState(getReadingLang());
  const [roomCode, setRoomCode] = useState("");
  const [joined, setJoined] = useState(false);
  const [health, setHealth] = useState<HealthState>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [needUnlock, setNeedUnlock] = useState(false);
  const [roomToken, setRoomTokenState] = useState<string | null>(null);

  // Read initial roomCode from URL (?room=foo).
  useEffect(() => {
    const p = new URLSearchParams(window.location.search);
    const r = p.get("room") ?? "";
    if (r) setRoomCode(r);
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const [m, h] = await Promise.all([fetchModels(), fetchHealth()]);
        if (!alive) return;
        setModels(m.models);
        setDefaultKeys(m.defaults);
        // Drop any saved keys that no longer exist in the registry (renames, removed models).
        // If nothing survives the prune, fall back to the server-provided defaults.
        const validKeys = new Set(m.models.map((x) => x.key));
        const saved = (getModelKeys() ?? []).filter((k) => validKeys.has(k));
        setSelectedKeys(saved.length > 0 ? saved : m.defaults);
        setHealth(h.backends);
      } catch (e) {
        if (!alive) return;
        setLoadError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const onJoin = async (opts: { name: string; room: string; readingLang: string; modelKeys: string[] }) => {
    setName(opts.name);
    setReadingLang(opts.readingLang);
    setModelKeys(opts.modelKeys);
    setNameState(opts.name);
    setReadingLangState(opts.readingLang);
    setSelectedKeys(opts.modelKeys);
    setRoomCode(opts.room);
    const url = new URL(window.location.href);
    url.searchParams.set("room", opts.room);
    window.history.replaceState({}, "", url.toString());

    // Check persistence before committing to "joined". If persistent and no
    // stored token, show the unlock modal first.
    let token = getRoomToken(opts.room);
    try {
      const info = await fetchRoomInfo(opts.room);
      if (info.persistent && !token) {
        setRoomTokenState(null);
        setNeedUnlock(true);
        return;
      }
    } catch {
      /* ignore; we'll proceed ephemeral-style */
    }
    setRoomTokenState(token);
    setNeedUnlock(false);
    setJoined(true);
  };

  const onLeave = () => {
    setJoined(false);
    setNeedUnlock(false);
    setRoomTokenState(null);
  };

  const handleUnlock = async (passphrase: string) => {
    const { token } = await unlockRoom(roomCode, passphrase);
    setRoomToken(roomCode, token);
    setRoomTokenState(token);
    setNeedUnlock(false);
    setJoined(true);
  };

  if (loadError) {
    return (
      <div className="h-full flex items-center justify-center p-8">
        <div className="max-w-md text-center space-y-3">
          <div className="text-2xl font-semibold text-rose-400">Can&apos;t reach backend</div>
          <div className="text-slate-300 text-sm">{loadError}</div>
          <div className="text-slate-400 text-xs">
            Make sure the TranslaChat backend is running on port 8400.
          </div>
        </div>
      </div>
    );
  }

  if (!joined && !needUnlock) {
    return (
      <RoomEntry
        models={models}
        defaultKeys={defaultKeys}
        initialName={name}
        initialRoom={roomCode}
        initialReadingLang={readingLang}
        initialSelectedKeys={selectedKeys}
        health={health}
        onJoin={onJoin}
      />
    );
  }

  if (needUnlock) {
    return <UnlockModal roomCode={roomCode} onSubmit={handleUnlock} onLeave={onLeave} />;
  }

  return (
    <Chat
      roomCode={roomCode}
      name={name}
      readingLang={readingLang}
      selectedKeys={selectedKeys}
      models={models}
      roomToken={roomToken}
      onRoomTokenChange={(t) => {
        if (t) setRoomToken(roomCode, t);
        setRoomTokenState(t);
      }}
      onLeave={onLeave}
      onModelsChange={(keys) => {
        setModelKeys(keys);
        setSelectedKeys(keys);
      }}
    />
  );
}
