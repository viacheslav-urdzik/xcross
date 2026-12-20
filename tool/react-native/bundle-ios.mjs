// Experimental Release bundle stage. Run from the Expo project root.
import { execFileSync } from 'node:child_process';
import { createRequire } from 'node:module';
import { mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';

if (process.argv.length !== 3) throw Error('Usage: node bundle-ios.mjs NEW_OUTPUT_DIRECTORY');
const root = process.cwd();
const req = createRequire(join(root, 'package.json'));
const expo = dirname(req.resolve('expo/package.json'));
const rn = createRequire(req.resolve('react-native/package.json'));
const compiler = process.env.HERMESC || join(dirname(rn.resolve('hermes-compiler/package.json')),
  'hermesc', 'linux64-bin', 'hermesc');
const out = resolve(process.argv[2]);
const env = { ...process.env, NODE_ENV: 'production', CI: '1', EXPO_NO_TELEMETRY: '1' };
const entry = execFileSync(process.execPath, ['-e', "require('expo/scripts/resolveAppEntry')",
  root, 'ios', 'absolute'], { env, encoding: 'utf8' }).trim();
mkdirSync(dirname(out), { recursive: true });
const temp = mkdtempSync(join(dirname(out), '.xcross-'));
try {
  const app = join(temp, 'resources');
  mkdirSync(app);
  const js = join(temp, 'main.js');
  const hbc = join(app, 'main.jsbundle');
  const opts = { env, stdio: 'inherit' };
  execFileSync(process.execPath, [join(expo, 'bin/cli'), 'export:embed',
    '--platform', 'ios', '--entry-file', entry, '--dev', 'false', '--minify', 'false',
    '--max-workers', '1', '--bundle-output', js, '--assets-dest', app], opts);
  execFileSync(compiler, ['-O', '-emit-binary', '-out', hbc, js], opts);
  if (readFileSync(hbc).readBigUInt64LE() !== 0x1f1903c103bc1fc6n) throw Error('Invalid Hermes header');
  renameSync(app, out);
} finally {
  rmSync(temp, { recursive: true, force: true });
}
