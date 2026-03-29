import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import type { DealTimelineResponse } from '@/types/dashboard';
import DealTimelinePanel from './DealTimelinePanel';

const payload: DealTimelineResponse = {
  type: 'deal_timeline',
  lead_id: 1,
  generated_at: new Date().toISOString(),
  summary: {
    lead_id: 1,
    lead_name: 'Timeline Buyer',
    stage: 'offer',
    headline: 'Timeline Buyer is currently in Offer. Next up: Inspection Contingency on 2026-04-12.',
    next_up_title: 'Inspection Contingency',
    next_up_date: '2026-04-12',
    upcoming_count: 3,
    overdue_count: 1,
    risk_count: 2,
    missing_action_count: 2,
    last_activity_at: new Date().toISOString(),
    document_count: 1,
  },
  timeline: [
    {
      id: 'deadline-1',
      type: 'deadline',
      title: 'Inspection Contingency',
      date: '2026-04-12',
      status: 'upcoming',
      source: 'document',
      importance: 'high',
      description: 'Inspection contingency extracted from the purchase agreement.',
      metadata: {},
    },
    {
      id: 'task-1',
      type: 'task',
      title: 'Collect preapproval letter',
      date: '2026-04-10',
      status: 'overdue',
      source: 'task',
      importance: 'high',
      description: 'Still waiting on lender confirmation.',
      metadata: {},
    },
  ],
  milestones: [
    { id: 'm1', label: 'Purchase agreement on file', status: 'completed', date: '2026-04-08', source: 'document', details: 'Contract uploaded.' },
    { id: 'm2', label: 'Close of Escrow', status: 'upcoming', date: '2026-04-30', source: 'document', details: 'Closing date extracted.' },
  ],
  risks: [
    {
      id: 'r1',
      severity: 'high',
      title: 'Overdue task: Collect preapproval letter',
      description: 'This task is overdue and may block financing progress.',
      reason: 'Due date already passed.',
      suggested_action: 'Update the task and move it forward.',
      suggested_prompt: 'Update the overdue task for Timeline Buyer.',
    },
  ],
  missing_actions: [
    {
      id: 'ma1',
      title: 'Track Inspection Contingency',
      description: 'No open task appears to be tracking the contingency.',
      reason: 'Deadline is close.',
      severity: 'medium',
      preferred_action_kind: 'task',
      suggested_prompt: 'Create a task to track the inspection contingency.',
      due_date: '2026-04-12',
    },
  ],
  next_best_actions: [
    {
      id: 'na1',
      title: 'Track Inspection Contingency',
      rationale: 'No task exists for the upcoming contingency deadline.',
      priority: 'high',
      kind: 'task',
      suggested_prompt: 'Create a task to track the inspection contingency.',
      due_date: '2026-04-12',
      source: 'timeline_intelligence',
    },
    {
      id: 'na2',
      title: 'Follow up after showing',
      rationale: 'A recent showing has no logged follow-up yet.',
      priority: 'medium',
      kind: 'message',
      suggested_prompt: 'Draft a follow-up message after the recent showing.',
      source: 'timeline_intelligence',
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
  it('renders risks, milestones, and next actions', () => {
    render(<DealTimelinePanel data={payload} onActionPrompt={jest.fn()} />);

    expect(screen.getByText('Where the deal stands')).toBeInTheDocument();
    expect(screen.getByText('Purchase agreement on file')).toBeInTheDocument();
    expect(screen.getByText('Overdue task: Collect preapproval letter')).toBeInTheDocument();
    expect(screen.getAllByText('Track Inspection Contingency').length).toBeGreaterThan(0);
    expect(screen.getByText('Missing Actions')).toBeInTheDocument();
    expect(screen.getAllByText('Purchase Agreement').length).toBeGreaterThan(0);
  });

  it('forwards assistant prompts from action buttons', () => {
    const onActionPrompt = jest.fn();
    render(<DealTimelinePanel data={payload} onActionPrompt={onActionPrompt} />);

    fireEvent.click(screen.getAllByRole('button', { name: 'Create Task' })[0]);
    expect(onActionPrompt).toHaveBeenCalledWith('Create a task to track the inspection contingency.');
  });
});
