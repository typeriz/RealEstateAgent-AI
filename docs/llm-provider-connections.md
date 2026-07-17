# LLM Provider Connections

This guide shows how to connect your own model provider inside the app without editing `.env` or restarting the backend.

The connection flow lives in **Assistant Settings -> Brain & connection**.

## What you can connect

- **Ollama** for local or LAN-hosted models
- **OpenAI** for direct OpenAI accounts
- **Anthropic** for Claude models
- **NVIDIA NIM** for NVIDIA-hosted models
- **OpenAI-compatible endpoints** for LM Studio, LiteLLM, vLLM, OpenRouter, and other compatible gateways

## Step-by-step

1. Open **Assistant**.
2. Open **Settings** in the assistant side panel.
3. Find **Brain & connection**.
4. Choose your provider from the selector.
5. Enter the provider details:
   - **API key** for OpenAI, Anthropic, NVIDIA NIM, or any hosted gateway that requires one
   - **Base URL** for Ollama or a custom OpenAI-compatible endpoint
   - **Model** if you already know the exact model ID
6. Click **Test connection**.
7. If the test passes, click **Save & activate**.

The app stores the key securely and activates it for your account immediately.

## Recommended values by provider

### Ollama

- Base URL: `http://127.0.0.1:11434`
- Model example: `llama3.1:8b`

### OpenAI

- API key: your OpenAI key
- Model example: `gpt-4.1-mini`

### Anthropic

- API key: your Anthropic key
- Model example: `claude-3-5-sonnet-latest`

### OpenAI-compatible endpoint

Use this for self-hosted gateways and model routers.

- Base URL example: `http://127.0.0.1:1234/v1`
- Model example: the model ID exposed by your gateway

### NVIDIA NIM

Use the NVIDIA-hosted base URL and the model name exposed by the service.

## Tips

- Use **Replace** if you want to change the stored key.
- Use **Remove** if you want to fall back to the server default provider.
- If a provider exposes model discovery, pick from the dropdown instead of typing the model by hand.
- The test step happens before activation so you can verify the connection first.
- If you are self-hosting locally, Ollama is the simplest starting point.

## Troubleshooting

- If the test fails, double-check the base URL and model ID.
- If you see a provider mismatch, make sure the selected provider matches the endpoint you entered.
- If you pasted a new key, run **Test connection** again before saving.
- If you are using a custom endpoint, make sure it supports the provider's expected API shape.
