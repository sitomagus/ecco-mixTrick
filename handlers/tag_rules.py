"""Padrões por nome e tags efetivas de cada versão de carta."""
import re


def _lock_tags(cur):
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('ecco_tags'))")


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


def _store_card_tags(cur, card_id, tags, custom):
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


def write_card_tags(cur, card_id, tags, custom):
    """Edição completa antiga: lista independente, sem exceções herdadas."""
    _lock_tags(cur)
    _store_card_tags(cur, card_id, tags, custom)
    cur.execute("UPDATE cartas SET tags_adicionais='{}',tags_removidas='{}' WHERE id=%s", (card_id,))


def effective_tags(defaults, additions=(), exclusions=()):
    removed = {t.casefold() for t in exclusions}
    values = [t for t in list(defaults) + list(additions) if t.casefold() not in removed]
    return parse_tags(",".join(values))


def parse_caption_tags(caption):
    """#padrão + #exclusiva; ausência de padrão preserva o já cadastrado."""
    if '#' not in caption:
        return {'defaults':None,'extras':[]}
    if caption.count('+') > 1:
        raise ValueError("Use um único +: #padrão + #exclusiva.")
    before, sep, after = caption.partition('+')
    defaults = parse_tags(before) if '#' in before else None
    extras = parse_tags(after) if sep and '#' in after else []
    if sep and not extras:
        raise ValueError("Depois do +, informe as #tags exclusivas desta carta.")
    effective_tags(defaults or [], extras)
    return {"defaults": defaults, "extras": extras}


def apply_caption_tags(cur, name, card_id, spec):
    _lock_tags(cur)
    if spec.get('defaults') is not None:
        set_defaults(cur, name, spec['defaults'])
    elif default_tags(cur, name) is None:
        set_defaults(cur, name, [])
    defaults = default_tags(cur, name) or []
    extras = spec.get('extras', [])
    values = effective_tags(defaults, extras)
    cur.execute("UPDATE cartas SET tags_adicionais=%s,tags_removidas='{}' WHERE id=%s", (extras,card_id))
    _store_card_tags(cur,card_id,values,False)
    return bool(extras),values


def set_defaults(cur, name, tags):
    _lock_tags(cur)
    tags = parse_tags(",".join(tags))
    # Serializa atualizações do mesmo nome, inclusive a criação do primeiro padrão.
    cur.execute("INSERT INTO nome_tags_padrao(nome,tags) VALUES(LOWER(TRIM(%s)),%s) ON CONFLICT DO NOTHING",(name,[]))
    default_tags(cur,name)
    cur.execute("""SELECT id,tags_adicionais,tags_removidas FROM cartas
        WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s)) AND NOT tags_personalizadas ORDER BY id FOR UPDATE""",(name,))
    changes=[]
    for cid,extras,removed in cur.fetchall():
        try:
            values=effective_tags(tags,extras,removed)
        except ValueError:
            raise ValueError(f"A carta #{cid} passaria de 3 tags com esse padrão e seus adicionais. Nenhuma alteração foi aplicada.")
        changes.append((cid,values))
    cur.execute("UPDATE nome_tags_padrao SET tags=%s WHERE nome=LOWER(TRIM(%s))",(tags,name))
    for cid,values in changes:
        _store_card_tags(cur,cid,values,False)
    return len(changes)


def inherit_or_customize(cur, name, card_id, tags=None):
    _lock_tags(cur)
    cur.execute("INSERT INTO nome_tags_padrao(nome,tags) VALUES(LOWER(TRIM(%s)),%s) ON CONFLICT DO NOTHING RETURNING nome", (name, tags or []))
    created = cur.fetchone() is not None
    defaults = default_tags(cur, name) or []
    custom = tags is not None and not created
    write_card_tags(cur, card_id, tags if custom else defaults, custom)
    return custom, tags if custom else defaults


def restore_card(cur, card_id):
    _lock_tags(cur)
    cur.execute("SELECT nome FROM cartas WHERE id=%s", (card_id,))
    row = cur.fetchone()
    if not row:
        raise ValueError(f"Carta #{card_id} não encontrada.")
    write_card_tags(cur, card_id, default_tags(cur, row[0]) or [], False)


def change_defaults(cur, names, tags, action):
    _lock_tags(cur)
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


def change_card_tags(cur, card_ids, tags, action):
    _lock_tags(cur)
    results=[]
    for cid in sorted(set(card_ids)):
        cur.execute("SELECT nome,tags_personalizadas,tags_adicionais,tags_removidas FROM cartas WHERE id=%s FOR UPDATE",(cid,))
        row=cur.fetchone()
        if not row:
            raise ValueError(f"Carta #{cid} não encontrada. Nenhuma alteração foi aplicada.")
        name,custom,extras,removed=row
        cur.execute("SELECT t.nome FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id WHERE ct.carta_id=%s ORDER BY t.nome",(cid,))
        current=[r[0] for r in cur.fetchall()]
        keys={t.casefold() for t in tags}
        if action=='definir' or custom:
            updated=tags if action=='definir' else (current+tags if action=='adicionar' else [t for t in current if t.casefold() not in keys])
            write_card_tags(cur,cid,updated,True)
        else:
            extras=list(extras);removed=list(removed)
            if action=='adicionar':
                extras=parse_tags(','.join(extras+tags))
                removed=[t for t in removed if t.casefold() not in keys]
            else:
                extras=[t for t in extras if t.casefold() not in keys]
                removed=list({t.casefold():t for t in removed+tags}.values())
            values=effective_tags(default_tags(cur,name) or [],extras,removed)
            cur.execute("UPDATE cartas SET tags_adicionais=%s,tags_removidas=%s WHERE id=%s",(extras,removed,cid))
            _store_card_tags(cur,cid,values,False)
        results.append(f"Carta #{cid} · {name}: tags atualizadas apenas nesta versão")
    return results
