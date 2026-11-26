export interface ModalHandleReq {
  phone: string;
  name: string;
  kind: string;
  text: string;
  media_base64?: string;
  mime?: string;
}

export interface ModalHandleRes {
  reply: string;
  send_poster?: string;
  poster_caption?: string;
  booking?: { ok: boolean; number: string; filename: string; content: string; confirm_text: string; poster?: string; summary: string };
  ticket?: { number: string; filename: string; content: string; created: boolean; summary: string };
}

export class ModalClient {
  constructor(private baseUrl: string, private token: string) {}

  async health(): Promise<boolean> {
    try {
      const res = await fetch(`${this.baseUrl}/health`, { signal: AbortSignal.timeout(8000) });
      return res.ok;
    } catch {
      return false;
    }
  }

  async handle(req: ModalHandleReq): Promise<ModalHandleRes> {
    let lastErr: unknown;
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const res = await fetch(`${this.baseUrl}/handle`, {
          method: 'POST',
          headers: { Authorization: `Bearer ${this.token}`, 'Content-Type': 'application/json' },
          body: JSON.stringify(req),
          signal: AbortSignal.timeout(60_000),
        });
        if (!res.ok) {
          const body = await res.text();
          if (res.status >= 500 && attempt === 0) continue;
          throw new Error(`Modal ${res.status}: ${body.slice(0, 200)}`);
        }
        return (await res.json()) as ModalHandleRes;
      } catch (e) {
        lastErr = e;
        if (attempt === 0) continue;
      }
    }
    throw lastErr instanceof Error ? lastErr : new Error('Modal request failed');
  }
}
