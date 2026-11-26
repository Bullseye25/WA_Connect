import fs from 'node:fs';

/** Parse allowed_numbers.txt content into normalized digit-only phone numbers. */
export function parseAllowed(text: string): Set<string> {
  const out = new Set<string>();
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.split('#')[0].replace(/\D/g, '');
    if (line.length >= 7) out.add(line);
  }
  return out;
}

/** Hot-reloading phone allow-list backed by allowed_numbers.txt (cached by mtimeMs). */
export class AllowList {
  private mtime = -1;
  private set = new Set<string>();

  constructor(private file: string, private fallback = '') {}

  private refresh(): Set<string> {
    try {
      const st = fs.statSync(this.file);
      if (st.mtimeMs !== this.mtime) {
        this.set = parseAllowed(fs.readFileSync(this.file, 'utf8'));
        this.mtime = st.mtimeMs;
      }
      return this.set;
    } catch {
      return this.fallback ? new Set([this.fallback]) : new Set();
    }
  }

  has(phone: string): boolean {
    return this.refresh().has(phone);
  }

  list(): string[] {
    return [...this.refresh()];
  }
}
