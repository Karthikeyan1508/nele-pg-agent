# ElevenLabs setup

> The agents described below are already created in the workspace; their IDs, tools and the Nasiko wiring are in `NASIKO_SETUP.md`. The chat LLM that was removed with Sarvam now comes back through the Nasiko agents.

ElevenLabs replaces all of Sarvam: text-to-speech (`/v1/text-to-speech`), speech-to-text (Scribe, `/v1/speech-to-text`) and phone agents (ElevenLabs Agents). Everything runs in mock mode without `ELEVENLABS_API_KEY`.

**What ElevenLabs does not offer, and what happens instead**

| Was (Sarvam) | Now |
|---|---|
| Chat LLM with tool calls for the WhatsApp/dashboard owner assistant and tenant chat | Removed. The rule-based assistant (`rules()`) answers; unrecognised requests get a "Try: ..." hint |
| Mayura translation (replies, receipts, reminders into Kannada/Hindi/...) | Removed. Ready-made Kannada strings are used where they exist; everything else is sent in English |
| Saaras speech-to-text with translate-to-English | Scribe transcribes in the language spoken; it does not translate. The rule-based assistant understands English only, so non-English voice notes are largely not understood |
| Transliteration of names | Removed. Names are stored as typed |
| Enquiry chat LLM | Removed. Quick answers from the property facts, then a fixed welcome message |

Phone agents still use an LLM, because ElevenLabs Agents bring their own, configured per agent in the ElevenLabs dashboard.

## 1. Key and voice
```
ELEVENLABS_API_KEY=<API key>
ELEVENLABS_VOICE_ID=<voice id>                 # default is a premade voice
ELEVENLABS_TTS_MODEL=eleven_v4_turbo                 # v3/v4 cover Kannada, Hindi, Bengali, Malayalam. multilingual_v2 and flash_v2_5 do NOT cover Kannada, Bengali, Malayalam
ELEVENLABS_STT_MODEL=scribe_v2
```
Note: `wav_24000` is used for voice notes on the dashboard and Twilio, `mp3_44100_128` for WhatsApp (`WA_AUDIO_CODEC`). 44.1 kHz wav needs a Pro plan.

## 2. Phone number
In ElevenLabs Agents, import the Twilio number (Phone numbers). Copy its **phone number ID** into `ELEVENLABS_PHONE_NUMBER_ID`.

## 3. Agents
Create the agents in the dashboard and put their IDs in `.env`: `ELEVENLABS_AGENT_ID` (rent collection, outbound), `ELEVENLABS_ONBOARD_AGENT_ID` (new-tenant confirmation, outbound), `ELEVENLABS_OWNER_AGENT_ID` (realtime owner call), and assign the grievance/enquiry agent to the number for inbound calls.

Variables we send on every outbound call (dynamic variables): `language` (Kannada, Hindi, ...), `nele_kind`, `nele_ref`, plus
- rent collection: `tenant_name`, `room`, `pending_amount`, `property_name`, `month`, `current_date`, `total_rooms`, `total_beds`, `vacant_beds`, `vacancy_details`, `property_address`
- onboarding: `tenant_name`, `phone_number`, `room`, `sharing`, `monthly_rent`, `deposit_amount`, `property_name`
- owner: `property_name`, `current_date` and the property facts above

Reuse the prompts from the old Samvaad setup (rent-collection, grievance desk, onboarding). In the prompt refer to `{{language}}` and speak that language.

**Data collection items** (Analysis tab; they arrive in `analysis.data_collection_results` and drive the result)
- rent collection: `intent` (`pay_now`, `needs_time`, `unclear`), `reason`, `promise_date` (YYYY-MM-DD), `amount` (digits only)
- grievance desk: `issue`, `urgency` (`low`, `medium`, `high`); enquiry callers: `name`, `interest`
- onboarding: `name_confirmed` (yes/no), `corrected_name`, `whatsapp_same` (yes/no), `whatsapp_number`, `form_ok` (`will_fill`, `not_interested`)

