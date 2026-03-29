import '@testing-library/jest-dom';
import { fireEvent, render, screen } from '@testing-library/react';

import CommandCenterHeader from './CommandCenterHeader';

jest.mock('./AssistantStatusBadge', () => () => <div>Status</div>);
jest.mock('../ThemeToggle', () => () => <div>Theme</div>);

describe('CommandCenterHeader', () => {
  it('shows and saves assistant auto mode preferences', async () => {
    const onSavePreferences = jest.fn().mockResolvedValue(undefined);

    render(
      <CommandCenterHeader
        status={{
          selected_provider: 'ollama',
          selected_model: 'qwen3.5:9b',
          fallback_provider: 'ollama',
          providers: [
            {
              id: 'ollama',
              label: 'Ollama',
              configured: true,
              healthy: true,
              selected: true,
              model: 'qwen3.5:9b',
              capabilities: {
                supports_streaming: true,
                supports_json_mode: true,
                supports_native_tool_calling: false,
              },
            },
          ],
        }}
        preferences={{
          preferred_provider: 'ollama',
          preferred_model: 'qwen3.5:9b',
          assistant_name: 'Ziza',
          tone_style: 'warm',
          confirm_high_risk_actions: true,
          assistant_auto_mode: 'assist',
        }}
        session={null}
        onNewChat={jest.fn()}
        onSavePreferences={onSavePreferences}
        onOpenThreads={jest.fn()}
        threadCount={3}
        activePinned={false}
        onTogglePinCurrent={jest.fn()}
      />,
    );

    expect(screen.getByRole('button', { name: 'Assist Mode' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Provider' }));
    fireEvent.change(screen.getByDisplayValue('Assist Mode'), { target: { value: 'auto' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));

    expect(onSavePreferences).toHaveBeenCalledWith(expect.objectContaining({
      assistant_auto_mode: 'auto',
    }));
  });
});
