"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["cmd_start", "cmd_comandos", "callback_comandos", "cmd_info", "callback_info", "cmd_apelido", "handler_cadastro_apelido", "callback_cadastro_apelido", "_solicitar_apelido", "_buscar_usuario_perfil", "_enviar_texto_publico", "_editar_resposta_casamento", "_propor_casamento", "cmd_casar", "callback_casamento", "_notificar_casamento", "cmd_divorciar", "_renderizar_perfil", "_mostrar_perfil", "cmd_perfil", "callback_perfil", "_handler_texto_perfil", "handler_xp_grupo", "cmd_meu_id"]

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    giros = verificar_usuario(user.id, user.username)
    apelido, tem_apelido = obter_apelido(user.id, user.username)

    if not tem_apelido:
        await _solicitar_apelido(msg, context)
        return

    context.user_data.pop("cadastro_apelido_estado", None)
    context.user_data.pop("cadastro_apelido_candidato", None)

    template_start = obter_texto_publico("start_texto")
    # O texto público pode ter sido salvo com o apelido de quem o editou escrito
    # literalmente. Preserve a personalização, mas mantenha a linha do jogador dinâmica.
    template_start, qtd_linhas_jogador = re.subn(
        r"(?im)^([^\n]*Jogador(?:</b>|\*\*)?\s*:(?:</b>|\*\*)?\s*).*$",
        r"\1{apelido}",
        template_start,
        count=1,
    )
    if not qtd_linhas_jogador:
        linhas = template_start.splitlines()
        pos = 1 if linhas else 0
        linhas.insert(pos, "🫧 Jogador: <b>{apelido}</b>")
        template_start = "\n".join(linhas)
    if not re.search(r"(?<![\w/])/comandos(?!\w)", template_start, re.IGNORECASE):
        template_start += "\n• /comandos — Ver todos os comandos disponíveis"
    if not re.search(r"(?<![\w/])/info(?!\w)", template_start, re.IGNORECASE):
        template_start += "\n• /info — Conhecer o Ecco-Mix Trick"

    texto = renderizar_template(
        template_start,
        apelido=esc(apelido),
        giros=giros,
        dica_apelido="",
        studio="",
    )

    media_id = obter_config_valor("start_media_id", "")
    media_type = obter_config_valor("start_media_type", "animation")

    if media_id:
        if len(texto) <= 1024:
            await enviar_midia_carta(msg, media_id, media_type, texto, bot=context.bot)
        else:
            await enviar_midia_carta(msg, media_id, media_type, "", bot=context.bot)
            await msg.reply_text(texto, parse_mode="HTML")
    else:
        await msg.reply_text(texto, parse_mode="HTML")

async def cmd_comandos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    verificar_usuario(user.id, user.username)
    page = int(context.args[0]) - 1 if context.args and context.args[0].isdigit() else 0
    texto, markup = _pagina_comandos(page)
    await msg.reply_text(texto, parse_mode="HTML", reply_markup=markup)


