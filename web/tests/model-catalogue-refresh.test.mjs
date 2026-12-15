import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';
const source = await readFile(new URL('../src/app.js', import.meta.url), 'utf8');
const start = source.indexOf('const catalogueRequests = new Map();');
const end = source.indexOf('/** Arrow keys', start);
const code = source.slice(start, end);
function fixture() {
  let finish;
  const pending = new Promise(resolve => {finish = resolve;});
  const profile = {id: 'host', models: ['default', 'gpt-6.2-sol']};
  const ctx = {profile, harness: 'codex'};
  const anchor = {isConnected: true};
  const calls = [];
  const context = {
    pop: {kind: 'chip', key: 'model', anchor, generation: 1},
    state: {open: {sessionId: 'original', modelPinned: 'gpt-6.2-sol'}},
    pingProfile: (p, options) => {calls.push({p, options}); return pending;},
    turnContext: () => ctx,
    turnChoices: () => [{key: 'model', values: profile.models}],
    openChipMenu: (...args) => calls.push({menu: args}),
    closePop: () => calls.push({closed: true}),
  };
  vm.createContext(context);vm.runInContext(code, context);
  return {context, profile, ctx, anchor, calls, finish,
    refresh: () => context.refreshOpenChipCatalogue('model', anchor, ctx, profile.models)};
}
{
  const f = fixture();const pending = f.refresh();
  assert.equal(f.calls[0].options.updateComposer, false);
  f.profile.models = ['default', 'gpt-6.3-astra', 'gpt-6.2-sol'];
  f.finish(true);await pending;
  assert.equal(f.calls[1].menu[0], 'model');
  assert.equal(f.calls[1].menu[2].refresh, false);
  assert.equal(f.context.state.open.modelPinned, 'gpt-6.2-sol');
}
for (const steer of [
  f => {f.context.pop.kind = null;},
  f => {f.context.pop.generation++;},
  f => {f.context.state.open.sessionId = 'different';},
  f => {f.anchor.isConnected = false;},
]) {
  const f = fixture();const pending = f.refresh();steer(f);
  f.profile.models = ['default', 'gpt-6.3-astra'];f.finish(true);await pending;
  assert.equal(f.calls.length, 1, 'a stale response must not reopen a dismissed or replaced picker');
}
for (const ok of [false, true]) {
  const f = fixture();const pending = f.refresh();f.finish(ok);await pending;
  assert.equal(f.calls.length, 1, 'failed/unchanged refresh retains the cached picker');
}
{
  const f = fixture();const a = f.refresh();const b = f.refresh();
  assert.equal(f.calls.length, 1, 'concurrent catalogue reads share a ping');
  f.finish(true);await Promise.all([a,b]);
}
console.log('PASS model catalogue refresh: fresh choices, preserved pin, failed requests and stale UI races');
