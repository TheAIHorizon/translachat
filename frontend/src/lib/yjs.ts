// Yjs provider + Y.Doc lifecycle per document.
//
// One Y.Doc per (room, documentId). Block text lives in a Y.Map<string, Y.Text>
// keyed by block id. Metadata (auth_lang etc) lives in a separate Y.Map.
//
// The WebSocket URL uses the Vite /yjs proxy in dev. In production, /yjs still
// resolves because we expose y-websocket on port 1234 and tunnel it too; or it
// can be wired to a same-origin path via a Caddy/nginx reverse proxy.

import * as Y from "yjs";
import { WebsocketProvider } from "y-websocket";

export interface BlockSeed {
  id: string;
  text: string;
  auth_lang?: string | null;
}

export interface DocProvider {
  ydoc: Y.Doc;
  provider: WebsocketProvider;
  blockTexts: Y.Map<Y.Text>;
  blockMeta: Y.Map<{ auth_lang?: string | null }>;
  destroy: () => void;
}

function buildWsUrl(): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/yjs`;
}

/** Connect to the Yjs server and return a long-lived provider bundle. */
export function openDocProvider(
  roomCode: string,
  documentId: string,
  seeds: BlockSeed[],
  opts: {
    user: { uid: string; name: string; color: string };
  },
): DocProvider {
  const ydoc = new Y.Doc();
  const roomName = `room:${roomCode.toLowerCase()}:doc:${documentId}`;

  const provider = new WebsocketProvider(buildWsUrl(), roomName, ydoc, {
    connect: true,
  });

  // Publish our user identity to the awareness channel; y-monaco reads `user`.
  provider.awareness.setLocalStateField("user", {
    uid: opts.user.uid,
    name: opts.user.name,
    color: opts.user.color,
  });

  const blockTexts = ydoc.getMap<Y.Text>("blockTexts");
  const blockMeta = ydoc.getMap<{ auth_lang?: string | null }>("blockMeta");

  // Seed any blocks that don't yet exist in the Y.Doc. We seed ONCE, on first
  // sync — if the server already has state, we don't touch it.
  const seed = () => {
    ydoc.transact(() => {
      for (const s of seeds) {
        if (!blockTexts.has(s.id)) {
          const yt = new Y.Text();
          yt.insert(0, s.text);
          blockTexts.set(s.id, yt);
        }
        if (!blockMeta.has(s.id)) {
          blockMeta.set(s.id, { auth_lang: s.auth_lang ?? null });
        }
      }
    });
  };

  if (provider.synced) {
    seed();
  } else {
    const onSynced = () => {
      seed();
      provider.off("sync", onSynced);
    };
    provider.on("sync", onSynced);
  }

  const destroy = () => {
    try {
      provider.destroy();
    } catch {
      /* noop */
    }
    ydoc.destroy();
  };

  return { ydoc, provider, blockTexts, blockMeta, destroy };
}

/** Stable, pleasant color hash from a user_uid. */
export function colorFromUid(uid: string): string {
  // Golden-ratio hue spacing; fixed sat/lum for readability on dark bg.
  let h = 0;
  for (let i = 0; i < uid.length; i++) h = (h * 31 + uid.charCodeAt(i)) >>> 0;
  const hue = (h * 0x9e3779b1) % 360;
  return `hsl(${hue}, 65%, 60%)`;
}
