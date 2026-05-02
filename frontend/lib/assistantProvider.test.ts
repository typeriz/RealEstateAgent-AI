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
    expect(normalized?.selected_model).toBe('glm-4.7-flash:latest');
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
    expect(normalized?.preferred_model).toBe('glm-4.7-flash:latest');
  });

  it('preserves NVIDIA provider status and preferences', () => {
    const model = 'stepfun-ai/step-3.5-flash';
    const normalizedStatus = normalizeAssistantProviderStatus({
      selected_provider: 'nvidia',
      selected_model: model,
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ziza',
          configured: true,
          healthy: true,
          selected: false,
          model: 'glm-4.7-flash:latest',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: false,
            supports_native_tool_calling: false,
          },
        },
        {
          id: 'nvidia',
          label: 'NVIDIA NIM',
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
      preferred_provider: 'nvidia',
      preferred_model: model,
      preferred_ollama_model: 'glm-4.7-flash:latest',
      assistant_name: 'Ziza',
      tone_style: 'direct',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    });

    expect(normalizedStatus?.selected_provider).toBe('nvidia');
    expect(normalizedStatus?.selected_model).toBe(model);
    expect(normalizedStatus?.providers.find((provider) => provider.id === 'nvidia')?.selected).toBe(true);
    expect(normalizedPreferences?.preferred_provider).toBe('nvidia');
    expect(normalizedPreferences?.preferred_model).toBe(model);
    expect(normalizedPreferences?.preferred_ollama_model).toBe('glm-4.7-flash:latest');
  });

  it('replaces retired local model selections with the new default model', () => {
    const normalizedStatus = normalizeAssistantProviderStatus({
      selected_provider: 'ollama',
      selected_model: 'qwen3.6:27b-q4_K_M',
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model: 'qwen3.6:27b-q4_K_M',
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
      preferred_model: 'qwen3.6:27b-q4_K_M',
      preferred_ollama_model: 'qwen3.6:27b-q4_K_M',
      assistant_name: 'Harbor',
      tone_style: 'warm',
      confirm_high_risk_actions: true,
      assistant_auto_mode: 'assist',
      learning_enabled: true,
    });

    expect(normalizedStatus?.selected_model).toBe('glm-4.7-flash:latest');
    expect(normalizedStatus?.providers[0].model).toBe('glm-4.7-flash:latest');
    expect(normalizedPreferences?.preferred_model).toBe('glm-4.7-flash:latest');
    expect(normalizedPreferences?.preferred_ollama_model).toBe('glm-4.7-flash:latest');
  });

  it('preserves a valid backend-selected ollama model instead of forcing a frontend fallback', () => {
    const normalized = normalizeAssistantProviderStatus({
      selected_provider: 'ollama',
      selected_model: 'glm-4.7-flash:latest',
      fallback_provider: 'fallback',
      providers: [
        {
          id: 'ollama',
          label: 'Ollama',
          configured: true,
          healthy: true,
          selected: true,
          model: 'glm-4.7-flash:latest',
          capabilities: {
            supports_streaming: true,
            supports_json_mode: true,
            supports_native_tool_calling: false,
          },
        },
      ],
    });

    expect(normalized?.selected_model).toBe('glm-4.7-flash:latest');
    expect(normalized?.providers[0].model).toBe('glm-4.7-flash:latest');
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
