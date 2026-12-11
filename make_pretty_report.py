import re
from pathlib import Path

md = Path("reports/FreightFox_CaseStudy40_Report.md").read_text(encoding="utf-8")
parts = md.split("```")
out = []
for idx, part in enumerate(parts):
    if idx % 2 == 1:
        code = part.removeprefix("text\n")
        out.append(f"<pre>{code}</pre>")
    else:
        for line in part.splitlines():
            s = line.strip()
            if s.startswith("# "):
                out.append(f"<h1>{s[2:]}</h1>")
            elif s.startswith("## "):
                if s.startswith("## 3."):
                    out.append('<div class="page-break"></div>')
                out.append(f"<h2>{s[3:]}</h2>")
            elif s.startswith("### "):
                out.append(f"<h3>{s[4:]}</h3>")
            elif s.startswith("- "):
                item = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s[2:])
                item = re.sub(r"`(.+?)`", r"<code>\1</code>", item)
                out.append(f"<li>{item}</li>")
            elif s:
                para = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
                para = re.sub(r"`(.+?)`", r"<code>\1</code>", para)
                out.append(f"<p>{para}</p>")

body = "\n".join(out)
html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
body {{ font-family: -apple-system, Helvetica, Arial, sans-serif; margin: 32px; color: #1f2937; font-size: 12.5px; line-height: 1.5; }}
h1 {{ font-size: 18px; border-bottom: 2px solid #111827; padding-bottom: 6px; margin-bottom: 8px; }}
h2 {{ font-size: 14px; color: #1d4ed8; margin-top: 16px; border-bottom: 1px solid #e5e7eb; padding-bottom: 3px; }}
h3 {{ font-size: 12.5px; color: #111827; margin-top: 12px; }}
p, li {{ margin: 5px 0; }}
code {{ background: #f3f4f6; padding: 1px 4px; border-radius: 3px; font-family: Menlo, monospace; font-size: 11px; }}
pre {{ background: #f3f4f6; border: 1px solid #d1d5db; padding: 10px; border-radius: 5px; font-family: Menlo, monospace; font-size: 11px; overflow-x: auto; }}
.page-break {{ page-break-before: always; }}
</style></head><body>{body}</body></html>"""

Path("reports/report.html").write_text(html, encoding="utf-8")
