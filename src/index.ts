import fs from 'node:fs';
import path from 'node:path';
import qrcode from 'qrcode-terminal';
import pino from 'pino';
import {
  makeWASocket, useMultiFileAuthState, DisconnectReason, downloadMediaMessage, fetchLatestBaileysVersion, Browsers,
} from '@whiskeysockets/baileys';
import { cfg } from './config';
import { AllowList } from './allowlist';
import { toIncoming, type Incoming } from './filter';
import { ModalClient } from './modalClient';
import { notify } from './notify';

const logger = pino({ level: 'silent' });
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const rand = (a: number, b: number) => a + Math.random() * (b - a);
const MAX_AGE_SEC = 15 * 60;

if (!cfg.modalUrl || !cfg.modalToken) {
  console.error('❌ MODAL_ENDPOINT_URL or MODAL_AUTH_TOKEN is missing in .env. Run ./run.command to deploy & configure Modal.');
  process.exit(1);
}

const allowList = new AllowList(cfg.allowedFile, cfg.fallbackAllowed);
const modal = new ModalClient(cfg.modalUrl, cfg.modalToken);

// Per-user queues: same user stays sequential, different users run in parallel with zero blocking
const userQueues = new Map<string, Promise<void>>();
const seen = new Set<string>();
let stopping = false;

async function handleForUser(sock: ReturnType<typeof makeWASocket>, inc: Incoming) {
  try {
    await sock.sendPresenceUpdate('composing', inc.jid).catch(() => {});
    let media_base64: string | undefined;
    let mime: string | undefined;

    if (inc.kind === 'audio' || inc.kind === 'image') {
      console.log(`${inc.kind === 'audio' ? '🎙️' : '🖼️'} ${inc.kind} from ${inc.name} (+${inc.phone}), downloading...`);
      const buf = (await downloadMediaMessage(inc.raw, 'buffer', {}, { logger, reuploadRequest: sock.updateMediaMessage })) as Buffer;
      console.log(`   downloaded ${buf.length} bytes, sending to Modal...`);
      media_base64 = buf.toString('base64');
      const rawMime = inc.kind === 'audio'
        ? (inc.raw?.message?.audioMessage?.mimetype ?? 'audio/ogg')
        : (inc.raw?.message?.imageMessage?.mimetype ?? 'image/jpeg');
      mime = String(rawMime).split(';')[0].trim();
    } else if (inc.kind === 'text') {
      console.log(`📩 ${inc.name} (+${inc.phone}): ${inc.text.slice(0, 120)}`);
    }

    const res = await modal.handle({ phone: inc.phone, name: inc.name, kind: inc.kind, text: inc.text, media_base64, mime });

    await sleep(rand(1500, 3000));
    await sock.sendMessage(inc.jid, { text: res.reply });
    await sock.sendPresenceUpdate('paused', inc.jid).catch(() => {});
    console.log(`📤 Raza-AI -> +${inc.phone}: ${res.reply.replace(/\n/g, ' ').slice(0, 120)}`);

    if (res.send_poster) {
      const posterPath = path.join(cfg.knowledgeDir, res.send_poster);
      if (fs.existsSync(posterPath)) {
        await sock.sendMessage(inc.jid, { image: fs.readFileSync(posterPath), caption: res.poster_caption ?? '' });
        console.log(`🖼️  poster sent: ${res.poster_caption}`);
      }
    }

    if (res.ticket?.created) {
      fs.mkdirSync(cfg.ticketsDir, { recursive: true });
      fs.writeFileSync(path.join(cfg.ticketsDir, res.ticket.filename), res.ticket.content);
      notify(`New ticket ${res.ticket.number}`, res.ticket.summary);
    }

    if (res.booking?.ok) {
      await sock.sendPresenceUpdate('composing', inc.jid).catch(() => {});
      await sleep(rand(2000, 3000));
      const posterPath = res.booking.poster ? path.join(cfg.knowledgeDir, res.booking.poster) : '';
      if (posterPath && fs.existsSync(posterPath)) {
        await sock.sendMessage(inc.jid, { image: fs.readFileSync(posterPath), caption: res.booking.confirm_text });
        console.log(`🖼️  booking confirmation + poster sent: ${res.booking.number}`);
      } else {
        await sock.sendMessage(inc.jid, { text: res.booking.confirm_text });
      }
      await sock.sendPresenceUpdate('paused', inc.jid).catch(() => {});
      fs.mkdirSync(cfg.bookingDir, { recursive: true });
      fs.writeFileSync(path.join(cfg.bookingDir, res.booking.filename), res.booking.content);
      notify(`New booking ${res.booking.number}`, res.booking.summary);
    }
  } catch (e) {
    console.error(`❌ error (+${inc.phone}): ${(e as Error).message}`);
    await sock.sendMessage(inc.jid, { text: 'Sorry, I have a small problem right now. Please try again in a minute.' }).catch(() => {});
  }
}

