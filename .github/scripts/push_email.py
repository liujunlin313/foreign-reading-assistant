"""Render a single push digest and send it over authenticated TLS when configured."""
from collections import OrderedDict
from email.message import EmailMessage
from email.utils import formataddr, formatdate
from html import escape
import json
import os
from pathlib import Path
import re
import smtplib
import ssl
import subprocess

HERE = Path(__file__).resolve().parent
SHA = re.compile(r"[0-9a-f]{40,64}")
MAIL = re.compile(r"[^\s,;@<>]+@[^\s,;@<>]+\.[^\s,;@<>]+")


def push_commits(event):
    before, after = event["before"], event["after"]
    if not all(SHA.fullmatch(s) for s in (before, after)):
        raise ValueError("Invalid commit range")
    if before.strip("0"):
        history = subprocess.run(
            ["git", "log", "--reverse", "--format=%H%x00%an%x00%s", before + ".." + after],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf-8")
        if history.returncode == 0:
            return [line.split(chr(0), 2) for line in history.stdout.splitlines() if line]
    return [(row["id"], row["author"]["name"], row["message"].splitlines()[0])
            for row in event.get("commits", []) if SHA.fullmatch(row["id"])]


def render(event, result, run_id, sender, recipient):
    repo = event["repository"]["full_name"]
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not run_id.isdigit():
        raise ValueError("Invalid GitHub repository or run ID")
    base = "https://github.com/" + repo
    rows = push_commits(event)
    grouped = OrderedDict()
    for sha, author, title in rows:
        grouped.setdefault(author, []).append((title, base + "/commit/" + sha))
    labels = {"success":"通过", "failure":"失败", "cancelled":"已取消", "skipped":"已跳过"}
    outcome = labels.get(result, "状态未知")
    subject = f"哦鲸鲸 🐳 本次有 {len(rows)} 项阅读器更新"
    url = f"{base}/actions/runs/{run_id}"
    text = [subject, f"{repo} · main", f"后端测试：{outcome}", url]
    sections = []
    for author, commits in grouped.items():
        text.append(author)
        lines = []
        for title, link in commits:
            text.extend((title, link))
            lines.append(f'<li><a href="{link}">{escape(title)}</a></li>')
        sections.append(f"<h3>{escape(author)}</h3><ul>{''.join(lines)}</ul>")
    body = (f'<html lang="zh"><body><img src="cid:reader-whale" width="90" alt="喷着水花的小鲸鱼">'
            f'<h2>{escape(subject)}</h2><p>{escape(repo)} · main</p><p>后端测试：'
            f'<a href="{url}">{outcome}</a></p>{"".join(sections)}</body></html>')
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = subject, formataddr(("阅读小鲸", sender)), recipient
    message["Date"] = formatdate(localtime=False)
    message["Message-ID"] = f"<reader-{run_id}-{event['after']}@{sender.rsplit('@',1)[-1]}>"
    message.set_content("\n".join(text))
    message.add_alternative(body, subtype="html")
    message.get_payload()[-1].add_related((HERE / "whale.png").read_bytes(),
                                           maintype="image",subtype="png",cid="<reader-whale>",disposition="inline")
    return message


def main():
    env = os.environ
    sender, password = env.get("WHALE_SMTP_USER"), env.get("WHALE_SMTP_PASSWORD")
    target = env.get("WHALE_MAIL_TO")
    if not (sender and password and target):
        print("::notice::Team email was not sent. Configure WHALE_MAIL_TO and both SMTP secrets.")
        return
    if not all(MAIL.fullmatch(value) for value in (sender, target)):
        raise ValueError("Configure one sender and one recipient address.")
    message = render(json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")),
                     env["TEST_RESULT"], env["GITHUB_RUN_ID"], sender, target)
    host = env.get("WHALE_SMTP_HOST") or "smtp.qq.com"
    port = int(env.get("WHALE_SMTP_PORT") or "465")
    with smtplib.SMTP_SSL(host,port,context=ssl.create_default_context(),timeout=25) as smtp:
        smtp.login(sender,password)
        smtp.send_message(message)
    print("Delivered the push digest to the configured team mailbox.")


if __name__ == "__main__":
    main()
