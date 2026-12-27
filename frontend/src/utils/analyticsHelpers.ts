export function formatParameterName(paramName: string): string {
  if (!paramName) return paramName;
  if (paramName === 'Electric Conductivity (I 1/4 S/cm)' || paramName.includes('(I 1/4 S/cm)')) {
    return paramName.replace('(I 1/4 S/cm)', '(µS/cm)');
  }
  if (paramName.includes('(oC)')) {
    return paramName.replace('(oC)', '(°C)');
  }
  return paramName;
}

export function formatPurificationParameterName(paramName: string): string {
  const normalized = formatParameterName(paramName);
  return normalized.replace(/^Electric Conductivity\s*\(/i, 'Electrical Conductivity (');
}

export function formatMeasuredValue(value: number): string {
  if (!Number.isFinite(value)) return '—';
  const normalized = value === 0 ? 0 : value;
  const formatted = new Intl.NumberFormat('en-US', {
    useGrouping: false,
    maximumFractionDigits: 2,
  }).format(normalized);
  return formatted === '-0' ? '0' : formatted;
}

export function getParameterExplanation(paramName: string): string {
  const p = paramName.toLowerCase();
  if (p.includes('ph')) return 'Measures how acidic or alkaline the water is on a 0–14 scale. Values between 6.5 and 8.5 are typical for drinking water.';
  if (p.includes('turbidity')) return 'Measures water cloudiness caused by suspended particles. High turbidity can interfere with disinfection.';
  if (p.includes('total dissolved solids') || p.includes('tds')) return 'Measures the combined concentration of dissolved minerals and salts in water.';
  if (p.includes('conductivity')) return 'Measures how well water conducts electricity, which reflects the total concentration of dissolved ions.';
  if (p.includes('chloride')) return 'A naturally occurring salt ion. Elevated chloride can give water a salty taste and accelerate pipe corrosion.';
  if (p.includes('fluoride')) return 'A mineral that occurs naturally in rocks and groundwater; high levels can affect teeth and bones.';
  if (p.includes('nitrate')) return 'A nitrogen compound often linked to agricultural runoff, fertilizers, or sewage infiltration.';
  if (p.includes('sulphate') || p.includes('sulfate')) return 'A dissolved mineral from rock weathering or industrial discharge that can affect taste at high concentrations.';
  if (p.includes('dissolved oxygen')) return 'Indicates how much oxygen is available in water for fish and aquatic organisms.';
  if (p.includes('hardness')) return 'Measures dissolved calcium and magnesium, which affect scale buildup and soap lathering.';
  if (p.includes('arsenic')) return 'A toxic trace element that can occur naturally in certain aquifers and requires specialized treatment.';
  if (p.includes('iron')) return 'A common groundwater metal that can cause reddish staining and metallic taste at elevated levels.';
  return 'A measured water-quality property from the active dataset. Check its unit and valid observation count before drawing conclusions.';
}

export function describeRelationship(r: number | null, nameA: string, nameB: string): string {
  if (r === null || Number.isNaN(r)) {
    return `Not enough paired measurements exist to compare ${nameA} and ${nameB}.`;
  }
  const absR = Math.abs(r);
  if (absR >= 0.7) {
    return r > 0
      ? `${nameA} and ${nameB} show a strong positive relationship (r = ${r}). Higher values of one tend to occur alongside higher values of the other.`
      : `${nameA} and ${nameB} show a strong negative relationship (r = ${r}). Higher values of one tend to occur alongside lower values of the other.`;
  }
  if (absR >= 0.4) {
    return r > 0
      ? `${nameA} and ${nameB} show a moderate positive relationship (r = ${r}). They tend to rise together, though with noticeable variation.`
      : `${nameA} and ${nameB} show a moderate negative relationship (r = ${r}). As one rises, the other tends to be somewhat lower.`;
  }
  return `${nameA} and ${nameB} show a weak relationship (r = ${r}) in the available observations.`;
}

export const AI_PLAIN_DESCRIPTIONS: Record<string, { whatItDoes: string; howUsed: string }> = {
  forward_chaining: {
    whatItDoes: 'Applies transparent regulatory rules step by step to measured parameters.',
    howUsed: 'Evaluates Drinking Water, Domestic Non-Drinking, Agricultural Irrigation, and Aquatic Life independently.',
  },
  bayesian_network: {
    whatItDoes: 'Estimates probabilities across connected water-quality conditions using core parameters.',
    howUsed: 'Shows likely water conditions when some measurements are observed and others are missing.',
  },
  case_based_reasoning: {
    whatItDoes: 'Finds other monitoring stations in Karnataka with similar water chemistry.',
    howUsed: 'Provides spatial station comparisons (not time-series history, since sampling dates are absent).',
  },
  constraint_satisfaction: {
    whatItDoes: 'Filters purification options against contaminant exceedances and household/community scale rules.',
    howUsed: 'Ensures only compatible, verified treatment methods are recommended without inventing dosages.',
  },
  genetic_algorithm: {
    whatItDoes: 'Optimizes multi-stage treatment combinations when stage costs and removal efficiencies are supplied.',
    howUsed: 'Remains unavailable unless validated engineering cost and efficiency tables are provided.',
  },
  random_forest: {
    whatItDoes: 'Experimental tree-based classifier trained on major-ion chemistry.',
    howUsed: 'Predicts Water Type (Groundwater vs Surface water) for research—not drinking-water safety.',
  },
  k_means: {
    whatItDoes: 'Groups observations with similar overall mineral chemistry.',
    howUsed: 'Exploratory pattern discovery only; cluster membership is not a safe/unsafe water label.',
  },
  xgboost: {
    whatItDoes: 'Experimental gradient-boosted classifier for a specific chemical target.',
    howUsed: 'Predicts elevated Chloride (>250 mg/L) from other ions—not overall water potability.',
  },
};
