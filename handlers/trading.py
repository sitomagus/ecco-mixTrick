"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations
import asyncio

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["_resolver_jogador", "_montar_botoes_inventario", "_retirar_inventario", "_adicionar_inventario", "cmd_trocar", "callback_troca_ui", "_avisar_troca_encerrada", "callback_troca", "cmd_doar", "callback_doarui"]

def _resolver_jogador(identificador: str):
    valor = identificador.strip().lstrip("@").strip()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT user_id, username, apelido FROM usuarios WHERE LOWER(username) = LOWER(%s) OR LOWER(TRIM(apelido)) = LOWER(%s) LIMIT 1",
        (valor, valor),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    return row

def _montar_botoes_inventario(user_id: int, prefixo: str, page: int = 0, itens_por_pagina: int = 10):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM (
            SELECT i.carta_id FROM inventario i JOIN cartas c ON c.id=i.carta_id WHERE i.user_id = %s AND (%s <> 'doarui' OR c.event_id IS NULL) GROUP BY i.carta_id HAVING SUM(i.quantidade) > 0
        ) itens
    """, (user_id, prefixo))
    total = cur.fetchone()[0]
    total_paginas = max(1, (total + itens_por_pagina - 1) // itens_por_pagina)
    page = max(0, min(page, total_paginas - 1))
    cur.execute("""
        SELECT c.id, c.nome, c.tier, SUM(i.quantidade)
        FROM inventario i JOIN cartas c ON c.id = i.carta_id
        WHERE i.user_id = %s AND (%s <> 'doarui' OR c.event_id IS NULL)
        GROUP BY c.id, c.nome, c.tier
        HAVING SUM(i.quantidade) > 0
        ORDER BY c.nome, c.tier, c.id
        LIMIT %s OFFSET %s
    """, (user_id, prefixo, itens_por_pagina, page * itens_por_pagina))
    itens = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for carta_id, nome, tier, quantidade in itens:
        titulo = f"#{carta_id} {nome[:27]} T{tier} ×{quantidade}"
        linha.append(InlineKeyboardButton(titulo, callback_data=f"{prefixo}|card|{carta_id}|{page}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if total_paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"{prefixo}|page|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{total_paginas}", callback_data=f"{prefixo}|noop"))
        if page + 1 < total_paginas:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"{prefixo}|page|{page + 1}"))
        botoes.append(nav)
    if prefixo in ("tradeui", "doarui"):
        botoes.append([InlineKeyboardButton("🔍 Pesquisar por nome", callback_data=f"{prefixo}|search")])
    botoes.append([InlineKeyboardButton("Cancelar", callback_data=f"{prefixo}|cancel")])
    return itens, InlineKeyboardMarkup(botoes), page, total

def _retirar_inventario(cur, user_id: int, carta_id: int, quantidade: int) -> bool:
    cur.execute('SELECT user_id FROM usuarios WHERE user_id=%s FOR UPDATE',(user_id,))
    if not cur.fetchone():return False
    cur.execute(
        "SELECT id, quantidade FROM inventario WHERE user_id = %s AND carta_id = %s ORDER BY id FOR UPDATE",
        (user_id, carta_id),
    )
    rows = cur.fetchall()
    total = sum(q or 0 for _, q in rows)
    cur.execute('SELECT COALESCE(SUM(quantity),0) FROM beta_market WHERE owner=%s AND card=%s AND active',(user_id,carta_id))
    reserved=int(cur.fetchone()[0])
    if quantidade < 1 or total-reserved < quantidade:
        return False
    restante = total - quantidade
    if restante:
        cur.execute("UPDATE inventario SET quantidade = %s WHERE id = %s", (restante, rows[0][0]))
        extras = [row_id for row_id, _ in rows[1:]]
        if extras:
            cur.execute("DELETE FROM inventario WHERE id = ANY(%s)", (extras,))
    else:
        cur.execute("DELETE FROM inventario WHERE user_id = %s AND carta_id = %s", (user_id, carta_id))
    return True

def _adicionar_inventario(cur, user_id: int, carta_id: int, quantidade: int):
    cur.execute(
        "SELECT id, quantidade FROM inventario WHERE user_id = %s AND carta_id = %s ORDER BY id FOR UPDATE",
        (user_id, carta_id),
    )
    rows = cur.fetchall()
    if rows:
        cur.execute(
            "UPDATE inventario SET quantidade = %s WHERE id = %s",
            (sum(q or 0 for _, q in rows) + quantidade, rows[0][0]),
        )
        extras = [row_id for row_id, _ in rows[1:]]
        if extras:
            cur.execute("DELETE FROM inventario WHERE id = ANY(%s)", (extras,))
    else:
        cur.execute(
            "INSERT INTO inventario (user_id, carta_id, quantidade) VALUES (%s, %s, %s)",
            (user_id, carta_id, quantidade),
        )

async def cmd_trocar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    remetente = update.effective_user
    if not msg or not remetente:
        return
    verificar_usuario(remetente.id, remetente.username)
    identificador = " ".join(context.args).strip()
    if not identificador and msg.reply_to_message and msg.reply_to_message.from_user:
        alvo = msg.reply_to_message.from_user
        identificador = alvo.username or obter_apelido(alvo.id, alvo.username)[0]
    if not identificador:
        await msg.reply_text(
            "Use <code>/trocar @usuario</code> ou <code>/trocar apelido</code>. Depois escolha as cartas pelos botões.",
            parse_mode="HTML"
        )
        return
    destinatario = _resolver_jogador(identificador)
    if not destinatario:
        await msg.reply_text("Não encontrei esse jogador. Ele precisa ter iniciado o bot antes.")
        return
    destinatario_id, target_username, target_alias = destinatario
    if destinatario_id == remetente.id:
        await msg.reply_text("Você não pode trocar cartas consigo mesmo.")
        return
    itens, markup, _, total = _montar_botoes_inventario(remetente.id, "tradeui")
    if total == 0:
        await msg.reply_text("Sua coleção está vazia; não há carta para oferecer.")
        return
    context.user_data["tradeui"] = {
        "sender_id": remetente.id,
        "target_id": destinatario_id,
        "target_name": (target_alias or (f"@{target_username}" if target_username else str(destinatario_id))),
        "origin_group_id": msg.chat_id if msg.chat.type in ("group", "supergroup") else None,
    }
    await msg.reply_text(
        f"Escolha a carta que você oferece para <b>{esc(context.user_data['tradeui']['target_name'])}</b>:",
        reply_markup=markup,
        parse_mode="HTML",
    )

async def callback_troca_ui(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    fluxo = context.user_data.get("tradeui")
    if not fluxo or fluxo.get("sender_id") != query.from_user.id:
        await query.answer("Esse menu de troca expirou.", show_alert=True)
        return
    partes = query.data.split("|")
    acao = partes[1]
    if acao == "search":
        context.user_data["tradeui_search_pending"] = True
        await query.answer()
        await query.edit_message_text("Digite o nome da carta que deseja oferecer ou receber:")
        return
    if acao == "searchpage":
        dono_lista = fluxo["target_id"] if fluxo.get("offered_id") else query.from_user.id
        await _mostrar_resultados_inventario(query, context, dono_lista, "tradeui", context.user_data.get("tradeui_search_query", ""), int(partes[2]))
        return
    if acao == "cancel":
        context.user_data.pop("tradeui", None)
        await query.answer("Cancelado.")
        await query.edit_message_text("Proposta de troca cancelada.")
        return
    if acao == "noop":
        await query.answer()
        return
    if acao == "page":
        dono_lista = fluxo["target_id"] if fluxo.get("offered_id") else query.from_user.id
        itens, markup, _, total = _montar_botoes_inventario(dono_lista, "tradeui", int(partes[2]))
        await query.answer()
        await query.edit_message_reply_markup(reply_markup=markup)
        return
    if acao == "card":
        carta_id = int(partes[2])
        if not fluxo.get("offered_id"):
            conn = get_db()
            cur = conn.cursor()
            cur.execute("SELECT c.nome, c.tier, c.event_id FROM cartas c JOIN inventario i ON i.carta_id=c.id WHERE c.id=%s AND i.user_id=%s AND i.quantidade>0 LIMIT 1", (carta_id, query.from_user.id))
            carta = cur.fetchone()
            cur.close()
            conn.close()
            if not carta:
                await query.answer("Essa carta não está mais na sua coleção.", show_alert=True)
                return
            if carta[2] is not None and carta[1] < 4:
                await query.answer("Carta de evento só pode ser trocada por tier 4, tier 5, SS+ ou outra carta de evento.", show_alert=True)
                return
            fluxo["offered_id"] = carta_id
            _, markup, _, total = _montar_botoes_inventario(fluxo["target_id"], "tradeui")
            if total == 0:
                await query.answer("Essa pessoa ainda não tem cartas para trocar.", show_alert=True)
                context.user_data.pop("tradeui", None)
                await query.edit_message_text("Troca cancelada: o destinatário ainda não possui cartas.")
                return
            await query.answer("Carta oferecida selecionada.")
            await query.edit_message_text(
                f"Você oferece <b>{esc(carta[0])}</b> (Tier {carta[1]}). Escolha a carta que deseja receber de <b>{esc(fluxo['target_name'])}</b>:",
                reply_markup=markup,
                parse_mode="HTML",
            )
            return

        pedido_id = carta_id
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT c.nome, c.tier, c.event_id FROM cartas c JOIN inventario i ON i.carta_id=c.id WHERE c.id=%s AND i.user_id=%s AND i.quantidade>0 LIMIT 1", (pedido_id, fluxo["target_id"]))
        pedida = cur.fetchone()
        cur.execute("SELECT nome, tier FROM cartas WHERE id = %s", (fluxo["offered_id"],))
        oferecida = cur.fetchone()
        if not pedida or not oferecida:
            cur.close()
            conn.close()
            await query.answer("Uma das cartas não está mais disponível.", show_alert=True)
            context.user_data.pop("tradeui", None)
            return
        cur.execute("SELECT event_id FROM cartas WHERE id=%s", (fluxo["offered_id"]))
        evento_oferecida = cur.fetchone()[0]
        evento_pedida = pedida[2]
        if (evento_oferecida is not None and evento_pedida is None and pedida[1] < 4) or (evento_pedida is not None and evento_oferecida is None and oferecida[1] < 4):
            cur.close(); conn.close()
            await query.answer("Carta de evento só pode ser trocada por tier 4, tier 5, SS+ ou outra carta de evento.", show_alert=True)
            return
        cur.execute(
            "INSERT INTO trocas (remetente_id, destinatario_id, carta_oferecida_id, carta_pedida_id, origin_chat_id) VALUES (%s, %s, %s, %s, %s) RETURNING id",
            (query.from_user.id, fluxo["target_id"], fluxo["offered_id"], pedido_id, fluxo.get("origin_group_id")),
        )
        troca_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        conn.close()

        apelido_sender, _ = obter_apelido(query.from_user.id, query.from_user.username)
        texto = renderizar_template(
            obter_texto_publico("troca_proposta"),
            troca_id=troca_id,
            remetente=esc(apelido_sender),
            oferecida=esc(oferecida[0]),
            tier_oferecida=oferecida[1],
            pedida=esc(pedida[0]),
            tier_pedida=pedida[1],
        )
        botoes = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Aceitar", callback_data=f"trade|aceitar|{troca_id}"),
            InlineKeyboardButton("❌ Recusar", callback_data=f"trade|recusar|{troca_id}"),
        ]])
        try:
            await context.bot.send_message(chat_id=fluxo["target_id"], text=texto, reply_markup=botoes, parse_mode="HTML")
        except Exception:
            conn = get_db()
            cur = conn.cursor()
            cur.execute("UPDATE trocas SET status = 'cancelada' WHERE id = %s", (troca_id,))
            conn.commit()
            cur.close()
            conn.close()
            await query.answer("Não consegui enviar a proposta. Peça ao destinatário para abrir o bot com /start.", show_alert=True)
            context.user_data.pop("tradeui", None)
            return
        context.user_data.pop("tradeui", None)
        await query.answer("Proposta enviada.")
        await query.edit_message_text(
            renderizar_template(obter_texto_publico("troca_enviada"), destinatario=esc(fluxo["target_name"])),
            parse_mode="HTML",
        )

async def _avisar_troca_encerrada(bot, troca_id: int, rem_id: int, dest_id: int, origin_chat_id, status: str):
    texto_privado = renderizar_template(obter_texto_publico("troca_status_privado"), troca_id=troca_id, status=esc(status))
    # O destinatário já recebe o resultado editado no privado; envie a cópia ao proponente.
    try:
        await bot.send_message(chat_id=rem_id, text=texto_privado, parse_mode="HTML")
    except Exception:
        pass
    if origin_chat_id:
        nome_rem, _ = obter_apelido(rem_id, None)
        nome_dest, _ = obter_apelido(dest_id, None)
        try:
            await bot.send_message(
                chat_id=origin_chat_id,
                text=renderizar_template(obter_texto_publico("troca_status_grupo"), remetente=esc(nome_rem), destinatario=esc(nome_dest), troca_id=troca_id, status=esc(status)),
                parse_mode="HTML",
            )
        except Exception:
            pass

async def callback_troca(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, acao, troca_id_str = query.data.split("|")
    troca_id = int(troca_id_str)
    from .transfer_safety import suspicious
    if acao not in ('aceitar','recusar'):
        await suspicious(update,context,'acao_troca_invalida');return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT remetente_id, destinatario_id, carta_oferecida_id, carta_pedida_id, status, origin_chat_id FROM trocas WHERE id = %s FOR UPDATE", (troca_id,))
    troca = cur.fetchone()

    if not troca or troca[4] != "pendente":
        await suspicious(update,context,"repeticao_troca_encerrada")
        await query.answer("Essa troca já foi encerrada.", show_alert=True)
        cur.close()
        conn.close()
        return

    rem_id, dest_id, c_oferecida, c_pedida, _, origin_chat_id = troca

    if acao == "recusar":
        if query.from_user.id != dest_id:
            await query.answer("Apenas o destinatário pode recusar essa proposta.", show_alert=True)
            cur.close()
            conn.close()
            return
        cur.execute("UPDATE trocas SET status = 'recusada' WHERE id = %s", (troca_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Troca recusada.")
        await query.edit_message_text(renderizar_template(obter_texto_publico("troca_recusada"), troca_id=troca_id), parse_mode="HTML")
        await _avisar_troca_encerrada(context.bot, troca_id, rem_id, dest_id, origin_chat_id, "foi recusada")
        return

    if query.from_user.id != dest_id:
        await suspicious(update,context,"aceite_por_usuario_indevido")
        await query.answer("Apenas quem recebeu a proposta pode aceitar!", show_alert=True)
        cur.close()
        conn.close()
        return

    cur.execute('SELECT user_id FROM usuarios WHERE user_id=ANY(%s) ORDER BY user_id FOR UPDATE',([rem_id,dest_id],))
    cur.fetchall()
    from handlers.beta_common import catalog
    from handlers.beta_market import check_trade
    try:check_trade({c_oferecida:1},{c_pedida:1},{c['id']:c for c in catalog(cur)})
    except ValueError as error:
        conn.rollback();cur.close();conn.close()
        await query.answer(str(error),show_alert=True)
        return
    cur.execute("SAVEPOINT trade_transfer")
    if not _retirar_inventario(cur, rem_id, c_oferecida, 1) or not _retirar_inventario(cur, dest_id, c_pedida, 1):
        cur.execute("ROLLBACK TO SAVEPOINT trade_transfer")
        cur.execute("UPDATE trocas SET status = 'cancelada' WHERE id = %s", (troca_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Falta uma das cartas no inventário!", show_alert=True)
        await query.edit_message_text(f"⚠️ Troca #{troca_id} cancelada por falta de cartas.")
        return
    cur.execute("RELEASE SAVEPOINT trade_transfer")

    _adicionar_inventario(cur, dest_id, c_oferecida, 1)
    _adicionar_inventario(cur, rem_id, c_pedida, 1)
    conquistas_destino, _ = registrar_conquistas_vitrine(cur, dest_id, [c_oferecida])
    conquistas_remetente, _ = registrar_conquistas_vitrine(cur, rem_id, [c_pedida])
    from handlers.beta_store import event
    event(cur,rem_id,'trade',other=dest_id,give={c_oferecida:1},receive={c_pedida:1})
    event(cur,dest_id,'trade',other=rem_id,give={c_pedida:1},receive={c_oferecida:1})
    cur.execute("UPDATE trocas SET status = 'aceita' WHERE id = %s", (troca_id,))
    conn.commit()
    cur.close()
    conn.close()

    await query.answer("Troca concluída!")
    await query.edit_message_text(renderizar_template(obter_texto_publico("troca_aceita"), troca_id=troca_id), parse_mode="HTML")
    for user_id, conquistas in ((dest_id, conquistas_destino), (rem_id, conquistas_remetente)):
        if conquistas:
            try:
                await context.bot.send_message(
                    chat_id=user_id,
                    text=_texto_recompensas_vitrine(conquistas),
                    parse_mode="HTML",
                )
            except Exception:
                pass
    await _avisar_troca_encerrada(context.bot, troca_id, rem_id, dest_id, origin_chat_id, "foi aceita")

async def cmd_doar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    verificar_usuario(user.id, user.username)
    identificador = " ".join(context.args).strip()
    if not identificador and msg.reply_to_message and msg.reply_to_message.from_user:
        alvo = msg.reply_to_message.from_user
        identificador = alvo.username or obter_apelido(alvo.id, alvo.username)[0]
    if not identificador:
        await msg.reply_text("Use <code>/doar @usuario</code> ou <code>/doar apelido</code> e escolha a carta e a quantidade nos botões.", parse_mode="HTML")
        return
    destinatario = _resolver_jogador(identificador)
    if not destinatario:
        await msg.reply_text("Não encontrei esse jogador. Ele precisa ter iniciado o bot antes.")
        return
    destino_id, username, apelido = destinatario
    if destino_id == user.id:
        await msg.reply_text("Você não pode doar cartas para si mesmo.")
        return
    itens, markup, _, total = _montar_botoes_inventario(user.id, "doarui")
    if total == 0:
        await msg.reply_text("Sua coleção está vazia; não há carta para doar.")
        return
    nome_destino = apelido or (f"@{username}" if username else str(destino_id))
    context.user_data["doarui"] = {
        "sender_id": user.id, "target_id": destino_id, "target_name": nome_destino,
        "origin_group_id": msg.chat_id if msg.chat.type in ("group", "supergroup") else None,
    }
    await msg.reply_text(
        renderizar_template(obter_texto_publico("doacao_prompt"), destinatario=esc(nome_destino)),
        reply_markup=markup,
        parse_mode="HTML",
    )

async def callback_doarui(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    fluxo = context.user_data.get("doarui")
    if not fluxo or fluxo.get("sender_id") != query.from_user.id:
        if (query.data or '').startswith('doarui|qty|'):
            from .transfer_safety import suspicious
            await suspicious(update,context,'confirmacao_doacao_expirada')
        await query.answer("Esse menu de doação expirou.", show_alert=True)
        return
    partes = query.data.split("|")
    acao = partes[1]
    if acao == "search":
        context.user_data["doarui_search_pending"] = True
        await query.answer()
        await query.edit_message_text("Digite o nome da carta que deseja doar:")
        return
    if acao == "searchpage":
        await _mostrar_resultados_inventario(query, context, query.from_user.id, "doarui", context.user_data.get("doarui_search_query", ""), int(partes[2]))
        return
    if acao == "cancel":
        context.user_data.pop("doarui", None)
        await query.answer("Cancelado.")
        await query.edit_message_text("Doação cancelada.")
        return
    if acao == "noop":
        await query.answer()
        return
    if acao == "page":
        dono_lista = query.from_user.id if not fluxo.get("carta_id") else query.from_user.id
        _, markup, _, _ = _montar_botoes_inventario(dono_lista, "doarui", int(partes[2]))
        await query.answer()
        await query.edit_message_reply_markup(reply_markup=markup)
        return
    if acao == "card":
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT c.nome, c.tier, SUM(i.quantidade), c.event_id FROM cartas c JOIN inventario i ON i.carta_id=c.id WHERE c.id=%s AND i.user_id=%s GROUP BY c.id, c.nome, c.tier HAVING SUM(i.quantidade)>0", (carta_id, query.from_user.id))
        carta = cur.fetchone()
        cur.close()
        conn.close()
        if not carta:
            await query.answer("Essa carta não está mais na sua coleção.", show_alert=True)
            return
        if carta[3] is not None:
            await query.answer("Cartas de evento não podem ser doadas.", show_alert=True)
            return
        fluxo["carta_id"] = carta_id
        fluxo["carta_nome"] = carta[0]
        fluxo["max_qtd"] = carta[2]
        fluxo["confirm_message_id"] = query.message.message_id
        valores = sorted({min(n, carta[2]) for n in (1, 2, 3, 5, 10) if carta[2] >= n})
        valores.append(carta[2])
        botoes = []
        linha = []
        for qtd in dict.fromkeys(valores):
            linha.append(InlineKeyboardButton(f"Doar {qtd}", callback_data=f"doarui|qty|{qtd}"))
            if len(linha) == 3:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        botoes.append([InlineKeyboardButton("Cancelar", callback_data="doarui|cancel")])
        await query.answer()
        await query.edit_message_text(
            renderizar_template(obter_texto_publico("doacao_quantidade"), carta=esc(carta[0]), quantidade=carta[2]),
            reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML",
        )
        return
    if acao == "qty":
        if fluxo.get('confirm_message_id')!=query.message.message_id:
            from .transfer_safety import suspicious
            await suspicious(update,context,'painel_doacao_antigo')
            await query.answer('Painel antigo. Escolha a carta novamente.',show_alert=True);return
        quantidade = int(partes[2])
        from .transfer_safety import atomic_donation,operation_key,suspicious
        key=operation_key('donation',query.from_user.id,query.message.chat.id,query.message.message_id)
        try:
            name=await asyncio.to_thread(atomic_donation,query.from_user.id,fluxo['target_id'],fluxo['carta_id'],quantidade,key)
        except ValueError as error:
            await suspicious(update,context,'estoque_doacao_indisponivel')
            await query.answer(str(error),show_alert=True);return
        if name is None:
            await suspicious(update,context,'repeticao_doacao')
            await query.answer('Doação já processada. Nenhuma carta foi enviada novamente.',show_alert=True);return
        carta=(name,)
        conquistas_vitrine=[]
        nome_destino = fluxo["target_name"]
        nome_remetente = obter_apelido(query.from_user.id, query.from_user.username)[0]
        avisou_destinatario = True
        try:
            await context.bot.send_message(
                chat_id=fluxo["target_id"],
                text=renderizar_template(
                    obter_texto_publico("doacao_recebida"),
                    quantidade=quantidade,
                    carta=esc(carta[0]),
                    remetente=esc(nome_remetente),
                ) + _texto_recompensas_vitrine(conquistas_vitrine),
                parse_mode="HTML",
            )
        except Exception:
            avisou_destinatario = False
        if fluxo.get("origin_group_id"):
            try:
                await context.bot.send_message(
                    chat_id=query.from_user.id,
                    text=renderizar_template(obter_texto_publico("doacao_privado_enviada"), quantidade=quantidade, carta=esc(carta[0]), destinatario=esc(nome_destino)),
                    parse_mode="HTML",
                )
            except Exception:
                pass
        if fluxo.get("origin_group_id"):
            try:
                await context.bot.send_message(
                    chat_id=fluxo["origin_group_id"],
                    text=renderizar_template(obter_texto_publico("doacao_grupo"), remetente=esc(nome_remetente), destinatario=esc(nome_destino), quantidade=quantidade, carta=esc(carta[0])),
                    parse_mode="HTML",
                )
            except Exception:
                pass
        context.user_data.pop("doarui", None)
        await query.answer("Doação concluída!")
        aviso = "" if avisou_destinatario else "\nNão consegui avisar em particular; peça para a pessoa abrir o bot com /start."
        texto_sucesso = renderizar_template(
            obter_texto_publico("doacao_enviada"),
            quantidade=quantidade,
            carta=esc(carta[0]),
            destinatario=esc(nome_destino),
        )
        await query.edit_message_text(f"{texto_sucesso}{aviso}", parse_mode="HTML")

# ==========================================
# ASSISTENTE INTERATIVO /addcarta (SUPORTE A 3 NÍVEIS)
# ==========================================
