import { describe, it, expect } from 'vitest';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { toIncoming } from '../src/filter';
import { AllowList, parseAllowed } from '../src/allowlist';

const ALLOWED = '923253661801';
const mk = (over: any = {}) => ({
  key: { remoteJid: `${ALLOWED}@s.whatsapp.net`, fromMe: false, id: 'A1' },
  pushName: 'Sara', messageTimestamp: 1000, message: { conversation: 'hello' }, ...over,
});

describe('filter', () => {
  it('accepts text from allowed number and callback', () => {
    const i = toIncoming(mk(), ALLOWED)!;
    expect(i.kind).toBe('text'); expect(i.text).toBe('hello'); expect(i.phone).toBe(ALLOWED);
    expect(toIncoming(mk(), (p) => p === ALLOWED)!.name).toBe('Sara');
  });
  it('ignores other numbers, groups, status, own messages', () => {
    expect(toIncoming(mk({ key: { remoteJid: '441234567890@s.whatsapp.net', id: 'x' } }), ALLOWED)).toBeNull();
    expect(toIncoming(mk({ key: { remoteJid: '1203@g.us', participant: `${ALLOWED}@s.whatsapp.net`, id: 'x' } }), ALLOWED)).toBeNull();
    expect(toIncoming(mk({ key: { remoteJid: 'status@broadcast', id: 'x' } }), ALLOWED)).toBeNull();
    expect(toIncoming(mk({ key: { remoteJid: `${ALLOWED}@s.whatsapp.net`, fromMe: true, id: 'x' } }), ALLOWED)).toBeNull();
  });
  it('handles device suffix, LID alt, and media kinds', () => {
    expect(toIncoming(mk({ key: { remoteJid: `${ALLOWED}:12@s.whatsapp.net`, id: 'x' } }), ALLOWED)).not.toBeNull();
    const lid = toIncoming(mk({ key: { remoteJid: '9999@lid', remoteJidAlt: `${ALLOWED}@s.whatsapp.net`, id: 'x' } }), ALLOWED)!;
    expect(lid.jid).toBe('9999@lid');
    expect(toIncoming(mk({ message: { audioMessage: {} } }), ALLOWED)!.kind).toBe('audio');
    expect(toIncoming(mk({ message: { imageMessage: { caption: 'look' } } }), ALLOWED)!.text).toBe('look');
    expect(toIncoming(mk({ message: { ptvMessage: {} } }), ALLOWED)!.kind).toBe('video');
    expect(toIncoming(mk({ message: { viewOnceMessageV2Extension: { message: { conversation: 'hi' } } } }), ALLOWED)!.text).toBe('hi');
  });
});

describe('allowlist', () => {
  it('parses comments, +signs, spaces, and hot-reloads on file change', async () => {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'al-'));
    const f = path.join(dir, 'allowed_numbers.txt');
    fs.writeFileSync(f, '# comment\n+92 325 3661801 # me\n\n');
    expect([...parseAllowed('+44 7700-900123\n# skip\n123')]).toEqual(['447700900123']);
    const al = new AllowList(f);
    expect(al.has('923253661801')).toBe(true);
    expect(al.has('447700900123')).toBe(false);
    await new Promise((r) => setTimeout(r, 20));
    fs.writeFileSync(f, '923253661801\n447700900123\n');
    expect(al.has('447700900123')).toBe(true);
  });
});

describe('posters', () => {
  it('all films in showtimes.json have a valid downloaded JPEG poster', () => {
    const shows = JSON.parse(fs.readFileSync(path.resolve('knowledge/showtimes.json'), 'utf8'));
    expect(shows.films.length).toBe(5);
    for (const f of shows.films) {
      const p = path.resolve('knowledge', f.poster);
      expect(fs.existsSync(p)).toBe(true);
      const buf = fs.readFileSync(p);
      expect(buf.length).toBeGreaterThan(10_000);
      expect(buf[0]).toBe(0xff);
      expect(buf[1]).toBe(0xd8);
    }
  });
});