async function start() {
  const { state, saveCreds } = await useMultiFileAuthState(cfg.authDir);
  const { version } = await fetchLatestBaileysVersion().catch(() => ({ version: undefined as any }));
  const sock = makeWASocket({
    version, auth: state, logger, browser: Browsers.macOS('Desktop'),
    markOnlineOnConnect: false, syncFullHistory: false,
  });

  sock.ev.on('creds.update', saveCreds);

  sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
    if (qr) {
      console.log('\n📱 Scan this QR code: WhatsApp → Settings → Linked Devices → Link a Device\n');
      qrcode.generate(qr, { small: true });
    }
    if (connection === 'open') {
      console.log(`✅ Connected to WhatsApp. Allowed numbers (${allowList.list().length}): ${allowList.list().join(', ')}`);
      console.log('☁️  Backend: Modal.com (keep-alive active while this window is open; scales to $0 when closed)');
    }
    if (connection === 'close') {
      const code = (lastDisconnect?.error as any)?.output?.statusCode;
      if (code === DisconnectReason.loggedOut) {
        console.error('🚪 Logged out from WhatsApp. Delete "auth" and run again.');
        process.exit(1);
      }
      if (!stopping) {
        console.log(`🔄 Connection closed (${code ?? 'unknown'}). Reconnecting in 3s...`);
        setTimeout(() => start().catch((e) => console.error('reconnect failed', e)), 3000);
      }
    }
  });

  sock.ev.on('messages.upsert', async ({ messages, type }) => {
    if (type !== 'notify') return;
    for (const m of messages) {
      try {
        const key = m.key as any;
        if (key?.remoteJid?.endsWith('@lid') && !key.remoteJidAlt) {
          const pn = await (sock as any).signalRepository?.lidMapping?.getPNForLID?.(key.remoteJid);
          if (pn) key.remoteJidAlt = pn;
        }
        const inc = toIncoming(m, (p) => allowList.has(p));
        if (!inc) {
          const jid = key?.remoteJid ?? '';
          const alt = key?.remoteJidAlt ?? '';
          if (!key?.fromMe && allowList.list().some((n) => jid.includes(n) || alt.includes(n))) {
            console.log('⏭️  ignored message from allowed number:', Object.keys(m.message ?? {}));
          }
          continue;
        }
        if (seen.has(inc.id)) continue;
        seen.add(inc.id);
        if (seen.size > 500) seen.delete(seen.values().next().value as string);
        if (Date.now() / 1000 - inc.timestamp > MAX_AGE_SEC) continue;

        const prev = userQueues.get(inc.phone) ?? Promise.resolve();
        const next = prev.then(() => handleForUser(sock, inc)).catch((e) => console.error('queue error', e));
        userQueues.set(inc.phone, next);
      } catch (e) {
        console.error('message error', e);
      }
    }
  });
}

// Keep Modal container warm every 2 minutes ONLY while this CLI is running (scales to 0 when closed)
const keepAlive = setInterval(() => {
  modal.health().then((ok) => { if (!ok) console.log('⚠️ Modal health ping failed (will retry)'); });
}, 120_000);

process.on('SIGINT', () => { stopping = true; clearInterval(keepAlive); console.log('\n👋 Stopped. Modal will scale to 0 in ~5 min.'); process.exit(0); });
process.on('SIGTERM', () => { stopping = true; clearInterval(keepAlive); process.exit(0); });

console.log('🚀 Starting Raza-AI WhatsApp Bridge...');
modal.health().then((ok) => console.log(ok ? '☁️  Modal backend is warm and ready.' : '☁️  Waking Modal backend...'));
start().catch((e) => { console.error('Fatal error:', e); process.exit(1); });
