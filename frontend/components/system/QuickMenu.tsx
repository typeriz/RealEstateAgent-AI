'use client';

import { useEffect, useId, useRef } from 'react';
import { useRouter } from 'next/navigation';

import { dispatchAssistantWorkflow } from '@/lib/assistantWorkflow';
import { recordRecentAction } from './systemMemory';

import styles from './QuickMenu.module.css';
import type { SystemRouteItem } from './systemRoutes';

type Props = {
  open: boolean;
  onClose: () => void;
  title: string;
  items: SystemRouteItem[];
};

export default function QuickMenu({ open, onClose, title, items }: Props) {
  const router = useRouter();
  const panelRef = useRef<HTMLElement | null>(null);
  const titleId = useId();

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        onClose();
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    requestAnimationFrame(() => panelRef.current?.focus());
    return () => previousFocus?.focus();
  }, [open]);

  if (!open) return null;

  function launchItem(item: SystemRouteItem) {
    if (item.assistantPrompt) {
      recordRecentAction({ label: item.label, description: item.description, route: item.route, assistantPrompt: item.assistantPrompt }, 'action');
      window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: item.assistantPrompt } }));
      onClose();
      return;
    }
    if (item.workflow) {
      recordRecentAction({ label: item.label, description: item.description, route: item.route, workflow: item.workflow }, 'action');
      dispatchAssistantWorkflow(item.workflow);
      onClose();
      return;
    }
    recordRecentAction({ label: item.label, description: item.description, route: item.route }, 'action');
    switch (item.route) {
      case 'action://assistant':
        window.dispatchEvent(new CustomEvent('assistant:set-context', { detail: { open: true, prompt: item.description } }));
        break;
      case 'action://open-palette':
        window.dispatchEvent(new CustomEvent('system:open-palette'));
        break;
      case 'action://create-menu':
        window.dispatchEvent(new CustomEvent('system:open-create'));
        break;
      case 'action://recent-actions':
        window.dispatchEvent(new CustomEvent('system:open-recent'));
        break;
      case 'action://pinned-records':
        window.dispatchEvent(new CustomEvent('system:open-pinned'));
        break;
      case 'action://toggle-pin-current':
        window.dispatchEvent(new CustomEvent('system:toggle-pin-current'));
        break;
      default:
        router.push(item.route);
    }
    onClose();
  }

  return (
    <div className={styles.backdrop} onClick={onClose}>
      <section
        ref={panelRef}
        className={styles.panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
      >
        <div className={styles.header}>
          <div className={styles.headerText}>
            <div className={styles.kicker}>{title}</div>
            <h2 id={titleId}>Choose a destination</h2>
          </div>
          <button
            type="button"
            className={styles.closeButton}
            onClick={onClose}
            aria-label={`Close ${title}`}
          >
            <span aria-hidden="true">&times;</span>
          </button>
        </div>

        <div className={styles.grid}>
          {items.length ? items.map((item) => (
            <button
              key={`${item.route}-${item.label}`}
              type="button"
              className={styles.card}
              onClick={() => launchItem(item)}
            >
              <strong>{item.label}</strong>
              <span>{item.description}</span>
              <div className={styles.metaRow}>
                {item.meta ? <em>{item.meta}</em> : null}
                {item.shortcut ? <em>{item.shortcut}</em> : null}
              </div>
            </button>
          )) : (
            <div className={styles.empty}>
              <strong>{title === 'Pinned Records' ? 'No pinned records yet.' : 'No items available.'}</strong>
              <span>{title === 'Pinned Records' ? 'Pin a route from the shell to keep it here.' : 'Try another shortcut or open the command palette.'}</span>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
