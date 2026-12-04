"""Dono persistente por mensagem, atribuído no envio pelo bot."""
from contextvars import ContextVar
import asyncio
from telegram.ext import ExtBot,ApplicationHandlerStop
from .beta_common import tx

ACTOR=ContextVar('button_actor',default=None)

def remember(chat,message,uid):
    with tx() as cur:cur.execute('INSERT INTO beta_owners(chat,message,owner) VALUES(%s,%s,%s) ON CONFLICT(chat,message) DO NOTHING',(chat,message,uid))

class OwnedBot(ExtBot):
    __slots__=()
    async def _do_post(self,endpoint,data,**kwargs):
        result=await super()._do_post(endpoint,data,**kwargs)
        uid=ACTOR.get()
        if uid and data.get('reply_markup') and isinstance(result,dict) and result.get('message_id') and result.get('chat'):
            # Uma falha na proteção não pode deixar botões públicos sem dono.
            await asyncio.to_thread(remember,result['chat']['id'],result['message_id'],uid)
        return result

async def guard(update,ctx):
    user=update.effective_user;ACTOR.set(user.id if user else None)
    q=update.callback_query
    if not q or not q.message:return
    # Propostas são destinadas a outra pessoa e validam o destinatário no handler.
    if (q.data or '').startswith(('trade|','casamento|','casar|','btrade|','apelido_registro|','canal_obrigatorio|')):return
    if q.message.chat.type=='private' and q.message.chat.id==q.from_user.id:return
    with tx() as cur:
        cur.execute('SELECT owner FROM beta_owners WHERE chat=%s AND message=%s',(q.message.chat.id,q.message.message_id));row=cur.fetchone()
    fallback=getattr(getattr(q.message,'reply_to_message',None),'from_user',None)
    owner=row[0] if row else (fallback.id if fallback else None)
    if owner!=q.from_user.id:
        await q.answer('Esse painel pertence a outra pessoa. Abra o comando na sua conta.' if owner else 'Painel antigo sem dono registrado. Abra o comando novamente.',show_alert=True)
        raise ApplicationHandlerStop
