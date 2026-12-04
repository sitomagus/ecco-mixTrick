"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["_area_texto_publico", "_montar_home_textos", "_montar_resultados_busca_textos", "_montar_view_texto", "_montar_view_start_media", "_montar_view_tiers_emojis", "txmgr_start", "txmgr_selecionar_texto", "txmgr_callback", "txmgr_receber_texto", "txmgr_receber_start_media", "txmgr_receber_tier_emoji", "txmgr_cancel"]

def _area_texto_publico(chave: str) -> str:
    if chave.startswith("musica_"): return "/musica · Spotify · Last.fm"
    if chave.startswith("studio_"): return "Studio"
    if chave.startswith("perfil_"): return "/perfil"
    if chave.startswith("casamento_divor") or chave == "casamento_sem_ativo": return "/divorciar"
    if chave.startswith("casamento_"): return "/casar"
    if chave == "start_texto": return "/start"
    if chave == "canal_obrigatorio_prompt": return "/start"
    if chave == "comandos_texto": return "/comandos"
    if chave.startswith("info_"): return "/info"
    if chave.startswith("cadastro_apelido_"): return "/start · /apelido"
    if chave == "colecao_texto": return "/colecao · álbum de tag"
    if chave.startswith("vitrine_"): return "/vitrine · cativeiro"
    if chave == "carta_texto": return "/carta · catálogo"
    if chave.startswith("giro") or chave in ("menu_girar","sem_giros"): return "/mixar"
    if chave.startswith("troca_"): return "/trocar"
    if chave.startswith("doacao_"): return "/doar"
    if chave.startswith("loja_"): return "/loja"
    if chave.startswith("wishlist_"): return "/wishlist"
    return "Público"

def _montar_home_textos(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    modo = obter_versao_textos_publicos()
    nome_modo = "🌱 Básica (emojis padrão)" if modo == "basico" else "✨ Premium (emojis personalizados)"
    texto = (
        "📝 <b>Editor de mensagens</b>\n\n"
        "Digite o comando ou assunto que quer editar. Ex.: <code>/mixar</code>, <code>casamento</code>, "
        "<code>wishlist</code> ou <code>/info</code>.\n\n"
        "Vou mostrar as mensagens correspondentes em botões. Toque em uma para editar.\n\n"
        f"Versão pública ativa: <b>{nome_modo}</b>"
    )
    botoes = [
        [
            InlineKeyboardButton("✨ Ativar Premium", callback_data="txmgr|mode|premium"),
            InlineKeyboardButton("🌱 Ativar Básica", callback_data="txmgr|mode|basico"),
        ],
        [InlineKeyboardButton("👀 Revisar textos básicos", callback_data="txmgr|basiclist|0")],
        [InlineKeyboardButton("🎨 Emojis padrão · /setaremoji", callback_data="emojiadm|page|0")],
        [
            InlineKeyboardButton("🎞 Mídia do /start", callback_data="txmgr|start_media"),
            InlineKeyboardButton("🎨 Emojis dos tiers", callback_data="txmgr|tiers"),
        ],
        [InlineKeyboardButton("✖️ Fechar editor", callback_data="txmgr|close")],
    ]
    return texto, InlineKeyboardMarkup(botoes)

def _montar_lista_textos_basicos(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    chaves = list(TEXTOS_META)
    size = 6
    pages = max(1, (len(chaves) + size - 1) // size)
    page = max(0, min(page, pages - 1))
    botoes = []
    for chave in chaves[page * size:(page + 1) * size]:
        titulo = f"{_area_texto_publico(chave)} · {TEXTOS_META[chave]['titulo']}"
        if len(titulo) > 60:
            titulo = titulo[:57] + "…"
        botoes.append([InlineKeyboardButton(titulo, callback_data=f"txmgr|basicitem|{chave}|{page}")])
    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"txmgr|basicpage|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data="txmgr|noop"))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"txmgr|basicpage|{page+1}"))
    botoes.append(nav)
    botoes.append([InlineKeyboardButton("⬅️ Voltar ao editor", callback_data="txmgr|home")])
    texto = (
        f"🌱 <b>Prévia dos textos básicos · Página {page+1}/{pages}</b>\n\n"
        "Escolha uma mensagem para revisar como ficará sem emojis Premium. "
        "Essa versão acompanha automaticamente o texto Premium salvo."
    )
    return texto, InlineKeyboardMarkup(botoes)

def _montar_view_texto_basico(chave: str, page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    meta = TEXTOS_META[chave]
    atual = obter_texto_publico(chave, versao="basico")
    texto = (
        f"🌱 <b>Prévia básica · {meta['titulo']}</b>\n\n"
        "────────────────────\n"
        f"{atual}\n"
        "────────────────────\n\n"
        "Os emojis Premium aparecem aqui como seus emojis padrão de fallback. "
        "A prévia muda junto quando o texto Premium é editado."
    )
    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("✏️ Abrir texto Premium", callback_data=f"txmgr|item|{chave}")],
        [InlineKeyboardButton("⬅️ Lista básica", callback_data=f"txmgr|basicpage|{page}")],
    ])
    return texto, markup

def _montar_resultados_busca_textos(chaves: list[str], page: int = 0) -> tuple[str, InlineKeyboardMarkup | None]:
    size = 6
    pages = max(1, (len(chaves) + size - 1) // size)
    page = max(0, min(page, pages - 1))
    parte = chaves[page * size:(page + 1) * size]
    botoes = []
    for chave in parte:
        titulo = f"{_area_texto_publico(chave)} · {TEXTOS_META[chave]['titulo']}"
        if len(titulo) > 60:
            titulo = titulo[:57] + "…"
        botoes.append([InlineKeyboardButton(titulo, callback_data=f"txmgr|item|{chave}")])

    if pages > 1:
        nav = []
        if page:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"txmgr|searchpage|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{pages}", callback_data="txmgr|noop"))
        if page + 1 < pages:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"txmgr|searchpage|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("⬅️ Nova busca", callback_data="txmgr|home")])
    titulo = f"🔎 <b>{len(chaves)} mensagens encontradas</b>"
    if pages > 1:
        titulo += f" · Página {page + 1}/{pages}"
    return titulo + "\nToque na mensagem que deseja editar:", InlineKeyboardMarkup(botoes)

