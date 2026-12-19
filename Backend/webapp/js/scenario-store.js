(() => {
  const STORAGE_KEY = 'bhu-darpan:saved-climate-scenarios:v1';
  const MAX_SCENARIOS = 10;

  function validateName(name) {
    if (typeof name !== 'string') throw new Error('Enter a scenario name.');
    const trimmed = name.trim();
    if (!trimmed) throw new Error('Enter a scenario name.');
    if (trimmed.length > 40) throw new Error('Scenario names must be 40 characters or fewer.');
    return trimmed;
  }

  function validateParameters(rain, temp) {
    if (!Number.isFinite(rain) || !Number.isInteger(rain) || rain < -50 || rain > 50) {
      throw new Error('Rainfall deviation must be a whole number from -50% to +50%.');
    }
    if (!Number.isFinite(temp) || temp < -2 || temp > 5 ||
      Math.abs(temp * 10 - Math.round(temp * 10)) > 1e-8) {
      throw new Error('Temperature deviation must be from -2°C to +5°C in 0.1°C steps.');
    }
    return { rain, temp: Math.round(temp * 10) / 10 };
  }

  function createScenarioStore(storage) {
    if (!storage || typeof storage.getItem !== 'function' || typeof storage.setItem !== 'function') {
      throw new Error('Browser storage is not available.');
    }

    function read() {
      const serialized = storage.getItem(STORAGE_KEY);
      if (serialized === null) return [];

      let parsed;
      try {
        parsed = JSON.parse(serialized);
      } catch {
        throw new Error('Saved scenario data is unreadable. Clear this site’s saved data to reset it.');
      }
      if (!Array.isArray(parsed) || parsed.length > MAX_SCENARIOS) {
        throw new Error('Saved scenario data is invalid. Clear this site’s saved data to reset it.');
      }

      const names = new Set();
      return parsed.map((entry) => {
        if (!entry || typeof entry !== 'object') {
          throw new Error('Saved scenario data is invalid. Clear this site’s saved data to reset it.');
        }
        const name = validateName(entry.name);
        const normalizedName = name.toLowerCase();
        if (names.has(normalizedName)) {
          throw new Error('Saved scenario data contains duplicate names. Clear this site’s saved data to reset it.');
        }
        names.add(normalizedName);
        const parameters = validateParameters(entry.rain, entry.temp);
        return { name, ...parameters };
      });
    }

    function write(scenarios) {
      storage.setItem(STORAGE_KEY, JSON.stringify(scenarios));
      return scenarios.map((scenario) => ({ ...scenario }));
    }

    return Object.freeze({
      list: read,
      save(name, rain, temp) {
        const scenarioName = validateName(name);
        const parameters = validateParameters(rain, temp);
        const scenarios = read();
        if (scenarios.some((scenario) => scenario.name.toLowerCase() === scenarioName.toLowerCase())) {
          throw new Error('A saved scenario already uses that name.');
        }
        if (scenarios.length >= MAX_SCENARIOS) {
          throw new Error(`You can save up to ${MAX_SCENARIOS} scenarios. Remove one before saving another.`);
        }
        return write([{ name: scenarioName, ...parameters }, ...scenarios]);
      },
      remove(name) {
        const scenarioName = validateName(name);
        const scenarios = read();
        const remaining = scenarios.filter((scenario) => scenario.name.toLowerCase() !== scenarioName.toLowerCase());
        if (remaining.length === scenarios.length) throw new Error('That saved scenario no longer exists.');
        return write(remaining);
      },
    });
  }

  window.BhuDarpanScenarioStore = Object.freeze({ createScenarioStore, maxScenarios: MAX_SCENARIOS });
})();
