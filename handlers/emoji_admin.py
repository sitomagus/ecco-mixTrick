"""Configuração dos principais símbolos sem editar cada mensagem."""
from handlers.emoji_rules import ROLES, BASIC_TIERS, role_emoji


def bind_namespace(namespace):
    globals().update({k:v for k,v in namespace.items() if not k.startswith('__')})


__all__=['cmd_setaremoji','callback_setaremoji','handler_setaremoji']


def _emoji_page(page=0):
    entries=list(ROLES)+[f'tier_{i}' for i in range(1,7)]
    pages=(len(entries)+5)//6;page=max(0,min(page,pages-1))
    lines=['🎨 <b>Emojis padrão</b>','',
        'Escolha um símbolo e envie um emoji comum ou Premium. O padrão atualiza mensagens vinculadas; textos editados manualmente mantêm sua personalização.','']
    buttons=[]
    for key in entries[page*6:page*6+6]:
        tier=int(key[5:]) if key.startswith('tier_') else None
        title=('SS+' if tier==6 else f'Tier {tier}') if tier else ROLES[key][0]
        emoji=obter_emoji_tier(tier) if tier else role_emoji(key,obter_config_valor,obter_versao_textos_publicos())
        lines.append(f'{emoji} {title}')
        buttons.append([InlineKeyboardButton(title,callback_data=f'emojiadm|pick|{key}|{page}')])
    nav=[]
    if page:nav.append(InlineKeyboardButton('⬅️',callback_data=f'emojiadm|page|{page-1}'))
    nav.append(InlineKeyboardButton(f'{page+1}/{pages}',callback_data='emojiadm|noop'))
    if page+1<pages:nav.append(InlineKeyboardButton('➡️',callback_data=f'emojiadm|page|{page+1}'))
    buttons.extend([nav,[InlineKeyboardButton('🎛️ Studio',callback_data='studio_menu')]])
    return '\n'.join(lines),InlineKeyboardMarkup(buttons)


async def cmd_setaremoji(update,context):
    if not tem_permissao(update.effective_user.id,'textos'):return
    context.user_data.pop('emoji_pending',None)
    text,markup=_emoji_page()
    await update.effective_message.reply_text(text,parse_mode='HTML',reply_markup=markup)


async def callback_setaremoji(update,context):
    q=update.callback_query;await q.answer()
    if not tem_permissao(q.from_user.id,'textos'):return
    parts=q.data.split('|');action=parts[1]
    if action=='noop':return
    if action in ('page','cancel'):
        context.user_data.pop('emoji_pending',None)
        text,markup=_emoji_page(int(parts[2]))
        await q.message.reply_text(text,parse_mode='HTML',reply_markup=markup)
    elif action=='pick':
        key=parts[2];page=int(parts[3])
        if key not in ROLES and key not in {f'tier_{i}' for i in range(1,7)}:return
        context.user_data['emoji_pending']={'key':key,'page':page,'chat':update.effective_chat.id}
        await q.message.reply_text('Envie um emoji comum ou Premium para esse padrão. Digite /cancelar para sair.',reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('Cancelar',callback_data=f'emojiadm|cancel|{page}')]]))
    raise ApplicationHandlerStop


async def handler_setaremoji(update,context):
    pending=context.user_data.get('emoji_pending')
    if not pending or pending['chat']!=update.effective_chat.id:return
    if not tem_permissao(update.effective_user.id,'textos'):
        context.user_data.pop('emoji_pending',None);return
    msg=update.effective_message
    if not msg or not msg.text:return
    if msg.text.startswith('/'):
        context.user_data.pop('emoji_pending',None)
        if msg.text.split()[0].split('@')[0] not in ('/cancel','/cancelar'):return
    else:
        emoji=extrair_html_com_custom_emojis(msg).strip()
        plain=texto_limpo_botao(emoji).strip()
        # Evita salvar frases como ícones; mantém sequências compostas de emoji.
        if not plain or len(plain)>16 or any(ch.isalnum() for ch in plain.replace('️','')):
            await msg.reply_text('Envie somente um emoji comum ou Premium.');raise ApplicationHandlerStop
        key=pending['key']
        cfg=('tier_emoji_'+key[5:]) if key.startswith('tier_') else 'emoji_padrao_'+key
        salvar_config_valor(cfg,emoji)
        context.user_data.pop('emoji_pending',None)
    text,markup=_emoji_page(pending['page'])
    await msg.reply_text(text,parse_mode='HTML',reply_markup=markup)
    raise ApplicationHandlerStop
