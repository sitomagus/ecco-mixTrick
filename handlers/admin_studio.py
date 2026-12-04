"""Handlers desta área. Serviços comuns são ligados por bot.py no startup."""
from __future__ import annotations

def bind_namespace(namespace):
    """Disponibiliza os helpers compartilhados do ponto de entrada."""
    globals().update({key: value for key, value in namespace.items() if not key.startswith("__")})

__all__ = ["bloqueio_nao_admin", "_studio_teclado", "_mostrar_studio", "studio_ui_callback", "studio_filter_tier_cmd", "_mostrar_lista_admins", "_mostrar_permissoes_equipe", "_mostrar_banimentos", "handler_banimento_pesquisa", "handler_usuario_banido", "handler_studio_moldura_media", "cmd_studio_help", "cmd_infoadmin", "callback_infoadmin", "studio_menu_callback", "cmd_set_moldura", "cmd_rem_moldura", "cmd_status_molduras", "cmd_lista_cat", "cmd_edit_cat", "cmd_edit_sub", "cmd_del_carta", "cmd_deleteall", "callback_deleteall", "cmd_moverartista", "iniciar_movimento_artista", "studio_moverartista_start", "_montar_lista_artistas_mover", "studio_moverartista_lista_callback", "studio_moverartista_buscar", "studio_moverartista_receber_nome", "studio_moverartista_cancelar", "callback_moverartista", "_salvar_movimento_artista", "cmd_dar_giros", "_teclado_dargiros", "_dar_giros_alvo", "callback_dargiros", "cmd_add_adm", "cmd_add_editor", "cmd_ver_adms", "cmd_rem_adm"]

_INFOADMIN_PAGINAS = [
    """🧭 <b>1/5 · Como navegar no Studio</b>

Abra <code>/studio</code> e use os botões. O painel tem páginas: as setas mudam de página e cada botão abre a área escolhida. Para voltar, use os botões de retorno da própria tela; para encerrar um cadastro, use <code>/cancel</code> quando disponível.

O menu respeita as permissões da equipe. Admins têm acesso conforme suas permissões; editores veem as áreas que receberam. Este guia é restrito a administradores e pode ser aberto de novo com <code>/infoadmin</code>.

🫧 As novidades chegam no privado da equipe em páginas curtas após a atualização entrar no ar. Use <code>/atualizacoes</code> no privado para consultar o último aviso. Cada integrante precisa iniciar o bot e mantê-lo desbloqueado para receber.""",
    """🎴 <b>2/5 · Cadastrar cartas</b>

<code>/addcarta</code> abre o fluxo por botões: categoria → subcategoria → sub-subcategoria opcional → nome → imagem. A regra de tiers segue categoria → subcategoria → sub-subcategoria → nome; o nível mais específico prevalece. Configure pelos botões de categorias ou pela regra do nome no editor da carta. Nomes unitários pulam a escolha de tier.

Para categorias com tiers, escolha <b>Cadastro automático</b> e envie as imagens em sequência; cada imagem recebe o próximo tier livre. Ou escolha <b>Escolher tier</b> para cadastrar uma versão específica. Envie <code>/cancel</code> para parar o cadastro automático. Use <code>/refazerfoto</code> ou <b>Refazer foto anterior</b> para substituir a última imagem que você criou/alterou, mantendo ID e inventários. A última carta é individual por editor. Após substituir, o cadastro retoma o próximo tier. <code>/cancelar</code> durante o refazer mantém a foto anterior e também retoma o cadastro.

Atalho para cadastrar direto: responda à foto/GIF. Para um nome já cadastrado, use <code>/criar nome, tier #tag</code>; por exemplo, <code>/criar Evanora Unlimited, 6 #visualnovel</code>. O bot recupera a localização e a grafia cadastrada. Para um nome novo, informe <code>/criar nome, categoria, subcategoria, tier #tag</code>; exemplo: <code>/criar Angel EDM, Música, Duos, 1 #Ug</code>. O tier SS+ é <b>6</b>. Pode acrescentar a sub-subcategoria entre a subcategoria e o tier. Tags são opcionais.

Para nomes já existentes, letras maiúsculas/minúsculas não importam: o bot mantém a grafia oficial. Nomes novos ficam com a grafia que você digitou. O atalho verifica se o tier já existe. Tags começam com <code>#</code> e são limitadas a três por carta. Sem tags no /criar, a versão acompanha o padrão do nome. Com tags, a lista inteira é personalizada apenas nesse ID. Para nomes novos, as primeiras tags definem o padrão inicial. Veja a página de tags deste guia.""",
    """🛠️ <b>3/5 · Editar e organizar o catálogo</b>

<code>/editcarta</code> abre a busca por ID ou nome; escolha a carta nos botões para editar imagem, tier, tags ou excluir.

<code>/categorias</code> gerencia categorias, subcategorias e grupos por botões. Os atalhos de texto são <code>/listacat</code>, <code>/editcat ID | novo nome</code> e <code>/editsub ID | novo nome</code>. Prefira o painel de categorias para navegar e revisar antes de alterar.

Use <code>/catalogo</code> para conferir as cartas cadastradas e <code>/filtrartier</code> para filtrar por tier. No Studio, <b>Mover artista/personagem</b> transfere o conjunto para outro caminho sem recadastrar as imagens.

Ao tornar um conjunto unitário, escolha aplicar aos existentes ou só aos próximos nomes. No segundo caso, os nomes existentes preservam suas regras. Para padronizar existentes, o bot mantém Tier 1 e remove Tier 2 a SS+ após confirmação. Nomes sem Tier 1 aparecem como pendências; <b>Cadastrar pendentes agora</b> percorre a lista, mostrando nome, caminho e emoji do tier. Nenhuma carta é apagada até resolver a lista e confirmar novamente. Cartas de evento mantêm sua identificação própria.

<code>/delcarta ID</code> exclui uma carta pelo ID; o editor também oferece a exclusão na tela da carta.

<code>/delnome Nome completo</code> mostra a prévia para excluir um nome e todas as suas cartas de uma vez, incluindo tiers e eventos. Sem nome, abre uma lista paginada. Também disponível em <b>Excluir nome completo</b> no Studio e no editor da carta. Exige permissão de cartas e confirmação: remove cópias nos inventários, wishlist, curtidas, marcos e tags padrão desse nome; cancela trocas pendentes. Não pode ser desfeito pelo bot.""",
    """🏷️ <b>4/5 · Tags: padrões e versões</b>

Cada nome tem até <b>3 tags padrão</b>. As cartas acompanham esse padrão automaticamente. Tags não alteram categoria, subcategoria ou sub-subcategoria.

<b>Vários nomes, uma única mensagem:</b>
<code>/tags definir Kuru, Angel, Lucy Bedroque #UG #Duo</code>
Substitui o padrão dos três nomes por essas duas tags. Use uma, duas ou três #tags; separe nomes por vírgulas.

<code>/tags adicionar Kuru, Angel #Duo</code>
Acrescenta ao padrão e mantém as outras tags.
<code>/tags remover Kuru, Angel #UG</code>
Remove só essa tag do padrão.
O limite é verificado antes de confirmar. Se algum nome não existir ou passar de três tags, o comando inteiro é cancelado.

<b>Personalizar uma versão na criação:</b>
<code>/criar Hatsune Miku, 2 #VirtualSinger #LeoNeed</code>
As tags escritas substituem a lista inteira apenas dessa carta. Sem #tags, ela usa o padrão. Se o nome for novo, as tags viram o padrão inicial dele.
No cadastro por botões, envie as #tags na legenda da foto; no automático, elas continuam nas próximas fotos do mesmo nome até encerrar com /cancel ou escolher outro nome. Não há etapa extra obrigatória.

<b>Voltar ao padrão:</b>
<code>/tags restaurar 685, 687</code>
Ou use <b>♻️ Tags padrão</b> no editor da carta. A versão volta a acompanhar mudanças futuras do padrão.
<b>Editar tags</b> em /editcarta altera apenas o ID selecionado; envie <code>limpar</code> para uma exceção sem tags.

Alterar o padrão preserva todas as versões personalizadas. /col, /tag e as informações das cartas usam as tags efetivas de cada versão.

<code>/tags</code> sem argumentos abre o painel em lote. <code>/textos</code> edita textos públicos e do Studio, aceitando formatação e emojis Premium enviados diretamente pelo Telegram.""",
    """🎉 <b>5/5 · Eventos, molduras e equipe</b>

O botão <b>Eventos</b> no Studio cria e configura eventos. As cartas do evento usam as categorias/subcategorias normais; para cadastrar por atalho, responda à imagem com <code>/addcarta-nomedoevento</code> usando o slug/nome do evento. A recompensa, agenda, moldura e ativação são configuradas no menu do evento.

<code>/moldura 1</code> a <code>5</code> salva uma moldura PNG respondida como arquivo; <code>/molduras</code> lista as molduras; <code>/remmoldura 1</code> a <code>5</code> remove uma.

<code>/darmixes</code> adiciona mixes respondendo a alguém ou usando ID/arroba/apelido. <code>/veradms</code> lista a equipe e as permissões. <code>/addadm</code>, <code>/remadm</code> e <code>/addeditor</code> gerenciam funções conforme a hierarquia de acesso. <code>/deleteall</code> apaga o inventário de todos e só pode ser executado por superadmins.""",
]

