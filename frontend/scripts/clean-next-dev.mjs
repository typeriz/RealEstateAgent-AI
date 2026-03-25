import { existsSync, rmSync } from 'node:fs';
import path from 'node:path';
import process from 'node:process';

const distDir = path.join(process.cwd(), '.next');

if (existsSync(distDir)) {
  rmSync(distDir, { recursive: true, force: true });
  console.log('Cleared stale Next.js build output from .next');
}
