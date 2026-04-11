'use client';

import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';

import { dispatchAssistantWorkflow } from '@/lib/assistantWorkflow';
import { recordRecentAction } from './systemMemory';

import styles from './CommandPalette.module.css';
import type { SystemRouteItem } from './systemRoutes';

type Props = {
  open: boolean;
  onClose: () => void;
  routes: SystemRouteItem[];
  recent: SystemRouteItem[];
  pinned: SystemRouteItem[];
  quickActions: SystemRouteItem[];
};

type PaletteSection = {
  title: string;
  items: SystemRouteItem[];
};

function launchItem(item: SystemRouteItem, router: ReturnType<typeof useRouter>) {
  if (item.assistantPrompt) {
    recordRecentAction({ label: item.label, description: item.description, route: item.route, assistantPrompt: item.assistantPrompt }, 'action');
    window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: item.assistantPrompt } }));
    return;
  }
  if (item.workflow) {
    recordRecentAction({ label: item.label, description: item.description, route: item.route, workflow: item.workflow }, 'action');
    dispatchAssistantWorkflow(item.workflow);
    return;
  }
  switch (item.route) {
    case 'action://assistant':
      recordRecentAction({ label: item.label, description: item.description, route: item.route, assistantPrompt: item.description }, 'action');
      window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: item.description } }));
      return;
    case 'action://open-palette':
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      window.dispatchEvent(new CustomEvent('system:open-palette'));
      return;
    case 'action://create-menu':
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      window.dispatchEvent(new CustomEvent('system:open-create'));
      return;
    case 'action://recent-actions':
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      window.dispatchEvent(new CustomEvent('system:open-recent'));
      return;
    case 'action://pinned-records':
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      window.dispatchEvent(new CustomEvent('system:open-pinned'));
      return;
    case 'action://toggle-pin-current':
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      window.dispatchEvent(new CustomEvent('system:toggle-pin-current'));
      return;
    case 'action://create-task':
      recordRecentAction({ label: item.label, description: item.description, route: item.route, workflow: { type: 'task.create' } }, 'action');
      dispatchAssistantWorkflow({ type: 'task.create' });
      return;
    case 'action://create-event':
      recordRecentAction({ label: item.label, description: item.description, route: item.route, workflow: { type: 'calendar.compose' } }, 'action');
      dispatchAssistantWorkflow({ type: 'calendar.compose' });
      return;
    case 'action://create-mail':
      recordRecentAction({ label: item.label, description: item.description, route: item.route, workflow: { type: 'mail.compose' } }, 'action');
      dispatchAssistantWorkflow({ type: 'mail.compose' });
      return;
    default:
      recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
      router.push(item.route);
  }
}

export default function CommandPalette({ open, onClose, routes, recent, pinned, quickActions }: Props) {
  const router = useRouter();
  const [query, setQuery] = useState('');
  const inputRef = useRef<HTMLInputElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    setQuery('');
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    requestAnimationFrame(() => inputRef.current?.focus());
    return () => previousFocus?.focus();
  }, [open]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        onClose();
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const sections = useMemo(() => {
    const dedupe = (items: SystemRouteItem[]) => items.filter((item, index, self) => self.findIndex((entry) => `${entry.route}-${entry.label}` === `${item.route}-${item.label}`) === index);
    const needle = query.trim().toLowerCase();
    const sources: PaletteSection[] = [
      { title: 'Quick Flows', items: quickActions },
      { title: 'Pinned Records', items: pinned },
      { title: 'Recent Actions', items: recent },
      { title: 'Navigation', items: routes },
    ];

    if (!needle) {
      return sources
        .map((section) => ({ ...section, items: dedupe(section.items).slice(0, section.title === 'Quick Flows' ? 5 : 4) }))
        .filter((section) => section.items.length);
    }

    const combined = dedupe([...quickActions, ...pinned, ...recent, ...routes]);
    const filtered = combined.filter((item) => [item.label, item.description, item.route, item.meta ?? ''].join(' ').toLowerCase().includes(needle));
    return [{ title: 'Search Results', items: filtered.slice(0, 10) }];
  }, [query, quickActions, pinned, recent, routes]);

  if (!open) return null;

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <section
        className={styles.panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        onClick={(event) => event.stopPropagation()}
      >
        <div className={styles.header}>
          <div className={styles.headerText}>
            <div className={styles.kicker}>Command Palette</div>
            <h2 id={titleId}>Jump, create, and resume work</h2>
          </div>
          <button
            type="button"
            className={styles.closeButton}
            onClick={onClose}
            aria-label="Close search"
          >
            <span aria-hidden="true">&times;</span>
          </button>
        </div>

        <input
          ref={inputRef}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Search routes, flows, pinned records, or recent actions"
          className={styles.input}
        />

        <div className={styles.sections}>
          {sections.map((section) => (
            <div key={section.title} className={styles.section}>
              <div className={styles.sectionTitle}>{section.title}</div>
              <div className={styles.list}>
                {section.items.length ? section.items.map((item) => (
                  <button
                    key={`${item.route}-${item.label}`}
                    type="button"
                    className={styles.item}
                    onClick={() => {
                      launchItem(item, router);
                      onClose();
                    }}
                  >
                    <div className={styles.itemText}>
                      <strong>{item.label}</strong>
                      <span>{item.description}</span>
                    </div>
                    <div className={styles.metaStack}>
                      {item.meta ? <span className={styles.meta}>{item.meta}</span> : null}
                      {item.shortcut ? <span className={styles.meta}>{item.shortcut}</span> : null}
                    </div>
                  </button>
                )) : <div className={styles.empty}>No matches found.</div>}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
