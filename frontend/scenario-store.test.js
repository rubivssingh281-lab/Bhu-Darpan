const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const scriptPath = path.join(__dirname, 'js', 'scenario-store.js');
const script = fs.readFileSync(scriptPath, 'utf8');

function createMemoryStorage(initial = {}) {
  const values = new Map(Object.entries(initial));
  return {
    getItem(key) {
      return values.has(key) ? values.get(key) : null;
    },
    setItem(key, value) {
      values.set(key, value);
    },
  };
}

function createStore(storage = createMemoryStorage()) {
  const context = { window: {} };
  vm.runInNewContext(script, context);
  return context.window.BhuDarpanScenarioStore.createScenarioStore(storage);
}

test('saved scenarios persist, trim names, and return independent lists', () => {
  const storage = createMemoryStorage();
  const store = createStore(storage);

  assert.deepEqual(JSON.parse(JSON.stringify(store.list())), []);
  store.save('  Dry spring  ', -50, 5);
  const listed = store.list();
  assert.deepEqual(JSON.parse(JSON.stringify(listed)), [{ name: 'Dry spring', rain: -50, temp: 5 }]);
  listed[0].name = 'changed';
  assert.equal(createStore(storage).list()[0].name, 'Dry spring');
});

test('scenario names are unique without regard to case and can be removed', () => {
  const store = createStore();
  store.save('Heatwave', -10, 4);

  assert.throws(() => store.save(' heatWAVE ', 0, 0), /already uses that name/);
  assert.deepEqual(JSON.parse(JSON.stringify(store.remove('HEATWAVE'))), []);
  assert.throws(() => store.remove('Heatwave'), /no longer exists/);
});

test('scenario names, values, steps, and the ten-item limit are validated', () => {
  const store = createStore();

  assert.throws(() => store.save('   ', 0, 0), /Enter a scenario name/);
  assert.throws(() => store.save('x'.repeat(41), 0, 0), /40 characters or fewer/);
  assert.throws(() => store.save('bad rain', 50.1, 0), /whole number from -50% to \+50%/);
  assert.throws(() => store.save('bad temperature', 0, 5.1), /-2°C to \+5°C/);
  assert.throws(() => store.save('bad step', 0, 1.25), /0.1°C steps/);
  assert.throws(() => store.save('not finite', 0, Infinity), /0.1°C steps/);

  for (let index = 0; index < 10; index += 1) store.save(`Scenario ${index}`, 0, 0);
  assert.equal(store.list().length, 10);
  assert.throws(() => store.save('One too many', 0, 0), /up to 10 scenarios/);
});

test('invalid persisted data and storage failures are reported', () => {
  const key = 'bhu-darpan:saved-climate-scenarios:v1';
  assert.throws(() => createStore(createMemoryStorage({ [key]: '{' })).list(), /unreadable/);
  assert.throws(
    () => createStore(createMemoryStorage({ [key]: JSON.stringify([{ name: 'bad', rain: 500, temp: 0 }]) })).list(),
    /whole number from -50% to \+50%/,
  );
  assert.throws(
    () => createStore({ getItem: () => null, setItem: () => { throw new Error('quota exceeded'); } }).save('Quota', 0, 0),
    /quota exceeded/,
  );
});

test('both dashboard pages load the scenario store before the app script', () => {
  for (const page of [
    path.join(__dirname, 'index.html'),
    path.join(__dirname, '..', 'Backend', 'webapp', 'index.html'),
  ]) {
    const html = fs.readFileSync(page, 'utf8');
    assert.ok(html.indexOf('js/scenario-store.js') < html.indexOf('js/landing.js'));
    assert.match(html, /id="saveScenarioForm"/);
    assert.match(html, /id="savedScenarios"/);
  }
});
