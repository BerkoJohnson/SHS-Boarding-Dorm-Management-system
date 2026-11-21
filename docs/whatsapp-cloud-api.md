# WhatsApp Cloud API pilot

The pilot sends approved exeat updates and copies of approved school group
notices through Meta's WhatsApp Cloud API. It is an optional channel, separate
from SMS. It does not read or reply to incoming parent messages.

## Meta setup

1. In Meta for Developers, create or select a WhatsApp-enabled app and add the
   WhatsApp product. Use the Meta-provided test phone number and test recipient
   while validating the integration.
2. Record the phone-number ID, a system-user access token, the app secret, and
   the Graph API version for that app. Keep these values in the server's secret
   environment only; do not put them in source control or browser-visible
   settings.
3. Create and obtain approval for two utility message templates in the same
   WhatsApp Business Account:
   - `school_exeat_update`, language `en_US`, with five body parameters in this
     order: guardian/staff name, student name, status text, exeat reference,
     expected return time. For example:
     `Hello {{1}}, update for {{2}}: exeat {{4}} is {{3}}. Expected return: {{5}}.`
   - `school_notice`, language `en_US`, with two body parameters: guardian name,
     notice text. For example: `Hello {{1}}, school notice: {{2}}.`
4. Configure the Meta app's webhook callback as
   `https://<pilot-school-host>/webhooks/whatsapp/`, enter the same secret
   verification token configured below, and subscribe the WhatsApp account to
   the `messages` webhook field. The endpoint acknowledges inbound-message
   events but only stores delivery-status updates.
5. Ensure the application host is HTTPS-reachable and the Celery worker and
   Beat scheduler are running.

## Server environment

Set these variables in the server's secret environment:

| Variable | Purpose |
| --- | --- |
| `WHATSAPP_ACCESS_TOKEN` | System-user token authorized to send messages |
| `WHATSAPP_PHONE_NUMBER_ID` | Registered Cloud API sender's phone-number ID |
| `WHATSAPP_APP_SECRET` | Validates `X-Hub-Signature-256` webhook signatures |
| `WHATSAPP_VERIFY_TOKEN` | Verifies Meta's webhook subscription handshake |
| `WHATSAPP_GRAPH_API_VERSION` | Graph API version, formatted like `vNN.N` |
| `WHATSAPP_TENANT_SCHEMA` | Exact schema allowed to send during the single-school pilot |
| `WHATSAPP_EXEAT_TEMPLATE` | Approved exeat template name (default `school_exeat_update`) |
| `WHATSAPP_NOTICE_TEMPLATE` | Approved notice template name (default `school_notice`) |
| `WHATSAPP_TEMPLATE_LANGUAGE` | Exact approved template locale (default `en_US`) |

Apply the tenant migration using the project's tenant-schema migration workflow
before enabling the channel. In the school Configuration hub, verify that the
WhatsApp setup checks pass, then enable WhatsApp. The channel remains off by
default; enabling or disabling it does not change the SMS switch.

## Consent and pilot limits

Record explicit opt-in in the student registration form for each guardian's
primary number, or for a staff member's number in staff account settings. The
school should retain its consent record. Alternate guardian numbers are not
used without their own consent record. Changing a recorded number clears its
opt-in; obtain consent again before re-enabling it.

Messages are queued only for opted-in contacts and use approved templates.
Meta test numbers can message only test recipients added in the Meta app.
Production delivery requires the account's business setup, approved templates,
and any required billing configuration. Check Meta's WhatsApp Manager for
current pricing and delivery status.

This pilot supports outbound exeat updates, approved group-notice copies, and
signed sent/delivered/read/failed status callbacks. Incoming parent questions,
automated answers, and chat handoff are intentionally not enabled.
Group-notice composition and approval use the existing group-message workflow;
that workflow currently requires SMS to be enabled even when WhatsApp is
selected as an additional delivery channel.
