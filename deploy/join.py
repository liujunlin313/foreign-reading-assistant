"""Generate a local share sheet without sending LAN addresses to any QR service."""
import html
import io
import sys

import segno


def link_card(title, url):
    code = io.BytesIO()
    segno.make_qr(url, error="m").save(code, kind="svg", scale=5, xmldecl=False)
    safe = html.escape(url, quote=True)
    return f'<section><h2>{title}</h2>{code.getvalue().decode()}<p><a href="{safe}">{safe}</a></p></section>'


def main():
    online, offline = sys.argv[1:]
    page = ('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>加入阅读书架</title><style>body{font:18px system-ui;margin:2em auto;max-width:54em;padding:1em}'
          'main{display:flex;gap:3em;flex-wrap:wrap}section{padding:1em;border:1px solid #bbb}a{color:#075058}</style>'
          '<h1>加入同一热点的阅读书架</h1><p>请先连接电脑所在的 Wi-Fi，再用手机扫描。HTTPS 支持离线阅读，'
          '首次使用需要在手机上信任这台电脑生成的 reader-ca.crt。</p><main>'
          + link_card('在线阅读', online) + link_card('HTTPS 阅读', offline) + '</main></html>')
    print(page.encode('ascii', 'xmlcharrefreplace').decode('ascii'))


if __name__ == "__main__":
    main()
