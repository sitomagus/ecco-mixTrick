"""Resumo público separado, revisão humana e publicação explícita no canal."""
import json,hashlib
from pathlib import Path
from html import escape
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K
from telegram.ext import ApplicationHandlerStop
from .beta_common import S,tx,admin

CHANNEL='@eccomixclub'
def latest():return json.loads((Path(__file__).resolve().parents[1]/'updates.json').read_text(encoding='utf-8'))['releases'][-1]

def digest(body):return hashlib.sha256(body.encode()).hexdigest()[:16]

async def preview(msg,ident,body):
    await msg.reply_text(body,parse_mode='HTML',reply_markup=K([[B('✏️ Editar texto',callback_data=f'newsedit|{ident}')],[B('📣 Publicar no canal oficial',callback_data=f'newspost|{ident}|{digest(body)}')]]))

async def command(update,ctx):
    if not admin(update.effective_user.id,'textos'):return
    if update.callback_query:await update.callback_query.answer()
    r=latest();body=r.get('public_article') or r.get('public_summary') or '🫧 <b>Novidades do Ecco-Mix</b>\n\nConfira os detalhes no canal oficial: @eccomixclub.'
    with tx() as cur:
        cur.execute("INSERT INTO public_drafts(release,owner,body) VALUES(%s,%s,%s) RETURNING id",(r['id'],update.effective_user.id,body));ident=cur.fetchone()[0]
    await preview(update.effective_message,ident,body)

async def callback(update,ctx):
    if not admin(update.effective_user.id,'textos'):return
    q=update.callback_query;parts=q.data.split('|');action,ident=parts[:2];ident=int(ident);uid=q.from_user.id
    with tx() as cur:
        cur.execute('SELECT owner,body,status FROM public_drafts WHERE id=%s FOR UPDATE',(ident,));row=cur.fetchone()
        if not row or row[0]!=uid:raise ValueError('Esta prévia pertence a outro admin.')
        if row[2]!='draft':raise ValueError('Este envio já foi publicado ou está em verificação. Não será reenviado automaticamente.')
        if action=='newspost':
            if len(parts)!=3 or parts[2]!=digest(row[1]):raise ValueError('Esta prévia foi editada. Confirme o envio na prévia mais recente.')
            cur.execute("UPDATE public_drafts SET status='publishing' WHERE id=%s",(ident,))
    await q.answer()
    if action=='newsedit':
        ctx.user_data['public_edit']=ident
        await q.message.reply_text('Envie o texto completo com a formatação e os emojis que deseja. Depois verá outra prévia. /cancelar abandona a edição.');return
    try:sent=await ctx.bot.send_message(CHANNEL,row[1],parse_mode='HTML')
    except Exception:
        # Falha de rede pode ocorrer depois do envio: evita duplicar um post.
        await q.message.reply_text('Não foi possível confirmar o envio. Confira o canal antes de criar outra prévia; este rascunho ficou em verificação.');return
    with tx() as cur:cur.execute("UPDATE public_drafts SET status='published',channel_message=%s WHERE id=%s",(sent.message_id,ident))
    await q.edit_message_reply_markup(reply_markup=None);await q.message.reply_text('Publicado no canal oficial.')

async def edit_text(update,ctx):
    ident=ctx.user_data.get('public_edit')
    if not ident:return
    if not admin(update.effective_user.id,'textos'):
        ctx.user_data.pop('public_edit',None);return
    msg=update.effective_message
    if (msg.text or '').split('@')[0] in ('/cancel','/cancelar'):
        ctx.user_data.pop('public_edit',None);await msg.reply_text('Edição cancelada; rascunho anterior mantido.');raise ApplicationHandlerStop
    if (msg.text or '').startswith('/'):return
    body=msg.text_html
    if len(body)>3500:await msg.reply_text('O Telegram aceita este post em até 3.500 caracteres com formatação. Ajuste o texto e envie novamente.');raise ApplicationHandlerStop
    with tx() as cur:
        cur.execute("UPDATE public_drafts SET body=%s WHERE id=%s AND owner=%s AND status='draft' RETURNING id",(body,ident,update.effective_user.id))
        if not cur.fetchone():raise ValueError('Prévia encerrada. Abra /publicar novamente.')
    ctx.user_data.pop('public_edit',None);await preview(msg,ident,body);raise ApplicationHandlerStop

async def public_command(update,ctx):
    r=latest();text=r.get('public_summary')
    if not text:return
    await update.effective_message.reply_text(text,parse_mode='HTML')

async def notice_next(update,ctx):
    user=update.effective_user
    if not user or update.effective_chat.type!='private' or S['eh_editor'](user.id):return
    r=latest();text=r.get('public_summary')
    if not text:return
    with tx() as cur:
        cur.execute('SELECT 1 FROM usuarios WHERE user_id=%s AND apelido IS NOT NULL',(user.id,))
        if not cur.fetchone():return
        cur.execute('INSERT INTO public_seen(user_id,release) VALUES(%s,%s) ON CONFLICT DO NOTHING RETURNING user_id',(user.id,r['id']))
        unseen=cur.fetchone()
    if unseen:await update.effective_message.reply_text(text,parse_mode='HTML')
