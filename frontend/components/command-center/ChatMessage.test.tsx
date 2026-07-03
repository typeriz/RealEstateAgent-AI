import '@testing-library/jest-dom';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import type { AssistantAttachment, AssistantTranscriptMessage } from '@/types/dashboard';
import ChatMessage from './ChatMessage';

jest.mock('next/navigation', () => ({
  useRouter: () => ({ push: jest.fn() }),
}));

jest.mock('@/lib/assistantWorkflow', () => ({
  dispatchAssistantWorkflow: jest.fn(),
  persistAssistantWorkflow: jest.fn(),
}));

function baseMessage(actions: AssistantTranscriptMessage['actions']): AssistantTranscriptMessage {
  return {
    id: 'm1',
    role: 'assistant',
    content: 'Running scenarios now.',
    suggested_prompts: [],
    actions,
    attachments: [],
    created_at: new Date().toISOString(),
  };
}

describe('ChatMessage mortgage rendering', () => {
  it('hides malformed message timestamps instead of rendering Invalid Date', () => {
    const message = {
      ...baseMessage([]),
      created_at: '',
    };

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.queryByText('Invalid Date')).not.toBeInTheDocument();
  });

  it('renders failed lead email actions as failure cards without a send button', () => {
    const message = baseMessage([
      {
        id: 'failed-email',
        tool_name: 'sendLeadMessage',
        title: 'sendLeadMessage failed',
        description: "I couldn't find a lead matching 'rzwan aziz subject whats' in your team.",
        status: 'failed',
        requires_confirmation: false,
        result_payload: {
          error: "I couldn't find a lead matching 'rzwan aziz subject whats' in your team.",
          execution: {
            risk: 'high',
            auto_mode: 'assist',
            auto_executed: false,
            label: 'Awaiting approval (high risk)',
          },
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('sendLeadMessage failed')).toBeInTheDocument();
    expect(screen.getByText(/couldn't find a lead matching/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument();
  });

  it('renders completed email actions with a sent confirmation state', () => {
    const message = baseMessage([
      {
        id: 'sent-email',
        tool_name: 'sendLeadMessage',
        title: 'Follow-up for rzwan aziz',
        description: 'Email sent successfully.',
        status: 'completed',
        requires_confirmation: false,
        route: '/mail',
        result_payload: {
          channel: 'email',
          subject: 'Follow-up for rzwan aziz',
          body: 'whats up Jordan!',
          execution: {
            risk: 'high',
            auto_mode: 'assist',
            auto_executed: false,
            label: 'Awaiting approval (high risk)',
          },
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Sent Email')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Sent' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument();
  });

  it('renders grounded knowledge-base answers and matched entries', () => {
    const message = baseMessage([
      {
        id: 'kb1',
        tool_name: 'searchCaliforniaRealEstateKnowledgeBase',
        title: 'California Real Estate Knowledge Base',
        description: 'Found 5 grounded California real estate knowledge matches.',
        status: 'completed',
        requires_confirmation: false,
        result_payload: {
          type: 'knowledge_base_search',
          query: 'If a buyer backs out, what happens to the earnest money deposit?',
          answer: 'An earnest money deposit is not automatically forfeited just because a buyer backs out. What happens usually depends on the contract terms, contingencies, and whether the buyer had a valid contractual basis to cancel.\n\nThis is informational, not legal advice.',
          fallback_mode: 'hybrid',
          items: [
            {
              id: 'ca_re_0201',
              term_coverage: 0.72,
              topic: 'Contracts',
              subtopic: 'Earnest Money Deposit',
              question: 'What happens to an earnest money deposit if a buyer cancels a transaction?',
              answer: 'The outcome depends on the purchase contract, contingency status, and whether the parties agree on release of funds.',
              practical_note: 'Agents should review contingency timelines and direct clients to the contract terms and escrow instructions.',
              match_reasons: ['question phrase match', 'matched subtopic'],
              tags: ['contracts', 'emd', 'contingency'],
            },
          ],
          sources: [
            {
              title: 'California purchase contract guidance',
              url: 'https://example.com/emd',
              domain: 'example.com',
              snippet: 'The handling of earnest money usually depends on contingencies, cancellation rights, and escrow release instructions.',
            },
          ],
          no_results: false,
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('California Real Estate Knowledge Base')).toBeInTheDocument();
    expect(screen.getByText(/An earnest money deposit is not automatically forfeited/)).toBeInTheDocument();
    expect(screen.getByText('Earnest Money Deposit')).toBeInTheDocument();
    expect(screen.getByText(/What happens to an earnest money deposit if a buyer cancels a transaction/)).toBeInTheDocument();
    expect(screen.getByText(/The outcome depends on the purchase contract/)).toBeInTheDocument();
    expect(screen.getByText('KB + web fallback')).toBeInTheDocument();
    expect(screen.getByText('Web Sources')).toBeInTheDocument();
    expect(screen.getByText('Open source')).toBeInTheDocument();
  });

  it('shows document follow-through controls for uploaded pdf attachments', async () => {
    const user = userEvent.setup();
    const onAttachmentPrompt = jest.fn();
    const attachment: AssistantAttachment = {
      id: 'att-1',
      source: 'upload',
      file_name: 'disclosures.pdf',
      original_filename: 'disclosures.pdf',
      kind: 'pdf',
      size_bytes: 4096,
      content_type: 'application/pdf',
      url: 'https://example.com/disclosures.pdf',
      caption: 'Disclosure packet uploaded.',
      created_at: new Date().toISOString(),
    };
    const message = {
      ...baseMessage([]),
      attachments: [attachment],
    };

    render(<ChatMessage message={message} onAttachmentPrompt={onAttachmentPrompt} />);

    expect(screen.getByText('Analysis-ready')).toBeInTheDocument();
    expect(screen.getByText('Thread context preserved')).toBeInTheDocument();
    expect(screen.getByText(/This thread can keep using it for summary, key dates, and follow-up actions/)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Compare to CA guidance' }));
    expect(onAttachmentPrompt).toHaveBeenCalledWith(
      'Compare this document to the California real estate knowledge base: disclosures.pdf',
    );
  });

  it('renders combined multi-scenario mortgage comparison from multiple actions', () => {
    const message = baseMessage([
      {
        id: 'a1',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $5,122.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '30-Year Fixed',
          scenario_type: 'fixed',
          annual_rate_percent: 6.5,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 5122,
        },
      },
      {
        id: 'a2',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $7,180.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '15-Year Fixed',
          scenario_type: 'fixed',
          annual_rate_percent: 6.1,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 7180,
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Mortgage scenarios compared')).toBeInTheDocument();
    expect(screen.getByText('30-Year Fixed')).toBeInTheDocument();
    expect(screen.getByText('15-Year Fixed')).toBeInTheDocument();
  });

  it('renders ARM note when mortgage scenario is ARM', () => {
    const message = baseMessage([
      {
        id: 'a3',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenario calculated',
        description: 'Estimated total monthly payment is $4,980.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          scenario_label: '5/6 ARM',
          scenario_type: 'arm',
          annual_rate_percent: 5.75,
          loan_amount: 821000,
          down_payment_percent: 31.6,
          total_monthly_payment: 4980,
          arm_note: 'Initial rate shown; payment may adjust after fixed period.',
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('5/6 ARM')).toBeInTheDocument();
    expect(screen.getByText('Initial rate shown; payment may adjust after fixed period.')).toBeInTheDocument();
  });

  it('renders batch mortgage scenario payloads with fixed and ARM cards', () => {
    const message = baseMessage([
      {
        id: 'batch-finance',
        tool_name: 'calculateMortgageScenario',
        title: 'Mortgage scenarios compared',
        description: 'Compared 4 scenarios.',
        status: 'completed',
        requires_confirmation: false,
        route: '/finance',
        result_payload: {
          type: 'finance_scenarios',
          scenarios: [
            {
              label: '30-Year Fixed',
              scenario_type: 'fixed',
              annual_rate_percent: 6.5,
              loan_amount: 821000,
              down_payment_percent: 31.6,
              total_monthly_payment: 5122,
              principal_and_interest: 5190,
              taxes_and_insurance: 0,
              monthly_hoa: 0,
            },
            {
              label: '15-Year Fixed',
              scenario_type: 'fixed',
              annual_rate_percent: 6.1,
              loan_amount: 821000,
              down_payment_percent: 31.6,
              total_monthly_payment: 7180,
              principal_and_interest: 7050,
              taxes_and_insurance: 0,
              monthly_hoa: 0,
            },
            {
              label: '5/6 ARM',
              scenario_type: 'arm',
              annual_rate_percent: 5.75,
              loan_amount: 821000,
              down_payment_percent: 31.6,
              total_monthly_payment: 4860,
              principal_and_interest: 4790,
              taxes_and_insurance: 0,
              monthly_hoa: 0,
              arm_note: 'Initial rate shown; payment may adjust after fixed period.',
            },
          ],
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Mortgage scenarios compared')).toBeInTheDocument();
    expect(screen.getByText('30-Year Fixed')).toBeInTheDocument();
    expect(screen.getByText('15-Year Fixed')).toBeInTheDocument();
    expect(screen.getByText('5/6 ARM')).toBeInTheDocument();
    expect(screen.getAllByText('P + I')).toHaveLength(3);
    expect(screen.getAllByText('Taxes/Ins')).toHaveLength(3);
    expect(screen.getByText('Initial rate shown; payment may adjust after fixed period.')).toBeInTheDocument();
  });

  it('renders document comparison findings with statuses and evidence', () => {
    const message = baseMessage([
      {
        id: 'cmp1',
        tool_name: 'compareDocumentToKnowledgeBase',
        title: 'Document comparison: disclosures.pdf',
        description: 'disclosures.pdf appears to clearly cover Transfer Disclosure Statement.',
        status: 'completed',
        requires_confirmation: false,
        result_payload: {
          type: 'document_kb_comparison',
          filename: 'disclosures.pdf',
          summary: 'disclosures.pdf appears to clearly cover Transfer Disclosure Statement and likely touches Seller Property Questionnaire.',
          status_counts: {
            found: 1,
            likely_found: 1,
            unclear: 0,
            not_found: 1,
          },
          coverage: [
            {
              concept: 'Transfer Disclosure Statement',
              topic: 'Disclosures',
              status: 'found',
              reason: 'The extracted text explicitly references transfer disclosure statement.',
              evidence_snippet: 'Disclosure package includes Transfer Disclosure Statement for the property.',
            },
            {
              concept: 'Natural Hazard Disclosure',
              topic: 'Disclosures',
              status: 'not_found',
              reason: 'Natural Hazard Disclosure was not clearly identified in the extracted text.',
              evidence_snippet: '',
            },
          ],
          follow_up_suggestions: [
            'Verify whether Natural Hazard Disclosure appears elsewhere in the packet, appendices, or scanned pages.',
          ],
          recommended_actions: [
            {
              tool_name: 'createTask',
              arguments: {
                title: 'Verify Natural Hazard Disclosure in disclosures.pdf',
              },
            },
          ],
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Document comparison: disclosures.pdf')).toBeInTheDocument();
    expect(screen.getByText('Transfer Disclosure Statement')).toBeInTheDocument();
    expect(screen.getByText('Natural Hazard Disclosure')).toBeInTheDocument();
    expect(screen.getByText('Found: 1')).toBeInTheDocument();
    expect(screen.getByText('Not Found: 1')).toBeInTheDocument();
    expect(screen.getByText(/Disclosure package includes Transfer Disclosure Statement/)).toBeInTheDocument();
  });

  it('renders page review cards with next-step prompt buttons', async () => {
    const user = userEvent.setup();
    const onAttachmentPrompt = jest.fn();
    const message = baseMessage([
      {
        id: 'page-review',
        tool_name: 'reviewCurrentPage',
        title: 'Workspace review',
        description: 'Workspace is focused on 555 Studio Lane.',
        status: 'completed',
        requires_confirmation: false,
        route: '/workspace',
        result_payload: {
          type: 'page_review',
          assistant_answer: 'Workspace is focused on 555 Studio Lane.',
          page: {
            title: 'Workspace',
            route: '/workspace',
            focus: '555 Studio Lane',
          },
          key_sections: [
            { title: 'Listing context', summary: '555 Studio Lane · Fremont' },
            { title: 'Draft workspace', summary: 'Draft copy is ready for review.' },
          ],
          findings: ['The workspace is focused on 555 Studio Lane.'],
          recommended_next_steps: ['Review the selected listing for missing facts or verification gaps.'],
          suggested_prompts: [
            { label: 'Prepare listing copy', prompt: 'Prepare listing copy from what is on this page.' },
          ],
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={onAttachmentPrompt} />);

    expect(screen.getByText('Workspace')).toBeInTheDocument();
    expect(screen.getByText('Draft workspace')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Prepare listing copy' }));
    expect(onAttachmentPrompt).toHaveBeenCalledWith('Prepare listing copy from what is on this page.');
  });

  it('renders type-aware document analysis card with highlights and deadlines', () => {
    const message = baseMessage([
      {
        id: 'doc1',
        tool_name: 'analyzeDocumentIntelligence',
        title: 'Document analysis: purchase_agreement.pdf',
        description: 'This appears to be a purchase agreement.',
        status: 'completed',
        requires_confirmation: false,
        result_payload: {
          type: 'document_intelligence',
          filename: 'purchase_agreement.pdf',
          document_type: 'purchase_agreement',
          document_type_label: 'Purchase Agreement',
          confidence: 0.91,
          summary: 'This appears to be a purchase agreement outlining price, deposit, contingencies, and closing timing.',
          key_highlights: [
            { label: 'Price', value: '$925,000' },
            { label: 'Deposit', value: '$25,000' },
            { label: 'Close of Escrow', value: '2026-04-30' },
          ],
          deadlines: [
            { title: 'Close of Escrow', date: '2026-04-30', description: 'Closing date referenced in the agreement.' },
          ],
          action_items: [
            { title: 'Track contingency removals', description: 'Monitor these contingencies: Inspection, Loan.', priority: 'high' },
          ],
          risks_or_uncertainties: ['Specific contingencies were not clearly identified in the extracted text.'],
          evidence_snippets: ['Purchase Price $925,000 with close of escrow on 2026-04-30.'],
          recommended_actions: [{ tool_name: 'createTask', arguments: { title: 'Close of Escrow' } }],
          compare_prompt: 'Compare this document to California real estate knowledge-base concepts: purchase_agreement.pdf',
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Document analysis: purchase_agreement.pdf')).toBeInTheDocument();
    expect(screen.getByText('Purchase Agreement')).toBeInTheDocument();
    expect(screen.getByText('91% confidence')).toBeInTheDocument();
    expect(screen.getAllByText('Close of Escrow').length).toBeGreaterThan(0);
    expect(screen.getByText(/Track contingency removals/)).toBeInTheDocument();
    expect(screen.getByText('Compare To KB')).toBeInTheDocument();
  });

  it('renders deal timeline intelligence card with risks and next actions', () => {
    const message = baseMessage([
      {
        id: 'timeline1',
        tool_name: 'getDealTimeline',
        title: 'Deal timeline: Timeline Buyer',
        description: 'Timeline Buyer is currently in Offer.',
        status: 'completed',
        requires_confirmation: false,
        route: '/leads/1',
        result_payload: {
          type: 'deal_timeline',
          summary: {
            stage: 'offer',
            headline: 'Timeline Buyer is currently in Offer. Next up: Inspection Contingency on 2026-04-12.',
            upcoming_count: 3,
            risk_count: 2,
            missing_action_count: 1,
            document_count: 1,
          },
          milestones: [
            { id: 'm1', label: 'Purchase agreement on file', status: 'completed', date: '2026-04-08' },
          ],
          risks: [
            {
              id: 'r1',
              severity: 'high',
              title: 'Overdue task: Collect preapproval letter',
              description: 'This task is overdue and may block financing progress.',
              suggested_prompt: 'Update the overdue task.',
            },
          ],
          missing_actions: [
            {
              id: 'mga1',
              title: 'Confirm contingency timeline',
              description: 'The purchase agreement is linked, but the contingency schedule is not clearly tracked yet.',
              severity: 'medium',
              preferred_action_kind: 'task',
              suggested_prompt: 'Create a task to confirm the contingency deadlines.',
            },
          ],
          next_best_actions: [
            {
              id: 'n1',
              title: 'Track Inspection Contingency',
              rationale: 'No task exists for the upcoming contingency deadline.',
              priority: 'high',
              kind: 'task',
              suggested_prompt: 'Create a task to track the inspection contingency.',
            },
          ],
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Deal timeline: Timeline Buyer')).toBeInTheDocument();
    expect(screen.getByText(/Timeline Buyer is currently in Offer/)).toBeInTheDocument();
    expect(screen.getByText(/Purchase agreement on file/)).toBeInTheDocument();
    expect(screen.getByText('Overdue task: Collect preapproval letter')).toBeInTheDocument();
    expect(screen.getByText('Confirm contingency timeline')).toBeInTheDocument();
    expect(screen.getByText('Track Inspection Contingency')).toBeInTheDocument();
  });

  it('shows auto-execution metadata for low-risk internal actions', () => {
    const message = baseMessage([
      {
        id: 'task1',
        tool_name: 'createTask',
        title: 'Task created',
        description: 'Follow-up task created for the lead.',
        status: 'completed',
        requires_confirmation: false,
        route: '/tasks',
        result_payload: {
          title: 'Follow up with Jamie Buyer',
          due_date: '2026-04-01T17:00:00Z',
          priority: 'medium',
          execution: {
            risk: 'low',
            auto_mode: 'assist',
            auto_executed: true,
            label: 'Auto-executed in Assist Mode (low risk)',
          },
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} />);

    expect(screen.getByText('Auto-executed')).toBeInTheDocument();
    expect(screen.getByText('Assist Mode')).toBeInTheDocument();
    expect(screen.getByText('Low risk')).toBeInTheDocument();
  });

  it('renders a managed download review card with attach and follow-up actions', async () => {
    const onPrompt = jest.fn();
    const user = userEvent.setup();
    const message = baseMessage([
      {
        id: 'download-review-1',
        tool_name: 'reviewManagedDownload',
        title: 'Download review: dummy-disclosure-package.pdf',
        description: 'The disclosure package clearly references TDS and agency disclosure.',
        status: 'completed',
        requires_confirmation: false,
        route: '/downloads?download=download-1&preview=1',
        entity_type: 'download',
        entity_id: 'download-1',
        result_payload: {
          type: 'download_review',
          preview_kind: 'pdf',
          assistant_answer: 'This looks like a disclosure package. It clearly references the Transfer Disclosure Statement and agency relationship disclosure.',
          summary: 'The disclosure package clearly references TDS and agency disclosure.',
          highlights: ['Transfer Disclosure Statement: found', 'Agency relationship disclosure: found'],
          excerpt: 'Disclosure package includes Transfer Disclosure Statement and agency relationship disclosure.',
          suggested_prompts: ['Compare that to California requirements', 'Attach that to an email draft'],
          download: {
            id: 'download-1',
            filename: 'dummy-disclosure-package.pdf',
            category: 'pdf',
            source_label: 'test_fixture',
          },
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={onPrompt} />);

    expect(screen.getByText('Download Review')).toBeInTheDocument();
    expect(screen.getByText('dummy-disclosure-package.pdf')).toBeInTheDocument();
    expect(screen.getByText(/Transfer Disclosure Statement: found/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Attach to Email' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Attach to Draft' }));
    expect(onPrompt).toHaveBeenCalledWith('Attach that to an email draft');
  });

  it('renders a download shortlist and sends the chosen follow-up prompt', async () => {
    const onPrompt = jest.fn();
    const user = userEvent.setup();
    const message = baseMessage([
      {
        id: 'download-candidates-1',
        tool_name: 'reviewManagedDownload',
        title: 'Choose a download to review',
        description: 'I found multiple plausible managed downloads.',
        status: 'completed',
        requires_confirmation: false,
        result_payload: {
          type: 'download_match_candidates',
          query: 'dummy disclosure',
          candidates: [
            {
              id: 'download-1',
              filename: 'dummy-disclosure-package.pdf',
              category: 'pdf',
              source_label: 'test_fixture',
              use_prompt: 'Review managed download download-1',
            },
            {
              id: 'download-2',
              filename: 'dummy-disclosure-package.xml',
              category: 'document',
              source_label: 'test_fixture',
              use_prompt: 'Review managed download download-2',
            },
          ],
        },
      },
    ]);

    render(<ChatMessage message={message} onAttachmentPrompt={onPrompt} />);

    expect(screen.getByText(/multiple managed downloads/i)).toBeInTheDocument();
    await user.click(screen.getAllByRole('button', { name: 'Use This File' })[0]);
    expect(onPrompt).toHaveBeenCalledWith('Review managed download download-1');
  });

  it('renders an embedded agent run card when the message carries runtime state', () => {
    const message = {
      ...baseMessage([]),
      content: 'Paused: Handle this lead',
      agent_run: {
        id: 'run-1',
        session_id: 'session-1',
        status: 'awaiting_approval',
        mode: 'assist',
        goal: {
          type: 'handle_lead',
          goal: 'Handle this lead',
          scope: 'Jamie Buyer',
          source_message: 'Handle this lead',
        },
        context: {},
        plan: {
          summary: 'Review Jamie Buyer, prepare the next task, and pause before sending outbound follow-up.',
          success_criteria: ['Lead context reviewed'],
          steps: [],
        },
        state: {
          status: 'awaiting_approval',
          current_step_index: 6,
          waiting_on: 'Stage the outbound follow-up',
          last_error: null,
        },
        steps: [
          {
            id: 'step-6',
            step_index: 6,
            step_type: 'approval',
            title: 'Stage the outbound follow-up',
            description: 'Pause before sending a message to Jamie Buyer.',
            status: 'waiting_approval',
            tool_name: 'sendLeadMessage',
            tool_arguments: { lead_reference: '1', channel: 'sms' },
            result_payload: { body: 'Hi Jamie, checking in.' },
            requires_approval: true,
            approval_action_id: 'step-6',
            created_at: new Date().toISOString(),
          },
        ],
        summary: {
          headline: 'Paused: Handle this lead',
          bullets: ['Create a follow-up task'],
          waiting_for: 'Stage the outbound follow-up',
        },
        pending_decision: {
          target_step_id: 'step-6',
          title: 'Stage the outbound follow-up',
          preview: { body: 'Hi Jamie, checking in.' },
        },
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        completed_at: null,
      },
    } as AssistantTranscriptMessage;

    render(<ChatMessage message={message} onAttachmentPrompt={jest.fn()} onRunDecision={jest.fn()} />);

    expect(screen.getByText('Agent Run')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Handle this lead' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeInTheDocument();
  });
});
