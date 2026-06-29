# RealEstateAgent AI User Manual

This handbook is for a solo realtor using the current single-user build of RealEstateAgent AI. It explains what each part of the app is for, how to use the assistant well, what kinds of questions to ask, and how to automate work using the features that are live today.

## Table of Contents

- [Overview](#overview)
- [Getting Started](#getting-started)
- [Feature Guide by Surface](#feature-guide-by-surface)
  - [Command Center](#command-center)
  - [Today](#today)
  - [Leads and Lead Studio](#leads-and-lead-studio)
  - [Workspace and Listings](#workspace-and-listings)
  - [Mail](#mail)
  - [Calendar](#calendar)
  - [Tasks](#tasks)
  - [Downloads](#downloads)
  - [Finance](#finance)
  - [Transactions](#transactions)
  - [MLS](#mls)
  - [Notifications](#notifications)
  - [Billing](#billing)
- [Using the Assistant Well](#using-the-assistant-well)
- [What to Ask the Assistant](#what-to-ask-the-assistant)
- [How to Automate Work Today](#how-to-automate-work-today)
- [Practical Workflows](#practical-workflows)
- [Troubleshooting and Limits](#troubleshooting-and-limits)

## Overview

RealEstateAgent AI is a single workspace for running your daily real estate operations. It combines:

- an assistant for questions, drafts, task creation, and workflow follow-through
- a daily dashboard for priorities and alerts
- a lead CRM with follow-up tools
- listing and MLS workspaces
- mail, calendar, downloads, and finance tools
- a transaction monitor for active deals

This build is designed for a single operator, not a brokerage team.

### What is intentionally unavailable right now

- `/team` is not part of the current solo workflow
- `/invite/[token]` is disabled in single-user mode
- the full brokerage automation console at `/automation` is not part of the active end-user workflow

You may still see those routes in documentation or code references, but they are intentionally not part of the current user experience.

## Getting Started

### 1. Create the owner account or sign in

Open `/login`. On a fresh self-hosted install with no users, the page shows a one-time owner setup form. Create your owner account, then use the same page for normal sign-in after setup is complete.

### 2. Learn the core navigation model

Think of the app as a few core work areas:

- **Assistant**: ask, draft, summarize, and trigger work
- **Today**: see priorities, hot leads, due tasks, and signals
- **Leads**: manage people, follow-up, and relationship history
- **Workspace**: manage internal listings and related work
- **Mail**: inbox, drafts, replies, and attachments
- **Calendar**: events, deadlines, and scheduling
- **Tasks**: due and overdue operational work
- **Downloads**: generated files and uploaded artifacts
- **Finance**: mortgage calculators and proposal support
- **Transactions**: active-deal health and missing items
- **MLS**: external inventory, saved searches, and watch workflows

### 3. Start in one of these two places

- Use **Command Center** if you already know what you want to ask or do.
- Use **Today** if you want the app to tell you what needs attention first.

## Feature Guide by Surface

### Command Center

**What it is for**

- asking questions
- summarizing leads, deals, or documents
- generating drafts
- turning requests into tasks, reminders, notes, calendar items, and finance workflows

**What you can do there**

- type freeform questions
- add attachments for document-aware help
- use `/` workflows for common actions
- use voice input if your browser supports speech recognition
- stop a long-running assistant response

**What the assistant can help with there**

- summarize a lead and tell you what to do next
- draft an email or text
- analyze a document and extract deadlines
- create tasks from findings
- compare finance scenarios
- find managed files in Downloads

**Important gotchas**

- if the assistant starts going in the wrong direction, use **Stop** instead of waiting
- attachments improve results when your question depends on a document or file
- the assistant is best when you ask for one clear outcome at a time

### Today

**What it is for**

- seeing what matters now
- reviewing recommendations, due tasks, hot leads, deal risk, listing visibility, and alert signals

**What you can do there**

- review recommendation cards
- inspect due-today tasks
- jump into hot leads and at-risk deals
- create or review a sample lead during onboarding

**What the assistant can help with there**

- turn priorities into a plan
- explain why a lead or deal needs attention
- draft follow-up based on what is surfaced on the page

**Important gotchas**

- Today is best for triage and prioritization, not detailed editing
- use it as a launch point into Leads, Transactions, Tasks, or Command Center

### Leads and Lead Studio

**What Leads is for**

- browsing and filtering your lead list
- reviewing full lead details
- seeing stage, heat, notes, tasks, interaction history, and suggestions

**What Lead Studio is for**

- faster drafting and follow-through work
- generating or refining follow-up content
- handling operational lead workflows in a focused surface

**What you can do there**

- search and filter leads
- open a lead record
- update stage and interaction history
- draft messages
- review reply suggestions
- create notes and tasks
- inspect proactive recommendations

**What the assistant can help with there**

- summarize a lead
- suggest next steps
- draft a first response or follow-up
- turn a conversation into a task list
- suggest a plan before a showing or call

**Important gotchas**

- ask for a specific output, such as “write a first reply” or “create three next steps”
- if you want better message drafts, tell the assistant the tone and channel

### Workspace and Listings

**What Workspace is for**

- managing your internal listing workbench
- reviewing listing inventory and details
- preparing listing content and related materials

**What Listings is for**

- creating new listings
- viewing listing detail pages

**What you can do there**

- browse internal listing inventory
- open listing detail
- create a new listing
- work with listing descriptions and related workflows

**What the assistant can help with there**

- summarize a listing
- draft listing copy
- turn listing notes into a cleaner marketing description
- create next-step tasks tied to a listing

**Important gotchas**

- internal listings and MLS inventory are separate surfaces
- use Workspace for your internal records and `/mls` for external inventory research

### Mail

**What it is for**

- reviewing your inbox
- managing drafts
- generating replies
- attaching managed files or proposal outputs

**What you can do there**

- connect Gmail or Outlook
- browse inbox and drafts
- compose or edit a draft
- attach eligible files from Downloads
- generate reply drafts from message context
- save signature settings

**What the assistant can help with there**

- draft a reply
- rewrite a message in a different tone
- summarize a thread
- attach a proposal or managed file to an outbound draft

**Important gotchas**

- some mail features depend on a connected OAuth provider
- if Gmail or Outlook is not connected, draft-generation still helps, but live provider actions may be limited

### Calendar

**What it is for**

- viewing calendar events, follow-ups, and task-based time commitments
- creating and rescheduling work

**What you can do there**

- browse by time window
- filter by source
- create a calendar event
- reschedule a task or follow-up

**What the assistant can help with there**

- answer “what’s on my agenda today?”
- schedule a showing
- create a new event
- help coordinate follow-up timing

**Important gotchas**

- calendar answers are best when you ask about a clear time window such as today, this week, or upcoming
- use the assistant for agenda-style summaries and Calendar for direct schedule review/editing

### Tasks

**What it is for**

- seeing due, overdue, and open work
- managing follow-up and reminders

**What you can do there**

- review task queues
- create a task
- create a reminder
- manage due dates and priority

**What the assistant can help with there**

- create tasks from a conversation or document
- turn a lead summary into a checklist
- generate follow-up reminders

**Important gotchas**

- ask for deadlines and ownership clearly if you want strong task output
- if a task should be connected to a lead, say so in the prompt

### Downloads

**What it is for**

- storing generated files and uploaded artifacts that the app manages for you

**What you can do there**

- browse files
- open generated outputs
- reuse files in other workflows

**What the assistant can help with there**

- find the latest generated file
- reference or attach a managed file
- help you reuse a proposal sheet or generated artifact in Mail

**Important gotchas**

- Downloads is the shared file shelf for assistant-generated outputs and reusable artifacts
- if you need the assistant to work from a file, ask it to use the file by name or ask for the latest matching document

### Finance

**What it is for**

- mortgage and affordability calculations
- finance comparisons
- proposal preparation support

**What you can do there**

- calculate monthly payment
- compare loan terms
- work through DTI, LTV, and closing costs
- compare fixed and ARM scenarios

**What the assistant can help with there**

- explain financing scenarios in plain language
- build a comparison for a buyer
- prepare proposal-ready mortgage options

**Important gotchas**

- be explicit about home price, down payment, rate, and term if you want useful finance output
- if you want a proposal, say who it is for and what scenarios to compare

### Transactions

**What it is for**

- monitoring active deals
- spotting risk, missing documents, and upcoming obligations

**What you can do there**

- review deal health
- inspect missing coverage groups
- review upcoming obligations
- inspect recent movement

**What the assistant can help with there**

- answer what is at risk
- identify what is missing
- suggest recovery or follow-up steps
- create tasks from missing items or deadlines

**Important gotchas**

- Transactions is strongest for active-deal coordination, not general CRM prospecting
- use it when you need to clean up an active file or recover a slipping deal

### MLS

**What it is for**

- researching external inventory
- saving searches
- refreshing watch lists
- tracking promising opportunities and attaching them to leads

**What you can do there**

- search MLS inventory
- save a search
- refresh watch flows
- track an opportunity
- attach a lead to a tracked opportunity
- promote a tracked opportunity into workflow
- create a task from a listing

**What the assistant can help with there**

- summarize a property
- compare an MLS listing to a client’s needs
- suggest next steps for a tracked opportunity

**Important gotchas**

- `/mls` is an external inventory surface, separate from your internal listings workspace
- use saved searches and watch refreshes to reduce repeated search work

### Notifications

**What it is for**

- keeping meaningful alerts visible and clearing handled items deliberately

**What you can do there**

- review unread alerts
- mark items read
- dismiss completed items
- open linked records directly from a notification

**What the assistant can help with there**

- explain what an alert means
- turn an alert into a task or follow-up plan

### Billing

**What it is for**

- reviewing your current plan and usage
- opening Stripe billing or portal flows
- checking invoices

**What you can do there**

- view plan status
- review invoices
- open the billing portal when available

**Important gotchas**

- billing is part of the solo workflow in this build
- brokerage or team plans are not the active product path today

## Using the Assistant Well

### Ask for an outcome, not just a topic

Good:

- “Summarize this lead and tell me the next three actions.”
- “Draft a warm first-response email for this buyer.”
- “Read this PDF, extract deadlines, and create tasks.”
- “Compare a 30-year fixed with a 5/1 ARM for this client.”

Weaker:

- “Lead?”
- “What about this file?”
- “Help with finance.”

### Choose the right type of request

Use these patterns:

- **Summary**: “Summarize this lead.”
- **Decision help**: “What is at risk on this transaction?”
- **Drafting**: “Write a follow-up text in a friendly tone.”
- **Actioning**: “Create tasks from this document.”
- **Planning**: “Give me a plan for today.”

### Tell it the channel, tone, and audience when drafting

Examples:

- “Draft a short text.”
- “Write a professional email.”
- “Make it warm, direct, and easy to reply to.”
- “This is for a first-time buyer.”

### Use attachments when the answer depends on a file

Attachments help when you want the assistant to:

- summarize a PDF
- compare document contents
- extract dates or action items
- use a file as context for a draft or plan

### Use Stop when a response is going off track

If the assistant is:

- taking too long
- repeating itself
- clearly answering the wrong thing

use the **Stop** button instead of waiting. Then ask again with a clearer request.

### Use slash workflows for common actions

The command center supports `/` workflows for common actions such as:

- new task
- new reminder
- lead note
- lead text
- lead email
- schedule showing
- new calendar event
- new mail draft
- new proposal
- summarize lead

Use these when you already know the shape of the task and want to move faster.

## What to Ask the Assistant

### Daily overview questions

- “What should I focus on today?”
- “What is urgent right now?”
- “What is on my agenda today?”
- “Show me my highest-priority work.”

### Lead follow-up questions

- “Summarize this lead and tell me what to do next.”
- “Draft a first-response email for this buyer.”
- “Write a text follow-up for this lead.”
- “Turn this conversation into next steps.”
- “What is blocking this lead from moving forward?”

### Document analysis questions

- “Summarize this PDF.”
- “Extract the deadlines from this document.”
- “What follow-up tasks should I create from this file?”
- “Compare these two documents and tell me what changed.”
- “What looks missing or unclear in this packet?”

### Finance and proposal questions

- “Compare a 30-year fixed and a 5/1 ARM for this client.”
- “Estimate the monthly payment for this scenario.”
- “Help me build a buyer financing proposal.”
- “Explain this mortgage option in simple language I can send to a client.”

### Mail and calendar questions

- “Draft a reply to this email.”
- “Summarize this thread and write a next response.”
- “Schedule a showing for Thursday afternoon.”
- “Create a calendar event for this follow-up.”
- “What is on my calendar this week?”

### MLS and listing questions

- “Summarize this MLS listing for my buyer.”
- “What are the strongest options for this client?”
- “Turn this listing into a short client-ready intro.”
- “Create a task to review this MLS property.”

### Task and reminder questions

- “Create tasks from this document.”
- “Make me a reminder to follow up tomorrow.”
- “Turn this lead summary into a checklist.”
- “What overdue tasks matter most?”

## How to Automate Work Today

The current solo build does not use the full brokerage automation console as part of the normal user flow. Instead, the best automation comes from repeatable workflows you can use every day.

### 1. Reusable prompt patterns

Use the same high-value prompts repeatedly:

- “Summarize this lead and tell me what I should do next.”
- “Read this document, extract deadlines, and create tasks.”
- “Draft a follow-up email in a warm tone.”
- “Build a mortgage comparison and proposal summary.”

These are fast ways to standardize your work without needing a visible automation center.

### 2. Quick-create workflows

Use slash workflows and quick actions to reduce repetitive setup work:

- create tasks and reminders
- start lead notes
- draft lead texts and emails
- open a proposal flow
- schedule a showing or event

### 3. Managed downloads and reuse

Use Downloads as your reusable artifact shelf:

- finance outputs
- proposal-related files
- uploaded documents
- generated artifacts you may need again in Mail or follow-up work

### 4. Mail and calendar follow-through

Use the assistant to:

- turn lead context into a mail draft
- turn document findings into reminders
- create event or follow-up timing based on the work in front of you

### 5. MLS saved searches and watch refreshes

Use `/mls` to reduce repeated research:

- save searches you reuse often
- refresh watch flows
- track promising listings
- attach opportunities to leads

### Important limitation

The dedicated `/automation` workspace is intentionally unavailable in the current single-user mode. Do not rely on it as part of your day-to-day workflow in this build.

## Practical Workflows

### Review today’s agenda and urgent work

1. Open **Today** or **Command Center**.
2. Ask: “What should I focus on today?” or “What is on my agenda today?”
3. Review the returned priorities.
4. Ask for a plan if needed: “Turn this into my top five actions.”

### Summarize a lead and draft follow-up

1. Open the lead in **Leads**.
2. Launch the assistant from context or open **Command Center**.
3. Ask: “Summarize this lead and tell me what I should do next.”
4. Follow with: “Draft a friendly follow-up text.”
5. Refine tone if needed: “Make it shorter and warmer.”

### Upload a document, extract deadlines, and create tasks

1. Open **Command Center**.
2. Upload the file.
3. Ask: “Read this document, extract deadlines, and create tasks.”
4. Review the result.
5. If needed, follow with: “Now summarize the missing items in plain English.”

### Build a mortgage comparison and proposal

1. Open **Finance** or start in **Command Center**.
2. Ask: “Compare a 30-year fixed and a 5/1 ARM for a buyer at $825,000 with 10% down.”
3. Refine as needed.
4. Follow with: “Turn this into a client-ready proposal summary.”
5. Reuse related output through **Downloads** or **Mail** if you want to send it.

### Save an MLS search, track an opportunity, and attach it to a lead

1. Open **MLS**.
2. Build your search.
3. Save the search.
4. Track a promising listing.
5. Attach the opportunity to the relevant lead.
6. Create a task or ask the assistant for next steps.

### Find and reuse a generated file from Downloads

1. Open **Downloads** or use **Command Center**.
2. Ask: “Find my latest proposal file.”
3. Open or review the file.
4. If you want to send it, move into **Mail** and attach the managed file to a draft.

## Troubleshooting and Limits

### The assistant is taking too long

- use **Stop**
- ask again with a more specific request
- break a large request into two smaller ones

### A page seems hidden or unavailable

This is expected for some routes in single-user mode. In this build:

- `/team` is not part of the live solo workflow
- `/invite/[token]` is disabled
- `/automation` is intentionally unavailable as an active end-user workspace

### Mail features are not fully working

Mail workflows may depend on OAuth setup for Gmail or Outlook. If a provider is not connected:

- draft generation can still be useful
- live provider actions may be limited

### The assistant is not using a file correctly

- upload the file directly if possible
- refer to the file clearly by name
- ask for one file-based outcome at a time

### What the assistant is good at today

- summaries
- next-step planning
- lead follow-up drafts
- document reading and deadline extraction
- finance comparisons
- task and reminder creation
- finding and reusing managed files

### What the assistant is less reliable for

- vague requests with no clear outcome
- hidden single-user-disabled features
- provider-dependent actions when integrations are not connected
- broad, multi-part requests that try to do too much in one turn

If in doubt, ask for one clear deliverable, review it, and then ask for the next step.
