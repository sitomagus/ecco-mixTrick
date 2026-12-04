"""Prévia de mídia e navegação do editor de cartas."""
from telegram import InputMediaPhoto, InputMediaAnimation
from telegram.error import BadRequest
from handlers.emoji_rules import send_with_emoji_fallback


async def edit_panel(query, text, **kwargs):
    """Submenus podem continuar na legenda de uma foto/GIF."""
    if getattr(query.message,'photo',None) or getattr(query.message,'animation',None):
        if len(text) <= 1024:
            return await send_with_emoji_fallback(query.edit_message_caption,caption=text,**kwargs)
        await query.edit_message_reply_markup(reply_markup=None)
        return await send_with_emoji_fallback(query.message.reply_text,text=text,**kwargs)
    return await send_with_emoji_fallback(query.edit_message_text,text=text,**kwargs)


async def show_card(target, card, text, markup):
    query=target if hasattr(target,'edit_message_media') else None
    message=query.message if query else target
    media_cls=InputMediaAnimation if card['media_type']=='animation' else InputMediaPhoto
    if query and (getattr(message,'photo',None) or getattr(message,'animation',None)) and len(text)<=1024:
        try:
            return await send_with_emoji_fallback(query.edit_message_media,
                media=media_cls(card['file_id'],caption=text,parse_mode='HTML'),reply_markup=markup)
        except BadRequest as exc:
            if 'not modified' in str(exc).lower(): return
            # A troca de tipo de mídia pode exigir uma mensagem nova.
    if query:
        await query.edit_message_reply_markup(reply_markup=None)
    send=message.reply_animation if card['media_type']=='animation' else message.reply_photo
    media_key='animation' if card['media_type']=='animation' else 'photo'
    try:
        return await send_with_emoji_fallback(send,**{media_key:card['file_id']},caption=text,parse_mode='HTML',reply_markup=markup)
    except BadRequest:
        # Não esconda a falha nem deixe o editor sem navegação.
        return await send_with_emoji_fallback(message.reply_text,text='⚠️ Não consegui carregar a mídia atual. Use Foto / GIF para substituí-la.\n\n'+text,parse_mode='HTML',reply_markup=markup)


async def leave_panel(query,text,**kwargs):
    """Ao sair da carta, cria tela de texto para outros painéis do Studio."""
    if getattr(query.message,'photo',None) or getattr(query.message,'animation',None):
        await query.edit_message_reply_markup(reply_markup=None)
        return await send_with_emoji_fallback(query.message.reply_text,text=text,**kwargs)
    return await send_with_emoji_fallback(query.edit_message_text,text=text,**kwargs)