def _infoadmin_markup(page: int):
    botoes = []
    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"infoadmin|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{len(_INFOADMIN_PAGINAS)}", callback_data="infoadmin|noop"))
    if page + 1 < len(_INFOADMIN_PAGINAS):
        nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"infoadmin|{page+1}"))
    botoes.append(nav)
    botoes.append([InlineKeyboardButton("🎛️ Abrir Studio", callback_data="studio_menu")])
    return InlineKeyboardMarkup(botoes)

async def cmd_infoadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    if not msg or not user:
        return
    if not eh_admin(user.id):
        await msg.reply_text("⛔ O guia <code>/infoadmin</code> está disponível apenas para administradores.", parse_mode="HTML")
        return
    await msg.reply_text(_INFOADMIN_PAGINAS[0], parse_mode="HTML", reply_markup=_infoadmin_markup(0))

async def callback_infoadmin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not eh_admin(query.from_user.id):
        await query.answer("Apenas administradores podem abrir este guia.", show_alert=True)
        return
    if query.data.endswith("|noop"):
        await query.answer()
        return
    page = max(0, min(int(query.data.split("|")[1]), len(_INFOADMIN_PAGINAS) - 1))
    await query.answer()
    await query.edit_message_text(_INFOADMIN_PAGINAS[page], parse_mode="HTML", reply_markup=_infoadmin_markup(page))

async def bloqueio_nao_admin(update: Update) -> bool:
    return not eh_admin(update.effective_user.id)

def _studio_teclado(page: int, user_id: int) -> InlineKeyboardMarkup:
    if not eh_admin(user_id):
        allowed=permissoes_usuario(user_id); page=max(0,min(2,page)); botoes=[]
        routes={"cartas":("➕ Nova carta","studio_go|addcarta","✏️ Editar cartas","studio_go|editcarta"),"categorias":("🗂️ Categorias","studio_go|categorias",None,None),"catalogo":("📚 Catálogo","studio_go|catalogo",None,None),"mover":("📦 Mover artista","studio_go|moverartista",None,None)}
        if page==0:
            for key in ("cartas","categorias","catalogo","mover"):
                if key not in allowed: continue
                a,ca,b,cb=routes[key]; botoes.append([InlineKeyboardButton(a,callback_data=ca)] if not b else [InlineKeyboardButton(a,callback_data=ca),InlineKeyboardButton(b,callback_data=cb)])
            if "cartas" in allowed:
                botoes.append([InlineKeyboardButton("🔎 Filtrar cartas por Tier", callback_data="studio_ui|filter_tier")])
                botoes.append([InlineKeyboardButton("🗑️ Excluir nome completo", callback_data="delnome|page|0")])
        elif page==1:
            if "textos" in allowed: botoes.append([InlineKeyboardButton("📝 Textos públicos",callback_data="studio_go|textos")])
            if "tags" in allowed: botoes.append([InlineKeyboardButton("🏷️ Gerenciar tags",callback_data="studio_ui|tags")])
            if "molduras_eventos" in allowed: botoes.append([InlineKeyboardButton("🖼️ Molduras",callback_data="studio_ui|molduras"),InlineKeyboardButton("🎉 Eventos",callback_data="evento|admin")])
        else:
            if "banimentos" in allowed: botoes.append([InlineKeyboardButton("🚫 Banimentos",callback_data="studio_ui|ban")])
            if "giros" in allowed: botoes.append([InlineKeyboardButton("🎲 Dar mixes",callback_data="studio_ui|help_dargiros")])
        nav=[]
        if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"studio_ui|page|{page-1}"))
        nav.append(InlineKeyboardButton(f"{page+1}/3",callback_data="studio_ui|noop"))
        if page<2: nav.append(InlineKeyboardButton("➡️",callback_data=f"studio_ui|page|{page+1}"))
        botoes.append(nav)
        return InlineKeyboardMarkup(botoes)
    page = max(0, min(2, page))
    botoes = []
    if page == 0:
        botoes = [
            [InlineKeyboardButton("➕ Nova carta", callback_data="studio_go|addcarta"), InlineKeyboardButton("✏️ Editar cartas", callback_data="studio_go|editcarta")],
            [InlineKeyboardButton("🗂️ Categorias", callback_data="studio_go|categorias"), InlineKeyboardButton("📚 Catálogo", callback_data="studio_go|catalogo")],
            [InlineKeyboardButton("📦 Mover artista", callback_data="studio_go|moverartista")],
        ]
        if tem_permissao(user_id, "cartas"):
            botoes.append([InlineKeyboardButton("🔎 Filtrar cartas por Tier", callback_data="studio_ui|filter_tier")])
            botoes.append([InlineKeyboardButton("🗑️ Excluir nome completo", callback_data="delnome|page|0")])
    elif page == 1:
        botoes = [
            [InlineKeyboardButton("📝 Textos públicos", callback_data="studio_go|textos")],
            [InlineKeyboardButton("🖼️ Molduras", callback_data="studio_ui|molduras"), InlineKeyboardButton("🎉 Eventos", callback_data="evento|admin")],
        ]
    else:
        if user_id in SUPER_ADMINS:
            botoes.append([InlineKeyboardButton("👥 Ver administradores", callback_data="studio_ui|admins|0")])
        if tem_permissao(user_id,"banimentos"):
            botoes.append([InlineKeyboardButton("🚫 Banimentos", callback_data="studio_ui|ban")])
        row=[]
        if tem_permissao(user_id,"giros"): row.append(InlineKeyboardButton("🎲 Dar mixes", callback_data="studio_ui|help_dargiros"))
        if user_id in SUPER_ADMINS: row.append(InlineKeyboardButton("🧹 Zerar inventários", callback_data="studio_ui|help_deleteall"))
        if row: botoes.append(row)
    if page == 1:
        botoes.append([InlineKeyboardButton("🏷️ Gerenciar tags",callback_data="studio_ui|tags")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"studio_ui|page|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/3", callback_data="studio_ui|noop"))
    if page < 2:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"studio_ui|page|{page+1}"))
    botoes.append(nav)
    return InlineKeyboardMarkup(botoes)

async def _mostrar_studio(target, user_id: int, page: int = 0):
    editor_only = not eh_admin(user_id)
    texto = obter_texto_publico("studio_inicio_editor" if editor_only else "studio_inicio_admin")
    await target.reply_text(texto, reply_markup=_studio_teclado(page, user_id), parse_mode="HTML")

def _teclado_filtro_tier():
    botoes = []
    linha = []
    for tier in range(1, 7):
        emoji = texto_limpo_botao(obter_emoji_tier(tier))
        linha.append(InlineKeyboardButton(
            f"{emoji} {TIERS_CONFIG[tier]['curto']}",
            callback_data=f"studio_ui|filter_page|{tier}|0",
        ))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    botoes.append([InlineKeyboardButton("⬅️ Voltar ao Studio", callback_data="studio_ui|page|0")])
    return InlineKeyboardMarkup(botoes)

