'use client';

import Link from 'next/link';
import { useEffect, useMemo, useState } from 'react';
import { useParams, useRouter } from 'next/navigation';
import GeneratedMessageCard from '@/components/ui/GeneratedMessageCard';
import RecommendationCard from '@/components/ui/RecommendationCard';
import ScoreBadge from '@/components/ui/ScoreBadge';
import TimelineItem from '@/components/ui/TimelineItem';
import ToastStack from '@/components/ui/ToastStack';
import DealTimelinePanel from '@/components/leads/DealTimelinePanel';
import LeadQuickActions from '@/components/leads/LeadQuickActions';
import { recordRecentAction } from '@/components/system/systemMemory';
import { useToastStack } from '@/hooks/useToastStack';
import { persistAssistantWorkflow } from '@/lib/assistantWorkflow';
import { fetchJson, sendJson, updateJson } from '@/lib/api';
import type { DealTimelineResponse, GeneratedMessage, LeadDetail, LeadNote, ListingCard, MlsBuyerMatch, MlsWatchEvent, PipelineItem, RecommendationHistoryItem, TaskItem } from '@/types/dashboard';
import type { MlsTrackedOpportunity } from '@/types/mls';

import styles from './page.module.css';

type Params = { id: string };
type Tone = 'confident' | 'warm' | 'urgent';
type LeadTemplate = { title: string; notes: string; priority: 'low' | 'medium' | 'high' };

const currency = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD', maximumFractionDigits: 0 });

