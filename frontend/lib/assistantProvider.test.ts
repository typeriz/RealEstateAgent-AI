import { normalizeAssistantPreferences, normalizeAssistantProviderStatus } from './assistantProvider';

describe('assistantProvider normalization', () => {
  it('normalizes legacy provider status to Ziza', () => {
    const normalized = normalizeAssistantProviderStatus({
      selected_provider: 'openrouter',
      selected_model: 'qwen/qwen3-next-80b-a3b-instruct:free',
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'openrouter',
          label: 'OpenRouter',
          configured: true,
          healthy: true,
          selected: true,
          model: 'qwen/qwen3-next-80b-a3b-instruct:free',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: true,
          },
        },
      ],
    });

    expect(normalized?.selected_provider).toBe('ollama');
    expect(normalized?.selected_model).toBe('gemma4:e4b');
    expect(normalized?.providers[0].label).toBe('Ziza');
  });

  it('normalizes legacy preferences to Ziza defaults', () => {
    const normalized = normalizeAssistantPreferences({
      preferred_provider: 'openrouter',
      preferred_model: 'qwen/qwen3-next-80b-a3b-instruct:free',
      preferred_ollama_model: null,
      assistant_name: 'Harbor',
      tone_style: 'warm',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    });

    expect(normalized?.preferred_provider).toBe('ollama');
    expect(normalized?.preferred_model).toBe('gemma4:e4b');
  });
});
