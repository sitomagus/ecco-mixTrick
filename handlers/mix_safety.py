"""Um painel atual por pessoa e consumo único, inclusive após reinício."""
import secrets
from .beta_common import tx,lock_users

SCHEMA='''CREATE TABLE IF NOT EXISTS mix_panels(
 user_id BIGINT PRIMARY KEY REFERENCES usuarios(user_id) ON DELETE CASCADE,
 token TEXT NOT NULL,chat BIGINT,message BIGINT,active BOOLEAN NOT NULL DEFAULT TRUE,
 expires TIMESTAMPTZ NOT NULL DEFAULT (now()+interval '15 minutes'));'''

def open_panel(uid):
    token=secrets.token_hex(16)
    with tx() as cur:
        lock_users(cur,uid)
        cur.execute('''INSERT INTO mix_panels(user_id,token) VALUES(%s,%s)
        ON CONFLICT(user_id) DO UPDATE SET token=EXCLUDED.token,chat=NULL,message=NULL,
        active=TRUE,expires=now()+interval '15 minutes' ''',(uid,token))
    return token

def bind(uid,token,chat,message):
    with tx() as cur:
        cur.execute('UPDATE mix_panels SET chat=%s,message=%s WHERE user_id=%s AND token=%s',(chat,message,uid,token))

def require(cur,uid,chat,message):
    cur.execute('SELECT chat,message,active,expires>clock_timestamp() FROM mix_panels WHERE user_id=%s',(uid,))
    if cur.fetchone() != (chat,message,True,True):
        raise ValueError('Este painel expirou ou já foi usado. Abra /mixar e use apenas o painel mais recente.')

def consume(cur,uid,chat,message):
    # O chamador já bloqueou a conta; recibo, débito e créditos serão um só commit.
    require(cur,uid,chat,message)
    cur.execute('UPDATE mix_panels SET active=FALSE WHERE user_id=%s',(uid,))

def validate(uid,chat,message):
    with tx() as cur:require(cur,uid,chat,message)

async def send(msg,ctx,text,markup):
    import asyncio
    uid=msg.from_user.id
    token=await asyncio.to_thread(open_panel,uid)
    panel=await msg.reply_text(text,reply_markup=markup,parse_mode='HTML')
    await asyncio.to_thread(bind,uid,token,panel.chat_id,panel.message_id)
    return panel

async def check(update,ctx):
    import asyncio
    q=update.callback_query
    try:
        await asyncio.to_thread(validate,q.from_user.id,q.message.chat_id,q.message.message_id)
        return True
    except ValueError as error:
        from .transfer_safety import suspicious
        await suspicious(update,ctx,'painel_mix_antigo_ou_consumido')
        await q.answer(str(error),show_alert=True)
        return False
