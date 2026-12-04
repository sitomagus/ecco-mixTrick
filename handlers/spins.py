"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations
import re
import unicodedata

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["cmd_girar", "_montar_teclado_qtd_giros", "callback_girar_categoria", "callback_girar_subcategoria", "callback_girar_subsubcategoria", "callback_girar_mais_opcoes", "callback_girar_quantidade", "handler_custom_spin_texto", "executar_sorteio", "_processar_giros_core", "_montar_texto_ranking_artista", "cmd_ranking", "callback_ranking_cid"]

async def cmd_girar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat:
        return

    giros = verificar_usuario(user.id, user.username)
    apelido_user, tem_apelido = obter_apelido(user.id, user.username)
    if not tem_apelido:
        await msg.reply_text(
            "⚠️ Para mixar, primeiro defina seu apelido único com <code>/apelido SeuNome</code>.",
            parse_mode="HTML",
        )
        return

    if giros <= 0:
        sem_giros_txt = renderizar_template(obter_texto_publico("sem_giros"), apelido=esc(apelido_user))
        await msg.reply_text(sem_giros_txt, parse_mode="HTML")
        return

    args = list(context.args or [])
    multiplo = bool(args and args[0].casefold() in ("multiplo", "múltiplo"))
    if multiplo:
        args.pop(0)
    qtd_preset = 0
    categoria_busca = " ".join(args).strip()
    if categoria_busca.casefold() in ("tudo", "todos", "all", "max"):
        await msg.reply_text(
            "🌐 O mix geral foi removido para manter a escolha dentro de uma categoria.\n"
            "Use <code>/mixar multiplo</code> para escolher vários mixes em uma categoria.",
            parse_mode="HTML",
        )
        return
    if categoria_busca.isdigit():
        await msg.reply_text(
            "Escolha primeiro a categoria. Depois use os botões <b>1</b>, <b>5</b>, <b>10</b> ou digite outra quantidade.",
            parse_mode="HTML",
        )
        return
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias ORDER BY id ASC")
    categorias = cur.fetchall()
    cur.close()
    conn.close()

    if categoria_busca:
        def normalizar(valor):
            valor = unicodedata.normalize("NFKD", valor.casefold())
            valor = "".join(ch for ch in valor if not unicodedata.combining(ch))
            return re.sub(r"[^a-z0-9]+", "", valor)
        chave = normalizar(categoria_busca)
        correspondencias = [(cid, nome) for cid, nome in categorias if normalizar(nome) == chave]
        if len(correspondencias) != 1:
            sugestoes = "\n".join(f"• {esc(nome)}" for _, nome in categorias[:10])
            await msg.reply_text(
                "Não encontrei essa categoria. Confira o nome e tente de novo.\n\n" + sugestoes,
                parse_mode="HTML",
            )
            return
        cat_id, cat_nome = correspondencias[0]
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY RANDOM() LIMIT 5", (cat_id,))
        subs = cur.fetchall()
        cur.close()
        conn.close()
        if subs:
            botoes = [[InlineKeyboardButton(nome, callback_data=f"rsub|{cat_id}|{sid}|{qtd_preset}|{user.id}")] for sid, nome in subs]
            await msg.reply_text(
                f"💿 <b>{esc(cat_nome)}</b> — escolha uma das opções aleatórias:",
                reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML",
            )
        else:
            await msg.reply_text(
                f"💿 <b>{esc(cat_nome)}</b>\nQuantos mixes deseja fazer?",
                reply_markup=_montar_teclado_qtd_giros(str(cat_id), "all", "all", giros, user.id),
                parse_mode="HTML",
            )
        return

    botoes = []
    linha = []
    for cat_id, cat_nome in categorias:
        linha.append(InlineKeyboardButton(cat_nome, callback_data=f"rcat|{cat_id}|{qtd_preset}|{user.id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    texto_menu = renderizar_template(
        obter_texto_publico("menu_girar"),
        apelido=esc(apelido_user),
        giros=giros,
    )
    if multiplo:
        texto_menu += "\n🎲 <i>Modo de mixes múltiplos: escolha uma categoria e depois a quantidade.</i>"
    if qtd_preset > 0:
        texto_menu += f"\n🎯 <i>Quantidade selecionada: <b>{qtd_preset}x</b></i>"

    markup = InlineKeyboardMarkup(botoes)

    try:
        await msg.reply_text(texto_menu, reply_markup=markup, parse_mode="HTML")
    except Exception:
        kwargs = {"chat_id": chat.id, "text": texto_menu, "reply_markup": markup, "parse_mode": "HTML"}
        thread_id = getattr(msg, "message_thread_id", None)
        if thread_id:
            kwargs["message_thread_id"] = thread_id
        try:
            await context.bot.send_message(**kwargs)
        except Exception:
            await context.bot.send_message(
                chat_id=chat.id,
                text="⚠️ Não consegui exibir os botões neste grupo. Verifique se o bot tem permissão para enviar mensagens e usar teclados inline."
            )

def _montar_teclado_qtd_giros(cat_alvo: str, sub_alvo: str, subsub_alvo: str, giros: int, dono_id: int) -> InlineKeyboardMarkup:
    botoes = []
    linha = []
    for quantidade in (1, 5, 10):
        if quantidade <= giros:
            plural = "mix" if quantidade == 1 else "mixes"
            linha.append(InlineKeyboardButton(f"🎲 {quantidade} {plural}", callback_data=f"rqtd|{cat_alvo}|{sub_alvo}|{subsub_alvo}|{quantidade}|{dono_id}"))
    if linha:
        botoes.append(linha)
    botoes.append([InlineKeyboardButton("✏️ Digitar quantidade", callback_data=f"rqtd|{cat_alvo}|{sub_alvo}|{subsub_alvo}|custom|{dono_id}")])
    return InlineKeyboardMarkup(botoes)

async def callback_girar_categoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, cat_alvo, qtd_str, dono_id_str = query.data.split("|")
    dono_id = int(dono_id_str)
    qtd_preset = int(qtd_str)

    if query.from_user.id != dono_id:
        await query.answer("Esse menu de giro não é seu!", show_alert=True)
        return

    giros = verificar_usuario(query.from_user.id, query.from_user.username)
    if giros <= 0:
        await query.answer("Seus mixes acabaram!", show_alert=True)
        return

    if cat_alvo == "all":
        await query.answer("O mix geral não está disponível. Escolha uma categoria.", show_alert=True)
        return

    cat_id = int(cat_alvo)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM subcategorias WHERE categoria_id = %s", (cat_id,))
    total_subs = cur.fetchone()[0]
    cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY RANDOM() LIMIT 5", (cat_id,))
    subs = cur.fetchall()
    cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
    cat_row = cur.fetchone()
    cur.close()
    conn.close()

    if not cat_row:
        await query.answer("Categoria não encontrada.", show_alert=True)
        return

    if not subs:
        if qtd_preset > 0:
            await executar_sorteio(query, context, cat_id=cat_id, sub_id=None, subsub_id=None, qtd_giros=min(qtd_preset, giros))
            return
        await query.answer()
        await query.edit_message_text(
            f"💿 <b>{esc(cat_row[0])}</b>\n🍃 Você tem <b>{giros}</b> mixes. Quantos deseja fazer?",
            reply_markup=_montar_teclado_qtd_giros(str(cat_id), "all", "all", giros, dono_id),
            parse_mode="HTML"
        )
        return

    botoes = []
    linha = []
    for sub_id, sub_nome in subs:
        linha.append(InlineKeyboardButton(sub_nome, callback_data=f"rsub|{cat_id}|{sub_id}|{qtd_preset}|{dono_id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    if False and total_subs > 5:
        botoes.append([InlineKeyboardButton("🔀 Ver outras 5 opções", callback_data=f"rmore|sub|{cat_id}|{qtd_preset}|{dono_id}")])

    await query.answer()
    await query.edit_message_text(
        f"💿 <b>{esc(cat_row[0])}</b> — Escolha a subcategoria:",
        reply_markup=InlineKeyboardMarkup(botoes),
        parse_mode="HTML"
    )

async def callback_girar_subcategoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, cat_id_str, sub_alvo, qtd_str, dono_id_str = query.data.split("|")
    dono_id = int(dono_id_str)
    qtd_preset = int(qtd_str)

    if query.from_user.id != dono_id:
        await query.answer("Esse menu de giro não é seu!", show_alert=True)
        return

    giros = verificar_usuario(query.from_user.id, query.from_user.username)
    if giros <= 0:
        await query.answer("Seus mixes acabaram!", show_alert=True)
        return

    cat_id = int(cat_id_str)

    if sub_alvo == "all":
        if qtd_preset > 0:
            await executar_sorteio(query, context, cat_id=cat_id, sub_id=None, subsub_id=None, qtd_giros=min(qtd_preset, giros))
            return
        await query.answer()
        await query.edit_message_text(
            f"🍃 Você tem <b>{giros}</b> mixes disponíveis. Quantos deseja fazer agora?",
            reply_markup=_montar_teclado_qtd_giros(cat_id_str, "all", "all", giros, dono_id),
            parse_mode="HTML"
        )
        return

    sub_id = int(sub_alvo)
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
    r_cat = cur.fetchone()
    cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
    r_sub = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM subsubcategorias WHERE subcategoria_id = %s", (sub_id,))
    total_grupos = cur.fetchone()[0]
    cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY RANDOM() LIMIT 5", (sub_id,))
    subsubs = cur.fetchall()
    cur.close()
    conn.close()

    if subsubs:
        cat_nome = r_cat[0] if r_cat else ""
        sub_nome = r_sub[0] if r_sub else ""
        botoes = []
        linha = []
        for subsub_id, subsub_nome in subsubs:
            linha.append(InlineKeyboardButton(subsub_nome, callback_data=f"rsubsub|{cat_id}|{sub_id}|{subsub_id}|{qtd_preset}|{dono_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)

        if False and total_grupos > 5:
            botoes.append([InlineKeyboardButton("🔀 Ver outros 5 grupos", callback_data=f"rmore|group|{cat_id}|{sub_id}|{qtd_preset}|{dono_id}")])

        await query.answer()
        await query.edit_message_text(
            f"💿 <b>{esc(cat_nome)} • {esc(sub_nome)}</b> — Escolha o grupo / seção:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return

    if qtd_preset > 0:
        await executar_sorteio(query, context, cat_id=cat_id, sub_id=sub_id, subsub_id=None, qtd_giros=min(qtd_preset, giros))
        return


    await query.answer()
    await query.edit_message_text(
        f"🍃 Você tem <b>{giros}</b> mixes disponíveis. Quantos deseja fazer agora?",
        reply_markup=_montar_teclado_qtd_giros(cat_id_str, sub_alvo, "all", giros, dono_id),
        parse_mode="HTML"
    )

async def callback_girar_subcategoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query=update.callback_query; _,cat_s,sub_s,qtd_s,owner_s=query.data.split("|")
    owner=int(owner_s); preset=int(qtd_s)
    if query.from_user.id!=owner:
        await query.answer("Esse menu de giro não é seu!",show_alert=True); return
    giros=verificar_usuario(owner,query.from_user.username)
    if giros<=0:
        await query.answer("Seus mixes acabaram!",show_alert=True); return
    if cat_s == "all" or sub_s == "all":
        await query.answer("Esse atalho antigo não está mais disponível. Escolha uma opção da lista.", show_alert=True); return
    cat_id=int(cat_s)
    sub_id=int(sub_s)
    if preset>0:
        await executar_sorteio(query,context,cat_id=cat_id,sub_id=sub_id,subsub_id=None,qtd_giros=min(preset,giros)); return
    await query.answer()
    await query.edit_message_text(
        f"Você tem <b>{giros}</b> mixes disponíveis. Quantos deseja fazer em {('toda a categoria' if sub_id is None else 'toda a subcategoria')}?",
        reply_markup=_montar_teclado_qtd_giros(cat_s,sub_s,"all",giros,owner),parse_mode="HTML")

async def callback_girar_subsubcategoria(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, cat_id_str, sub_id_str, subsub_alvo, qtd_str, dono_id_str = query.data.split("|")
    dono_id = int(dono_id_str)
    qtd_preset = int(qtd_str)

    if query.from_user.id != dono_id:
        await query.answer("Esse menu de giro não é seu!", show_alert=True)
        return

    giros = verificar_usuario(query.from_user.id, query.from_user.username)
    if giros <= 0:
        await query.answer("Seus mixes acabaram!", show_alert=True)
        return

    cat_id = int(cat_id_str)
    sub_id = int(sub_id_str)
    subsub_id = None if subsub_alvo == "all" else int(subsub_alvo)

    if qtd_preset > 0:
        await executar_sorteio(query, context, cat_id=cat_id, sub_id=sub_id, subsub_id=subsub_id, qtd_giros=min(qtd_preset, giros))
        return


    await query.answer()
    await query.edit_message_text(
        f"🍃 Você tem <b>{giros}</b> mixes disponíveis. Quantos deseja fazer agora?",
        reply_markup=_montar_teclado_qtd_giros(cat_id_str, sub_id_str, subsub_alvo, giros, dono_id),
        parse_mode="HTML"
    )

async def callback_girar_mais_opcoes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    partes = query.data.split("|")
    tipo = partes[1]
    if tipo == "sub":
        _, _, cat_str, qtd_str, dono_str = partes
        cat_id, qtd, dono_id = int(cat_str), int(qtd_str), int(dono_str)
        if query.from_user.id != dono_id:
            await query.answer("Esse menu de giro não é seu!", show_alert=True)
            return
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
        cat = cur.fetchone()
        cur.execute("SELECT COUNT(*) FROM subcategorias WHERE categoria_id = %s", (cat_id,))
        total = cur.fetchone()[0]
        cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY RANDOM() LIMIT 5", (cat_id,))
        itens = cur.fetchall()
        cur.close()
        conn.close()
        botoes = []
        linha = []
        for sid, nome in itens:
            linha.append(InlineKeyboardButton(nome, callback_data=f"rsub|{cat_id}|{sid}|{qtd}|{dono_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        if False and total > 5:
            botoes.append([InlineKeyboardButton("🔀 Ver outras 5 opções", callback_data=f"rmore|sub|{cat_id}|{qtd}|{dono_id}")])
        await query.answer()
        await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(botoes))
        return

    _, _, cat_str, sub_str, qtd_str, dono_str = partes
    cat_id, sub_id, qtd, dono_id = int(cat_str), int(sub_str), int(qtd_str), int(dono_str)
    if query.from_user.id != dono_id:
        await query.answer("Esse menu de giro não é seu!", show_alert=True)
        return
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
    sub = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM subsubcategorias WHERE subcategoria_id = %s", (sub_id,))
    total = cur.fetchone()[0]
    cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY RANDOM() LIMIT 5", (sub_id,))
    itens = cur.fetchall()
    cur.close()
    conn.close()
    botoes = []
    linha = []
    for ssid, nome in itens:
        linha.append(InlineKeyboardButton(nome, callback_data=f"rsubsub|{cat_id}|{sub_id}|{ssid}|{qtd}|{dono_id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if False and total > 5:
        botoes.append([InlineKeyboardButton("🔀 Ver outros 5 grupos", callback_data=f"rmore|group|{cat_id}|{sub_id}|{qtd}|{dono_id}")])
    await query.answer()
    await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(botoes))

async def callback_girar_quantidade(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    _, cat_alvo, sub_alvo, subsub_alvo, qtd_modo, dono_id_str = query.data.split("|")
    dono_id = int(dono_id_str)

    if query.from_user.id != dono_id:
        await query.answer("Esse menu de giro não é seu!", show_alert=True)
        return

    giros = verificar_usuario(query.from_user.id, query.from_user.username)
    if giros <= 0:
        await query.answer("Seus mixes acabaram!", show_alert=True)
        return

    if cat_alvo == "all" or qtd_modo == "all":
        await query.answer("Esse atalho antigo não está mais disponível. Escolha a categoria e a quantidade.", show_alert=True)
        return

    cat_id = None if cat_alvo == "all" else int(cat_alvo)
    sub_id = None if sub_alvo == "all" else int(sub_alvo)
    subsub_id = None if subsub_alvo == "all" else int(subsub_alvo)

    if qtd_modo == "custom":
        await query.answer()
        chat_id = query.message.chat_id
        pending = context.bot_data.setdefault("custom_spin", {})
        pending[(chat_id, dono_id)] = {
            "cat_id": cat_id,
            "sub_id": sub_id,
            "subsub_id": subsub_id,
            "menu_msg": query.message,
        }
        await query.edit_message_text(
            f"✏️ Digite no chat <b>quantos mixes</b> deseja fazer (de <b>1</b> a <b>{giros}</b>):",
            parse_mode="HTML"
        )
        return

    qtd_giros = min(int(qtd_modo), giros)
    await executar_sorteio(query, context, cat_id=cat_id, sub_id=sub_id, subsub_id=subsub_id, qtd_giros=qtd_giros)

async def handler_custom_spin_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Recebe o número digitado quando o jogador escolhe quantidade personalizada em /mixar."""
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if not msg or not user or not chat or not msg.text:
        return

    pending = context.bot_data.get("custom_spin", {})
    chave = (chat.id, user.id)
    if chave not in pending:
        return

    txt = msg.text.strip().lower()
    giros = verificar_usuario(user.id, user.username)

    if txt in ("cancelar", "sair"):
        pending.pop(chave, None)
        await msg.reply_text("❌ Seleção de mixes cancelada.")
        return

    if txt.isdigit():
        qtd = int(txt)
    else:
        await msg.reply_text(f"⚠️ Digite apenas um número de <b>1</b> a <b>{giros}</b> mixes (ou <code>cancelar</code>).", parse_mode="HTML")
        return

    if qtd < 1 or qtd > giros:
        await msg.reply_text(
            f"⚠️ Quantidade inválida! Seu limite atual é de <b>{giros}</b> mixes. Digite um número entre <b>1</b> e <b>{giros}</b>:",
            parse_mode="HTML"
        )
        return

    dados = pending.pop(chave)
    await _processar_giros_core(
        user=user,
        chat_id=chat.id,
        thread_id=getattr(msg, "message_thread_id", None),
        reply_anchor=msg,
        menu_message=dados.get("menu_msg"),
        bot=context.bot,
        cat_id=dados["cat_id"],
        sub_id=dados["sub_id"],
        subsub_id=dados.get("subsub_id"),
        qtd_giros=qtd,
        query=None,
    )

async def executar_sorteio(query, context: ContextTypes.DEFAULT_TYPE, cat_id=None, sub_id=None, subsub_id=None, qtd_giros: int = 1, event_id=None):
    await _processar_giros_core(
        user=query.from_user,
        chat_id=query.message.chat_id,
        thread_id=getattr(query.message, "message_thread_id", None),
        reply_anchor=query.message,
        menu_message=query.message,
        bot=context.bot,
        cat_id=cat_id,
        sub_id=sub_id,
        subsub_id=subsub_id,
        qtd_giros=qtd_giros,
        event_id=event_id,
        query=query,
    )

async def _processar_giros_core(
    user,
    chat_id: int,
    thread_id,
    reply_anchor,
    menu_message,
    bot,
    cat_id=None,
    sub_id=None,
    subsub_id=None,
    qtd_giros: int = 1,
    event_id=None,
    query=None,
):
    if user.id in GIROS_EM_ANDAMENTO:
        if query:
            await query.answer("Aguarde o giro atual terminar!", show_alert=True)
        return

    GIROS_EM_ANDAMENTO.add(user.id)
    conn=None
    try:
        giros = verificar_usuario(user.id, user.username)
        apelido_user, tem_apelido = obter_apelido(user.id, user.username)
        if not tem_apelido:
            aviso = "⚠️ Para girar, primeiro defina seu apelido único com <code>/apelido SeuNome</code>."
            if query:
                await query.answer("Defina seu apelido antes de girar.", show_alert=True)
            elif reply_anchor:
                await reply_anchor.reply_text(aviso, parse_mode="HTML")
            return

        if giros <= 0:
            sem_giros_txt = renderizar_template(obter_texto_publico("sem_giros"), apelido=esc(apelido_user))
            if query:
                await query.answer("Seus mixes acabaram!", show_alert=True)
            if menu_message:
                try:
                    await menu_message.edit_text(sem_giros_txt, parse_mode="HTML")
                except Exception:
                    pass
            return

        qtd_efetiva = max(1, min(qtd_giros, giros))

        conn = get_db()
        cur = conn.cursor()

        cur.execute('SELECT giros_restantes FROM usuarios WHERE user_id=%s FOR UPDATE',(user.id,))
        giros=int(cur.fetchone()[0] or 0)
        if giros<=0:
            conn.rollback();cur.close();conn.close()
            return
        qtd_efetiva=min(qtd_efetiva,giros)
        sql_base = """
            SELECT c.id, c.nome, cat.id, cat.nome, sub.id, sub.nome, subsub.id, subsub.nome,
                   c.tier, c.peso_drop, c.file_id, c.media_type
            FROM cartas c
            JOIN categorias cat ON c.categoria_id = cat.id
            LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
            LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
            WHERE (EXISTS (
                SELECT 1 FROM liberacoes_giro lg
                WHERE lg.categoria_id = c.categoria_id
                  AND lg.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
                  AND lg.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id
                  AND lg.event_id IS NOT DISTINCT FROM c.event_id
                  AND LOWER(TRIM(lg.nome)) = LOWER(TRIM(c.nome))
                  AND lg.disponivel
            )
            OR (
                NOT EXISTS (
                    SELECT 1 FROM liberacoes_giro lg
                    WHERE lg.categoria_id = c.categoria_id
                      AND lg.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
                      AND lg.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id
                      AND lg.event_id IS NOT DISTINCT FROM c.event_id
                      AND LOWER(TRIM(lg.nome)) = LOWER(TRIM(c.nome))
                )
                AND (
                    c.event_id IS NOT NULL
                    OR NOT ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)
                    OR (SELECT COUNT(DISTINCT cc.tier) FROM cartas cc
                        WHERE cc.event_id IS NULL
                          AND cc.categoria_id = c.categoria_id
                          AND cc.subcategoria_id IS NOT DISTINCT FROM c.subcategoria_id
                          AND cc.subsubcategoria_id IS NOT DISTINCT FROM c.subsubcategoria_id
                          AND LOWER(TRIM(cc.nome)) = LOWER(TRIM(c.nome))) >= 6
                )
            ))
        """
        if event_id is None:
            sql_base += " AND c.event_id IS NULL"
        if cat_id is None:
            cur.execute(sql_base)
        elif sub_id is None:
            cur.execute(sql_base + " AND c.categoria_id = %s", (cat_id,))
        elif subsub_id is None:
            cur.execute(sql_base + " AND c.categoria_id = %s AND c.subcategoria_id = %s", (cat_id, sub_id))
        else:
            cur.execute(
                sql_base + " AND c.categoria_id = %s AND c.subcategoria_id = %s AND c.subsubcategoria_id = %s",
                (cat_id, sub_id, subsub_id)
            )

        if event_id is not None:
            if cat_id is None:
                cur.execute(sql_base + " AND c.event_id = %s", (event_id,))
            elif sub_id is None:
                cur.execute(sql_base + " AND c.event_id = %s AND c.categoria_id = %s", (event_id, cat_id))
            elif subsub_id is None:
                cur.execute(sql_base + " AND c.event_id = %s AND c.categoria_id = %s AND c.subcategoria_id = %s", (event_id, cat_id, sub_id))
            else:
                cur.execute(sql_base + " AND c.event_id = %s AND c.categoria_id = %s AND c.subcategoria_id = %s AND c.subsubcategoria_id = %s", (event_id, cat_id, sub_id, subsub_id))

        cartas = cur.fetchall()
        if not cartas:
            if query:
                await query.answer("Nenhuma carta está disponível para giro aqui. Confira os tiers e a privacidade no Studio.", show_alert=True)
            else:
                await reply_anchor.reply_text("Nenhuma carta está disponível para giro nessa categoria. Confira os tiers e a privacidade no Studio.")
            cur.close()
            conn.close()
            return

        if query:
            await query.answer()

        from handlers.beta_rules import draw
        try:
            sorteadas = (random.choices(cartas,weights=[max(0,float(c[9])) for c in cartas],k=qtd_efetiva)
                         if event_id is not None else draw(cartas,qtd_efetiva))
        except ValueError as error:
            conn.rollback();cur.close();conn.close()
            await reply_anchor.reply_text(str(error))
            return

        cur.execute("UPDATE usuarios SET giros_restantes = giros_restantes - %s WHERE user_id = %s", (qtd_efetiva, user.id))

        # Agrupa as cartas sorteadas para atualizar o inventário em poucas queries
        mapa_cartas = {c[0]: c for c in cartas}
        contagem_sorteio = Counter(c[0] for c in sorteadas)
        tags_por_carta = _tags_por_carta(list(contagem_sorteio.keys()))
        cur.execute('''SELECT c.id,ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id),e.nome
            FROM cartas c LEFT JOIN eventos e ON e.id=c.event_id WHERE c.id=ANY(%s)''',(list(contagem_sorteio),))
        modos_cartas = {cid:(usa,evento) for cid,usa,evento in cur.fetchall()}
        def info_tier(cid,tier):
            usa,evento=modos_cartas[cid]
            info=dict(TIERS_CONFIG[tier])
            if evento or not usa:
                info['curto']=evento or 'Unitário'
                info['nome']=evento or 'Unitário'
            return info

        cur.execute(
            "SELECT id, carta_id, quantidade FROM inventario WHERE user_id = %s AND carta_id = ANY(%s)",
            (user.id, list(contagem_sorteio.keys()))
        )
        inv_atual = {cid: (inv_id, qtd) for inv_id, cid, qtd in cur.fetchall()}

        status_por_carta = {}
        for cid, ganhas in contagem_sorteio.items():
            if cid in inv_atual:
                inv_id, qtd_antiga = inv_atual[cid]
                nova_qtd = qtd_antiga + ganhas
                cur.execute("UPDATE inventario SET quantidade = %s WHERE id = %s", (nova_qtd, inv_id))
                status_por_carta[cid] = {"qtd_total": nova_qtd, "eh_nova": False}
            else:
                cur.execute(
                    "INSERT INTO inventario (user_id, carta_id, quantidade) VALUES (%s, %s, %s)",
                    (user.id, cid, ganhas)
                )
                status_por_carta[cid] = {"qtd_total": ganhas, "eh_nova": True}

        from handlers.beta_store import obtained,event
        obtained(cur,user.id,contagem_sorteio,{cid:dict(tier=mapa_cartas[cid][8] if modos_cartas[cid][0] else 1,category=mapa_cartas[cid][3],event=modos_cartas[cid][1]) for cid in contagem_sorteio})
        event(cur,user.id,'mix_spent',quantity=qtd_efetiva)
        conquistas_vitrine, mixes_bonus_vitrine = registrar_conquistas_vitrine(
            cur, user.id, list(contagem_sorteio.keys()), obtido_em_mix=True
        )

        giros_restantes = giros - qtd_efetiva + mixes_bonus_vitrine
        rodape_txt = renderizar_template(
            obter_texto_publico("giro_rodape"),
            apelido=esc(apelido_user),
            qtd_giros=qtd_efetiva,
            giros_restantes=giros_restantes,
        )

        if qtd_efetiva == 1:
            c_tuple = sorteadas[0]
            (
                carta_id, nome_carta, cid_cat, nome_cat, cid_sub, nome_sub,
                cid_subsub, nome_subsub, tier, _, file_id, media_type
            ) = c_tuple
            st = status_por_carta[carta_id]

            cur.execute("""
                SELECT COUNT(DISTINCT c.tier)
                FROM inventario i
                JOIN cartas c ON i.carta_id = c.id
                WHERE i.user_id = %s AND LOWER(c.nome) = LOWER(%s)
            """, (user.id, nome_carta))
            tiers_obtidos = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM cartas WHERE LOWER(nome) = LOWER(%s)", (nome_carta,))
            tiers_cadastrados = cur.fetchone()[0]

            conn.commit()
            cur.close()
            conn.close()

            tier_info = info_tier(carta_id,tier)
            tier_emoji = obter_emoji_tier(tier)
            cat_codigo, local_str = formatar_local_carta(
                cid_cat, nome_cat, cid_sub, nome_sub, cid_subsub, nome_subsub
            )

            template_resultado=obter_texto_publico('giro_resultado')
            if not modos_cartas[carta_id][0]:
                template_resultado=template_resultado.replace('({tiers_obtidos}/{tiers_cadastrados})','')
            legenda = renderizar_template(
                template_resultado,
                apelido=esc(apelido_user),
                carta_id=carta_id,
                nome=esc(nome_carta),
                tier_emoji=tier_emoji,
                tier_curto=tier_info["curto"],
                tier_nome=tier_info["nome"],
                cat_codigo=cat_codigo,
                local=local_str,
                qtd=st["qtd_total"],
                tiers_obtidos=tiers_obtidos,
                tiers_cadastrados=tiers_cadastrados,
                giros_restantes=giros_restantes,
            )
            if tier == 6:
                legenda += "\n\n💠 <b>SS+ ultra raro!</b> Você pode vender esta carta na loja por <b>1.000 EccoCoins</b>."
            legenda += _texto_recompensas_vitrine(conquistas_vitrine)

            tags_text=_texto_tags([carta_id],tags_por_carta)
            if tags_text: legenda += "\n"+tags_text
            await enviar_midia_carta(reply_anchor, file_id, media_type, legenda, bot=bot)
            await enviar_texto_seguro(chat_id, rodape_txt, bot, thread_id=thread_id)
        else:
            conn.commit()
            cur.close()
            conn.close()

            destaque_tuple = max(sorteadas, key=lambda x: x[8])
            d_id, d_nome, _, _, _, _, _, _, d_tier, _, d_file, d_media = destaque_tuple
            destaque_emoji = obter_emoji_tier(d_tier)
            destaque_info = info_tier(d_id,d_tier)

            cabecalho = renderizar_template(
                obter_texto_publico("giro_multi"),
                apelido=esc(apelido_user),
                qtd_giros=qtd_efetiva,
                giros_restantes=giros_restantes,
            )

            linhas = [
                cabecalho,
                f"\n🌟 <b>Destaque:</b> {destaque_emoji} <b>#{d_id} {esc(d_nome)}</b> <i>[{destaque_info['curto']}]</i>\n",
            ]

            for cid, vezes in contagem_sorteio.items():
                _, c_nome, _, _, _, _, _, _, c_tier, _, _, _ = mapa_cartas[cid]
                st = status_por_carta[cid]
                em = obter_emoji_tier(c_tier)
                t_c = info_tier(cid,c_tier)["curto"]
                tag_nova = " 🆕" if st["eh_nova"] else f" (total: {st['qtd_total']}x)"
                vezes_txt = f" <b>+{vezes}x</b>" if vezes > 1 else ""
                linhas.append(renderizar_template(
                    obter_texto_publico("giro_multi_item"),
                    tier_emoji=em,
                    carta_id=cid,
                    nome=esc(c_nome),
                    tier_curto=t_c,
                    vezes_txt=vezes_txt,
                    tag_nova=tag_nova,
                ))
                tags_text=_texto_tags([cid],tags_por_carta)
                if tags_text: linhas.append(tags_text)
                if c_tier == 6:
                    linhas.append("💠 <b>SS+ ultra raro!</b> Cada carta SS+ pode ser vendida por <b>1.000 EccoCoins</b> na loja.")

            recompensa_vitrine = _texto_recompensas_vitrine(conquistas_vitrine)
            if recompensa_vitrine:
                linhas.append(recompensa_vitrine)

            legenda = "\n".join(linhas)
            if len(legenda) <= 1000:
                await enviar_midia_carta(reply_anchor, d_file, d_media, legenda, bot=bot)
            else:
                legenda_curta = (
                    f"{cabecalho}\n\n🌟 <b>Destaque:</b> {destaque_emoji} "
                    f"<b>#{d_id} {esc(d_nome)}</b> <i>[{destaque_info['curto']}]</i>\n"
                    "📄 A lista completa dos mixes está no arquivo anexado."
                    f"{recompensa_vitrine}"
                )
                await enviar_midia_carta(reply_anchor, d_file, d_media, legenda_curta, bot=bot)

                emoji_tier_txt = {1: "🩵", 2: "🩷", 3: "💚", 4: "🧡", 5: "❤️", 6: "🟪"}
                linhas_txt = [
                    f"Ecco-Mix Trick — resultado de {qtd_efetiva} mixes",
                    f"Destaque: #{d_id} {d_nome} — {destaque_info['curto']}",
                    "",
                    "Cartas obtidas (na ordem dos mixes):",
                ]
                if conquistas_vitrine:
                    linhas_txt.extend([
                        "",
                        "Conquistas da Vitrine:",
                        *[
                            f"+{item['recompensa']} mixes bônus — #{item['carta_id']} {item['nome']} ({TIERS_CONFIG[item['tier']]['curto']})"
                            for item in conquistas_vitrine
                        ],
                    ])
                for indice, carta in enumerate(sorteadas, start=1):
                    cid, nome, *_resto, tier = carta[:9]
                    tier_nome = info_tier(cid,tier)["curto"]
                    linhas_txt.append(f"{emoji_tier_txt.get(tier, '▫️')} {indice}. #{cid} {nome} — {tier_nome}")
                arquivo = io.BytesIO(("\ufeff" + "\n".join(linhas_txt)).encode("utf-8"))
                arquivo.name = "ecco-mix-resultado.txt"
                kwargs = {"chat_id": chat_id, "document": arquivo, "caption": "📄 Lista completa do resultado"}
                if thread_id:
                    kwargs["message_thread_id"] = thread_id
                await bot.send_document(**kwargs)
            await enviar_texto_seguro(chat_id, rodape_txt, bot, thread_id=thread_id)

        if menu_message:
            try:
                await menu_message.delete()
            except Exception:
                pass
    finally:
        if conn is not None and not getattr(conn,'_returned',False):
            try:conn.rollback()
            finally:conn.close()
        GIROS_EM_ANDAMENTO.discard(user.id)

# ==========================================
# RANKING DE USUÁRIOS POR ARTISTA / PERSONAGEM
# ==========================================
def _montar_texto_ranking_artista(nome_oficial: str, caller_id: int) -> str:
    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT cat.nome, sub.nome, subsub.nome, COUNT(*)
        FROM cartas c
        JOIN categorias cat ON c.categoria_id = cat.id
        LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
        LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
        WHERE LOWER(c.nome) = LOWER(%s)
        GROUP BY cat.nome, sub.nome, subsub.nome
        LIMIT 1
    """, (nome_oficial,))
    meta = cur.fetchone()
    cat_nome, sub_nome, subsub_nome, total_tiers_artista = meta if meta else ("", None, None, 5)

    cur.execute("""
        SELECT
            u.user_id,
            u.username,
            u.apelido,
            COUNT(DISTINCT c.tier) AS tiers_unicos,
            MAX(c.tier) AS maior_tier,
            SUM(i.quantidade) AS total_cartas
        FROM inventario i
        JOIN cartas c ON i.carta_id = c.id
        JOIN usuarios u ON i.user_id = u.user_id
        WHERE LOWER(c.nome) = LOWER(%s) AND i.quantidade > 0
        GROUP BY u.user_id, u.username, u.apelido
        ORDER BY tiers_unicos DESC, maior_tier DESC, total_cartas DESC, u.user_id ASC
    """, (nome_oficial,))
    ranking = cur.fetchall()
    cur.close()
    conn.close()

    _, local_str = formatar_local_carta(0, cat_nome, None, sub_nome, None, subsub_nome)
    linhas = [
        f"🏆 <b>Ranking — {esc(nome_oficial)}</b> <i>({local_str})</i>\n"
    ]

    if not ranking:
        linhas.append("<i>Nenhum jogador desbloqueou cartas desse artista/personagem ainda.</i>")
        return "\n".join(linhas)

    medalhas = {1: "🥇", 2: "🥈", 3: "🥉"}
    pos_caller = None

    for idx, (uid, uname, apelido_db, tiers_unicos, maior_tier, total_cartas) in enumerate(ranking, start=1):
        if uid == caller_id:
            pos_caller = (idx, tiers_unicos, total_cartas)
        if idx > 10:
            continue

        if apelido_db and apelido_db.strip():
            nome_exib = apelido_db.strip()
        elif uname:
            nome_exib = f"@{uname}"
        else:
            nome_exib = f"Mixer #{str(uid)[-4:]}"

        prefixo = medalhas.get(idx, f"<b>{idx}.</b>")
        coroa = " 💠" if (tiers_unicos == total_tiers_artista and total_tiers_artista >= 5) else ""
        linhas.append(
            f"{prefixo} <b>{esc(nome_exib)}</b> — <b>{tiers_unicos}/{total_tiers_artista}</b> tiers "
            f"<i>({total_cartas} {'carta' if total_cartas == 1 else 'cartas'})</i>{coroa}"
        )

    if pos_caller and pos_caller[0] > 10:
        linhas.append(
            f"\n📍 <b>Sua posição:</b> #{pos_caller[0]} — {pos_caller[1]}/{total_tiers_artista} tiers ({pos_caller[2]} cartas)"
        )

    return "\n".join(linhas)

async def cmd_ranking(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    verificar_usuario(user.id, user.username)
    busca = " ".join(context.args).strip()

    if not busca:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT MIN(id), MIN(nome) FROM cartas GROUP BY LOWER(nome) ORDER BY RANDOM() LIMIT 6")
        sugestoes = cur.fetchall()
        cur.close()
        conn.close()

        botoes = []
        linha = []
        for cid, anome in sugestoes:
            linha.append(InlineKeyboardButton(f"🏆 {anome}", callback_data=f"rank_cid|{cid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)

        await msg.reply_text(
            "🏆 <b>Ranking por Artista / Personagem</b>\n\n"
            "Uso: <code>/ranking nome</code> (ex: <code>/ranking kuru</code>)\n"
            "Ou toque em uma sugestão abaixo:",
            reply_markup=InlineKeyboardMarkup(botoes) if botoes else None,
            parse_mode="HTML"
        )
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM cartas WHERE LOWER(nome) = LOWER(%s) LIMIT 1", (busca,))
    row = cur.fetchone()
    if not row:
        cur.execute("SELECT nome FROM cartas WHERE LOWER(nome) LIKE LOWER(%s) ORDER BY nome ASC LIMIT 1", (f"%{busca}%",))
        row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        await msg.reply_text("Nenhum artista/personagem encontrado com esse nome.")
        return

    texto = _montar_texto_ranking_artista(row[0], user.id)
    await msg.reply_text(texto, parse_mode="HTML")

async def callback_ranking_cid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    cid = int(query.data.split("|")[1])

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM cartas WHERE id = %s", (cid,))
    row = cur.fetchone()
    cur.close()
    conn.close()

    if not row:
        await query.answer("Artista não encontrado.", show_alert=True)
        return

    await query.answer()
    texto = _montar_texto_ranking_artista(row[0], query.from_user.id)
    await query.message.reply_text(texto, parse_mode="HTML")

# ==========================================
# CATÁLOGO EM TEXTO COM BOTÕES E PAGINAÇÃO (/catalogo — 3 NÍVEIS)
# ==========================================