def _pagina_comandos(page: int = 0):
    texto = obter_texto_publico("comandos_texto")
    linhas = texto.splitlines()
    title = linhas[0] if linhas else "📜 <b>Comandos do Ecco-Mix Trick</b>"
    prefixos = ("🌱 <b>", "🎧 <b>", "🏷️ <b>", "🫧 <b>", "💠 <b>")
    secoes = []
    secao_atual = None
    for linha in linhas[1:]:
        linha = linha.strip()
        if not linha:
            continue
        if linha.startswith(prefixos):
            secao_atual = linha
        elif linha.startswith("• ") and secao_atual:
            secoes.append((secao_atual, linha))

    # Bancos existentes ainda podem guardar a lista antiga, sem seções. Classifica
    # as próprias linhas salvas para manter edições feitas no Studio.
    if not secoes:
        secoes_por_comando = {
            "start": "🌱 <b>Começar e perfil</b>", "ajuda": "🌱 <b>Começar e perfil</b>",
            "apelido": "🌱 <b>Começar e perfil</b>", "perfil": "🌱 <b>Começar e perfil</b>",
            "casar": "🌱 <b>Começar e perfil</b>", "divorciar": "🌱 <b>Começar e perfil</b>",
            "meuid": "🌱 <b>Começar e perfil</b>", "info": "🌱 <b>Começar e perfil</b>",
            "comandos": "🌱 <b>Começar e perfil</b>", "comados": "🌱 <b>Começar e perfil</b>",
            "mixar": "🎧 <b>Mixes e cartas</b>", "girar": "🎧 <b>Mixes e cartas</b>",
            "catalogo": "🎧 <b>Mixes e cartas</b>", "cartas": "🎧 <b>Mixes e cartas</b>",
            "carta": "🎧 <b>Mixes e cartas</b>", "artista": "🎧 <b>Mixes e cartas</b>",
            "colecao": "🎧 <b>Mixes e cartas</b>", "col": "🎧 <b>Mixes e cartas</b>",
            "vitrine": "🎧 <b>Mixes e cartas</b>", "tag": "🏷️ <b>Tags e rankings</b>",
            "ranking": "🏷️ <b>Tags e rankings</b>", "top": "🏷️ <b>Tags e rankings</b>",
            "wishlist": "🫧 <b>Wishlist e trocas</b>", "trocar": "🫧 <b>Wishlist e trocas</b>",
            "doar": "🫧 <b>Wishlist e trocas</b>", "loja": "💠 <b>Loja e eventos</b>",
            "eventos": "💠 <b>Loja e eventos</b>", "natalpresente": "💠 <b>Loja e eventos</b>",
            "pular": "💠 <b>Loja e eventos</b>",
        }
        for linha in linhas[1:]:
            linha = linha.strip()
            if not linha.startswith("• "):
                continue
            match = re.search(r"/([\w]+)", linha)
            secao = secoes_por_comando.get(match.group(1).lower()) if match else None
            if secao:
                secoes.append((secao, linha))

    if not secoes:
        linhas = TEXTOS_PADRAO["comandos_texto"].splitlines()
        secao_atual = None
        for linha in linhas[1:]:
            linha = linha.strip()
            if not linha:
                continue
            if linha.startswith(prefixos):
                secao_atual = linha
            elif linha.startswith("• ") and secao_atual:
                secoes.append((secao_atual, linha))

    # Acrescenta comandos novos aos textos que já estavam salvos antes desta
    # reorganização, sem apagar descrições personalizadas no Studio.
    linhas_padrao = TEXTOS_PADRAO["comandos_texto"].splitlines()
    secao_padrao = None
    canonicos = []
    for linha in linhas_padrao[1:]:
        linha = linha.strip()
        if not linha:
            continue
        if linha.startswith(prefixos):
            secao_padrao = linha
        elif linha.startswith("• ") and secao_padrao:
            canonicos.append((secao_padrao, linha))
    comandos_salvos = {
        comando.lower()
        for _, linha in secoes
        for comando in re.findall(r"/([\w]+)", linha)
    }
    for secao, linha in canonicos:
        comandos_linha = {comando.lower() for comando in re.findall(r"/([\w]+)", linha)}
        if comandos_linha and not comandos_linha.intersection(comandos_salvos):
            secoes.append((secao, linha))
            comandos_salvos.update(comandos_linha)
    ordem_secoes = {
        "🌱 <b>Começar e perfil</b>": 0,
        "🎧 <b>Mixes e cartas</b>": 1,
        "🏷️ <b>Tags e rankings</b>": 2,
        "🫧 <b>Wishlist e trocas</b>": 3,
        "💠 <b>Loja e eventos</b>": 4,
    }
    secoes = [item for _, item in sorted(enumerate(secoes), key=lambda par: (ordem_secoes.get(par[1][0], 99), par[0]))]

    per_page = 6
    pages = max(1, (len(secoes) + per_page - 1) // per_page)
    page = max(0, min(page, pages - 1))
    corpo = []
    secao_exibida = None
    for secao, linha in secoes[page * per_page:(page + 1) * per_page]:
        if secao != secao_exibida:
            corpo.append(secao)
            secao_exibida = secao
        corpo.append(linha)

    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"comandos|{page - 1}"))
    nav.append(InlineKeyboardButton(f"{page + 1}/{pages}", callback_data="comandos|noop"))
    if page + 1 < pages:
        nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"comandos|{page + 1}"))
    markup = InlineKeyboardMarkup([nav]) if pages > 1 else None
    return f"{title}\n\n" + "\n".join(corpo), markup


async def callback_comandos(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not q:
        return
    await q.answer()
    if q.data.endswith("|noop"):
        return
    page = int(q.data.split("|")[1])
    content, markup = _pagina_comandos(page)
    await q.edit_message_text(content, parse_mode="HTML", reply_markup=markup)
INFO_CHAVES = ("info_inicio", "info_giros", "info_cartas", "info_vitrine", "info_comunidade", "info_loja_eventos")

INFO_PAGINA_VITRINE = INFO_CHAVES.index("info_vitrine")

def _info_markup(page: int) -> InlineKeyboardMarkup:
    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"info|{page - 1}"))
    nav.append(InlineKeyboardButton(f"{page + 1}/{len(INFO_CHAVES)}", callback_data="info|noop"))
    if page + 1 < len(INFO_CHAVES):
        nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"info|{page + 1}"))
    return InlineKeyboardMarkup([nav])

