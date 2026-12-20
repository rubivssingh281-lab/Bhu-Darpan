const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const scriptPath = path.join(__dirname, 'js', 'scenario-comparison.js');
const script = fs.readFileSync(scriptPath, 'utf8');
const validOutcome = {
  soil_moisture_index: 0.4,
  drought_risk_score: 22,
  crop_water_stress: 'Low',
  crop_water_stress_score: 15,
  reservoir_inflow_change_pct: 10,
};

function createComparator() {
  const context = { window: {} };
  vm.runInNewContext(script, context);
  return context.window.BhuDarpanScenarioComparison;
}

test('compares two to four scenarios concurrently while preserving selection order', async () => {
  const { compareScenarios, minScenarios, maxScenarios } = createComparator();
  const scenarios = [
    { name: 'Dry spring', rain: -30, temp: 2 },
    { name: 'Wet spring', rain: 25, temp: -0.5 },
  ];
  const evaluated = [];
  const rows = await compareScenarios(scenarios, async scenario => {
    evaluated.push(scenario.name);
    return { ...validOutcome, score: scenario.rain };
  });

  assert.equal(minScenarios, 2);
  assert.equal(maxScenarios, 4);
  assert.deepEqual(evaluated.sort(), ['Dry spring', 'Wet spring']);
  assert.deepEqual(JSON.parse(JSON.stringify(rows)), [
    { scenario: scenarios[0], result: { ...validOutcome, score: -30 } },
    { scenario: scenarios[1], result: { ...validOutcome, score: 25 } },
  ]);
});

test('rejects invalid selection sizes and evaluators', async () => {
  const { compareScenarios } = createComparator();

  await assert.rejects(() => compareScenarios([], async () => ({})), /between 2 and 4/);
  await assert.rejects(() => compareScenarios([{}, {}, {}, {}, {}], async () => ({})), /between 2 and 4/);
  await assert.rejects(() => compareScenarios([{}, {}], null), /evaluator is required/);
});

test('surfaces evaluator failures instead of returning partial comparisons', async () => {
  const { compareScenarios } = createComparator();

  await assert.rejects(
    () => compareScenarios([{ name: 'A' }, { name: 'B' }], async scenario => {
      if (scenario.name === 'B') throw new Error('comparison request failed');
      return validOutcome;
    }),
    /comparison request failed/,
  );
});

test('rejects incomplete what-if responses rather than rendering misleading results', async () => {
  const { compareScenarios } = createComparator();

  await assert.rejects(
    () => compareScenarios([{ name: 'Dry spring' }, { name: 'Wet spring' }], async () => ({})),
    /Dry spring.*incomplete comparison data/,
  );
});

test('dashboard copies load the comparison helper before their app script', () => {
  for (const page of [
    path.join(__dirname, 'index.html'),
    path.join(__dirname, '..', 'Backend', 'webapp', 'index.html'),
  ]) {
    const html = fs.readFileSync(page, 'utf8');
    assert.ok(html.indexOf('js/scenario-comparison.js') < html.indexOf('js/landing.js'));
    assert.match(html, /id="compareScenarios"/);
    assert.match(html, /id="scenarioComparisonRows"/);
  }
});

test('served and source dashboard assets stay in sync', () => {
  for (const asset of [
    'index.html',
    'js/landing.js',
    'js/scenario-comparison.js',
    'css/landing.css',
  ]) {
    assert.equal(
      fs.readFileSync(path.join(__dirname, asset), 'utf8'),
      fs.readFileSync(path.join(__dirname, '..', 'Backend', 'webapp', asset), 'utf8'),
      `${asset} should match the served dashboard copy`,
    );
  }
});
