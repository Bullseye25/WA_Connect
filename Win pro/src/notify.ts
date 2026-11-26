import { execFile } from 'node:child_process';

/** Desktop notification (Windows balloon / macOS osascript) + console line. Never throws. */
export function notify(title: string, message: string): void {
  console.log(`🔔 ${title}: ${message}`);
  if (process.platform === 'win32') {
    const esc = (s: string) => s.replace(/'/g, "''").replace(/[\r\n]+/g, ' ');
    const ps = [
      'Add-Type -AssemblyName System.Windows.Forms;',
      '$n = New-Object System.Windows.Forms.NotifyIcon;',
      '$n.Icon = [System.Drawing.SystemIcons]::Information;',
      '$n.Visible = $true;',
      `$n.ShowBalloonTip(5000, '${esc(title)}', '${esc(message)}', [System.Windows.Forms.ToolTipIcon]::Info);`,
      'Start-Sleep -Seconds 6; $n.Dispose()',
    ].join(' ');
    execFile('powershell', ['-NoProfile', '-WindowStyle', 'Hidden', '-Command', ps], () => {});
    return;
  }
  if (process.platform === 'darwin') {
    const esc = (s: string) => s.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/[\r\n]+/g, ' ');
    execFile('osascript', ['-e', `display notification "${esc(message)}" with title "${esc(title)}" sound name "Glass"`], () => {});
  }
}
