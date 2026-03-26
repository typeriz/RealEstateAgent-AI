'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { usePathname } from 'next/navigation';

import { useAuth } from './auth/AuthProvider';
import ThemeToggle from './ThemeToggle';
import styles from './Navigation.module.css';

const navItems = [
  { href: '/command-center', label: 'Command Center', description: 'Assistant home', icon: <path d="M4.5 10.5 12 4l7.5 6.5V19H14v-5H10v5H4.5z" /> },
  { href: '/dashboard', label: 'Dashboard', description: 'Daily priorities', icon: <path d="M5 5h5v6H5zm9 0h5v10h-5zM5 15h5v4H5zm9-2h5v6h-5z" /> },
  { href: '/workspace', label: 'Listings', description: 'Inventory workspace', icon: <path d="M6 5.5h12v13H6zM9 9h6M9 12.5h6M9 16h4" /> },
  { href: '/calendar', label: 'Calendar', description: 'System schedule', icon: <path d="M7 4.5v3M17 4.5v3M5.5 8h13M6 6.5h12a1.5 1.5 0 0 1 1.5 1.5v10A1.5 1.5 0 0 1 18 19.5H6A1.5 1.5 0 0 1 4.5 18V8A1.5 1.5 0 0 1 6 6.5Zm2.5 4h3v3h-3z" /> },
  { href: '/mail', label: 'Mail', description: 'Inbox console', icon: <path d="M4.5 7.5h15v9h-15zM5.5 8.5 12 13l6.5-4.5" /> },
  { href: '/finance', label: 'Finance', description: 'Mortgage workspace', icon: <path d="M5 18h14M7.5 15V9m4.5 6V6m4.5 9v-4M6 6h12M12 4.5v13" /> },
  { href: '/leads', label: 'Leads', description: 'CRM follow-up', icon: <path d="M12 12a3.5 3.5 0 1 0-3.5-3.5A3.5 3.5 0 0 0 12 12Zm-5.5 7v-1.5A4.5 4.5 0 0 1 11 13h2a4.5 4.5 0 0 1 4.5 4.5V19" /> },
  { href: '/pipeline', label: 'Pipeline', description: 'Deals in motion', icon: <path d="M5 16V8h4v8zm5 0V5h4v11zm5 0v-6h4v6z" /> },
  { href: '/tasks', label: 'Tasks', description: 'Due and overdue', icon: <path d="M8 7h10M8 12h10M8 17h6M4.5 7h.01M4.5 12h.01M4.5 17h.01" /> },
  { href: '/billing', label: 'Billing', description: 'Plans and usage', icon: <path d="M5 8.5h14M7 5.5h10A1.5 1.5 0 0 1 18.5 7v10A1.5 1.5 0 0 1 17 18.5H7A1.5 1.5 0 0 1 5.5 17V7A1.5 1.5 0 0 1 7 5.5Zm7 7h2.5M8.5 12.5H11" /> },
  { href: '/notifications', label: 'Alerts', description: 'Watch signals', icon: <path d="M12 20a2.2 2.2 0 0 0 2-1.3h-4A2.2 2.2 0 0 0 12 20Zm5.5-3H6.5l1.3-1.8v-3.6a4.2 4.2 0 1 1 8.4 0v3.6z" /> },
  { href: '/automation', label: 'Rules', description: 'Automation center', icon: <path d="M12 3.5 14.2 6l3-.2.8 2.8 2.6 1.1-1.1 2.5 1.1 2.6-2.6 1.1-.8 2.8-3-.2-2.2 2.5-2.2-2.5-3 .2-.8-2.8-2.6-1.1 1.1-2.6-1.1-2.5L6 8.6l.8-2.8 3 .2L12 3.5Zm0 5.2a3.3 3.3 0 1 0 0 6.6 3.3 3.3 0 0 0 0-6.6Z" /> },
  { href: '/team', label: 'Team', description: 'Broker control', icon: <path d="M8 11a2.5 2.5 0 1 0-2.5-2.5A2.5 2.5 0 0 0 8 11Zm8 0a2.5 2.5 0 1 0-2.5-2.5A2.5 2.5 0 0 0 16 11ZM3.5 18.5v-1A3.5 3.5 0 0 1 7 14h2a3.5 3.5 0 0 1 3.5 3.5v1m1-1a3.5 3.5 0 0 1 3.5-3.5h1a3.5 3.5 0 0 1 3.5 3.5v1" /> },
  { href: '/mls', label: 'MLS', description: 'External inventory', icon: <path d="M4.5 18V8l7.5-3 7.5 3v10M8 12h8M8 16h4M10 8.5h4" /> },
];

