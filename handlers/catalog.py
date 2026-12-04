"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations
import unicodedata
from handlers.tag_rules import parse_tags, change_defaults, restore_card, default_tags


def _normalizar_nome_colecao(nome):
    nome = nome.casefold().replace("æ", "ae").replace("œ", "oe")
    return "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["cmd_catalogo", "_mostrar_busca_catalogo", "callback_catalogo", "_renderizar_lista_catalogo", "cmd_artista", "cmd_colecao", "_mostrar_colecao", "callback_colecao", "callback_col_tag", "cmd_tag", "callback_tag", "_tagadm_apply_names", "_tagadm_home", "_tagadm_cards", "cmd_tags_admin", "callback_tagadm", "_handler_texto_tagadm"]

async def cmd_catalogo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not user:
        return

    verificar_usuario(user.id, user.username)

    # Aceita busca direta, por exemplo: /catalogo Kuru ou /cartas Kuru.
    termo = " ".join(context.args or []).strip()
    if termo:
        context.user_data["catalogo_search_owner"] = user.id
        await _mostrar_busca_catalogo(update.effective_message, context, termo, 0)
        return

    if update.callback_query:
        await update.callback_query.answer()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias ORDER BY id ASC")
    categorias = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for cid, cnome in categorias:
        linha.append(InlineKeyboardButton(cnome, callback_data=f"catlist|cat|{cid}|{user.id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("🌐 Todas as Cartas", callback_data=f"catlist|view|all|all|all|0|{user.id}")])
    botoes.append([InlineKeyboardButton("❌ Fechar", callback_data=f"catlist|close|{user.id}")])

    texto = "📜 <b>Catálogo de Cartas</b>\n\nSelecione uma <b>categoria</b> para ver a lista:"
    botoes.append([InlineKeyboardButton("🔍 Pesquisar carta por nome", callback_data=f"catlist|search|{user.id}")])
    markup = InlineKeyboardMarkup(botoes)

    if update.callback_query:
        await update.callback_query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await update.effective_message.reply_text(texto, reply_markup=markup, parse_mode="HTML")

async def _mostrar_busca_catalogo(target, context, busca: str, page: int = 0):
    page_size=10; conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT COUNT(*) FROM cartas WHERE nome ILIKE %s",(f"%{busca}%",)); total=cur.fetchone()[0]
    pages=max(1,(total+page_size-1)//page_size); page=max(0,min(page,pages-1))
    cur.execute("SELECT c.id,c.nome,c.tier,e.nome FROM cartas c LEFT JOIN eventos e ON e.id=c.event_id WHERE c.nome ILIKE %s ORDER BY c.nome,c.tier,c.id LIMIT %s OFFSET %s",(f"%{busca}%",page_size,page*page_size)); rows=cur.fetchall(); cur.close(); conn.close()
    context.user_data["catalogo_search_query"]=busca
    uid=target.from_user.id if hasattr(target,"from_user") else context.user_data.get("catalogo_search_owner")
    buttons=[[InlineKeyboardButton(f"#{cid} {nome[:30]} · {evento or f'Tier {tier}' }",callback_data=f"catlist|carta|{cid}|{uid}")] for cid,nome,tier,evento in rows]
    nav=[]
    if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"catlist|searchpage|{page-1}|{uid}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data=f"catlist|noop|{uid}"))
    if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"catlist|searchpage|{page+1}|{uid}"))
    if len(nav)>1: buttons.append(nav)
    buttons.append([InlineKeyboardButton("🔍 Nova busca",callback_data=f"catlist|search|{uid}"),InlineKeyboardButton("⬅️ Catálogo",callback_data=f"catlist|home|{uid}")])
    text=f"Resultados no catálogo para <b>{esc(busca)}</b> · {total} carta(s):" if rows else f"Nenhuma carta encontrada para <b>{esc(busca)}</b>."
    if hasattr(target,"edit_message_text"):
        await target.answer(); await target.edit_message_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")
    else:
        await target.reply_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def callback_catalogo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    partes = query.data.split("|")
    acao = partes[1]
    dono_id = int(partes[-1])

    if query.from_user.id != dono_id:
        await query.answer("Esse menu pertence a outro jogador! Use /catalogo para abrir o seu.", show_alert=True)
        return

    if acao == "noop":
        await query.answer(); return

    if acao == "search":
        context.user_data["catalogo_search_pending"] = dono_id
        context.user_data["catalogo_search_owner"] = dono_id
        await query.answer(); await query.message.reply_text("Digite o nome da carta que deseja encontrar no catálogo:")
        return
    if acao == "searchpage":
        await _mostrar_busca_catalogo(query, context, context.user_data.get("catalogo_search_query", ""), int(partes[2])); return
    if acao == "carta":
        await query.answer(); await _enviar_carta_por_id(query, dono_id, int(partes[2]), context.bot); return

    if acao == "close":
        await query.answer("Fechado.")
        await query.edit_message_text("📜 Catálogo fechado.")
        return

    if acao == "home":
        await cmd_catalogo(update, context)
        return

    if acao == "cat":
        cat_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
        cat_row = cur.fetchone()
        cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY id ASC", (cat_id,))
        subs = cur.fetchall()
        cur.close()
        conn.close()

        if not cat_row:
            await query.answer("Categoria não encontrada.", show_alert=True)
            return

        if not subs:
            await _renderizar_lista_catalogo(query, cat_alvo=str(cat_id), sub_alvo="all", subsub_alvo="all", page=0, user_id=dono_id)
            return

        await query.answer()
        botoes = []
        linha = []
        for sid, snome in subs:
            linha.append(InlineKeyboardButton(snome, callback_data=f"catlist|sub|{cat_id}|{sid}|{dono_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)

        botoes.append([InlineKeyboardButton(f"🌐 Todas de {cat_row[0]}", callback_data=f"catlist|view|{cat_id}|all|all|0|{dono_id}")])
        botoes.append([
            InlineKeyboardButton("⬅️ Categorias", callback_data=f"catlist|home|{dono_id}"),
            InlineKeyboardButton("❌ Fechar", callback_data=f"catlist|close|{dono_id}"),
        ])

        await query.edit_message_text(
            f"💿 <b>{esc(cat_row[0])}</b>\n\nEscolha a <b>subcategoria</b> para listar as cartas:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return

    if acao == "sub":
        cat_id = int(partes[2])
        sub_id = int(partes[3])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
        cat_row = cur.fetchone()
        cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
        sub_row = cur.fetchone()
        cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY id ASC", (sub_id,))
        subsubs = cur.fetchall()
        cur.close()
        conn.close()

        if not cat_row or not sub_row:
            await query.answer("Subcategoria não encontrada.", show_alert=True)
            return

        if not subsubs:
            await _renderizar_lista_catalogo(query, cat_alvo=str(cat_id), sub_alvo=str(sub_id), subsub_alvo="all", page=0, user_id=dono_id)
            return

        await query.answer()
        botoes = []
        linha = []
        for ssid, ssnome in subsubs:
            linha.append(InlineKeyboardButton(ssnome, callback_data=f"catlist|view|{cat_id}|{sub_id}|{ssid}|0|{dono_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)

        botoes.append([InlineKeyboardButton(f"🌐 Todas de {sub_row[0]}", callback_data=f"catlist|view|{cat_id}|{sub_id}|all|0|{dono_id}")])
        botoes.append([
            InlineKeyboardButton("⬅️ Subcategorias", callback_data=f"catlist|cat|{cat_id}|{dono_id}"),
            InlineKeyboardButton("❌ Fechar", callback_data=f"catlist|close|{dono_id}"),
        ])

        await query.edit_message_text(
            f"💿 <b>{esc(cat_row[0])} • {esc(sub_row[0])}</b>\n\nEscolha o <b>grupo / seção</b> para listar as cartas:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return

    if acao == "view":
        cat_alvo = partes[2]
        sub_alvo = partes[3]
        subsub_alvo = partes[4]
        page = int(partes[5])
        await _renderizar_lista_catalogo(query, cat_alvo=cat_alvo, sub_alvo=sub_alvo, subsub_alvo=subsub_alvo, page=page, user_id=dono_id)

async def _renderizar_lista_catalogo(query, cat_alvo: str, sub_alvo: str, subsub_alvo: str, page: int, user_id: int):
    conn = get_db()
    cur = conn.cursor()

    titulo = "Todas as Cartas"
    where_sql = ""
    params: list = []
    tem_subsubs_na_sub = False

    if cat_alvo != "all":
        cat_id = int(cat_alvo)
        cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
        r_cat = cur.fetchone()
        cat_nome = r_cat[0] if r_cat else f"Cat #{cat_id}"

        if sub_alvo == "all":
            titulo = esc(cat_nome)
            where_sql = "WHERE c.categoria_id = %s"
            params = [cat_id]
        else:
            sub_id = int(sub_alvo)
            cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
            r_sub = cur.fetchone()
            sub_nome = r_sub[0] if r_sub else f"Sub #{sub_id}"
            cur.execute("SELECT COUNT(*) FROM subsubcategorias WHERE subcategoria_id = %s", (sub_id,))
            tem_subsubs_na_sub = cur.fetchone()[0] > 0

            if subsub_alvo == "all":
                titulo = f"{esc(cat_nome)} • {esc(sub_nome)}"
                where_sql = "WHERE c.categoria_id = %s AND c.subcategoria_id = %s"
                params = [cat_id, sub_id]
            else:
                subsub_id = int(subsub_alvo)
                cur.execute("SELECT nome FROM subsubcategorias WHERE id = %s", (subsub_id,))
                r_subsub = cur.fetchone()
                subsub_nome = r_subsub[0] if r_subsub else f"Grupo #{subsub_id}"
                titulo = f"{esc(cat_nome)} • {esc(sub_nome)} • {esc(subsub_nome)}"
                where_sql = "WHERE c.categoria_id = %s AND c.subcategoria_id = %s AND c.subsubcategoria_id = %s"
                params = [cat_id, sub_id, subsub_id]

    cur.execute(f"SELECT COUNT(*) FROM cartas c {where_sql}", tuple(params))
    total = cur.fetchone()[0]

    if total == 0:
        cur.close()
        conn.close()
        await query.answer("Nenhuma carta cadastrada nessa seção.", show_alert=True)
        return

    total_paginas = max(1, (total + CAT_PAGE_SIZE - 1) // CAT_PAGE_SIZE)
    page = max(0, min(page, total_paginas - 1))
    offset = page * CAT_PAGE_SIZE

    cur.execute(f"""
        SELECT c.id, c.nome, c.tier, cat.nome, sub.nome, subsub.nome, e.nome,
               ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)
        FROM cartas c
        JOIN categorias cat ON c.categoria_id = cat.id
        LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
        LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
        LEFT JOIN eventos e ON e.id = c.event_id
        {where_sql}
        ORDER BY c.nome ASC, c.tier ASC, c.id ASC
        LIMIT %s OFFSET %s
    """, tuple(params + [CAT_PAGE_SIZE, offset]))
    rows = cur.fetchall()

    cur.execute("SELECT carta_id FROM inventario WHERE user_id = %s AND quantidade > 0", (user_id,))
    possuidas = {r[0] for r in cur.fetchall()}
    cur.close()
    conn.close()
    await query.answer()

    linhas = [
        f"📜 <b>Catálogo — {titulo}</b>",
        f"📦 <b>{total}</b> cartas | Página <b>{page + 1}/{total_paginas}</b>\n",
    ]
    for cid, nome, tier, c_nome, s_nome, ss_nome, evento_nome, usa_tiers in rows:
        t_cfg = TIERS_CONFIG[tier]
        t_em = "🎄" if evento_nome else obter_emoji_tier(tier)
        marca = " ✅" if cid in possuidas else ""
        extra_local = ""
        if cat_alvo == "all" or (subsub_alvo == "all" and ss_nome):
            _, loc = formatar_local_carta(0, c_nome, None, s_nome, None, ss_nome)
            extra_local = f" <i>({loc})</i>"
        rotulo_tier = f"Evento: {esc(evento_nome)}" if evento_nome else (t_cfg["curto"] if usa_tiers else 'Unitário')
        linhas.append(f"{t_em} <code>#{cid}</code> <b>{esc(nome)}</b> — <i>{rotulo_tier}</i>{extra_local}{marca}")

    botoes = []
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"catlist|view|{cat_alvo}|{sub_alvo}|{subsub_alvo}|{page - 1}|{user_id}"))
    if page + 1 < total_paginas:
        nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"catlist|view|{cat_alvo}|{sub_alvo}|{subsub_alvo}|{page + 1}|{user_id}"))
    if nav:
        botoes.append(nav)

    botoes.append([InlineKeyboardButton("🔍 Buscar carta por nome", callback_data=f"catlist|search|{user_id}")])
    rodape = []
    if sub_alvo != "all" and tem_subsubs_na_sub:
        rodape.append(InlineKeyboardButton("🏷️ Grupos", callback_data=f"catlist|sub|{cat_alvo}|{sub_alvo}|{user_id}"))
    if cat_alvo != "all":
        rodape.append(InlineKeyboardButton("📂 Subcategorias", callback_data=f"catlist|cat|{cat_alvo}|{user_id}"))
    rodape.append(InlineKeyboardButton("🔙 Categorias", callback_data=f"catlist|home|{user_id}"))
    rodape.append(InlineKeyboardButton("❌ Fechar", callback_data=f"catlist|close|{user_id}"))
    botoes.append(rodape)

    await query.edit_message_text(
        "\n".join(linhas),
        reply_markup=InlineKeyboardMarkup(botoes),
        parse_mode="HTML"
    )

async def cmd_artista(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    verificar_usuario(user.id, user.username)

    busca = " ".join(context.args).strip()
    if not busca:
        await msg.reply_text("Uso: <code>/artista nome</code> (ex: <code>/artista kuru</code>)", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()

    cur.execute("""
        SELECT c.id, c.nome, cat.nome, sub.nome, subsub.nome, c.tier
        FROM cartas c
        JOIN categorias cat ON c.categoria_id = cat.id
        LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
        LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
        WHERE LOWER(c.nome) = LOWER(%s)
        ORDER BY c.tier ASC
    """, (busca,))
    cartas = cur.fetchall()

    if not cartas:
        cur.execute("""
            SELECT c.id, c.nome, cat.nome, sub.nome, subsub.nome, c.tier
            FROM cartas c
            JOIN categorias cat ON c.categoria_id = cat.id
            LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
            LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
            WHERE LOWER(c.nome) LIKE LOWER(%s)
            ORDER BY c.nome ASC, c.tier ASC
        """, (f"%{busca}%",))
        resultados = cur.fetchall()
        if not resultados:
            await msg.reply_text("Nenhum artista/personagem encontrado com esse nome.")
            cur.close()
            conn.close()
            return
        nome_alvo = resultados[0][1].lower()
        cartas = [r for r in resultados if r[1].lower() == nome_alvo]

    nome_oficial = cartas[0][1]
    primeiro_cid = cartas[0][0]
    cat_nome = cartas[0][2]
    sub_nome = cartas[0][3]
    subsub_nome = cartas[0][4]
    mapa_tiers = {c[5]: c[0] for c in cartas}

    cur.execute("""
        SELECT c.tier, i.quantidade
        FROM inventario i
        JOIN cartas c ON i.carta_id = c.id
        WHERE i.user_id = %s AND LOWER(c.nome) = LOWER(%s)
    """, (user.id, nome_oficial))
    posse = dict(cur.fetchall())
    cur.close()
    conn.close()

    _, local_str = formatar_local_carta(0, cat_nome, None, sub_nome, None, subsub_nome)
    obtidas = len(posse)
    total = len(mapa_tiers)

    linhas = [
        f"🎧 <b>{esc(nome_oficial)}</b> <i>({local_str})</i>",
        f"💿 <b>Progresso:</b> {obtidas}/{total} cartas\n"
    ]

    for t in range(1, 7):
        t_cfg = TIERS_CONFIG[t]
        t_em = obter_emoji_tier(t)
        if t in mapa_tiers:
            cid = mapa_tiers[t]
            if t in posse:
                linhas.append(f"{t_em} <b>{t_cfg['nome']}:</b> ✅ (<code>#{cid}</code> — {posse[t]}x)")
            else:
                linhas.append(f"{t_em} <b>{t_cfg['nome']}:</b> ❌ (<code>#{cid}</code>)")
        else:
            linhas.append(f"{t_em} <b>{t_cfg['nome']}:</b> ➖ <i>(Não cadastrada)</i>")

    tags_por_carta=_tags_por_carta(list(mapa_tiers.values()))
    for cid in mapa_tiers.values():
        tags_text=_texto_tags([cid],tags_por_carta)
        if tags_text: linhas.append(f"  #{cid} · {tags_text}")
    botoes = [[InlineKeyboardButton("🏆 Ver Ranking deste Artista", callback_data=f"rank_cid|{primeiro_cid}")]]
    await msg.reply_text("\n".join(linhas), reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML")

async def cmd_colecao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    verificar_usuario(user.id, user.username)
    termo = " ".join(context.args or []).strip()
    comando = (msg.text or "").split()[0].split("@")[0].lower()
    if comando == "/col":
        if not termo.lstrip("#").strip():
            await msg.reply_text("Use /col nome-da-tag ou /col #nome-da-tag.")
            return
        await _mostrar_colecao(msg, user.id, user.username, tag_name=termo.lstrip("#").strip(), callback_prefix="col")
    else:
        await _mostrar_colecao(msg, user.id, user.username, location_name=termo or None)

async def _mostrar_colecao(target, user_id: int, username: str | None = None, page: int = 0, tag_name: str | None = None, callback_prefix: str = "colecao", location_name=None, scope=None):
    conn = get_db()
    cur = conn.cursor()
    local_nome = None
    if location_name or scope:
        cur.execute("""
            SELECT 'cat', id, nome FROM categorias
            UNION ALL SELECT 'sub', id, nome FROM subcategorias
            UNION ALL SELECT 'subsub', id, nome FROM subsubcategorias
        """)
        locais = cur.fetchall()
        encontrados = [r for r in locais if (r[0], r[1]) == scope] if scope else [
            r for r in locais if _normalizar_nome_colecao(r[2]) == _normalizar_nome_colecao(location_name)
        ]
        if len(encontrados) != 1:
            cur.close(); conn.close()
            texto = "Não encontrei essa coleção. Use o nome de uma categoria, subcategoria ou sub-subcategoria. Para tags, use /col nome-da-tag."
            if encontrados:
                texto = "Há mais de uma coleção com esse nome. Peça à equipe para diferenciar os nomes das coleções."
            if hasattr(target, "edit_message_text"):
                await target.answer(texto, show_alert=True)
            else:
                await target.reply_text(texto)
            return
        nivel, local_id, local_nome = encontrados[0]
        scope = (nivel, local_id)
    if tag_name:
        tag_name = tag_name.lstrip("#").strip()
        cur.execute("""
            SELECT c.id, c.nome, c.tier, SUM(i.quantidade), c.categoria_id,
                   c.subcategoria_id, c.subsubcategoria_id, c.event_id,
                   ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id), e.nome
            FROM inventario i
            JOIN cartas c ON c.id = i.carta_id
            JOIN categorias cat ON cat.id = c.categoria_id
            LEFT JOIN eventos e ON e.id = c.event_id
            JOIN carta_tags ct ON ct.carta_id = c.id
            JOIN tags t ON t.id = ct.tag_id
            WHERE i.user_id = %s AND i.quantidade > 0 AND LOWER(t.nome) = LOWER(%s)
            GROUP BY c.id, c.nome, c.tier, ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id), e.nome
            ORDER BY c.id
        """, (user_id, tag_name))
    else:
        cur.execute("""
            SELECT c.id, c.nome, c.tier, SUM(i.quantidade), c.categoria_id,
                   c.subcategoria_id, c.subsubcategoria_id, c.event_id,
                   ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id), e.nome
            FROM inventario i JOIN cartas c ON c.id = i.carta_id
            JOIN categorias cat ON cat.id = c.categoria_id
            LEFT JOIN eventos e ON e.id = c.event_id
            WHERE i.user_id = %s AND i.quantidade > 0
            GROUP BY c.id, c.nome, c.tier, ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id), e.nome
            ORDER BY c.id
        """, (user_id,))
    rows = cur.fetchall()
    if scope:
        coluna = {"cat": 4, "sub": 5, "subsub": 6}[scope[0]]
        rows = [row for row in rows if row[coluna] == scope[1]]
    cur.execute("""
        SELECT c.nome, c.categoria_id, c.subcategoria_id, c.subsubcategoria_id,
               c.event_id, ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id), c.tier, (i.carta_id IS NOT NULL)
        FROM cartas c
        JOIN categorias cat ON cat.id = c.categoria_id
        LEFT JOIN inventario i ON i.carta_id = c.id AND i.user_id = %s AND i.quantidade > 0
    """, (user_id,))
    progresso_rows = cur.fetchall()
    cur.close()
    conn.close()

    progresso = {}
    for nome, cat_id, sub_id, subsub_id, event_id, usa_tiers, tier, possui in progresso_rows:
        chave = (nome.strip().casefold(), cat_id, sub_id, subsub_id, event_id)
        status = progresso.setdefault(chave, {"total": 0, "obtidas": 0, "ss_plus": False, "unitaria": False})
        status["total"] += 1
        status["obtidas"] += int(bool(possui))
        status["ss_plus"] = status["ss_plus"] or (tier == 6 and bool(possui))
        status["unitaria"] = status["unitaria"] or (not usa_tiers or event_id is not None)

    # O álbum mostra um nome uma única vez e soma as cópias de todos os tiers.
    grupos = {}
    for row in rows:
        card_id, card_name, tier, quantity, cat_id, sub_id, subsub_id, event_id = row[:8]
        chave_nome = card_name.strip().casefold()
        grupo = grupos.setdefault(chave_nome, {"nome": card_name.strip(), "copias": 0, "conjuntos": set(), "carta_ids": set()})
        grupo["copias"] += int(quantity or 0)
        grupo["conjuntos"].add((chave_nome, cat_id, sub_id, subsub_id, event_id))
        grupo["carta_ids"].add(int(card_id))
    rows = sorted(grupos.values(), key=lambda grupo: grupo["nome"].casefold())

    apelido, _ = obter_apelido(user_id, username or "")
    media_id = obter_config_valor("texto_midia_colecao_texto_id", "")
    media_type = obter_config_valor("texto_midia_colecao_texto_type", "animation")
    page_size = 7

    while True:
        pages = max(1, (len(rows) + page_size - 1) // page_size)
        page = max(0, min(page, pages - 1))
        page_rows = rows[page * page_size:(page + 1) * page_size]
        item_lines = []
        for grupo in page_rows:
            card_name = grupo["nome"]
            status_conjuntos = [progresso[chave] for chave in grupo["conjuntos"] if chave in progresso]
            possui_ss_plus = any(status["ss_plus"] for status in status_conjuntos)
            indicadores = []
            completo = bool(status_conjuntos) and all(
                status["total"] > 0 and status["obtidas"] == status["total"]
                for status in status_conjuntos
            )
            if completo:
                indicadores.append("❇️")
            if any(status["unitaria"] for status in status_conjuntos) or not completo:
                indicadores.append("🛜")
            prefixo = (" ".join(indicadores) + " ") if indicadores else ""
            sufixo_ss = " ✴️" if possui_ss_plus else ""
            item_lines.append(
                f"{prefixo}<code>#{min(grupo['carta_ids'])}</code> "
                f"<b>{esc(card_name)}</b> <i>({grupo['copias']}x)</i>{sufixo_ss}"
            )
        if not item_lines:
            item_lines = ["Ainda não há cartas nesta coleção.", "Use /mixar para encontrar sua primeira carta!"]

        titulo = f"Tag #{esc(tag_name)}" if tag_name else (f"Coleção {esc(local_nome)}" if local_nome else f"Coleção de {esc(apelido)}")
        text = renderizar_template(
            obter_texto_publico("colecao_texto"),
            titulo=titulo,
            itens="\n".join(item_lines),
            copias=sum(grupo["copias"] for grupo in rows),
            qtd_cartas=len(rows),
            pagina=page + 1,
            paginas=pages,
        )
        legenda = (
            "<blockquote>📌 <b>Indicadores da coleção</b>\n"
            "✴️ Você possui uma carta SS+ deste personagem/artista.\n"
            "❇️ Você obteve todas as cartas cadastradas deste conjunto.\n"
            "🛜 O conjunto é unitário/de evento ou ainda está incompleto.</blockquote>"
        )
        if "📌 <b>Indicadores da coleção</b>" not in text:
            rodape_pagina = f"🎲 Álbum {page + 1}/{pages}"
            pos_rodape = text.rfind(rodape_pagina)
            if pos_rodape >= 0:
                text = (
                    text[:pos_rodape].rstrip()
                    + "\n\n" + legenda + "\n\n"
                    + text[pos_rodape:]
                )
            else:
                text += "\n\n" + legenda
        if not media_id or len(text) <= 950 or page_size <= 1:
            break
        page_size -= 1

    buttons = []
    if pages > 1:
        nav = []
        tag_arg = f"|{tag_name}" if tag_name else ""
        if scope:
            tag_arg = f"|{scope[0]}|{scope[1]}"
        if page:
            nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"{callback_prefix}|{page-1}|{user_id}{tag_arg}"))
        nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data=f"{callback_prefix}|noop"))
        if page + 1 < pages:
            nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"{callback_prefix}|{page+1}|{user_id}{tag_arg}"))
        buttons.append(nav)
    markup = InlineKeyboardMarkup(buttons) if buttons else None

    if hasattr(target, "edit_message_text"):
        message = target.message
        if getattr(message, "photo", None) or getattr(message, "animation", None):
            if len(text) <= 1024:
                await target.edit_message_caption(caption=text, parse_mode="HTML", reply_markup=markup)
            else:
                await target.edit_message_reply_markup(reply_markup=None)
                await message.reply_text(text, parse_mode="HTML", reply_markup=markup)
        else:
            await target.edit_message_text(text, parse_mode="HTML", reply_markup=markup)
    elif media_id:
        if len(text) <= 1024:
            await enviar_midia_carta(target, media_id, media_type, text, bot=target.get_bot(), reply_markup=markup)
        else:
            await enviar_midia_carta(target, media_id, media_type, "", bot=target.get_bot())
            await target.reply_text(text, parse_mode="HTML", reply_markup=markup)
    else:
        await target.reply_text(text, parse_mode="HTML", reply_markup=markup)

async def callback_colecao(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; p=q.data.split("|")
    if p[1]=="noop": await q.answer(); return
    user_id=int(p[2])
    if q.from_user.id!=user_id:
        await q.answer("Abra /colecao para ver sua coleção.",show_alert=True); return
    scope = (p[3], int(p[4])) if len(p) == 5 else None
    await q.answer(); await _mostrar_colecao(q,user_id,q.from_user.username,int(p[1]),scope=scope)

async def callback_col_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; p=q.data.split("|")
    if p[1]=="noop": await q.answer(); return
    if len(p)==3:
        user_id=int(p[2])
        if q.from_user.id!=user_id:
            await q.answer("Abra /colecao para ver sua coleção.",show_alert=True); return
        await q.answer(); await _mostrar_colecao(q,user_id,q.from_user.username,int(p[1])); return
    if len(p)<4: await q.answer(); return
    user_id=int(p[2]); tag_name=p[3]
    if q.from_user.id!=user_id:
        await q.answer("Abra /col para ver sua coleção.",show_alert=True); return
    await q.answer(); await _mostrar_colecao(q,user_id,q.from_user.username,int(p[1]),tag_name=tag_name,callback_prefix="col")

async def cmd_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message; user=update.effective_user
    if not msg or not user: return
    name=" ".join(context.args).strip()
    if not name:
        await msg.reply_text("Use <code>/tag nome-da-tag</code> para ver Minha coleção e Catálogo.",parse_mode="HTML"); return
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT id,nome FROM tags WHERE LOWER(nome)=LOWER(%s)",(name,)); row=cur.fetchone(); cur.close(); conn.close()
    if not row:
        await msg.reply_text(f"Não encontrei a tag <b>{esc(name)}</b>.",parse_mode="HTML"); return
    tid,tag=row
    buttons=[[InlineKeyboardButton("♻️ Minha coleção",callback_data=f"tag|mine|{tid}|{user.id}|0"),InlineKeyboardButton("📚 Catálogo",callback_data=f"tag|catalog|{tid}|{user.id}|0")]]
    await msg.reply_text(f"🏷️ <b>Tag: {esc(tag)}</b>\nEscolha o que deseja consultar:",reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def callback_tag(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; p=q.data.split("|")
    if len(p)<5 or p[1]=="noop": await q.answer(); return
    mode,tag_id,user_id,page=p[1],int(p[2]),int(p[3]),int(p[4])
    if q.from_user.id!=user_id:
        await q.answer("Abra /tag para consultar suas opções.",show_alert=True); return
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT nome FROM tags WHERE id=%s",(tag_id,)); row=cur.fetchone()
    if not row:
        cur.close(); conn.close(); await q.answer("Essa tag não existe mais.",show_alert=True); return
    tag=row[0]
    if mode=="mine":
        cur.close(); conn.close(); await q.answer(); await _mostrar_colecao(q,user_id,q.from_user.username,page,tag_name=tag,callback_prefix="col"); return
    cur.execute("SELECT c.id,c.nome,c.tier,COALESCE(SUM(i.quantidade) FILTER (WHERE i.user_id=%s),0) FROM cartas c JOIN carta_tags ct ON ct.carta_id=c.id LEFT JOIN inventario i ON i.carta_id=c.id WHERE ct.tag_id=%s GROUP BY c.id,c.nome,c.tier ORDER BY c.nome,c.tier,c.id",(user_id,tag_id))
    rows=cur.fetchall(); cur.close(); conn.close(); size=8; pages=max(1,(len(rows)+size-1)//size); page=max(0,min(page,pages-1)); rows_page=rows[page*size:(page+1)*size]
    lines=[f"📚 <b>Catálogo da tag {esc(tag)}</b> · {len(rows)} carta(s) · página {page+1}/{pages}\n"]
    lines.extend(f"• <code>#{cid}</code> {esc(name)} (T{tier})" for cid,name,tier,_ in rows_page)
    tags_by_card=_tags_por_carta([r[0] for r in rows_page])
    for cid,name,tier,owned in rows_page:
        tags_text=_texto_tags([cid],tags_by_card)
        if tags_text: lines.append(f"  {tags_text}")
    for cid,name,tier,owned in rows_page:
        if owned: lines.append(f"  ↳ Você possui {owned}x da carta #{cid}.")
    if not rows: lines.append("Nenhuma carta cadastrada com essa tag.")
    buttons=[]
    if pages>1:
        nav=[]
        if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"tag|catalog|{tag_id}|{user_id}|{page-1}"))
        nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data="tag|noop"))
        if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"tag|catalog|{tag_id}|{user_id}|{page+1}"))
        buttons.append(nav)
    await q.answer(); await q.edit_message_text("\n".join(lines),parse_mode="HTML",reply_markup=InlineKeyboardMarkup(buttons) if buttons else None)

