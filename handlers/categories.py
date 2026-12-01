"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["_montar_home_categorias", "_montar_view_categoria", "consolidar_categoria_em_tier_unico", "_montar_view_subcategoria", "_montar_view_subsubcategoria", "catmgr_start", "catmgr_callback", "catmgr_search_text", "catmgr_receber_nova_cat", "catmgr_receber_ren_cat", "catmgr_receber_nova_sub", "catmgr_receber_ren_sub", "catmgr_receber_nova_subsub", "catmgr_receber_ren_subsub", "catmgr_cancel"]

def _montar_home_categorias() -> tuple[str, InlineKeyboardMarkup]:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nome,
               (SELECT COUNT(*) FROM subcategorias s WHERE s.categoria_id = c.id),
               (SELECT COUNT(*) FROM cartas ct WHERE ct.categoria_id = c.id)
        FROM categorias c
        ORDER BY c.id ASC
    """)
    cats = cur.fetchall()
    cur.close()
    conn.close()

    linhas = ["📂 <b>Gerenciar Categorias, Subcategorias & Grupos</b>\n"]
    botoes = []
    linha = []
    for cid, cnome, qtd_subs, qtd_cartas in cats:
        linhas.append(f"• <code>[{cid}]</code> <b>{esc(cnome)}</b> — {qtd_subs} subs | {qtd_cartas} cartas")
        linha.append(InlineKeyboardButton(f"{cnome}", callback_data=f"catmgr|cat|{cid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("🔍 Pesquisar categoria", callback_data="catmgr|search|cat")])
    botoes.append([InlineKeyboardButton("➕ Criar Nova Categoria", callback_data="catmgr|new_cat")])
    botoes.append([InlineKeyboardButton("❌ Fechar", callback_data="catmgr|close")])
    botoes.append([InlineKeyboardButton("🛠️ Voltar ao Studio", callback_data="studio_menu")])
    linhas.append("\nToque em uma categoria para editar ou gerenciar subcategorias/grupos:")
    return "\n".join(linhas), InlineKeyboardMarkup(botoes)

def _montar_view_categoria(cat_id: int) -> tuple[str, InlineKeyboardMarkup] | None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome, usa_tiers FROM categorias WHERE id = %s", (cat_id,))
    r_cat = cur.fetchone()
    if not r_cat:
        cur.close()
        conn.close()
        return None
    cat_nome, usa_tiers = r_cat

    cur.execute("SELECT COUNT(*) FROM cartas WHERE categoria_id = %s", (cat_id,))
    total_cartas = cur.fetchone()[0]

    cur.execute("""
        SELECT s.id, s.nome,
               (SELECT COUNT(*) FROM subsubcategorias ss WHERE ss.subcategoria_id = s.id),
               (SELECT COUNT(*) FROM cartas ct WHERE ct.subcategoria_id = s.id)
        FROM subcategorias s
        WHERE s.categoria_id = %s
        ORDER BY s.id ASC
    """, (cat_id,))
    subs = cur.fetchall()
    cur.close()
    conn.close()

    linhas = [
        f"📂 <b>Categoria #{cat_id}: {esc(cat_nome)}</b>",
        f"💿 Cartas vinculadas: <b>{total_cartas}</b>\n",
    ]
    botoes = [
        [InlineKeyboardButton(
            "💎 Tiers: 5 níveis (desativar)" if usa_tiers else "💎 Tiers: unitário (ativar 5 níveis)",
            callback_data="catmgr|toggle_tiers",
        )],
        [
            InlineKeyboardButton("✏️ Renomear Categoria", callback_data="catmgr|ren_cat"),
            InlineKeyboardButton("➕ Nova Subcategoria", callback_data="catmgr|new_sub"),
        ]
    ]

    if subs:
        linhas.append("<b>Subcategorias:</b>")
        linha = []
        for sid, snome, q_grupos, scartas in subs:
            extra_g = f" • {q_grupos} grupos" if q_grupos > 0 else ""
            linhas.append(f"   ↳ <code>[{sid}]</code> {esc(snome)} ({scartas} cartas{extra_g})")
            linha.append(InlineKeyboardButton(f"📑 {snome}", callback_data=f"catmgr|sub|{sid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
    else:
        linhas.append("<i>Nenhuma subcategoria cadastrada.</i>")

    botoes.append([InlineKeyboardButton("🔍 Pesquisar subcategoria", callback_data="catmgr|search|sub")])
    botoes.append([
        InlineKeyboardButton("🗑️ Excluir Categoria", callback_data="catmgr|del_cat"),
        InlineKeyboardButton("⬅️ Voltar", callback_data="catmgr|home"),
    ])
    return "\n".join(linhas), InlineKeyboardMarkup(botoes)

def consolidar_categoria_em_tier_unico(cur, cat_id: int):
    """Keep one card per character; deleting the others also deletes their inventories."""
    cur.execute(
        "SELECT id, nome, tier FROM cartas WHERE categoria_id = %s ORDER BY LOWER(nome), tier, id",
        (cat_id,),
    )
    grupos = {}
    for carta_id, nome, tier in cur.fetchall():
        grupos.setdefault(nome.strip().casefold(), []).append((carta_id, nome, tier))

    for cartas_nome in grupos.values():
        keeper_id = next((cid for cid, _, tier in cartas_nome if tier == 1), cartas_nome[0][0])
        for carta_id, _, _ in cartas_nome:
            if carta_id == keeper_id:
                continue
            cur.execute("DELETE FROM trocas WHERE status = 'pendente' AND (carta_oferecida_id = %s OR carta_pedida_id = %s)", (carta_id, carta_id))
            cur.execute("DELETE FROM cartas WHERE id = %s", (carta_id,))

        cur.execute(
            "UPDATE cartas SET tier = 1, peso_drop = %s WHERE id = %s",
            (TIERS_CONFIG[1]["peso"], keeper_id),
        )

def _montar_view_subcategoria(sub_id: int) -> tuple[str, InlineKeyboardMarkup] | None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.id, s.nome, s.categoria_id, c.nome,
               (SELECT COUNT(*) FROM cartas ct WHERE ct.subcategoria_id = s.id)
        FROM subcategorias s
        JOIN categorias c ON s.categoria_id = c.id
        WHERE s.id = %s
    """, (sub_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        conn.close()
        return None

    _, sub_nome, cat_id, cat_nome, qtd_cartas = row

    cur.execute("""
        SELECT ss.id, ss.nome, (SELECT COUNT(*) FROM cartas ct WHERE ct.subsubcategoria_id = ss.id)
        FROM subsubcategorias ss
        WHERE ss.subcategoria_id = %s
        ORDER BY ss.id ASC
    """, (sub_id,))
    subsubs = cur.fetchall()
    cur.close()
    conn.close()

    linhas = [
        f"📑 <b>Subcategoria #{sub_id}: {esc(sub_nome)}</b>",
        f"📂 Categoria pai: <b>{esc(cat_nome)}</b>",
        f"💿 Cartas vinculadas: <b>{qtd_cartas}</b>\n",
    ]

    botoes = [
        [
            InlineKeyboardButton("✏️ Renomear Subcategoria", callback_data="catmgr|ren_sub"),
            InlineKeyboardButton("➕ Novo Grupo (Sub-sub)", callback_data="catmgr|new_subsub"),
        ]
    ]

    if subsubs:
        linhas.append("<b>Sub-subcategorias (Grupos):</b>")
        linha = []
        for ssid, ssnome, sscartas in subsubs:
            linhas.append(f"   ↳ <code>[{ssid}]</code> {esc(ssnome)} ({sscartas} cartas)")
            linha.append(InlineKeyboardButton(f"🏷️ {ssnome}", callback_data=f"catmgr|subsub|{ssid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
    else:
        linhas.append("<i>Nenhuma sub-subcategoria (grupo) cadastrada.</i>")

    botoes.append([InlineKeyboardButton("🔍 Pesquisar grupo", callback_data="catmgr|search|subsub")])
    botoes.append([
        InlineKeyboardButton("🗑️ Excluir Subcategoria", callback_data="catmgr|del_sub"),
        InlineKeyboardButton("⬅️ Voltar", callback_data=f"catmgr|cat|{cat_id}"),
    ])
    return "\n".join(linhas), InlineKeyboardMarkup(botoes)

def _montar_view_subsubcategoria(subsub_id: int) -> tuple[str, InlineKeyboardMarkup] | None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT ss.id, ss.nome, ss.subcategoria_id, s.nome, c.nome,
               (SELECT COUNT(*) FROM cartas ct WHERE ct.subsubcategoria_id = ss.id)
        FROM subsubcategorias ss
        JOIN subcategorias s ON ss.subcategoria_id = s.id
        JOIN categorias c ON s.categoria_id = c.id
        WHERE ss.id = %s
    """, (subsub_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None

    _, subsub_nome, sub_id, sub_nome, cat_nome, qtd_cartas = row
    texto = (
        f"🏷️ <b>Grupo / Sub-subcategoria #{subsub_id}: {esc(subsub_nome)}</b>\n"
        f"📂 Caminho: <b>{esc(cat_nome)} • {esc(sub_nome)}</b>\n"
        f"💿 Cartas vinculadas: <b>{qtd_cartas}</b>"
    )
    botoes = [
        [
            InlineKeyboardButton("✏️ Renomear Grupo", callback_data="catmgr|ren_subsub"),
            InlineKeyboardButton("🗑️ Excluir Grupo", callback_data="catmgr|del_subsub"),
        ],
        [
            InlineKeyboardButton("⬅️ Voltar", callback_data=f"catmgr|sub|{sub_id}"),
        ],
    ]
    return texto, InlineKeyboardMarkup(botoes)

async def catmgr_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not tem_permissao(update.effective_user.id,"categorias"):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["admin_id"] = update.effective_user.id

    texto, markup = _montar_home_categorias()
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await update.effective_message.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    return CM_HOME

async def catmgr_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return CM_HOME

    partes = query.data.split("|")
    acao = partes[1]

    if acao == "studio_menu":
        await studio_menu_callback(update, context)
        context.user_data.clear()
        return ConversationHandler.END

    if acao == "search":
        scope = partes[2]
        context.user_data["cm_search_scope"] = scope
        context.user_data["cm_search_pending"] = True
        await query.answer()
        tipo = {"cat": "categoria", "sub": "subcategoria", "subsub": "grupo"}.get(scope, "opção")
        await query.edit_message_text(f"Digite o nome da {tipo} que deseja localizar:")
        return {"cat": CM_HOME, "sub": CM_CAT_VIEW, "subsub": CM_SUB_VIEW}.get(scope, CM_HOME)

    if acao == "close":
        await query.answer("Fechado.")
        await query.edit_message_text("📂 Gerenciador de categorias fechado.")
        context.user_data.clear()
        return ConversationHandler.END

    if acao == "home":
        await query.answer()
        texto, markup = _montar_home_categorias()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return CM_HOME

    if acao == "new_cat":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>nome da nova categoria</b>:", parse_mode="HTML")
        return CM_NEW_CAT

    if acao == "cat":
        cat_id = int(partes[2])
        res = _montar_view_categoria(cat_id)
        if not res:
            await query.answer("Categoria não encontrada.", show_alert=True)
            return CM_HOME
        await query.answer()
        context.user_data["cm_cat_id"] = cat_id
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_CAT_VIEW

    if acao == "ren_cat":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>novo nome</b> para esta categoria:", parse_mode="HTML")
        return CM_REN_CAT

    if acao == "toggle_tiers":
        cat_id = context.user_data.get("cm_cat_id")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT usa_tiers FROM categorias WHERE id = %s", (cat_id,))
        row = cur.fetchone()
        if not row:
            cur.close()
            conn.close()
            await query.answer("Categoria não encontrada.", show_alert=True)
            return CM_HOME
        usa_tiers = bool(row[0])
        if usa_tiers:
            cur.close()
            conn.close()
            await query.answer("Confirme a consolidação das cartas.")
            teclado = InlineKeyboardMarkup([
                [InlineKeyboardButton("Confirmar modo unitário", callback_data="catmgr|tiers_confirm")],
                [InlineKeyboardButton("Cancelar", callback_data="catmgr|tiers_cancel")],
            ])
            await query.edit_message_text(
                "⚠️ Ao desativar os tiers, cada personagem ficará com uma carta (priorizando Tier 1). "
                "As cartas duplicadas serão removidas junto com seus dados de coleção, e trocas pendentes ligadas a elas serão canceladas. Continuar?",
                reply_markup=teclado,
            )
            return CM_CAT_VIEW
        cur.execute("UPDATE categorias SET usa_tiers = TRUE WHERE id = %s", (cat_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Cinco tiers ativados.")
        res = _montar_view_categoria(cat_id)
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_CAT_VIEW

    if acao == "tiers_cancel":
        await query.answer("Cancelado.")
        res = _montar_view_categoria(context.user_data.get("cm_cat_id"))
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_CAT_VIEW

    if acao == "tiers_confirm":
        cat_id = context.user_data.get("cm_cat_id")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT usa_tiers FROM categorias WHERE id = %s FOR UPDATE", (cat_id,))
        row = cur.fetchone()
        if not row or not row[0]:
            conn.rollback()
            cur.close()
            conn.close()
            await query.answer("A categoria já está no modo unitário.", show_alert=True)
            return CM_CAT_VIEW
        consolidar_categoria_em_tier_unico(cur, cat_id)
        cur.execute("UPDATE categorias SET usa_tiers = FALSE WHERE id = %s", (cat_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Cartas consolidadas em um tier.")
        res = _montar_view_categoria(cat_id)
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_CAT_VIEW

    if acao == "new_sub":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return CM_NEW_SUB

    if acao == "del_cat":
        cat_id = context.user_data.get("cm_cat_id")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM cartas WHERE categoria_id = %s", (cat_id,))
        qtd = cur.fetchone()[0]
        if qtd > 0:
            cur.close()
            conn.close()
            await query.answer(f"Não é possível excluir: existem {qtd} cartas nessa categoria!", show_alert=True)
            return CM_CAT_VIEW
        cur.execute("DELETE FROM categorias WHERE id = %s", (cat_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Categoria excluída!")
        texto, markup = _montar_home_categorias()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return CM_HOME

    if acao == "sub":
        sub_id = int(partes[2])
        res = _montar_view_subcategoria(sub_id)
        if not res:
            await query.answer("Subcategoria não encontrada.", show_alert=True)
            return CM_CAT_VIEW
        await query.answer()
        context.user_data["cm_sub_id"] = sub_id
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_SUB_VIEW

    if acao == "ren_sub":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>novo nome</b> para esta subcategoria:", parse_mode="HTML")
        return CM_REN_SUB

    if acao == "new_subsub":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>nome do novo grupo / sub-subcategoria</b>:", parse_mode="HTML")
        return CM_NEW_SUBSUB

    if acao == "del_sub":
        sub_id = context.user_data.get("cm_sub_id")
        cat_id = context.user_data.get("cm_cat_id")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM cartas WHERE subcategoria_id = %s", (sub_id,))
        qtd = cur.fetchone()[0]
        if qtd > 0:
            cur.close()
            conn.close()
            await query.answer(f"Não é possível excluir: existem {qtd} cartas nessa subcategoria!", show_alert=True)
            return CM_SUB_VIEW
        cur.execute("DELETE FROM subcategorias WHERE id = %s", (sub_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Subcategoria excluída!")
        res = _montar_view_categoria(cat_id)
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_CAT_VIEW

    if acao == "subsub":
        subsub_id = int(partes[2])
        res = _montar_view_subsubcategoria(subsub_id)
        if not res:
            await query.answer("Grupo não encontrado.", show_alert=True)
            return CM_SUB_VIEW
        await query.answer()
        context.user_data["cm_subsub_id"] = subsub_id
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_SUBSUB_VIEW

    if acao == "ren_subsub":
        await query.answer()
        await query.edit_message_text("✏️ Digite o <b>novo nome</b> para este grupo / sub-subcategoria:", parse_mode="HTML")
        return CM_REN_SUBSUB

    if acao == "del_subsub":
        subsub_id = context.user_data.get("cm_subsub_id")
        sub_id = context.user_data.get("cm_sub_id")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM cartas WHERE subsubcategoria_id = %s", (subsub_id,))
        qtd = cur.fetchone()[0]
        if qtd > 0:
            cur.close()
            conn.close()
            await query.answer(f"Não é possível excluir: existem {qtd} cartas nesse grupo!", show_alert=True)
            return CM_SUBSUB_VIEW
        cur.execute("DELETE FROM subsubcategorias WHERE id = %s", (subsub_id,))
        conn.commit()
        cur.close()
        conn.close()
        await query.answer("Grupo excluído!")
        res = _montar_view_subcategoria(sub_id)
        await query.edit_message_text(res[0], reply_markup=res[1], parse_mode="HTML")
        return CM_SUB_VIEW

    return CM_HOME

async def catmgr_search_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("cm_search_pending") or update.effective_user.id != context.user_data.get("admin_id"):
        return CM_HOME
    busca = update.effective_message.text.strip()
    scope = context.user_data.get("cm_search_scope", "cat")
    if scope == "cat":
        sql, params, callback = "SELECT id, nome FROM categorias WHERE nome ILIKE %s ORDER BY nome LIMIT 50", (f"%{busca}%",), "catmgr|cat|{}"
    elif scope == "sub":
        sql, params, callback = "SELECT id, nome FROM subcategorias WHERE categoria_id=%s AND nome ILIKE %s ORDER BY nome LIMIT 50", (context.user_data.get("cm_cat_id"), f"%{busca}%"), "catmgr|sub|{}"
    else:
        sql, params, callback = "SELECT id, nome FROM subsubcategorias WHERE subcategoria_id=%s AND nome ILIKE %s ORDER BY nome LIMIT 50", (context.user_data.get("cm_sub_id"), f"%{busca}%"), "catmgr|subsub|{}"
    conn = get_db()
    cur = conn.cursor()
    cur.execute(sql, params)
    encontrados = cur.fetchall()
    cur.close()
    conn.close()
    botoes = [[InlineKeyboardButton(nome[:55], callback_data=callback.format(item_id))] for item_id, nome in encontrados]
    if not encontrados:
        await update.effective_message.reply_text("Não encontrei opções com esse nome. Tente outra busca.")
        return {"cat": CM_HOME, "sub": CM_CAT_VIEW, "subsub": CM_SUB_VIEW}.get(scope, CM_HOME)
    voltar = "catmgr|home" if scope == "cat" else (f"catmgr|cat|{context.user_data['cm_cat_id']}" if scope == "sub" else f"catmgr|sub|{context.user_data['cm_sub_id']}")
    botoes.append([InlineKeyboardButton("🔍 Pesquisar novamente", callback_data=f"catmgr|search|{scope}"), InlineKeyboardButton("🔙 Voltar", callback_data=voltar)])
    context.user_data["cm_search_pending"] = False
    await update.effective_message.reply_text(f"Resultados para <b>{esc(busca)}</b>:", reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML")
    return {"cat": CM_HOME, "sub": CM_CAT_VIEW, "subsub": CM_SUB_VIEW}.get(scope, CM_HOME)

async def catmgr_receber_nova_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_NEW_CAT

    nome = update.message.text.strip()
    if not nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_NEW_CAT

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM categorias WHERE LOWER(nome) = LOWER(%s)", (nome,))
    existente = cur.fetchone()
    if existente:
        cat_id = existente[0]
    else:
        cur.execute("INSERT INTO categorias (nome) VALUES (%s) RETURNING id", (nome,))
        cat_id = cur.fetchone()[0]
        conn.commit()
    cur.close()
    conn.close()

    context.user_data["cm_cat_id"] = cat_id
    res = _montar_view_categoria(cat_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_CAT_VIEW

async def catmgr_receber_ren_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_REN_CAT

    novo_nome = update.message.text.strip()
    cat_id = context.user_data.get("cm_cat_id")
    if not novo_nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_REN_CAT

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM categorias WHERE LOWER(nome) = LOWER(%s) AND id != %s", (novo_nome, cat_id))
    if cur.fetchone():
        cur.close()
        conn.close()
        await update.message.reply_text("⚠️ Já existe outra categoria com esse nome. Digite outro:")
        return CM_REN_CAT

    cur.execute("UPDATE categorias SET nome = %s WHERE id = %s", (novo_nome, cat_id))
    conn.commit()
    cur.close()
    conn.close()

    res = _montar_view_categoria(cat_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_CAT_VIEW

async def catmgr_receber_nova_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_NEW_SUB

    nome = update.message.text.strip()
    cat_id = context.user_data.get("cm_cat_id")
    if not nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_NEW_SUB

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM subcategorias WHERE categoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (cat_id, nome)
    )
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO subcategorias (categoria_id, nome) VALUES (%s, %s)",
            (cat_id, nome)
        )
        conn.commit()
    cur.close()
    conn.close()

    res = _montar_view_categoria(cat_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_CAT_VIEW

async def catmgr_receber_ren_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_REN_SUB

    novo_nome = update.message.text.strip()
    sub_id = context.user_data.get("cm_sub_id")
    cat_id = context.user_data.get("cm_cat_id")
    if not novo_nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_REN_SUB

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM subcategorias WHERE categoria_id = %s AND LOWER(nome) = LOWER(%s) AND id != %s",
        (cat_id, novo_nome, sub_id)
    )
    if cur.fetchone():
        cur.close()
        conn.close()
        await update.message.reply_text("⚠️ Já existe outra subcategoria com esse nome nessa categoria. Digite outro:")
        return CM_REN_SUB

    cur.execute("UPDATE subcategorias SET nome = %s WHERE id = %s", (novo_nome, sub_id))
    conn.commit()
    cur.close()
    conn.close()

    res = _montar_view_subcategoria(sub_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_SUB_VIEW

async def catmgr_receber_nova_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_NEW_SUBSUB

    nome = update.message.text.strip()
    sub_id = context.user_data.get("cm_sub_id")
    if not nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_NEW_SUBSUB

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM subsubcategorias WHERE subcategoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (sub_id, nome)
    )
    if not cur.fetchone():
        cur.execute(
            "INSERT INTO subsubcategorias (subcategoria_id, nome) VALUES (%s, %s)",
            (sub_id, nome)
        )
        conn.commit()
    cur.close()
    conn.close()

    res = _montar_view_subcategoria(sub_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_SUB_VIEW

async def catmgr_receber_ren_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return CM_REN_SUBSUB

    novo_nome = update.message.text.strip()
    subsub_id = context.user_data.get("cm_subsub_id")
    sub_id = context.user_data.get("cm_sub_id")
    if not novo_nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return CM_REN_SUBSUB

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM subsubcategorias WHERE subcategoria_id = %s AND LOWER(nome) = LOWER(%s) AND id != %s",
        (sub_id, novo_nome, subsub_id)
    )
    if cur.fetchone():
        cur.close()
        conn.close()
        await update.message.reply_text("⚠️ Já existe outro grupo com esse nome nessa subcategoria. Digite outro:")
        return CM_REN_SUBSUB

    cur.execute("UPDATE subsubcategorias SET nome = %s WHERE id = %s", (novo_nome, subsub_id))
    conn.commit()
    cur.close()
    conn.close()

    res = _montar_view_subsubcategoria(subsub_id)
    await update.message.reply_text(res[0], reply_markup=res[1], parse_mode="HTML")
    return CM_SUBSUB_VIEW

async def catmgr_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer("Fechado.")
        await update.callback_query.edit_message_text("📂 Gerenciador de categorias fechado.")
    else:
        await update.message.reply_text("📂 Gerenciador de categorias fechado.")
    context.user_data.clear()
    return ConversationHandler.END

# ==========================================
# GERENCIADOR DE TEXTOS PÚBLICOS, GIF DO /start E EMOJIS PREMIUM (/textos)
# ==========================================
