# Real Estate Agent QA Playbook

This playbook validates the core operator workflow a real estate agent is expected to run inside the app.

## Goal

Verify that the agent can move through a realistic in-app sequence without dropping into raw system behavior:

1. review a disclosure from managed downloads through chat
2. jump into the Downloads shelf and preview the file
3. schedule a buyer consultation from chat and confirm it
4. verify the calendar event in the calendar workspace
5. catch an invalid outbound email before send
6. send a valid email and confirm it lands in Sent

## Human Runbook

1. Open Command Center.
2. Start a new chat.
3. Ask: `what did you find in the dummy disclosure package`
4. Confirm a disclosure review card appears and use `Open in Downloads`.
5. In Downloads, verify the selected dummy disclosure opens in the right-hand preview panel.
6. Return to Command Center and start a new chat.
7. Ask: `Schedule a consultation with Rzwan Aziz Friday at 3pm`
8. Confirm an approval card appears and use `Confirm & Execute`.
9. Open Calendar and verify `Buyer consultation with Rzwan Aziz` is visible.
10. Exercise `Today`, `This Week`, `Upcoming`, `Month`, plus `Calendar`, `Tasks`, `Follow-ups`, and `All`.
11. Open Mail and choose `Compose`.
12. Enter `not-an-email` as the recipient with a subject and body.
13. Use `Send Email` and verify the inline error `Enter a valid email address before sending.` appears.
14. Replace the recipient with a valid address such as `typeriz@gmail.com`.
15. Send the email.
16. Switch to `Sent` and verify the message is present.

## Expected Pass Conditions

- Chat resolves the dummy disclosure from managed downloads without asking for a manual upload.
- `Open in Downloads` deep-links directly to the selected file with preview active.
- Consultation phrasing behaves like meeting/showing phrasing and pauses for confirmation.
- The confirmed event appears in Calendar with the title `Buyer consultation with Rzwan Aziz`.
- Invalid mail recipients are blocked inline before provider send.
- Valid sent mail appears in the Sent folder.

## Exploratory Checks

- Make sure invalid-recipient handling does not show a raw JSON toast like `{"detail":"..."}`.
- Confirm the Downloads deep link preserves preview state instead of opening a blank detail panel.

## Automation

Reusable Playwright harness command:

```bash
cd C:\Users\umbor\Desktop\RealEstateAgent-ai\tmp\playwright-qa
npm run qa:agent-playbook
```

Evidence is written to:

- `C:\Users\umbor\Desktop\RealEstateAgent-ai\tmp\playwright-qa\evidence-agent-playbook`

Primary report file:

- `C:\Users\umbor\Desktop\RealEstateAgent-ai\tmp\playwright-qa\evidence-agent-playbook\realestate-agent-playbook-report.json`
