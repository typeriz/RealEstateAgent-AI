# Google & Microsoft Integration Guide

To enable live email and calendar syncing for your platform, you must provide your own OAuth 2.0 credentials.

## 📧 Gmail Setup

1. **Create a Project**: Go to the [Google Cloud Console](https://console.cloud.google.com/).
2. **Enable APIs**: 
   - Search for "Gmail API" and click **Enable**.
   - Search for "Google Calendar API" and click **Enable**.
3. **Configure Consent Screen**:
   - Go to **APIs & Services > OAuth consent screen**.
   - Choose **External** and fill in the app name (e.g., "Ziza").
   - **Scopes**: Add `.../auth/gmail.readonly`, `.../auth/gmail.send`, and `.../auth/calendar.events`.
   - **Test Users**: Add your own Gmail address (this is required until the app is verified).
4. **Create Credentials**:
   - Go to **APIs & Services > Credentials**.
   - Click **Create Credentials > OAuth client ID**.
   - Application Type: **Web application**.
   - **Authorized redirect URIs**: `http://127.0.0.1:8000/api/integrations/mail/gmail/callback`
5. **Update .env**:
   ```env
   GOOGLE_OAUTH_CLIENT_ID=xxx.apps.googleusercontent.com
   GOOGLE_OAUTH_CLIENT_SECRET=xxx
   GOOGLE_OAUTH_REDIRECT_URI=http://127.0.0.1:8000/api/integrations/mail/gmail/callback
   ```

## 📅 Outlook Setup

1. **Register App**: Go to the [Azure Portal (App registrations)](https://portal.azure.com/#view/Microsoft_AAD_RegisteredApps/ApplicationsListBlade).
2. **New Registration**:
   - Name: "Ziza AI".
   - Supported account types: **Personal Microsoft accounts only** (or Multitenant if using a Business account).
   - **Redirect URI**: Web -> `http://127.0.0.1:8000/api/integrations/mail/outlook/callback`.
3. **API Permissions**:
   - Add `Mail.Read`, `Mail.Send`, `Calendars.ReadWrite`, and `offline_access`.
4. **Secrets**:
   - Go to **Certificates & secrets > New client secret**.
5. **Update .env**:
   ```env
   MICROSOFT_OAUTH_CLIENT_ID=your-client-id
   MICROSOFT_OAUTH_CLIENT_SECRET=your-secret-value
   MICROSOFT_OAUTH_REDIRECT_URI=http://127.0.0.1:8000/api/integrations/mail/outlook/callback
   ```

---
**Note:** After updating your `.env` file, please ask the assistant to **restart the app** for the changes to take effect.
