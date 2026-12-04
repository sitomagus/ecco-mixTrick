"""Filtro opcional de tier ao fim da busca de carta."""
import re


def parse_card_query(text):
    text=text.strip()
    match=re.search(r'\s+(?:t(?:ier)?\s*([1-6])|ss\+?)$',text,re.I)
    if not match:return text,None
    return text[:match.start()].strip(), int(match.group(1)) if match.group(1) else 6
