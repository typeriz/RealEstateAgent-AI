import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';
import type { ComponentProps } from 'react';

import CommandCenterHeader from './CommandCenterHeader';

jest.mock('./AssistantStatusBadge', () => () => <div>Status badge</div>);

describe('CommandCenterHeader', () => {
  function renderHeader(overrides?: Partial<ComponentProps<typeof CommandCenterHeader>>) {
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
        {...overrides}
      />,
    );

    return {
      onOpenThreads,
      onOpenBrief,
      onTogglePinCurrent,
      onNewChat,
    };
  }

  it('shows only the title and primary action until the overflow menu opens', () => {
    renderHeader();

    expect(screen.getByText('Client follow-up draft')).toBeInTheDocument();
    expect(screen.getByLabelText('Thread actions')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'New Chat' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'More thread options' })).toBeInTheDocument();
    expect(screen.queryByRole('dialog', { name: 'Thread options' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Threads/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Overview' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Pin' })).not.toBeInTheDocument();
  });

  it('opens the overflow menu and preserves the thread actions and metadata', () => {
    const { onOpenThreads, onOpenBrief, onTogglePinCurrent, onNewChat } = renderHeader();

    fireEvent.click(screen.getByRole('button', { name: 'New Chat' }));
    expect(onNewChat).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    expect(screen.getByRole('dialog', { name: 'Thread options' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Threads/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Overview' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Pin' })).toBeInTheDocument();
    expect(screen.getByText('Status badge')).toBeInTheDocument();
    expect(screen.getByText('Assist Mode')).toBeInTheDocument();
    expect(screen.getByText(/Updated /i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Threads/i }));
    expect(onOpenThreads).toHaveBeenCalled();
    expect(screen.queryByRole('dialog', { name: 'Thread options' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    fireEvent.click(screen.getByRole('button', { name: 'Overview' }));
    expect(onOpenBrief).toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    fireEvent.click(screen.getByRole('button', { name: 'Pin' }));
    expect(onTogglePinCurrent).toHaveBeenCalled();
  });

  it('shows the pinned state label inside the overflow menu', () => {
    renderHeader({ activePinned: true });

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    expect(screen.getByRole('button', { name: 'Pinned' })).toBeInTheDocument();
  });

  it('closes the overflow menu on outside click and Escape', () => {
    renderHeader();

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    expect(screen.getByRole('dialog', { name: 'Thread options' })).toBeInTheDocument();

    fireEvent.mouseDown(document.body);
    expect(screen.queryByRole('dialog', { name: 'Thread options' })).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));
    expect(screen.getByRole('dialog', { name: 'Thread options' })).toBeInTheDocument();

    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.queryByRole('dialog', { name: 'Thread options' })).not.toBeInTheDocument();
  });

  it('hides malformed timestamps instead of rendering Invalid Date', () => {
    renderHeader({
      preferences: null,
      session: {
        id: 'session-1',
        title: 'Client follow-up draft',
        route: '/command-center',
        entity_context: {},
        summary: null,
        created_at: '',
        updated_at: 'not-a-date',
        attachments: [],
        messages: [],
      },
      threadCount: 1,
    });

    fireEvent.click(screen.getByRole('button', { name: 'More thread options' }));

    expect(screen.queryByText(/Updated Invalid Date/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Updated /i)).not.toBeInTheDocument();
  });
});

