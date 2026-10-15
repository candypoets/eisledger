"""Render a markdown file as FigCraft text blocks for reading on the canvas.

Light touch: headings, paragraphs (hard wraps rejoined), list items, fenced code, tables and
frontmatter as monospace. Links read as "text (target)"; bold markers are dropped. The words are
the file's own.
"""
import re
from fc import Vt, T
from vault import FG, MUTED, BORDER, DISP, MONO

LINK = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")


def _inline(text):
    return LINK.sub(r"\1 (\2)", text).replace("**", "")


def blocks(source):
    """Yield (kind, text) blocks: frontmatter, h1, h2, h3, code, table, list, para."""
    lines = source.splitlines()
    i = 0
    if lines and lines[0].strip() == "---":
        end = next(j for j in range(1, len(lines)) if lines[j].strip() == "---")
        yield "code", "\n".join(lines[: end + 1])
        i = end + 1
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        if line.startswith("```"):
            j = i + 1
            while j < len(lines) and not lines[j].startswith("```"):
                j += 1
            yield "code", "\n".join(lines[i + 1 : j])
            i = j + 1
            continue
        m = re.match(r"(#{1,3}) (.*)", line)
        if m:
            yield f"h{len(m.group(1))}", _inline(m.group(2))
            i += 1
            continue
        j = i
        while j < len(lines) and lines[j].strip() and not lines[j].startswith("```") and not re.match(r"#{1,3} ", lines[j]):
            j += 1
        chunk = lines[i:j]
        i = j
        first_item = next((k for k, ln in enumerate(chunk) if re.match(r"\s*([-*]|\d+\.) ", ln)), None)
        if first_item:  # a paragraph that runs straight into a list
            yield "para", _inline(" ".join(ln.strip() for ln in chunk[:first_item]))
            chunk = chunk[first_item:]
        if chunk[0].lstrip().startswith("|"):
            yield "table", "\n".join(chunk)
        elif re.match(r"\s*([-*]|\d+\.) ", chunk[0]):
            items = []
            for ln in chunk:
                if re.match(r"\s*([-*]|\d+\.) ", ln) or not items:
                    items.append(ln.strip())
                else:
                    items[-1] += " " + ln.strip()
            yield "list", "\n".join(_inline(it) for it in items)
        else:
            yield "para", _inline(" ".join(ln.strip() for ln in chunk))


def render(source, w):
    out = []
    for kind, text in blocks(source):
        if kind == "h1":
            out.append(T(text, 24, font=DISP, color=FG, w=w, lh=30, name="h1"))
        elif kind == "h2":
            out.append(T(text, 18, font=DISP, color=FG, w=w, lh=24, name="h2"))
        elif kind == "h3":
            out.append(T(text, 15, font=DISP, color=FG, w=w, lh=20, name="h3"))
        elif kind in ("code", "table"):
            out.append(Vt(T(text, 11, font=MONO, color=FG, w=w - 24, lh=16, name=kind), pad=12, w=w,
                          fill="#F3F1EC", radius=4, name=kind))
        elif kind == "list":
            out.append(T(text, 13, color=FG, w=w, lh=20, name="list"))
        else:
            out.append(T(text, 13, color=FG, w=w, lh=20, name="para"))
    return out
