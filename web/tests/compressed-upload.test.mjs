import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { gunzipSync } from 'node:zlib';
import { randomBytes } from 'node:crypto';
const source = fs.readFileSync(new URL('../src/app.js', import.meta.url), 'utf8');
let sent;
class Xhr {
  headers = {};
  upload = {};
  open() {}
  setRequestHeader(k, v) { this.headers[k] = v; }
  async send(blob) {
    sent = { headers: this.headers, bytes: Buffer.from(await blob.arrayBuffer()) };
    this.upload.onprogress?.({ lengthComputable: true, loaded: blob.size, total: blob.size });
    this.status = 200; this.responseText = '{"ok":true}'; this.onload();
  }
}
const context = { XMLHttpRequest: Xhr, Response, CompressionStream };
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('async function postAttachment('), source.indexOf('\nfunction uploadId()')), context);
const original = Buffer.alloc(512 * 1024, 'x');
let progress;
await context.postAttachment('/api/attachments', 'test', new Blob([original]), (loaded, total) => { progress = [loaded, total]; }, null, true);
assert.equal(sent.headers['Content-Encoding'], 'gzip');
assert.deepEqual(gunzipSync(sent.bytes), original);
assert.ok(sent.bytes.length < original.length / 10);
assert.deepEqual(progress, [original.length, original.length]);
await context.postAttachment('/api/attachments', 'test', new Blob([original]), null, null, false);
assert.equal(sent.headers['Content-Encoding'], undefined);
assert.deepEqual(sent.bytes, original);
const random = randomBytes(32768);
await context.postAttachment('/api/attachments', 'test', new Blob([random]), null, null, true);
assert.equal(sent.headers['Content-Encoding'], undefined);
assert.deepEqual(sent.bytes, random);
console.log('PASS compressed upload preserves bytes and progress, respects capability, skips incompressible files');
