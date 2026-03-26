'use client';

import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../auth/AuthProvider';
import styles from './UserProfile.module.css';

export default function UserProfile() {
  const { user, logout } = useAuth();
  const profileRef = useRef<HTMLDivElement | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);

  // Generate initials from user name
  const initials = ((user?.full_name || user?.username || 'U')
    .split(/\s+/)
    .map((part) => part[0])
    .join('')
    .slice(0, 2) || 'U')
    .toUpperCase();

  const roleLabel = user?.role === 'admin' 
    ? 'Broker Admin' 
    : user?.role === 'broker' 
      ? 'Broker' 
      : user?.role === 'team_lead' 
        ? 'Team Lead' 
        : 'Agent';

  useEffect(() => {
    function handlePointerDown(event: MouseEvent) {
      if (profileOpen && !profileRef.current?.contains(event.target as Node)) {
        setProfileOpen(false);
      }
    }

    function handleEscape(event: KeyboardEvent) {
      if (event.key === 'Escape' && profileOpen) {
        setProfileOpen(false);
      }
    }

    document.addEventListener('mousedown', handlePointerDown);
    document.addEventListener('keydown', handleEscape);
    return () => {
      document.removeEventListener('mousedown', handlePointerDown);
      document.removeEventListener('keydown', handleEscape);
    };
  }, [profileOpen]);

  if (!user) return null;

  return (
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

      <div className={`${styles.profileFlyout} ${profileOpen ? styles.flyoutVisible : ''}`}>
        <div className={styles.profileHeader}>
          <div className={styles.profileAvatarLarge}>{initials}</div>
          <div className={styles.profileInfo}>
            <div className={styles.profileName} title={user.full_name || user.username}>
              {user.full_name || user.username}
            </div>
            <div className={styles.profileEmail} title={user.email}>
              {user.email}
            </div>
          </div>
        </div>

        <div className={styles.profileMeta}>
          <div className={styles.profileMetaItem}>
            <span>Role</span>
            <strong>{roleLabel}</strong>
          </div>
          <div className={styles.profileMetaItem}>
            <span>Team</span>
            <strong>{user.team_name || 'No team'}</strong>
          </div>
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
  );
}
