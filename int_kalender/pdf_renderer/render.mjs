import { spawn } from 'node:child_process';
import { symlink } from 'node:fs/promises';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';

const [project, chromium] = process.argv.slice(2);
const dependencies = fileURLToPath(new URL('./node_modules', import.meta.url));

function run(script, args) {
  return new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [join(dependencies, script), ...args], {
      cwd: project,
      stdio: 'inherit',
      windowsHide: true,
    });
    child.once('error', reject);
    child.once('exit', (code, signal) => {
      if (code === 0) resolve();
      else reject(new Error(`${script} ended with ${signal ?? code}`));
    });
  });
}

await symlink(dependencies, join(project, 'node_modules'), 'junction');
await run('astro/bin/astro.mjs', ['build']);
await run('@vivliostyle/cli/dist/cli.js', [
  'build', '--output', 'kalender.pdf', '--host', '127.0.0.1',
  '--executable-browser', chromium, '--timeout', '200',
]);
