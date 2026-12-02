"""Send one personal greeting when the manual workflow runs."""
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import os
from pathlib import Path
import smtplib
import ssl


def greeting(sender, recipient):
    subject = "哦鲸鲸今天也有在努力写代码呢！"
    note = "🐳 写了半天代码，浮上来换口气，顺便跟你打个招呼。"
    signature = "🐙 这只小鲸鱼由 GitHub Actions 派送。"
    message = EmailMessage()
    message["From"] = Address(display_name="小鲸鱼邮局 🐳", addr_spec=sender)
    message["To"] = Address(addr_spec=recipient)
    message["Subject"] = subject
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = make_msgid(domain=message["From"].addresses[0].domain)
    message.set_content(f"{note}\n\n{signature}")
    message.add_alternative(
        f'<html lang="zh"><body><img src="cid:whale" width="90" alt="一只小鲸鱼">'
        f'<p>{note}</p><p>{signature}</p></body></html>',
        subtype="html",
    )
    message.get_payload()[-1].add_related(
        Path(__file__).with_name("whale.png").read_bytes(),
        maintype="image", subtype="png", cid="<whale>", disposition="inline",
    )
    return message


def main():
    sender = os.environ["WHALE_SMTP_USER"]
    message = greeting(sender, os.environ["WHALE_GREETING_TO"])
    host = os.environ.get("WHALE_SMTP_HOST") or "smtp.qq.com"
    port = int(os.environ.get("WHALE_SMTP_PORT") or "465")
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=25) as smtp:
        smtp.login(sender, os.environ["WHALE_SMTP_PASSWORD"])
        smtp.send_message(message)
        print("SMTP accepted one greeting.", flush=True)


if __name__ == "__main__":
    main()
