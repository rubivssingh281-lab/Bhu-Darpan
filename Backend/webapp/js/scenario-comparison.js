(() => {
  const MIN_SCENARIOS = 2;
  const MAX_SCENARIOS = 4;

  async function compareScenarios(scenarios, evaluate) {
    if (!Array.isArray(scenarios) || scenarios.length < MIN_SCENARIOS ||
      scenarios.length > MAX_SCENARIOS) {
      throw new Error(`Select between ${MIN_SCENARIOS} and ${MAX_SCENARIOS} scenarios to compare.`);
    }
    if (typeof evaluate !== 'function') throw new Error('A scenario evaluator is required.');

    return Promise.all(scenarios.map(async scenario => ({
      scenario: { ...scenario },
      result: await evaluate({ ...scenario }),
    })));
  }

  window.BhuDarpanScenarioComparison = Object.freeze({
    compareScenarios,
    minScenarios: MIN_SCENARIOS,
    maxScenarios: MAX_SCENARIOS,
  });
})();
