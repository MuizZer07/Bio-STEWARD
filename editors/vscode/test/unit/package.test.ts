import { strict as assert } from 'node:assert';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { join, posix } from 'node:path';

const root = join(__dirname, '..', '..', '..');

it('test_AH22_packaged_readme_images_point_to_public_extension_files', function () {
  this.timeout(30000);
  const { version } = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8'));
  execFileSync(process.execPath, ['scripts/package.mjs'], { cwd: root });
  const readme = execFileSync('unzip', ['-p', `bio-steward-${version}.vsix`, 'extension/readme.md'],
    { cwd: root, encoding: 'utf8' });
  const images = [
    ...[...readme.matchAll(/!\[[^\]]*\]\(([^\s)]+)/g)].map((match) => match[1]),
    ...[...readme.matchAll(/<img\b[^>]*\bsrc="([^"]+)"/g)].map((match) => match[1]),
  ];
  assert.ok(images.length > 1, 'README includes figures and its icon');
  for (const image of images) {
    const path = new URL(image).pathname;
    const name = posix.basename(path);
    assert.ok(path.endsWith(`/editors/vscode/${name === 'icon.png' ? '' : 'media/readme/'}${name}`), image);
    assert.ok(existsSync(join(root, name === 'icon.png' ? name : `media/readme/${name}`)), name);
  }
});