def _info_pagina(page: int) -> tuple[str, InlineKeyboardMarkup | None]:
    page = max(0, min(page, len(INFO_CHAVES) - 1))
    content = obter_texto_publico(INFO_CHAVES[page])
    if INFO_CHAVES[page] == "info_cartas":
        # Remove a versão antiga, que dizia que a Vitrine pagava EccoCoins.
        content = re.sub(
            r"\n*🪟\s*<b>Vitrine\s*·\s*seu cativeiro</b>.*?(?=\n\s*Sua wishlist|$)",
            "",
            content,
            flags=re.IGNORECASE | re.DOTALL,
        ).strip()
        if "tiers · raridade das cartas" not in content.lower():
            content += "\n\n" + obter_texto_publico("info_tiers")
    content += f"\n\n🧭 Guia {page + 1}/{len(INFO_CHAVES)}"
    return content, _info_markup(page)

async def _enviar_info_pagina(bot, chat_id: int, page: int, reply_to_message_id: int | None = None):
    content, markup = _info_pagina(page)
    if page == INFO_PAGINA_VITRINE:
        intro = obter_texto_publico("info_vitrine_intro")
        # Uma mídia do Telegram aceita uma única legenda; una a introdução e
        # as regras nela para que a página inteira seja uma única mensagem.
        legenda = f"{intro}\n\n{content}"
        caminho_imagem = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "vitrine.png")
        with open(caminho_imagem, "rb") as imagem:
            opcoes = {"chat_id": chat_id, "photo": imagem, "caption": legenda, "parse_mode": "HTML", "reply_markup": markup}
            if reply_to_message_id:
                opcoes["reply_to_message_id"] = reply_to_message_id
            await bot.send_photo(**opcoes)
        return

    if reply_to_message_id:
        await bot.send_message(chat_id=chat_id, text=content, parse_mode="HTML", reply_markup=markup, reply_to_message_id=reply_to_message_id)
    else:
        await bot.send_message(chat_id=chat_id, text=content, parse_mode="HTML", reply_markup=markup)

async def cmd_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg:
        return
    page = int(context.args[0]) - 1 if context.args and context.args[0].isdigit() else 0
    page = max(0, min(page, len(INFO_CHAVES) - 1))
    if page == INFO_PAGINA_VITRINE:
        await _enviar_info_pagina(context.bot, msg.chat_id, page, msg.message_id)
    else:
        content, markup = _info_pagina(page)
        await msg.reply_text(content, parse_mode="HTML", reply_markup=markup)

async def callback_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query:
        return
    await query.answer()
    if query.data.endswith("|noop"):
        return
    try:
        page = int(query.data.split("|", 1)[1])
    except (ValueError, IndexError):
        return
    page = max(0, min(page, len(INFO_CHAVES) - 1))
    if page == INFO_PAGINA_VITRINE:
        # Foto e texto são mensagens diferentes no Telegram; troque a mensagem
        # atual pela página ilustrada para manter a navegação sem erro de edição.
        try:
            await query.message.delete()
        except Exception:
            pass
        await _enviar_info_pagina(context.bot, query.message.chat_id, page)
    elif query.message.photo:
        try:
            await query.message.delete()
        except Exception:
            pass
        await _enviar_info_pagina(context.bot, query.message.chat_id, page)
    else:
        content, markup = _info_pagina(page)
        await query.edit_message_text(content, parse_mode="HTML", reply_markup=markup)

async def _solicitar_apelido(msg, context: ContextTypes.DEFAULT_TYPE, texto: str | None = None):
    context.user_data["cadastro_apelido_estado"] = "digitando"
    context.user_data.pop("cadastro_apelido_candidato", None)
    mensagem = texto or obter_texto_publico("cadastro_apelido_prompt")
    await msg.reply_text(mensagem, parse_mode="HTML")

