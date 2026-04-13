import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import CommandCenterHeader from './CommandCenterHeader';

jest.mock('./AssistantStatusBadge', () => () => <div>Status badge</div>);

describe('CommandCenterHeader', () => {
  it('renders the active thread title and exposes compact workspace actions', () => {
    const onOpenThreads = jest.fn();
    const onOpenBrief = jest.fn();
    const onTogglePinCurrent = jest.fn();
    const onNewChat = jest.fn();

    render(
      <CommandCenterHeader
        status={null}
        preferences={{
          preferred_provider: 'ollama',
          preferred_model: 'gemma4-26b-unsloth:latest',
          assistant_name: 'Ziza',
          tone_style: 'warm',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
          learning_enabled: true,
        }}
        session={{
          id: 'session-1',
          title: 'Client follow-up draft',
          route: '/command-center',
          entity_context: {},
          summary: null,
          created_at: '2026-03-31T09:00:00.000Z',
          updated_at: '2026-03-31T10:00:00.000Z',
          attachments: [],
          messages: [],
        }}
        onNewChat={onNewChat}
        onOpenThreads={onOpenThreads}
        onOpenBrief={onOpenBrief}
        onOpenSession={jest.fn()}
        threadCount={4}
        activePinned={false}
        onTogglePinCurrent={onTogglePinCurrent}
      />,
    );

    expect(screen.getByText('Client follow-up draft')).toBeInTheDocument();
    expect(screen.getByLabelText('Thread actions')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Threads (4)' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Overview' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pin' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'New Chat' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Threads (4)' }));
    fireEvent.click(screen.getByRole('button', { name: 'Overview' }));
    fireEvent.click(screen.getByRole('button', { name: 'Pin' }));
    fireEvent.click(screen.getByRole('button', { name: 'New Chat' }));

    expect(onOpenThreads).toHaveBeenCalled();
    expect(onOpenBrief).toHaveBeenCalled();
    expect(onTogglePinCurrent).toHaveBeenCalled();
    expect(onNewChat).toHaveBeenCalled();
  });

  it('hides malformed timestamps instead of rendering Invalid Date', () => {
    render(
      <CommandCenterHeader
        status={null}
        preferences={null}
        session={{
          id: 'session-1',
          title: 'Client follow-up draft',
          route: '/command-center',
          entity_context: {},
          summary: null,
          created_at: '',
          updated_at: 'not-a-date',
          attachments: [],
          messages: [],
        }}
        onNewChat={jest.fn()}
        onOpenThreads={jest.fn()}
        onOpenBrief={jest.fn()}
        onOpenSession={jest.fn()}
        threadCount={1}
        activePinned={false}
        onTogglePinCurrent={jest.fn()}
      />,
    );

    expect(screen.queryByText(/Updated Invalid Date/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Updated /i)).not.toBeInTheDocument();
  });
});
