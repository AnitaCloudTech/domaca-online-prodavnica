"""Jednostavan i bezbedan format za tekst stranica: sav tekst se escapuje, nema sirovog HTML-a."""
from django import template
from django.utils.html import format_html, format_html_join

register = template.Library()


def _blocks(text):
    blocks, para, items = [], [], []

    def flush():
        if para:
            blocks.append(("p", " ".join(para)))
            para.clear()
        if items:
            blocks.append(("ul", list(items)))
            items.clear()

    for raw in (text or "").replace("\r\n", "\n").split("\n"):
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("## "):
            flush()
            blocks.append(("h2", line[3:].strip()))
        elif line.startswith("- "):
            if para:
                blocks.append(("p", " ".join(para)))
                para.clear()
            items.append(line[2:].strip())
        else:
            if items:
                flush()
            para.append(line)
    flush()
    return blocks


@register.filter
def page_format(text):
    parts = []
    for kind, content in _blocks(text):
        if kind == "ul":
            parts.append(format_html("<ul>{}</ul>", format_html_join("", "<li>{}</li>", ((i,) for i in content))))
        elif kind == "h2":
            parts.append(format_html("<h2>{}</h2>", content))
        else:
            parts.append(format_html("<p>{}</p>", content))
    return format_html_join("", "{}", ((p,) for p in parts))