def _montar_view_texto(chave: str) -> tuple[str, InlineKeyboardMarkup]:
    meta = TEXTOS_META[chave]
    atual = obter_texto_publico(chave, versao="premium")
    texto = (
        f"📝 <b>{meta['titulo']}</b>\n\n"
        f"<b>Texto Premium salvo:</b>\n"
        f"────────────────────\n"
        f"{atual}\n"
        f"────────────────────\n\n"
        f"<b>Variáveis disponíveis:</b>\n<code>{esc(meta['vars'])}</code>"
    )
    botoes = [
        [
            InlineKeyboardButton("✏️ Editar Texto", callback_data="txmgr|edit"),
            InlineKeyboardButton("🔄 Restaurar Padrão", callback_data="txmgr|reset"),
        ],
    ]
    if meta.get("media"):
        media_id=obter_config_valor(f"texto_midia_{chave}_id","")
        media_status="✅ GIF/Foto associado" if media_id else "➖ Sem GIF/Foto"
        texto += f"\n\n<b>Mídia:</b> {media_status}"
        botoes.append([InlineKeyboardButton("🎞 Enviar GIF/Foto",callback_data=f"txmgr|text_media|{chave}")])
        if media_id: botoes.append([InlineKeyboardButton("🗑 Remover GIF/Foto",callback_data=f"txmgr|del_text_media|{chave}")])
    botoes.append([InlineKeyboardButton("⬅️ Voltar à lista", callback_data="txmgr|home")])
    return texto, InlineKeyboardMarkup(botoes)

