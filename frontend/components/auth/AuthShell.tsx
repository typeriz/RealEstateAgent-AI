'use client';

import { usePathname } from 'next/navigation';

import Navigation from '../Navigation';
import AssistantShell from '../assistant/AssistantShell';
import SystemChrome from '../SystemChrome';
import WorkflowOverlay from '../system/WorkflowOverlay';
import { useAuth } from './AuthProvider';

import styles from '@/app/layout.module.css';

export default function AuthShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { loading, isAuthenticated } = useAuth();
  const isPublic = pathname === '/login' || pathname.startsWith('/invite/') || pathname.startsWith('/walkthroughs/tour/');

  if (loading && !isPublic) {
    return <div className={styles.frame} aria-live="polite">Loading session…</div>;
  }

  if (isPublic) {
    return <>{children}</>;
  }

  if (!isAuthenticated) {
    return <div className={styles.frame} aria-live="polite">Redirecting to login…</div>;
  }

  return (
    <>
      <Navigation />
      <div className={styles.frame}>
        <SystemChrome />
        {children}
      </div>
      <WorkflowOverlay />
      <AssistantShell />
    </>
  );
}
