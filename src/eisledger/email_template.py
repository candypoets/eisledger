"""Application-owned presentation for agent replies; no agent HTML is trusted."""
from html import escape
from string import Template
from urllib.parse import urlsplit

from .company import is_internal_company_placeholder

_TEMPLATE = Template('''
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>Eisledger — $subject</title></head>
<body bgcolor="#f9f8f5" style="margin:0;padding:0;background-color:#f9f8f5;color:#302b27;font-family:Arial,Helvetica,sans-serif">

<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" bgcolor="#f9f8f5" style="background-color:#f9f8f5;border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt"><tr><td align="center" style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:32px 16px">
<!--[if mso]><table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="width:100%;max-width:600px;border-collapse:collapse;mso-table-lspace:0pt;mso-table-rspace:0pt">
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:0 0 22px;border-bottom:2px solid #302b27"><span style="font-family:Georgia,'Times New Roman',serif;font-size:30px;font-weight:bold;letter-spacing:-1px">Eisledger<span style="color:#a34e39">.</span></span></td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:22px 0 8px;font-size:12px;line-height:20px;color:#746b63">$company</td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:10px 0 22px"><h1 style="margin:0;font-family:Georgia,serif;font-size:30px;line-height:38px;font-weight:normal;overflow-wrap:anywhere">$subject</h1></td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;font-size:16px;line-height:27px;overflow-wrap:anywhere">$body</td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:0 0 30px;font-size:14px;line-height:23px">Eisledger<br><span style="color:#746b63">Your AI accounting adviser</span></td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;border-top:1px solid #dcd5cc;padding:26px 0 0">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;font-family:Georgia,'Times New Roman',serif;font-size:25px;line-height:32px;padding:0 0 8px">Your books. Your documents. Your Ledger.</td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;font-size:14px;line-height:23px;color:#746b63;padding:0 0 20px">See the work, follow open questions and find your original documents.</td></tr>
<tr><td><table role="presentation" cellspacing="0" cellpadding="0" border="0"><tr><td bgcolor="#873e2d" style="font-family:Arial,Helvetica,sans-serif;color:#302b27;background-color:#873e2d;padding:15px 24px"><a href="$ledger_url" style="display:inline-block;font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:20px;font-weight:bold;color:#ffffff;text-decoration:none">Open your Ledger &#8594;</a></td></tr></table></td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;font-size:12px;line-height:20px;color:#746b63;padding:14px 0 22px">This secure link gives access to your company’s Ledger. Keep it private.<br>This link expires in $expiry_minutes minutes.</td></tr>
<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;border-top:1px solid #dcd5cc;padding:18px 0 0;font-size:12px;line-height:20px;color:#746b63">Sent to $recipient<br>Questions about the work? Reply to this email.<br><span style="font-family:Georgia,'Times New Roman',serif">Eisledger</span> · Accounting for Luxembourg companies</td></tr>
</table></td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table>

</body></html>
''')


def render_agent_reply(*, subject: str, body: str, company: str, recipient: str,
                       ledger_url: str | None, expiry_minutes: int) -> str:
    paragraphs = "".join(
        '<p style="margin:0 0 20px;">' + escape(p).replace('\n', '<br>') + '</p>'
        for p in body.replace("\r\n", "\n").replace("\r", "\n").split("\n\n") if p
    )
    try:
        parsed_link = urlsplit(ledger_url or "")
        valid_link = bool(
            ledger_url
            and not any(character.isspace() or ord(character) < 32 for character in ledger_url)
            and parsed_link.scheme in {"http", "https"}
            and parsed_link.hostname
            and not parsed_link.username
            and not parsed_link.password
        )
    except ValueError:
        valid_link = False
    template = _TEMPLATE.template
    if not company.strip() or is_internal_company_placeholder(company):
        template = template.replace(
            '<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;padding:22px 0 8px;font-size:12px;line-height:20px;color:#746b63">$company</td></tr>\n',
            '',
        )
    if not valid_link:
        start = template.index('<tr><td><table role="presentation"')
        end = template.index('<tr><td style="font-family:Arial,Helvetica,sans-serif;color:#302b27;border-top:1px solid #dcd5cc', start)
        template = template[:start] + '<tr><td style="padding:0 0 22px;font-size:14px;line-height:23px">Your secure Ledger link is unavailable in this email. Reply if you need help accessing your records.</td></tr>\n' + template[end:]
    return Template(template).substitute(
        subject=escape(subject), body=paragraphs, company=escape(company),
        recipient=escape(recipient), ledger_url=escape(ledger_url or "", quote=True),
        expiry_minutes=expiry_minutes,
    )


def render_ledger_link(*, recipient: str, ledger_url: str, expiry_minutes: int) -> str:
    """Use the same application-owned email design for access-link messages."""
    return render_agent_reply(
        subject="Your Ledger is ready",
        body="Open your Ledger to see your books, find original documents and follow the work.\n\nFor accounting requests or questions, reply to this email.",
        company="Your secure access", recipient=recipient,
        ledger_url=ledger_url, expiry_minutes=expiry_minutes,
    )
