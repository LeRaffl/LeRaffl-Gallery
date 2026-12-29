"""flauten/artikel/dunkelflauten.md als eigenständige, nicht verlinkte Seite (noindex). Paket: markdown.

    python3 research/flauten/artikel.py
"""
import pathlib,re
import markdown
D=pathlib.Path(__file__).resolve().parents[2]/"flauten/artikel"
h=markdown.markdown((D/"dunkelflauten.md").read_text(),extensions=["tables","sane_lists"])
h=re.sub(r"<p>(<img[^>]+>)\s*<em>(.*?)</em></p>",r"<figure>\1<figcaption>\2</figcaption></figure>",h,flags=re.S)
h=re.sub(r"<table>.*?</table>",lambda m:'<div class="t">'+m[0]+"</div>",h,flags=re.S).replace("<img ",'<img loading="lazy" ')
css='''body{margin:0;background:#fff;color:#191919;font:18px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif}main{max-width:720px;margin:0 auto;padding:40px 20px 80px}h1{font-size:clamp(30px,6vw,40px);line-height:1.15;letter-spacing:-.02em}h2{font-size:26px;line-height:1.25;margin:48px 0 12px}figure{margin:28px 0}img{width:100%;height:auto;border:1px solid #e5e5e2;border-radius:10px;display:block;box-sizing:border-box}figcaption{font-size:15px;color:#666;margin-top:8px}.t{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:16px}th,td{padding:8px 10px;border-bottom:1px solid #e2e2de;text-align:left}hr{border:0;border-top:1px solid #e2e2de;margin:48px 0}a{color:#1d66bd;overflow-wrap:anywhere}'''
(D/"index.html").write_text(f'<!doctype html>\n<html lang="de">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n<meta name="robots" content="noindex">\n<title>Dunkelflaute? Kommt drauf an, wen du fragst</title>\n<style>{css}</style>\n</head>\n<body><main>\n{h}\n</main></body></html>\n')
