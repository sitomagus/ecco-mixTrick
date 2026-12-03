"""Vitrine automática de cartas acumuladas (cativeiro)."""
from __future__ import annotations


def bind_namespace(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})


__all__ = ["cmd_vitrine", "callback_vitrine", "registrar_conquistas_vitrine", "_texto_recompensas_vitrine"]

CORTES_VITRINE = {1: 50, 2: 40, 3: 35, 4: 30, 5: 10, 6: 1}
RECOMPENSAS_VITRINE = {1: 5, 2: 10, 3: 15, 4: 25, 5: 50, 6: 100}
ITENS_POR_PAGINA = 8


def registrar_conquistas_vitrine(cur, user_id: int, carta_ids: list[int] | None = None):
    """Credita uma única recompensa por carta quando o jogador atinge o corte."""
    params: list = [user_id]
    filtro_cartas = ""
    if carta_ids is not None:
        ids = sorted({int(cid) for cid in carta_ids})
        if not ids:
            return [], 0
        filtro_cartas = " AND c.id = ANY(%s)"
        params.append(ids)

    cur.execute(f"""
        SELECT c.id, c.nome, c.tier, SUM(i.quantidade), cat.usa_tiers
        FROM inventario i
        JOIN cartas c ON c.id = i.carta_id
        JOIN categorias cat ON cat.id = c.categoria_id
        WHERE i.user_id = %s AND i.quantidade > 0 AND c.event_id IS NULL{filtro_cartas}
        GROUP BY c.id, c.nome, c.tier, cat.usa_tiers
    """, tuple(params))

    novas = []
    total_recompensa = 0
    for carta_id, nome, tier, quantidade, usa_tiers in cur.fetchall():
        corte = CORTES_VITRINE.get(int(tier))
        recompensa = RECOMPENSAS_VITRINE.get(int(tier))
        if corte is None or recompensa is None or int(quantidade or 0) < corte:
            continue
        cur.execute("""
            INSERT INTO conquistas_vitrine(user_id, carta_id, tier, corte, recompensa_eccocoins)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (user_id, carta_id) DO NOTHING
            RETURNING recompensa_eccocoins
        """, (user_id, carta_id, tier, corte, recompensa))
        registrada = cur.fetchone()
        if registrada:
            total_recompensa += int(registrada[0])
            novas.append({
                "carta_id": carta_id,
                "nome": nome,
                "tier": int(tier),
                "tier_label": TIERS_CONFIG[int(tier)]["curto"] if usa_tiers else "Coleção unitária",
                "corte": corte,
                "recompensa": int(registrada[0]),
            })

    if total_recompensa:
        cur.execute(
            "UPDATE usuarios SET aqua_coins = COALESCE(aqua_coins, 0) + %s WHERE user_id = %s",
            (total_recompensa, user_id),
        )
    return novas, total_recompensa


def _texto_recompensas_vitrine(conquistas: list[dict]) -> str:
    if not conquistas:
        return ""
    linhas = ["\n\n🪟 <b>Nova conquista na Vitrine!</b>"]
    for item in conquistas:
        linhas.append(renderizar_template(
            obter_texto_publico("vitrine_recompensa"),
            recompensa=item["recompensa"],
            carta_id=item["carta_id"],
            carta=esc(item["nome"]),
            tier=esc(item["tier_label"]),
            corte=item["corte"],
        ))
    return "\n".join(linhas)


def _listar_cartas_vitrine(cur, user_id: int):
    cur.execute("""
        SELECT c.id, c.nome, c.tier, SUM(i.quantidade), v.recompensa_eccocoins, cat.usa_tiers
        FROM inventario i
        JOIN cartas c ON c.id = i.carta_id
        JOIN categorias cat ON cat.id = c.categoria_id
        JOIN conquistas_vitrine v ON v.user_id = i.user_id AND v.carta_id = c.id
        WHERE i.user_id = %s AND i.quantidade > 0 AND c.event_id IS NULL
        GROUP BY c.id, c.nome, c.tier, v.recompensa_eccocoins, cat.usa_tiers
        ORDER BY c.tier DESC, c.nome COLLATE "C", c.id
    """, (user_id,))
    return [
        row for row in cur.fetchall()
        if int(row[3] or 0) >= CORTES_VITRINE.get(int(row[2]), 10**9)
    ]


async def _mostrar_vitrine(target, context, user_id: int, page: int = 0):
    conn = get_db()
    cur = conn.cursor()
    conquistas, total_recompensa = registrar_conquistas_vitrine(cur, user_id)
    itens = _listar_cartas_vitrine(cur, user_id)
    cur.execute("SELECT apelido, username FROM usuarios WHERE user_id = %s", (user_id,))
    pessoa = cur.fetchone()
    cur.execute("SELECT aqua_coins FROM usuarios WHERE user_id = %s", (user_id,))
    saldo = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    apelido = (pessoa[0] if pessoa and pessoa[0] else (f"@{pessoa[1]}" if pessoa and pessoa[1] else f"Mixer #{str(user_id)[-4:]}"))
    paginas = max(1, (len(itens) + ITENS_POR_PAGINA - 1) // ITENS_POR_PAGINA)
    page = max(0, min(page, paginas - 1))
    selecionados = itens[page * ITENS_POR_PAGINA:(page + 1) * ITENS_POR_PAGINA]

    if selecionados:
        linhas = []
        for carta_id, nome, tier, quantidade, recompensa, usa_tiers in selecionados:
            emoji = obter_emoji_tier(int(tier))
            nome_tier = TIERS_CONFIG[int(tier)]["curto"] if usa_tiers else "Conjunto unitário"
            linhas.append(
                f"{emoji} <code>#{carta_id}</code> <b>{esc(nome)}</b> · "
                f"{esc(nome_tier)} · <b>{int(quantidade)}x</b> · 🫧 +{int(recompensa)} EccoCoins"
            )
        itens_texto = "\n".join(linhas)
    else:
        itens_texto = obter_texto_publico("vitrine_vazia")

    texto = renderizar_template(
        obter_texto_publico("vitrine_texto"),
        apelido=esc(apelido),
        itens=itens_texto,
        total=len(itens),
        pagina=page + 1,
        paginas=paginas,
        saldo=int(saldo[0] or 0) if saldo else 0,
    )
    if conquistas:
        texto += _texto_recompensas_vitrine(conquistas)

    botoes = []
    if paginas > 1:
        nav = []
        if page:
            nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"vitrine|page|{user_id}|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{paginas}", callback_data="vitrine|noop"))
        if page + 1 < paginas:
            nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"vitrine|page|{user_id}|{page + 1}"))
        botoes.append(nav)
    markup = InlineKeyboardMarkup(botoes) if botoes else None
    if hasattr(target, "edit_message_text"):
        await target.edit_message_text(texto, parse_mode="HTML", reply_markup=markup)
    else:
        await target.reply_text(texto, parse_mode="HTML", reply_markup=markup)


async def cmd_vitrine(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg:
        return
    verificar_usuario(user.id, user.username)
    await _mostrar_vitrine(msg, context, user.id)


async def callback_vitrine(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    partes = query.data.split("|")
    if partes[1] == "noop":
        await query.answer()
        return
    user_id = int(partes[2])
    if query.from_user.id != user_id:
        await query.answer("Abra /vitrine para consultar a sua.", show_alert=True)
        return
    await query.answer()
    await _mostrar_vitrine(query, context, user_id, int(partes[3]))
