# AI Build Log: TripReady Agent

Track 1: Recover and Grow with AI

- App: https://tripreadyagent.streamlit.app/
- Code: https://github.com/safimohd/tripready-agent

## AI tools and models used

| Tool | What I used it for | How it helped |
|---|---|---|
| Claude Code | Research, challenging my ideas, app code, testing, the opening video and adding subtitles to the demo video | I could try a change and see it working the same day |
| ChatGPT | Early idea research | Gave me a second view to compare against |
| OpenAI gpt-5.4-nano | The model inside the app | Reads the traveller's message and suggests the plan |
| NVIDIA Parakeet (free speech-to-text model) | Turning my demo recording into text | Gave the words and timing for the subtitles |

The app is hosted on Streamlit and the code is on GitHub.

## Key prompts, workflow and agent setup

**How I worked with Claude.** I told it not to take anything I said as correct, and to argue against my ideas. Once I chose an idea, I worked in short rounds: use the app like an organiser or a traveller, find what felt wrong, get it fixed, and try again.

**How the agent works**

1. The traveller's message is first put into plain English.
2. The agent looks up the booking, the trip, the refund policy, the next date and the waiting list.
3. It either asks one question or suggests one plan.
4. Fixed rules check the plan, add any missing step and calculate every amount.
5. The organiser approves, changes or rejects it. Only then does anything move.

The agent has seven tools: five to look things up, one to ask the traveller a question and one to propose a plan. None of them can move money.

**Lines from the agent's prompt** (the full prompt is in [`engine/agent.py`](engine/agent.py))

> Look things up with the tools first. Never guess names, amounts, seats or policy.

> If you can't tell WHO something applies to, or what they want, call ask_traveller with ONE short, friendly question. Ask only what blocks the plan.

> Never state a refund amount yourself: fixed rules calculate it. Never promise anything to a traveller.

## One AI output I corrected, and why

Rohan had already told the agent who was leaving: "Aman next weekend, Dev ka refund". The agent then asked Rohan:

> Neha ya Imran, kiski seat confirm karein to minimum 11 paid rahe: Neha ya Imran?

Neha and Imran are strangers on the waiting list. This was wrong for two reasons. It showed one customer the names of others, and it asked a traveller to make the organiser's decision.

A better prompt alone was not enough, because the model could slip again. So it became a fixed rule in the code: a question that names other customers, the waiting list or the minimum is never sent.

Other corrections from my testing:

- It guessed that Rohan was the one leaving. Now, if nobody is named, it has to ask.
- It sometimes left Karan's unpaid balance out of the plan. Now fixed rules add that step when the trip would fall below its minimum.
- It asked for a friend's full name. A first name is enough, so that question is now blocked.

## What AI did and what I decided

**What AI did**

- Claude Code wrote the app code and the automated tests.
- It helped with research, and helped draft the pitch deck, the product note and this log.
- Inside the app, the model reads messages and suggests plans.

**What I decided**

- **The problem.** AI gave me many options, such as wholesaler invoices, sports turfs, chit funds and online returns. I rejected them because the problem was already being solved, was not allowed, or did not need Razorpay.
- **Dropping AutoPay.** I spent more time on failed AutoPay renewals. Then I realised that many people link an almost empty account on purpose to use a free trial. A failed payment there often means they never planned to pay.
- **The focus.** Trip apps already send reminders and keep waiting lists. I focused on the harder part: who waits, who gets the seat and when the refund goes out.
- **One journey.** The same steps work for any message, not a separate flow for each situation.
- **A trips dashboard first.** An organiser thinks about trips, not chats.
- **No "send to agent" step.** The agent should read messages without being told.
- **A visible money trail.** The payment and the refund are where Razorpay matters.
- **A human in the loop.** No money or booking changes until the organiser approves.

I tested the live app myself and recorded the demo.

## Limitations, risks and how I checked

**Limitations**

- Trips, people and messages are made up. Razorpay payments are simulated.
- WhatsApp is not connected. The demo lets you play the traveller.
- It is built for Hindi and English. I tried Telugu typed in English letters and it was not reliable.
- I have not interviewed organisers yet. The market numbers are my estimates.

**Risks**

| Risk | What protects against it |
|---|---|
| AI misreads a message | The screen shows what it understood, and the organiser approves |
| Wrong refund amount | Fixed rules calculate it, not the AI |
| Refund goes out before the seat is refilled | The refund stays locked until the new payment arrives |
| A family emergency is handled coldly | It goes to the organiser |
| The AI is not available | The app shows a saved example and says so |

**How I checked**

- I ran these on the live app: Rohan's group message, a Telugu message, a friend named with only a first name, replying as another traveller, and payment and refund after approval.
- The code has 31 automated tests. Six of them run the full journey with an AI that makes mistakes on purpose, and each one must still end with 11 paid seats.

## What I learned

AI made building quick. It did not know which idea was worth building, or when a question would annoy a real traveller. Saying no to ideas and using the app like a customer made the biggest difference.
