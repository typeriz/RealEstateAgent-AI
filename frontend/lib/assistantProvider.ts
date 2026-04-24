import type { AssistantPreferencePayload, AssistantProviderStatus } from '@/types/dashboard';

export const ASSISTANT_DEFAULT_PROVIDER = 'ollama';
export const ASSISTANT_DEFAULT_MODEL = 'glm-4.7-flash:latest';
export const ASSISTANT_DISPLAY_NAME = 'Ziza';

function isRetiredOllamaModel(model?: string | null) {
  if (!model) return false;
  return [
    'qwen3.6:27b-q4_K_M',
    'qwen36-27b-gpu:latest',
    'qwen3.6:latest',
    'qwen3.5:9b',
    'qwen3-coder:30b-a3b-q4_K_M',
    'gemma4-26b-unsloth:latest',
    'gemma4:26b',
    'gemma4-xl:latest',
    'gemma4:e4b',
  ].includes(model.trim());
}

function normalizeOllamaModel(provider?: string | null, model?: string | null) {
  const normalizedProvider = provider?.trim().toLowerCase();
  const normalizedModel = model?.trim();

  if (normalizedProvider !== ASSISTANT_DEFAULT_PROVIDER) {
    return ASSISTANT_DEFAULT_MODEL;
  }
  if (!normalizedModel || normalizedModel === 'deterministic-fallback') {
    return ASSISTANT_DEFAULT_MODEL;
  }
  if (isRetiredOllamaModel(normalizedModel)) {
    return ASSISTANT_DEFAULT_MODEL;
  }
  return normalizedModel;
}

export function normalizeAssistantPreferences(preferences: AssistantPreferencePayload | null): AssistantPreferencePayload | null {
  if (!preferences) return preferences;
  return {
    ...preferences,
    preferred_provider: ASSISTANT_DEFAULT_PROVIDER,
    preferred_model: normalizeOllamaModel(preferences.preferred_provider, preferences.preferred_model),
    preferred_ollama_model: preferences.preferred_ollama_model
      ? normalizeOllamaModel(ASSISTANT_DEFAULT_PROVIDER, preferences.preferred_ollama_model)
      : preferences.preferred_ollama_model,
    learning_enabled: preferences.learning_enabled ?? true,
  };
}

export function normalizeAssistantProviderStatus(status: AssistantProviderStatus | null): AssistantProviderStatus | null {
  if (!status) return status;
  const ollamaProvider = status.providers.find((provider) => provider.id === ASSISTANT_DEFAULT_PROVIDER);
  const fallbackProvider = status.providers.find((provider) => provider.id === 'fallback');
  return {
    ...status,
    selected_provider: ASSISTANT_DEFAULT_PROVIDER,
    selected_model: normalizeOllamaModel(status.selected_provider, status.selected_model),
    providers: [
      ollamaProvider ? {
        ...ollamaProvider,
        label: ASSISTANT_DISPLAY_NAME,
        selected: true,
        model: normalizeOllamaModel(ollamaProvider.id, ollamaProvider.model),
      } : {
        id: ASSISTANT_DEFAULT_PROVIDER,
        label: ASSISTANT_DISPLAY_NAME,
        configured: true,
        healthy: true,
        selected: true,
        model: ASSISTANT_DEFAULT_MODEL,
        capabilities: {
          supports_streaming: true,
          supports_json_mode: false,
          supports_native_tool_calling: false,
        },
      },
      ...(fallbackProvider ? [{ ...fallbackProvider, selected: false }] : []),
    ],
  };
}
