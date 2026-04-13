import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import type { LeadTransactionCoordinatorResponse } from '@/types/dashboard';
import DealTimelinePanel from './DealTimelinePanel';

const payload: LeadTransactionCoordinatorResponse = {
  type: 'transaction_coordinator',
  lead_id: 1,
  active: true,
  activation_reasons: ['stage_offer'],
  generated_at: new Date().toISOString(),
  health: {
    status: 'yellow',
    label: 'Yellow / Needs Attention',
    summary: 'The transaction needs attention because some coverage or follow-up work is still unclear.',
    reasons: ['Key disclosure coverage still needs review.'],
    top_risks: ['Disclosure packet is unclear'],
    next_deadline: '2026-04-12',
    missing_item_count: 2,
    stale_activity: false,
  },
  document_coverage: {
    summary: 'Found 2 document concepts clearly, 0 likely found, 1 unclear, and 0 not found in extracted text.',
    counts: {
      found: 2,
      likely_found: 0,
      unclear: 1,
      not_found: 0,
    },
    concepts: [
      {
        concept: 'purchase_agreement',
        label: 'Purchase Agreement',
        status: 'found',
        source_document_ids: ['doc1'],
        source_document_names: ['purchase_agreement.pdf'],
        evidence_snippets: ['Purchase agreement found.'],
        should_verify: false,
        recommendation: null,
      },
      {
        concept: 'tds',
        label: 'TDS',
        status: 'unclear',
        source_document_ids: ['doc2'],
        source_document_names: ['seller_disclosures.pdf'],
        evidence_snippets: ['TDS should verify.'],
        should_verify: true,
        recommendation: 'Verify whether the TDS appears in the packet.',
      },
    ],
    follow_up_recommendations: ['Verify whether the TDS appears in the packet.'],
  },
  obligations: [
    {
      id: 'obligation-1',
      title: 'Inspection contingency deadline',
      due_date: '2026-04-12',
      status: 'due_soon',
      source: 'document',
      description: 'Inspection contingency extracted from the purchase agreement.',
      has_task_coverage: false,
      days_until_due: 1,
    },
  ],
  risks: [
    {
      id: 'r1',
      severity: 'medium',
      title: 'Disclosure packet is unclear',
      description: 'Some disclosure concepts are still unclear in extracted text.',
      reason: 'TDS should verify.',
      suggested_action: 'Verify the packet and request the missing pages if needed.',
      signal: 'tc_tds',
    },
  ],
  missing_items: [
    {
      id: 'ma1',
      category: 'document_coverage',
      title: 'Verify TDS',
      description: 'TDS is unclear in extracted text.',
      reason: 'Verify whether the TDS appears in the packet.',
      severity: 'medium',
      status: 'should_verify',
      preferred_action_kind: 'task',
      suggested_prompt: 'Create a task to verify the TDS packet.',
    },
  ],
  next_actions: [
    {
      id: 'na1',
      title: 'Track inspection contingency deadline',
      description: 'This deadline is approaching and does not appear to have open task coverage.',
      priority: 'high',
      action_kind: 'task',
      suggested_prompt: 'Create a task to track the inspection contingency.',
      source: 'transaction_coordinator',
      auto_action_eligible: true,
      external_requires_approval: false,
    },
  ],
  communication_draft_needs: [],
  quick_actions: [],
  timeline: [
    {
      id: 'timeline-1',
      title: 'Inspection contingency deadline',
      type: 'deadline',
      date: '2026-04-12',
      status: 'upcoming',
      description: 'Inspection contingency extracted from the contract.',
      source: 'deal_timeline',
    },
  ],
  documents: [
    {
      document_id: 'doc1',
      filename: 'purchase_agreement.pdf',
      uploaded_at: '2026-04-08T10:00:00Z',
      document_type: 'purchase_agreement',
      document_type_label: 'Purchase Agreement',
      summary: 'Purchase agreement with key dates and contingencies.',
      deadlines: [{ title: 'Close of Escrow', date: '2026-04-30', description: 'Closing date extracted.' }],
      action_items: [{ title: 'Track contingency removals', description: 'Monitor inspection and loan contingencies.', priority: 'high' }],
      ocr_required: false,
    },
  ],
};

describe('DealTimelinePanel', () => {
  it('renders health, coverage, and obligations', () => {
    render(<DealTimelinePanel data={payload} onActionPrompt={jest.fn()} />);

    expect(screen.getByText('Transaction Coordinator')).toBeInTheDocument();
    expect(screen.getByText('Yellow / Needs Attention')).toBeInTheDocument();
    expect(screen.getByText('Inspection contingency deadline')).toBeInTheDocument();
    expect(screen.getByText('Document Coverage')).toBeInTheDocument();
    expect(screen.getByText('Verify TDS')).toBeInTheDocument();
    expect(screen.getAllByText('Purchase Agreement').length).toBeGreaterThan(0);
  });

  it('forwards assistant prompts from action buttons', () => {
    const onActionPrompt = jest.fn();
    render(<DealTimelinePanel data={payload} onActionPrompt={onActionPrompt} />);

    fireEvent.click(screen.getAllByRole('button', { name: 'Create Task' })[0]);
    expect(onActionPrompt).toHaveBeenCalledWith('Create a task to verify the TDS packet.');
  });
});
