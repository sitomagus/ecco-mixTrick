"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations
import logging
from handlers.editor_media import edit_panel as _edit_panel, show_card as _show_card, leave_panel as _leave_panel
from handlers.emoji_rules import tier_button, send_with_emoji_fallback
from types import SimpleNamespace
from handlers.tier_rules import remember_media
from handlers.tag_rules import parse_tags, inherit_or_customize, write_card_tags, restore_card, parse_caption_tags, apply_caption_tags, default_tags

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})


def _context_usa_tiers(context):
    d = context.user_data
    if d.get("force_tier1_pending"):
        return True
    return categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d.get("nome_carta", ""), d.get("event_id"))

__all__ = ["montar_teclado_categorias", "montar_teclado_subcategorias", "montar_teclado_subsubcategorias", "montar_teclado_nomes", "_wiz_start_common", "wiz_start", "wiz_start_event", "wiz_start_event_command", "wiz_start_add_tier", "cmd_criar_carta", "wiz_escolher_cat", "wiz_receber_nova_cat", "wiz_decidir_sub", "wiz_escolher_sub", "wiz_receber_nova_sub", "wiz_decidir_subsub", "wiz_escolher_subsub", "wiz_receber_nova_subsub", "wiz_escolher_nome", "wiz_receber_novo_nome", "wiz_escolher_modo_tier", "wiz_receber_midia", "wiz_escolher_tier", "_salvar_nova_carta", "wiz_finish", "wiz_cancel", "_carregar_carta_dict", "_montar_lista_selecao_edicao", "_montar_resultados_edicao", "_montar_menu_edicao", "ed_start", "ed_receber_id_texto", "ed_menu_callback", "ed_receber_nome", "ed_escolher_cat", "ed_receber_nova_cat", "ed_decidir_sub", "ed_escolher_sub", "ed_receber_nova_sub", "ed_decidir_subsub", "ed_escolher_subsub", "ed_receber_nova_subsub", "ed_receber_midia", "ed_escolher_tier", "ed_cancel"]

def _resolver_caminho_criar(texto: str):
    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        SELECT cat.id,cat.nome,cat.usa_tiers,sub.id,sub.nome,ss.id,ss.nome
        FROM categorias cat
        LEFT JOIN subcategorias sub ON sub.categoria_id=cat.id
        LEFT JOIN subsubcategorias ss ON ss.subcategoria_id=sub.id
        ORDER BY cat.nome,sub.nome,ss.nome
    """)
    linhas = cur.fetchall(); cur.close(); conn.close()
    texto = " ".join(texto.split())
    candidatos = []
    for cat_id,cat_nome,usa_tiers,sub_id,sub_nome,ss_id,ss_nome in linhas:
        opcoes = []
        if sub_id and ss_id:
            opcoes.extend([
                ((cat_nome,sub_nome,ss_nome),sub_id,ss_id),
                ((sub_nome,ss_nome),sub_id,ss_id),
                ((ss_nome,),sub_id,ss_id),
            ])
        if sub_id:
            opcoes.extend([((cat_nome,sub_nome),sub_id,None),((sub_nome,),sub_id,None)])
        opcoes.append(((cat_nome,),None,None))
        ja_vistos = set()
        for partes,sub_escolhida,ss_escolhida in opcoes:
            sufixo = " ".join(str(parte).strip() for parte in partes if parte)
            chave = sufixo.casefold()
            if not sufixo or chave in ja_vistos:
                continue
            ja_vistos.add(chave)
            if texto.casefold().endswith(" " + chave):
                nome = texto[:-(len(sufixo)+1)].strip()
                if nome:
                    nome_sub = sub_nome if sub_escolhida else None
                    nome_ss = ss_nome if ss_escolhida else None
                    candidatos.append((len(sufixo),nome,cat_id,cat_nome,usa_tiers,sub_escolhida,nome_sub,ss_escolhida,nome_ss,sufixo))
    if not candidatos:
        return None, None
    maior = max(item[0] for item in candidatos)
    melhores = [item for item in candidatos if item[0] == maior]
    locais = {(item[2],item[5],item[7]) for item in melhores}
    if len(locais) != 1:
        return None, "ambiguous"
    item = melhores[0]
    return {
        "nome": item[1], "cat_id": item[2], "cat_nome": item[3], "usa_tiers": item[4],
        "sub_id": item[5], "sub_nome": item[6], "subsub_id": item[7], "subsub_nome": item[8],
    }, None

def _localizar_nome_existente_criar(nome: str):
    conn=get_db(); cur=conn.cursor()
    cur.execute("""
        SELECT c.nome,c.categoria_id,cat.nome,cat.usa_tiers,
               c.subcategoria_id,sub.nome,c.subsubcategoria_id,ss.nome
        FROM cartas c
        JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias sub ON sub.id=c.subcategoria_id
        LEFT JOIN subsubcategorias ss ON ss.id=c.subsubcategoria_id
        WHERE LOWER(TRIM(c.nome))=LOWER(TRIM(%s)) AND c.event_id IS NULL
        ORDER BY c.id ASC
    """,(nome,))
    rows=cur.fetchall(); cur.close(); conn.close()
    locais={}
    for nome_oficial,cat_id,cat_nome,usa_tiers,sub_id,sub_nome,ss_id,ss_nome in rows:
        chave=(cat_id,sub_id,ss_id)
        locais.setdefault(chave,{
            "nome":nome_oficial,"cat_id":cat_id,"cat_nome":cat_nome,"usa_tiers":usa_tiers,
            "sub_id":sub_id,"sub_nome":sub_nome,"subsub_id":ss_id,"subsub_nome":ss_nome,
        })
    if not locais:
        return None,None
    if len(locais)>1:
        return None,"ambiguous"
    return next(iter(locais.values())),None

async def _cmd_criar_carta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not tem_permissao(user.id, "cartas"):
        await msg.reply_text("⛔ Você não tem permissão para cadastrar cartas no Studio.")
        return
    imagem = msg.reply_to_message
    texto_original = " ".join(context.args or []).strip()
    # O + de SS+ pertence ao tier; só o + separado antes das hashtags é delimitador.
    first_tag = texto_original.find('#')
    command_part = texto_original if first_tag < 0 else texto_original[:first_tag].rstrip()
    tag_part = '' if first_tag < 0 else texto_original[first_tag:]
    if first_tag >= 0 and re.search(r"\s\+\s*$",command_part):
        command_part = re.sub(r"\s\+\s*$",'',command_part)
        tag_part = '+ '+tag_part
    try:
        tag_spec = parse_caption_tags(tag_part)
    except ValueError as exc:
        await msg.reply_text(str(exc))
        return
    texto_sem_tags = command_part.strip()
    tier = None
    partes_comma = [parte.strip() for parte in texto_sem_tags.split(",") if parte.strip()]
    somente_nome_existente = False
    if len(partes_comma) >= 2 and re.fullmatch(r"SS\+?|[1-6]", partes_comma[-1], flags=re.IGNORECASE):
        token = partes_comma[-1].upper()
        tier = 6 if token in ("SS", "SS+") else int(token)
        if len(partes_comma) == 2:
            texto = partes_comma[0]
            somente_nome_existente = True
        else:
            texto = " ".join([partes_comma[0], *partes_comma[1:-1]])
    else:
        texto = " ".join(texto_sem_tags.replace("/", " ").replace(">", " ").split())
        match_tier = re.search(r"(?:^|\s)(SS\+?|[1-6])\s*$", texto, flags=re.IGNORECASE)
        if match_tier:
            token = match_tier.group(1).upper()
            tier = 6 if token in ("SS", "SS+") else int(token)
            texto = texto[:match_tier.start()].strip()

    if somente_nome_existente:
        local, erro = _localizar_nome_existente_criar(texto)
    else:
        local, erro = _resolver_caminho_criar(texto)
    if erro == "ambiguous":
        await msg.reply_text("Esse nome de subcategoria existe em mais de um lugar. Informe também a categoria para eu identificar o caminho.")
        return
    if not local and erro is None:
        local, erro = _localizar_nome_existente_criar(texto)
        if erro == "ambiguous":
            await msg.reply_text("Esse nome existe em mais de uma categoria/subcategoria. Informe o caminho completo no comando para escolher onde cadastrar.")
            return
    if not local:
        await msg.reply_text(
            "Não encontrei esse nome no catálogo para deduzir a categoria. Para um nome novo, informe o caminho depois do nome, separado por vírgulas. Exemplo:\n"
            "<code>/criar Angel EDM, Música, Duos, 1 #Ug #FrostChildren</code>\n"
            "Também pode informar só a subcategoria/sub-subcategoria quando ela identificar um único caminho.",
            parse_mode="HTML",
        )
        return
    # Reaproveita a grafia oficial cadastrada; nomes novos mantêm exatamente o texto digitado.
    oficial, _ = _localizar_nome_existente_criar(local["nome"])
    if oficial:
        local["nome"] = oficial["nome"]
    local["usa_tiers"] = categoria_usa_tiers(local["cat_id"], local.get("sub_id"), local.get("subsub_id"), local["nome"])
    if local["usa_tiers"] and tier is None:
        await msg.reply_text("Essa categoria usa tiers. Termine o comando com um número de <b>1 a 6</b>; o tier SS+ é <b>6</b>.", parse_mode="HTML")
        return
    if not local["usa_tiers"]:
        if tier not in (None, 1):
            await msg.reply_text("Essa categoria é unitária; use o tier 1 ou omita o tier no comando.")
            return
        tier = 1

    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        SELECT id FROM cartas WHERE LOWER(TRIM(nome))=LOWER(TRIM(%s))
          AND categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s
          AND subsubcategoria_id IS NOT DISTINCT FROM %s AND event_id IS NULL
          AND (%s = FALSE OR tier=%s)
        LIMIT 1
    """, (local["nome"],local["cat_id"],local["sub_id"],local["subsub_id"],local["usa_tiers"],tier))
    duplicada = cur.fetchone()
    cur.close(); conn.close()
    if duplicada:
        await msg.reply_text(f"⚠️ <b>{esc(local['nome'])}</b> já tem essa carta/tier cadastrada nessa localização (#{duplicada[0]}).", parse_mode="HTML")
        return

    if not imagem or not (imagem.photo or imagem.animation or (imagem.document and (imagem.document.mime_type or '').startswith('image/'))):
        context.user_data.update(admin_id=user.id,nome_carta=local['nome'],cat_id=local['cat_id'],cat_nome=local['cat_nome'],
          sub_id=local['sub_id'],sub_nome=local['sub_nome'],subsub_id=local['subsub_id'],subsub_nome=local['subsub_nome'],
          event_id=None,cadastro_modo='auto',quick_auto=True,quick_create=False,quick_tag_spec=tag_spec,tier_escolhido=tier)
        return await _pedir_imagem(update,context,tier)
    if imagem.animation:
        raw_id, media_type = imagem.animation.file_id, "animation"
    elif imagem.photo:
        raw_id, media_type = imagem.photo[-1].file_id, "photo"
    else:
        raw_id, media_type = imagem.document.file_id, "photo"
    dados = {
        "admin_id": user.id, "nome_carta": local["nome"], "cat_id": local["cat_id"],
        "cat_nome": local["cat_nome"], "sub_id": local["sub_id"], "sub_nome": local["sub_nome"],
        "subsub_id": local["subsub_id"], "subsub_nome": local["subsub_nome"], "event_id": None,
        "raw_file_id": raw_id, "media_type": media_type, "cadastro_modo": "auto",
        "quick_auto": True, "tier_escolhido": tier, "quick_create": False, "quick_tag_spec": tag_spec,
    }
    context.user_data.update(dados)
    await _salvar_nova_carta(update, context, tier)