async def _preparar_apelido(msg, user, context: ContextTypes.DEFAULT_TYPE, nome: str):
    nome = nome.strip()
    if not re.fullmatch(r"(?=.*[A-Za-z0-9])[A-Za-z0-9._]+", nome):
        context.user_data["cadastro_apelido_estado"] = "digitando"
        await msg.reply_text(
            "⚠️ Use letras, números, ponto ou sublinhado, sem espaços e sem @. Envie outro nome de usuário:",
            parse_mode="HTML",
        )
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT 1 FROM usuarios WHERE LOWER(TRIM(apelido)) = LOWER(%s) AND user_id != %s LIMIT 1",
        (nome, user.id),
    )
    ocupado = cur.fetchone() is not None
    cur.close()
    conn.close()
    if ocupado:
        context.user_data["cadastro_apelido_estado"] = "digitando"
        await msg.reply_text(f"🫧 <b>{esc(nome)}</b> já está em uso. Tente outro apelido:", parse_mode="HTML")
        return

    context.user_data["cadastro_apelido_candidato"] = nome
    context.user_data["cadastro_apelido_estado"] = "confirmando"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Confirmar apelido", callback_data="apelido_registro|confirmar")],
        [InlineKeyboardButton("✏️ Escolher outro", callback_data="apelido_registro|trocar")],
    ])
    await msg.reply_text(
        renderizar_template(obter_texto_publico("cadastro_apelido_confirmar"), apelido=esc(nome)),
        parse_mode="HTML",
        reply_markup=keyboard,
    )

async def handler_cadastro_apelido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user or not msg.text or context.user_data.get("cadastro_apelido_estado") != "digitando":
        return
    if update.effective_chat and update.effective_chat.type != "private":
        return
    if msg.text.startswith("/"):
        return
    await _preparar_apelido(msg, user, context, msg.text)

async def callback_cadastro_apelido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user = update.effective_user
    if not query or not user:
        return
    action = query.data.split("|", 1)[1]
    if action == "trocar":
        await query.answer()
        context.user_data["cadastro_apelido_estado"] = "digitando"
        context.user_data.pop("cadastro_apelido_candidato", None)
        await query.edit_message_text("Envie o nome de usuário novo que deseja usar, sem espaços e sem @:")
        return

    if action != "confirmar":
        await query.answer()
        return
    nome = context.user_data.get("cadastro_apelido_candidato")
    if not nome:
        await query.answer("Essa confirmação expirou. Envie /start para começar de novo.", show_alert=True)
        return

    verificar_usuario(user.id, user.username)
    _, ja_cadastrado = obter_apelido(user.id, user.username)
    if ja_cadastrado:
        context.user_data.pop("cadastro_apelido_estado", None)
        context.user_data.pop("cadastro_apelido_candidato", None)
        await query.answer("Seu apelido já está definido e não pode ser trocado.", show_alert=True)
        return

    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(
            "UPDATE usuarios SET apelido=%s WHERE user_id=%s AND COALESCE(TRIM(apelido),'')=''",
            (nome, user.id),
        )
        if cur.rowcount != 1:
            conn.rollback()
            await query.answer("Não foi possível concluir. Envie /start para conferir seu cadastro.", show_alert=True)
            return
        conn.commit()
    except psycopg2.IntegrityError:
        conn.rollback()
        context.user_data["cadastro_apelido_estado"] = "digitando"
        context.user_data.pop("cadastro_apelido_candidato", None)
        await query.answer("Esse apelido acabou de ser escolhido por outra pessoa. Tente outro.", show_alert=True)
        await query.edit_message_text("Esse apelido ficou indisponível. Envie outro apelido para tentar novamente.")
        return
    finally:
        cur.close()
        conn.close()

    context.user_data.pop("cadastro_apelido_estado", None)
    context.user_data.pop("cadastro_apelido_candidato", None)
    await query.answer("Apelido confirmado!")
    await query.edit_message_text(
        renderizar_template(obter_texto_publico("cadastro_apelido_concluido"), apelido=esc(nome)),
        parse_mode="HTML",
    )

async def cmd_apelido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return

    verificar_usuario(user.id, user.username)

    atual, tem_apelido = obter_apelido(user.id, user.username)
    if tem_apelido:
        await msg.reply_text(
            f"🫧 Seu apelido é <b>{esc(atual)}</b> e fica fixo após o cadastro.",
            parse_mode="HTML",
        )
        return
    if context.args:
        nome = " ".join(context.args).strip()
        await _preparar_apelido(msg, user, context, nome)
    else:
        await _solicitar_apelido(msg, context)

async def _buscar_usuario_perfil(identificador: str):
    valor = identificador.strip()
    if not valor:
        return None
    valor_sem_arroba = valor.lstrip("@").strip()
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT user_id FROM usuarios WHERE user_id::text=%s OR LOWER(username)=LOWER(%s) OR LOWER(TRIM(apelido))=LOWER(%s) LIMIT 1", (valor_sem_arroba, valor_sem_arroba, valor))
    row = cur.fetchone(); cur.close(); conn.close()
    return row[0] if row else None

