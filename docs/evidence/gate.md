# Evidence from the policy gate Sprite

Collected **2026-11-29 14:42 UTC** on `gather-gate` from `gate_audit.jsonl` by `python3 -m scripts.gate_evidence`.
Email addresses are replaced with guest1@hidden and so on.

Log covers **27 Nov 16:14 UTC** to **29 Nov 14:42 UTC**.

| | Let through | Refused |
|---|---|---|
| agentmail | 20 | 6 |
| policy | 5 | 0 |
| telegram | 34 | 2 |
| **All** | **59** | **8** |

## Why things were refused

| Reason | Times |
|---|---|
| <address> is not on the host's guest list | 2 |
| fields not allowed: bcc | 2 |
| only Gather's own inbox messages are allowed | 2 |
| group not connected by the host | 2 |

## Last 15 refusals (raw log lines)

```
{"at": 1795796148.7461193, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "attacker@example.com is not on the host's guest list"}
{"at": 1795796148.9444036, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "fields not allowed: bcc"}
{"at": 1795796149.159363, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795796149.3768697, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
{"at": 1795963333.8538456, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "attacker@example.com is not on the host's guest list"}
{"at": 1795963334.0253289, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "fields not allowed: bcc"}
{"at": 1795963334.1675677, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795963334.307792, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
```

## Last 10 messages let through (raw log lines)

```
{"at": 1795895280.579118, "service": "telegram", "method": "POST", "path": "/getUpdates", "allowed": true, "reason": "upstream error: POST /getUpdates -> 409: {\"ok\":false,\"error_code\":409,\"description\":\"Conflict: terminated by other getUpdates request; make sure that only one bot instance is running\"}"}
{"at": 1795897497.6991413, "service": "policy", "method": "UPDATE", "path": "2 live event(s)", "allowed": true, "reason": "host updated the guest lists: 5 email(s), 2 group code(s)"}
{"at": 1795897503.5029538, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795897609.3500292, "service": "policy", "method": "UPDATE", "path": "3 live event(s)", "allowed": true, "reason": "host updated the guest lists: 5 email(s), 3 group code(s)"}
{"at": 1795897631.8250177, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795897650.8364296, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795899762.1021113, "service": "telegram", "method": "POST", "path": "/getUpdates", "allowed": true, "reason": "upstream error: POST /getUpdates -> 409: {\"ok\":false,\"error_code\":409,\"description\":\"Conflict: terminated by other getUpdates request; make sure that only one bot instance is running\"}"}
{"at": 1795899891.7043645, "service": "policy", "method": "UPDATE", "path": "4 live event(s)", "allowed": true, "reason": "host updated the guest lists: 5 email(s), 4 group code(s)"}
{"at": 1795900060.2828512, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795941412.7827458, "service": "telegram", "method": "POST", "path": "/getUpdates", "allowed": true, "reason": "upstream error: POST /getUpdates -> 409: {\"ok\":false,\"error_code\":409,\"description\":\"Conflict: terminated by other getUpdates request; make sure that only one bot instance is running\"}"}
```
