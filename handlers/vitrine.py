"""Vitrine automática de cartas acumuladas (cativeiro)."""
from __future__ import annotations


def bind_namespace(namespace):
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})


__all__ = ["cmd_vitrine", "callback_vitrine", "registrar_conquistas_vitrine", "_texto_recompensas_vitrine"]

CORTES_VITRINE = {1: 50, 2: 40, 3: 35, 4: 30, 5: 10}
RECOMPENSAS_VITRINE = {1: 5, 2: 7, 3: 9, 4: 12, 5: 15, 6: 50}
ITENS_POR_PAGINA = 8


def registrar_conquistas_vitrine(
    cur,
    user_id: int,
    carta_ids: list[int] | None = None,
    obtido_em_mix: bool = False,
):
    """Credita mixes bônus uma única vez por versão elegível da carta."""
    if not obtido_em_mix:
        return [],0
    params: list = [user_id]
    filtro_cartas = ""
    if carta_ids is not None:
        ids = sorted({int(cid) for cid in carta_ids})
        if not ids:
            return [], 0
        filtro_cartas = " AND c.id = ANY(%s)"
        params.append(ids)

    cur.execute(f"""
        SELECT c.id, c.nome, c.tier, MAX(i.quantidade), ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)
        FROM beta_obtencoes i
        JOIN cartas c ON c.id = i.carta_id
        JOIN categorias cat ON cat.id = c.categoria_id
        WHERE i.user_id = %s AND i.quantidade > 0 AND c.event_id IS NULL{filtro_cartas}
        GROUP BY c.id, c.nome, c.tier, ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)
    """, tuple(params))

    novas = []
    total_mixes = 0
    for carta_id, nome, tier, quantidade, usa_tiers in cur.fetchall():
        tier = int(tier)
        tier_vitrine = tier if usa_tiers else 1
        if tier_vitrine == 6:
            if not obtido_em_mix or carta_ids is None or carta_id not in ids:
                continue
            corte = 1
            marco = "primeira obtenção em mix"
        else:
            corte = CORTES_VITRINE.get(tier_vitrine)
            if corte is None or int(quantidade or 0) < corte:
                continue
            marco = f"{corte} cópias"
        recompensa = RECOMPENSAS_VITRINE[tier_vitrine]
        cur.execute("""
            INSERT INTO conquistas_vitrine_mixes(user_id, carta_id, tier, corte, recompensa_mixes)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (user_id, carta_id) DO NOTHING
            RETURNING recompensa_mixes
        """, (user_id, carta_id, tier_vitrine, corte, recompensa))
        registrada = cur.fetchone()
        if registrada:
            from handlers.beta_store import event
            event(cur,user_id,'vitrine_bonus',card=carta_id,quantity=int(registrada[0]))
            total_mixes += int(registrada[0])
            novas.append({
                "carta_id": carta_id,
                "nome": nome,
                "tier": tier_vitrine,
                "tier_label": TIERS_CONFIG[tier_vitrine]["curto"] if usa_tiers else "Conjunto unitário",
                "marco": marco,
                "corte": corte,
                "recompensa": int(registrada[0]),
            })

    if total_mixes:
        cur.execute(
            "UPDATE usuarios SET giros_restantes = COALESCE(giros_restantes, 0) + %s WHERE user_id = %s",
            (total_mixes, user_id),
        )
    return novas, total_mixes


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
            marco=esc(item["marco"]),
            corte=item["corte"],
        ))
    return "\n".join(linhas)


def _listar_cartas_vitrine(cur, user_id: int):
    cur.execute("""SELECT c.id,c.nome,c.tier,SUM(i.quantidade),COALESCE(v.recompensa_mixes,0),
       ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id),COALESCE(o.quantidade,0)
       FROM inventario i JOIN cartas c ON c.id=i.carta_id
       LEFT JOIN conquistas_vitrine_mixes v ON v.user_id=i.user_id AND v.carta_id=c.id
       LEFT JOIN beta_obtencoes o ON o.user_id=i.user_id AND o.carta_id=c.id
       WHERE i.user_id=%s AND c.event_id IS NULL
       GROUP BY c.id,c.nome,c.tier,c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.event_id,v.recompensa_mixes,o.quantidade
       HAVING SUM(i.quantidade)>=CASE WHEN NOT ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id) THEN 50
           WHEN c.tier=1 THEN 50 WHEN c.tier=2 THEN 40 WHEN c.tier=3 THEN 35
           WHEN c.tier=4 THEN 30 WHEN c.tier=5 THEN 10 WHEN c.tier=6 THEN 1 END
       ORDER BY c.tier DESC,SUM(i.quantidade) DESC,c.nome,c.id""",(user_id,))
    return cur.fetchall()



async def _mostrar_vitrine(target, context, user_id: int, page: int = 0):
    conn = get_db()
    cur = conn.cursor()
    conquistas, _ = registrar_conquistas_vitrine(cur, user_id)
    itens = _listar_cartas_vitrine(cur, user_id)
    cur.execute("SELECT apelido, username FROM usuarios WHERE user_id = %s", (user_id,))
    pessoa = cur.fetchone()
    cur.execute("SELECT giros_restantes, aqua_coins FROM usuarios WHERE user_id = %s", (user_id,))
    saldos = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    apelido = (pessoa[0] if pessoa and pessoa[0] else (f"@{pessoa[1]}" if pessoa and pessoa[1] else f"Mixer #{str(user_id)[-4:]}"))
    paginas = max(1, (len(itens) + ITENS_POR_PAGINA - 1) // ITENS_POR_PAGINA)
    page = max(0, min(page, paginas - 1))
    selecionados = itens[page * ITENS_POR_PAGINA:(page + 1) * ITENS_POR_PAGINA]

    if selecionados:
        linhas = []
        for carta_id, nome, tier, quantidade, recompensa_mixes, usa_tiers, progresso in selecionados:
            tier_exibido = int(tier) if usa_tiers else 1
            emoji = obter_emoji_tier(tier_exibido)
            nome_tier = TIERS_CONFIG[tier_exibido]["curto"] if usa_tiers else "Conjunto unitário"
            bonus = f" · 🌿 +{int(recompensa_mixes)} mixes" if int(recompensa_mixes or 0) else ""
            linhas.append(
                f"{emoji} <code>#{carta_id}</code> <b>{esc(nome)}</b> · "
                f"{esc(nome_tier)} · <b>{int(quantidade)}x</b>{bonus}"
            )
        itens_texto = "\n".join(linhas)
    else:
        itens_texto = ('💧 <b>Ainda sem cartas nos marcos.</b>\n'
            '<blockquote>'+ ' · '.join(obter_emoji_tier(t)+' '+str(CORTES_VITRINE.get(t,1)) for t in range(1,7))+'</blockquote>\n'
            'Continue colecionando; os bônus contam obtenções em mixes.')

    texto = renderizar_template(
        "🪟 <b>Vitrine de {apelido}</b>\n<blockquote>Seu cativeiro de cartas que atingiram os marcos.</blockquote>\n\n{itens}\n\n💠 {total} cartas · 🌿 {mixes} mixes\n🧭 {pagina}/{paginas}",
        apelido=esc(apelido),
        itens=itens_texto,
        total=len(itens),
        pagina=page + 1,
        paginas=paginas,
        mixes=int(saldos[0] or 0) if saldos else 0,
        saldo=int(saldos[1] or 0) if saldos else 0,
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
