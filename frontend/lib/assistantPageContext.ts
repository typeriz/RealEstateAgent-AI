import type { AssistantContext, AssistantPageContext, AssistantPagePanel, AssistantPageSelectedEntity } from '@/types/dashboard';

type AssistantPageContextBuilder = () => Partial<AssistantPageContext> | null | undefined;

declare global {
  interface Window {
    __assistantPageContextBuilder?: AssistantPageContextBuilder | null;
  }
}

function normalizeText(value: string | null | undefined): string {
  return String(value || '').replace(/\s+/g, ' ').trim();
}

function uniqueStrings(values: Array<string | null | undefined>, limit = 10): string[] {
  const seen = new Set<string>();
  const output: string[] = [];
  for (const value of values) {
    const normalized = normalizeText(value);
    if (!normalized || seen.has(normalized)) continue;
    seen.add(normalized);
    output.push(normalized);
    if (output.length >= limit) break;
  }
  return output;
}

function isVisible(element: Element | null): element is HTMLElement {
  if (!(element instanceof HTMLElement)) return false;
  const style = window.getComputedStyle(element);
  if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) {
    return false;
  }
  const rect = element.getBoundingClientRect();
  return rect.width > 0 && rect.height > 0;
}

function routePageKey(route?: string | null): string {
  const normalized = normalizeText(route);
  if (!normalized || normalized === '/') return 'home';
  return normalized.replace(/^\//, '').replace(/[/?=&]+/g, '-').replace(/-+/g, '-');
}

function routeTitle(route?: string | null): string {
  const normalized = normalizeText(route);
  if (!normalized || normalized === '/') return 'Current page';
  return normalized
    .split('?')[0]
    .split('/')
    .filter(Boolean)
    .map((segment) => segment.replace(/[-_]+/g, ' ').replace(/\b\w/g, (value) => value.toUpperCase()))
    .join(' / ');
}

function normalizePanel(panel: Partial<AssistantPagePanel> | null | undefined, index: number): AssistantPagePanel | null {
  if (!panel) return null;
  const title = normalizeText(panel.title);
  if (!title) return null;
  return {
    id: normalizeText(panel.id) || `panel-${index + 1}`,
    title,
    summary: normalizeText(panel.summary) || null,
    items: uniqueStrings(panel.items || [], 6),
    status: normalizeText(panel.status) || null,
  };
}

function normalizeEntity(entity: Partial<AssistantPageSelectedEntity> | null | undefined): AssistantPageSelectedEntity | null {
  if (!entity) return null;
  const type = normalizeText(entity.type);
  const label = normalizeText(entity.label);
  if (!type || !label) return null;
  return {
    type,
    id: entity.id ?? null,
    label,
    route: normalizeText(entity.route) || null,
    status: normalizeText(entity.status) || null,
    meta: uniqueStrings(entity.meta || [], 4),
  };
}

function captureVisiblePageFallback(route?: string | null): Partial<AssistantPageContext> {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return {};
  }

  const root = document.querySelector('main') || document.querySelector('[data-assistant-page-root]') || document.body;
  const headingNodes = Array.from(root.querySelectorAll('h1, h2, h3'));
  const headings = uniqueStrings(
    headingNodes.filter(isVisible).map((element) => element.textContent),
    8,
  );

  const visibleActions = uniqueStrings(
    Array.from(root.querySelectorAll('button, a[role="button"], [data-assistant-action], input[type="submit"]'))
      .filter(isVisible)
      .map((element) => element.textContent || element.getAttribute('aria-label') || element.getAttribute('value')),
    10,
  );

  const visibleText = uniqueStrings(
    Array.from(root.querySelectorAll('h1, h2, h3, h4, label, strong, p, li, [aria-selected="true"], [data-selected="true"]'))
      .filter(isVisible)
      .map((element) => element.textContent),
    18,
  );

  const selectedPanels = Array.from(root.querySelectorAll('[aria-selected="true"], [data-selected="true"], [data-active="true"]'))
    .filter(isVisible)
    .map((element, index) => normalizePanel({
      id: `selected-${index + 1}`,
      title: normalizeText(element.getAttribute('aria-label') || element.textContent),
      summary: normalizeText(element.getAttribute('data-description')),
    }, index))
    .filter((item): item is AssistantPagePanel => Boolean(item));

  return {
    page_key: routePageKey(route),
    page_title: headings[0] || routeTitle(route) || 'Current page',
    page_summary: headings[1] || null,
    panels: selectedPanels.slice(0, 4),
    visible_actions: visibleActions,
    visible_text: visibleText,
    route_hints: uniqueStrings([route, routeTitle(route)], 4),
  };
}