def _montar_view_start_media() -> tuple[str, InlineKeyboardMarkup]:
    media_id = obter_config_valor("start_media_id", "")
    media_type = obter_config_valor("start_media_type", "animation")
    status = f"✅ <b>Ativa</b> ({'GIF' if media_type == 'animation' else 'Foto'})" if media_id else "➖ <b>Nenhuma mídia configurada</b>"
    texto = (
        f"🎞️ <b>GIF / Foto do /start</b>\n\n"
        f"Status atual: {status}\n\n"
        f"Envie um <b>GIF</b> ou <b>Foto</b> agora para definir como mídia de boas-vindas do <code>/start</code>:"
    )
    botoes = []
    if media_id:
        botoes.append([InlineKeyboardButton("🗑️ Remover Mídia do /start", callback_data="txmgr|del_start_media")])
    botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="txmgr|home")])
    return texto, InlineKeyboardMarkup(botoes)

def _montar_view_tiers_emojis() -> tuple[str, InlineKeyboardMarkup]:
    linhas = ["🎨 <b>Emojis dos Tiers (Normal ou Premium)</b>\n"]
    botoes = []
    for t in range(1, 7):
        em = obter_emoji_tier(t)
        linhas.append(f"• <b>{TIERS_CONFIG[t]['nome']}:</b> {em}")
        botoes.append([InlineKeyboardButton(f"✏️ Alterar {TIERS_CONFIG[t]['curto']}", callback_data=f"txmgr|tier|{t}")])
    botoes.append([InlineKeyboardButton("⬅️ Voltar", callback_data="txmgr|home")])
    return "\n".join(linhas), InlineKeyboardMarkup(botoes)

async def txmgr_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not tem_permissao(update.effective_user.id,"textos"):
        return ConversationHandler.END

    context.user_data.clear()
    context.user_data["admin_id"] = update.effective_user.id
    context.user_data["tx_page"] = 0

    texto, markup = _montar_home_textos()
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
    else:
        await update.effective_message.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    return TX_HOME

async def txmgr_selecionar_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message
    if not msg or not msg.text or update.effective_user.id!=context.user_data.get("admin_id"):
        return TX_HOME
    raw=msg.text.strip()
    if raw.startswith("/"): raw=raw.split()[0]
    term=raw.strip().lstrip("/").casefold()
    if term in ("gif start","midia start","mídia start","gif do start","foto start"):
        context.user_data.pop("tx_busca_resultados",None)
        texto,markup=_montar_view_start_media()
        await msg.reply_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_START_MEDIA
    if term in ("emoji tier","emojis tier","tiers","emoji dos tiers"):
        context.user_data.pop("tx_busca_resultados",None)
        texto,markup=_montar_view_tiers_emojis()
        await msg.reply_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_TIERS_MENU

    if term.isdigit():
        await msg.reply_text("Digite o comando ou o assunto da mensagem, por exemplo <code>/mixar</code> ou <code>casamento</code>.", parse_mode="HTML")
        return TX_HOME

    busca=term
    if not busca:
        await msg.reply_text("Digite o comando ou assunto que quer editar, por exemplo <code>/colecao</code>.", parse_mode="HTML")
        return TX_HOME
    matches=[k for k in TEXTOS_META if busca in _area_texto_publico(k).casefold().lstrip("/") or busca in TEXTOS_META[k]["titulo"].casefold()]
    if not matches:
        await msg.reply_text("Não encontrei esse comando ou texto. Tente outra palavra, como ‘casar’, ‘resultado’ ou ‘wishlist’.")
        return TX_HOME
    if len(matches)==1:
        chave=matches[0]; context.user_data.pop("tx_busca_resultados",None); context.user_data["tx_chave"]=chave
        texto,markup=_montar_view_texto(chave)
        await msg.reply_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_VIEW
    context.user_data["tx_busca_resultados"]=matches; context.user_data["tx_busca_page"]=0
    texto,markup=_montar_resultados_busca_textos(matches,0)
    await msg.reply_text(texto,reply_markup=markup,parse_mode="HTML")
    return TX_HOME