export default function LeadDetailPage({ params }: { params: Params }) {
  const leadId = Number(params.id);
  const router = useRouter();
  const [lead, setLead] = useState<LeadDetail | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [pipelineItems, setPipelineItems] = useState<PipelineItem[]>([]);
  const [mlsOpportunities, setMlsOpportunities] = useState<MlsTrackedOpportunity[]>([]);
  const [mlsMatches, setMlsMatches] = useState<MlsBuyerMatch[]>([]);
  const [mlsActivity, setMlsActivity] = useState<MlsWatchEvent[]>([]);
  const [recommendationHistory, setRecommendationHistory] = useState<RecommendationHistoryItem[]>([]);
  const [listingContext, setListingContext] = useState<ListingCard | null>(null);
  const [dealTimeline, setDealTimeline] = useState<DealTimelineResponse | null>(null);
  const [timelineNote, setTimelineNote] = useState('');
  const [crmNoteContent, setCrmNoteContent] = useState('');
  const [nextFollowUp, setNextFollowUp] = useState('');
  const [leadTaskTitle, setLeadTaskTitle] = useState('');
  const [leadTaskNotes, setLeadTaskNotes] = useState('');
  const [leadTaskPriority, setLeadTaskPriority] = useState<'low' | 'medium' | 'high'>('medium');
  const [messageChannel, setMessageChannel] = useState<'sms' | 'email'>('sms');
  const [messageSubject, setMessageSubject] = useState('');
  const [messageBody, setMessageBody] = useState('');
  const [tone, setTone] = useState<Tone>('warm');
  const [error, setError] = useState<string | null>(null);
  const [timelineError, setTimelineError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [timelineLoading, setTimelineLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const { toasts, dismissToast, notifyError, notifySuccess } = useToastStack();

  function openAssistant(prompt: string) {
    recordRecentAction({ label: 'Lead Assistant', description: prompt, route: `/leads/${leadId}`, meta: 'Copilot' }, 'action');
    window.dispatchEvent(new CustomEvent('assistant:set-context', {
      detail: {
        open: true,
        prompt,
        context: lead
          ? { route: `/leads/${lead.id}`, entity_type: 'lead', entity_id: lead.id }
          : { route: `/leads/${leadId}` },
      },
    }));
  }

  function startLeadTaskWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Open Task Flow', description: lead.name, route: '/tasks', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'task.create',
      title: `Follow up with ${lead.name}`,
      due_date: lead.next_follow_up_at || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
      priority: lead.heat_score === 'hot' ? 'high' : 'medium',
      related_entity_type: 'lead',
      related_entity_id: lead.id,
      notes: lead.next_best_action || 'Reach out and confirm the next step.',
    });
    openAssistant(`Create the follow-up task for ${lead.name}.`);
    router.push('/tasks');
  }

  function startLeadMailWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Draft Lead Email', description: lead.name, route: '/mail', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'mail.compose',
      to_email: lead.email || '',
      subject: `Follow-up with ${lead.name}`,
      body: `Hi ${lead.name},\n\nI wanted to follow up on your search and share a quick next step based on your current goals.\n`,
    });
    openAssistant(`Draft an email to ${lead.name}.`);
    router.push('/mail');
  }

  function startLeadCalendarWorkflow() {
    if (!lead) return;
    recordRecentAction({ label: 'Schedule Follow-Up', description: lead.name, route: '/calendar', meta: 'Lead workflow' }, 'action');
    persistAssistantWorkflow({
      type: 'calendar.compose',
      title: `Follow up with ${lead.name}`,
      starts_at: lead.next_follow_up_at || new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
      ends_at: new Date(Date.now() + 24 * 60 * 60 * 1000 + 60 * 60 * 1000).toISOString(),
      description: lead.next_best_action || 'Lead follow-up and next-step review.',
      location: lead.property_address || '',
    });
    openAssistant(`Schedule a follow-up for ${lead.name}.`);
    router.push('/calendar');
  }

  async function refreshDealTimeline() {
    setTimelineLoading(true);
    try {
      const timeline = await fetchJson<DealTimelineResponse>(`/leads/${leadId}/deal-timeline`);
      setDealTimeline(timeline);
      setTimelineError(null);
    } catch (timelineLoadError) {
      setDealTimeline(null);
      setTimelineError(timelineLoadError instanceof Error ? timelineLoadError.message : 'Unable to load deal timeline.');
    } finally {
      setTimelineLoading(false);
    }
  }

  async function loadLead() {
    const [leadDetail, relatedTasks, relatedPipeline, listings, trackedMls, leadMatches, leadActivity, recommendationHistoryData] = await Promise.all([
      fetchJson<LeadDetail>(`/leads/${leadId}`),
      fetchJson<TaskItem[]>(`/tasks?related_entity_type=lead&related_entity_id=${leadId}`),
      fetchJson<PipelineItem[]>(`/pipeline?lead_id=${leadId}`),
      fetchJson<ListingCard[]>('/listings'),
      fetchJson<MlsTrackedOpportunity[]>(`/mls/opportunities?lead_id=${leadId}`),
      fetchJson<MlsBuyerMatch[]>(`/mls/lead-matches/${leadId}`),
      fetchJson<MlsWatchEvent[]>(`/mls/lead-activity/${leadId}`),
      fetchJson<RecommendationHistoryItem[]>(`/recommendations/history?related_entity_type=lead&related_entity_id=${leadId}`),
    ]);

    setLead(leadDetail);
    setTasks(relatedTasks);
    setPipelineItems(relatedPipeline);
    setNextFollowUp(
      leadDetail.next_follow_up_at ? new Date(leadDetail.next_follow_up_at).toISOString().slice(0, 16) : '',
    );
    setMlsOpportunities(trackedMls);
    setMlsMatches(leadMatches);
    setMlsActivity(leadActivity);
    setRecommendationHistory(recommendationHistoryData);
    setListingContext(
      listings.find((listing) => listing.address === leadDetail.property_address) ??
      listings.find((listing) => leadDetail.property_address && listing.address.includes(leadDetail.property_address)) ??
        null,
    );
    setLeadTaskTitle(`Follow up with ${leadDetail.name}`);
    setLeadTaskNotes(leadDetail.next_best_action || 'Reach out and confirm the next step.');
    setMessageSubject(`Follow-up for ${leadDetail.name}`);
    setMessageBody(`Hi ${leadDetail.name},\n\nI wanted to follow up and share the next step.\n`);
    await refreshDealTimeline();
  }

  useEffect(() => {
    loadLead()
      .then(() => setError(null))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [leadId]);

  const timelineItems = useMemo(() => {
    if (!lead) return [];
    const items = [
      ...lead.interactions.map((interaction) => ({
        key: `interaction-${interaction.id}`,
        title: interaction.interaction_type.toUpperCase(),
        description: interaction.content,
        meta: new Date(interaction.created_at).toLocaleString(),
        timestamp: new Date(interaction.created_at).getTime(),
      })),
      ...tasks.map((task) => ({
        key: `task-${task.id}`,
        title: task.title,
        description: task.notes || `${task.priority} priority ${task.related_entity_type} task`,
        meta: task.status === 'completed' ? `Completed ${new Date(task.updated_at || task.created_at).toLocaleString()}` : `Due ${new Date(task.due_date).toLocaleString()}`,
        timestamp: new Date(task.updated_at || task.due_date || task.created_at).getTime(),
      })),
      ...pipelineItems.map((item) => ({
        key: `deal-${item.id}`,
        title: item.title,
        description: item.next_action || 'No next action logged.',
        meta: `${item.stage} | ${currency.format(item.deal_value)}`,
        timestamp: new Date(item.stage_updated_at || item.updated_at || item.created_at).getTime(),
      })),
      ...recommendationHistory.map((item) => ({
        key: `recommendation-${item.id}`,
        title: item.title || item.id,
        description: item.reason || 'Recommendation recorded.',
        meta: `${item.last_action || item.status || 'open'}${item.updated_at ? ` | ${new Date(item.updated_at).toLocaleString()}` : ''}`,
        timestamp: new Date(item.updated_at || item.acknowledged_at || lead.created_at).getTime(),
      })),
      ...mlsActivity.map((event) => ({
        key: `mls-${event.id}`,
        title: event.title,
        description: event.summary,
        meta: `${event.watch_name} | ${new Date(event.created_at).toLocaleString()}`,
        timestamp: new Date(event.created_at).getTime(),
      })),
      ...(lead.crm_notes || []).map((note) => ({
        key: `note-${note.id}`,
        title: 'INTELLIGENCE NOTE',
        description: note.content,
        meta: `${note.source.toUpperCase()} | ${new Date(note.created_at).toLocaleString()}`,
        timestamp: new Date(note.created_at).getTime(),
      })),
    ];
    return items.sort((left: any, right: any) => right.timestamp - left.timestamp);
  }, [lead, mlsActivity, pipelineItems, recommendationHistory, tasks]);

  async function saveLead() {
    if (!lead) return;
    setSaving(true);
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${lead.id}`, {
        name: lead.name,
        phone: lead.phone,
        email: lead.email,
        budget: lead.budget,
        preferences: lead.preferences,
        property_address: lead.property_address,
        source: lead.source,
        stage: lead.stage,
        notes: lead.notes,
        next_follow_up_at: nextFollowUp ? new Date(nextFollowUp).toISOString() : null,
      });
      setLead(updated);
      await refreshDealTimeline();
      notifySuccess('Lead details saved.');
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to save lead.');
    } finally {
      setSaving(false);
    }
  }

  async function quickMoveStage(stage: LeadDetail['stage']) {
    if (!lead) return;
    setSaving(true);
    try {
      const updated = await updateJson<LeadDetail>(`/leads/${lead.id}`, { stage });
      setLead(updated);
      await refreshDealTimeline();
      notifySuccess(`Moved ${updated.name} to ${stage.replace(/_/g, ' ')}.`);
    } catch (saveError) {
      notifyError(saveError instanceof Error ? saveError.message : 'Unable to update lead stage.');
    } finally {
      setSaving(false);
    }
  }

  async function addInteraction(interactionType: 'note' | 'call' | 'email' | 'tour' | 'offer' = 'note') {
    if (!lead || !timelineNote.trim()) return;
    setSaving(true);
    try {
      await sendJson(`/leads/${lead.id}/interactions`, {
        interaction_type: interactionType,
        content: timelineNote.trim(),
      });
      setTimelineNote('');
      await loadLead();
      notifySuccess('Interaction saved.');
    } catch (interactionError) {
      notifyError(interactionError instanceof Error ? interactionError.message : 'Unable to save interaction.');
    } finally {
      setSaving(false);
    }
  }

  async function addCrmNote() {
    if (!lead || !crmNoteContent.trim()) return;
    setSaving(true);
    try {
      const newNote = await sendJson<LeadNote>(`/leads/${lead.id}/notes`, {
        content: crmNoteContent.trim(),
      });
      setLead(current => current ? { ...current, crm_notes: [newNote, ...(current.crm_notes || [])] } as LeadDetail : null);
      setCrmNoteContent('');
      await refreshDealTimeline();
      notifySuccess('Intelligence note saved.');
    } catch (noteError) {
      notifyError(noteError instanceof Error ? noteError.message : 'Unable to save note.');
    } finally {
      setSaving(false);
    }
  }

  async function deleteCrmNote(noteId: number) {
    if (!lead) return;
    setSaving(true);
    try {
      await fetchJson(`/leads/${lead.id}/notes/${noteId}`, { method: 'DELETE' });
      setLead(current => current ? { ...current, crm_notes: current.crm_notes.filter(n => n.id !== noteId) } : null);
      await refreshDealTimeline();
      notifySuccess('Note deleted.');
    } catch (noteError) {
      notifyError(noteError instanceof Error ? noteError.message : 'Unable to delete note.');
    } finally {
      setSaving(false);
    }
  }

  async function createLeadTask(
    title: string,
    notes: string,
    priority: 'low' | 'medium' | 'high' = 'medium',
    recommendation?: LeadDetail['recommendations'][number],
  ) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson<TaskItem>('/tasks', {
        title,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority,
        status: 'open',
        review_state: 'new',
        related_entity_type: 'lead',
        related_entity_id: lead.id,
        origin_type: recommendation ? 'recommendation' : 'manual',
        origin_id: recommendation?.id ?? null,
        origin_title: recommendation?.title ?? null,
        origin_action_path: recommendation?.action_path ?? `/leads/${lead.id}`,
        notes,
      });
      const relatedTasks = await fetchJson<TaskItem[]>(`/tasks?related_entity_type=lead&related_entity_id=${lead.id}`);
      setTasks(relatedTasks);
      await refreshDealTimeline();
      notifySuccess(recommendation ? `Task created from recommendation: ${title}` : `Task created: ${title}`);
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create task.');
    } finally {
      setSaving(false);
    }
  }

  async function markRecommendation(
    recommendation: LeadDetail['recommendations'][number],
    status: 'done' | 'snoozed' | 'not_relevant',
  ) {
    if (!lead) return;
    setSaving(true);
    try {
      await updateJson(`/recommendations/${recommendation.id}/state`, {
        status,
        snooze_hours: status === 'snoozed' ? 4 : undefined,
        title: recommendation.title,
        reason: recommendation.reason,
        related_entity_type: recommendation.related_entity_type,
        related_entity_id: recommendation.related_entity_id,
        action_path: recommendation.action_path,
      });
      await loadLead();
      notifySuccess(`Recommendation ${status === 'done' ? 'completed' : status === 'snoozed' ? 'snoozed' : 'hidden'} for this lead.`);
    } catch (recommendationError) {
      notifyError(recommendationError instanceof Error ? recommendationError.message : 'Unable to update recommendation.');
    } finally {
      setSaving(false);
    }
  }

  async function generateFollowUp() {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson<GeneratedMessage>(`/leads/${lead.id}/followup-drafts/generate`, { tone });
      await loadLead();
      notifySuccess('AI follow-up generated.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to generate follow-up.');
    } finally {
      setSaving(false);
    }
  }

  async function sendLeadCommunication() {
    if (!lead || !messageBody.trim()) return;
    setSaving(true);
    try {
      await sendJson(`/leads/${lead.id}/messages/send`, {
        channel: messageChannel,
        subject: messageChannel === 'email' ? messageSubject : null,
        body: messageBody.trim(),
      });
      await loadLead();
      notifySuccess(messageChannel === 'sms' ? 'Text message sent.' : 'Email sent.');
      setMessageBody(`Hi ${lead.name},\n\n`);
    } catch (messageError) {
      notifyError(messageError instanceof Error ? messageError.message : 'Unable to send message.');
    } finally {
      setSaving(false);
    }
  }

  async function copyDraft(body: string) {
    if (!body) return;
    if (!navigator?.clipboard) {
      notifyError('Clipboard access is unavailable in this browser.');
      return;
    }
    await navigator.clipboard.writeText(body);
    notifySuccess('Draft copied to clipboard.');
  }

  async function updateDraft(draftId: string, payload: Partial<GeneratedMessage>) {
    if (!lead) return;
    setSaving(true);
    try {
      await updateJson<GeneratedMessage>(`/leads/${lead.id}/followup-drafts/${draftId}`, payload);
      await loadLead();
      notifySuccess('Follow-up draft updated.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to update draft.');
    } finally {
      setSaving(false);
    }
  }

  async function trackMatch(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/mls/opportunities/track', {
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        status: match.status,
        property_type: null,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        photo: match.photo,
        source_payload: match.listing_payload,
        lead_ids: [lead.id],
      });
      await loadLead();
      notifySuccess('MLS match tracked and attached to this lead.');
    } catch (matchError) {
      notifyError(matchError instanceof Error ? matchError.message : 'Unable to track MLS match.');
    } finally {
      setSaving(false);
    }
  }

  async function createShowingTask(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/tasks', {
        title: `Schedule showing for ${match.address}`,
        due_date: new Date(Date.now() + 24 * 60 * 60 * 1000).toISOString(),
        priority: match.priority === 'high' ? 'high' : 'medium',
        status: 'open',
        related_entity_type: 'lead',
        related_entity_id: lead.id,
        notes: `MLS match for ${lead.name}: ${match.summary}`,
      });
      await loadLead();
      notifySuccess('Showing task created from MLS match.');
    } catch (taskError) {
      notifyError(taskError instanceof Error ? taskError.message : 'Unable to create showing task.');
    } finally {
      setSaving(false);
    }
  }

  async function promoteMatch(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      const tracked = await sendJson<{ id: number }>('/mls/opportunities/track', {
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        status: match.status,
        property_type: null,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        photo: match.photo,
        source_payload: match.listing_payload,
        lead_ids: [lead.id],
      });
      await sendJson(`/mls/opportunities/${tracked.id}/promote`, {
        lead_id: lead.id,
        stage: 'lead',
        next_action: `Review MLS match for ${lead.name} and schedule outreach`,
      });
      await loadLead();
      notifySuccess('MLS match promoted into pipeline.');
    } catch (promoteError) {
      notifyError(promoteError instanceof Error ? promoteError.message : 'Unable to promote MLS match.');
    } finally {
      setSaving(false);
    }
  }

  async function draftMatchOutreach(match: MlsBuyerMatch) {
    if (!lead) return;
    setSaving(true);
    try {
      await sendJson('/mls/outreach-draft', {
        lead_id: lead.id,
        mls_id: match.mls_id,
        address: match.address,
        city: match.city,
        state: match.state,
        list_price: match.list_price,
        bedrooms: match.bedrooms,
        bathrooms: match.bathrooms,
        sqft: match.sqft,
        tone,
      });
      await loadLead();
      notifySuccess('MLS outreach draft generated and saved to follow-up drafts.');
    } catch (draftError) {
      notifyError(draftError instanceof Error ? draftError.message : 'Unable to draft MLS outreach.');
    } finally {
      setSaving(false);
    }
  }

  if (error) {
    return <main className={styles.state}>Lead unavailable: {error}</main>;
  }

  if (loading) {
    return <main className={styles.state}>Loading lead workspace...</main>;
  }

  if (!lead) {
    return <main className={styles.state}>Lead unavailable.</main>;
  }

  const leadTemplates = getLeadTemplates(lead);

  return (
    <main className={styles.page}>
      <ToastStack toasts={toasts} onDismiss={dismissToast} />
      <section className={styles.hero}>
        <div>
          <div className={styles.eyebrow}>Lead workspace</div>
          <h1 className={styles.title}>{lead.name}</h1>
          <p className={styles.subtitle}>
            {lead.property_address || 'No property linked'} | {lead.source} | {lead.next_best_action || 'Review next action'}
          </p>
          <div className={styles.actions}>
            <Link href="/leads" className={styles.secondaryAction}>Back to Leads</Link>
            {listingContext ? <Link href={`/listings/${listingContext.id}`} className={styles.secondaryAction}>Open Listing</Link> : null}
            <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Review the CRM context for ${lead.name}.`)}>
              Open in Assistant
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadMailWorkflow}>
              Draft Email
            </button>
            <button type="button" className={styles.secondaryAction} onClick={startLeadCalendarWorkflow}>
              Schedule Follow-Up
            </button>
            <button
              type="button"
              className={styles.primaryAction}
              onClick={() => createLeadTask(`Follow up with ${lead.name}`, lead.next_best_action || 'Reach out and confirm next step.', lead.heat_score === 'hot' ? 'high' : 'medium')}
              disabled={saving}
            >
              Create follow-up task
            </button>
          </div>
          <div className={styles.toneRow}>
            {leadTemplates.map((template) => (
              <button
                key={template.title}
                type="button"
                className={styles.toneButton}
                onClick={() => createLeadTask(template.title, template.notes, template.priority)}
                disabled={saving}
            >
              {template.title}
            </button>
          ))}
          </div>
        </div>

        <div className={styles.metaGrid}>
          <div className={styles.metaCard}>
            <div className={styles.metaLabel}>Heat Score</div>
            <div className={styles.metaValue}><ScoreBadge value={lead.heat_score} variant={lead.heat_score} /></div>
          </div>
          <div className={styles.metaCard}>
            <div className={styles.metaLabel}>Stage</div>
            <select
              className={styles.select}
              value={lead.stage}
              onChange={(event) => setLead((current) => current ? { ...current, stage: event.target.value as LeadDetail['stage'] } : current)}
            >
              <option value="new">new</option>
              <option value="contacted">contacted</option>
              <option value="touring">touring</option>
              <option value="offer">offer</option>
              <option value="closed">closed</option>
            </select>
          </div>
          <div className={styles.metaCard}>
            <div className={styles.metaLabel}>Next Follow-Up</div>
            <input className={styles.input} type="datetime-local" value={nextFollowUp} onChange={(event) => setNextFollowUp(event.target.value)} />
          </div>
          <div className={styles.metaCard}>
            <div className={styles.metaLabel}>Pipeline</div>
            <div className={styles.metaValue}>{pipelineItems.length > 0 ? `${pipelineItems.length} active deals` : 'No linked deal'}</div>
          </div>
        </div>
      </section>

      <section className={styles.quickActionBar}>
        <div className={styles.quickActionHeader}>
          <div>
            <div className={styles.eyebrow}>Speed Layer</div>
            <strong>Work this lead without dropping into full chat.</strong>
          </div>
          <div className={styles.quickActionTop}>
            <button type="button" className={styles.primaryAction} onClick={generateFollowUp} disabled={saving}>
              Generate Reply
            </button>
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={() => openAssistant(`Summarize ${lead.name}, explain what is at risk, and tell me the next best move.`)}
            >
              Summarize Lead
            </button>
            <button
              type="button"
              className={styles.secondaryAction}
              onClick={() => openAssistant(`Help me reassign ${lead.name} to the right owner and stage the change for approval.`)}
            >
              Assign
            </button>
            <select className={styles.quickStageSelect} value={lead.stage} onChange={(event) => quickMoveStage(event.target.value as LeadDetail['stage'])}>
              <option value="new">new</option>
              <option value="contacted">contacted</option>
              <option value="touring">touring</option>
              <option value="offer">offer</option>
              <option value="closed">closed</option>
            </select>
          </div>
        </div>
        <LeadQuickActions lead={lead} variant="bar" onAssistantPrompt={openAssistant} />
      </section>

      <DealTimelinePanel
        data={dealTimeline}
        loading={timelineLoading}
        error={timelineError}
        onActionPrompt={openAssistant}
      />

      <section className={styles.grid}>
        <section className={styles.section}>
          <div className={styles.sectionHeader}>
            <h2>Next Best Actions</h2>
            <span>{lead.recommendations.length} recommendations</span>
          </div>
          <div className={styles.cardList}>
            {lead.recommendations.map((recommendation) => (
              <RecommendationCard
                key={recommendation.id}
                recommendation={recommendation}
                actionLabel="Create task"
                disabled={saving}
                onAction={() => createLeadTask(recommendation.title, recommendation.reason, recommendation.priority === 'high' ? 'high' : 'medium', recommendation)}
                secondaryActionLabel="Snooze"
                onSecondaryAction={() => markRecommendation(recommendation, 'snoozed')}
                tertiaryActionLabel="Done"
                onTertiaryAction={() => markRecommendation(recommendation, 'done')}
              />
            ))}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>CRM Context</h2>
            <span>{lead.source}</span>
          </div>
          <div className={styles.infoGrid}>
            <div className={styles.infoCard}>
              <span>Email</span>
              <input
                className={styles.input}
                value={lead.email || ''}
                onChange={(event) => setLead((current) => current ? { ...current, email: event.target.value } : current)}
                placeholder="Email address"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Phone</span>
              <input
                className={styles.input}
                value={lead.phone || ''}
                onChange={(event) => setLead((current) => current ? { ...current, phone: event.target.value } : current)}
                placeholder="Phone number"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Budget</span>
              <input
                className={styles.input}
                value={lead.budget ?? ''}
                onChange={(event) => setLead((current) => current ? { ...current, budget: event.target.value ? Number(event.target.value) : null } : current)}
                placeholder="Budget"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Preferences</span>
              <input
                className={styles.input}
                value={lead.preferences.join(', ')}
                onChange={(event) => setLead((current) => current ? { ...current, preferences: event.target.value.split(',').map((item) => item.trim()).filter(Boolean) } : current)}
                placeholder="Preferences, comma separated"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Name</span>
              <input
                className={styles.input}
                value={lead.name}
                onChange={(event) => setLead((current) => current ? { ...current, name: event.target.value } : current)}
                placeholder="Lead name"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Source</span>
              <input
                className={styles.input}
                value={lead.source}
                onChange={(event) => setLead((current) => current ? { ...current, source: event.target.value } : current)}
                placeholder="Lead source"
              />
            </div>
            <div className={styles.infoCard}>
              <span>Linked Property</span>
              <input
                className={styles.input}
                value={lead.property_address || ''}
                onChange={(event) => setLead((current) => current ? { ...current, property_address: event.target.value } : current)}
                placeholder="Property address"
              />
            </div>
          </div>
          {listingContext ? (
            <div className={styles.linkedPropertyCard}>
              <div>
                <div className={styles.linkedPropertyLabel}>Connected Listing</div>
                <strong>{listingContext.address}</strong>
                <div className={styles.linkedPropertyMeta}>
                  {listingContext.city} | {listingContext.neighborhood} | {currency.format(listingContext.price)}
                </div>
              </div>
              <div className={styles.actions}>
                <Link href={`/listings/${listingContext.id}`} className={styles.secondaryAction}>Open Listing</Link>
                <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Draft property copy for ${listingContext.address}.`)}>
                  Open in Assistant
                </button>
              </div>
            </div>
          ) : null}
          <div className={styles.commandStrip}>
            <article className={styles.commandCard}>
              <div className={styles.commandLabel}>Task</div>
              <div className={styles.commandTitle}>Create the next follow-up task.</div>
              <div className={styles.commandBody}>Prefills the task form and moves the workflow into the task workspace.</div>
              <button type="button" className={styles.secondaryAction} onClick={startLeadTaskWorkflow}>
                Open Task Flow
              </button>
            </article>
            <article className={styles.commandCard}>
              <div className={styles.commandLabel}>Mail</div>
              <div className={styles.commandTitle}>Draft a message for this lead.</div>
              <div className={styles.commandBody}>Prefills Mail with this lead's contact info and a ready-to-edit follow-up.</div>
              <button type="button" className={styles.secondaryAction} onClick={startLeadMailWorkflow}>
                Open Mail Draft
              </button>
            </article>
            <article className={styles.commandCard}>
              <div className={styles.commandLabel}>Calendar</div>
              <div className={styles.commandTitle}>Schedule the next touchpoint.</div>
              <div className={styles.commandBody}>Prefills Calendar with the follow-up date and lead context.</div>
              <button type="button" className={styles.secondaryAction} onClick={startLeadCalendarWorkflow}>
                Open Calendar Flow
              </button>
            </article>
          </div>
          <textarea
            className={styles.textarea}
            value={lead.notes || ''}
            onChange={(event) => setLead((current) => current ? { ...current, notes: event.target.value } : current)}
            placeholder="CRM raw notes (legacy)"
          />
          <button type="button" className={styles.secondaryAction} onClick={saveLead} disabled={saving}>Save CRM Updates</button>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Memory & Intelligence</h2>
            <span>Knowledge base</span>
          </div>
          <div className={styles.timelineComposer}>
            <textarea
              className={styles.textarea}
              value={crmNoteContent}
              onChange={(event) => setCrmNoteContent(event.target.value)}
              placeholder="Store a personal detail, preference, or trait for AI recall (e.g. 'He has a black dog')."
            />
            <button
              type="button"
              className={styles.primaryAction}
              onClick={addCrmNote}
              disabled={saving || !crmNoteContent.trim()}
            >
              Add Intelligence Note
            </button>
          </div>
          <div className={styles.cardList} style={{ marginTop: '1.5rem' }}>
            {(lead.crm_notes || []).map((note) => (
              <div key={note.id} className={styles.noteCard}>
                <div className={styles.noteHeader}>
                  <span className={styles.noteSource}>{note.source}</span>
                  <span className={styles.noteDate}>{new Date(note.created_at).toLocaleDateString()}</span>
                  <button
                    type="button"
                    className={styles.deleteButton}
                    onClick={() => deleteCrmNote(note.id)}
                    title="Delete note"
                  >
                    ×
                  </button>
                </div>
                <div className={styles.noteContent}>{note.content}</div>
              </div>
            ))}
          </div>
        </section>
      </section>

      <section className={styles.grid}>
        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Quick Task</h2>
            <span>Lead execution</span>
          </div>
          <div className={styles.timelineComposer}>
            <input
              className={styles.input}
              value={leadTaskTitle}
              onChange={(event) => setLeadTaskTitle(event.target.value)}
              placeholder="Task title"
            />
            <textarea
              className={styles.textarea}
              value={leadTaskNotes}
              onChange={(event) => setLeadTaskNotes(event.target.value)}
              placeholder="Task notes"
            />
            <div className={styles.actions}>
              <select className={styles.select} value={leadTaskPriority} onChange={(event) => setLeadTaskPriority(event.target.value as 'low' | 'medium' | 'high')}>
                <option value="low">low priority</option>
                <option value="medium">medium priority</option>
                <option value="high">high priority</option>
              </select>
              <button
                type="button"
                className={styles.primaryAction}
                onClick={() => createLeadTask(leadTaskTitle, leadTaskNotes, leadTaskPriority)}
                disabled={saving || !leadTaskTitle.trim()}
              >
                Add Task
              </button>
            </div>
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>Outbound Message</h2>
            <span>{messageChannel === 'sms' ? 'SMS' : 'Email'}</span>
          </div>
          <div className={styles.timelineComposer}>
            <div className={styles.actions}>
              <select className={styles.select} value={messageChannel} onChange={(event) => setMessageChannel(event.target.value as 'sms' | 'email')}>
                <option value="sms">sms</option>
                <option value="email">email</option>
              </select>
              <button type="button" className={styles.secondaryAction} onClick={() => openAssistant(`Send ${lead.name} a ${messageChannel === 'sms' ? 'text' : 'follow-up email'} about the next step.`)}>
                Open in Assistant
              </button>
            </div>
            {messageChannel === 'email' ? (
              <input
                className={styles.input}
                value={messageSubject}
                onChange={(event) => setMessageSubject(event.target.value)}
                placeholder="Email subject"
              />
            ) : null}
            <textarea
              className={styles.textarea}
              value={messageBody}
              onChange={(event) => setMessageBody(event.target.value)}
              placeholder={messageChannel === 'sms' ? 'Type a text message to this lead.' : 'Type an email to this lead.'}
            />
            <div className={styles.actions}>
              <button type="button" className={styles.primaryAction} onClick={sendLeadCommunication} disabled={saving || !messageBody.trim()}>
                Send {messageChannel === 'sms' ? 'SMS' : 'Email'}
              </button>
            </div>
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHeader}>
            <h2>Interaction Timeline</h2>
            <span>{timelineItems.length} items</span>
          </div>
          <div className={styles.timelineComposer}>
            <textarea
              className={styles.textarea}
              value={timelineNote}
              onChange={(event) => setTimelineNote(event.target.value)}
              placeholder="Add a note, call summary, showing recap, or offer update."
            />
            <div className={styles.actions}>
              <button type="button" className={styles.primaryAction} onClick={() => addInteraction('note')} disabled={saving}>Save Note</button>
              <button type="button" className={styles.secondaryAction} onClick={() => addInteraction('call')} disabled={saving}>Log Call</button>
              <button type="button" className={styles.secondaryAction} onClick={() => addInteraction('email')} disabled={saving}>Log Email</button>
            </div>
          </div>
          <div className={styles.cardList}>
            {timelineItems.map((item) => (
              <TimelineItem key={item.key} title={item.title} description={item.description} meta={item.meta} />
            ))}
          </div>
        </section>

        <section className={styles.panel}>
          <div className={styles.sectionHeader}>
            <h2>AI Follow-Up Generator</h2>
            <span>{tone} tone</span>
          </div>
          <div className={styles.toneRow}>
            {(['warm', 'confident', 'urgent'] as Tone[]).map((value) => (
              <button
                key={value}
                type="button"
                className={tone === value ? styles.toneActive : styles.toneButton}
                onClick={() => setTone(value)}
              >
                {value}
              </button>
            ))}
          </div>
          <div className={styles.cardList}>
            {lead.followup_drafts.length ? (
              lead.followup_drafts.map((draft) => (
                <div key={draft.id} className={styles.draftCard}>
                  <GeneratedMessageCard
                    message={draft}
                    actionLabel="Copy draft"
                    onAction={() => copyDraft(draft.body)}
                  />
                  <div className={styles.actions}>
                    <button
                      type="button"
                      className={draft.status === 'approved' ? styles.toneActive : styles.toneButton}
                      onClick={() => updateDraft(draft.id, { status: 'approved' })}
                      disabled={saving}
                    >
                      Approve
                    </button>
                    <button
                      type="button"
                      className={draft.status === 'sent-ready' ? styles.toneActive : styles.toneButton}
                      onClick={() => updateDraft(draft.id, { status: 'sent-ready' })}
                      disabled={saving}
                    >
                      Mark Sent-Ready
                    </button>
                    <button
                      type="button"
                      className={draft.status === 'sent' ? styles.toneActive : styles.toneButton}
                      onClick={() => updateDraft(draft.id, { status: 'sent' })}
                      disabled={saving}
                    >
                      Log Sent
                    </button>
                  </div>
                </div>
              ))
            ) : (
              <div className={styles.emptyState}>Generate a follow-up draft that reflects the current lead stage, preferences, and property context.</div>
            )}
          </div>
          <button type="button" className={styles.primaryAction} onClick={generateFollowUp} disabled={saving}>
            {saving ? 'Working...' : 'Generate AI Follow-Up'}
          </button>
        </section>
      </section>

      <section className={styles.panel}>
        <div className={styles.sectionHeader}>
          <h2>Recommendation History</h2>
          <span>{recommendationHistory.length} recorded</span>
        </div>
        <div className={styles.cardList}>
          {recommendationHistory.length ? (
            recommendationHistory.map((item) => (
                <div key={item.id} className={styles.infoCard}>
                  <span>{item.last_action || item.status || 'open'}</span>
                  <strong>{item.title || item.id}</strong>
                  <div className={styles.reasonText}>{item.reason || 'No explanation stored.'}</div>
                  <div className={styles.interactionMeta}>
                    {item.updated_at ? new Date(item.updated_at).toLocaleString() : 'No timestamp'}
                    {item.suppressed_until ? ` | suppressed until ${new Date(item.suppressed_until).toLocaleString()}` : ''}
                  </div>
                  {item.resolved_task_title ? (
                    <div className={styles.interactionMeta}>
                      Resolved with{' '}
                      <Link href={item.resolution_path || '/tasks'} className={styles.historyLink}>
                        {item.resolved_task_title}
                      </Link>
                    </div>
                  ) : null}
                  {!item.resolved_task_title && item.action_path ? (
                    <div className={styles.interactionMeta}>
                      Resolution path:{' '}
                      <Link href={item.action_path} className={styles.historyLink}>
                        Open record
                      </Link>
                    </div>
                  ) : null}
                </div>
              ))
          ) : (
            <div className={styles.emptyState}>Once recommendations are marked done or snoozed, the history will appear here.</div>
          )}
        </div>
      </section>

      <section className={styles.panel}>
        <div className={styles.sectionHeader}>
          <h2>Attached MLS Opportunities</h2>
          <span>{mlsOpportunities.length} linked</span>
        </div>
        <div className={styles.cardList}>
          {mlsOpportunities.length ? (
            mlsOpportunities.map((opportunity) => (
              <div key={opportunity.id} className={styles.infoCard}>
                <span>{opportunity.address}</span>
                <strong>{currency.format(opportunity.list_price || 0)} · {opportunity.score}/100</strong>
                <div className={styles.actions}>
                  <ScoreBadge value={opportunity.score_label} variant={opportunity.priority} />
                  <Link href="/mls" className={styles.secondaryAction}>Open MLS</Link>
                </div>
              </div>
            ))
          ) : (
            <div className={styles.emptyState}>Attach MLS opportunities from the MLS browser to keep buyer-fit inventory visible here.</div>
          )}
        </div>
      </section>

      <section className={styles.section}>
        <div className={styles.sectionHeader}>
          <h2>MLS Shortlist For This Lead</h2>
          <span>{mlsMatches.length} candidate matches</span>
        </div>
        <div className={styles.cardList}>
          {mlsMatches.length ? (
            mlsMatches.map((match) => (
              <article key={`${match.mls_id}-${match.lead_id}`} className={styles.matchCard}>
                <div className={styles.matchTop}>
                  <div>
                    <div className={styles.leadName}>{match.address}</div>
                    <div className={styles.leadMeta}>
                      {match.city || 'Market'} · {match.status || 'Unknown status'} · {currency.format(match.list_price || 0)}
                    </div>
                  </div>
                  <div className={styles.leadRight}>
                    <ScoreBadge value={`${match.score}/100`} variant={match.priority} />
                    <div className={styles.leadMeta}>{match.source_view_name || 'Live MLS match'}</div>
                  </div>
                </div>
                <div className={styles.matchSummary}>{match.summary}</div>
                <div className={styles.actions}>
                  <button type="button" className={styles.secondaryAction} onClick={() => trackMatch(match)} disabled={saving}>Track</button>
                  <button type="button" className={styles.secondaryAction} onClick={() => createShowingTask(match)} disabled={saving}>Create Showing Task</button>
                  <button type="button" className={styles.secondaryAction} onClick={() => promoteMatch(match)} disabled={saving}>Promote</button>
                  <button type="button" className={styles.primaryAction} onClick={() => draftMatchOutreach(match)} disabled={saving}>Draft Outreach</button>
                </div>
              </article>
            ))
          ) : (
            <div className={styles.emptyState}>No live MLS shortlist is available for this lead right now. Save MLS searches and refine lead preferences to improve matching.</div>
          )}
        </div>
      </section>

      <section className={styles.panel}>
        <div className={styles.sectionHeader}>
          <h2>MLS Activity</h2>
          <span>{mlsActivity.length} recent events</span>
        </div>
        <div className={styles.cardList}>
          {mlsActivity.length ? (
            mlsActivity.map((event) => (
              <article key={event.id} className={styles.matchCard}>
                <div className={styles.matchTop}>
                  <div>
                    <div className={styles.leadName}>{event.title}</div>
                    <div className={styles.leadMeta}>{event.watch_name} · {new Date(event.created_at).toLocaleString()}</div>
                  </div>
                  <ScoreBadge value={event.priority} variant={event.priority} />
                </div>
                <div className={styles.matchSummary}>{event.summary}</div>
              </article>
            ))
          ) : (
            <div className={styles.emptyState}>No MLS watch events have been recorded for this lead yet.</div>
          )}
        </div>
      </section>
    </main>
  );
}

function getLeadTemplates(lead: LeadDetail): LeadTemplate[] {
  if (lead.stage === 'new') {
    return [
      { title: `Intro call with ${lead.name}`, notes: 'Reach out, confirm buying timeline, and qualify financing readiness.', priority: lead.heat_score === 'hot' ? 'high' : 'medium' },
      { title: `Send welcome listings to ${lead.name}`, notes: 'Share a curated starter set of listings that match stated preferences.', priority: 'medium' },
    ];
  }
  if (lead.stage === 'contacted') {
    return [
      { title: `Confirm preferences with ${lead.name}`, notes: 'Refine city, budget, beds, baths, and non-negotiables before the next search pass.', priority: 'medium' },
      { title: `Book buyer consult with ${lead.name}`, notes: 'Lock a consult time and align on timeline plus financing status.', priority: 'high' },
    ];
  }
  if (lead.stage === 'touring') {
    return [
      { title: `Schedule showing follow-up for ${lead.name}`, notes: 'Capture showing feedback and identify next tours or objections to solve.', priority: 'high' },
      { title: `Prepare shortlist for ${lead.name}`, notes: 'Refine the active property shortlist based on recent touring reactions.', priority: 'medium' },
    ];
  }
  if (lead.stage === 'offer') {
    return [
      { title: `Review offer package with ${lead.name}`, notes: 'Confirm earnest money, contingencies, timeline, and lender readiness.', priority: 'high' },
      { title: `Check negotiation status for ${lead.name}`, notes: 'Follow up on the current offer and identify the next leverage point.', priority: 'high' },
    ];
  }
  return [
    { title: `Request testimonial from ${lead.name}`, notes: 'Ask for a review, referral, or testimonial while the experience is still fresh.', priority: 'medium' },
    { title: `Set nurture reminder for ${lead.name}`, notes: 'Keep the relationship warm for referrals or future transactions.', priority: 'low' },
  ];
}
