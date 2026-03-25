# Lead Webhook Examples

These examples map external provider payloads into the lead conversion pipeline.

## Shared notes

- Base route: `http://127.0.0.1:8000/api`
- Shared-secret validation:
  - Header: `X-Webhook-Secret: <LEAD_WEBHOOK_SECRET>`
- Facebook signature validation:
  - Header: `X-Hub-Signature-256: sha256=<hmac>`
- Twilio callback validation:
  - Header: `X-Twilio-Signature: <signature>`
- Default sequence template query string:
  - `?sequence_template_id=new-lead-speed-to-lead`

## Zillow lead webhook

```http
POST /api/leads/webhooks/zillow?sequence_template_id=new-lead-speed-to-lead
X-Webhook-Secret: your-shared-secret
Content-Type: application/json

{
  "full_name": "Jordan Buyer",
  "email": "jordan@example.com",
  "phone": "5553334444",
  "message": "Is this still available? We want to tour it this week.",
  "property_address": "123 Main Street, Fremont, CA",
  "budget": 1100000
}
```

## Facebook lead webhook

```http
POST /api/leads/webhooks/facebook?sequence_template_id=new-lead-speed-to-lead
X-Hub-Signature-256: sha256=<facebook-signature>
Content-Type: application/json

{
  "name": "Maya Prospect",
  "email": "maya@example.com",
  "phone": "5554441111",
  "message": "Looking for a 3 bedroom in Irvine.",
  "location_preference": "Irvine",
  "property_type_interest": "Single-family",
  "budget": 1450000
}
```

## Website lead webhook

```http
POST /api/leads/webhooks/website?sequence_template_id=new-lead-speed-to-lead
X-Webhook-Secret: your-shared-secret
Content-Type: application/json

{
  "name": "Avery Inquiry",
  "email": "avery@example.com",
  "phone": "5551112222",
  "message": "Can you send a shortlist in Belmont Shore?",
  "preferences": "Belmont Shore, walkable, 2+ bedrooms",
  "budget": 950000
}
```

## Twilio inbound reply webhook

```http
POST /api/integrations/sms/twilio/webhook
X-Twilio-Signature: <twilio-signature>
Content-Type: application/x-www-form-urlencoded

From=5557778888&To=5551234567&Body=Yes%2C+I+can+talk+tomorrow+after+5.&MessageSid=SM123
```

This creates an inbound text interaction and refreshes the lead score, unread state, and next best actions.

## Twilio delivery status callback

```http
POST /api/integrations/sms/twilio/webhook
X-Twilio-Signature: <twilio-signature>
Content-Type: application/x-www-form-urlencoded

To=5557778888&MessageSid=SM123&MessageStatus=delivered
```

This updates the matching outbound SMS interaction metadata and logs an internal timeline event.

## Manual automation run

```http
POST /api/leads/automation/run?limit=100
```

This executes due follow-up sequences immediately. The background automation worker also runs this on its configured interval.
