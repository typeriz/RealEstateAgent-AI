'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { isAgentMode, isSingleUserMode } from '@/lib/productMode';
import styles from './Navigation.module.css';

const navItems = [
  { href: '/command-center', label: 'Assistant', description: 'Agent copilot', icon: <path d="M4.5 10.5 12 4l7.5 6.5V19H14v-5H10v5H4.5z" /> },
  { href: '/dashboard', label: 'Today', description: 'Daily priorities', icon: <path d="M5 5h5v6H5zm9 0h5v10h-5zM5 15h5v4H5zm9-2h5v6h-5z" /> },
  { href: '/transactions', label: 'Transactions', description: 'Coordinator monitor', icon: <path d="M5 6.5h14M5 12h14M5 17.5h8m4-10v10m4-6v6" /> },
  { href: '/workspace', label: 'Workspace', description: 'Personal workbench', icon: <path d="M6 5.5h12v13H6zM9 9h6M9 12.5h6M9 16h4" /> },
  { href: '/calendar', label: 'Calendar', description: 'System schedule', icon: <path d="M7 4.5v3M17 4.5v3M5.5 8h13M6 6.5h12a1.5 1.5 0 0 1 1.5 1.5v10A1.5 1.5 0 0 1 18 19.5H6A1.5 1.5 0 0 1 4.5 18V8A1.5 1.5 0 0 1 6 6.5Zm2.5 4h3v3h-3z" /> },
  { href: '/mail', label: 'Mail', description: 'Inbox console', icon: <path d="M4.5 7.5h15v9h-15zM5.5 8.5 12 13l6.5-4.5" /> },
  { href: '/downloads', label: 'Downloads', description: 'Managed file shelf', icon: <path d="M6 18.5h12M12 4.5v9m0 0 3.5-3.5M12 13.5 8.5 10M5.5 18.5v-2.25A1.75 1.75 0 0 1 7.25 14.5h9.5a1.75 1.75 0 0 1 1.75 1.75v2.25" /> },
  { href: '/finance', label: 'Finance', description: 'Mortgage workspace', icon: <path d="M5 18h14M7.5 15V9m4.5 6V6m4.5 9v-4M6 6h12M12 4.5v13" /> },
  { href: '/leads', label: 'Leads', description: 'CRM follow-up', icon: <path d="M12 12a3.5 3.5 0 1 0-3.5-3.5A3.5 3.5 0 0 0 12 12Zm-5.5 7v-1.5A4.5 4.5 0 0 1 11 13h2a4.5 4.5 0 0 1 4.5 4.5V19" /> },
  { href: '/leads/studio', label: 'Lead Studio', description: 'Drafting studio', icon: <path d="M6 18.5h12M7.5 5.5h9a1.5 1.5 0 0 1 1.5 1.5v10a1.5 1.5 0 0 1-1.5 1.5h-9A1.5 1.5 0 0 1 6 17V7a1.5 1.5 0 0 1 1.5-1.5Zm2.5 3h5M10 11h5M10 14.5h3" /> },
  { href: '/address-book', label: 'Address Book', description: 'Contact directory', icon: <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20M4 4.5A2.5 2.5 0 0 1 6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5z" /> },
  { href: '/pipeline', label: 'Pipeline', description: 'Deals in motion', icon: <path d="M5 16V8h4v8zm5 0V5h4v11zm5 0v-6h4v6z" /> },
  { href: '/tasks', label: 'Tasks', description: 'Due and overdue', icon: <path d="M8 7h10M8 12h10M8 17h6M4.5 7h.01M4.5 12h.01M4.5 17h.01" /> },
  { href: '/billing', label: 'Billing', description: 'Plans and usage', icon: <path d="M5 8.5h14M7 5.5h10A1.5 1.5 0 0 1 18.5 7v10A1.5 1.5 0 0 1 17 18.5H7A1.5 1.5 0 0 1 5.5 17V7A1.5 1.5 0 0 1 7 5.5Zm7 7h2.5M8.5 12.5H11" /> },
  { href: '/notifications', label: 'Alerts', description: 'Watch signals', icon: <path d="M12 20a2.2 2.2 0 0 0 2-1.3h-4A2.2 2.2 0 0 0 12 20Zm5.5-3H6.5l1.3-1.8v-3.6a4.2 4.2 0 1 1 8.4 0v3.6z" /> },
  { href: '/automation', label: 'Rules', description: 'Automation center', icon: <path d="M12 3.5 14.2 6l3-.2.8 2.8 2.6 1.1-1.1 2.5 1.1 2.6-2.6 1.1-.8 2.8-3-.2-2.2 2.5-2.2-2.5-3 .2-.8-2.8-2.6-1.1 1.1-2.6-1.1-2.5L6 8.6l.8-2.8 3 .2L12 3.5Zm0 5.2a3.3 3.3 0 1 0 0 6.6 3.3 3.3 0 0 0 0-6.6Z" /> },
  { href: '/team', label: 'Team', description: 'Broker control', icon: <path d="M8 11a2.5 2.5 0 1 0-2.5-2.5A2.5 2.5 0 0 0 8 11Zm8 0a2.5 2.5 0 1 0-2.5-2.5A2.5 2.5 0 0 0 16 11ZM3.5 18.5v-1A3.5 3.5 0 0 1 7 14h2a3.5 3.5 0 0 1 3.5 3.5v1m1-1a3.5 3.5 0 0 1 3.5-3.5h1a3.5 3.5 0 0 1 3.5 3.5v1" /> },
  { href: '/mls', label: 'MLS', description: 'External inventory', icon: <path d="M4.5 18V8l7.5-3 7.5 3v10M8 12h8M8 16h4M10 8.5h4" /> },
];

const mobilePrimaryHrefs = ['/command-center', '/dashboard', '/workspace', '/leads', '/tasks'];
const agentHiddenHrefs = new Set(['/automation', '/team']);

function isActivePath(currentPath: string, href: string) {
  return currentPath === href || (href !== '/' && currentPath.startsWith(href));
}

const navSpring = {
  type: 'spring',
  stiffness: 320,
  damping: 28,
  mass: 0.82,
} as const;

export default function Navigation() {
  const pathname = usePathname();
  const hideBrokerageRoutes = isAgentMode() || isSingleUserMode();
  const visibleNavItems = hideBrokerageRoutes ? navItems.filter((item) => !agentHiddenHrefs.has(item.href)) : navItems;
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const shellRef = useRef<HTMLElement | null>(null);

  const mobilePrimaryItems = useMemo(
    () => visibleNavItems.filter((item) => mobilePrimaryHrefs.includes(item.href)),
    [visibleNavItems],
  );
  const overflowItems = useMemo(
    () => visibleNavItems.filter((item) => !mobilePrimaryHrefs.includes(item.href)),
    [visibleNavItems],
  );
  const activeOverflowItem = overflowItems.find((item) => isActivePath(pathname, item.href));

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;

    function handlePointerDown(event: MouseEvent) {
      if (!shellRef.current?.contains(event.target as Node)) {
        setMobileMenuOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMobileMenuOpen(false);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [mobileMenuOpen]);


  return (
    <aside ref={shellRef} className={styles.shell}>
      <div className={styles.rail}>
        <LayoutGroup id="desktop-nav">
          {visibleNavItems.map((item) => {
            const active = isActivePath(pathname, item.href);

            return (
              <div key={item.href} className={styles.itemWrap}>
                <Link
                  href={item.href}
                  aria-label={item.label}
                  title={item.label}
                  className={`${styles.button} ${active ? styles.buttonActive : ''}`}
                  data-active={active ? 'true' : 'false'}
                >
                  {active ? (
                    <motion.span
                      layoutId="desktop-nav-active"
                      className={styles.buttonActiveChrome}
                      transition={navSpring}
                    />
                  ) : null}
                  <span className={styles.buttonInner}>
                    <span className={styles.navIcon} aria-hidden="true">
                      <svg viewBox="0 0 24 24">
                        {item.icon}
                      </svg>
                    </span>
                    <span className={styles.buttonLabel}>{item.label}</span>
                  </span>
                </Link>
                <div className={styles.flyout} aria-hidden="true">
                  <div className={styles.flyoutTitle}>{item.label}</div>
                  <div className={styles.flyoutText}>{item.description}</div>
                </div>
              </div>
            );
          })}
        </LayoutGroup>

      </div>

      <div className={styles.mobileRail} role="navigation" aria-label="Primary navigation">
        <LayoutGroup id="mobile-nav">
          {mobilePrimaryItems.map((item) => {
            const active = isActivePath(pathname, item.href);

            return (
              <Link
                key={item.href}
                href={item.href}
                aria-label={item.label}
                title={item.label}
                className={`${styles.mobileButton} ${active ? styles.mobileButtonActive : ''}`}
                data-active={active ? 'true' : 'false'}
              >
                {active ? (
                  <motion.span
                    layoutId="mobile-nav-active"
                    className={styles.mobileButtonActiveChrome}
                    transition={navSpring}
                  />
                ) : null}
                <span className={styles.mobileButtonInner}>
                  <svg viewBox="0 0 24 24" aria-hidden="true">
                    {item.icon}
                  </svg>
                </span>
              </Link>
            );
          })}
        </LayoutGroup>

        <button
          type="button"
          aria-label="Open more navigation"
          aria-expanded={mobileMenuOpen}
          className={`${styles.mobileButton} ${mobileMenuOpen || activeOverflowItem ? styles.mobileButtonActive : ''}`}
          onClick={() => setMobileMenuOpen((current) => !current)}
        >
          {mobileMenuOpen || activeOverflowItem ? (
            <motion.span
              layoutId="mobile-nav-active"
              className={styles.mobileButtonActiveChrome}
              transition={navSpring}
            />
          ) : null}
          <span className={styles.mobileButtonInner}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M5 12h.01M12 12h.01M19 12h.01" />
            </svg>
          </span>
        </button>
      </div>

      <AnimatePresence>
        {mobileMenuOpen ? (
          <motion.div
            className={styles.mobileMenu}
            initial={{ opacity: 0, y: 14, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.98 }}
            transition={navSpring}
          >
            <div className={styles.mobileMenuHeader}>
              <div>
                <div className={styles.mobileMenuEyebrow}>More</div>
                <div className={styles.mobileMenuTitle}>All destinations</div>
              </div>
              <button
                type="button"
                className={styles.mobileMenuClose}
                aria-label="Close more navigation"
                onClick={() => setMobileMenuOpen(false)}
              >
                Close
              </button>
            </div>

            <div className={styles.mobileMenuGrid}>
              {overflowItems.map((item, index) => {
                const active = isActivePath(pathname, item.href);

                return (
                  <motion.div
                    key={item.href}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: 8 }}
                    transition={{ ...navSpring, delay: index * 0.018 }}
                  >
                    <Link
                      href={item.href}
                      className={`${styles.mobileMenuItem} ${active ? styles.mobileMenuItemActive : ''}`}
                    >
                      <svg viewBox="0 0 24 24" aria-hidden="true">
                        {item.icon}
                      </svg>
                      <span>
                        <strong>{item.label}</strong>
                        <small>{item.description}</small>
                      </span>
                    </Link>
                  </motion.div>
                );
              })}
            </div>
          </motion.div>
        ) : null}
      </AnimatePresence>
    </aside>
  );
}
