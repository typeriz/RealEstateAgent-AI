export type ProductMode = 'agent' | 'broker';

export const PRODUCT_MODE: ProductMode = 'agent';
export const SINGLE_USER_MODE = process.env.NEXT_PUBLIC_SINGLE_USER_MODE !== 'false';

export function isSingleUserMode() {
  return SINGLE_USER_MODE;
}

export function isAgentMode() {
  return PRODUCT_MODE === 'agent';
}

export function isBrokerMode() {
  return PRODUCT_MODE === 'broker';
}