def _listar_cartas_por_tier(tier: int, page: int = 0):
    page_size = 10
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT COUNT(*) FROM cartas c JOIN categorias cat ON cat.id=c.categoria_id
        WHERE c.tier=%s AND c.event_id IS NULL AND ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)=TRUE
    """, (tier,))
    total = cur.fetchone()[0]
    pages = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, pages - 1))
    cur.execute("""
        SELECT c.id, c.nome, cat.id, cat.nome, c.subcategoria_id, sub.nome,
               c.subsubcategoria_id, subsub.nome
        FROM cartas c
        JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias sub ON sub.id=c.subcategoria_id
        LEFT JOIN subsubcategorias subsub ON subsub.id=c.subsubcategoria_id
        WHERE c.tier=%s AND c.event_id IS NULL AND ecco_usa_tiers(c.categoria_id,c.subcategoria_id,c.subsubcategoria_id,c.nome,c.event_id)=TRUE
        ORDER BY cat.nome, sub.nome NULLS FIRST, subsub.nome NULLS FIRST, c.nome, c.id
        LIMIT %s OFFSET %s
    """, (tier, page_size, page * page_size))
    cartas = cur.fetchall()
    cur.close(); conn.close()

    linhas = [f"🔎 <b>Cartas {esc(TIERS_CONFIG[tier]['nome'])}</b> — {total} no catálogo"]
    if cartas:
        for carta_id, nome, cat_id, cat_nome, sub_id, sub_nome, subsub_id, subsub_nome in cartas:
            _, local = formatar_local_carta(cat_id, cat_nome, sub_id, sub_nome, subsub_id, subsub_nome)
            linhas.append(f"• <code>#{carta_id}</code> {esc(nome)} — {local}")
    else:
        linhas.append("Nenhuma carta cadastrada neste tier.")
    linhas.append("\nUse <code>/editcarta ID</code> para editar uma carta da lista.")

    botoes = []
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️", callback_data=f"studio_ui|filter_page|{tier}|{page-1}"))
        nav.append(InlineKeyboardButton(f"{page+1}/{pages}", callback_data="studio_ui|filter_noop"))
        if page + 1 < pages:
            nav.append(InlineKeyboardButton("➡️", callback_data=f"studio_ui|filter_page|{tier}|{page+1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("🔄 Escolher outro tier", callback_data="studio_ui|filter_tier")])
    botoes.append([InlineKeyboardButton("⬅️ Voltar ao Studio", callback_data="studio_ui|page|0")])
    return "\n".join(linhas), InlineKeyboardMarkup(botoes)

async def studio_filter_tier_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    msg = update.effective_message
    if not user or not msg or not tem_permissao(user.id, "cartas"):
        if msg:
            await msg.reply_text("Esse filtro está disponível para editores com acesso a cartas.")
        return
    if not context.args:
        await msg.reply_text("🔎 <b>Filtrar cartas por Tier</b>\nEscolha um tier:", reply_markup=_teclado_filtro_tier(), parse_mode="HTML")
        return
    argumento = context.args[0].strip().upper()
    tier = 6 if argumento in ("SS", "SS+") else (int(argumento) if argumento.isdigit() and 1 <= int(argumento) <= 5 else None)
    if tier not in TIERS_CONFIG:
        await msg.reply_text("Use <code>/filtrartier</code> para escolher por botão, um número de <code>1</code> a <code>5</code> ou <code>SS+</code>.", parse_mode="HTML")
        return
    texto, teclado = _listar_cartas_por_tier(tier, 0)
    await msg.reply_text(texto, reply_markup=teclado, parse_mode="HTML")

async def studio_ui_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if not eh_editor(q.from_user.id):
        await q.answer("Apenas equipe autorizada.", show_alert=True); return
    p = q.data.split("|"); action = p[1]
    permission_by_action={"tags":"tags","molduras":"molduras_eventos","molduratri":"molduras_eventos","moldurafile":"molduras_eventos","molduradel":"molduras_eventos","ban":"banimentos","bansearch":"banimentos","banpage":"banimentos","banconfirm":"banimentos","unban":"banimentos","help_dargiros":"giros","admins":"equipe","filter_tier":"cartas","filter_page":"cartas","filter_noop":"cartas"}
    required=permission_by_action.get(action)
    if required == "equipe":
        if q.from_user.id not in SUPER_ADMINS:
            await q.answer("Somente o superadministrador pode gerenciar a equipe.",show_alert=True); return
    elif required and not tem_permissao(q.from_user.id,required):
        await q.answer("Você não tem essa permissão.",show_alert=True); return
    elif action not in ("noop","page","team","teamadd","perm") and not eh_admin(q.from_user.id) and not required:
        await q.answer("Você não tem essa permissão.",show_alert=True); return
    if action == "noop":
        await q.answer(); return
    if action == "filter_noop":
        await q.answer(); return
    if action == "filter_tier":
        await q.answer()
        await q.edit_message_text("🔎 <b>Filtrar cartas por Tier</b>\nEscolha um tier:", reply_markup=_teclado_filtro_tier(), parse_mode="HTML")
        return
    if action == "filter_page":
        tier, page = int(p[2]), int(p[3])
        if tier not in TIERS_CONFIG:
            await q.answer("Tier inválido.", show_alert=True); return
        texto, teclado = _listar_cartas_por_tier(tier, page)
        await q.answer()
        await q.edit_message_text(texto, reply_markup=teclado, parse_mode="HTML")
        return
    if action == "page":
        page = int(p[2]); await q.answer()
        if eh_admin(q.from_user.id):
            texto = renderizar_template(obter_texto_publico("studio_pagina"),pagina=page+1)
            await q.edit_message_text(texto, reply_markup=_studio_teclado(page, q.from_user.id), parse_mode="HTML")
        else:
            await q.edit_message_text("📝 Studio · Acesso parcial", reply_markup=_studio_teclado(page, q.from_user.id))
        return
    if action == "molduras":
        if not eh_admin(q.from_user.id):
            await q.answer("Apenas administradores.", show_alert=True); return
        conn=get_db(); cur=conn.cursor(); cur.execute("SELECT tier FROM molduras"); active={r[0] for r in cur.fetchall()}; cur.close(); conn.close()
        rows=[[InlineKeyboardButton(f"{'✅' if t in active else '➕'} {TIERS_CONFIG[t]['nome']}",callback_data=f"studio_ui|molduratri|{t}")] for t in range(1,7)]
        rows.append([InlineKeyboardButton("⬅️ Studio",callback_data="studio_ui|page|1")])
        await q.answer(); await q.edit_message_text("🖼️ <b>Molduras por tier</b>\nEscolha um tier para enviar/substituir a moldura. O arquivo precisa ser PNG.",reply_markup=InlineKeyboardMarkup(rows),parse_mode="HTML"); return
    if action == "tags":
        await q.answer(); await _tagadm_home(q,0); return
    if action == "molduratri":
        tier=int(p[2]); conn=get_db(); cur=conn.cursor(); cur.execute("SELECT 1 FROM molduras WHERE tier=%s",(tier,)); active=cur.fetchone() is not None; cur.close(); conn.close()
        buttons=[[InlineKeyboardButton("📤 Enviar/substituir PNG",callback_data=f"studio_ui|moldurafile|{tier}")]]
        if active: buttons.append([InlineKeyboardButton("🗑 Remover moldura",callback_data=f"studio_ui|molduradel|{tier}")])
        buttons.append([InlineKeyboardButton("⬅️ Voltar",callback_data="studio_ui|molduras")])
        await q.answer(); await q.edit_message_text(f"Moldura de <b>{TIERS_CONFIG[tier]['nome']}</b>",reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML"); return
    if action == "moldurafile":
        tier=int(p[2]); context.user_data["studio_moldura_pendente"] = tier; await q.answer()
        await q.message.reply_text(f"Envie um arquivo PNG para definir a moldura de {TIERS_CONFIG[tier]['nome']}."); return
    if action == "molduradel":
        tier=int(p[2]); conn=get_db(); cur=conn.cursor(); cur.execute("DELETE FROM molduras WHERE tier=%s",(tier,)); conn.commit(); cur.close(); conn.close()
        count=await _regenerar_cartas_moldura_tier(context,tier,None,q.message.chat_id)
        await q.answer("Moldura removida."); await q.message.reply_text(f"Moldura removida; {count} carta(s) restauradas à imagem original."); return
    if action == "admins":
        await _mostrar_lista_admins(q, int(p[2])); return
    if action == "team":
        await _mostrar_permissoes_equipe(q,int(p[2])); return
    if action == "teamadd":
        if q.from_user.id not in SUPER_ADMINS:
            await q.answer("Somente o superadministrador pode adicionar pessoas à equipe.",show_alert=True); return
        context.user_data["equipe_add_pendente"] = True
        await q.answer(); await q.message.reply_text("Envie o ID numérico da pessoa para adicionar à equipe. Depois você define a função e as permissões pelos botões.")
        return
    if action == "perm":
        if q.from_user.id not in SUPER_ADMINS:
            await q.answer("Somente o superadministrador pode alterar permissões.",show_alert=True); return
        target=int(p[2]); key=p[3]
        if target in SUPER_ADMINS:
            await q.answer("O superadministrador principal não pode ser alterado.",show_alert=True); return
        conn=get_db(); cur=conn.cursor()
        if key == "remove":
            cur.execute("DELETE FROM admins WHERE user_id=%s",(target,))
        elif key.startswith("role_"):
            role=key[5:]
            if role in ("admin","editor","parcial"):
                cur.execute("INSERT INTO admins(user_id,funcao) VALUES(%s,%s) ON CONFLICT(user_id) DO UPDATE SET funcao=EXCLUDED.funcao",(target,role))
                if role == "editor":
                    cur.execute("INSERT INTO admin_permissoes(user_id,permissao) VALUES(%s,'textos'),(%s,'tags') ON CONFLICT DO NOTHING",(target,target))
        elif key in PERMISSOES_EQUIPE:
            cur.execute("SELECT 1 FROM admin_permissoes WHERE user_id=%s AND permissao=%s",(target,key))
            if cur.fetchone(): cur.execute("DELETE FROM admin_permissoes WHERE user_id=%s AND permissao=%s",(target,key))
            else: cur.execute("INSERT INTO admin_permissoes(user_id,permissao) VALUES(%s,%s) ON CONFLICT DO NOTHING",(target,key))
        conn.commit(); cur.close(); conn.close()
        await _mostrar_permissoes_equipe(q,target); return
    if action == "ban":
        if not eh_admin(q.from_user.id):
            await q.answer("Apenas administradores.", show_alert=True); return
        await _mostrar_banimentos(q,0); return
    if action == "bansearch":
        context.user_data["studio_ban_busca"] = True; await q.answer(); await q.message.reply_text("Pesquise pelo @, apelido ou ID do jogador:"); return
    if action == "banpage":
        await _mostrar_banimentos(q,int(p[2])); return
    if action in ("banconfirm","unban"):
        if not eh_admin(q.from_user.id):
            await q.answer("Apenas administradores.", show_alert=True); return
        uid=int(p[2]); conn=get_db(); cur=conn.cursor()
        if action == "banconfirm":
            cur.execute("INSERT INTO banimentos(user_id,aplicado_por) VALUES(%s,%s) ON CONFLICT(user_id) DO NOTHING",(uid,q.from_user.id))
        else:
            cur.execute("DELETE FROM banimentos WHERE user_id=%s",(uid,))
        conn.commit(); cur.close(); conn.close(); await q.answer("Banimento atualizado."); await _mostrar_banimentos(q,0); return
    if action in ("help_dargiros","help_deleteall"):
        command="/darmixes qtd (respondendo à pessoa) ou /darmixes ID qtd" if action=="help_dargiros" else "/deleteall"
        await q.answer(); await q.message.reply_text(f"Use {command}."); return

async def _mostrar_lista_admins(q, page: int = 0):
    if q.from_user.id not in SUPER_ADMINS:
        await q.answer("Somente o superadministrador pode gerenciar permissões da equipe.", show_alert=True); return
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT a.user_id,a.funcao,u.username FROM admins a LEFT JOIN usuarios u ON u.user_id=a.user_id ORDER BY a.funcao,a.user_id")
    rows=cur.fetchall(); cur.close(); conn.close()
    for sid in SUPER_ADMINS:
        if not any(r[0]==sid for r in rows):
            conn=get_db(); cur=conn.cursor(); cur.execute("SELECT username FROM usuarios WHERE user_id=%s",(sid,)); user_row=cur.fetchone(); cur.close(); conn.close()
            rows.insert(0,(sid,"admin",user_row[0] if user_row else None))
    size=10; pages=max(1,(len(rows)+size-1)//size); page=max(0,min(page,pages-1)); chunk=rows[page*size:(page+1)*size]
    lines=["👥 <b>Equipe do bot</b>"]
    for uid,role,username in chunk:
        role_label={"admin":"Admin (acesso completo)","editor":"Editor","parcial":"Acesso parcial"}.get(role,role)
        lines.append(f"• <code>{uid}</code> · {('@'+username) if username else 'sem @'} · {role_label}")
    buttons=[]
    for uid,role,username in chunk:
        label = username and f"@{username}" or str(uid)
        buttons.append([InlineKeyboardButton(f"⚙️ {label} · {role}",callback_data=f"studio_ui|team|{uid}")])
    nav=[]
    if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"studio_ui|admins|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data="studio_ui|noop"))
    if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"studio_ui|admins|{page+1}"))
    buttons.append(nav)
    buttons.append([InlineKeyboardButton("➕ Adicionar pessoa",callback_data="studio_ui|teamadd")])
    buttons.append([InlineKeyboardButton("⬅️ Studio",callback_data="studio_ui|page|2")])
    await q.answer(); await q.edit_message_text("\n".join(lines),reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def _mostrar_permissoes_equipe(q, user_id: int):
    if q.from_user.id not in SUPER_ADMINS:
        await q.answer("Somente o superadministrador pode alterar a equipe.",show_alert=True); return
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT funcao FROM admins WHERE user_id=%s",(user_id,)); row=cur.fetchone()
    cur.execute("SELECT permissao FROM admin_permissoes WHERE user_id=%s",(user_id,)); enabled={r[0] for r in cur.fetchall()}
    cur.close(); conn.close()
    if user_id in SUPER_ADMINS:
        await q.answer("O superadministrador principal é fixo.",show_alert=True); return
    if not row:
        await q.answer("Pessoa não encontrada na equipe.",show_alert=True); return
    role=row[0]
    buttons=[[InlineKeyboardButton(("✅ " if role=="admin" else "⬜ ")+"Administrador • acesso completo",callback_data=f"studio_ui|perm|{user_id}|role_admin")],
             [InlineKeyboardButton(("✅ " if role=="editor" else "⬜ ")+"Editor • textos e tags",callback_data=f"studio_ui|perm|{user_id}|role_editor")],
             [InlineKeyboardButton(("✅ " if role=="parcial" else "⬜ ")+"Acesso parcial",callback_data=f"studio_ui|perm|{user_id}|role_parcial")]]
    for key,label in PERMISSOES_EQUIPE.items():
        buttons.append([InlineKeyboardButton(("✅ " if key in enabled else "▫️ ")+label,callback_data=f"studio_ui|perm|{user_id}|{key}")])
    buttons.append([InlineKeyboardButton("🗑 Remover da equipe",callback_data=f"studio_ui|perm|{user_id}|remove")])
    buttons.append([InlineKeyboardButton("🔒 Delegar equipe e zerar inventários: exclusivo do superadministrador",callback_data="studio_ui|noop")])
    buttons.append([InlineKeyboardButton("⬅️ Voltar à equipe",callback_data="studio_ui|admins|0")])
    await q.answer(); await q.edit_message_text(f"⚙️ <b>Permissões de <code>{user_id}</code></b>\nFunção atual: <b>{esc(role)}</b>\nToque para alternar a função ou uma permissão.",reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def _mostrar_banimentos(q, page: int = 0):
    if not tem_permissao(q.from_user.id,"banimentos"):
        await q.answer("Você não tem permissão para gerenciar banimentos.", show_alert=True); return
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT b.user_id,u.username,u.apelido FROM banimentos b LEFT JOIN usuarios u ON u.user_id=b.user_id ORDER BY b.criado_em DESC")
    rows=cur.fetchall(); cur.close(); conn.close()
    size=10; pages=max(1,(len(rows)+size-1)//size); page=max(0,min(page,pages-1)); chunk=rows[page*size:(page+1)*size]
    buttons=[[InlineKeyboardButton(f"Desbanir {alias or ('@'+username if username else uid)} · {uid}",callback_data=f"studio_ui|unban|{uid}")] for uid,username,alias in chunk]
    buttons.append([InlineKeyboardButton("🔍 Banir jogador",callback_data="studio_ui|bansearch")])
    nav=[]
    if page: nav.append(InlineKeyboardButton("⬅️",callback_data=f"studio_ui|banpage|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{pages}",callback_data="studio_ui|noop"))
    if page+1<pages: nav.append(InlineKeyboardButton("➡️",callback_data=f"studio_ui|banpage|{page+1}"))
    buttons.append(nav); buttons.append([InlineKeyboardButton("⬅️ Studio",callback_data="studio_ui|page|2")])
    await q.answer(); await q.edit_message_text("🚫 <b>Banimentos</b>\nEscolha um jogador banido para remover o bloqueio ou pesquise para banir.",reply_markup=InlineKeyboardMarkup(buttons),parse_mode="HTML")

async def handler_banimento_pesquisa(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message; uid=update.effective_user.id
    if not context.user_data.get("studio_ban_busca") or not msg or not msg.text: return False
    context.user_data["studio_ban_busca"]=False
    alvo=await _buscar_usuario_perfil(msg.text.strip())
    if not alvo:
        await msg.reply_text("Não encontrei essa pessoa. Ela precisa ter iniciado o bot."); return True
    if eh_editor(alvo):
        await msg.reply_text("Não é possível banir um administrador."); return True
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT username,apelido FROM usuarios WHERE user_id=%s",(alvo,)); row=cur.fetchone(); cur.close(); conn.close()
    nome=(row[1] or ("@"+row[0] if row and row[0] else str(alvo))) if row else str(alvo)
    await msg.reply_text(f"Banir <b>{esc(nome)}</b> (<code>{alvo}</code>) do uso do bot?",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🚫 Confirmar banimento",callback_data=f"studio_ui|banconfirm|{alvo}")],[InlineKeyboardButton("Cancelar",callback_data="studio_ui|ban")]]),parse_mode="HTML")
    return True

async def handler_usuario_banido(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user=update.effective_user
    if not user: return
    if eh_admin(user.id): return
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT 1 FROM banimentos WHERE user_id=%s",(user.id,)); banned=cur.fetchone() is not None; cur.close(); conn.close()
    if not banned: return
    if update.callback_query:
        await update.callback_query.answer("Seu acesso ao bot foi bloqueado.",show_alert=True)
    elif update.effective_chat and update.effective_chat.type=="private" and update.effective_message:
        await update.effective_message.reply_text("Seu acesso ao bot foi bloqueado.")
    raise ApplicationHandlerStop

async def handler_studio_moldura_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    tier=context.user_data.get("studio_moldura_pendente"); msg=update.effective_message
    if tier is None or not tem_permissao(update.effective_user.id,"molduras_eventos"): return False
    if not msg or not msg.document or not msg.document.mime_type or "png" not in msg.document.mime_type.lower():
        await msg.reply_text("Envie a moldura como arquivo PNG transparente."); return True
    tg=await context.bot.get_file(msg.document.file_id); buf=io.BytesIO(); await tg.download_to_memory(buf); png=buf.getvalue()
    conn=get_db(); cur=conn.cursor(); cur.execute("INSERT INTO molduras(tier,png_bytes) VALUES(%s,%s) ON CONFLICT(tier) DO UPDATE SET png_bytes=EXCLUDED.png_bytes",(tier,psycopg2.Binary(png))); conn.commit(); cur.close(); conn.close()
    count=await _regenerar_cartas_moldura_tier(context,tier,png,msg.chat_id)
    context.user_data.pop("studio_moldura_pendente",None)
    await msg.reply_text(f"Moldura de {TIERS_CONFIG[tier]['nome']} salva e aplicada em {count} carta(s).")
    return True

async def cmd_studio_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not eh_editor(update.effective_user.id):
        return
    await _mostrar_studio(update.effective_message, update.effective_user.id, 0)
    return
    texto = (
        "🎛️ <b>Ecco-Mix Studio (Painel Admin)</b>\n\n"
        "<b>Criar & Gerenciar Cartas:</b>\n"
        f"• /addcarta — Assistente interativo com botões (Categoria → Subcategoria → Grupo → Nome → Foto {LARGURA_CARTA}×{ALTURA_CARTA} → Tier)\n"
        "• /editcarta (ou <code>/editcarta ID</code>) — Assistente com botões e paginação para editar cartas\n"
        "• /catalogo — Listar cartas por categoria/subcategoria/grupo com paginação\n"
        "• /delcarta <code>ID</code> — Excluir uma carta\n\n"
        "<b>Textos Públicos, GIF do /start & Emojis Premium:</b>\n"
        "• /textos — Editar textos públicos, <code>/comandos</code>, GIF do <code>/start</code> e emojis Premium dos Tiers\n\n"
        "<b>Molduras PNG por Tier (Opcional):</b>\n"
        "• /moldura <code>1 a 5</code> — Responda a um arquivo <b>.PNG transparente</b> para definir a moldura daquele Tier\n"
        "• /molduras — Ver quais Tiers têm moldura ativa\n"
        "• /remmoldura <code>1 a 5</code> — Remover moldura de um Tier\n\n"
        "<b>Categorias, Subcategorias & Grupos:</b>\n"
        "• /categorias — Gerenciar categorias, subcategorias e grupos (sub-subcategorias) por botões\n"
        "• /listacat — Ver lista rápida de IDs e nomes\n"
        "• /editcat <code>ID | NovoNome</code> — Atalho para renomear categoria\n"
        "• /editsub <code>ID | NovoNome</code> — Atalho para renomear subcategoria\n\n"
        "<b>Mixes & Equipe:</b>\n"
        "• /darmixes <code>qtd</code> (respondendo a alguém) ou <code>ID qtd</code>\n"
        "• /deleteall — Zerar as cartas obtidas por todos (com confirmação)\n"
        "• /addadm <code>ID</code> (ou responda a alguém) — Adicionar admin\n"
        "• /remadm <code>ID</code> — Remover admin"
    )
    botoes = [
        [
            InlineKeyboardButton("➕ Nova Carta", callback_data="studio_go|addcarta"),
            InlineKeyboardButton("🛠️ Editar Carta", callback_data="studio_go|editcarta"),
        ],
        [
            InlineKeyboardButton("📂 Categorias & Grupos", callback_data="studio_go|categorias"),
            InlineKeyboardButton("📝 Textos & /start", callback_data="studio_go|textos"),
        ],
        [
            InlineKeyboardButton("📜 Catálogo", callback_data="studio_go|catalogo"),
            InlineKeyboardButton("📦 Mover artista/personagem", callback_data="studio_go|moverartista"),
        ],
    ]
    botoes.append([InlineKeyboardButton("🎉 Eventos", callback_data="evento|admin")])
    await update.effective_message.reply_text(texto, reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML")

async def studio_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not eh_editor(query.from_user.id):
        await query.answer("Apenas a equipe autorizada pode abrir o Studio.", show_alert=True)
        return
    await query.answer()
    texto_studio = obter_texto_publico("studio_inicio_admin" if eh_admin(query.from_user.id) else "studio_inicio_editor")
    await query.edit_message_text(texto_studio, reply_markup=_studio_teclado(0, query.from_user.id), parse_mode="HTML")
    return
    teclado = InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Nova carta", callback_data="studio_go|addcarta"), InlineKeyboardButton("✏️ Editar cartas", callback_data="studio_go|editcarta")],
        [InlineKeyboardButton("📂 Categorias & grupos", callback_data="studio_go|categorias"), InlineKeyboardButton("📝 Textos públicos", callback_data="studio_go|textos")],
        [InlineKeyboardButton("📚 Catálogo", callback_data="studio_go|catalogo"), InlineKeyboardButton("📦 Mover artista", callback_data="studio_go|moverartista")],
    ])
    teclado.inline_keyboard.append([InlineKeyboardButton("🎉 Eventos", callback_data="evento|admin")])
    await query.answer()
    await query.edit_message_text("🛠️ <b>Ecco-Mix Studio</b>\n\nEscolha o que deseja fazer:", reply_markup=teclado, parse_mode="HTML")

async def cmd_set_moldura(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    try:
        tier = int(context.args[0])
        if tier not in TIERS_CONFIG:
            raise ValueError
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: responda a um arquivo <b>.PNG</b> (sem comprimir) com <code>/moldura 1</code> a <code>5</code>.", parse_mode="HTML")
        return

    reply = update.message.reply_to_message
    if not reply or not reply.document or not reply.document.mime_type or "png" not in reply.document.mime_type.lower():
        await update.message.reply_text(
            f"⚠️ Para manter o fundo transparente, envie a moldura como <b>Arquivo (.PNG)</b> (não como foto comprimida) e responda a ela com <code>/moldura {tier}</code>.",
            parse_mode="HTML"
        )
        return

    tg_file = await context.bot.get_file(reply.document.file_id)
    buf = io.BytesIO()
    await tg_file.download_to_memory(buf)
    png_bytes = buf.getvalue()

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO molduras (tier, png_bytes) VALUES (%s, %s)
        ON CONFLICT (tier) DO UPDATE SET png_bytes = EXCLUDED.png_bytes
    """, (tier, psycopg2.Binary(png_bytes)))
    conn.commit()
    cur.close()
    conn.close()

    await update.message.reply_text(
        f"✅ Moldura PNG salva para <b>{TIERS_CONFIG[tier]['nome']}</b>!\n"
        f"Todas as novas fotos enviadas nesse Tier receberão essa moldura em {LARGURA_CARTA}×{ALTURA_CARTA}.",
        parse_mode="HTML"
    )

    total_atualizadas = await _regenerar_cartas_moldura_tier(context, tier, png_bytes, update.effective_chat.id)
    await update.message.reply_text(f"Moldura salva e aplicada em {total_atualizadas} carta(s) existente(s) do {TIERS_CONFIG[tier]['nome']}.")
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT file_id FROM cartas WHERE tier=%s AND event_id IS NULL AND media_type='photo' ORDER BY id LIMIT 1", (tier,))
    amostra = cur.fetchone()
    cur.close()
    conn.close()
    if amostra:
        await context.bot.send_photo(chat_id=update.effective_chat.id, photo=amostra[0], caption=f"Prévia — {TIERS_CONFIG[tier]['nome']}")

