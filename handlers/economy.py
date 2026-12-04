"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["_montar_wishlist", "_mostrar_resultados_wishlist", "cmd_wishlist", "callback_wishlist", "cmd_loja", "_mostrar_menu_loja", "_montar_menu_venda", "_mostrar_resultados_venda", "_mostrar_resultados_inventario", "_mostrar_opcoes_venda", "_vender_copias_por_eccocoins", "callback_loja", "handler_pesquisas_e_venda", "cmd_carta", "_enviar_carta_por_id", "callback_carta_busca"]

def _montar_wishlist(user_id: int, dono_id: int | None = None):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nome, c.tier
        FROM wishlists w JOIN cartas c ON c.id = w.carta_id
        WHERE w.user_id = %s ORDER BY c.nome, c.tier, c.id
    """, (user_id,))
    itens = cur.fetchall()
    cur.execute("SELECT apelido, username FROM usuarios WHERE user_id = %s", (user_id,))
    pessoa = cur.fetchone()
    cur.close()
    conn.close()
    tags_by_id=_tags_por_carta([item[0] for item in itens])
    nome = pessoa[0] if pessoa and pessoa[0] else (f"@{pessoa[1]}" if pessoa and pessoa[1] else f"Mixer #{str(user_id)[-4:]}")
    linhas = [renderizar_template(obter_texto_publico("wishlist_titulo"), jogador=esc(nome)) + "\n"]
    if itens:
        for cid,carta_nome,tier in itens:
            tags_text=_texto_tags([cid],tags_by_id)
            linhas.append(f"• <code>#{cid}</code> {esc(carta_nome)} (T{tier})"+(f" · {tags_text}" if tags_text else ""))
    else:
        linhas.append(obter_texto_publico("wishlist_vazia"))
    botoes = []
    if dono_id == user_id:
        botoes.append([
            InlineKeyboardButton("➕ Adicionar carta", callback_data="wish|addpage|0"),
            InlineKeyboardButton("➖ Remover carta", callback_data="wish|rempage|0"),
        ])
        botoes.append([InlineKeyboardButton("🔍 Pesquisar carta", callback_data="wish|search")])
        botoes.append([InlineKeyboardButton("🔄 Atualizar", callback_data="wish|home")])
    else:
        for cid, carta_nome, _ in itens[:20]:
            botoes.append([InlineKeyboardButton(f"Ver #{cid} {carta_nome[:35]}", callback_data=f"wish|show|{cid}")])
    return "\n".join(linhas)[:4000], InlineKeyboardMarkup(botoes) if botoes else None

async def _mostrar_resultados_wishlist(query, context, busca: str, page: int = 0):
    page_size = 12
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM cartas WHERE nome ILIKE %s", (f"%{busca}%",))
    total = cur.fetchone()[0]
    total_paginas = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, total_paginas - 1))
    cur.execute("SELECT id, nome, tier FROM cartas WHERE nome ILIKE %s ORDER BY nome, tier, id LIMIT %s OFFSET %s", (f"%{busca}%", page_size, page * page_size))
    itens = cur.fetchall()
    cur.close()
    conn.close()
    context.user_data["wishlist_search_query"] = busca
    if not itens:
        texto = renderizar_template(obter_texto_publico("wishlist_sem_resultados"), busca=esc(busca))
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Voltar", callback_data="wish|home")]])
        if hasattr(query, "answer"):
            await query.answer()
            await query.edit_message_text(texto, parse_mode="HTML", reply_markup=markup)
        else:
            await query.reply_text(texto, parse_mode="HTML", reply_markup=markup)
        return
    botoes = []
    linha = []
    for cid, nome, tier in itens:
        linha.append(InlineKeyboardButton(f"#{cid} {nome[:28]} T{tier}", callback_data=f"wish|add|{cid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if total_paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"wish|searchpage|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{total_paginas}", callback_data="wish|noop"))
        if page + 1 < total_paginas:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"wish|searchpage|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="wish|home")])
    texto = renderizar_template(obter_texto_publico("wishlist_resultados"), busca=esc(busca))
    markup = InlineKeyboardMarkup(botoes)
    if hasattr(query, "answer"):
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await query.reply_text(texto, reply_markup=markup, parse_mode="HTML")

async def cmd_wishlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg:
        return
    verificar_usuario(user.id, user.username)
    identificador = " ".join(context.args).strip()
    if identificador:
        pessoa = _resolver_jogador(identificador)
        if not pessoa:
            await msg.reply_text("Não encontrei esse jogador. Ele precisa ter iniciado o bot antes.")
            return
        alvo_id = pessoa[0]
    else:
        alvo_id = user.id
    texto, markup = _montar_wishlist(alvo_id, dono_id=user.id if alvo_id == user.id else None)
    context.user_data["wishlist_owner_id"] = user.id
    await msg.reply_text(texto, reply_markup=markup, parse_mode="HTML")

async def callback_wishlist(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    partes = query.data.split("|")
    acao = partes[1]
    if acao == "show":
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT file_id, media_type, nome, tier FROM cartas WHERE id = %s", (carta_id,))
        carta = cur.fetchone()
        cur.close()
        conn.close()
        if not carta:
            await query.answer("Carta não encontrada.", show_alert=True)
            return
        await query.answer()
        legenda = f"💧 <b>Wishlist:</b> #{carta_id} {esc(carta[2])} (Tier {carta[3]})"
        await enviar_midia_carta(query.message, carta[0], carta[1], legenda, bot=context.bot)
        return

    if context.user_data.get("wishlist_owner_id") != query.from_user.id:
        await query.answer("Abra sua wishlist com /wishlist para usar esses botões.", show_alert=True)
        return
    if acao == "home":
        texto, markup = _montar_wishlist(query.from_user.id, dono_id=query.from_user.id)
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return
    if acao == "search":
        context.user_data["wishlist_search_pending"] = True
        await query.answer()
        await query.edit_message_text(obter_texto_publico("wishlist_busca"), parse_mode="HTML")
        return
    if acao == "searchpage":
        busca = context.user_data.get("wishlist_search_query", "")
        page = int(partes[2])
        await _mostrar_resultados_wishlist(query, context, busca, page)
        return
    if acao in ("addpage", "rempage"):
        page = int(partes[2])
        page_size = 12
        conn = get_db()
        cur = conn.cursor()
        if acao == "addpage":
            cur.execute("""
                SELECT COUNT(*) FROM cartas c
                WHERE NOT EXISTS (SELECT 1 FROM wishlists w WHERE w.user_id = %s AND w.carta_id = c.id)
            """, (query.from_user.id,))
            total = cur.fetchone()[0]
            cur.execute("""
                SELECT c.id, c.nome, c.tier FROM cartas c
                WHERE NOT EXISTS (SELECT 1 FROM wishlists w WHERE w.user_id = %s AND w.carta_id = c.id)
                ORDER BY c.nome, c.tier, c.id LIMIT %s OFFSET %s
            """, (query.from_user.id, page_size, page * page_size))
        else:
            cur.execute("SELECT COUNT(*) FROM wishlists WHERE user_id = %s", (query.from_user.id,))
            total = cur.fetchone()[0]
            cur.execute("""
                SELECT c.id, c.nome, c.tier FROM wishlists w JOIN cartas c ON c.id = w.carta_id
                WHERE w.user_id = %s ORDER BY c.nome, c.tier, c.id LIMIT %s OFFSET %s
            """, (query.from_user.id, page_size, page * page_size))
        itens = cur.fetchall()
        cur.close()
        conn.close()
        total_paginas = max(1, (total + page_size - 1) // page_size)
        botoes = []
        linha = []
        for cid, nome, tier in itens:
            label = f"#{cid} {nome[:28]} T{tier}"
            linha.append(InlineKeyboardButton(label, callback_data=f"wish|{'add' if acao == 'addpage' else 'remove'}|{cid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        if total_paginas > 1:
            nav = []
            if page > 0:
                nav.append(InlineKeyboardButton("⬅️", callback_data=f"wish|{acao}|{page - 1}"))
            nav.append(InlineKeyboardButton(f"{min(page + 1, total_paginas)}/{total_paginas}", callback_data="wish|noop"))
            if page + 1 < total_paginas:
                nav.append(InlineKeyboardButton("➡️", callback_data=f"wish|{acao}|{page + 1}"))
            botoes.append(nav)
        botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="wish|home")])
        chave_prompt = "wishlist_adicionar" if acao == "addpage" else "wishlist_remover"
        texto = obter_texto_publico(chave_prompt)
        await query.answer()
        await query.edit_message_text(texto, reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML")
        return
    if acao == "noop":
        await query.answer()
        return
    if acao in ("add", "remove"):
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        if acao == "add":
            cur.execute("INSERT INTO wishlists (user_id, carta_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (query.from_user.id, carta_id))
        else:
            cur.execute("DELETE FROM wishlists WHERE user_id = %s AND carta_id = %s", (query.from_user.id, carta_id))
        conn.commit()
        cur.close()
        conn.close()
        texto, markup = _montar_wishlist(query.from_user.id, dono_id=query.from_user.id)
        await query.answer("Wishlist atualizada.")
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")

async def cmd_loja(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg:
        return
    verificar_usuario(user.id, user.username)
    context.user_data["loja_owner"] = user.id
    await _mostrar_menu_loja(msg, user.id)

async def _mostrar_menu_loja(msg, user_id: int, editar: bool = False):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT aqua_coins, giros_restantes FROM usuarios WHERE user_id = %s", (user_id,))
    row = cur.fetchone() or (0, 0)
    cur.close()
    conn.close()
    texto = renderizar_template(obter_texto_publico("loja_menu"), saldo=row[0], giros=row[1])
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("💿 Vender cartas", callback_data="loja|vender")],
        [InlineKeyboardButton("🎲 Comprar mixes", callback_data="loja|comprar")],
    ])
    if editar:
        await msg.edit_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await msg.reply_text(texto, reply_markup=markup, parse_mode="HTML")

def _montar_menu_venda(user_id: int, page: int = 0):
    _, markup, page, total = _montar_botoes_inventario(user_id, "loja", page)
    linhas = [list(linha) for linha in markup.inline_keyboard]
    linhas.insert(-1, [InlineKeyboardButton("🔍 Pesquisar pelo nome", callback_data="loja|search")])
    return InlineKeyboardMarkup(linhas), page, total

async def _mostrar_resultados_venda(query, context, user_id: int, busca: str, page: int = 0):
    page_size = 10
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM (
            SELECT c.id FROM inventario i JOIN cartas c ON c.id = i.carta_id
            WHERE i.user_id = %s AND i.quantidade > 0 AND c.nome ILIKE %s
            GROUP BY c.id HAVING SUM(i.quantidade) > 0
        ) itens
    """, (user_id, f"%{busca}%"))
    total = cur.fetchone()[0]
    total_paginas = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, total_paginas - 1))
    cur.execute("""
        SELECT c.id, c.nome, c.tier, SUM(i.quantidade)
        FROM inventario i JOIN cartas c ON c.id = i.carta_id
        WHERE i.user_id = %s AND i.quantidade > 0 AND c.nome ILIKE %s
        GROUP BY c.id, c.nome, c.tier HAVING SUM(i.quantidade) > 0
        ORDER BY c.nome, c.tier, c.id LIMIT %s OFFSET %s
    """, (user_id, f"%{busca}%", page_size, page * page_size))
    itens = cur.fetchall()
    cur.close()
    conn.close()
    context.user_data["loja_search_query"] = busca
    if not itens:
        texto = renderizar_template(obter_texto_publico("loja_busca_vazia"), busca=esc(busca))
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Voltar", callback_data="loja|vender")]])
        if hasattr(query, "answer"):
            await query.answer()
            await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        else:
            await query.reply_text(texto, reply_markup=markup, parse_mode="HTML")
        return

    botoes = []
    linha = []
    grupos = {}
    for carta_id, nome, tier, quantidade in itens:
        linha.append(InlineKeyboardButton(f"#{carta_id} {nome[:25]} T{tier} ×{quantidade}", callback_data=f"loja|card|{carta_id}|0"))
        chave = nome.strip().casefold()
        if chave not in grupos:
            grupos[chave] = [carta_id, nome, 0, 0]
        grupos[chave][2] += 1
        grupos[chave][3] += quantidade
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    for carta_id, nome, tiers, quantidade in grupos.values():
        if tiers > 1:
            botoes.append([InlineKeyboardButton(f"Vender todos os tiers • {nome[:24]} ×{quantidade}", callback_data=f"loja|alltiers|{carta_id}")])
    if total_paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"loja|searchpage|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{total_paginas}", callback_data="loja|noop"))
        if page + 1 < total_paginas:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"loja|searchpage|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("🔍 Nova busca", callback_data="loja|search"), InlineKeyboardButton("⬅️ Voltar", callback_data="loja|vender")])
    texto = f"Cartas suas com <b>{esc(busca)}</b> — escolha uma versão ou todos os tiers:"
    markup = InlineKeyboardMarkup(botoes)
    if hasattr(query, "answer"):
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await query.reply_text(texto, reply_markup=markup, parse_mode="HTML")

