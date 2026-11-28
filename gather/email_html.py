"""Uncle Gus's branded email layout, built from the plain text.

The policy gate builds this itself from the text it has already checked, so
the AI never writes HTML: links become clickable, and a header shows Uncle
Gus dressed for the event. Plain text is always sent alongside.
"""
import html
import re

URL = re.compile(r"https://[^\s<>\"']+")
COLORS = {"dinner": "#5F6F52", "birthday": "#7A3E9D", "wedding": "#56695A", "holiday": "#2F5D50",
          "bbq": "#8A3B1E", "other": "#52525B"}


def _linkify(escaped: str) -> str:
    def link(m):
        url = m.group(0).rstrip(".,)")
        rest = m.group(0)[len(url):]
        label = "Open link"
        if "calendar.google.com" in url:
            label = "Add to Google Calendar"
        elif "outlook.live.com" in url:
            label = "Add to Outlook"
        elif url.startswith("https://t.me/"):
            label = "Open in Telegram"
        return (f'<a href="{url}" style="color:#E8630F;font-weight:600;text-decoration:none">{label} &rarr;</a>{rest}')
    return URL.sub(link, escaped)


def render(text: str, image_url: str = "", theme: str = "dinner") -> str:
    color = COLORS.get(theme, COLORS["dinner"])
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    body = "".join(
        f'<p style="margin:0 0 14px;font-size:15px;line-height:1.6;color:#27272A">'
        f'{_linkify(html.escape(p)).replace(chr(10), "<br>")}</p>' for p in paras)
    avatar = (f'<img src="{html.escape(image_url)}" width="56" height="56" alt="Uncle Gus" '
              f'style="display:block;width:56px;height:56px;border-radius:50%">' if image_url else "")
    return f"""<!doctype html><html><body style="margin:0;padding:0;background:#F4F4F5">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#F4F4F5;padding:24px 12px">
<tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border-radius:14px;border:1px solid #E4E4E7;font-family:Helvetica,Arial,sans-serif">
<tr><td style="padding:22px 26px 14px;border-bottom:3px solid {color}">
<table role="presentation" cellpadding="0" cellspacing="0"><tr>
<td style="padding-right:14px">{avatar}</td>
<td><div style="font-size:17px;font-weight:700;color:#18181B">Uncle Gus</div>
<div style="font-size:13px;color:#71717A">Gather&rsquo;s Unofficial Supervisor</div></td>
</tr></table></td></tr>
<tr><td style="padding:22px 26px 8px">{body}</td></tr>
<tr><td style="padding:12px 26px 20px;font-size:12px;color:#A1A1AA;border-top:1px solid #F4F4F5">
Just reply to this email to talk to Uncle Gus. &middot; Sent with Gather</td></tr>
</table></td></tr></table></body></html>"""