function mergePageContexts(route: string | null | undefined, structured?: Partial<AssistantPageContext> | null, fallback?: Partial<AssistantPageContext> | null): AssistantPageContext {
  const normalizedPanels = [
    ...((structured?.panels || []).map(normalizePanel).filter((item): item is AssistantPagePanel => Boolean(item))),
    ...((fallback?.panels || []).map(normalizePanel).filter((item): item is AssistantPagePanel => Boolean(item))),
  ];
  const mergedPanels: AssistantPagePanel[] = [];
  const seenPanels = new Set<string>();
  for (const panel of normalizedPanels) {
    const key = `${panel.id}:${panel.title}`;
    if (seenPanels.has(key)) continue;
    seenPanels.add(key);
    mergedPanels.push(panel);
    if (mergedPanels.length >= 6) break;
  }

  const mergedEntities = [
    ...((structured?.selected_entities || []).map(normalizeEntity).filter((item): item is AssistantPageSelectedEntity => Boolean(item))),
    ...((fallback?.selected_entities || []).map(normalizeEntity).filter((item): item is AssistantPageSelectedEntity => Boolean(item))),
  ];
  const selectedEntities: AssistantPageSelectedEntity[] = [];
  const seenEntities = new Set<string>();
  for (const entity of mergedEntities) {
    const key = `${entity.type}:${entity.id ?? entity.label}:${entity.label}`;
    if (seenEntities.has(key)) continue;
    seenEntities.add(key);
    selectedEntities.push(entity);
    if (selectedEntities.length >= 4) break;
  }

  return {
    page_key: normalizeText(structured?.page_key) || normalizeText(fallback?.page_key) || routePageKey(route),
    page_title: normalizeText(structured?.page_title) || normalizeText(fallback?.page_title) || routeTitle(route) || 'Current page',
    page_summary: normalizeText(structured?.page_summary) || normalizeText(fallback?.page_summary) || null,
    selected_entities: selectedEntities,
    panels: mergedPanels,
    visible_actions: uniqueStrings([...(structured?.visible_actions || []), ...(fallback?.visible_actions || [])], 10),
    visible_text: uniqueStrings([...(structured?.visible_text || []), ...(fallback?.visible_text || [])], 18),
    route_hints: uniqueStrings([...(structured?.route_hints || []), ...(fallback?.route_hints || []), route], 8),
  };
}

export function registerAssistantPageContext(builder: AssistantPageContextBuilder): () => void {
  if (typeof window === 'undefined') {
    return () => undefined;
  }
  window.__assistantPageContextBuilder = builder;
  return () => {
    if (window.__assistantPageContextBuilder === builder) {
      window.__assistantPageContextBuilder = null;
    }
  };
}

export function captureAssistantContext(baseContext: Partial<AssistantContext> = {}): AssistantContext {
  const route = normalizeText(baseContext.route) || (typeof window !== 'undefined' ? window.location.pathname : '') || null;
  const structured = typeof window !== 'undefined' && typeof window.__assistantPageContextBuilder === 'function'
    ? window.__assistantPageContextBuilder() || {}
    : {};
  const fallback = captureVisiblePageFallback(route);

  return {
    route,
    entity_type: baseContext.entity_type || null,
    entity_id: typeof baseContext.entity_id === 'number' ? baseContext.entity_id : null,
    page_context: mergePageContexts(route, (baseContext.page_context || structured) as Partial<AssistantPageContext>, fallback),
  };
}