async def _mostrar_resultados_inventario(query, context, user_id: int, prefixo: str, busca: str, page: int = 0):
    page_size = 10
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(DISTINCT c.id) FROM inventario i JOIN cartas c ON c.id=i.carta_id WHERE i.user_id=%s AND i.quantidade>0 AND c.nome ILIKE %s", (user_id, f"%{busca}%"))
    total = cur.fetchone()[0]
    paginas = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, paginas - 1))
    cur.execute("SELECT c.id, c.nome, c.tier, SUM(i.quantidade) FROM inventario i JOIN cartas c ON c.id=i.carta_id WHERE i.user_id=%s AND i.quantidade>0 AND c.nome ILIKE %s GROUP BY c.id,c.nome,c.tier ORDER BY c.nome,c.tier,c.id LIMIT %s OFFSET %s", (user_id, f"%{busca}%", page_size, page * page_size))
    itens = cur.fetchall()
    cur.close()
    conn.close()
    key = f"{prefixo}_search_query"
    context.user_data[key] = busca
    botoes = []
    linha = []
    for cid, nome, tier, qtd in itens:
        linha.append(InlineKeyboardButton(f"#{cid} {nome[:25]} T{tier} ×{qtd}", callback_data=f"{prefixo}|card|{cid}|0"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"{prefixo}|searchpage|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{paginas}", callback_data=f"{prefixo}|noop"))
        if page + 1 < paginas:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"{prefixo}|searchpage|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("🔍 Nova busca", callback_data=f"{prefixo}|search")])
    teclado = InlineKeyboardMarkup(botoes)
    texto = f"Cartas com <b>{esc(busca)}</b> — escolha uma:"
    if hasattr(query, "answer"):
        await query.answer()
        await query.edit_message_text(texto if itens else "Não encontrei cartas com esse nome.", reply_markup=teclado, parse_mode="HTML")
    else:
        await query.reply_text(texto if itens else "Não encontrei cartas com esse nome.", reply_markup=teclado, parse_mode="HTML")