async def cmd_rem_moldura(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    try:
        tier = int(context.args[0])
        if tier not in TIERS_CONFIG:
            raise ValueError
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: <code>/remmoldura 1</code> a <code>5</code>", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM molduras WHERE tier = %s", (tier,))
    conn.commit()
    cur.close()
    conn.close()

    await update.message.reply_text(f"🗑️ Moldura removida de <b>{TIERS_CONFIG[tier]['nome']}</b>.", parse_mode="HTML")

    atualizadas = await _regenerar_cartas_moldura_tier(context, tier, None, update.effective_chat.id)
    await update.message.reply_text(f"Moldura removida; {atualizadas} carta(s) restauradas da imagem original.")

async def cmd_status_molduras(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT tier FROM molduras")
    ativas = {r[0] for r in cur.fetchall()}
    cur.close()
    conn.close()

    linhas = ["🖼️ <b>Status das Molduras PNG</b>\n"]
    for t in range(1, 7):
        status = "✅ Moldura PNG ativa" if t in ativas else f"➖ Sem moldura (apenas {LARGURA_CARTA}×{ALTURA_CARTA})"
        linhas.append(f"• <b>{TIERS_CONFIG[t]['nome']}:</b> {status}")

    await update.message.reply_text("\n".join(linhas), parse_mode="HTML")

async def cmd_lista_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias ORDER BY id ASC")
    cats = cur.fetchall()
    cur.execute("SELECT id, categoria_id, nome FROM subcategorias ORDER BY id ASC")
    subs = cur.fetchall()
    cur.execute("SELECT id, subcategoria_id, nome FROM subsubcategorias ORDER BY id ASC")
    subsubs = cur.fetchall()
    cur.close()
    conn.close()

    mapa_subsubs = {}
    for ssid, sid, ssnome in subsubs:
        mapa_subsubs.setdefault(sid, []).append(f"<code>[{ssid}]</code> {esc(ssnome)}")

    mapa_subs = {}
    for sid, cid, snome in subs:
        item = f"<code>[{sid}]</code> {esc(snome)}"
        if sid in mapa_subsubs:
            item += f" ({', '.join(mapa_subsubs[sid])})"
        mapa_subs.setdefault(cid, []).append(item)

    linhas = ["📂 <b>Categorias, Subcategorias & Grupos</b>\n"]
    for cid, cnome in cats:
        linhas.append(f"• <code>[{cid}]</code> <b>{esc(cnome)}</b>")
        if cid in mapa_subs:
            linhas.append(f"   ↳ {', '.join(mapa_subs[cid])}")

    await update.message.reply_text("\n".join(linhas)[:4000], parse_mode="HTML")

async def cmd_edit_cat(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    partes = [p.strip() for p in " ".join(context.args).split("|")]
    if len(partes) != 2 or not partes[0].isdigit():
        await update.message.reply_text("Uso: <code>/editcat ID | Novo Nome</code>", parse_mode="HTML")
        return

    cid, novo_nome = int(partes[0]), partes[1]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE categorias SET nome = %s WHERE id = %s", (novo_nome, cid))
    alterados = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()

    if alterados:
        await update.message.reply_text(f"✅ Categoria <code>{cid}</code> renomeada para <b>{esc(novo_nome)}</b>.", parse_mode="HTML")
    else:
        await update.message.reply_text("ID de categoria não encontrado.")

async def cmd_edit_sub(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    partes = [p.strip() for p in " ".join(context.args).split("|")]
    if len(partes) != 2 or not partes[0].isdigit():
        await update.message.reply_text("Uso: <code>/editsub ID | Novo Nome</code>", parse_mode="HTML")
        return

    sid, novo_nome = int(partes[0]), partes[1]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("UPDATE subcategorias SET nome = %s WHERE id = %s", (novo_nome, sid))
    alterados = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()

    if alterados:
        await update.message.reply_text(f"✅ Subcategoria <code>{sid}</code> renomeada para <b>{esc(novo_nome)}</b>.", parse_mode="HTML")
    else:
        await update.message.reply_text("ID de subcategoria não encontrado.")

async def cmd_del_carta(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if await bloqueio_nao_admin(update):
        return

    try:
        cid = int(context.args[0].replace("#", ""))
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: <code>/delcarta ID</code>", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM cartas WHERE id = %s", (cid,))
    apagou = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()

    if apagou:
        await update.message.reply_text(f"🗑️ Carta <code>#{cid}</code> excluída.", parse_mode="HTML")
    else:
        await update.message.reply_text("Carta não encontrada.")

async def cmd_deleteall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in SUPER_ADMINS:
        await update.effective_message.reply_text("Somente o administrador principal pode zerar o histórico de cartas de todos.")
        return
    teclado = InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🗑️ Apagar coleções de todos", callback_data="deleteall|confirm"),
            InlineKeyboardButton("Cancelar", callback_data="deleteall|cancel"),
        ]
    ])
    await update.effective_message.reply_text(
        "⚠️ Isso vai zerar as cartas obtidas por todos e cancelar as trocas pendentes. As cartas cadastradas e os giros permanecem. Confirmar?",
        reply_markup=teclado,
    )

