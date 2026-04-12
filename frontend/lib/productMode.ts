export type ProductMode = 'agent' | 'broker';

export const PRODUCT_MODE: ProductMode = 'agent';

export function isAgentMode() {
  return PRODUCT_MODE === 'agent';
}

export function isBrokerMode() {
  return PRODUCT_MODE === 'broker';
}