async def cmd_criar_carta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        await _cmd_criar_carta(update, context)
    except Exception:
        logging.exception("Falha no comando /criar")
        msg=update.effective_message
        if msg:
            await msg.reply_text("⚠️ Não consegui concluir o cadastro por causa de uma falha interna. Confira o catálogo antes de reenviar para evitar duplicar a carta.")

def montar_teclado_categorias():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias WHERE event_id IS NULL ORDER BY id ASC")
    cats = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for cid, cnome in cats:
        linha.append(InlineKeyboardButton(cnome, callback_data=f"wiz_cat|{cid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("➕ Criar nova categoria", callback_data="wiz_new_cat")])
    botoes.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    return InlineKeyboardMarkup(botoes)

def montar_teclado_subcategorias(cat_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY id ASC", (cat_id,))
    subs = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for sid, snome in subs:
        linha.append(InlineKeyboardButton(snome, callback_data=f"wiz_sub|{sid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("➕ Criar nova subcategoria", callback_data="wiz_new_sub")])
    botoes.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    return InlineKeyboardMarkup(botoes)

def montar_teclado_subsubcategorias(sub_id: int, sub_nome: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY id ASC", (sub_id,))
    subsubs = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for ssid, ssnome in subsubs:
        linha.append(InlineKeyboardButton(ssnome, callback_data=f"wiz_subsub|{ssid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("➕ Criar nova sub-subcategoria (grupo)", callback_data="wiz_new_subsub")])
    botoes.append([InlineKeyboardButton(f"➡️ Sem grupo (direto em {sub_nome})", callback_data="wiz_no_subsub")])
    botoes.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    return InlineKeyboardMarkup(botoes)

def montar_teclado_nomes(context: ContextTypes.DEFAULT_TYPE):
    cat_id = context.user_data["cat_id"]
    sub_id = context.user_data.get("sub_id")
    subsub_id = context.user_data.get("subsub_id")
    event_id = context.user_data.get("event_id")

    conn = get_db()
    cur = conn.cursor()
    if sub_id is None:
        cur.execute("""
            SELECT MIN(nome), COUNT(DISTINCT tier)
            FROM cartas
            WHERE categoria_id = %s AND subcategoria_id IS NULL AND event_id IS NOT DISTINCT FROM %s
            GROUP BY LOWER(nome)
            ORDER BY MIN(nome) ASC
        """, (cat_id, event_id))
    elif subsub_id is None:
        cur.execute("""
            SELECT MIN(nome), COUNT(DISTINCT tier)
            FROM cartas
            WHERE categoria_id = %s AND subcategoria_id = %s AND subsubcategoria_id IS NULL AND event_id IS NOT DISTINCT FROM %s
            GROUP BY LOWER(nome)
            ORDER BY MIN(nome) ASC
        """, (cat_id, sub_id, event_id))
    else:
        cur.execute("""
            SELECT MIN(nome), COUNT(DISTINCT tier)
            FROM cartas
            WHERE categoria_id = %s AND subcategoria_id = %s AND subsubcategoria_id = %s AND event_id IS NOT DISTINCT FROM %s
            GROUP BY LOWER(nome)
            ORDER BY MIN(nome) ASC
        """, (cat_id, sub_id, subsub_id, event_id))
    rows = cur.fetchall()
    cur.close()
    conn.close()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT LOWER(TRIM(nome)), disponivel FROM liberacoes_giro
        WHERE categoria_id = %s AND subcategoria_id IS NOT DISTINCT FROM %s
          AND subsubcategoria_id IS NOT DISTINCT FROM %s
          AND event_id IS NOT DISTINCT FROM %s
    """, (cat_id, sub_id, subsub_id, event_id))
    status_salvo = {row[0]: row[1] for row in cur.fetchall()}
    cur.close(); conn.close()

    context.user_data["nomes_lista"] = [r[0] for r in rows]

    botoes = []
    linha = []
    for idx, (nome_art, qtd_tiers) in enumerate(rows):
        usa_tiers = categoria_usa_tiers(cat_id, sub_id, subsub_id, nome_art, event_id)
        disponivel = status_salvo.get(nome_art.strip().lower())
        if disponivel is None:
            disponivel = event_id is not None or not usa_tiers or qtd_tiers >= 6
        estado = "🔓 disponível" if disponivel else "🔒 privado"
        detalhe = "evento" if event_id is not None else (f"{qtd_tiers}/6" if usa_tiers else "tier único")
        selo = f"{detalhe} · {estado}"
        linha.append(InlineKeyboardButton(f"{nome_art} ({selo})", callback_data=f"wiz_nome|{idx}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    botoes.append([InlineKeyboardButton("➕ Criar novo nome", callback_data="wiz_new_nome")])
    if sub_id is None:
        botoes.append([InlineKeyboardButton("📂 Criar subcategoria", callback_data="wiz_new_sub")])
    elif subsub_id is None:
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM subsubcategorias WHERE subcategoria_id=%s LIMIT 1", (sub_id,))
        tem_grupos = cur.fetchone() is not None
        cur.close()
        conn.close()
        if tem_grupos:
            botoes.append([InlineKeyboardButton("🏷️ Escolher um grupo", callback_data="wiz_choose_subsub")])
        botoes.append([InlineKeyboardButton("🏷️ Criar grupo", callback_data="wiz_new_subsub_from_nome")])
    botoes.append([InlineKeyboardButton("📂 Trocar categoria/subcategoria", callback_data="wiz_change_location")])
    botoes.append([InlineKeyboardButton("✅ Finalizar sessão", callback_data="wiz_finish")])
    return InlineKeyboardMarkup(botoes)

def _tiers_livres(context: ContextTypes.DEFAULT_TYPE, nome: str | None = None):
    """Tier IDs ainda não usados para este nome e localização."""
    nome = nome or context.user_data.get("nome_carta")
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """SELECT tier FROM cartas WHERE LOWER(nome)=LOWER(%s) AND event_id IS NULL
           AND categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s
           AND subsubcategoria_id IS NOT DISTINCT FROM %s""",
        (nome, context.user_data["cat_id"], context.user_data.get("sub_id"), context.user_data.get("subsub_id")),
    )
    usados = {row[0] for row in cur.fetchall()}
    cur.close(); conn.close()
    return [tier for tier in range(1, 7) if tier not in usados]

def _chave_conjunto_giro(cat_id: int, sub_id: int | None, subsub_id: int | None, event_id: int | None, nome: str) -> str:
    nome_normalizado = nome.strip().lower()
    return f"{cat_id}:{sub_id if sub_id is not None else '-'}:{subsub_id if subsub_id is not None else '-'}:{event_id if event_id is not None else '-'}:{nome_normalizado}"

def _estado_conjunto_giro(context: ContextTypes.DEFAULT_TYPE, nome: str | None = None) -> bool:
    nome = nome or context.user_data.get("nome_carta")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        SELECT disponivel FROM liberacoes_giro
        WHERE categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s
          AND subsubcategoria_id IS NOT DISTINCT FROM %s
          AND event_id IS NOT DISTINCT FROM %s
          AND LOWER(TRIM(nome))=LOWER(TRIM(%s))
        LIMIT 1
    """, (context.user_data["cat_id"], context.user_data.get("sub_id"), context.user_data.get("subsub_id"), context.user_data.get("event_id"), nome))
    row = cur.fetchone()
    cur.close(); conn.close()
    if row is not None:
        return bool(row[0])
    if context.user_data.get("event_id") or not _context_usa_tiers(context):
        return True
    return not _tiers_livres(context, nome)

def _registrar_estado_conjunto_giro(context: ContextTypes.DEFAULT_TYPE, nome: str, admin_id: int, disponivel: bool):
    cat_id = context.user_data["cat_id"]
    sub_id = context.user_data.get("sub_id")
    subsub_id = context.user_data.get("subsub_id")
    event_id = context.user_data.get("event_id")
    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        INSERT INTO liberacoes_giro
            (chave, categoria_id, subcategoria_id, subsubcategoria_id, event_id, nome, liberado_por, disponivel)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (chave) DO UPDATE SET liberado_por=EXCLUDED.liberado_por,
            disponivel=EXCLUDED.disponivel, atualizado_em=NOW()
    """, (_chave_conjunto_giro(cat_id, sub_id, subsub_id, event_id, nome), cat_id, sub_id, subsub_id, event_id, nome, admin_id, disponivel))
    conn.commit(); cur.close(); conn.close()

async def _mostrar_menu_privacidade(update: Update, context: ContextTypes.DEFAULT_TYPE, nome: str):
    context.user_data["nome_carta"] = nome
    disponivel = _estado_conjunto_giro(context, nome)
    acao = "Privar dos mixes" if disponivel else "Liberar nos mixes"
    status = "está disponível" if disponivel else "está privado"
    texto = f"🎴 <b>{esc(nome)}</b> {status} para os mixes.\n\nVocê pode alternar essa opção quando quiser."
    teclado = InlineKeyboardMarkup([
        [InlineKeyboardButton(("🔒 " if disponivel else "🔓 ") + acao, callback_data="wiz_mode|privacy")],
        [InlineKeyboardButton("⬅️ Voltar à lista", callback_data="wiz_mode|back")],
    ])
    if update.callback_query:
        await _edit_panel(update.callback_query, texto, reply_markup=teclado, parse_mode="HTML")
    else:
        await update.effective_message.reply_text(texto, reply_markup=teclado, parse_mode="HTML")
    return ST_TIER_MODE

async def _pedir_modo_ou_imagem(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Categorias tier único e cartas de evento pulam a escolha de tier."""
    msg = update.effective_message
    nome = context.user_data["nome_carta"]
    cat_id = context.user_data["cat_id"]
    if context.user_data.get("event_id") or not _context_usa_tiers(context):
        context.user_data["cadastro_modo"] = "unico"
        texto = (
            f"🎧 <b>{esc(nome)}</b>\n\nEnvie a <b>foto</b> ou <b>GIF</b> da carta.\n"
            "🏷️ Legenda: <code>#padrão + #exclusiva</code>. Já tem padrão? Use <code>+ #exclusiva</code>.\n"
            f"<i>(Fotos são padronizadas automaticamente em {LARGURA_CARTA}×{ALTURA_CARTA})</i>"
        )
        if update.callback_query:
            await _edit_panel(update.callback_query, texto, parse_mode="HTML")
        else:
            await msg.reply_text(texto, parse_mode="HTML")
        return ST_MIDIA

    livres = _tiers_livres(context)
    if not livres:
        await msg.reply_text(
            f"⚠️ <b>{esc(nome)}</b> já tem todos os seis tiers cadastrados.",
            reply_markup=montar_teclado_nomes(context), parse_mode="HTML",
        )
        return ST_NOME
    context.user_data["tiers_livres"] = livres
    qtd_cadastrados = 6 - len(livres)
    conjunto_disponivel = _estado_conjunto_giro(context, nome)
    botoes_modo = [
        [InlineKeyboardButton("⚡ Cadastro automático", callback_data="wiz_mode|auto")],
        [InlineKeyboardButton("🎚️ Escolher tier", callback_data="wiz_mode|manual")],
    ]
    if qtd_cadastrados > 0:
        texto_botao = "🔒 Privar dos mixes" if conjunto_disponivel else "🔓 Liberar nos mixes"
        botoes_modo.append([InlineKeyboardButton(texto_botao, callback_data="wiz_mode|privacy")])
    botoes_modo.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    teclado = InlineKeyboardMarkup([
        *botoes_modo,
    ])
    texto = (
        f"🎧 <b>{esc(nome)}</b> — escolha como cadastrar:\n\n"
        "⚡ <b>Automático:</b> envie as imagens em sequência; o bot usa cada próximo tier livre.\n"
        "🎚️ <b>Escolher tier:</b> selecione um tier agora para cadastrar só essa versão.\n\n"
        f"O conjunto tem {qtd_cadastrados}/6 tiers e {('está disponível' if conjunto_disponivel else 'está privado')} para os mixes.\n"
        "Conjuntos novos começam privados até completar os tiers; os que já existiam mantêm seu estado.\n"
        + "Envie <code>/cancel</code> a qualquer momento para parar."
    )
    if update.callback_query:
        await _edit_panel(update.callback_query, texto, reply_markup=teclado, parse_mode="HTML")
    else:
        await msg.reply_text(texto, reply_markup=teclado, parse_mode="HTML")
    return ST_TIER_MODE

async def _pedir_imagem(update: Update, context: ContextTypes.DEFAULT_TYPE, tier: int | None = None):
    nome = context.user_data["nome_carta"]
    tier_txt = f" · {obter_emoji_tier(tier)} <b>{TIERS_CONFIG[tier]['curto']}</b>" if tier is not None else ""
    conn_tags=get_db();cur_tags=conn_tags.cursor()
    try:
        defaults=default_tags(cur_tags,nome) or []
    finally:
        cur_tags.close();conn_tags.close()
    tags_hint="🏷️ Padrão: ("+esc(', '.join('#'+t for t in defaults) or 'nenhuma')+")\n"
    modo_txt = "\nEnvie <code>/cancel</code> para parar o cadastro automático." if context.user_data.get("cadastro_modo") == "auto" else ""
    texto = (
        f"🎧 <b>{esc(nome)}</b>{tier_txt}{modo_txt}\n\n{tags_hint}Envie a <b>foto</b> ou <b>GIF</b> da carta.\n"
        "🏷️ Legenda: <code>#padrão + #exclusiva</code>. Já tem padrão? Use <code>+ #exclusiva</code>.\n"
        f"<i>(Fotos são padronizadas automaticamente em {LARGURA_CARTA}×{ALTURA_CARTA})</i>"
    )
    if update.callback_query:
        await _edit_panel(update.callback_query, texto, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('↩️ Refazer foto anterior', callback_data='redofoto|start')]]))
    else:
        await update.effective_message.reply_text(texto, parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('↩️ Refazer foto anterior', callback_data='redofoto|start')]]))
    return ST_MIDIA

async def _wiz_start_common(update: Update, context: ContextTypes.DEFAULT_TYPE, event_id=None, event_name=None):
    if not tem_permissao(update.effective_user.id,"molduras_eventos" if event_id is not None else "cartas"):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["admin_id"] = update.effective_user.id
    context.user_data["event_id"] = context.user_data.get("event_context_id", event_id)
    if event_id is not None:
        context.user_data["event_context_id"] = event_id
        context.user_data["event_name"] = event_name or "evento"

    texto = "💿 <b>Nova Carta — Passo 1/5</b>\n\nEscolha a <b>categoria</b> ou crie uma nova:"
    markup = montar_teclado_categorias()

    if update.callback_query:
        await update.callback_query.answer()
        await _edit_panel(update.callback_query, texto, reply_markup=markup, parse_mode="HTML")
    else:
        await send_with_emoji_fallback(update.effective_message.reply_text,text=texto,reply_markup=markup,parse_mode="HTML")
    return ST_CAT

async def wiz_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if context.args:
        event_key=" ".join(context.args).strip()
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT id,nome FROM eventos WHERE LOWER(slug)=LOWER(%s) OR LOWER(nome)=LOWER(%s) ORDER BY id LIMIT 1",(event_key.lower().replace(" ","_"),event_key)); event=cur.fetchone(); cur.close(); conn.close()
        if event: return await _wiz_start_common(update,context,event[0],event[1])
    return await _wiz_start_common(update, context)

async def wiz_start_event(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if not q or not tem_permissao(q.from_user.id,"molduras_eventos"):
        if q: await q.answer("Apenas administradores podem cadastrar cartas de evento.",show_alert=True)
        return ConversationHandler.END
    event_id=int(q.data.split("|")[-1]); conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT nome FROM eventos WHERE id=%s",(event_id,)); row=cur.fetchone(); cur.close(); conn.close()
    if not row:
        await q.answer("Evento não encontrado.",show_alert=True); return ConversationHandler.END
    return await _wiz_start_common(update,context,event_id,row[0])

async def wiz_start_event_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not tem_permissao(update.effective_user.id,"molduras_eventos"): return ConversationHandler.END
    raw=update.effective_message.text or ""
    match=re.match(r"(?i)^\s*/addcarta[-_]([\w-]+)(?:@[\w]+)?(?:\s|$)",raw)
    slug=match.group(1).lower().replace("-","_") if match else " ".join(context.args).strip().lower().replace(" ","_")
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT id,nome FROM eventos WHERE LOWER(slug)=LOWER(%s) OR LOWER(nome)=LOWER(%s) ORDER BY id LIMIT 1",(slug,slug)); row=cur.fetchone(); cur.close(); conn.close()
    if not row:
        await update.effective_message.reply_text("Não encontrei esse evento. Abra /eventos e use o botão de cadastro de cartas."); return ConversationHandler.END
    return await _wiz_start_common(update,context,row[0],row[1])

async def wiz_start_add_tier(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if not tem_permissao(q.from_user.id,"cartas"): await q.answer("Você não tem permissão para editar cartas.",show_alert=True); return ConversationHandler.END
    carta_id=int(q.data.split("|")[-1]); conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT c.nome,c.categoria_id,cat.nome,c.subcategoria_id,sub.nome,c.subsubcategoria_id,subsub.nome,c.event_id FROM cartas c JOIN categorias cat ON cat.id=c.categoria_id LEFT JOIN subcategorias sub ON sub.id=c.subcategoria_id LEFT JOIN subsubcategorias subsub ON subsub.id=c.subsubcategoria_id WHERE c.id=%s",(carta_id,))
    row=cur.fetchone(); cur.close(); conn.close()
    if not row or row[7] is not None:
        await q.answer("Não é possível adicionar outro tier a essa carta.",show_alert=True); return ConversationHandler.END
    nome,cat_id,cat_nome,sub_id,sub_nome,subsub_id,subsub_nome,_=row
    if not categoria_usa_tiers(cat_id, sub_id, subsub_id, nome):
        await q.answer("Essa categoria está configurada com tier único.",show_alert=True); return ConversationHandler.END
    context.user_data.clear(); context.user_data.update({"admin_id":q.from_user.id,"nome_carta":nome,"cat_id":cat_id,"cat_nome":cat_nome,"sub_id":sub_id,"sub_nome":sub_nome,"subsub_id":subsub_id,"subsub_nome":subsub_nome,"event_id":None,"cadastro_modo":"manual"})
    livres = _tiers_livres(context, nome)
    if not livres:
        await q.answer("Esse nome já tem todos os tiers cadastrados.", show_alert=True)
        return ConversationHandler.END
    await q.answer()
    await q.message.reply_text(f"➕ Escolha o tier livre para <b>{esc(nome)}</b>; depois envie a imagem:", parse_mode="HTML")
    return await _mostrar_tiers_manuais(update, context)

async def wiz_escolher_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_CAT

    await query.answer()
    if query.data == "wiz_new_cat":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova categoria</b>:", parse_mode="HTML")
        return ST_NEW_CAT

    cat_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome, event_id FROM categorias WHERE id = %s", (cat_id,))
    cat_nome, event_id = cur.fetchone()
    if event_id is not None:
        cur.close(); conn.close()
        await query.answer("Selecione uma categoria normal do catálogo.",show_alert=True)
        return ST_CAT
    cur.execute("SELECT COUNT(*) FROM subcategorias WHERE categoria_id = %s", (cat_id,))
    tem_subs = cur.fetchone()[0] > 0
    cur.close()
    conn.close()

    context.user_data["cat_id"] = cat_id
    context.user_data["cat_nome"] = cat_nome
    context.user_data["event_id"] = context.user_data.get("event_context_id", event_id)
    context.user_data["sub_id"] = None
    context.user_data["sub_nome"] = None
    context.user_data["subsub_id"] = None
    context.user_data["subsub_nome"] = None

    if tem_subs:
        await _edit_panel(query,
            f"📂 <b>Categoria:</b> {esc(cat_nome)}\n\n"
            f"<b>Passo 2/5</b> — Escolha a <b>subcategoria</b> ou crie uma nova:",
            reply_markup=montar_teclado_subcategorias(cat_id),
            parse_mode="HTML"
        )
        return ST_SUB

    await _edit_panel(query,
        f"📂 <b>Categoria:</b> {esc(cat_nome)}\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_receber_nova_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ST_NEW_CAT

    nome_cat = update.message.text.strip()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias WHERE LOWER(nome) = LOWER(%s)", (nome_cat,))
    existente = cur.fetchone()
    if existente:
        cat_id, cat_oficial = existente
    else:
        cur.execute("INSERT INTO categorias (nome) VALUES (%s) RETURNING id", (nome_cat,))
        cat_id = cur.fetchone()[0]
        cat_oficial = nome_cat
        conn.commit()
    cur.close()
    conn.close()

    context.user_data["cat_id"] = cat_id
    context.user_data["cat_nome"] = cat_oficial
    context.user_data["sub_id"] = None
    context.user_data["sub_nome"] = None
    context.user_data["subsub_id"] = None
    context.user_data["subsub_nome"] = None

    await update.message.reply_text(
        f"✅ Categoria <b>{esc(cat_oficial)}</b> pronta.\n"
        "Digite o nome da primeira carta ou use os botões para criar uma subcategoria.",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_decidir_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_ASK_SUB_CHOICE

    await query.answer()
    if query.data == "wiz_sub_sim":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return ST_NEW_SUB

    await _edit_panel(query,
        f"📂 <b>Categoria:</b> {esc(context.user_data['cat_nome'])}\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_escolher_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_SUB

    await query.answer()
    if query.data == "wiz_new_sub":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return ST_NEW_SUB

    sub_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
    sub_nome = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM subsubcategorias WHERE subcategoria_id = %s", (sub_id,))
    tem_subsubs = cur.fetchone()[0] > 0
    cur.close()
    conn.close()

    context.user_data["sub_id"] = sub_id
    context.user_data["sub_nome"] = sub_nome
    context.user_data["subsub_id"] = None
    context.user_data["subsub_nome"] = None

    if tem_subsubs:
        await _edit_panel(query,
            f"📂 <b>{esc(context.user_data['cat_nome'])} • {esc(sub_nome)}</b>\n\n"
            "Envie o nome da carta para adicionar direto nesta subcategoria. "
            "Se precisar, você pode escolher um grupo pelos botões abaixo.",
            reply_markup=montar_teclado_nomes(context),
            parse_mode="HTML"
        )
        return ST_NOME

    await _edit_panel(query,
        f"📂 <b>{esc(context.user_data['cat_nome'])} • {esc(sub_nome)}</b>\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_receber_nova_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ST_NEW_SUB

    sub_nome = update.message.text.strip()
    cat_id = context.user_data["cat_id"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nome FROM subcategorias WHERE categoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (cat_id, sub_nome)
    )
    existente = cur.fetchone()
    if existente:
        sub_id, sub_oficial = existente
    else:
        cur.execute(
            "INSERT INTO subcategorias (categoria_id, nome) VALUES (%s, %s) RETURNING id",
            (cat_id, sub_nome)
        )
        sub_id = cur.fetchone()[0]
        sub_oficial = sub_nome
        conn.commit()
    cur.close()
    conn.close()

    context.user_data["sub_id"] = sub_id
    context.user_data["sub_nome"] = sub_oficial
    context.user_data["subsub_id"] = None
    context.user_data["subsub_nome"] = None

    await update.message.reply_text(
        f"✅ Subcategoria <b>{esc(sub_oficial)}</b> pronta.\n"
        "Digite o nome da primeira carta; grupos podem ser criados pelos botões abaixo.",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_decidir_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_ASK_SUBSUB_CHOICE

    await query.answer()
    if query.data == "wiz_subsub_sim":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova sub-subcategoria (grupo)</b>:", parse_mode="HTML")
        return ST_NEW_SUBSUB

    await _edit_panel(query,
        f"📂 <b>{esc(context.user_data['cat_nome'])} • {esc(context.user_data['sub_nome'])}</b>\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_escolher_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_SUBSUB

    await query.answer()
    if query.data == "wiz_new_subsub":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova sub-subcategoria (grupo)</b>:", parse_mode="HTML")
        return ST_NEW_SUBSUB

    if query.data == "wiz_no_subsub":
        context.user_data["subsub_id"] = None
        context.user_data["subsub_nome"] = None
        await _edit_panel(query,
            f"📂 <b>{esc(context.user_data['cat_nome'])} • {esc(context.user_data['sub_nome'])}</b>\n\n"
            "Escolha um nome existente ou envie o nome da carta por mensagem:",
            reply_markup=montar_teclado_nomes(context),
            parse_mode="HTML"
        )
        return ST_NOME

    subsub_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM subsubcategorias WHERE id = %s", (subsub_id,))
    subsub_nome = cur.fetchone()[0]
    cur.close()
    conn.close()

    context.user_data["subsub_id"] = subsub_id
    context.user_data["subsub_nome"] = subsub_nome

    await _edit_panel(query,
        f"📂 <b>{esc(context.user_data['cat_nome'])} • {esc(context.user_data['sub_nome'])} • {esc(subsub_nome)}</b>\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_receber_nova_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ST_NEW_SUBSUB

    subsub_nome = update.message.text.strip()
    sub_id = context.user_data["sub_id"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (sub_id, subsub_nome)
    )
    existente = cur.fetchone()
    if existente:
        subsub_id, subsub_oficial = existente
    else:
        cur.execute(
            "INSERT INTO subsubcategorias (subcategoria_id, nome) VALUES (%s, %s) RETURNING id",
            (sub_id, subsub_nome)
        )
        subsub_id = cur.fetchone()[0]
        subsub_oficial = subsub_nome
        conn.commit()
    cur.close()
    conn.close()

    context.user_data["subsub_id"] = subsub_id
    context.user_data["subsub_nome"] = subsub_oficial

    await update.message.reply_text(
        f"✅ Sub-subcategoria <b>{esc(subsub_oficial)}</b> pronta!\n\n"
        "Escolha um nome existente ou envie o nome da carta por mensagem:",
        reply_markup=montar_teclado_nomes(context),
        parse_mode="HTML"
    )
    return ST_NOME

async def wiz_escolher_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_NOME

    if query.data == "wiz_change_location":
        await query.answer()
        context.user_data["sub_id"] = None
        context.user_data["sub_nome"] = None
        context.user_data["subsub_id"] = None
        context.user_data["subsub_nome"] = None
        await _edit_panel(query,
            "📂 Escolha a nova categoria para continuar o cadastro:",
            reply_markup=montar_teclado_categorias(),
        )
        return ST_CAT

    if query.data == "wiz_choose_subsub":
        sub_id = context.user_data.get("sub_id")
        if sub_id is None:
            await query.answer("Escolha uma subcategoria antes de selecionar um grupo.", show_alert=True)
            return ST_NOME
        await query.answer()
        await _edit_panel(query,
            "🏷️ Escolha o grupo para cadastrar a carta:",
            reply_markup=montar_teclado_subsubcategorias(sub_id, context.user_data.get("sub_nome") or "subcategoria"),
        )
        return ST_SUBSUB

    if query.data == "wiz_new_sub":
        await query.answer()
        await _edit_panel(query, "✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return ST_NEW_SUB

    if query.data == "wiz_new_subsub_from_nome":
        await query.answer()
        await _edit_panel(query, "✏️ Digite o <b>nome da nova sub-subcategoria (grupo)</b>:", parse_mode="HTML")
        return ST_NEW_SUBSUB

    if query.data == "wiz_new_nome":
        await query.answer()
        await _edit_panel(query, "✏️ Digite o <b>nome do novo artista / integrante / personagem</b>:", parse_mode="HTML")
        return ST_NEW_NOME

    idx = int(query.data.split("|")[1])
    nomes_lista = context.user_data.get("nomes_lista", [])
    if idx >= len(nomes_lista):
        await query.answer("Lista expirada, tente novamente.", show_alert=True)
        return ST_NOME

    nome_escolhido = nomes_lista[idx]
    context.user_data['nome_carta'] = nome_escolhido

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(DISTINCT tier) FROM cartas
        WHERE LOWER(nome) = LOWER(%s) AND event_id IS NOT DISTINCT FROM %s AND categoria_id = %s
          AND subcategoria_id IS NOT DISTINCT FROM %s
          AND subsubcategoria_id IS NOT DISTINCT FROM %s
    """, (nome_escolhido, context.user_data.get("event_id"), context.user_data["cat_id"], context.user_data.get("sub_id"), context.user_data.get("subsub_id")))
    total_tiers = cur.fetchone()[0]
    modo_tiers = _context_usa_tiers(context)
    cur.close()
    conn.close()

    if (context.user_data.get("event_id") and total_tiers >= 1) or (modo_tiers and total_tiers >= 6) or (not modo_tiers and total_tiers >= 1):
        await query.answer()
        return await _mostrar_menu_privacidade(update, context, nome_escolhido)

    await query.answer()
    context.user_data["nome_carta"] = nome_escolhido
    return await _pedir_modo_ou_imagem(update, context)

async def wiz_receber_novo_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ST_NEW_NOME

    novo_nome = update.message.text.strip()
    if not novo_nome:
        await update.message.reply_text("Digite o nome da carta para continuar.")
        return ST_NOME

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT MIN(nome), COUNT(DISTINCT tier) FROM cartas
        WHERE LOWER(nome)=LOWER(%s) AND categoria_id=%s
          AND subcategoria_id IS NOT DISTINCT FROM %s
          AND subsubcategoria_id IS NOT DISTINCT FROM %s
          AND event_id IS NOT DISTINCT FROM %s
        GROUP BY LOWER(nome)
    """, (novo_nome,context.user_data["cat_id"],context.user_data.get("sub_id"),context.user_data.get("subsub_id"),context.user_data.get("event_id")))
    ja_existe = cur.fetchone()
    cur.close()
    conn.close()

    context.user_data['nome_carta'] = ja_existe[0] if ja_existe else novo_nome
    if ja_existe and (context.user_data.get("event_id") or not _context_usa_tiers(context) or ja_existe[1] >= 6):
        await update.message.reply_text(
            f"⚠️ <b>{esc(ja_existe[0])}</b> já está cadastrado nessa localização. "
            "Escolha outro nome ou troque a categoria/subcategoria:",
            reply_markup=montar_teclado_nomes(context),
            parse_mode="HTML"
        )
        return ST_NOME

    nome_canonico = ja_existe[0] if ja_existe else novo_nome
    context.user_data["nome_carta"] = nome_canonico
    await update.message.reply_text(f"🎧 <b>Nome:</b> {esc(nome_canonico)}", parse_mode="HTML")
    return await _pedir_modo_ou_imagem(update, context)

async def wiz_escolher_modo_tier(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro editor.", show_alert=True)
        return ST_TIER_MODE
    mode = query.data.split("|", 1)[1]
    nome = context.user_data.get("nome_carta")
    if mode == "back":
        await query.answer()
        await _edit_panel(query,
            "Escolha um nome para cadastrar ou gerenciar a disponibilidade nos mixes:",
            reply_markup=montar_teclado_nomes(context), parse_mode="HTML",
        )
        return ST_NOME
    if mode in ("privacy", "release"):
        atual = _estado_conjunto_giro(context, nome)
        novo_estado = True if mode == "release" else not atual
        _registrar_estado_conjunto_giro(context, nome, query.from_user.id, novo_estado)
        await query.answer("Disponível nos mixes." if novo_estado else "Privado nos mixes.")
        return await _mostrar_menu_privacidade(update, context, nome)

    livres = _tiers_livres(context)
    if not livres:
        await query.answer("Todos os tiers deste nome já foram cadastrados.", show_alert=True)
        return ST_NOME
    await query.answer()
    if mode == "auto":
        context.user_data["cadastro_modo"] = "auto"
        context.user_data["tier_escolhido"] = livres[0]
        context.user_data["tiers_livres"] = livres
        return await _pedir_imagem(update, context, livres[0])

    context.user_data["cadastro_modo"] = "manual"
    botoes = []
    for tier in livres:
        emoji = texto_limpo_botao(obter_emoji_tier(tier))
        botoes.append([tier_button("",tier,f"wiz_tier|{tier}",obter_emoji_tier(tier),obter_versao_textos_publicos())])
    botoes.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    await _edit_panel(query,
        f"🎚️ Escolha o tier para <b>{esc(context.user_data['nome_carta'])}</b>:",
        reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML",
    )
    return ST_TIER

async def wiz_receber_midia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ST_MIDIA

    msg = update.message
    caption = msg.caption or ""
    try:
        spec=parse_caption_tags(caption)
        quick=context.user_data.get('quick_tag_spec')
        if quick:
            if spec['defaults'] is None:spec['defaults']=quick['defaults']
            if not caption.strip():spec['extras']=quick['extras']
            context.user_data.pop('quick_tag_spec',None)
        context.user_data['photo_tag_spec']=spec
    except ValueError as exc:
        await msg.reply_text(str(exc))
        return ST_MIDIA
    if msg.animation:
        context.user_data["raw_file_id"] = msg.animation.file_id
        context.user_data["media_type"] = "animation"
    elif msg.photo:
        context.user_data["raw_file_id"] = msg.photo[-1].file_id
        context.user_data["media_type"] = "photo"
    elif msg.document and msg.document.mime_type and msg.document.mime_type.startswith("image/"):
        context.user_data["raw_file_id"] = msg.document.file_id
        context.user_data["media_type"] = "photo"
    else:
        await msg.reply_text("⚠️ Envie uma <b>foto</b> ou <b>GIF</b> válido.", parse_mode="HTML")
        return ST_MIDIA

    event_id = context.user_data.get("event_id")
    cat_id = context.user_data["cat_id"]
    nome_carta = context.user_data["nome_carta"]
    if event_id:
        conn=get_db(); cur=conn.cursor()
        cur.execute("SELECT id FROM cartas WHERE LOWER(nome)=LOWER(%s) AND event_id=%s AND categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s AND subsubcategoria_id IS NOT DISTINCT FROM %s LIMIT 1",(nome_carta,event_id,cat_id,context.user_data.get("sub_id"),context.user_data.get("subsub_id")))
        duplicate=cur.fetchone(); cur.close(); conn.close()
        if duplicate:
            await msg.reply_text(f"⚠️ Já existe uma carta <b>{esc(nome_carta)}</b> nessa categoria do evento (#{duplicate[0]}). Envie outro nome:", reply_markup=montar_teclado_nomes(context), parse_mode="HTML")
            return ST_NOME
        return await _salvar_nova_carta(update, context, 1)

    if not _context_usa_tiers(context):
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT id FROM cartas WHERE LOWER(nome)=LOWER(%s) AND event_id IS NULL AND categoria_id=%s AND subcategoria_id IS NOT DISTINCT FROM %s AND subsubcategoria_id IS NOT DISTINCT FROM %s LIMIT 1", (nome_carta,cat_id,context.user_data.get("sub_id"),context.user_data.get("subsub_id")))
        duplicate = cur.fetchone(); cur.close(); conn.close()
        if duplicate:
            await msg.reply_text(f"⚠️ <b>{esc(nome_carta)}</b> já possui uma carta nessa categoria (#{duplicate[0]}). Envie outro nome:", reply_markup=montar_teclado_nomes(context), parse_mode="HTML")
            return ST_NOME
        return await _salvar_nova_carta(update, context, 1)

    modo = context.user_data.get("cadastro_modo")
    if modo == "auto":
        tier = context.user_data.get("tier_escolhido")
        if tier not in _tiers_livres(context, nome_carta):
            await msg.reply_text("⚠️ Esse tier já foi preenchido. Vou selecionar o próximo tier livre.")
            livres = _tiers_livres(context, nome_carta)
            if not livres:
                await msg.reply_text("✅ Todos os tiers desse nome já foram cadastrados.", reply_markup=montar_teclado_nomes(context))
                return ST_NOME
            tier = livres[0]
            context.user_data["tier_escolhido"] = tier
        return await _salvar_nova_carta(update, context, tier)
    if modo == "manual":
        tier = context.user_data.get("tier_escolhido")
        if tier not in _tiers_livres(context, nome_carta):
            await msg.reply_text("⚠️ Esse tier não está mais livre. Escolha o tier novamente.")
            return await _mostrar_tiers_manuais(update, context)
        return await _salvar_nova_carta(update, context, tier)
    await msg.reply_text("⚠️ Escolha primeiro cadastro automático ou tier manual.")
    return await _pedir_modo_ou_imagem(update, context)

async def _mostrar_tiers_manuais(update: Update, context: ContextTypes.DEFAULT_TYPE):
    livres = _tiers_livres(context)
    botoes = [[tier_button("",t,f"wiz_tier|{t}",obter_emoji_tier(t),obter_versao_textos_publicos())] for t in livres]
    botoes.append([InlineKeyboardButton("❌ Cancelar", callback_data="wiz_cancel")])
    await update.effective_message.reply_text(
        f"🎚️ Escolha um tier livre para <b>{esc(context.user_data['nome_carta'])}</b>:",
        reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML",
    )
    return ST_TIER

async def wiz_escolher_tier(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ST_TIER

    if query.data.startswith("wiz_tier_lock"):
        await query.answer("Esse Tier já está cadastrado para esse nome! Escolha um tier livre.", show_alert=True)
        return ST_TIER

    tier = int(query.data.split("|")[1])
    tier = int(query.data.split("|")[1])
    livres = _tiers_livres(context)
    if tier not in livres:
        await query.answer("Esse tier já está cadastrado. Escolha outro.", show_alert=True)
        return await _mostrar_tiers_manuais(update, context)
    context.user_data["tier_escolhido"] = tier
    context.user_data["cadastro_modo"] = "manual"
    await query.answer()
    return await _pedir_imagem(update, context, tier)

async def _salvar_nova_carta(update: Update, context: ContextTypes.DEFAULT_TYPE, tier: int):
    msg = update.effective_message
    query = update.callback_query
    nome_carta = context.user_data["nome_carta"]
    cat_id = context.user_data["cat_id"]
    event_id = context.user_data.get("event_id")
    cat_nome = context.user_data["cat_nome"]
    sub_id = context.user_data.get("sub_id")
    sub_nome = context.user_data.get("sub_nome")
    subsub_id = context.user_data.get("subsub_id")
    subsub_nome = context.user_data.get("subsub_nome")
    raw_file_id = context.user_data["raw_file_id"]
    media_type = context.user_data["media_type"]

    if query:
        await query.answer("Gerando carta...")
        await query.edit_message_reply_markup(reply_markup=None)
    await msg.reply_text("⏳ Padronizando a carta e finalizando o cadastro...")

    if media_type == "photo":
        tg_file = await context.bot.get_file(raw_file_id)
        buf_in = io.BytesIO()
        await tg_file.download_to_memory(buf_in)
        if event_id:
            conn_frame = get_db(); cur_frame = conn_frame.cursor()
            cur_frame.execute("SELECT moldura_png FROM eventos WHERE id=%s", (event_id,)); moldura_evento = cur_frame.fetchone()
            cur_frame.close(); conn_frame.close()
            buf_out = await asyncio.to_thread(_compor_imagem_com_moldura, buf_in.getvalue(), moldura_evento[0] if moldura_evento else None)
        else:
            buf_out = await asyncio.to_thread(processar_imagem_carta, buf_in.getvalue(), tier)

        sent_msg = await msg.reply_photo(
            photo=buf_out,
            caption=f"🖼️ <i>Prévia final ({LARGURA_CARTA}×{ALTURA_CARTA})</i>",
            parse_mode="HTML"
        )
        final_file_id = sent_msg.photo[-1].file_id
    else:
        final_file_id = raw_file_id

    peso = TIERS_CONFIG[tier]["peso"]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO cartas (nome, categoria_id, subcategoria_id, subsubcategoria_id, tier, peso_drop, file_id, media_type, original_file_id, event_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id
    """, (nome_carta, cat_id, sub_id, subsub_id, tier, peso, final_file_id, media_type, raw_file_id, event_id))
    nova_id = cur.fetchone()[0]
    spec = context.user_data.get('quick_tag_spec') or context.user_data.get('photo_tag_spec') or {'defaults': None, 'extras': []}
    try:
        personalizadas, tags_usadas = apply_caption_tags(cur,nome_carta,nova_id,spec)
        defaults_next=default_tags(cur,nome_carta) or []
        remember_media(cur, context.user_data['admin_id'], nova_id)
        conn.commit()
    except ValueError as exc:
        conn.rollback()
        await msg.reply_text(str(exc)+"\nReenvie a foto com as tags corrigidas.")
        return ST_MIDIA
    finally:
        cur.close();conn.close()
    context.user_data.pop('photo_tag_spec',None)
    context.user_data.pop('quick_tag_spec',None)

    if context.user_data.get('pending_create'):
        return nova_id

    t_cfg = TIERS_CONFIG[tier]
    t_em = obter_emoji_tier(tier)
    cat_codigo, local_str = formatar_local_carta(cat_id, cat_nome, sub_id, sub_nome, subsub_id, subsub_nome)
    if event_id:
        linha_carta = f"🎉 <b>{nova_id}. {esc(nome_carta)}</b> • carta de {esc(context.user_data.get('event_name') or 'evento')}"
    elif _context_usa_tiers(context):
        linha_carta = f"{t_em} <b>{nova_id}. {esc(nome_carta)}.</b> <i>[{t_cfg['curto']}]</i>"
    else:
        linha_carta = f"🃏 <b>{nova_id}. {esc(nome_carta)}</b> • tier único"

    linha_carta += "\n🏷️ " + esc(", ".join("#" + tag for tag in tags_usadas) or "sem tags")
    linha_carta += " · padrão + adicionais desta carta" if personalizadas else " · padrão do nome"

    auto = context.user_data.get("cadastro_modo") == "auto" and not event_id
    if context.user_data.get("quick_create"):
        teclado_quick = InlineKeyboardMarkup([
            [InlineKeyboardButton('↩️ Refazer foto', callback_data='redofoto|start')],
            [InlineKeyboardButton("➕ Cadastrar outra", callback_data="studio_go|addcarta")],
            [InlineKeyboardButton("🛠️ Abrir Studio", callback_data="studio_menu")],
        ])
        await msg.reply_text(
            f"✅ <b>Carta cadastrada pelo atalho!</b>\n\n{linha_carta}\n💿 <b>{cat_codigo}. {local_str}</b>\n\n"
            + ("Adicionais exclusivos desta carta; o padrão do nome continua vinculado." if personalizadas else "Esta carta segue as tags padrão do nome."),
            reply_markup=teclado_quick, parse_mode="HTML",
        )
        return ConversationHandler.END
    teclado_nomes = montar_teclado_nomes(context)
    if auto:
        livres = _tiers_livres(context, nome_carta)
        if livres:
            proximo = livres[0]
            context.user_data["tier_escolhido"] = proximo
            context.user_data["tiers_livres"] = livres
            await msg.reply_text(
                f"✅ <b>Carta cadastrada!</b>\n\n{linha_carta}\n💿 <b>{cat_codigo}. {local_str}</b>\n\n"
                f"⚡ Envie a próxima imagem: {obter_emoji_tier(proximo)} <b>{esc(nome_carta)} · {TIERS_CONFIG[proximo]['curto']}</b>.\n"
                f"🏷️ Padrão da próxima carta: ({esc(', '.join('#'+t for t in defaults_next) or 'nenhuma')})\n"
                "Legenda: <code>#padrão + #exclusiva</code>. O adicional não passa para a próxima foto.\n"
                "Envie <code>/cancel</code> para parar ou /refazerfoto para substituir a imagem anterior.", parse_mode="HTML",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('↩️ Refazer foto anterior', callback_data='redofoto|start')]]),
            )
            for key in ("raw_file_id", "media_type"):
                context.user_data.pop(key, None)
            return ST_MIDIA
        context.user_data.pop("cadastro_modo", None)
        context.user_data.pop("tier_escolhido", None)
        await msg.reply_text(
            f"✅ <b>Cadastro automático concluído!</b> Todos os seis tiers de <b>{esc(nome_carta)}</b> foram cadastrados.\n\n"
            f"{linha_carta}\n💿 <b>{cat_codigo}. {local_str}</b>\n\nEscolha outro nome ou finalize a sessão:",
            reply_markup=teclado_nomes, parse_mode="HTML",
        )
    else:
        for key in ("cadastro_modo", "tier_escolhido", "tiers_livres"):
            context.user_data.pop(key, None)
        await msg.reply_text(
            f"✅ <b>Carta cadastrada com sucesso!</b>\n\n{linha_carta}\n💿 <b>{cat_codigo}. {local_str}</b>\n\n"
            "Escolha outro nome para continuar nesta localização ou finalize a sessão.",
            reply_markup=teclado_nomes, parse_mode="HTML",
        )
    context.user_data.pop("quick_auto",None)
    for key in ("nome_carta", "raw_file_id", "media_type"):
        context.user_data.pop(key, None)
    return ST_NOME

async def wiz_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teclado = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Nova carta", callback_data="studio_go|addcarta"), InlineKeyboardButton("🛠️ Painel Studio", callback_data="studio_menu")],
        [InlineKeyboardButton("✏️ Editar cartas", callback_data="studio_go|editcarta"), InlineKeyboardButton("📂 Categorias", callback_data="studio_go|categorias")],
    ])
    if update.callback_query:
        await update.callback_query.answer("Cancelado.")
        await _edit_panel(update.callback_query, "Cadastro cancelado. O que deseja fazer agora?", reply_markup=teclado)
    else:
        await update.message.reply_text("Cadastro cancelado. O que deseja fazer agora?", reply_markup=teclado)
    context.user_data.clear()
    return ConversationHandler.END

async def wiz_finish(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query:
        if query.from_user.id != context.user_data.get("admin_id"):
            await query.answer("Essa sessão pertence a outro editor.", show_alert=True)
            return ST_NOME
        await query.answer("Sessão encerrada.")
        await _edit_panel(query,
            "✅ Cadastro contínuo finalizado. Abra o Studio para iniciar outra tarefa.",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛠️ Abrir Studio", callback_data="studio_menu")]]),
        )
    context.user_data.clear()
    return ConversationHandler.END

# ==========================================
# ASSISTENTE INTERATIVO /editcarta (COM PAGINAÇÃO & 3 NÍVEIS)
# ==========================================
def _carregar_carta_dict(carta_id: int) -> dict | None:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nome, c.categoria_id, cat.nome, c.subcategoria_id, sub.nome,
               c.subsubcategoria_id, subsub.nome, c.tier, c.file_id, c.media_type, c.event_id, c.original_file_id
        FROM cartas c
        JOIN categorias cat ON c.categoria_id = cat.id
        LEFT JOIN subcategorias sub ON c.subcategoria_id = sub.id
        LEFT JOIN subsubcategorias subsub ON c.subsubcategoria_id = subsub.id
        WHERE c.id = %s
    """, (carta_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return None
    return {
        "id": row[0],
        "nome": row[1],
        "cat_id": row[2],
        "cat_nome": row[3],
        "sub_id": row[4],
        "sub_nome": row[5],
        "subsub_id": row[6],
        "subsub_nome": row[7],
        "tier": row[8],
        "file_id": row[9],
        "media_type": row[10],
        "event_id": row[11],
        "original_file_id": row[12],
    }

def _montar_lista_selecao_edicao(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM cartas")
    total = cur.fetchone()[0]

    total_paginas = max(1, (total + ED_PAGE_SIZE - 1) // ED_PAGE_SIZE)
    page = max(0, min(page, total_paginas - 1))
    offset = page * ED_PAGE_SIZE

    cur.execute(
        "SELECT id, nome, tier FROM cartas ORDER BY id DESC LIMIT %s OFFSET %s",
        (ED_PAGE_SIZE, offset)
    )
    cartas_pag = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for cid, cnome, ctier in cartas_pag:
        emoji = texto_limpo_botao(obter_emoji_tier(ctier))
        linha.append(tier_button(f"#{cid} {cnome}", ctier, f"ed_pick|{cid}", obter_emoji_tier(ctier), obter_versao_textos_publicos()))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)

    if total_paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"ed_page|{page - 1}"))
        nav.append(InlineKeyboardButton(f"📄 {page + 1}/{total_paginas}", callback_data="ed_noop"))
        if page + 1 < total_paginas:
            nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"ed_page|{page + 1}"))
        botoes.append(nav)

    botoes.append([InlineKeyboardButton("🔍 Pesquisar carta por nome", callback_data="ed_search")])
    botoes.append([InlineKeyboardButton("🛠️ Voltar ao Studio", callback_data="studio_menu")])

    texto = (
        f"🛠️ <b>Editar Carta</b> <i>(Página {page + 1}/{total_paginas} • {total} cartas)</i>\n\n"
        f"Escolha uma carta nos botões ou digite o <b>ID da carta</b>:"
    )
    return texto, InlineKeyboardMarkup(botoes)

def _montar_resultados_edicao(busca: str, page: int = 0):
    por_pagina = 10
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM cartas WHERE nome ILIKE %s", (f"%{busca}%",))
    total = cur.fetchone()[0]
    paginas = max(1, (total + por_pagina - 1) // por_pagina)
    page = max(0, min(page, paginas - 1))
    cur.execute("SELECT id, nome, tier FROM cartas WHERE nome ILIKE %s ORDER BY nome, tier, id LIMIT %s OFFSET %s", (f"%{busca}%", por_pagina, page * por_pagina))
    cartas = cur.fetchall()
    cur.close()
    conn.close()
    botoes = []
    linha = []
    for cid, nome, tier in cartas:
        linha.append(tier_button(f"#{cid} {nome[:28]}",tier,f"ed_pick|{cid}",obter_emoji_tier(tier),obter_versao_textos_publicos()))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    if paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"ed_searchpage|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{paginas}", callback_data="ed_noop"))
        if page + 1 < paginas:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"ed_searchpage|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("🔍 Nova pesquisa", callback_data="ed_search"), InlineKeyboardButton("🔙 Lista completa", callback_data="ed_back_list")])
    return f"Cartas encontradas para <b>{esc(busca)}</b> ({total}):", InlineKeyboardMarkup(botoes)

def _montar_menu_edicao(d: dict) -> tuple[str, InlineKeyboardMarkup]:
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT tags_personalizadas,tags_adicionais,tags_removidas FROM cartas WHERE id=%s", (d["id"],))
    row = cur.fetchone()
    modo_tags = "Lista própria desta carta" if row and row[0] else ("Padrão com exceções desta carta" if row and (row[1] or row[2]) else "Seguindo o padrão do nome")
    cur.execute("SELECT t.nome FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id WHERE ct.carta_id=%s ORDER BY t.nome", (d["id"],))
    tags_texto = ", ".join("#" + r[0] for r in cur.fetchall()) or "nenhuma"
    cur.close(); conn.close()
    usa_tiers = categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id"))
    tier_info = f"{obter_emoji_tier(d['tier'])} <b>Tier:</b> {TIERS_CONFIG[d['tier']]['nome']}\n" if usa_tiers else ""
    cat_codigo, local_str = formatar_local_carta(
        d["cat_id"], d["cat_nome"], d["sub_id"], d["sub_nome"], d.get("subsub_id"), d.get("subsub_nome")
    )
    midia_label = "GIF" if d["media_type"] == "animation" else f"Foto ({LARGURA_CARTA}×{ALTURA_CARTA})"

    texto = (
        f"🛠️ <b>Editando Carta #{d['id']}</b>\n\n"
        f"🃏 <b>Nome:</b> {esc(d['nome'])}\n"
        f"💿 <b>Categoria:</b> {cat_codigo}. {local_str}\n"
        f"{tier_info}"
        f"🖼️ <b>Mídia:</b> {midia_label}\n"
        f"🏷️ {esc(tags_texto)} · {modo_tags}\n\n"
        f"Escolha o que deseja alterar:"
    )

    botoes = [
        [InlineKeyboardButton("🏷️ Editar tags", callback_data="ed_tags"), InlineKeyboardButton("♻️ Restaurar tags padrão", callback_data="ed_tags_restore")],
        [InlineKeyboardButton("💎 Regra de tiers deste nome", callback_data=f"tiercfg|open|name|{d['id']}")],
        [
            InlineKeyboardButton("✏️ Nome", callback_data="ed_op|nome"),
            InlineKeyboardButton("📂 Categoria/Sub", callback_data="ed_op|cat"),
        ],
        [InlineKeyboardButton("🖼️ Foto / GIF", callback_data="ed_op|midia")]
        + ([InlineKeyboardButton("💎 Tier", callback_data="ed_op|tier")] if usa_tiers else []),
        [
            InlineKeyboardButton("✅ Salvar alterações", callback_data="ed_salvar"),
            InlineKeyboardButton("🔙 Lista de Cartas", callback_data="ed_back_list"),
        ],
        [InlineKeyboardButton("🗑️ Excluir esta carta", callback_data="ed_delete")],
        [InlineKeyboardButton("🗑️ Excluir nome e todas as cartas", callback_data=f"delnome|pick|{d['id']}")],
        [InlineKeyboardButton("🛠️ Voltar ao Studio", callback_data="studio_menu")],
        [
            InlineKeyboardButton("❌ Cancelar", callback_data="ed_cancel"),
        ],
    ]
    return texto, InlineKeyboardMarkup(botoes)

async def ed_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not tem_permissao(update.effective_user.id,"cartas"):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["admin_id"] = update.effective_user.id
    context.user_data["ed_page"] = 0

    if not update.callback_query and context.args:
        alvo_raw = context.args[0].replace("#", "").strip()
        if alvo_raw.isdigit():
            d = _carregar_carta_dict(int(alvo_raw))
            if not d:
                await update.effective_message.reply_text("Carta não encontrada com esse ID.")
                return ConversationHandler.END
            context.user_data["ed_carta"] = d
            texto, markup = _montar_menu_edicao(d)
            await _show_card(update.effective_message,d,texto,markup)
            return ED_MENU

    texto, markup = _montar_lista_selecao_edicao(0)
    if update.callback_query:
        await update.callback_query.answer()
        await _edit_panel(update.callback_query, texto, reply_markup=markup, parse_mode="HTML")
    else:
        await send_with_emoji_fallback(update.effective_message.reply_text,text=texto,reply_markup=markup,parse_mode="HTML")
    return ED_MENU

async def ed_receber_id_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_MENU

    if context.user_data.pop("ed_waiting_tags", False):
        d=context.user_data.get("ed_carta")
        if not d: return ED_MENU
        texto_tags = update.message.text.strip()
        try:
            values = [] if texto_tags.casefold() in {"limpar", "remover", "nenhuma", "sem tags"} else parse_tags(texto_tags)
        except ValueError as exc:
            context.user_data["ed_waiting_tags"] = True
            await update.message.reply_text(str(exc))
            return ED_MENU
        conn=get_db(); cur=conn.cursor()
        write_card_tags(cur, d["id"], values, True)
        conn.commit(); cur.close(); conn.close()
        texto,markup=_montar_menu_edicao(d)
        await _show_card(update.message,d,texto,markup)
        return ED_MENU

    alvo_raw = update.message.text.replace("#", "").strip()
    if not alvo_raw.isdigit():
        busca = alvo_raw.strip()
        if not busca:
            await update.message.reply_text("Digite o nome da carta que deseja localizar.")
            return ED_MENU
        context.user_data["ed_search_query"] = busca
        texto, markup = _montar_resultados_edicao(busca)
        await send_with_emoji_fallback(update.message.reply_text,text=texto,reply_markup=markup,parse_mode="HTML")
        return ED_MENU

    d = _carregar_carta_dict(int(alvo_raw))
    if not d:
        await update.message.reply_text("⚠️ Carta não encontrada. Tente outro ID:")
        return ED_MENU

    context.user_data["ed_carta"] = d
    texto, markup = _montar_menu_edicao(d)
    await _show_card(update.message,d,texto,markup)
    return ED_MENU

async def ed_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_MENU

    if query.data == "ed_noop":
        await query.answer()
        return ED_MENU

    if query.data == "ed_tags_restore":
        d = context.user_data.get("ed_carta")
        if not d:
            await query.answer("Escolha uma carta primeiro.", show_alert=True)
            return ED_MENU
        conn = get_db(); cur = conn.cursor()
        restore_card(cur, d["id"])
        conn.commit(); cur.close(); conn.close()
        context.user_data.pop("ed_waiting_tags", None)
        texto, markup = _montar_menu_edicao(d)
        await query.answer("Esta carta voltou a seguir as tags padrão.", show_alert=True)
        await _edit_panel(query, texto, reply_markup=markup, parse_mode="HTML")
        return ED_MENU

    if query.data == "ed_tags":
        d=context.user_data.get("ed_carta")
        if not d:
            await query.answer("Escolha uma carta primeiro.",show_alert=True); return ED_MENU
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT t.nome FROM tags t JOIN carta_tags ct ON ct.tag_id=t.id WHERE ct.carta_id=%s ORDER BY t.nome",(d["id"],)); current=", ".join(x[0] for x in cur.fetchall()); cur.close(); conn.close()
        context.user_data["ed_waiting_tags"]=True
        await query.answer(); await _edit_panel(query, f"Tags desta carta: {esc(current) if current else 'nenhuma'}\nEnvie até 3 tags separadas por vírgula ou com #. A lista substitui apenas as tags deste ID. Digite <code>limpar</code> para deixar esta carta sem tags.", parse_mode="HTML", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Voltar", callback_data="ed_pick|" + str(d['id']))]]))
        return ED_MENU

    if query.data == "studio_menu":
        teclado = InlineKeyboardMarkup([
            [InlineKeyboardButton("➕ Nova carta", callback_data="studio_go|addcarta"), InlineKeyboardButton("✏️ Editar cartas", callback_data="studio_go|editcarta")],
            [InlineKeyboardButton("📂 Categorias & grupos", callback_data="studio_go|categorias"), InlineKeyboardButton("📝 Textos públicos", callback_data="studio_go|textos")],
            [InlineKeyboardButton("📚 Catálogo", callback_data="studio_go|catalogo"), InlineKeyboardButton("📦 Mover artista", callback_data="studio_go|moverartista")],
        ])
        await query.answer()
        await _leave_panel(query, "🛠️ <b>Ecco-Mix Studio</b>\n\nEscolha o que deseja fazer:", reply_markup=teclado, parse_mode="HTML")
        context.user_data.clear()
        return ConversationHandler.END

    if query.data.startswith("ed_page|"):
        nova_pag = int(query.data.split("|")[1])
        context.user_data["ed_page"] = nova_pag
        await query.answer()
        texto, markup = _montar_lista_selecao_edicao(nova_pag)
        await _leave_panel(query, texto, reply_markup=markup, parse_mode="HTML")
        return ED_MENU

    if query.data == "ed_back_list":
        await query.answer()
        pag = context.user_data.get("ed_page", 0)
        texto, markup = _montar_lista_selecao_edicao(pag)
        await _leave_panel(query, texto, reply_markup=markup, parse_mode="HTML")
        return ED_MENU

    if query.data == "ed_search":
        await query.answer()
        await _leave_panel(query, "Digite o nome completo ou um trecho do nome da carta:")
        return ED_MENU

    if query.data.startswith("ed_searchpage|"):
        page = int(query.data.split("|")[1])
        busca = context.user_data.get("ed_search_query", "")
        texto, markup = _montar_resultados_edicao(busca, page)
        await query.answer()
        await _leave_panel(query, texto, reply_markup=markup, parse_mode="HTML")
        return ED_MENU

    if query.data.startswith("ed_pick|"):
        context.user_data.pop("ed_waiting_tags", None)
        cid = int(query.data.split("|")[1])
        d = _carregar_carta_dict(cid)
        if not d:
            await query.answer("Carta não encontrada.", show_alert=True)
            return ED_MENU
        await query.answer()
        context.user_data["ed_carta"] = d
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    if query.data == "ed_delete":
        d = context.user_data.get("ed_carta")
        if not d:
            await query.answer("Escolha uma carta primeiro.", show_alert=True)
            return ED_MENU
        teclado = InlineKeyboardMarkup([
            [InlineKeyboardButton("🗑️ Confirmar exclusão", callback_data="ed_delete_confirm"), InlineKeyboardButton("Cancelar", callback_data="ed_delete_cancel")],
        ])
        await query.answer()
        await _edit_panel(query, f"Excluir permanentemente <b>#{d['id']} {esc(d['nome'])}</b>? A carta também será removida das coleções e wishlists.", reply_markup=teclado, parse_mode="HTML")
        return ED_MENU

    if query.data == "ed_delete_cancel":
        d = context.user_data.get("ed_carta")
        await query.answer("Exclusão cancelada.")
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    if query.data == "ed_delete_confirm":
        d = context.user_data.get("ed_carta")
        conn = get_db()
        cur = conn.cursor()
        cur.execute("DELETE FROM trocas WHERE status = 'pendente' AND (carta_oferecida_id = %s OR carta_pedida_id = %s)", (d["id"], d["id"]))
        cur.execute("DELETE FROM cartas WHERE id = %s", (d["id"],))
        conn.commit()
        cur.close()
        conn.close()
        context.user_data.pop("ed_carta", None)
        texto, markup = _montar_lista_selecao_edicao(context.user_data.get("ed_page", 0))
        await query.answer("Carta excluída.")
        await _edit_panel(query, "Carta excluída.\n\n" + texto, reply_markup=markup, parse_mode="HTML")
        return ED_MENU

    d = context.user_data.get("ed_carta")
    if not d:
        await query.answer("Sessão expirada. Use /editcarta novamente.", show_alert=True)
        return ConversationHandler.END

    if query.data == "ed_salvar":
        conn = get_db()
        cur = conn.cursor()
        if not categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id")):
            d["tier"] = 1
        cur.execute("SELECT id FROM cartas WHERE LOWER(nome) = LOWER(%s) AND categoria_id = %s AND tier = %s AND id != %s", (d["nome"], d["cat_id"], d["tier"], d["id"]))
        conflito = cur.fetchone()
        if conflito:
            cur.close()
            conn.close()
            await query.answer(f"Já existe outra carta de {d['nome']} no Tier {d['tier']} (#{conflito[0]})!", show_alert=True)
            return ED_MENU

        peso = TIERS_CONFIG[d["tier"]]["peso"]
        cur.execute("""
            UPDATE cartas
            SET nome = %s, categoria_id = %s, subcategoria_id = %s, subsubcategoria_id = %s,
                tier = %s, peso_drop = %s, file_id = %s, media_type = %s
            WHERE id = %s
        """, (d["nome"], d["cat_id"], d["sub_id"], d.get("subsub_id"), d["tier"], peso, d["file_id"], d["media_type"], d["id"]))
        conn.commit()
        cur.close()
        conn.close()

        conn_last = get_db(); cur_last = conn_last.cursor()
        remember_media(cur_last, query.from_user.id, d["id"])
        conn_last.commit(); cur_last.close(); conn_last.close()
        await query.answer("Salvo!")
        t_cfg = TIERS_CONFIG[d["tier"]]
        t_em = obter_emoji_tier(d["tier"])
        cat_codigo, local_str = formatar_local_carta(
            d["cat_id"], d["cat_nome"], d["sub_id"], d["sub_nome"], d.get("subsub_id"), d.get("subsub_nome")
        )
        linha_carta = (
            f"{t_em} <b>{d['id']}. {esc(d['nome'])}.</b> <i>[{t_cfg['curto']}]</i>"
            if categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id"))
            else f"🃏 <b>{d['id']}. {esc(d['nome'])}</b> • tier único"
        )
        await _leave_panel(query,
            f"✅ <b>Carta #{d['id']} atualizada!</b>\n\n"
            f"{linha_carta}\n"
            f"💿 <b>{cat_codigo}. {local_str}</b>\n\nO que deseja fazer agora?",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("✏️ Editar outra carta", callback_data="studio_go|editcarta")],
                [InlineKeyboardButton("🛠️ Voltar ao Studio", callback_data="studio_menu")],
            ]),
            parse_mode="HTML"
        )
        context.user_data.clear()
        return ConversationHandler.END

    _, op = query.data.split("|")
    await query.answer()

    if op == "nome":
        await _edit_panel(query,
            f"✏️ Nome atual: <b>{esc(d['nome'])}</b>\n\nDigite o <b>novo nome</b> da carta:",
            parse_mode="HTML"
        )
        return ED_NOME

    if op == "cat":
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT id, nome FROM categorias ORDER BY id ASC")
        cats = cur.fetchall()
        cur.close()
        conn.close()

        botoes = []
        linha = []
        for cid, cnome in cats:
            linha.append(InlineKeyboardButton(cnome, callback_data=f"ed_cat|{cid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        botoes.append([InlineKeyboardButton("➕ Criar nova categoria", callback_data="ed_new_cat")])
        botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="ed_voltar")])

        await _edit_panel(query,
            "📂 Escolha a <b>nova categoria</b> ou crie uma:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return ED_CAT

    if op == "midia":
        await _edit_panel(query,
            f"🖼️ Envie a <b>nova foto</b> (padronizada em {LARGURA_CARTA}×{ALTURA_CARTA}) ou <b>novo GIF</b> para a carta <b>#{d['id']}</b>:",
            parse_mode="HTML"
        )
        return ED_MIDIA

    if op == "tier":
        if not categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id")):
            return ED_MENU
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT tier FROM cartas WHERE LOWER(nome) = LOWER(%s) AND categoria_id = %s AND id != %s", (d["nome"], d["cat_id"], d["id"]))
        ocupados = {r[0] for r in cur.fetchall()}
        cur.close()
        conn.close()

        botoes = []
        tiers_disponiveis = range(1, 7) if categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id")) else range(1, 2)
        for t in tiers_disponiveis:
            t_cfg = TIERS_CONFIG[t]
            em_btn = texto_limpo_botao(obter_emoji_tier(t))
            if t in ocupados:
                botoes.append([InlineKeyboardButton(f"⛔ {t_cfg['nome']} (Já existe)", callback_data=f"ed_tlock|{t}")])
            else:
                marca = " (Atual)" if t == d["tier"] else ""
                botoes.append([tier_button(marca.strip(),t,f"ed_tier|{t}",obter_emoji_tier(t),obter_versao_textos_publicos())])
        botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="ed_voltar")])

        await _edit_panel(query,
            f"💎 Escolha o novo <b>Tier</b> para <b>{esc(d['nome'])}</b>:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return ED_TIER

    return ED_MENU

async def ed_receber_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_NOME

    novo_nome = update.message.text.strip()
    if not novo_nome:
        await update.message.reply_text("⚠️ Digite um nome válido.")
        return ED_NOME

    d = context.user_data["ed_carta"]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id FROM cartas WHERE LOWER(nome) = LOWER(%s) AND categoria_id = %s AND tier = %s AND id != %s", (novo_nome, d["cat_id"], d["tier"], d["id"]))
    conflito = cur.fetchone()
    cur.close()
    conn.close()

    if conflito:
        await update.message.reply_text(
            f"⚠️ Já existe outra carta de <b>{esc(novo_nome)}</b> no Tier {d['tier']} (<code>#{conflito[0]}</code>).\n"
            f"Digite outro nome:",
            parse_mode="HTML"
        )
        return ED_NOME

    d["nome"] = novo_nome
    texto, markup = _montar_menu_edicao(d)
    await _show_card(update.message,d,texto,markup)
    return ED_MENU

async def ed_escolher_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_CAT

    d = context.user_data["ed_carta"]
    await query.answer()

    if query.data == "ed_voltar":
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    if query.data == "ed_new_cat":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova categoria</b>:", parse_mode="HTML")
        return ED_NEW_CAT

    cat_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
    cat_nome = cur.fetchone()[0]
    cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY id ASC", (cat_id,))
    subs = cur.fetchall()
    cur.close()
    conn.close()

    d["cat_id"] = cat_id
    d["cat_nome"] = cat_nome

    if subs:
        botoes = []
        linha = []
        for sid, snome in subs:
            linha.append(InlineKeyboardButton(snome, callback_data=f"ed_sub|{sid}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        botoes.append([InlineKeyboardButton("➕ Criar nova subcategoria", callback_data="ed_new_sub")])
        botoes.append([InlineKeyboardButton("➖ Sem subcategoria", callback_data="ed_sem_sub")])

        await _edit_panel(query,
            f"📂 Categoria: <b>{esc(cat_nome)}</b>\nEscolha a <b>subcategoria</b>:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML"
        )
        return ED_SUB

    d["sub_id"] = None
    d["sub_nome"] = None
    d["subsub_id"] = None
    d["subsub_nome"] = None
    texto, markup = _montar_menu_edicao(d)
    await _show_card(query,d,texto,markup)
    return ED_MENU

async def ed_receber_nova_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_NEW_CAT

    nome_cat = update.message.text.strip()
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias WHERE LOWER(nome) = LOWER(%s)", (nome_cat,))
    existente = cur.fetchone()
    if existente:
        cat_id, cat_oficial = existente
    else:
        cur.execute("INSERT INTO categorias (nome) VALUES (%s) RETURNING id", (nome_cat,))
        cat_id = cur.fetchone()[0]
        cat_oficial = nome_cat
        conn.commit()
    cur.close()
    conn.close()

    d = context.user_data["ed_carta"]
    d["cat_id"] = cat_id
    d["cat_nome"] = cat_oficial

    botoes = [
        [InlineKeyboardButton("➕ Criar subcategoria", callback_data="ed_sub_sim")],
        [InlineKeyboardButton("➡️ Sem subcategoria", callback_data="ed_sub_nao")],
    ]
    await update.message.reply_text(
        f"✅ Categoria <b>{esc(cat_oficial)}</b> selecionada. Vai ter subcategoria?",
        reply_markup=InlineKeyboardMarkup(botoes),
        parse_mode="HTML"
    )
    return ED_ASK_SUB

async def ed_decidir_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_ASK_SUB

    await query.answer()
    if query.data == "ed_sub_sim":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return ED_NEW_SUB

    d = context.user_data["ed_carta"]
    d["sub_id"] = None
    d["sub_nome"] = None
    d["subsub_id"] = None
    d["subsub_nome"] = None
    texto, markup = _montar_menu_edicao(d)
    await _show_card(query,d,texto,markup)
    return ED_MENU

async def ed_escolher_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_SUB

    d = context.user_data["ed_carta"]
    await query.answer()

    if query.data == "ed_new_sub":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova subcategoria</b>:", parse_mode="HTML")
        return ED_NEW_SUB

    if query.data == "ed_sem_sub":
        d["sub_id"] = None
        d["sub_nome"] = None
        d["subsub_id"] = None
        d["subsub_nome"] = None
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    sub_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM subcategorias WHERE id = %s", (sub_id,))
    sub_nome = cur.fetchone()[0]
    cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY id ASC", (sub_id,))
    subsubs = cur.fetchall()
    cur.close()
    conn.close()

    d["sub_id"] = sub_id
    d["sub_nome"] = sub_nome

    botoes = []
    linha = []
    for ssid, ssnome in subsubs:
        linha.append(InlineKeyboardButton(ssnome, callback_data=f"ed_subsub|{ssid}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    botoes.append([InlineKeyboardButton("➕ Criar sub-subcategoria (grupo)", callback_data="ed_new_subsub")])
    botoes.append([InlineKeyboardButton("➖ Sem sub-subcategoria", callback_data="ed_sem_subsub")])

    await _edit_panel(query,
        f"📂 Subcategoria: <b>{esc(sub_nome)}</b>\nEscolha a <b>sub-subcategoria (grupo)</b> ou deixe sem:",
        reply_markup=InlineKeyboardMarkup(botoes),
        parse_mode="HTML"
    )
    return ED_SUBSUB

async def ed_receber_nova_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_NEW_SUB

    sub_nome = update.message.text.strip()
    d = context.user_data["ed_carta"]
    cat_id = d["cat_id"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nome FROM subcategorias WHERE categoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (cat_id, sub_nome)
    )
    existente = cur.fetchone()
    if existente:
        sub_id, sub_oficial = existente
    else:
        cur.execute(
            "INSERT INTO subcategorias (categoria_id, nome) VALUES (%s, %s) RETURNING id",
            (cat_id, sub_nome)
        )
        sub_id = cur.fetchone()[0]
        sub_oficial = sub_nome
        conn.commit()
    cur.close()
    conn.close()

    d["sub_id"] = sub_id
    d["sub_nome"] = sub_oficial
    d["subsub_id"] = None
    d["subsub_nome"] = None

    botoes = [
        [InlineKeyboardButton("➕ Criar sub-subcategoria (grupo)", callback_data="ed_subsub_sim")],
        [InlineKeyboardButton("➡️ Sem sub-subcategoria", callback_data="ed_subsub_nao")],
    ]
    await update.message.reply_text(
        f"✅ Subcategoria <b>{esc(sub_oficial)}</b> selecionada. Vai ter sub-subcategoria (grupo)?",
        reply_markup=InlineKeyboardMarkup(botoes),
        parse_mode="HTML"
    )
    return ED_ASK_SUBSUB

async def ed_decidir_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_ASK_SUBSUB

    await query.answer()
    if query.data == "ed_subsub_sim":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova sub-subcategoria (grupo)</b>:", parse_mode="HTML")
        return ED_NEW_SUBSUB

    d = context.user_data["ed_carta"]
    d["subsub_id"] = None
    d["subsub_nome"] = None
    texto, markup = _montar_menu_edicao(d)
    await _show_card(query,d,texto,markup)
    return ED_MENU

async def ed_escolher_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_SUBSUB

    d = context.user_data["ed_carta"]
    await query.answer()

    if query.data == "ed_new_subsub":
        await _edit_panel(query, "✏️ Digite o <b>nome da nova sub-subcategoria (grupo)</b>:", parse_mode="HTML")
        return ED_NEW_SUBSUB

    if query.data == "ed_sem_subsub":
        d["subsub_id"] = None
        d["subsub_nome"] = None
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    subsub_id = int(query.data.split("|")[1])
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT nome FROM subsubcategorias WHERE id = %s", (subsub_id,))
    subsub_nome = cur.fetchone()[0]
    cur.close()
    conn.close()

    d["subsub_id"] = subsub_id
    d["subsub_nome"] = subsub_nome
    texto, markup = _montar_menu_edicao(d)
    await _show_card(query,d,texto,markup)
    return ED_MENU

async def ed_receber_nova_subsub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_NEW_SUBSUB

    subsub_nome = update.message.text.strip()
    d = context.user_data["ed_carta"]
    sub_id = d["sub_id"]

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s AND LOWER(nome) = LOWER(%s)",
        (sub_id, subsub_nome)
    )
    existente = cur.fetchone()
    if existente:
        subsub_id, subsub_oficial = existente
    else:
        cur.execute(
            "INSERT INTO subsubcategorias (subcategoria_id, nome) VALUES (%s, %s) RETURNING id",
            (sub_id, subsub_nome)
        )
        subsub_id = cur.fetchone()[0]
        subsub_oficial = subsub_nome
        conn.commit()
    cur.close()
    conn.close()

    d["subsub_id"] = subsub_id
    d["subsub_nome"] = subsub_oficial
    texto, markup = _montar_menu_edicao(d)
    await _show_card(update.message,d,texto,markup)
    return ED_MENU

async def ed_receber_midia(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return ED_MIDIA
    from handlers.redo_photo import save_media
    d = context.user_data["ed_carta"]
    data = await save_media(update.message, context.bot, update.effective_user.id, d["id"])
    if not data:
        await update.message.reply_text("Envie uma foto ou GIF válido.")
        return ED_MIDIA
    d.update(data)
    texto, markup = _montar_menu_edicao(d)
    await _show_card(update.message,d,texto,markup)
    return ED_MENU

async def ed_escolher_tier(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ED_TIER

    if query.data.startswith("ed_tlock"):
        await query.answer("Esse Tier já existe para esse nome!", show_alert=True)
        return ED_TIER

    d = context.user_data["ed_carta"]
    await query.answer()

    if query.data == "ed_voltar":
        texto, markup = _montar_menu_edicao(d)
        await _show_card(query,d,texto,markup)
        return ED_MENU

    novo_tier = int(query.data.split("|")[1])
    if not categoria_usa_tiers(d["cat_id"], d.get("sub_id"), d.get("subsub_id"), d["nome"], d.get("event_id")) and novo_tier != 1:
        await query.answer("Essa categoria usa tier único.", show_alert=True)
        return ED_TIER
    d["tier"] = novo_tier
    texto, markup = _montar_menu_edicao(d)
    await _show_card(query,d,texto,markup)
    return ED_MENU

async def ed_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    teclado = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Editar cartas", callback_data="studio_go|editcarta"), InlineKeyboardButton("➕ Nova carta", callback_data="studio_go|addcarta")],
        [InlineKeyboardButton("🛠️ Painel Studio", callback_data="studio_menu")],
    ])
    if update.callback_query:
        await update.callback_query.answer("Cancelado.")
        await _leave_panel(update.callback_query, "Edição cancelada. O que deseja fazer agora?", reply_markup=teclado)
    else:
        await update.message.reply_text("Edição cancelada. O que deseja fazer agora?", reply_markup=teclado)
    context.user_data.clear()
    return ConversationHandler.END

# ==========================================
# GERENCIADOR INTERATIVO DE CATEGORIAS (/categorias — 3 NÍVEIS)
# ==========================================