async def callback_deleteall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query.from_user.id not in SUPER_ADMINS:
        await query.answer("Somente o administrador principal pode zerar o histórico de cartas de todos.", show_alert=True)
        return
    if query.data == "deleteall|cancel":
        await query.answer("Cancelado.")
        await query.edit_message_text("Operação cancelada; as coleções continuam intactas.")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM inventario")
    apagados = cur.rowcount
    cur.execute("DELETE FROM trocas WHERE status = 'pendente'")
    trocas_canceladas = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    await query.answer("Coleções zeradas.")
    await query.edit_message_text(
        f"✅ Coleções zeradas: {apagados} registros de inventário removidos e {trocas_canceladas} trocas pendentes canceladas. As cartas cadastradas continuam no catálogo."
    )

async def cmd_moverartista(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or not tem_permissao(update.effective_user.id,"mover"):
        if msg: await msg.reply_text("Você não tem permissão para mover artistas/personagens.")
        return
    nome = " ".join(context.args).strip()
    if not nome:
        await msg.reply_text("Informe o nome do artista/personagem. Você também pode iniciar pelo botão no Studio.", parse_mode="HTML")
        return

    await iniciar_movimento_artista(msg, update.effective_user.id, context, nome)

async def iniciar_movimento_artista(msg, user_id: int, context: ContextTypes.DEFAULT_TYPE, nome: str):

    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT c.id, c.nome, c.tier, cat.nome, sub.nome, subsub.nome
        FROM cartas c
        JOIN categorias cat ON cat.id = c.categoria_id
        LEFT JOIN subcategorias sub ON sub.id = c.subcategoria_id
        LEFT JOIN subsubcategorias subsub ON subsub.id = c.subsubcategoria_id
        WHERE LOWER(TRIM(c.nome)) = LOWER(TRIM(%s))
        ORDER BY c.tier, c.id
    """, (nome,))
    cartas = cur.fetchall()
    cur.close()
    conn.close()
    if not cartas:
        await msg.reply_text(f"Não encontrei cartas cadastradas com o nome <b>{esc(nome)}</b>.", parse_mode="HTML")
        return

    context.user_data["mv_artist_admin"] = user_id
    context.user_data["mv_artist_chat"] = msg.chat_id
    context.user_data["mv_artist_name"] = cartas[0][1]
    context.user_data["mv_artist_ids"] = [row[0] for row in cartas]
    context.user_data["mv_artist_tiers"] = sorted({row[2] for row in cartas})
    caminhos = sorted({" / ".join(x for x in row[3:] if x) for row in cartas})
    resumo = (
        f"📦 <b>{esc(cartas[0][1])}</b>: {len(cartas)} carta(s), "
        f"tiers {', '.join(str(t) for t in context.user_data['mv_artist_tiers'])}\n"
        f"Local atual: {esc('; '.join(caminhos))}\n\nEscolha a categoria de destino:"
    )
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, nome FROM categorias ORDER BY nome")
    categorias = cur.fetchall()
    cur.close()
    conn.close()
    botoes = []
    linha = []
    for cat_id, cat_nome in categorias:
        linha.append(InlineKeyboardButton(cat_nome[:50], callback_data=f"mvartist|cat|{cat_id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    botoes.append([InlineKeyboardButton("Cancelar", callback_data="mvartist|cancel")])
    await msg.reply_text(resumo, reply_markup=InlineKeyboardMarkup(botoes), parse_mode="HTML")

async def studio_moverartista_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not tem_permissao(query.from_user.id,"mover"):
        await query.answer("Apenas administradores podem mover cartas.", show_alert=True)
        return ConversationHandler.END
    context.user_data.clear()
    context.user_data["mv_artist_admin"] = query.from_user.id
    context.user_data["mv_artist_chat"] = query.message.chat_id
    texto, markup = _montar_lista_artistas_mover(0)
    await query.answer()
    await query.message.reply_text(texto, reply_markup=markup, parse_mode="HTML")
    return MV_ARTIST_NAME

def _montar_lista_artistas_mover(page: int, busca: str = ""):
    page_size = 10
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(DISTINCT LOWER(TRIM(nome))) FROM cartas WHERE nome ILIKE %s",(f"%{busca}%",))
    total = cur.fetchone()[0]
    total_paginas = max(1, (total + page_size - 1) // page_size)
    page = max(0, min(page, total_paginas - 1))
    cur.execute("""
        SELECT MIN(id), MIN(nome), COUNT(*)
        FROM cartas WHERE nome ILIKE %s
        GROUP BY LOWER(TRIM(nome))
        ORDER BY LOWER(MIN(nome))
        LIMIT %s OFFSET %s
    """, (f"%{busca}%", page_size, page * page_size))
    artistas = cur.fetchall()
    cur.close()
    conn.close()

    botoes = []
    linha = []
    for carta_id, nome, qtd in artistas:
        linha.append(InlineKeyboardButton(f"{nome[:42]} ({qtd})", callback_data=f"mvlist|pick|{carta_id}"))
        if len(linha) == 2:
            botoes.append(linha)
            linha = []
    if linha:
        botoes.append(linha)
    botoes.append([InlineKeyboardButton("🔍 Pesquisar artista/personagem", callback_data="mvlist|search")])
    if total_paginas > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("⬅️ Anterior", callback_data=f"mvlist|page|{page - 1}"))
        nav.append(InlineKeyboardButton(f"{page + 1}/{total_paginas}", callback_data="mvlist|noop"))
        if page + 1 < total_paginas:
            nav.append(InlineKeyboardButton("Próxima ➡️", callback_data=f"mvlist|page|{page + 1}"))
        botoes.append(nav)
    botoes.append([InlineKeyboardButton("Cancelar", callback_data="mvlist|cancel")])
    texto = "📦 <b>Mover artista/personagem</b>\n\nEscolha nas cartas quem deseja mover:"
    return texto, InlineKeyboardMarkup(botoes)

async def studio_moverartista_lista_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not tem_permissao(query.from_user.id,"mover") or context.user_data.get("mv_artist_admin") != query.from_user.id:
        await query.answer("Esse menu pertence a outro admin.", show_alert=True)
        return ConversationHandler.END
    partes = query.data.split("|")
    acao = partes[1]
    if acao == "cancel":
        await query.answer("Cancelado.")
        await query.edit_message_text("Movimentação cancelada.")
        context.user_data.clear()
        return ConversationHandler.END
    if acao == "noop":
        await query.answer()
        return MV_ARTIST_NAME
    if acao == "search":
        context.user_data["mv_artist_search_pending"] = True
        await query.answer(); await query.message.reply_text("Digite o nome do artista/personagem para pesquisar:")
        return MV_ARTIST_NAME
    if acao == "page":
        texto, markup = _montar_lista_artistas_mover(int(partes[2]),context.user_data.get("mv_artist_search",""))
        await query.answer()
        await query.edit_message_text(texto, reply_markup=markup, parse_mode="HTML")
        return MV_ARTIST_NAME
    if acao == "pick":
        carta_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM cartas WHERE id = %s", (carta_id,))
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row:
            await query.answer("Essa carta não existe mais.", show_alert=True)
            return MV_ARTIST_NAME
        await query.answer("Artista selecionado.")
        await query.edit_message_text(f"Artista selecionado: <b>{esc(row[0])}</b>", parse_mode="HTML")
        await iniciar_movimento_artista(query.message, query.from_user.id, context, row[0])
        return ConversationHandler.END
    await query.answer()
    return MV_ARTIST_NAME

async def studio_moverartista_buscar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("mv_artist_search_pending"):
        return MV_ARTIST_NAME
    context.user_data["mv_artist_search_pending"] = False
    busca=(update.effective_message.text or "").strip()
    context.user_data["mv_artist_search"]=busca
    texto,markup=_montar_lista_artistas_mover(0,busca)
    await update.effective_message.reply_text(texto,reply_markup=markup,parse_mode="HTML")
    return MV_ARTIST_NAME

async def studio_moverartista_receber_nome(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.effective_user or not tem_permissao(update.effective_user.id,"mover"):
        return ConversationHandler.END
    nome = (update.effective_message.text or "").strip()
    if not nome:
        await update.effective_message.reply_text("Digite um nome válido ou use /cancelar.")
        return MV_ARTIST_NAME
    await iniciar_movimento_artista(update.effective_message, update.effective_user.id, context, nome)
    return ConversationHandler.END

async def studio_moverartista_cancelar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("Movimentação cancelada.")
    return ConversationHandler.END

async def callback_moverartista(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not tem_permissao(query.from_user.id,"mover"):
        await query.answer("Apenas administradores podem mover cartas.", show_alert=True)
        return
    if (
        context.user_data.get("mv_artist_admin") != query.from_user.id
        or context.user_data.get("mv_artist_chat") != query.message.chat_id
    ):
        await query.answer("Esse menu expirou. Use /moverartista novamente.", show_alert=True)
        return

    partes = query.data.split("|")
    acao = partes[1]
    if acao == "cancel":
        context.user_data.pop("mv_artist_name", None)
        context.user_data.pop("mv_artist_ids", None)
        context.user_data.pop("mv_artist_tiers", None)
        context.user_data.pop("mv_artist_admin", None)
        context.user_data.pop("mv_artist_chat", None)
        await query.answer("Movimentação cancelada.")
        await query.edit_message_text("Movimentação cancelada.")
        return

    if acao == "cat":
        cat_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM categorias WHERE id = %s", (cat_id,))
        categoria = cur.fetchone()
        cur.execute("SELECT id, nome FROM subcategorias WHERE categoria_id = %s ORDER BY nome", (cat_id,))
        subs = cur.fetchall()
        cur.close()
        conn.close()
        if not categoria:
            await query.answer("Categoria não encontrada.", show_alert=True)
            return
        context.user_data["mv_artist_cat"] = cat_id
        context.user_data["mv_artist_cat_name"] = categoria[0]
        botoes = []
        linha = []
        for sub_id, sub_nome in subs:
            linha.append(InlineKeyboardButton(sub_nome[:50], callback_data=f"mvartist|sub|{sub_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        botoes.append([InlineKeyboardButton("Mover direto para a categoria", callback_data="mvartist|no_sub")])
        botoes.append([InlineKeyboardButton("Cancelar", callback_data="mvartist|cancel")])
        await query.answer()
        await query.edit_message_text(
            f"Destino: <b>{esc(categoria[0])}</b>. Escolha uma subcategoria ou mova direto para a categoria:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML",
        )
        return

    if acao == "sub":
        sub_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM subcategorias WHERE id = %s AND categoria_id = %s", (sub_id, context.user_data.get("mv_artist_cat")))
        sub = cur.fetchone()
        cur.execute("SELECT id, nome FROM subsubcategorias WHERE subcategoria_id = %s ORDER BY nome", (sub_id,))
        grupos = cur.fetchall()
        cur.close()
        conn.close()
        if not sub:
            await query.answer("Subcategoria inválida para esta categoria.", show_alert=True)
            return
        context.user_data["mv_artist_sub"] = sub_id
        if not grupos:
            await query.answer("Destino selecionado.")
            await _salvar_movimento_artista(query, context, sub_id=sub_id)
            return
        botoes = []
        linha = []
        for grupo_id, grupo_nome in grupos:
            linha.append(InlineKeyboardButton(grupo_nome[:50], callback_data=f"mvartist|group|{grupo_id}"))
            if len(linha) == 2:
                botoes.append(linha)
                linha = []
        if linha:
            botoes.append(linha)
        botoes.append([InlineKeyboardButton("Mover direto para a subcategoria", callback_data="mvartist|no_group")])
        botoes.append([InlineKeyboardButton("Cancelar", callback_data="mvartist|cancel")])
        await query.answer()
        await query.edit_message_text(
            f"Subcategoria: <b>{esc(sub[0])}</b>. Escolha o grupo ou mova direto para a subcategoria:",
            reply_markup=InlineKeyboardMarkup(botoes),
            parse_mode="HTML",
        )
        return

    if acao == "group":
        group_id = int(partes[2])
        conn = get_db()
        cur = conn.cursor()
        cur.execute("SELECT nome FROM subsubcategorias WHERE id = %s AND subcategoria_id = %s", (group_id, context.user_data.get("mv_artist_sub")))
        grupo = cur.fetchone()
        cur.close()
        conn.close()
        if not grupo:
            await query.answer("Grupo inválido para esta subcategoria.", show_alert=True)
            return
        await query.answer("Destino selecionado.")
        await _salvar_movimento_artista(query, context, sub_id=context.user_data["mv_artist_sub"], subsub_id=group_id)
        return

    if acao == "no_sub":
        await query.answer("Destino selecionado.")
        await _salvar_movimento_artista(query, context)
        return

    if acao == "no_group":
        await query.answer("Destino selecionado.")
        await _salvar_movimento_artista(query, context, sub_id=context.user_data["mv_artist_sub"])

async def _salvar_movimento_artista(query, context, sub_id=None, subsub_id=None):
    cat_id = context.user_data["mv_artist_cat"]
    carta_ids = context.user_data["mv_artist_ids"]
    nome = context.user_data["mv_artist_name"]
    tiers = context.user_data["mv_artist_tiers"]
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT usa_tiers FROM categorias WHERE id = %s", (cat_id,))
    usa_tiers = bool(cur.fetchone()[0])
    if not usa_tiers and len(tiers) > 1:
        cur.close()
        conn.close()
        await query.edit_message_text(
            "Não movi as cartas: o destino está configurado com tier único e este artista tem vários tiers. "
            "Ative os cinco tiers na categoria de destino ou escolha outra categoria."
        )
        return
    tiers_destino = tiers if usa_tiers else [1]
    cur.execute(
        "SELECT id FROM cartas WHERE categoria_id = %s AND LOWER(TRIM(nome)) = LOWER(TRIM(%s)) "
        "AND tier = ANY(%s) AND NOT (id = ANY(%s)) LIMIT 1",
        (cat_id, nome, tiers_destino, carta_ids),
    )
    conflito = cur.fetchone()
    if conflito:
        cur.close()
        conn.close()
        await query.edit_message_text(
            f"Não movi as cartas: já existe outra versão de <b>{esc(nome)}</b> na categoria de destino. "
            "Remova ou reorganize essa entrada primeiro.",
            parse_mode="HTML",
        )
        return
    if usa_tiers:
        cur.execute(
            "UPDATE cartas SET categoria_id = %s, subcategoria_id = %s, subsubcategoria_id = %s WHERE id = ANY(%s)",
            (cat_id, sub_id, subsub_id, carta_ids),
        )
    else:
        cur.execute(
            "UPDATE cartas SET categoria_id = %s, subcategoria_id = %s, subsubcategoria_id = %s, tier = 1, peso_drop = %s WHERE id = ANY(%s)",
            (cat_id, sub_id, subsub_id, TIERS_CONFIG[1]["peso"], carta_ids),
        )
    movidas = cur.rowcount
    conn.commit()
    cur.close()
    conn.close()
    await query.edit_message_text(
        f"✅ Movi <b>{movidas}</b> carta(s) de <b>{esc(nome)}</b> para "
        f"<b>{esc(context.user_data['mv_artist_cat_name'])}</b>.",
        parse_mode="HTML",
    )
    for key in ("mv_artist_name", "mv_artist_ids", "mv_artist_tiers", "mv_artist_admin", "mv_artist_chat", "mv_artist_cat", "mv_artist_sub", "mv_artist_cat_name"):
        context.user_data.pop(key, None)

async def cmd_dar_giros(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    if not msg or await bloqueio_nao_admin(update):
        return

    reply = msg.reply_to_message
    # CommandHandler.args can be empty for some group/topic updates; recover the text args.
    args = context.args or (msg.text or msg.caption or "").split()[1:]
    # Ignora apenas o reply automático de cabeçalho de tópico em grupos com Fóruns
    eh_servico_topico = reply is not None and any(
        getattr(reply, attr, None) is not None
        for attr in (
            "forum_topic_created",
            "forum_topic_edited",
            "forum_topic_closed",
            "forum_topic_reopened",
            "general_forum_topic_hidden",
            "general_forum_topic_unhidden",
        )
    )
    eh_reply_real = reply is not None and not eh_servico_topico

    alvo_id = None
    alvo_username = ""

    try:
        if eh_reply_real and len(args) == 1:
            alvo = reply.from_user
            if not alvo or alvo.is_bot:
                await msg.reply_text("⚠️ Responda à mensagem de um jogador válido (não de um bot).")
                return
            alvo_id = alvo.id
            alvo_username = alvo.username or ""
            qtd = int(args[0])
            verificar_usuario(alvo_id, alvo_username)

        elif len(args) >= 2:
            qtd = int(args[-1])
            alvo_str = " ".join(args[:-1]).strip()

            if alvo_str.isdigit():
                alvo_id = int(alvo_str)
                verificar_usuario(alvo_id)
            else:
                busca = alvo_str.lstrip("@").strip()
                conn = get_db()
                cur = conn.cursor()
                cur.execute(
                    """
                    SELECT user_id, username FROM usuarios
                    WHERE LOWER(username) = LOWER(%s)
                       OR LOWER(TRIM(apelido)) = LOWER(%s)
                    LIMIT 1
                    """,
                    (busca, busca),
                )
                row = cur.fetchone()
                cur.close()
                conn.close()

                if not row:
                    await msg.reply_text(
                        f"⚠️ Jogador <b>{esc(alvo_str)}</b> não encontrado.\n"
                        f"Peça para ele usar <code>/start</code> ou <code>/mixar</code> primeiro, ou informe o <b>ID numérico</b>.",
                        parse_mode="HTML",
                    )
                    return

                alvo_id, uname_db = row
                alvo_username = uname_db or ""
        else:
            raise ValueError
    except (IndexError, ValueError):
        await msg.reply_text(
            "🍃 <b>Como usar /darmixes:</b>\n"
            "• Responda à mensagem da pessoa: <code>/darmixes 5</code>\n"
            "• Por ID: <code>/darmixes 123456789 5</code>\n"
            "• Por @ ou apelido: <code>/darmixes @usuario 5</code>",
            parse_mode="HTML",
        )
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        UPDATE usuarios
        SET giros_restantes = GREATEST(0, giros_restantes + %s)
        WHERE user_id = %s
        RETURNING giros_restantes
        """,
        (qtd, alvo_id),
    )
    res = cur.fetchone()
    conn.commit()
    cur.close()
    conn.close()

    novo_total = res[0] if res else qtd
    apelido_exib, _ = obter_apelido(alvo_id, alvo_username)
    sinal = "+" if qtd >= 0 else ""

    await msg.reply_text(
        f"🍃 <b>{sinal}{qtd}</b> mixes para 🫧 <b>{esc(apelido_exib)}</b> (<code>{alvo_id}</code>)\n"
        f"🎯 Total disponível agora: <b>{novo_total}</b>",
        parse_mode="HTML",
    )

