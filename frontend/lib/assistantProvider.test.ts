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
    expect(normalized?.selected_model).toBe('gemma4-26b-unsloth:latest');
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
    expect(normalized?.preferred_model).toBe('gemma4-26b-unsloth:latest');
  });

  it('replaces retired local model selections with the new default model', () => {
    const normalizedStatus = normalizeAssistantProviderStatus({
      selected_provider: 'ollama',
      selected_model: 'gemma4:26b',
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model: 'gemma4:26b',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: false,
          },
        },
      ],
    });
    const normalizedPreferences = normalizeAssistantPreferences({
      preferred_provider: 'ollama',
      preferred_model: 'gemma4:26b',
      preferred_ollama_model: 'gemma4:26b',
      assistant_name: 'Harbor',
      tone_style: 'warm',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    });

    expect(normalizedStatus?.selected_model).toBe('gemma4-26b-unsloth:latest');
    expect(normalizedStatus?.providers[0].model).toBe('gemma4-26b-unsloth:latest');
    expect(normalizedPreferences?.preferred_model).toBe('gemma4-26b-unsloth:latest');
  });

  it('preserves a valid backend-selected ollama model instead of forcing a frontend fallback', () => {
    const normalized = normalizeAssistantProviderStatus({
      selected_provider: 'ollama',
      selected_model: 'gemma4-26b-unsloth:latest',
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model: 'gemma4-26b-unsloth:latest',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: false,
          },
        },
      ],
    });

    expect(normalized?.selected_model).toBe('gemma4-26b-unsloth:latest');
    expect(normalized?.providers[0].model).toBe('gemma4-26b-unsloth:latest');
  });

  it('preserves slash-named ollama models that come from the backend model list', () => {
    const model = 'hf.co/unsloth/gemma-4-E4B-it-GGUF:Q4_K_M';
    const normalizedStatus = normalizeAssistantProviderStatus({
      selected_provider: 'ollama',
      selected_model: model,
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model,
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: false,
          },
        },
      ],
    });
    const normalizedPreferences = normalizeAssistantPreferences({
      preferred_provider: 'ollama',
      preferred_model: model,
      preferred_ollama_model: model,
      assistant_name: 'Ziza',
      tone_style: 'direct',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    });

    expect(normalizedStatus?.selected_model).toBe(model);
    expect(normalizedStatus?.providers[0].model).toBe(model);
    expect(normalizedPreferences?.preferred_model).toBe(model);
  });
});
