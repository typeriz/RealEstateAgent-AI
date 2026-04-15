import type { AssistantPreferencePayload, AssistantProviderStatus } from '@/types/dashboard';

export const ASSISTANT_DEFAULT_PROVIDER = 'ollama';
export const ASSISTANT_DEFAULT_MODEL = 'gemma4-26b-unsloth:latest';
export const ASSISTANT_DISPLAY_NAME = 'Ziza';

function isRetiredOllamaModel(model?: string | null) {
  if (!model) return false;
  return ['qwen3.5:9b', 'qwen3-coder:30b-a3b-q4_K_M', 'gemma4:26b', 'gemma4-xl:latest', 'gemma4:e4b'].includes(model.trim());
}

function isLegacyRemoteModel(model?: string | null) {
  if (!model) return true;
  return model.includes('/') || model.toLowerCase().includes('openrouter');
}

export function normalizeAssistantPreferences(preferences: AssistantPreferencePayload | null): AssistantPreferencePayload | null {
  if (!preferences) return preferences;
  return {
    ...preferences,
    preferred_provider: ASSISTANT_DEFAULT_PROVIDER,
    preferred_model:
      isLegacyRemoteModel(preferences.preferred_model) || isRetiredOllamaModel(preferences.preferred_model)
        ? ASSISTANT_DEFAULT_MODEL
        : (preferences.preferred_model || ASSISTANT_DEFAULT_MODEL),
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
    selected_model:
      isLegacyRemoteModel(status.selected_model) || isRetiredOllamaModel(status.selected_model)
        ? ASSISTANT_DEFAULT_MODEL
        : (status.selected_model || ASSISTANT_DEFAULT_MODEL),
    providers: [
      ollamaProvider ? {
        ...ollamaProvider,
        label: ASSISTANT_DISPLAY_NAME,
        selected: true,
        model:
          isLegacyRemoteModel(ollamaProvider.model) || isRetiredOllamaModel(ollamaProvider.model)
            ? ASSISTANT_DEFAULT_MODEL
            : (ollamaProvider.model || ASSISTANT_DEFAULT_MODEL),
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
