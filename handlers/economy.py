"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ['_montar_wishlist', '_mostrar_resultados_wishlist', 'cmd_wishlist', 'callback_wishlist', '_mostrar_resultados_inventario', 'handler_pesquisas_e_venda', 'cmd_carta', '_enviar_carta_por_id', 'callback_carta_busca']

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
            if cur.rowcount:
                from handlers.beta_store import event
                event(cur,query.from_user.id,'wishlist_interest',card=carta_id)
        else:
            cur.execute("DELETE FROM wishlists WHERE user_id = %s AND carta_id = %s", (query.from_user.id, carta_id))
        conn.commit()
        cur.close()
        conn.close()
        texto, markup = _montar_wishlist(query.from_user.id, dono_id=query.from_user.id)
        await query.answer("Wishlist atualizada.")
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")


async def _mostrar_resultados_inventario(query, context, user_id: int, prefixo: str, busca: str, page: int = 0):
    if prefixo in ('tradeui','doarui'):
        from .negotiations import require
        from .beta_common import tx
        flow=context.user_data.get(prefixo,{})
        try:
            with tx() as cur:require(cur,flow.get('session_token'),flow.get('sender_id'),flow.get('target_id'),'trade' if prefixo=='tradeui' else 'donation')
        except ValueError as error:
            message=query.message if hasattr(query,'answer') else query
            await message.reply_text(str(error));return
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
        panel=await query.reply_text(texto if itens else "Não encontrei cartas com esse nome.", reply_markup=teclado, parse_mode="HTML")
        if prefixo in ('tradeui','doarui'):
            context.user_data[prefixo].update(panel_id=panel.message_id,panel_chat=query.chat_id)


async def handler_pesquisas_e_venda(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text:
        return
    if await handler_loja_texto(update,context):
        raise ApplicationHandlerStop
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


# ==========================================
# SISTEMA DE TROCAS (JOGADORES)
# ==========================================
def _teclado_curtida(carta_id: int, user_id: int, total: int):
    from handlers.emoji_rules import symbol_button
    return InlineKeyboardMarkup([[symbol_button(str(total),f'carta|curtir|{carta_id}|{user_id}',obter_emoji_padrao('curtida'),'🪼',obter_versao_textos_publicos())]])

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
    msg=update.effective_message;user=update.effective_user
    if not msg or not user:return
    verificar_usuario(user.id,user.username)
    term=' '.join(context.args or []).strip().lstrip('#')
    if not term:
        await msg.reply_text('Use /carta ID ou /carta nome. Para escolher tier: /carta nome T2.');return
    if term.isdigit():
        await _enviar_carta_por_id(msg,user.id,int(term),context.bot);return
    from handlers.card_search import parse_card_query
    from handlers.emoji_rules import tier_button,send_with_emoji_fallback
    term,requested_tier=parse_card_query(term)
    if not term:
        await msg.reply_text('Informe o nome antes do tier. Exemplo: /carta Kagamine Len T2');return
    conn=get_db(); cur=conn.cursor()
    try:
        sql="SELECT c.id,c.nome,c.tier,e.nome FROM cartas c LEFT JOIN eventos e ON e.id=c.event_id WHERE c.nome ILIKE %s"
        params=[f'%{term}%']
        if requested_tier:
            sql+=' AND c.tier=%s AND c.event_id IS NULL';params.append(requested_tier)
        cur.execute(sql+' ORDER BY c.nome,c.tier,c.id LIMIT 10',tuple(params))
        rows=cur.fetchall()
        missing_tier=bool(requested_tier and not rows)
        if missing_tier:
            cur.execute("SELECT c.id,c.nome,c.tier,e.nome FROM cartas c LEFT JOIN eventos e ON e.id=c.event_id WHERE c.nome ILIKE %s ORDER BY c.nome,c.tier,c.id LIMIT 10",(f'%{term}%',))
            rows=cur.fetchall()
    finally:
        cur.close();conn.close()
    if not rows:
        await msg.reply_text(f'Não encontrei cartas com <b>{esc(term)}</b>.',parse_mode='HTML');return
    if len(rows)==1 and not missing_tier:
        await _enviar_carta_por_id(msg,user.id,rows[0][0],context.bot);return
    buttons=[]
    for cid,nome,tier,evento in rows:
        label=f'#{cid} {nome[:30]}'
        button=(InlineKeyboardButton(f'{label} · {evento}',callback_data=f'carta|id|{cid}|{user.id}') if evento else
                tier_button(label,tier,f'carta|id|{cid}|{user.id}',obter_emoji_tier(tier),obter_versao_textos_publicos()))
        buttons.append([button])
    title=(f'Não encontrei o tier solicitado para <b>{esc(term)}</b>. Veja as versões disponíveis:' if missing_tier else f'Resultados para <b>{esc(term)}</b>. Escolha a versão:')
    await send_with_emoji_fallback(msg.reply_text,text=title,reply_markup=InlineKeyboardMarkup(buttons),parse_mode='HTML')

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
            from handlers.beta_store import event
            event(cur,user_id,"wishlist_interest",card=carta_id)
            curtiu=True
        cur.execute("SELECT COUNT(*),COALESCE(BOOL_OR(user_id=%s),FALSE) FROM carta_curtidas WHERE carta_id=%s",(user_id,carta_id)); total,curtiu=cur.fetchone()
        conn.commit(); cur.close(); conn.close()
        if ja_curtiu:
            aviso="Removida da wishlist." if removeu_wishlist_auto else "A carta continua na wishlist."
        else:
            aviso="Adicionada à wishlist." if adicionou_wishlist_auto else "A carta já estava na wishlist."
        await q.answer(aviso,show_alert=True)
        markup=_teclado_curtida(carta_id,q.from_user.id,total)
        from handlers.emoji_rules import send_with_emoji_fallback
        await send_with_emoji_fallback(q.edit_message_reply_markup,reply_markup=markup)
        return
    if q.from_user.id!=user_id:
        await q.answer("Abra sua própria busca com /carta.",show_alert=True); return
    await q.answer(); await _enviar_carta_por_id(q,user_id=user_id,carta_id=carta_id,bot=context.bot)