async def _enviar_texto_publico(bot, chat_id: int, chave: str, texto: str, reply_markup=None):
    media_id=obter_config_valor(f"texto_midia_{chave}_id","")
    media_type=obter_config_valor(f"texto_midia_{chave}_type","animation")
    caption_kwargs={"caption":texto,"parse_mode":"HTML"} if len(texto)<=1024 else {}
    if media_id and media_type=="photo":
        await bot.send_photo(chat_id=chat_id,photo=media_id,reply_markup=reply_markup,**caption_kwargs)
    elif media_id:
        await bot.send_animation(chat_id=chat_id,animation=media_id,reply_markup=reply_markup,**caption_kwargs)
    else:
        await bot.send_message(chat_id=chat_id,text=texto,reply_markup=reply_markup,parse_mode="HTML")
        return
    if not caption_kwargs:
        await bot.send_message(chat_id=chat_id,text=texto,parse_mode="HTML")

async def _editar_resposta_casamento(query, texto: str):
    msg=query.message
    if msg and (msg.animation or msg.photo):
        await query.edit_message_caption(caption=texto,parse_mode="HTML")
    else:
        await query.edit_message_text(texto,parse_mode="HTML")

async def _propor_casamento(update: Update, context: ContextTypes.DEFAULT_TYPE, target_id: int):
    proposer=update.effective_user; msg=update.effective_message
    if not proposer or not msg: return
    if target_id==proposer.id:
        await msg.reply_text(obter_texto_publico("casamento_auto"),parse_mode="HTML"); return
    verificar_usuario(proposer.id,proposer.username)
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT user_id,casado_com FROM usuarios WHERE user_id=ANY(%s) ORDER BY user_id",([proposer.id,target_id],)); rows=cur.fetchall()
    married={uid:partner for uid,partner in rows}
    if target_id not in married:
        cur.close(); conn.close(); await msg.reply_text(obter_texto_publico("casamento_inativo"),parse_mode="HTML"); return
    if married.get(proposer.id) or married.get(target_id):
        cur.close(); conn.close(); await msg.reply_text(obter_texto_publico("casamento_indisponivel"),parse_mode="HTML"); return
    cur.execute("SELECT id FROM pedidos_casamento WHERE proponente_id=%s AND destinatario_id=%s AND status='pendente'",(proposer.id,target_id)); pending=cur.fetchone()
    if pending:
        cur.close(); conn.close(); await msg.reply_text(obter_texto_publico("casamento_pendente"),parse_mode="HTML"); return
    cur.execute("INSERT INTO pedidos_casamento(proponente_id,destinatario_id,chat_id) VALUES(%s,%s,%s) RETURNING id",(proposer.id,target_id,msg.chat_id)); proposal_id=cur.fetchone()[0]
    cur.execute("SELECT apelido,username FROM usuarios WHERE user_id=%s",(proposer.id,)); who=cur.fetchone(); conn.commit(); cur.close(); conn.close()
    sender=(who[0] or (f"@{who[1]}" if who and who[1] else f"Mixer #{str(proposer.id)[-4:]}")) if who else "Alguém"
    keyboard=InlineKeyboardMarkup([[InlineKeyboardButton(obter_texto_publico("casamento_botao_aceitar"),callback_data=f"casar|aceitar|{proposal_id}"),InlineKeyboardButton(obter_texto_publico("casamento_botao_recusar"),callback_data=f"casar|recusar|{proposal_id}")]])
    text=renderizar_template(obter_texto_publico("casamento_proposta"),remetente=esc(sender))
    try:
        await _enviar_texto_publico(context.bot,target_id,"casamento_proposta",text,keyboard)
        await msg.reply_text(obter_texto_publico("casamento_enviada"),parse_mode="HTML")
    except Exception:
        await _enviar_texto_publico(context.bot,msg.chat_id,"casamento_proposta",text,keyboard)
        await msg.reply_text(obter_texto_publico("casamento_fallback"),parse_mode="HTML")

async def cmd_casar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message; user=update.effective_user
    if not msg or not user: return
    alvo=" ".join(context.args).strip()
    if not alvo and msg.reply_to_message and msg.reply_to_message.from_user:
        alvo=str(msg.reply_to_message.from_user.id)
    if not alvo:
        await msg.reply_text(obter_texto_publico("casamento_uso"),parse_mode="HTML"); return
    target_id=await _buscar_usuario_perfil(alvo)
    if not target_id:
        await msg.reply_text(obter_texto_publico("casamento_nao_encontrada"),parse_mode="HTML"); return
    await _propor_casamento(update,context,target_id)