## 4. Post-call webhook
ElevenLabs has one workspace-level webhook for all agents. In the ElevenLabs Agents settings add a webhook with URL
```
<PUBLIC_URL>/webhooks/elevenlabs/post-call
```
enable the `post_call_transcription` event (and call-initiation-failure events), and copy its HMAC secret into `ELEVENLABS_WEBHOOK_SECRET`. We verify `ElevenLabs-Signature` (`t=...,v0=hmac_sha256(secret, "t.body")`). Calls we place carry `nele_kind`/`nele_ref`; a call without them is treated as an inbound call from the caller id in `system__caller_id`.

## 5. Agent tools (webhook tools)
- Rent-collection agent, when a tenant says they already paid: GET `<PUBLIC_URL>/webhooks/elevenlabs/payment-check` with query `tenant_name`, `room`, and `k` set to the value printed by `python -c "import app; print(app.voice_key())"`.
- Enquiry / grievance agent: GET `<PUBLIC_URL>/webhooks/elevenlabs/facts?k=<same k>` for live vacancies.
- Owner agent: POST `<PUBLIC_URL>/voice-tools/{tool}` with header `X-Voice-Key: <ELEVENLABS_TOOL_SECRET>`; set `ELEVENLABS_TOOL_SECRET` to any random value.

## Not verified against real ElevenLabs
Nothing here has been run against a live account. Check in a first test: that the post-call webhook's `data_collection_results` and `system__caller_id` are shaped as read here, that outbound-call accepts our dynamic variables, and (for failed or unanswered calls) that the call-initiation-failure payload carries `conversation_initiation_client_data`. The webhook-tool header/body schema keys were not verified in the docs.

## Enquiry calls (nele-grievance-enquiry)

- The agent answers from facts written into its prompt (address, rents, deposit) and uses one fast tool, `get_pg_facts` (`GET /voice-tools/facts`, a plain database read), only for live vacancies. It used to call the Nasiko enquiry agent on every turn, which added about 5 seconds per answer. If rents or the address change, update the prompt in the ElevenLabs dashboard.
- It asks when the caller plans to join and their name, and invites interested callers to visit the PG to finalise and onboard. Data collection fields: `issue`, `urgency` (complaints), `name`, `interest`, `join_date`, `visit_interest` (`yes`, `maybe`, `no`).
- The post-call webhook decides enquiry or complaint from those fields, not only from the caller id, so a caller whose number is also a tenant's still lands on the Enquiries page. Enquiries show when they plan to join and the visit answer.
- After an enquiry call the caller gets a WhatsApp summary. See `WA_ENQUIRY_TEMPLATE` in `.env.example`.

## Who is calling (inbound) and language

- `nele-grievance-enquiry` has a conversation-initiation webhook, `POST /webhooks/elevenlabs/init` (header `X-Voice-Key`, same secret as the tools). When a call connects, the backend looks the caller's number up in `tenants` and returns `caller_type` (tenant or stranger), `caller_name`, `room`, `language_name`. A tenant is greeted by name; a stranger gets the enquiry flow. It is a database read only.
- Complaints: if the tenant does not say where the problem is, the agent asks whether it is in their own room (it knows the room number) or elsewhere, and records the place in `issue`.
- Language: a tenant whose language is Hindi is greeted in Hindi and the agent runs in Hindi. Other languages keep the English agent but are told to speak the tenant's language (prompt only). Only `hi` and `en` change the agent's recognition language, because those are the ones confirmed supported.
- Outbound calls (rent reminder, onboarding) do the same through `el_outbound`: language override plus a Hindi opening line for Hindi tenants. Both agents allow `first_message` and `language` overrides for this.
- Latency: all three agents use `gemini-3.5-flash-lite` at minimal reasoning on the fast tier, 150 token cap, eager turn-taking with speculative turns. The enquiry agent has no per-turn tool. The rent agent still calls `ask_nele_tenant` (Nasiko) only when it must create a payment link or record a promise, which is slower.
- Demo staff are seeded on an empty `employees` table (`seed_employees` in `app.py`).
