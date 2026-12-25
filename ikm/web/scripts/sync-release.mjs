// Publishes the latest workdir release (or the given id) into public/release/.
// Delegates to the content CLI so it always goes through the health gate.
// Usage: npm run sync:release -- [release-id] [--allow-regression]
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = resolve(dirname(fileURLToPath(import.meta.url)), '../../..');
const python = process.env.PYTHON ?? (process.platform === 'win32' ? 'py' : 'python3');
const run = spawnSync(python, ['-m', 'ikm.content.cli', 'release', 'publish', ...process.argv.slice(2)], { cwd: repo, stdio: 'inherit' });
if (run.error) console.error(`No se pudo ejecutar ${python}: ${run.error.message}`);
process.exit(run.status ?? 1);