async def _mostrar_opcoes_venda(query, context, carta_ids: list[int], nome: str, total: int, alltiers_id: int | None = None):
    context.user_data["loja_sale_cards"] = carta_ids
    context.user_data["loja_sale_name"] = nome
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT c.id, c.tier, c.event_id, COALESCE(SUM(i.quantidade),0) FROM cartas c LEFT JOIN inventario i ON i.carta_id=c.id AND i.user_id=%s WHERE c.id=ANY(%s) GROUP BY c.id,c.tier,c.event_id", (context.user_data.get("loja_owner"), carta_ids))
    precos = {cid: (150 if eid is not None else 1000 if tier == 6 else 1, qtd) for cid,tier,eid,qtd in cur.fetchall()}
    cur.close(); conn.close()
    fila_valores = [valor for cid in carta_ids for valor in [precos.get(cid, (1,0))[0]] * precos.get(cid,(1,0))[1]]
    quantidades = sorted({n for n in (1, 2, 3, 5, 10, total) if n <= total})
    botoes = []
    linha = []
    for qtd in quantidades:
        recebido_previsto = sum(fila_valores[:qtd])
        linha.append(InlineKeyboardButton(f"Vender {qtd} (+{recebido_previsto} EccoCoins)", callback_data=f"loja|venderq|{qtd}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if alltiers_id is not None:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(DISTINCT c.id) FROM cartas c JOIN inventario i ON i.carta_id=c.id WHERE i.user_id=%s AND LOWER(TRIM(c.nome))=LOWER(TRIM(%s)) AND i.quantidade>0", (context.user_data.get("loja_owner"), nome))
        total_tipos = cur.fetchone()[0]
        cur.close()
        conn.close()
        if total_tipos > 1:
            botoes.append([InlineKeyboardButton("Vender todos os tiers", callback_data=f"loja|alltiers|{alltiers_id}")])
    botoes.append([InlineKeyboardButton("✏️ Digitar quantidade", callback_data="loja|custom")])
    botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="loja|vender")])
    texto = f"Você tem {total}x <b>{esc(nome)}</b>. Cada carta comum vale 1 EccoCoin, SS+ vale 1.000 e carta de evento vale 150. Escolha a quantidade:"
    markup = InlineKeyboardMarkup(botoes)
    if hasattr(query, "answer"):
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await query.reply_text(texto, reply_markup=markup, parse_mode="HTML")