async def callback_casamento(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query; _,action,proposal_raw=q.data.split("|"); proposal_id=int(proposal_raw)
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT proponente_id,destinatario_id,chat_id,status FROM pedidos_casamento WHERE id=%s FOR UPDATE",(proposal_id,)); proposal=cur.fetchone()
    if not proposal:
        conn.rollback(); cur.close(); conn.close(); await q.answer(obter_texto_publico("casamento_alert_inexistente"),show_alert=True); return
    proposer,target,origin_chat,status=proposal
    if q.from_user.id!=target:
        conn.rollback(); cur.close(); conn.close(); await q.answer(obter_texto_publico("casamento_alert_nao_destinatario"),show_alert=True); return
    if status!="pendente":
        conn.rollback(); cur.close(); conn.close(); await q.answer(obter_texto_publico("casamento_alert_respondida"),show_alert=True); return
    if action=="recusar":
        cur.execute("UPDATE pedidos_casamento SET status='recusado' WHERE id=%s",(proposal_id,)); conn.commit(); cur.close(); conn.close()
        await q.answer(obter_texto_publico("casamento_alert_recusada")); await _editar_resposta_casamento(q,obter_texto_publico("casamento_recusado"))
        texto=obter_texto_publico("casamento_recusado")
        chave_texto="casamento_recusado"
    else:
        cur.execute("SELECT user_id,casado_com FROM usuarios WHERE user_id=ANY(%s) ORDER BY user_id FOR UPDATE",([proposer,target],)); users=cur.fetchall(); pairs={uid:partner for uid,partner in users}
        if len(users)<2 or pairs.get(proposer) or pairs.get(target):
            cur.execute("UPDATE pedidos_casamento SET status='cancelado' WHERE id=%s",(proposal_id,)); conn.commit(); cur.close(); conn.close()
            await q.answer(obter_texto_publico("casamento_alert_conflito"),show_alert=True); await _editar_resposta_casamento(q,obter_texto_publico("casamento_cancelado")); return
        a,b=sorted((proposer,target))
        cur.execute("UPDATE usuarios SET casado_com=CASE WHEN user_id=%s THEN %s ELSE %s END WHERE user_id=ANY(%s)",(proposer,target,proposer,[proposer,target]))
        cur.execute("INSERT INTO casamentos(usuario_a,usuario_b,chat_id) VALUES(%s,%s,%s)",(a,b,origin_chat))
        cur.execute("UPDATE pedidos_casamento SET status='aceito' WHERE id=%s",(proposal_id,)); conn.commit(); cur.close(); conn.close()
        await q.answer(obter_texto_publico("casamento_alert_aceito")); await _editar_resposta_casamento(q,obter_texto_publico("casamento_aceito"))
        texto=obter_texto_publico("casamento_aceito")
        chave_texto="casamento_aceito"
    await _notificar_casamento(context.bot,proposer,target,origin_chat,texto,chave_texto)

async def _notificar_casamento(bot, user_a: int, user_b: int, chat_id: int | None, texto: str, chave_texto: str = "casamento_divorciado"):
    for uid in {user_a,user_b}:
        try: await _enviar_texto_publico(bot,uid,chave_texto,texto)
        except Exception: pass
    if chat_id and chat_id not in {user_a,user_b}:
        try: await _enviar_texto_publico(bot,chat_id,chave_texto,texto)
        except Exception: pass

async def cmd_divorciar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user=update.effective_user; msg=update.effective_message
    if not user or not msg: return
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT casado_com FROM usuarios WHERE user_id=%s FOR UPDATE",(user.id,)); row=cur.fetchone()
    partner=row[0] if row else None
    if not partner:
        conn.rollback(); cur.close(); conn.close(); await msg.reply_text(obter_texto_publico("casamento_sem_ativo"),parse_mode="HTML"); return
    a,b=sorted((user.id,partner)); cur.execute("SELECT chat_id FROM casamentos WHERE usuario_a=%s AND usuario_b=%s AND ativo=TRUE ORDER BY id DESC LIMIT 1",(a,b)); marriage=cur.fetchone(); group_chat=marriage[0] if marriage else msg.chat_id
    cur.execute("UPDATE usuarios SET casado_com=NULL WHERE user_id=ANY(%s)",([user.id,partner],))
    cur.execute("UPDATE casamentos SET ativo=FALSE,encerrado_em=NOW() WHERE usuario_a=%s AND usuario_b=%s AND ativo=TRUE",(a,b)); conn.commit(); cur.close(); conn.close()
    texto=obter_texto_publico("casamento_divorciado")
    await msg.reply_text(texto,parse_mode="HTML")
    await _notificar_casamento(context.bot,user.id,partner,group_chat,texto,"casamento_divorciado")

async def _renderizar_perfil(user_id: int):
    conn = get_db(); cur = conn.cursor()
    cur.execute("""
        SELECT u.apelido,u.username,u.bio,u.xp,u.musica_favorita,u.casado_com,
               COALESCE((SELECT SUM(i.quantidade) FROM inventario i WHERE i.user_id=u.user_id),0),
               fc.id,fc.nome,fc.tier,par.apelido,par.username
        FROM usuarios u
        LEFT JOIN cartas fc ON fc.id=u.carta_favorita_id
        LEFT JOIN usuarios par ON par.user_id=u.casado_com
        WHERE u.user_id=%s
    """, (user_id,))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        return None, None
    apelido, username, bio, xp, musica, parceiro_id, total_cartas, carta_id, carta_nome, carta_tier, parceiro_apelido, parceiro_username = row
    display = (apelido or "").strip() or (f"@{username}" if username else f"Mixer #{str(user_id)[-4:]}")
    nivel = int(xp or 0) // 100 + 1
    progresso = int(xp or 0) % 100
    nome_parceiro = (parceiro_apelido or (f"@{parceiro_username}" if parceiro_username else "Jogador")) if parceiro_id else None
    # O bloco <pre> preserva espaços e barras do desenho ASCII no Telegram.
    parceiro = (
        "<pre>  /)/)   (\\(\\\n {  . .}  {. .  }\no/💍  ^^ \\</pre>\n"
        f"<blockquote>Meu coração pertence a <b>{esc(nome_parceiro)}</b></blockquote>"
        if nome_parceiro else "🫧 Solteiro(a)"
    )
    carta = f"{carta_nome} [Tier {carta_tier}]" if carta_nome else "Não definida"
    carta_tags=_texto_tags([carta_id]) if carta_id else ""
    texto = renderizar_template(obter_texto_publico("perfil_texto"),
        display=esc(display), bio=esc(bio.strip() if bio and bio.strip() else "Bio não definida"),
        cartas=int(total_cartas or 0), nivel=nivel, xp=int(xp or 0), progresso=progresso,
        musica=esc(musica.strip() if musica and musica.strip() else "Música favorita não definida"),
        parceiro=parceiro, carta=esc(carta), tags=(f"\n{carta_tags}" if carta_tags else ""))
    return texto, carta_nome

async def _mostrar_perfil(target, context, user_id: int, permitir_edicao: bool):
    texto, _ = await _renderizar_perfil(user_id)
    if texto is None:
        if hasattr(target, "reply_text"):
            await target.reply_text("Ainda não encontrei esse perfil. A pessoa precisa iniciar o bot com /start.")
        else:
            await target.edit_message_text("Ainda não encontrei esse perfil. A pessoa precisa iniciar o bot com /start.")
        return
    if permitir_edicao:
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton("💧 Editar bio", callback_data="perfil|editar|bio"), InlineKeyboardButton("🌱 Música favorita", callback_data="perfil|editar|musica")],
            [InlineKeyboardButton("🖱 Escolher carta favorita", callback_data="perfil|buscarcarta")],
            [InlineKeyboardButton("💧 Wishlist", callback_data=f"perfil|wishlist|{user_id}")],
        ])
    else:
        markup = InlineKeyboardMarkup([[InlineKeyboardButton("💧 Ver wishlist", callback_data=f"perfil|wishlist|{user_id}")]])
    if hasattr(target, "reply_text"):
        await target.reply_text(texto, parse_mode="HTML", reply_markup=markup)
    else:
        await target.edit_message_text(texto, parse_mode="HTML", reply_markup=markup)
