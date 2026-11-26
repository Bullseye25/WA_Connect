import { execFile } from 'node:child_process';

/** macOS notification + console line. Never throws. */
export function notify(title: string, message: string): void {
  console.log(`🔔 ${title}: ${message}`);
  if (process.platform !== 'darwin') return;
  const esc = (s: string) => s.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/[\r\n]+/g, ' ');
  execFile('osascript', ['-e', `display notification "${esc(message)}" with title "${esc(title)}" sound name "Glass"`], () => {});
}