def _tagadm_apply_names(tag_id: int, names: list[str], remove: bool = False):
    conn = get_db(); cur = conn.cursor()
    changed = 0; skipped = []; missing = []
    cur.execute("SELECT nome FROM tags WHERE id=%s", (tag_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); conn.close()
        return 0, [], names
    tag = row[0]
    for name in names:
        cur.execute("SAVEPOINT tag_name")
        try:
            change_defaults(cur, [name], [tag], "remover" if remove else "adicionar")
            changed += 1
        except ValueError as exc:
            cur.execute("ROLLBACK TO SAVEPOINT tag_name")
            (missing if "não encontrado" in str(exc) else skipped).append(name)
        cur.execute("RELEASE SAVEPOINT tag_name")
    conn.commit(); cur.close(); conn.close()
    return changed, skipped, missing

async def _tagadm_home(target, page: int = 0):
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT t.id,t.nome,COUNT(DISTINCT LOWER(c.nome)) FROM tags t LEFT JOIN carta_tags ct ON ct.tag_id=t.id LEFT JOIN cartas c ON c.id=ct.carta_id GROUP BY t.id,t.nome ORDER BY LOWER(t.nome)")
    rows=cur.fetchall(); cur.close(); conn.close(); size=10; pages=max(1,(len(rows)+size-1)//size); page=max(0,min(page,pages-1))
    buttons=[[InlineKeyboardButton(f"🏷️ {name} · {count} nomes",callback_data=f"tagadm|open|{tid}|0")] for tid,name,count in rows[page*size:(page+1)*size]]
    buttons.append([InlineKeyboardButton("➕ Criar tag",callback_data="tagadm|create")])
    nav=[]
    if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"tagadm|home|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data="tagadm|noop"))
    if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"tagadm|home|{page+1}"))
    buttons.append(nav)
    text="🏷️ <b>Gerenciar tags</b>\nEscolha uma tag ou crie uma nova. Você pode aplicar uma tag a vários nomes de uma vez."
    if hasattr(target,"edit_message_text"): await target.edit_message_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")
    else: await target.reply_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def _tagadm_cards(q, tag_id: int, page: int = 0, search: str | None = None, answer_query: bool = True):
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT nome FROM tags WHERE id=%s",(tag_id,)); tagrow=cur.fetchone()
    if not tagrow:
        cur.close(); conn.close(); await q.answer("Tag não encontrada.",show_alert=True); return
    tag=tagrow[0]
    args=[tag]; where=""
    if search:
        where="WHERE c.nome ILIKE %s"; args.append(f"%{search}%")
    cur.execute(f"""SELECT MIN(c.id),MIN(c.nome),COUNT(*),
        COUNT(*) FILTER (WHERE EXISTS (SELECT 1 FROM unnest(p.tags) v WHERE LOWER(v)=LOWER(%s)))
        FROM cartas c LEFT JOIN nome_tags_padrao p ON p.nome=LOWER(TRIM(c.nome))
        {where} GROUP BY LOWER(c.nome) ORDER BY LOWER(MIN(c.nome))""",tuple(args))
    rows=cur.fetchall(); cur.close(); conn.close(); size=10; pages=max(1,(len(rows)+size-1)//size); page=max(0,min(page,pages-1)); chunk=rows[page*size:(page+1)*size]
    buttons=[]
    for cid,name,versions,tagged in chunk:
        mark="✅" if tagged else "▫️"
        buttons.append([InlineKeyboardButton(f"{mark} {name[:42]} · {versions} v.",callback_data=f"tagadm|toggle|{tag_id}|{cid}|{page}")])
    buttons.append([InlineKeyboardButton("📋 Aplicar a lista de nomes",callback_data=f"tagadm|bulk|{tag_id}"),InlineKeyboardButton("➖ Remover por nome",callback_data=f"tagadm|remove|{tag_id}")])
    buttons.append([InlineKeyboardButton("🔎 Pesquisar nomes",callback_data=f"tagadm|search|{tag_id}")])
    nav=[]
    if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"tagadm|open|{tag_id}|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data="tagadm|noop"))
    if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"tagadm|open|{tag_id}|{page+1}"))
    buttons.append(nav); buttons.append([InlineKeyboardButton("🔙 Tags",callback_data="tagadm|home|0")])
    search_label=f"\nPesquisa: <i>{esc(search)}</i>" if search else ""
    text=f"🏷️ <b>{esc(tag)}</b> · {len(rows)} nomes · página {page+1}/{pages}{search_label}\nMarque ou desmarque os nomes pelos botões; a ação altera o padrão do nome e preserva as versões personalizadas."
    if hasattr(q,"answer"):
        if answer_query: await q.answer()
        await q.edit_message_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")
    else:
        await q.reply_text(text,reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def cmd_tags_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not tem_permissao(update.effective_user.id,"tags"):
        await update.effective_message.reply_text("Você não tem permissão para gerenciar tags."); return
    if context.args:
        action = context.args[0].casefold()
        text = " ".join(context.args[1:]).strip()
        if action not in {"definir", "adicionar", "remover", "restaurar"}:
            await update.effective_message.reply_text("Use /tags definir, adicionar ou remover Nomes, separados, por vírgula #tag1 #tag2. Para restaurar cartas: /tags restaurar 685, 687. Veja /infoadmin.")
            return
        conn = get_db(); cur = conn.cursor()
        try:
            if action == "restaurar":
                ids = [int(v.strip().lstrip("#")) for v in text.split(",") if v.strip()]
                if not ids:
                    raise ValueError("Informe os IDs: /tags restaurar 685, 687")
                for card_id in sorted(set(ids)):
                    restore_card(cur, card_id)
                results = [f"Carta #{cid}: tags padrão restauradas" for cid in sorted(set(ids))]
            else:
                names_text, sep, tag_text = text.partition("#")
                names = [v.strip() for v in names_text.split(",") if v.strip()]
                tags = parse_tags("#" + tag_text) if sep else []
                if not names or not tags:
                    raise ValueError("Informe nomes separados por vírgula e de 1 a 3 tags: /tags definir Kuru, Angel #UG #Duo")
                if all(name.isdigit() for name in names):
                    from handlers.tag_rules import change_card_tags
                    results = change_card_tags(cur, [int(name) for name in names], tags, action)
                elif any(name.isdigit() for name in names):
                    raise ValueError("Separe a edição por IDs da edição por nomes em comandos diferentes.")
                else:
                    results = change_defaults(cur, names, tags, action)
            conn.commit()
        except ValueError as exc:
            conn.rollback()
            await update.effective_message.reply_text(str(exc))
            return
        except Exception:
            conn.rollback()
            raise
        finally:
            cur.close(); conn.close()
        for start in range(0, len(results), 15):
            await update.effective_message.reply_text("🏷️ Tags atualizadas:\n" + "\n".join(results[start:start + 15]))
        return
    await _tagadm_home(update.effective_message,0)

async def callback_tagadm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; p=q.data.split("|"); action=p[1]
    if not tem_permissao(q.from_user.id,"tags"):
        await q.answer("Você não tem permissão para gerenciar tags.",show_alert=True); return
    if action=="noop": await q.answer(); return
    if action=="home": await q.answer(); await _tagadm_home(q,int(p[2])); return
    if action=="create":
        context.user_data["tagadm_pending"]={"action":"create"}; await q.answer(); await q.message.reply_text("Digite o nome da tag nova:"); return
    if action=="open":
        tag_id=int(p[2]); await _tagadm_cards(q,tag_id,int(p[3]),context.user_data.get(f"tagadm_search:{tag_id}")); return
    if action=="search":
        context.user_data["tagadm_pending"]={"action":"search","tag_id":int(p[2])}; await q.answer(); await q.message.reply_text("Digite o nome ou trecho do artista/personagem para filtrar a lista:"); return
    if action in ("bulk","remove"):
        context.user_data["tagadm_pending"]={"action":"bulk" if action=="bulk" else "remove_name","tag_id":int(p[2])}
        await q.answer(); await q.message.reply_text("Envie os nomes separados por vírgula, ponto e vírgula ou linhas. A remoção aceita também um único nome."); return
    if action=="toggle":
        tag_id,anchor,page=int(p[2]),int(p[3]),int(p[4]); conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT nome FROM cartas WHERE id=%s",(anchor,)); row=cur.fetchone()
        if not row:
            cur.close(); conn.close(); await q.answer("Carta não encontrada.",show_alert=True); return
        name = row[0]
        cur.execute("SELECT nome FROM tags WHERE id=%s", (tag_id,))
        tag = cur.fetchone()[0]
        exists = tag.casefold() in {t.casefold() for t in (default_tags(cur, name) or [])}
        try:
            change_defaults(cur, [name], [tag], "remover" if exists else "adicionar")
            note = "Padrão atualizado. Cartas personalizadas foram preservadas."
        except ValueError as exc:
            conn.rollback()
            note = str(exc)
        conn.commit(); cur.close(); conn.close(); await q.answer(note,show_alert=True); await _tagadm_cards(q,tag_id,page,context.user_data.get(f"tagadm_search:{tag_id}"),answer_query=False); return

async def _handler_texto_tagadm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pending=context.user_data.get("tagadm_pending"); msg=update.effective_message
    if not pending or not msg or not msg.text: return False
    if not eh_editor(update.effective_user.id): context.user_data.pop("tagadm_pending",None); return True
    action=pending["action"]; value=msg.text.strip()
    if action=="create":
        name=value.lstrip("#").strip()[:24]
        if not name:
            await msg.reply_text("Digite um nome de tag."); return True
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT id FROM tags WHERE LOWER(nome)=LOWER(%s)",(name,)); row=cur.fetchone()
        if row: tag_id=row[0]
        else:
            cur.execute("INSERT INTO tags(nome) VALUES(%s) RETURNING id",(name,)); tag_id=cur.fetchone()[0]
        conn.commit(); cur.close(); conn.close(); context.user_data.pop("tagadm_pending",None)
        await msg.reply_text(f"Tag <b>{esc(name)}</b> pronta. Agora você pode marcar nomes pelos botões ou colar uma lista.",parse_mode="HTML"); await _tagadm_cards(msg,tag_id,0); return True
    if action=="search":
        context.user_data.pop("tagadm_pending",None); context.user_data[f"tagadm_search:{pending['tag_id']}"]=value; await _tagadm_cards(msg,pending["tag_id"],0,value); return True
    names=[part.strip().lstrip("#") for part in re.split(r"[,;\n{}]+",value) if part.strip()]
    if action=="remove_name" and len(names)>1:
        await msg.reply_text("Para remover por nome, envie um nome por vez; ou use Aplicar a lista para remover vários."); return True
    changed,skipped,missing=_tagadm_apply_names(pending["tag_id"],names,remove=action=="remove_name")
    context.user_data.pop("tagadm_pending",None)
    summary=f"Alterações feitas em {changed} versão(ões)."
    if skipped: summary+=f"\nLimite de 3 tags atingido: {', '.join(skipped[:12])}."
    if missing: summary+=f"\nNão encontrei: {', '.join(missing[:20])}."
    await msg.reply_text(summary)
    await _tagadm_cards(msg,pending["tag_id"],0)
    return True

