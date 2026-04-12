'use client';

import { useEffect, useMemo, useState } from 'react';

import ToastStack from '@/components/ui/ToastStack';
import { useToastStack } from '@/hooks/useToastStack';
import { fetchJson, sendJson } from '@/lib/api';
import type { BillingOverview, BillingPlan } from '@/types/dashboard';

import styles from './page.module.css';

export default function BillingPage() {
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();
  const [billing, setBilling] = useState<BillingOverview | null>(null);
  const [workingPlan, setWorkingPlan] = useState<string | null>(null);
  const [portalLoading, setPortalLoading] = useState(false);

  async function load() {
    const payload = await fetchJson<BillingOverview>('/billing/overview');
    setBilling(payload);
  }

  useEffect(() => {
    load().catch((error: Error) => notifyError(error.message));
  }, []);

  const enabledFeatures = useMemo(() => {
    if (!billing) return [];
    return Object.entries(billing.feature_access)
      .filter(([, enabled]) => enabled)
      .map(([key]) => key.replace(/_/g, ' '));
  }, [billing]);

  const agentPlan = useMemo(() => {
    const current = billing?.plans.find((plan) => plan.current);
    return {
      plan_type: current?.plan_type || 'agent',
      label: 'Agent',
      description: 'A focused solo-agent plan for leads, inbox, follow-up, and AI drafting.',
      price_label: '$99/month',
      seat_price_label: null,
      current: current?.label?.toLowerCase() === 'agent' || current?.plan_type === 'agent',
      team_plan: false,
      limits: current?.limits || {},
      highlighted: true,
      features: [
        'Lead inbox',
        'Lead workspace',
        'Lead Studio',
        'Mail workflow',
        'Tasks and follow-up',
        'AI drafting and suggestions',
      ],
    } satisfies BillingPlan;
  }, [billing]);

  async function startCheckout(plan: BillingPlan) {
    setWorkingPlan(plan.plan_type);
    try {
      const response = await sendJson<{ url: string }>('/billing/checkout-session', {
        plan_type: plan.plan_type,
        success_path: '/billing?checkout=success',
        cancel_path: '/billing?checkout=cancelled',
      });
      window.location.href = response.url;
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to start checkout.');
      setWorkingPlan(null);
    }
  }

  async function openPortal() {
    setPortalLoading(true);
    try {
      const response = await sendJson<{ url: string }>('/billing/portal-session', { return_path: '/billing' });
      window.location.href = response.url;
    } catch (error) {
      notifyError(error instanceof Error ? error.message : 'Unable to open billing portal.');
      setPortalLoading(false);
    }
  }

  useEffect(() => {
    if (!billing) return;
    const query = new URLSearchParams(window.location.search);
    const checkout = query.get('checkout');
    if (checkout === 'success') {
      notifySuccess('Stripe checkout completed. Billing status will sync shortly.');
    }
    if (checkout === 'cancelled') {
      notifyError('Billing checkout was cancelled.');
    }
  }, [billing]);

  if (!billing) {
    return <main className={styles.state}>Loading billing workspace...</main>;
  }

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />

      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Billing + Subscription</div>
          <h1 className={styles.title}>{billing.team_name}</h1>
          <p className={styles.subtitle}>Manage your solo-agent plan, usage limits, invoices, and Stripe billing from one place.</p>
        </div>
        <div className={styles.heroCard}>
          <span className={styles.planPill}>{billing.subscription.plan_label}</span>
          <strong>{billing.subscription.status}</strong>
          <span>{billing.subscription.seat_count} active seats</span>
          <span>{billing.subscription.next_billing_date ? `Renews ${new Date(billing.subscription.next_billing_date).toLocaleDateString()}` : 'No renewal scheduled'}</span>
          {billing.subscription.portal_enabled ? (
            <button type="button" className={styles.primaryButton} onClick={openPortal} disabled={portalLoading}>
              {portalLoading ? 'Opening...' : 'Manage Billing'}
            </button>
          ) : null}
        </div>
      </section>

      <section className={styles.usageGrid}>
        {billing.usage.map((meter) => (
          <article key={meter.metric_key} className={`${styles.usageCard} ${styles[`usage${meter.status[0].toUpperCase()}${meter.status.slice(1)}`] || ''}`}>
            <div className={styles.usageTop}>
              <span>{meter.label}</span>
              <strong>{meter.limit == null ? `${meter.used}` : `${meter.used} / ${meter.limit}`}</strong>
            </div>
            <div className={styles.meterTrack}>
              <div className={styles.meterFill} style={{ width: `${meter.percent_used ?? 100}%` }} />
            </div>
            <div className={styles.usageMeta}>
              <span>{meter.percent_used != null ? `${meter.percent_used}% used` : 'Unlimited'}</span>
              <span>{meter.remaining != null ? `${meter.remaining} left` : 'No hard cap'}</span>
            </div>
          </article>
        ))}
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Plans</div>
              <strong>Agent plan</strong>
            </div>
          </div>
          <div className={styles.planGrid}>
            <article className={`${styles.planCard} ${agentPlan.current ? styles.planCurrent : ''} ${styles.planHighlight}`}>
              <div className={styles.planTop}>
                <div>
                  <strong>{agentPlan.label}</strong>
                  <div className={styles.meta}>{agentPlan.description}</div>
                </div>
                {agentPlan.current ? <span className={styles.currentBadge}>Current</span> : null}
              </div>
              <div className={styles.planPrice}>{agentPlan.price_label}</div>
              <div className={styles.meta}>Broker and team plans are coming later. Right now the product is focused on the solo agent workflow.</div>
              <div className={styles.featureList}>
                {agentPlan.features.map((feature) => <span key={feature} className={styles.featurePill}>{feature}</span>)}
              </div>
              <button
                type="button"
                className={agentPlan.current ? styles.secondaryButton : styles.primaryButton}
                disabled={agentPlan.current || !billing.subscription.checkout_enabled || workingPlan === agentPlan.plan_type}
                onClick={() => startCheckout(agentPlan)}
              >
                {agentPlan.current ? 'Current plan' : workingPlan === agentPlan.plan_type ? 'Redirecting...' : 'Start Agent plan'}
              </button>
            </article>
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.panelHeader}>
            <div>
              <div className={styles.sectionLabel}>Access</div>
              <strong>Enabled platform capabilities</strong>
            </div>
          </div>
          <div className={styles.featureList}>
            {enabledFeatures.map((feature) => (
              <span key={feature} className={styles.featurePill}>{feature}</span>
            ))}
          </div>
          <div className={styles.metaBlock}>
            <div>Stripe configured: {billing.subscription.stripe_configured ? 'Yes' : 'No'}</div>
            <div>Portal access: {billing.subscription.portal_enabled ? 'Available' : 'Unavailable'}</div>
            <div>Cancellation: {billing.subscription.cancel_at_period_end ? 'Ends at period close' : 'Active'}</div>
          </div>
        </section>
      </section>

      <section className={styles.panel}>
        <div className={styles.panelHeader}>
          <div>
            <div className={styles.sectionLabel}>Invoices</div>
            <strong>Billing history</strong>
          </div>
        </div>
        <div className={styles.invoiceList}>
          {billing.invoices.length ? billing.invoices.map((invoice) => (
            <article key={invoice.id} className={styles.invoiceItem}>
              <div>
                <strong>{invoice.status}</strong>
                <div className={styles.meta}>{invoice.created_at ? new Date(invoice.created_at).toLocaleDateString() : 'Pending date'}</div>
              </div>
              <div className={styles.invoiceActions}>
                <span>${invoice.amount_paid.toFixed(2)} {invoice.currency.toUpperCase()}</span>
                {invoice.hosted_invoice_url ? <a href={invoice.hosted_invoice_url} target="_blank" rel="noreferrer" className={styles.invoiceLink}>Open invoice</a> : null}
              </div>
            </article>
          )) : <div className={styles.emptyState}>Invoices will appear here after the first paid subscription cycle.</div>}
        </div>
      </section>
    </main>
  );
}