def _vender_copias_por_eccocoins(user_id: int, carta_ids: list[int], quantidade: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT user_id FROM usuarios WHERE user_id = %s FOR UPDATE", (user_id,))
    cur.fetchone()
    cur.execute("SELECT i.carta_id, SUM(i.quantidade), c.tier, c.event_id FROM inventario i JOIN cartas c ON c.id=i.carta_id WHERE i.user_id = %s AND i.carta_id = ANY(%s) GROUP BY i.carta_id,c.tier,c.event_id", (user_id, carta_ids))
    rows = cur.fetchall()
    disponiveis = {cid: qtd for cid, qtd, _, _ in rows}
    valores = {cid: (150 if event_id is not None else 1000 if tier == 6 else 1) for cid, _, tier, event_id in rows}
    if quantidade < 1 or sum(disponiveis.values()) < quantidade:
        conn.rollback()
        cur.close()
        conn.close()
        return False, 0, 0
    restante = quantidade
    recebido = 0
    for carta_id in carta_ids:
        vender = min(restante, disponiveis.get(carta_id, 0))
        if vender:
            if not _retirar_inventario(cur, user_id, carta_id, vender):
                conn.rollback()
                cur.close()
                conn.close()
                return False, 0, 0
            recebido += vender * valores.get(carta_id, 1)
            restante -= vender
        if restante == 0:
            break
    cur.execute("UPDATE usuarios SET aqua_coins = aqua_coins + %s WHERE user_id = %s RETURNING aqua_coins", (recebido, user_id))
    saldo = cur.fetchone()[0]
    conn.commit()
    cur.close()
    conn.close()
    return True, saldo, recebido

async def callback_loja(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user_id = context.user_data.get("loja_owner")
    if user_id != query.from_user.id:
        await query.answer("Abra /loja para usar seus botões.", show_alert=True)
        return
    partes = query.data.split("|")
    acao = partes[1]
    if acao == "vender":
        markup, _, total = _montar_menu_venda(user_id)
        if total == 0:
            await query.answer("Sua coleção está vazia.", show_alert=True)
            return
        await query.answer()
        await query.edit_message_text(obter_texto_publico("loja_venda_prompt"), reply_markup=markup, parse_mode="HTML")
        return
    if acao == "page":
        markup, _, _ = _montar_menu_venda(user_id, int(partes[2]))
        await query.answer()
        await query.edit_message_reply_markup(reply_markup=markup)
        return
    if acao == "search":
        context.user_data["loja_search_pending"] = True
        await query.answer()
        await query.edit_message_text(obter_texto_publico("loja_busca_prompt"), parse_mode="HTML")
        return
    if acao == "searchpage":
        busca = context.user_data.get("loja_search_query", "")
        await _mostrar_resultados_venda(query, context, user_id, busca, int(partes[2]))
        return
    if acao == "noop":
        await query.answer()
        return
    if acao == "cancel":
        await query.answer("Menu fechado.")
        await query.edit_message_text("Seleção de venda fechada. Use /loja para abrir novamente.")
        context.user_data.pop("loja_sale_cards", None)
        context.user_data.pop("loja_sale_name", None)
        context.user_data["loja_custom_pending"] = False
        context.user_data["loja_search_pending"] = False
        return
    if acao == "card":
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT c.nome, c.tier, SUM(i.quantidade) FROM cartas c JOIN inventario i ON i.carta_id=c.id WHERE c.id=%s AND i.user_id=%s GROUP BY c.id, c.nome, c.tier HAVING SUM(i.quantidade)>0", (carta_id, user_id))
        carta = cur.fetchone()
        cur.close()
        conn.close()
        if not carta:
            await query.answer("Essa carta não está mais na sua coleção.", show_alert=True)
            return
        await _mostrar_opcoes_venda(query, context, [carta_id], carta[0], carta[2], alltiers_id=carta_id)
        return
    if acao == "alltiers":
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM cartas WHERE id = %s", (carta_id,))
        carta = cur.fetchone()
        if carta:
            cur.execute("""
                SELECT c.id, c.nome, c.tier, SUM(i.quantidade)
                FROM cartas c JOIN inventario i ON i.carta_id = c.id
                WHERE i.user_id = %s AND LOWER(TRIM(c.nome)) = LOWER(TRIM(%s))
                GROUP BY c.id, c.nome, c.tier ORDER BY c.tier, c.id
            """, (user_id, carta[0]))
            variantes = cur.fetchall()
        else:
            variantes = []
        cur.close()
        conn.close()
        if not variantes:
            await query.answer("Não encontrei suas cartas desse personagem.", show_alert=True)
            return
        ids = [row[0] for row in variantes]
        total = sum(row[3] for row in variantes)
        await _mostrar_opcoes_venda(query, context, ids, f"{carta[0]} — todos os tiers", total)
        return
    if acao == "venderq":
        quantidade = int(partes[2])
        carta_ids = context.user_data.get("loja_sale_cards", [])
        nome = context.user_data.get("loja_sale_name", "carta")
        sucesso, saldo, recebido = _vender_copias_por_eccocoins(user_id, carta_ids, quantidade)
        if not sucesso:
            await query.answer("Você não tem mais essa quantidade.", show_alert=True)
            return
        context.user_data.pop("loja_sale_cards", None)
        context.user_data.pop("loja_sale_name", None)
        await query.answer("Venda concluída!")
        await query.edit_message_text(
            renderizar_template(obter_texto_publico("loja_vendido"), quantidade=quantidade, carta=esc(nome), saldo=saldo).replace(f"{quantidade} EccoCoins", f"{recebido} EccoCoins"),
            parse_mode="HTML",
        )
        return
    if acao == "custom":
        if not context.user_data.get("loja_sale_cards"):
            await query.answer("Escolha uma carta primeiro.", show_alert=True)
            return
        context.user_data["loja_custom_pending"] = True
        await query.answer()
        await query.edit_message_text(obter_texto_publico("loja_custom_prompt"), parse_mode="HTML")
        return
    if acao == "comprar":
        verificar_usuario(user_id, query.from_user.username)
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT aqua_coins FROM usuarios WHERE user_id = %s", (user_id,))
        moedas = cur.fetchone()[0]
        cur.close()
        conn.close()
        max_giros = moedas // 10
        if max_giros < 1:
            await query.answer("Você precisa de 10 EccoCoins para comprar um mix.", show_alert=True)
            return
        quantidades = [n for n in (1, 3, 5, 10) if n <= max_giros]
        botoes = []
        linha = []
        for qtd in quantidades:
            linha.append(InlineKeyboardButton(f"{qtd} mix(es) • {qtd * 10} 🫧", callback_data=f"loja|comprarq|{qtd}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        if max_giros not in quantidades:
            botoes.append([InlineKeyboardButton(f"Máximo ({max_giros} mixes)", callback_data="loja|comprarmax")])
        botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="loja|menu")])
        await query.answer()
        await query.edit_message_text(
            renderizar_template(obter_texto_publico("loja_compra_prompt"), max_giros=max_giros),
            reply_markup=InlineKeyboardMarkup(botoes),
        )
        return
    if acao in ("comprarq", "comprarmax"):
        qtd = None if acao == "comprarmax" else int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT aqua_coins, giros_restantes FROM usuarios WHERE user_id = %s FOR UPDATE", (user_id,))
        row = cur.fetchone()
        if not row:
            conn.rollback()
            cur.close()
            conn.close()
            await query.answer("Conta não encontrada.", show_alert=True)
            return
        moedas, giros = row
        if acao == "comprarmax":
            qtd = moedas // 10
        if qtd < 1 or moedas < qtd * 10:
            conn.rollback()
            cur.close()
            conn.close()
            await query.answer("Saldo insuficiente para essa compra.", show_alert=True)
            return
        saldo = moedas - qtd * 10
        total_giros = giros + qtd
        cur.execute("UPDATE usuarios SET aqua_coins = %s, giros_restantes = %s WHERE user_id = %s", (saldo, total_giros, user_id))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Mixes comprados!")
        await query.edit_message_text(
            renderizar_template(obter_texto_publico("loja_comprado"), quantidade=qtd, preco=qtd * 10, saldo=saldo, giros=total_giros),
            parse_mode="HTML",
        )
        return
    if acao == "menu":
        await query.answer()
        await _mostrar_menu_loja(query.message, user_id, editar=True)

async def handler_pesquisas_e_venda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    if context.user_data.get("equipe_add_pendente"):
        context.user_data.pop("equipe_add_pendente",None)
        if user.id not in SUPER_ADMINS:
            await msg.reply_text("Somente o superadministrador pode adicionar pessoas à equipe.")
            raise ApplicationHandlerStop
        try: target_id=int(msg.text.strip())
        except ValueError:
            await msg.reply_text("Envie o ID numérico do Telegram.")
            raise ApplicationHandlerStop
        if target_id in SUPER_ADMINS:
            await msg.reply_text("Essa pessoa já é o superadministrador principal.")
            raise ApplicationHandlerStop
        conn=get_db(); cur=conn.cursor()
        cur.execute("INSERT INTO admins(user_id,funcao) VALUES(%s,'parcial') ON CONFLICT(user_id) DO NOTHING",(target_id,))
        conn.commit(); cur.close(); conn.close()
        await msg.reply_text(f"Pessoa <code>{target_id}</code> adicionada como acesso parcial. Abra Studio → Ver administradores para escolher as permissões.",parse_mode="HTML")
        raise ApplicationHandlerStop
    if await handler_banimento_pesquisa(update, context):
        raise ApplicationHandlerStop
    if await _handler_texto_perfil(update, context):
        raise ApplicationHandlerStop
    if await _handler_texto_tagadm(update, context):
        raise ApplicationHandlerStop
    if context.user_data.get("evento_pendente"):
        manager = context.application.bot_data.get("eventos_manager")
        if manager and await manager.processar_texto(update, context):
            raise ApplicationHandlerStop
    busca = msg.text.strip()
    if context.user_data.get("dargiros_pendente"):
        try: amount=int(busca)
        except ValueError:
            await msg.reply_text("Digite um número inteiro positivo."); raise ApplicationHandlerStop
        if amount<=0:
            await msg.reply_text("Digite um número inteiro positivo."); raise ApplicationHandlerStop
        target_id=context.user_data.pop("dargiros_pendente")
        total=await _dar_giros_alvo(context.bot,msg.chat_id,target_id,amount)
        await msg.reply_text(f"✅ +{amount} giros para <code>{target_id}</code>. Total disponível: <b>{total}</b>.",parse_mode="HTML")
        raise ApplicationHandlerStop
    if context.user_data.get("catalogo_search_pending"):
        context.user_data["catalogo_search_pending"] = False
        if not busca:
            await msg.reply_text("Digite um nome para pesquisar no catálogo.")
        else:
            await _mostrar_busca_catalogo(msg, context, busca, 0)
        raise ApplicationHandlerStop
    if context.user_data.get("cm_search_pending"):
        await catmgr_search_text(update, context)
        raise ApplicationHandlerStop
    if context.user_data.get("tradeui_search_pending"):
        context.user_data["tradeui_search_pending"] = False
        fluxo = context.user_data.get("tradeui", {})
        dono_lista = fluxo.get("target_id") if fluxo.get("offered_id") else user.id
        await _mostrar_resultados_inventario(msg, context, dono_lista, "tradeui", busca)
        raise ApplicationHandlerStop
    if context.user_data.get("doarui_search_pending"):
        context.user_data["doarui_search_pending"] = False
        await _mostrar_resultados_inventario(msg, context, user.id, "doarui", busca)
        raise ApplicationHandlerStop
    if context.user_data.get("wishlist_search_pending"):
        context.user_data["wishlist_search_pending"] = False
        if not busca:
            await msg.reply_text("Digite pelo menos uma parte do nome para pesquisar.")
            raise ApplicationHandlerStop
        await _mostrar_resultados_wishlist(msg, context, busca)
        raise ApplicationHandlerStop
    if context.user_data.get("loja_search_pending"):
        context.user_data["loja_search_pending"] = False
        if not busca:
            await msg.reply_text("Digite pelo menos uma parte do nome para pesquisar.")
            raise ApplicationHandlerStop
        await _mostrar_resultados_venda(msg, context, user.id, busca)
        raise ApplicationHandlerStop
    if context.user_data.get("loja_custom_pending"):
        try:
            quantidade = int(busca)
        except ValueError:
            await msg.reply_text("Digite somente um número inteiro positivo.")
            raise ApplicationHandlerStop
        if quantidade < 1:
            await msg.reply_text("A quantidade precisa ser maior que zero.")
            raise ApplicationHandlerStop
        carta_ids = context.user_data.get("loja_sale_cards", [])
        nome = context.user_data.get("loja_sale_name", "carta")
        sucesso, saldo, recebido = _vender_copias_por_eccocoins(user.id, carta_ids, quantidade)
        if not sucesso:
            await msg.reply_text("Você não tem essa quantidade disponível para venda.")
            context.user_data["loja_custom_pending"] = False
            raise ApplicationHandlerStop
        context.user_data["loja_custom_pending"] = False
        context.user_data.pop("loja_sale_cards", None)
        context.user_data.pop("loja_sale_name", None)
        await msg.reply_text(
            renderizar_template(obter_texto_publico("loja_vendido"), quantidade=quantidade, carta=esc(nome), saldo=saldo).replace(f"{quantidade} EccoCoins", f"{recebido} EccoCoins"),
            parse_mode="HTML",
        )
        raise ApplicationHandlerStop

async def cmd_carta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return

    try:
        carta_id = int(context.args[0].replace("#", ""))
    except (IndexError, ValueError):
        await msg.reply_text("Uso: <code>/carta ID</code> (ex: <code>/carta 5</code>)", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nome, cat.id, cat.nome, sub.id, sub.nome, subsub.id, subsub.nome,
               c.tier, c.file_id, c.media_type
        FROM cartas c
        JOIN categorias cat ON c.categoria_id = cat.id
        LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
        LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
        WHERE c.id = %s
    """, (carta_id,))
    carta = cur.fetchone()
    cur.close()
    conn.close()

    if not carta:
        await msg.reply_text("Carta não encontrada.")
        return

    cid, nome, cid_cat, nome_cat, cid_sub, nome_sub, cid_subsub, nome_subsub, tier, file_id, media_type = carta
    t_cfg = TIERS_CONFIG[tier]
    t_em = obter_emoji_tier(tier)
    cat_codigo, local_str = formatar_local_carta(cid_cat, nome_cat, cid_sub, nome_sub, cid_subsub, nome_subsub)
    legenda = (
        f"{t_em} <b>{cid}. {esc(nome)}.</b>\n"
        f"💿 <b>{cat_codigo}. {local_str}</b>\n"
        f"🔮 <b>Raridade:</b> {t_cfg['nome']}"
    )
    await enviar_midia_carta(msg, file_id, media_type, legenda, bot=context.bot)

# ==========================================
# SISTEMA DE TROCAS (JOGADORES)
# ==========================================
def _teclado_curtida(carta_id: int, user_id: int, total: int):
    return InlineKeyboardMarkup([[InlineKeyboardButton(f"🪼 {total}",callback_data=f"carta|curtir|{carta_id}|{user_id}")]])

async def _enviar_carta_por_id(target, user_id: int, carta_id: int, bot):
    conn=get_db(); cur=conn.cursor()
    cur.execute("""
        SELECT c.id,c.nome,cat.id,cat.nome,sub.id,sub.nome,subsub.id,subsub.nome,c.tier,c.file_id,c.media_type,
               e.nome,
               COALESCE((SELECT SUM(i.quantidade) FROM inventario i WHERE i.user_id=%s AND i.carta_id=c.id),0)
        FROM cartas c JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias sub ON sub.id=c.subcategoria_id
        LEFT JOIN subsubcategorias subsub ON subsub.id=c.subsubcategoria_id
        LEFT JOIN eventos e ON e.id=c.event_id WHERE c.id=%s
    """,(user_id,carta_id)); row=cur.fetchone(); cur.close(); conn.close()
    if not row:
        message=target.message if hasattr(target,"message") else target
        await message.reply_text("Carta não encontrada."); return
    cid,nome,cid_cat,cat_nome,sid,sub_nome,ssid,subsub_nome,tier,file_id,media_type,event_name,owned=row
    codigo,local=formatar_local_carta(cid_cat,cat_nome,sid,sub_nome,ssid,subsub_nome)
    label = f"🎄 Evento: {esc(event_name)}" if event_name else f"{obter_emoji_tier(tier)} {TIERS_CONFIG[tier]['curto']}"
    if not event_name and not categoria_usa_tiers(cid_cat,sid,ssid,nome):
        label = '🃏 Unitário'
    tags_text=_texto_tags([cid])
    caption=renderizar_template(
        obter_texto_publico("carta_texto"),
        tier_label=label,
        carta_id=cid,
        nome=esc(nome),
        cat_codigo=codigo,
        local=local,
        quantidade=int(owned or 0),
        tags=("\n"+tags_text) if tags_text else "",
    )
    message=target.message if hasattr(target,"message") else target
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT COUNT(*),COALESCE(BOOL_OR(user_id=%s),FALSE) FROM carta_curtidas WHERE carta_id=%s",(user_id,cid))
    total_curtidas,curtiu=cur.fetchone(); cur.close(); conn.close()
    markup=_teclado_curtida(cid,user_id,total_curtidas)
    await enviar_midia_carta(message,file_id,media_type,caption,bot=bot,reply_markup=markup)

async def cmd_carta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message; user=update.effective_user
    if not msg or not user: return
    verificar_usuario(user.id,user.username)
    term=" ".join(context.args).strip().lstrip("#")
    if not term:
        await msg.reply_text("Use <code>/carta ID</code> ou <code>/carta nome</code>.",parse_mode="HTML"); return
    if term.isdigit():
        await _enviar_carta_por_id(msg,user.id,int(term),context.bot); return
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT c.id,c.nome,c.tier,e.nome FROM cartas c LEFT JOIN eventos e ON e.id=c.event_id WHERE c.nome ILIKE %s ORDER BY c.nome,c.tier,c.id LIMIT 10",(f"%{term}%",)); rows=cur.fetchall(); cur.close(); conn.close()
    if not rows:
        await msg.reply_text(f"Não encontrei cartas com <b>{esc(term)}</b>.",parse_mode="HTML"); return
    buttons=[[InlineKeyboardButton(f"#{cid} {nome[:30]} · {evento or f'Tier {tier}'}",callback_data=f"carta|id|{cid}|{user.id}")] for cid,nome,tier,evento in rows]
    await msg.reply_text(f"Resultados para <b>{esc(term)}</b>. Escolha a versão da carta:",reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def callback_carta_busca(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; _,action,carta_id,user_id=q.data.split("|")
    carta_id,user_id=int(carta_id),int(user_id)
    if action=="curtir":
        user_id=q.from_user.id
        verificar_usuario(user_id,q.from_user.username)
        conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT 1 FROM carta_curtidas WHERE carta_id=%s AND user_id=%s",(carta_id,user_id))
        ja_curtiu=cur.fetchone() is not None
        if ja_curtiu:
            cur.execute("DELETE FROM carta_curtidas WHERE carta_id=%s AND user_id=%s",(carta_id,user_id))
            cur.execute("DELETE FROM curtidas_wishlist_auto WHERE carta_id=%s AND user_id=%s RETURNING carta_id",(carta_id,user_id))
            removeu_wishlist_auto=cur.fetchone() is not None
            if removeu_wishlist_auto:
                cur.execute("DELETE FROM wishlists WHERE carta_id=%s AND user_id=%s",(carta_id,user_id))
            curtiu=False
        else:
            cur.execute("INSERT INTO carta_curtidas(carta_id,user_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",(carta_id,user_id))
            cur.execute("INSERT INTO wishlists(user_id,carta_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",(user_id,carta_id))
            adicionou_wishlist_auto=cur.rowcount>0
            if adicionou_wishlist_auto:
                cur.execute("INSERT INTO curtidas_wishlist_auto(user_id,carta_id) VALUES(%s,%s) ON CONFLICT DO NOTHING",(user_id,carta_id))
            curtiu=True
        cur.execute("SELECT COUNT(*),COALESCE(BOOL_OR(user_id=%s),FALSE) FROM carta_curtidas WHERE carta_id=%s",(user_id,carta_id)); total,curtiu=cur.fetchone()
        conn.commit(); cur.close(); conn.close()
        if ja_curtiu:
            aviso="Removida da wishlist." if removeu_wishlist_auto else "A carta continua na wishlist."
        else:
            aviso="Adicionada à wishlist." if adicionou_wishlist_auto else "A carta já estava na wishlist."
        await q.answer(aviso,show_alert=True)
        markup=_teclado_curtida(carta_id,q.from_user.id,total)
        await q.edit_message_reply_markup(reply_markup=markup)
        return
    if q.from_user.id!=user_id:
        await q.answer("Abra sua própria busca com /carta.",show_alert=True); return
    await q.answer(); await _enviar_carta_por_id(q,user_id=user_id,carta_id=carta_id,bot=context.bot)