def _teclado_dargiros(target_id: int, user_id: int):
    values=(10,50,100,500,1000)
    buttons=[]; row=[]
    for value in values:
        row.append(InlineKeyboardButton(f"+{value}",callback_data=f"darg|q|{target_id}|{value}|{user_id}"))
        if len(row)==2: buttons.append(row); row=[]
    if row: buttons.append(row)
    buttons.append([InlineKeyboardButton("✏️ Digitar outra quantidade",callback_data=f"darg|custom|{target_id}|0|{user_id}")])
    return InlineKeyboardMarkup(buttons)

async def _dar_giros_alvo(bot, chat_id: int, target_id: int, quantidade: int):
    conn=get_db(); cur=conn.cursor()
    cur.execute("UPDATE usuarios SET giros_restantes=COALESCE(giros_restantes,0)+%s WHERE user_id=%s RETURNING giros_restantes",(quantidade,target_id))
    row=cur.fetchone(); conn.commit(); cur.close(); conn.close()
    return row[0] if row else None

async def callback_dargiros(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q=update.callback_query
    if not tem_permissao(q.from_user.id,"giros"): await q.answer("Você não tem permissão para adicionar mixes.",show_alert=True); return
    _,action,target_s,amount_s,owner_s=q.data.split("|")
    target_id=int(target_s)
    if int(owner_s)!=q.from_user.id: await q.answer("Esse menu não é seu.",show_alert=True); return
    if action=="custom":
        context.user_data["dargiros_pendente"]=target_id
        await q.answer(); await q.message.reply_text("Digite quantos mixes deseja adicionar (número inteiro positivo):"); return
    amount=int(amount_s)
    total=await _dar_giros_alvo(context.bot,q.message.chat_id,target_id,amount)
    await q.answer("Mixes adicionados.")
    await q.edit_message_text(f"✅ +{amount} mixes para <code>{target_id}</code>. Total disponível: <b>{total}</b>.",parse_mode="HTML")

async def cmd_dar_giros(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg=update.effective_message; user=update.effective_user
    if not msg or not user or not tem_permissao(user.id,"giros"):
        if msg and user: await msg.reply_text("Você não tem permissão para adicionar mixes.")
        return
    args=context.args or (msg.text or "").split()[1:]
    reply=msg.reply_to_message.from_user if msg.reply_to_message and msg.reply_to_message.from_user and not msg.reply_to_message.from_user.is_bot else None
    target_id=None; target_username=""; quantidade=None
    if reply:
        target_id=reply.id; target_username=reply.username or ""; verificar_usuario(target_id,target_username)
        if args:
            try: quantidade=int(args[0])
            except ValueError: await msg.reply_text("A quantidade precisa ser um número inteiro."); return
    elif len(args)>=1:
        has_amount=len(args)>=2 and args[-1].lstrip("+").isdigit()
        target_text=" ".join(args[:-1] if has_amount else args).strip()
        if has_amount: quantidade=int(args[-1])
        if target_text.isdigit():
            target_id=int(target_text); verificar_usuario(target_id)
        else:
            target=_resolver_jogador(target_text)
            if not target: await msg.reply_text("Jogador não encontrado; informe @, apelido ou ID."); return
            target_id,target_username,_=target
    else:
        await msg.reply_text("Responda à mensagem da pessoa com /darmixes ou use /darmixes ID."); return
    if quantidade is not None:
        if quantidade<=0: await msg.reply_text("Digite uma quantidade positiva."); return
        total=await _dar_giros_alvo(context.bot,msg.chat_id,target_id,quantidade)
        await msg.reply_text(f"✅ +{quantidade} mixes para <code>{target_id}</code>. Total disponível: <b>{total}</b>.",parse_mode="HTML")
        return
    conn=get_db(); cur=conn.cursor(); cur.execute("SELECT giros_restantes FROM usuarios WHERE user_id=%s",(target_id,)); row=cur.fetchone(); cur.close(); conn.close()
    await msg.reply_text(f"Quantos mixes deseja adicionar para <code>{target_id}</code>? Saldo atual: <b>{row[0] if row else 0}</b>.",reply_markup=_teclado_dargiros(target_id,user.id),parse_mode="HTML")

async def cmd_add_adm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in SUPER_ADMINS:
        await update.effective_message.reply_text("Somente o administrador principal pode alterar as funções da equipe.")
        return

    try:
        if update.message.reply_to_message:
            novo_adm = update.message.reply_to_message.from_user.id
        else:
            novo_adm = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Responda à pessoa com <code>/addadm</code> ou use <code>/addadm ID</code>.", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("INSERT INTO admins (user_id,funcao) VALUES (%s,'admin') ON CONFLICT(user_id) DO UPDATE SET funcao='admin'", (novo_adm,))
    conn.commit()
    cur.close()
    conn.close()
    await update.message.reply_text(f"🛡️ Usuário <code>{novo_adm}</code> agora é administrador.", parse_mode="HTML")

async def cmd_add_editor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in SUPER_ADMINS:
        await update.effective_message.reply_text("Somente o administrador principal pode alterar as funções da equipe.")
        return
    try:
        target_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.effective_message.reply_text("Uso: <code>/addeditor ID</code>", parse_mode="HTML"); return
    conn=get_db(); cur=conn.cursor()
    cur.execute("INSERT INTO admins(user_id,funcao) VALUES(%s,'editor') ON CONFLICT(user_id) DO UPDATE SET funcao='editor'", (target_id,))
    conn.commit(); cur.close(); conn.close()
    await update.effective_message.reply_text(f"Editor <code>{target_id}</code> adicionado. Pode editar textos públicos e do painel.", parse_mode="HTML")

async def cmd_ver_adms(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in SUPER_ADMINS:
        await update.effective_message.reply_text("Somente o superadministrador pode consultar e gerenciar a equipe."); return
    await update.effective_message.reply_text("👥 <b>Administradores e editores</b> — use as setas para navegar.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Abrir lista", callback_data="studio_ui|admins|0")]]), parse_mode="HTML")

async def cmd_rem_adm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in SUPER_ADMINS:
        await update.effective_message.reply_text("Somente o administrador principal pode alterar as funções da equipe.")
        return

    try:
        alvo_adm = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: <code>/remadm ID</code>", parse_mode="HTML")
        return

    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM admins WHERE user_id = %s", (alvo_adm,))
    conn.commit()
    cur.close()
    conn.close()
    await update.message.reply_text(f"✅ Permissões de admin removidas de <code>{alvo_adm}</code>.", parse_mode="HTML")

# ==========================================
# INICIALIZAÇÃO DO SERVIDOR (RENDER + NEON)
# ==========================================
