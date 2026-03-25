'use client';

import { useRouter } from 'next/navigation';
import { useEffect, useMemo, useState } from 'react';

import NotificationItem from '@/components/ui/NotificationItem';
import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson } from '@/lib/api';
import type { Notification } from '@/types/dashboard';

import styles from './page.module.css';

export default function NotificationsPage() {
  const router = useRouter();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [busyId, setBusyId] = useState<string | null>(null);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  async function loadNotifications() {
    const data = await fetchJson<Notification[]>('/notifications');
    setNotifications(data);
  }

  useEffect(() => {
    loadNotifications().catch((err: Error) => notifyError(err.message));
  }, []);

  const unread = useMemo(() => notifications.filter((item) => !item.read), [notifications]);
  const read = useMemo(() => notifications.filter((item) => item.read), [notifications]);

  async function markRead(notification: Notification) {
    setBusyId(notification.id);
    try {
      await sendJson(`/notifications/${notification.id}/read`, {});
      await loadNotifications();
      notifySuccess(`Marked ${notification.title} as read.`);
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to update notification.');
    } finally {
      setBusyId(null);
    }
  }

  async function openNotification(notification: Notification) {
    setBusyId(notification.id);
    try {
      if (!notification.read) {
        await sendJson(`/notifications/${notification.id}/read`, {});
      }
      if (notification.action_path) {
        router.push(notification.action_path);
        return;
      }
      await loadNotifications();
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to open notification.');
    } finally {
      setBusyId(null);
    }
  }

  async function dismiss(notification: Notification) {
    setBusyId(notification.id);
    try {
      await sendJson(`/notifications/${notification.id}/dismiss`, {});
      await loadNotifications();
      notifySuccess(`Dismissed ${notification.title}.`);
    } catch (err) {
      notifyError(err instanceof Error ? err.message : 'Unable to dismiss notification.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Notifications</div>
          <h1 className={styles.title}>Keep the meaningful alerts visible and clear the noise deliberately.</h1>
          <p className={styles.subtitle}>Unread alerts stay on top. Mark them read when reviewed, dismiss them when the workflow is handled.</p>
        </div>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Unread</h2>
            <span>{unread.length} active</span>
          </div>
          <div className={styles.list}>
            {unread.map((notification) => (
              <NotificationItem
                key={notification.id}
                notification={notification}
                actionLabel={notification.action_path ? 'Open' : 'Mark Read'}
                secondaryActionLabel={notification.action_path ? 'Mark Read' : undefined}
                disabled={busyId !== null}
                onAction={() => (notification.action_path ? openNotification(notification) : markRead(notification))}
                onSecondaryAction={notification.action_path ? () => markRead(notification) : undefined}
              />
            ))}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <h2>Reviewed</h2>
            <span>{read.length} ready to dismiss</span>
          </div>
          <div className={styles.list}>
            {read.map((notification) => (
              <NotificationItem
                key={notification.id}
                notification={notification}
                actionLabel={notification.action_path ? 'Open' : 'Dismiss'}
                secondaryActionLabel={notification.action_path ? 'Dismiss' : undefined}
                disabled={busyId !== null}
                onAction={() => (notification.action_path ? openNotification(notification) : dismiss(notification))}
                onSecondaryAction={notification.action_path ? () => dismiss(notification) : undefined}
              />
            ))}
          </div>
        </section>
      </section>
    </main>
  );
}
