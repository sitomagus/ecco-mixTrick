"""Padrões por nome e tags efetivas de cada versão de carta."""
import re


def parse_tags(text):
    values = re.findall(r"#([\w-]+)", text) if "#" in text else text.split(",")
    tags = list({v.strip().casefold(): v.strip() for v in values if v.strip()}.values())
    if len(tags) > 3 or any(len(v) > 24 for v in tags):
        raise ValueError("Use até 3 tags, com no máximo 24 caracteres cada.")
    return tags


def default_tags(cur, name):
    cur.execute("SELECT tags FROM nome_tags_padrao WHERE nome=LOWER(TRIM(%s)) FOR UPDATE", (name,))
    row = cur.fetchone()
    return list(row[0]) if row else None


def write_card_tags(cur, card_id, tags, custom):
    tags = parse_tags(",".join(tags))
    cur.execute("DELETE FROM carta_tags WHERE carta_id=%s", (card_id,))
    for tag in tags:
        cur.execute("SELECT id FROM tags WHERE LOWER(nome)=LOWER(%s)", (tag,))
        row = cur.fetchone()
        if row:
            tag_id = row[0]
        else:
            cur.execute("INSERT INTO tags(nome) VALUES(%s) ON CONFLICT(nome) DO UPDATE SET nome=EXCLUDED.nome RETURNING id", (tag,))
            tag_id = cur.fetchone()[0]
        cur.execute("INSERT INTO carta_tags(carta_id,tag_id) VALUES(%s,%s) ON CONFLICT DO NOTHING", (card_id, tag_id))
    cur.execute("UPDATE cartas SET tags_personalizadas=%s WHERE id=%s", (custom, card_id))


def set_defaults(cur, name, tags):
    tags = parse_tags(",".join(tags))
    cur.execute("INSERT INTO nome_tags_padrao(nome,tags) VALUES(LOWER(TRIM(%s)),%s) ON CONFLICT(nome) DO UPDATE SET tags=EXCLUDED.tags", (name, tags))
    cur.execute("SELECT id FROM cartas WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s)) AND NOT tags_personalizadas ORDER BY id", (name,))
    ids = [r[0] for r in cur.fetchall()]
    for card_id in ids:
        write_card_tags(cur, card_id, tags, False)
    return len(ids)


def inherit_or_customize(cur, name, card_id, tags=None):
    cur.execute("INSERT INTO nome_tags_padrao(nome,tags) VALUES(LOWER(TRIM(%s)),%s) ON CONFLICT DO NOTHING RETURNING nome", (name, tags or []))
    created = cur.fetchone() is not None
    defaults = default_tags(cur, name) or []
    custom = tags is not None and not created
    write_card_tags(cur, card_id, tags if custom else defaults, custom)
    return custom, tags if custom else defaults


def restore_card(cur, card_id):
    cur.execute("SELECT nome FROM cartas WHERE id=%s", (card_id,))
    row = cur.fetchone()
    if not row:
        raise ValueError(f"Carta #{card_id} não encontrada.")
    write_card_tags(cur, card_id, default_tags(cur, row[0]) or [], False)


def change_defaults(cur, names, tags, action):
    results = []
    # Lock names in a stable order for concurrent batch edits.
    for name in sorted(set(names), key=str.casefold):
        cur.execute("SELECT nome FROM cartas WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s)) LIMIT 1", (name,))
        row = cur.fetchone()
        if not row:
            raise ValueError(f"Nome não encontrado: {name}. Nenhuma alteração foi aplicada.")
        official = row[0]
        current = default_tags(cur, official) or []
        if action == "definir":
            updated = tags
        elif action == "adicionar":
            updated = list({t.casefold(): t for t in current + tags}.values())
        else:
            removed = {t.casefold() for t in tags}
            updated = [t for t in current if t.casefold() not in removed]
        count = set_defaults(cur, official, updated)
        results.append(f"{official}: {', '.join('#' + t for t in updated) or 'sem tags'} · {count} versões seguem o padrão")
    return results
