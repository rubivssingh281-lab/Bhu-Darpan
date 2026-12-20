(() => {
  const MIN_SCENARIOS = 2;
  const MAX_SCENARIOS = 4;

  async function compareScenarios(scenarios, evaluate) {
    if (!Array.isArray(scenarios) || scenarios.length < MIN_SCENARIOS ||
      scenarios.length > MAX_SCENARIOS) {
      throw new Error(`Select between ${MIN_SCENARIOS} and ${MAX_SCENARIOS} scenarios to compare.`);
    }
    if (typeof evaluate !== 'function') throw new Error('A scenario evaluator is required.');

    return Promise.all(scenarios.map(async scenario => {
      const result = await evaluate({ ...scenario });
      if (!result || typeof result !== 'object' ||
        !Number.isFinite(result.soil_moisture_index) || result.soil_moisture_index < 0 ||
        result.soil_moisture_index > 1 ||
        !Number.isFinite(result.drought_risk_score) || result.drought_risk_score < 0 ||
        result.drought_risk_score > 100 ||
        !Number.isFinite(result.crop_water_stress_score) || result.crop_water_stress_score < 0 ||
        result.crop_water_stress_score > 100 ||
        typeof result.crop_water_stress !== 'string' || !result.crop_water_stress ||
        !Number.isFinite(result.reservoir_inflow_change_pct)) {
        throw new Error(`Scenario “${scenario.name}” returned incomplete comparison data.`);
      }
      return { scenario: { ...scenario }, result };
    }));
  }

  window.BhuDarpanScenarioComparison = Object.freeze({
    compareScenarios,
    minScenarios: MIN_SCENARIOS,
    maxScenarios: MAX_SCENARIOS,
  });
})();