async def txmgr_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id != context.user_data.get("admin_id") or not tem_permissao(query.from_user.id,"textos"):
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return TX_HOME

    partes = query.data.split("|")
    acao = partes[1]

    if acao == "mode":
        modo = partes[2]
        if modo not in ("premium", "basico"):
            await query.answer("Versão desconhecida.", show_alert=True)
            return TX_HOME
        salvar_config_valor("textos_publicos_modo", modo)
        await query.answer("Versão pública básica ativada." if modo == "basico" else "Versão pública Premium ativada.")
        texto, markup = _montar_home_textos(context.user_data.get("tx_page", 0))
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_HOME

    if acao in ("basiclist", "basicpage"):
        page = int(partes[2]) if acao == "basicpage" else 0
        context.user_data["tx_basico_page"] = page
        await query.answer()
        texto, markup = _montar_lista_textos_basicos(page)
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_HOME

    if acao == "basicitem":
        chave, page = partes[2], int(partes[3])
        context.user_data["tx_basico_page"] = page
        await query.answer()
        texto, markup = _montar_view_texto_basico(chave, page)
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_VIEW

    if acao == "close":
        await query.answer("Fechado.")
        await query.edit_message_text("📝 Editor de textos fechado.")
        context.user_data.clear()
        return ConversationHandler.END

    if acao == "home":
        context.user_data.pop("tx_busca_resultados", None)
        context.user_data.pop("tx_busca_page", None)
        for chave in ("tx_media_chave", "tx_chave", "tx_tier"):
            context.user_data.pop(chave, None)
        await query.answer()
        texto, markup = _montar_home_textos(context.user_data.get("tx_page", 0))
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_HOME

    if acao == "page":
        page = int(partes[2])
        context.user_data["tx_page"] = page
        context.user_data.pop("tx_busca_resultados",None)
        texto, markup = _montar_home_textos(page)
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_HOME

    if acao == "searchpage":
        resultados=context.user_data.get("tx_busca_resultados",[])
        page=int(partes[2]); context.user_data["tx_busca_page"]=page
        texto,markup=_montar_resultados_busca_textos(resultados,page)
        await query.answer()
        await query.edit_message_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_HOME

    if acao == "noop":
        await query.answer()
        return TX_HOME

    if acao == "item":
        chave = partes[2]
        context.user_data["tx_chave"] = chave
        await query.answer()
        texto, markup = _montar_view_texto(chave)
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_VIEW

    if acao == "text_media":
        chave=partes[2]
        if not TEXTOS_META.get(chave,{}).get("media"):
            await query.answer("Esse texto não aceita mídia.",show_alert=True); return TX_VIEW
        context.user_data["tx_media_chave"]=chave
        await query.answer()
        await query.message.reply_text(
            f"Envie agora um GIF ou foto para acompanhar <b>{TEXTOS_META[chave]['titulo']}</b>.",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Voltar ao editor", callback_data="txmgr|home")]]),
        )
        return TX_START_MEDIA

    if acao == "del_text_media":
        chave=partes[2]
        remover_config_valor(f"texto_midia_{chave}_id"); remover_config_valor(f"texto_midia_{chave}_type")
        context.user_data.pop("tx_media_chave",None)
        await query.answer("Mídia removida.")
        texto,markup=_montar_view_texto(chave)
        await query.edit_message_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_VIEW

    if acao == "edit":
        chave = context.user_data.get("tx_chave")
        meta = TEXTOS_META[chave]
        await query.answer()
        await query.edit_message_text(
            f"✏️ <b>Editando: {meta['titulo']}</b>\n\n"
            f"Envie agora a <b>nova mensagem</b> (pode usar HTML como <code>&lt;b&gt;</code>, <code>&lt;i&gt;</code> e <b>Emojis Premium do Telegram</b> diretamente):\n\n"
            f"<b>Variáveis:</b> <code>{esc(meta['vars'])}</code>",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Voltar ao editor", callback_data="txmgr|home")]]),
        )
        return TX_EDIT_VAL

    if acao == "reset":
        chave = context.user_data.get("tx_chave")
        remover_config_valor(chave)
        remover_config_valor("texto_emojis_livres_"+chave)
        await query.answer("Restaurado para o padrão!")
        texto, markup = _montar_view_texto(chave)
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_VIEW

    if acao == "start_media":
        await query.answer()
        texto, markup = _montar_view_start_media()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_START_MEDIA

    if acao == "del_start_media":
        remover_config_valor("start_media_id")
        remover_config_valor("start_media_type")
        await query.answer("Mídia do /start removida!")
        texto, markup = _montar_view_start_media()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_START_MEDIA

    if acao == "tiers":
        await query.answer()
        texto, markup = _montar_view_tiers_emojis()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return TX_TIERS_MENU

    if acao == "tier":
        t = int(partes[2])
        context.user_data["tx_tier"] = t
        await query.answer()
        await query.edit_message_text(
            f"🎨 Envie o <b>novo emoji</b> (normal ou <b>Premium do Telegram</b>) para <b>{TIERS_CONFIG[t]['nome']}</b>:",
            parse_mode="HTML",
            reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Voltar ao editor", callback_data="txmgr|home")]]),
        )
        return TX_TIER_EDIT

    return TX_HOME

