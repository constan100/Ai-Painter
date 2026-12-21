import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const frontend = path.dirname(fileURLToPath(import.meta.url));
const workspace = path.resolve(frontend, '..');
const backend = spawn('uv', [
  'run', '--no-sync', 'painter-studio', '--host', '127.0.0.1', '--port', '8765', '--no-browser',
], {
  cwd: workspace,
  stdio: 'inherit',
  windowsHide: true,
  env: { ...process.env, UV_CACHE_DIR: path.join(workspace, '.cache', 'uv') },
});
let vite;
let stopping = false;

function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  vite?.kill();
  backend.kill();
  process.exitCode = code;
}

backend.on('error', error => {
  console.error(`Could not start Painter Studio: ${error.message}`);
  stop(1);
});
backend.on('exit', code => {
  if (!stopping) {
    console.error(`Painter Studio backend exited (${code ?? 'no code'}).`);
    stop(code || 1);
  }
});
process.on('SIGINT', () => stop(0));
process.on('SIGTERM', () => stop(0));

let ready = false;
for (let attempt = 0; attempt < 50 && !stopping; attempt += 1) {
  try {
    const response = await fetch('http://127.0.0.1:8765/api/state', { signal: AbortSignal.timeout(500) });
    if (response.ok) { ready = true; break; }
  } catch {}
  await new Promise(resolve => setTimeout(resolve, 200));
}

if (!ready || stopping) {
  if (!stopping) console.error('Painter Studio did not become reachable at http://127.0.0.1:8765/.');
  stop(1);
} else {
  console.log('Painter Studio API is ready. Starting Vite…');
  vite = spawn(process.execPath, [path.join(frontend, 'node_modules', 'vite', 'bin', 'vite.js'), '--host', '127.0.0.1'], {
    cwd: frontend,
    stdio: 'inherit',
    windowsHide: true,
  });
  vite.on('error', error => {
    console.error(`Could not start Vite: ${error.message}`);
    stop(1);
  });
  vite.on('exit', code => stop(code || 0));
}
