import type { AssistantPreferencePayload, AssistantProviderStatus } from '@/types/dashboard';

export const ASSISTANT_DEFAULT_PROVIDER = 'ollama';
export const ASSISTANT_DEFAULT_MODEL = 'llama3.1:8b';
export const ASSISTANT_OPENAI_COMPATIBLE_PROVIDER = 'openai_compatible';
export const ASSISTANT_OPENAI_COMPATIBLE_MODEL = 'local-model';
export const ASSISTANT_ANTHROPIC_PROVIDER = 'anthropic';
export const ASSISTANT_ANTHROPIC_MODEL = 'claude-3-5-sonnet-latest';
export const ASSISTANT_NVIDIA_PROVIDER = 'nvidia';
export const ASSISTANT_NVIDIA_MODEL = 'stepfun-ai/step-3.5-flash';
export const ASSISTANT_DISPLAY_NAME = 'Ziza';
export const SUPPORTED_ASSISTANT_PROVIDER_IDS = new Set([
  ASSISTANT_DEFAULT_PROVIDER,
  ASSISTANT_OPENAI_COMPATIBLE_PROVIDER,
  ASSISTANT_ANTHROPIC_PROVIDER,
  ASSISTANT_NVIDIA_PROVIDER,
  'fallback',
]);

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

function normalizeProvider(provider?: string | null) {
  const normalizedProvider = provider?.trim().toLowerCase();
  if (normalizedProvider && SUPPORTED_ASSISTANT_PROVIDER_IDS.has(normalizedProvider)) {
    return normalizedProvider;
  }
  return ASSISTANT_DEFAULT_PROVIDER;
}

function isSupportedProvider(provider?: string | null) {
  const normalizedProvider = provider?.trim().toLowerCase();
  return Boolean(normalizedProvider && SUPPORTED_ASSISTANT_PROVIDER_IDS.has(normalizedProvider));
}

function normalizeFallbackProvider(provider?: string | null) {
  const normalizedProvider = provider?.trim().toLowerCase();
  if (normalizedProvider && SUPPORTED_ASSISTANT_PROVIDER_IDS.has(normalizedProvider)) {
    return normalizedProvider;
  }
  return 'fallback';
}

function normalizeProviderModel(provider?: string | null, model?: string | null) {
  const normalizedProvider = normalizeProvider(provider);
  const normalizedModel = model?.trim();
  if (normalizedProvider === ASSISTANT_DEFAULT_PROVIDER) {
    return normalizeOllamaModel(normalizedProvider, normalizedModel);
  }
  if (normalizedProvider === ASSISTANT_OPENAI_COMPATIBLE_PROVIDER) {
    return normalizedModel || ASSISTANT_OPENAI_COMPATIBLE_MODEL;
  }
  if (normalizedProvider === ASSISTANT_ANTHROPIC_PROVIDER) {
    return normalizedModel || ASSISTANT_ANTHROPIC_MODEL;
  }
  if (normalizedProvider === ASSISTANT_NVIDIA_PROVIDER) {
    return normalizedModel || ASSISTANT_NVIDIA_MODEL;
  }
  return 'deterministic-fallback';
}

function defaultCapabilities(provider: string) {
  if (provider === ASSISTANT_DEFAULT_PROVIDER) {
    return {
      supports_streaming: true,
      supports_json_mode: false,
      supports_native_tool_calling: false,
    };
  }
  if (provider === ASSISTANT_OPENAI_COMPATIBLE_PROVIDER) {
    return {
      supports_streaming: true,
      supports_json_mode: true,
      supports_native_tool_calling: false,
    };
  }
  if (provider === ASSISTANT_ANTHROPIC_PROVIDER) {
    return {
      supports_streaming: true,
      supports_json_mode: false,
      supports_native_tool_calling: false,
    };
  }
  if (provider === ASSISTANT_NVIDIA_PROVIDER) {
    return {
      supports_streaming: true,
      supports_json_mode: true,
      supports_native_tool_calling: false,
    };
  }
  return {
    supports_streaming: false,
    supports_json_mode: false,
    supports_native_tool_calling: false,
  };
}