async def txmgr_receber_texto(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return TX_EDIT_VAL

    chave = context.user_data.get("tx_chave")
    novo_html = extrair_html_com_custom_emojis(update.message).strip()
    if not novo_html:
        await update.message.reply_text("⚠️ Envie um texto válido.")
        return TX_EDIT_VAL

    try:
        salvar_config_valor(chave, novo_html)
        salvar_config_valor("texto_emojis_livres_"+chave,"1")
        texto, markup = _montar_view_texto(chave)
        await update.message.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    except Exception as e:
        remover_config_valor(chave)
        await update.message.reply_text(
            f"⚠️ Erro de formatação HTML no texto enviado ({esc(str(e))}).\n"
            f"Verifique se fechou as tags <code>&lt;b&gt;</code> / <code>&lt;i&gt;</code> corretamente e tente novamente:",
            parse_mode="HTML"
        )
        return TX_EDIT_VAL

    return TX_VIEW

async def txmgr_receber_start_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return TX_START_MEDIA

    msg = update.message
    chave=context.user_data.pop("tx_media_chave",None)
    prefix=f"texto_midia_{chave}" if chave else "start_media"
    if msg.animation:
        salvar_config_valor(f"{prefix}_id", msg.animation.file_id)
        salvar_config_valor(f"{prefix}_type", "animation")
    elif msg.photo:
        salvar_config_valor(f"{prefix}_id", msg.photo[-1].file_id)
        salvar_config_valor(f"{prefix}_type", "photo")
    else:
        await msg.reply_text("⚠️ Envie um <b>GIF</b> ou <b>Foto</b> válido.", parse_mode="HTML")
        return TX_START_MEDIA

    if chave:
        texto,markup=_montar_view_texto(chave)
        await msg.reply_text(texto,reply_markup=markup,parse_mode="HTML")
        return TX_VIEW
    texto, markup = _montar_view_start_media()
    await msg.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    return TX_START_MEDIA

async def txmgr_receber_tier_emoji(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != context.user_data.get("admin_id"):
        return TX_TIER_EDIT

    t = context.user_data.get("tx_tier")
    novo_emoji = extrair_html_com_custom_emojis(update.message).strip()
    if not novo_emoji:
        await update.message.reply_text("⚠️ Envie um emoji válido.")
        return TX_TIER_EDIT

    salvar_config_valor(f"tier_emoji_{t}", novo_emoji)
    texto, markup = _montar_view_tiers_emojis()
    await update.message.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    return TX_TIERS_MENU

async def txmgr_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer("Fechado.")
        await update.callback_query.edit_message_text("📝 Editor de textos fechado.")
    else:
        await update.message.reply_text("📝 Editor de textos fechado.")
    context.user_data.clear()
    return ConversationHandler.END

# ==========================================
# COMANDOS EXCLUSIVOS DE ADMIN (/studio)
# ==========================================
