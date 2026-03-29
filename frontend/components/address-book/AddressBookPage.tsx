'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';

import LeadQuickActions from '@/components/leads/LeadQuickActions';
import { fetchJson } from '@/lib/api';
import type { LeadStage, LeadSummary } from '@/types/dashboard';

import styles from './AddressBook.module.css';

const stages: LeadStage[] = ['new', 'contacted', 'qualified', 'nurturing', 'appointment_set', 'active_buyer', 'active_seller', 'touring', 'offer', 'closed', 'lost'];

function humanizeStage(value: string) {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (char) => char.toUpperCase());
}

function getInitials(name: string) {
  return (name || 'U').split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase();
}

function capitalize(value: string) {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

export default function AddressBookPage() {
  const router = useRouter();
  const [leads, setLeads] = useState<LeadSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  
  const [search, setSearch] = useState('');
  const [stageFilter, setStageFilter] = useState<LeadStage | 'all'>('all');
  const [debouncedSearch, setDebouncedSearch] = useState('');

  // Debounce search input to avoid spamming the backend if we trigger backend searches
  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedSearch(search);
    }, 300);
    return () => clearTimeout(timer);
  }, [search]);

  useEffect(() => {
    let active = true;
    async function fetchContacts() {
      setLoading(true);
      setError(null);
      try {
        const query = new URLSearchParams();
        if (debouncedSearch.trim()) query.set('search', debouncedSearch.trim());
        if (stageFilter !== 'all') query.set('stage', stageFilter);

        const data = await fetchJson<LeadSummary[]>(`/leads?${query.toString()}`);
        if (active) {
          setLeads(data);
          setLoading(false);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : 'Failed to load contacts.');
          setLoading(false);
        }
      }
    }
    void fetchContacts();
    return () => {
      active = false;
    };
  }, [debouncedSearch, stageFilter]);

  const visibleLeads = useMemo(() => {
    // We can also sort alphabetically here to ensure directory feel
    return [...leads].sort((a, b) => a.name.localeCompare(b.name));
  }, [leads]);

  return (
    <main className={styles.page}>
      <header className={styles.hero}>
        <div className={styles.heroContent}>
          <div className={styles.eyebrow}>Directory</div>
          <h1 className={styles.title}>Address Book</h1>
          <p className={styles.subtitle}>
            Search and quickly inspect all your contacts in one clean directory. 
            Click on any contact to view their full thread and lead record.
          </p>
        </div>
      </header>

      <section className={styles.toolbar}>
        <div className={styles.searchWrap}>
          <input 
            className={styles.searchInput} 
            placeholder="Search by name, email, phone, or tags..." 
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        
        <select 
          className={styles.select} 
          value={stageFilter} 
          onChange={(e) => setStageFilter(e.target.value as LeadStage | 'all')}
        >
          <option value="all">All Stages</option>
          {stages.map((stage) => (
            <option key={stage} value={stage}>{humanizeStage(stage)}</option>
          ))}
        </select>
      </section>

      <div className={styles.listWrap}>
        {loading && leads.length === 0 ? (
          <div className={styles.loadingState}>Loading contacts...</div>
        ) : error ? (
          <div className={styles.emptyState}>
            <span>{error}</span>
            <button className={styles.select} onClick={() => setSearch('')}>Clear filters</button>
          </div>
        ) : visibleLeads.length === 0 ? (
          <div className={styles.emptyState}>
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
              <circle cx="9" cy="7" r="4" />
              <line x1="19" y1="8" x2="19" y2="14" />
              <line x1="22" y1="11" x2="16" y2="11" />
            </svg>
            <h2>No contacts found</h2>
            <p>We couldn't find any contacts matching your search criteria.</p>
          </div>
        ) : (
          <div className={styles.contactGrid}>
            {visibleLeads.map((contact) => (
              <article key={contact.id} className={styles.contactRow} onClick={() => router.push(`/leads/${contact.id}`)}>
                <div className={styles.cell + ' ' + styles.nameCell}>
                  <div className={styles.avatar}>{getInitials(contact.name)}</div>
                  <div className={styles.nameBlock}>
                    <Link href={`/leads/${contact.id}`} className={styles.name} onClick={(event) => event.stopPropagation()}>{contact.name}</Link>
                    <span className={styles.meta}>{contact.stage === 'new' ? 'New Lead' : contact.property_address || 'No property linked'}</span>
                  </div>
                </div>
                
                <div className={styles.cell + ' ' + styles.textCell}>
                  {contact.email || contact.phone || <em style={{ opacity: 0.5 }}>No contact info</em>}
                </div>
                
                <div className={styles.cell}>
                  <span className={styles.stageBadge}>{humanizeStage(contact.stage)}</span>
                </div>
                
                <div className={styles.cell + ' ' + styles.textCell}>
                  {capitalize(contact.source)}
                </div>
                
                <div className={styles.cell}>
                  <div className={styles.tagRow}>
                    {contact.tags.slice(0, 2).map((tag) => (
                      <span key={tag} className={styles.tag}>{tag}</span>
                    ))}
                    {contact.tags.length > 2 && <span className={styles.tag}>+{contact.tags.length - 2}</span>}
                  </div>
                </div>
                <div className={styles.cell}>
                  <LeadQuickActions lead={contact} />
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </main>
  );
}
