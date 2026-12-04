"""Refazer a última mídia do editor sem perder o próximo passo do cadastro."""
import io
import asyncio
from telegram.ext import ApplicationHandlerStop
from handlers.tier_rules import remember_media

__all__ = ['cmd_refazerfoto','callback_refazerfoto','handler_refazerfoto_media','cmd_cancelar_media','handler_studio_photo']


def bind_namespace(namespace):
    globals().update({k:v for k,v in namespace.items() if not k.startswith('__')})


async def save_media(msg, bot, user_id, card_id):
    conn=get_db();cur=conn.cursor()
    cur.execute('SELECT nome,tier,event_id FROM cartas WHERE id=%s',(card_id,))
    row=cur.fetchone()
    if not row:
        cur.close();conn.close();return None
    name,tier,event=row
    cur.execute('SELECT moldura_png FROM eventos WHERE id=%s',(event,))
    frame=cur.fetchone()
    cur.close();conn.close()
    if msg.animation:
        raw=msg.animation.file_id; final=raw; media='animation'
    elif msg.photo or (msg.document and (msg.document.mime_type or '').startswith('image/')):
        raw=msg.photo[-1].file_id if msg.photo else msg.document.file_id
        tg=await bot.get_file(raw); buf=io.BytesIO();await tg.download_to_memory(buf)
        if event:
            out=await asyncio.to_thread(_compor_imagem_com_moldura,buf.getvalue(),frame[0] if frame else None)
        else:
            out=await asyncio.to_thread(processar_imagem_carta,buf.getvalue(),tier)
        sent=await msg.reply_photo(photo=out,caption=f"🖼️ Nova prévia · {obter_emoji_tier(tier)} <b>{esc(name)}</b>",parse_mode='HTML')
        final=sent.photo[-1].file_id;media='photo'
    else:
        return None
    conn=get_db();cur=conn.cursor()
    try:
        cur.execute('UPDATE cartas SET file_id=%s,original_file_id=%s,media_type=%s WHERE id=%s AND tier=%s AND event_id IS NOT DISTINCT FROM %s RETURNING id',(final,raw,media,card_id,tier,event))
        if not cur.fetchone():
            conn.rollback();return None
        remember_media(cur,user_id,card_id)
        conn.commit()
    except Exception:
        conn.rollback();raise
    finally:
        cur.close();conn.close()
    return dict(file_id=final,original_file_id=raw,media_type=media)


async def _resume(msg,context):
    if context.user_data.get('tier_pending_upload'):
        from handlers.studio_tiers import _ask_pending
        await _ask_pending(msg,context)
    elif context.user_data.get('cadastro_modo')=='auto' and context.user_data.get('nome_carta'):
        from handlers.card_studio import _pedir_imagem
        from types import SimpleNamespace
        await _pedir_imagem(SimpleNamespace(callback_query=None,effective_message=msg),context,context.user_data.get('tier_escolhido'))


async def _start(update,context):
    user=update.effective_user;msg=update.effective_message
    if not tem_permissao(user.id,'cartas'):
        await msg.reply_text('Você não tem permissão para alterar cartas.');return
    conn=get_db();cur=conn.cursor()
    cur.execute('''SELECT c.id,c.nome,c.tier,cat.nome,s.nome,ss.nome,e.nome FROM admin_ultima_midia a
        JOIN cartas c ON c.id=a.carta_id JOIN categorias cat ON cat.id=c.categoria_id
        LEFT JOIN subcategorias s ON s.id=c.subcategoria_id LEFT JOIN subsubcategorias ss ON ss.id=c.subsubcategoria_id
        LEFT JOIN eventos e ON e.id=c.event_id WHERE a.user_id=%s''',(user.id,))
    row=cur.fetchone();cur.close();conn.close()
    if not row:
        await msg.reply_text('Ainda não há uma última carta disponível para refazer a foto. Cadastre ou altere uma imagem primeiro.');return
    context.user_data['redo_photo']=row[0]
    context.user_data['redo_chat_id']=update.effective_chat.id
    path=' › '.join(v for v in row[3:6] if v)
    label=row[6] or TIERS_CONFIG[row[2]]['curto']
    await msg.reply_text(f"↩️ <b>Refazer foto da carta #{row[0]}</b>\n\n{obter_emoji_tier(row[2])} <b>{esc(row[1])} · {esc(label)}</b>\n📂 {esc(path)}\n\nEnvie a nova foto ou GIF. O ID e as cópias serão mantidos.\nDigite /cancelar para manter a foto anterior e retomar o cadastro.",parse_mode='HTML',reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('Cancelar e retomar',callback_data='redofoto|cancel')]]))


async def cmd_refazerfoto(update,context):
    await _start(update,context)
    raise ApplicationHandlerStop


async def callback_refazerfoto(update,context):
    await update.callback_query.answer()
    if update.callback_query.data.endswith('|cancel'):
        if not context.user_data.pop('redo_photo',None): return
        await update.effective_message.reply_text('Foto anterior mantida.')
        await _resume(update.effective_message,context)
    else:
        await _start(update,context)


async def cmd_cancelar_media(update,context):
    if context.user_data.get('redo_photo') and context.user_data.get('redo_chat_id')!=update.effective_chat.id:return
    if context.user_data.get('tier_pending_upload') and context.user_data.get('tier_pending_chat')!=update.effective_chat.id:return
    if context.user_data.pop('redo_photo',None):
        await update.effective_message.reply_text('Foto anterior mantida. Retomando o cadastro.')
        await _resume(update.effective_message,context)
        raise ApplicationHandlerStop
    if context.user_data.pop('tier_pending_upload',None):
        context.user_data.pop('tier_conversion',None)
        await update.effective_message.reply_text('Cadastro de pendências interrompido. As cartas cadastradas foram mantidas; nenhuma conversão foi aplicada.')
        raise ApplicationHandlerStop


async def handler_refazerfoto_media(update,context):
    card_id=context.user_data.get('redo_photo')
    if not card_id:return
    if context.user_data.get('redo_chat_id')!=update.effective_chat.id:return
    if not tem_permissao(update.effective_user.id,'cartas'):
        context.user_data.pop('redo_photo',None);return
    data=await save_media(update.effective_message,context.bot,update.effective_user.id,card_id)
    if data is None:
        await update.effective_message.reply_text('Envie uma foto/GIF válido, ou /cancelar. Se a carta foi excluída, abra /refazerfoto novamente.')
        raise ApplicationHandlerStop
    d=context.user_data.get('ed_carta')
    if d and d['id']==card_id:d.update(data)
    context.user_data.pop('redo_photo',None)
    await update.effective_message.reply_text('✅ Foto substituída na mesma carta.',reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton('↩️ Refazer esta foto novamente',callback_data='redofoto|start')]]))
    await _resume(update.effective_message,context)
    raise ApplicationHandlerStop


async def handler_studio_photo(update, context):
    await handler_refazerfoto_media(update, context)
    from handlers.studio_tiers import handler_tier_pending_media
    await handler_tier_pending_media(update, context)
    if context.user_data.get('quick_auto') and context.user_data.get('cadastro_modo')=='auto':
        if not tem_permissao(update.effective_user.id,'cartas'):return
        from handlers.card_studio import wiz_receber_midia
        await wiz_receber_midia(update,context)
        raise ApplicationHandlerStop