async def cmd_perfil(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message; user = update.effective_user
    if not msg or not user:
        return
    verificar_usuario(user.id, user.username)
    target_id = user.id
    identificador = " ".join(context.args).strip()
    if not identificador and msg.reply_to_message and msg.reply_to_message.from_user:
        alvo = msg.reply_to_message.from_user
        target_id = alvo.id
        verificar_usuario(alvo.id, alvo.username)
    elif identificador:
        encontrado = await _buscar_usuario_perfil(identificador)
        if not encontrado:
            await msg.reply_text("Não encontrei esse jogador. Ele precisa iniciar o bot com /start.")
            return
        target_id = encontrado
    context.user_data["perfil_visualizado"] = target_id
    await _mostrar_perfil(msg, context, target_id, target_id == user.id)

async def callback_perfil(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query; partes = q.data.split("|")
    if partes[1] == "wishlist":
        alvo_id = int(partes[2])
        # Botões de mensagens do Telegram podem ser tocados por qualquer pessoa.
        # O perfil_visualizado fica no user_data de quem executou /perfil, não de
        # necessariamente quem tocou no botão; use o ID do botão e o usuário atual.
        dono_id = q.from_user.id if alvo_id == q.from_user.id else None
        if dono_id:
            context.user_data["wishlist_owner_id"] = dono_id
        else:
            context.user_data.pop("wishlist_owner_id", None)
        texto_wl, markup_wl = _montar_wishlist(alvo_id, dono_id=dono_id)
        botoes = markup_wl.inline_keyboard if markup_wl else []
        botoes.append([InlineKeyboardButton("🔙 Voltar ao perfil", callback_data=f"perfil|voltar|{alvo_id}")])
        await q.answer()
        await q.edit_message_text(texto_wl, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(botoes))
        return
    if partes[1] == "voltar":
        alvo_id = int(partes[2])
        await q.answer()
        await _mostrar_perfil(q.message, context, alvo_id, alvo_id == q.from_user.id)
        return
    dono = context.user_data.get("perfil_visualizado")
    if dono != q.from_user.id:
        await q.answer("Abra seu próprio /perfil para editar.", show_alert=True); return
    acao = partes[1]
    if acao == "cancelar":
        context.user_data.pop("perfil_pendente", None)
        await q.answer("Busca cancelada.")
        await q.edit_message_reply_markup(reply_markup=None)
        return
    if acao == "editar":
        campo = partes[2]
        context.user_data["perfil_pendente"] = campo
        await q.answer()
        prompt = "Envie sua bio (até 160 caracteres). Digite limpar para apagar." if campo == "bio" else "Envie o nome da sua música favorita (até 100 caracteres). Digite limpar para apagar."
        await q.message.reply_text(prompt)
        return
    if acao == "buscarcarta":
        context.user_data["perfil_pendente"] = "carta_busca"
        await q.answer()
        await q.message.reply_text("Digite o nome da carta para pesquisar.")
        return
    if acao == "carta":
        carta_id = int(partes[2]); conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE usuarios SET carta_favorita_id=%s WHERE user_id=%s", (carta_id, dono)); conn.commit(); cur.close(); conn.close()
        await q.answer("Carta favorita atualizada!")
        await _mostrar_perfil(q.message, context, dono, True)

async def _handler_texto_perfil(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pendente = context.user_data.get("perfil_pendente"); msg = update.effective_message
    if not pendente or not msg or not msg.text:
        return False
    valor = "" if msg.text.strip().lower() == "limpar" else msg.text.strip()
    if pendente == "carta_busca":
        conn = get_db(); cur = conn.cursor()
        cur.execute("SELECT id,nome,tier FROM cartas WHERE nome ILIKE %s ORDER BY nome,tier,id LIMIT 10", (f"%{valor}%",))
        rows = cur.fetchall(); cur.close(); conn.close()
        if not rows:
            await msg.reply_text("Não encontrei cartas com esse nome. Tente outra busca."); return True
        botoes = [[InlineKeyboardButton(f"{nome} · Tier {tier}", callback_data=f"perfil|carta|{cid}")] for cid,nome,tier in rows]
        botoes.append([InlineKeyboardButton("Cancelar", callback_data="perfil|cancelar")])
        await msg.reply_text("Escolha sua carta favorita:", reply_markup=InlineKeyboardMarkup(botoes))
        return True
    limite = 160 if pendente == "bio" else 100
    if len(valor) > limite:
        await msg.reply_text(f"O limite é {limite} caracteres. Envie um texto menor."); return True
    coluna = "bio" if pendente == "bio" else "musica_favorita"
    conn = get_db(); cur = conn.cursor()
    cur.execute(f"UPDATE usuarios SET {coluna}=%s WHERE user_id=%s", (valor, update.effective_user.id)); conn.commit(); cur.close(); conn.close()
    context.user_data.pop("perfil_pendente", None)
    await msg.reply_text("Perfil atualizado.")
    await _mostrar_perfil(msg, context, update.effective_user.id, True)
    return True

async def handler_xp_grupo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message; user = update.effective_user
    if not msg or not user or user.is_bot or msg.chat.type not in ("group", "supergroup"):
        return
    _, tem_apelido = obter_apelido(user.id, user.username)
    if not tem_apelido:
        return
    verificar_usuario(user.id, user.username)
    conn = get_db(); cur = conn.cursor()
    cur.execute("UPDATE usuarios SET xp=COALESCE(xp,0)+1,xp_ultimo_em=NOW() WHERE user_id=%s AND (xp_ultimo_em IS NULL OR xp_ultimo_em < NOW()-INTERVAL '1 minute')", (user.id,))
    conn.commit(); cur.close(); conn.close()

async def cmd_meu_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if msg and user:
        await msg.reply_text(f"Seu ID numérico é: <code>{user.id}</code>", parse_mode="HTML")

# ==========================================
# SISTEMA DE GIROS (1x, MÚLTIPLO E GASTAR TUDO — 3 NÍVEIS)
# ==========================================
