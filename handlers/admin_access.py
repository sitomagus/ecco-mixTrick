"""Guia da equipe, catálogo de atalhos e bloqueio silencioso antes do onboarding."""
from __future__ import annotations


def bind_namespace(namespace):
    globals().update({k: v for k, v in namespace.items() if not k.startswith("__")})


__all__ = ["handler_admin_silencioso", "cmd_console", "callback_console"]

# A lista também alimenta /console. Aliases públicos nunca entram neste bloqueio.
ADMIN_COMMANDS = {
    "seguranca":"Superadmin: exportar alertas de cliques e verificar destino.",
    "conferir":"Conferir coleção por caminho, tags e lista de nomes.",
    "liberar":"Liberar nomes em lote, com revisão: /liberar Nome, Outro.",
    "beta":"Exportar análise interna: /beta 7; superadmin marca /beta teste ID.",
    "publicar":"Revisar, editar e aprovar aviso no canal oficial.",
    "vipbeta":"Superadmin: ativar VIP de teste, sem cobrança.",
    "studio": "Abrir o painel por botões.",
    "infoadmin": "Ler o guia de administração; alias: /admininfo.",
    "admininfo": "Mesmo guia de /infoadmin.",
    "console": "Consultar todos os atalhos administrativos.",
    "musicastatus": "Conferir ativação e credenciais musicais sem mostrar segredos.",
    "atualizacoes": "Consultar novidades da equipe no privado.",
    "addcarta": "Cadastrar por botões ou em sequência.",
    "criar": "Iniciar sequência ou responder à imagem: nome, caminho, tier #tags.",
    "editcarta": "Buscar uma carta e editar seus dados.",
    "refazerfoto": "Substituir sua última imagem sem repetir o fluxo.",
    "filtrartier": "Filtrar o catálogo do Studio por tier.",
    "delcarta": "Excluir uma carta: /delcarta ID.",
    "delnome": "Revisar a exclusão de um nome e todas as versões.",
    "categorias": "Gerenciar categorias, subcategorias e grupos.",
    "listacat": "Listar categorias e seus IDs.",
    "editcat": "Renomear: /editcat ID | novo nome.",
    "editsub": "Renomear: /editsub ID | novo nome.",
    "tags": "Definir, adicionar, remover ou restaurar tags em lote.",
    "textos": "Editar textos públicos e do Studio.",
    "setaremoji": "Configurar os emojis padrão do bot e dos tiers.",
    "moldura": "Responder ao PNG com /moldura tier (1 a 6).",
    "remmoldura": "Remover uma moldura: /remmoldura tier.",
    "molduras": "Conferir molduras cadastradas.",
    "evento": "Gerenciar eventos; alias: /studio_eventos.",
    "studio_eventos": "Abrir o gerenciamento de eventos.",
    "darmixes": "Dar mixes por resposta ou /darmixes ID quantidade.",
    "dargiros": "Alias de /darmixes.",
    "veradms": "Ver integrantes e permissões da equipe.",
    "addadm": "Adicionar admin por ID/resposta; só superadmins.",
    "addeditor": "Adicionar editor por ID/resposta; só superadmins.",
    "remadm": "Retirar cargo da equipe por ID; só superadmins.",
    "deleteall": "Zerar inventários, mixes, moedas, XP e rankings com confirmação; só superadmins.",
}
_ADMIN_CALLBACK_PREFIXES = (
    "betastudio|", "check|", "releasenames|", "newsedit|", "newspost|", "newsreview|", "studio_menu", "studio_go|", "studio_ui|", "catmgr|", "wiz_", "ed_",
    "txmgr|", "tagadm|", "tiercfg|", "redofoto|", "delnome|", "deleteall|",
    "darg|", "mvartist|", "mvlist|", "infoadmin|", "adminnews|", "console|", "conta_reset|", "emojiadm|",
)
_EVENT_ADMIN_ACTIONS = {"admin", "config", "novo", "ativar", "teste", "agenda", "qtd", "texto", "midia", "moldura", "distribuir", "categoria", "teste_menu"}


def _admin_update(update):
    query = update.callback_query
    if query:
        data = query.data or ""
        return data.startswith(_ADMIN_CALLBACK_PREFIXES) or (
            data.startswith("evento|") and data.split("|")[1] in _EVENT_ADMIN_ACTIONS)
    msg = update.effective_message
    text = (msg.text or msg.caption or "").strip() if msg else ""
    if not text.startswith("/"):
        return False
    command = text.split()[0][1:].split("@")[0].lower()
    return command in ADMIN_COMMANDS or command.startswith(("addcarta-", "addcarta_"))


async def handler_admin_silencioso(update, context):
    if _admin_update(update) and (not update.effective_user or not eh_editor(update.effective_user.id)):
        if update.callback_query:
            await update.callback_query.answer()
        raise ApplicationHandlerStop


def _console_page(page):
    entries = list(ADMIN_COMMANDS.items()) + [("addcarta-nomedoevento", "Iniciar cartas no evento pelo seu slug; também aceita addcarta_slug.")]
    total = (len(entries) + 3) // 4
    page = max(0, min(page, total - 1))
    lines = ["🖥️ <b>Console · atalhos da equipe</b>", "", "Cada ação exige a permissão correspondente. Use /infoadmin para ver exemplos e regras.", ""]
    for command, description in entries[page*4:page*4+4]:
        lines.append(f"<code>/{command}</code>\n{description}\n")
    lines.append(f"🧭 Atalhos {page+1}/{total}")
    nav = []
    if page:
        nav.append(InlineKeyboardButton("⬅️", callback_data=f"console|{page-1}"))
    nav.append(InlineKeyboardButton(f"{page+1}/{total}", callback_data="console|noop"))
    if page + 1 < total:
        nav.append(InlineKeyboardButton("➡️", callback_data=f"console|{page+1}"))
    return "\n".join(lines), InlineKeyboardMarkup([nav, [InlineKeyboardButton("📖 Guia da equipe", callback_data="infoadmin|0"), InlineKeyboardButton("🎛️ Studio", callback_data="studio_menu")]])


async def cmd_console(update, context):
    if not update.effective_user or not eh_editor(update.effective_user.id):
        return
    text, markup = _console_page(0)
    await update.effective_message.reply_text(text, parse_mode="HTML", reply_markup=markup)


async def callback_console(update, context):
    q = update.callback_query
    await q.answer()
    if not eh_editor(q.from_user.id) or q.data.endswith("|noop"):
        return
    try:
        page = int(q.data.split("|")[1])
    except (ValueError, IndexError):
        return
    text, markup = _console_page(page)
    await q.edit_message_text(text, parse_mode="HTML", reply_markup=markup)