function defaultProviderLabel(provider: string) {
  if (provider === ASSISTANT_DEFAULT_PROVIDER) return ASSISTANT_DISPLAY_NAME;
  if (provider === ASSISTANT_OPENAI_COMPATIBLE_PROVIDER) return 'OpenAI-compatible';
  if (provider === ASSISTANT_ANTHROPIC_PROVIDER) return 'Anthropic';
  if (provider === ASSISTANT_NVIDIA_PROVIDER) return 'NVIDIA NIM';
  return 'Deterministic Fallback';
}

function defaultProviderStatus(provider: string, selected: boolean, model?: string | null) {
  const normalizedProvider = normalizeProvider(provider);
  return {
    id: normalizedProvider,
    label: defaultProviderLabel(normalizedProvider),
    configured: normalizedProvider !== ASSISTANT_NVIDIA_PROVIDER,
    healthy: normalizedProvider !== ASSISTANT_NVIDIA_PROVIDER,
    selected,
    model: normalizeProviderModel(normalizedProvider, model),
    capabilities: defaultCapabilities(normalizedProvider),
  };
}

export function normalizeAssistantPreferences(preferences: AssistantPreferencePayload | null): AssistantPreferencePayload | null {
  if (!preferences) return preferences;
  const preferredProvider = normalizeProvider(preferences.preferred_provider);
  const preferredModel = isSupportedProvider(preferences.preferred_provider)
    ? normalizeProviderModel(preferredProvider, preferences.preferred_model)
    : ASSISTANT_DEFAULT_MODEL;
  return {
    ...preferences,
    preferred_provider: preferredProvider,
    preferred_model: preferredModel,
    preferred_ollama_model: preferences.preferred_ollama_model
      ? normalizeOllamaModel(ASSISTANT_DEFAULT_PROVIDER, preferences.preferred_ollama_model)
      : preferences.preferred_ollama_model,
    learning_enabled: preferences.learning_enabled ?? true,
  };
}

export function normalizeAssistantProviderStatus(status: AssistantProviderStatus | null): AssistantProviderStatus | null {
  if (!status) return status;
  const selectedProvider = normalizeProvider(status.selected_provider);
  const selectedModel = isSupportedProvider(status.selected_provider)
    ? normalizeProviderModel(selectedProvider, status.selected_model)
    : ASSISTANT_DEFAULT_MODEL;
  const providers = status.providers
    .filter((provider) => SUPPORTED_ASSISTANT_PROVIDER_IDS.has(provider.id.trim().toLowerCase()))
    .map((provider) => {
      const providerId = normalizeProvider(provider.id);
      return {
        ...provider,
        id: providerId,
        label: providerId === ASSISTANT_DEFAULT_PROVIDER ? ASSISTANT_DISPLAY_NAME : provider.label,
        selected: providerId === selectedProvider,
        model: normalizeProviderModel(providerId, provider.model),
        capabilities: provider.capabilities ?? defaultCapabilities(providerId),
      };
    });

  if (!providers.some((provider) => provider.id === selectedProvider)) {
    providers.unshift(defaultProviderStatus(selectedProvider, true, selectedModel));
  }
  if (providers.length === 0) {
    providers.push(defaultProviderStatus(ASSISTANT_DEFAULT_PROVIDER, true, ASSISTANT_DEFAULT_MODEL));
  }

  return {
    ...status,
    selected_provider: selectedProvider,
    selected_model: selectedModel,
    fallback_provider: normalizeFallbackProvider(status.fallback_provider),
    providers: providers.map((provider) => ({
      ...provider,
      selected: provider.id === selectedProvider,
      model: provider.id === selectedProvider ? selectedModel : provider.model,
    })),
  };
}
