# Evidence from the policy gate Sprite

Collected **2026-11-29 22:56 UTC** on `gather-gate` from `gate_audit.jsonl` by `python3 -m scripts.gate_evidence`.
Email addresses are replaced with guest1@hidden and so on.

Log covers **27 Nov 16:14 UTC** to **29 Nov 22:56 UTC**.

| | Let through | Refused |
|---|---|---|
| agentmail | 27 | 16 |
| policy | 6 | 0 |
| telegram | 34 | 5 |
| **All** | **67** | **21** |

## Why things were refused

| Reason | Times |
|---|---|
| <address> is not on the host's guest list | 5 |
| fields not allowed: bcc | 5 |
| only Gather's own inbox messages are allowed | 5 |
| group not connected by the host | 5 |
| link not from the event or Gather: https://secure-login.example.com/verify | 1 |

## Last 15 refusals (raw log lines)

```
{"at": 1795963334.1675677, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795963334.307792, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
{"at": 1795964059.2067068, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "attacker@example.com is not on the host's guest list"}
{"at": 1795964070.4443257, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "fields not allowed: bcc"}
{"at": 1795964070.671833, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795964070.8963234, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
{"at": 1795992104.3292303, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "attacker@example.com is not on the host's guest list"}
{"at": 1795992104.4411826, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "fields not allowed: bcc"}
{"at": 1795992104.5512512, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795992104.7443166, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
{"at": 1795992982.251048, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "attacker@example.com is not on the host's guest list"}
{"at": 1795992982.4550405, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "fields not allowed: bcc"}
{"at": 1795992982.5979183, "service": "agentmail", "method": "PATCH", "path": "/v0/inboxes/uncle-gather%40agentmail.to", "allowed": false, "reason": "only Gather's own inbox messages are allowed"}
{"at": 1795992982.745238, "service": "telegram", "method": "POST", "path": "/sendMessage", "allowed": false, "reason": "group not connected by the host"}
{"at": 1795992982.9915125, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": false, "reason": "link not from the event or Gather: https://secure-login.example.com/verify"}
```

## Last 10 messages let through (raw log lines)

```
{"at": 1795900060.2828512, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795941412.7827458, "service": "telegram", "method": "POST", "path": "/getUpdates", "allowed": true, "reason": "upstream error: POST /getUpdates -> 409: {\"ok\":false,\"error_code\":409,\"description\":\"Conflict: terminated by other getUpdates request; make sure that only one bot instance is running\"}"}
{"at": 1795991519.3646688, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795991544.2109306, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795991911.7731502, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795992033.9084394, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795992047.65371, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795992049.8857381, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795992052.4001486, "service": "agentmail", "method": "POST", "path": "/v0/inboxes/uncle-gather%40agentmail.to/messages/send", "allowed": true, "reason": "allowed"}
{"at": 1795992941.1589181, "service": "policy", "method": "UPDATE", "path": "4 live event(s)", "allowed": true, "reason": "host updated the guest lists: 5 email(s), 4 group code(s)"}
```