export default function Navigation() {
  const pathname = usePathname();
  const { user, logout } = useAuth();
  const profileRef = useRef<HTMLDivElement | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const visibleNavItems = navItems.filter((item) => item.href !== '/team' || user?.role !== 'agent');
  const initials = ((user?.full_name || user?.username || 'U').split(/\s+/).map((part) => part[0]).join('').slice(0, 2) || 'U').toUpperCase();
  const roleLabel = user?.role === 'admin' ? 'Broker Admin' : user?.role === 'broker' ? 'Broker' : user?.role === 'team_lead' ? 'Team Lead' : 'Agent';

  useEffect(() => {
    setProfileOpen(false);
  }, [pathname]);

  useEffect(() => {
    function handlePointerDown(event: MouseEvent) {
      if (!profileRef.current?.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setProfileOpen(false);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
    };
  }, []);

  return (
    <aside className={styles.shell}>
      <div className={styles.rail}>
        <div className={styles.brand} aria-hidden="true">
          <svg viewBox="0 0 24 24">
            <path d="m12 3 1.7 2.3 2.9-.3.8 2.8 2.7 1-1 2.7 1 2.7-2.7 1-.8 2.8-2.9-.3L12 21l-1.7-2.3-2.9.3-.8-2.8-2.7-1 1-2.7-1-2.7 2.7-1 .8-2.8 2.9.3L12 3Zm0 5.5A3.5 3.5 0 1 0 12 15.5 3.5 3.5 0 1 0 12 8.5Z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
          </svg>
        </div>

        {visibleNavItems.map((item) => (
          <div key={item.href} className={styles.itemWrap}>
            <Link
              href={item.href}
              aria-label={item.label}
              title={item.label}
              className={`${styles.button} ${pathname === item.href || (item.href !== '/' && pathname.startsWith(item.href)) ? styles.buttonActive : ''}`}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                {item.icon}
              </svg>
            </Link>
            <div className={styles.flyout} aria-hidden="true">
              <div className={styles.flyoutTitle}>{item.label}</div>
              <div className={styles.flyoutText}>{item.description}</div>
            </div>
          </div>
        ))}

        <div className={styles.spacer} />
        {user ? (
          <div ref={profileRef} className={styles.profileWrap}>
            <button
              type="button"
              className={`${styles.profileButton} ${profileOpen ? styles.profileButtonActive : ''}`}
              aria-label="Open profile"
              aria-expanded={profileOpen}
              onClick={() => setProfileOpen((current) => !current)}
            >
              <span className={styles.profileAvatar}>{initials}</span>
            </button>
            <div className={`${styles.flyout} ${styles.profileFlyout} ${profileOpen ? styles.flyoutVisible : ''}`}>
              <div className={styles.profileHeader}>
                <div className={styles.profileAvatarLarge}>{initials}</div>
                <div>
                  <div className={styles.flyoutTitle}>{user.full_name || user.username}</div>
                  <div className={styles.flyoutText}>{user.email}</div>
                </div>
              </div>
              <div className={styles.profileMeta}>
                <span>{roleLabel}</span>
                <span>{user.team_name || 'No team'}</span>
              </div>
              <button
                type="button"
                className={styles.logoutButton}
                onClick={() => {
                  setProfileOpen(false);
                  void logout();
                }}
              >
                Logout
              </button>
            </div>
          </div>
        ) : null}
        <div className={styles.themeSlot}>
          <ThemeToggle />
        </div>
      </div>
    </aside>
  );
}
