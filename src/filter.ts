export type Kind = 'text' | 'audio' | 'image' | 'video' | 'sticker' | 'document' | 'other';

export interface Incoming {
  id: string;
  jid: string;
  phone: string;
  name: string;
  kind: Kind;
  text: string;
  timestamp: number;
  raw: any;
}

const IGNORED = ['protocolMessage', 'senderKeyDistributionMessage', 'reactionMessage', 'messageContextInfo', 'pollUpdateMessage', 'editedMessage'];

export function unwrap(message: any): any {
  let m = message;
  for (let i = 0; i < 5 && m; i++) {
    const inner = m.ephemeralMessage?.message ?? m.viewOnceMessage?.message ?? m.viewOnceMessageV2?.message
      ?? m.viewOnceMessageV2Extension?.message ?? m.documentWithCaptionMessage?.message;
    if (!inner) break;
    m = inner;
  }
  return m;
}

export function phoneFromJid(jid: string | undefined | null): string {
  if (!jid || !jid.endsWith('@s.whatsapp.net')) return '';
  return jid.split('@')[0].split(':')[0].replace(/\D/g, '');
}

/** Returns the incoming message only if it is a 1:1 message from an allowed number. */
export function toIncoming(m: any, allowed: string | ((phone: string) => boolean)): Incoming | null {
  const key = m?.key;
  if (!key || key.fromMe || !m.message) return null;
  const jid: string = key.remoteJid ?? '';
  if (!jid || jid.endsWith('@g.us') || jid === 'status@broadcast' || jid.endsWith('@broadcast') || jid.endsWith('@newsletter')) return null;
  const phone = phoneFromJid(jid) || phoneFromJid(key.remoteJidAlt) || phoneFromJid(key.senderPn) || phoneFromJid(key.participantPn);
  const ok = typeof allowed === 'function' ? allowed(phone) : phone === allowed;
  if (!phone || !ok) return null;

  const msg = unwrap(m.message);
  if (!msg) return null;
  const keys = Object.keys(msg);
  if (keys.length > 0 && keys.every((k) => IGNORED.includes(k))) return null;

  let kind: Kind = 'other';
  let text = '';
  if (msg.conversation !== undefined || msg.extendedTextMessage) {
    kind = 'text';
    text = msg.conversation ?? msg.extendedTextMessage?.text ?? '';
  } else if (msg.audioMessage) kind = 'audio';
  else if (msg.imageMessage) { kind = 'image'; text = msg.imageMessage.caption ?? ''; }
  else if (msg.videoMessage || msg.ptvMessage) kind = 'video';
  else if (msg.stickerMessage) kind = 'sticker';
  else if (msg.documentMessage) kind = 'document';

  if (kind === 'text' && !text.trim()) return null;
  const ts = Number(m.messageTimestamp?.low ?? m.messageTimestamp ?? Math.floor(Date.now() / 1000));
  return {
    id: key.id ?? '', jid, phone,
    name: (m.pushName ?? '').trim() || phone,
    kind, text: text.trim(), timestamp: ts, raw: m,
  };
}
