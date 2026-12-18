const assert = require('node:assert/strict');
const fs = require('node:fs');
const test = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(__dirname + '/index.html', 'utf8');

function loadValidator() {
  const match = html.match(/<script>\s*(\([\s\S]*?\)\(\);\s*)<\/script>\s*<\/body>/);
  assert.ok(match, 'inline validator script should exist');

  const context = {
    window: {},
    document: { querySelectorAll: () => [] },
  };
  vm.runInNewContext(match[1], context);
  return context.window.BhuDarpanSimulator.validateRangeInput;
}

test('rainfall range exposes its supported bounds', () => {
  assert.match(html, /id="rainS"[^>]*min="-50"[^>]*max="50"/);
});

test('temperature range exposes its supported bounds', () => {
  assert.match(html, /id="tempS"[^>]*min="-2"[^>]*max="5"/);
});

test('range validator clamps values and rejects non-numbers', () => {
  const validate = loadValidator();
  assert.equal(validate({ value: '60', min: '-50', max: '50' }, 0), 50);
  assert.equal(validate({ value: 'not-a-number', min: '-2', max: '5' }, 0), 0);
  assert.equal(validate({ value: '4', min: 'invalid', max: '5' }, 7), 7);
  assert.equal(validate({ value: '4', min: '5', max: '1' }, 7), 7);
  assert.equal(validate(null, 5), 5);
  assert.equal(validate({ value: 'bad', min: '-2', max: '5' }, NaN), 0);
  assert.equal(validate({ value: 'bad', min: '0', max: '5' }, 7), 5);
  assert.equal(validate({ value: ' ', min: '0', max: '5' }, 4), 4);
});
