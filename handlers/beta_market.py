"""Negociação por lotes e mercados com reservas no próprio inventário."""
import json,secrets
from html import escape
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K
from .beta_common import S,tx,lock_users,catalog,inventory,transfer,json_items,describe
from .beta_rules import parse_items,equivalent
from .beta_store import event
from . import negotiations as sessions

def check_trade(left,right,meta):
    if len(left)+len(right)>40:raise ValueError('Use até 40 IDs somando os dois lados da troca.')
    if not (set(left)|set(right))<=set(meta):raise ValueError('Um dos IDs não existe.')
    if not equivalent(left,right,meta):raise ValueError('Lotes não equivalentes. T1=1, T2=2, T3=4, T4=8, T5=16 pontos; SS+ troca por SS+ e eventos só do mesmo evento.')

async def trade(update,ctx):
    text=' '.join(ctx.args)
    # Sem lote, continua disponível o fluxo antigo por botões.
    if ',' not in text or ' - ' not in text:return False
    who,body=text.split(',',1);left,right=map(parse_items,body.split(' - ',1))
    target=S['_resolver_jogador'](who.strip());uid=update.effective_user.id
    if not target or target[0]==uid:raise ValueError('Escolha outro jogador cadastrado.')
    dest=target[0]
    with tx() as cur:
        token=sessions.begin(cur,uid,dest,'batch');meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
        for owner,items in [(uid,left),(dest,right)]:
            have=inventory(cur,owner)
            if any(have.get(cid,0)<n for cid,n in items.items()):raise ValueError('Um dos jogadores não possui todas as cópias livres.')
        sessions.pending(cur,token,uid,dest,'batch')
        cur.execute('INSERT INTO beta_trades(sender,recipient,give,want,session_token) VALUES(%s,%s,%s::jsonb,%s::jsonb,%s) RETURNING id',(uid,dest,json.dumps(left),json.dumps(right),token));tid=cur.fetchone()[0]
    try:
        await ctx.bot.send_message(dest,f"🔁 <b>Proposta #{tid}</b>\n\nVocê recebe:\n{describe(left,meta)}\n\nVocê entrega:\n{describe(right,meta)}",parse_mode='HTML',reply_markup=K([[B('Aceitar',callback_data=f'btrade|accept|{tid}'),B('Recusar',callback_data=f'btrade|reject|{tid}')]]))
    except Exception:
        sessions.cancel(uid,token)
        raise ValueError('Não consegui entregar a proposta. Os participantes foram liberados; peça para abrir o bot com /start.')

    await update.effective_message.reply_text('Proposta enviada ao privado do destinatário. Nenhuma carta foi transferida ainda.')
    return True

async def callback_trade(update,ctx):
    q=update.callback_query;_,action,ident=q.data.split('|');uid=q.from_user.id
    if action not in ('accept','reject'):raise ValueError('Ação inválida.')
    with tx() as cur:
        sessions.guard(cur)
        cur.execute('SELECT sender,recipient,give,want,status,session_token FROM beta_trades WHERE id=%s',(int(ident),));r=cur.fetchone()
        if not r or r[1]!=uid:raise ValueError('Apenas o destinatário pode responder.')
        sessions.require(cur,r[5],r[0],r[1],'batch');cur.execute('SELECT status FROM beta_trades WHERE id=%s FOR UPDATE',(int(ident),))
        if cur.fetchone()[0]!='pending':raise ValueError('Proposta encerrada; nenhuma transferência repetida.')
        if action=='accept':
            left,right=json_items(r[2]),json_items(r[3]);meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
            for owner,items in [(r[0],left),(r[1],right)]:
                stock=inventory(cur,owner)
                if any(stock.get(cid,0)<n for cid,n in items.items()):raise ValueError('O estoque mudou desde a proposta. Nenhuma carta foi transferida.')
            transfer(cur,r[0],r[1],left);transfer(cur,r[1],r[0],right)
            event(cur,r[0],'trade',other=r[1],give=left,receive=right);event(cur,r[1],'trade',other=r[0],give=right,receive=left)
        cur.execute('UPDATE beta_trades SET status=%s WHERE id=%s',('accepted' if action=='accept' else 'rejected',int(ident)))
        sessions.finish(cur,r[5],'completed' if action=='accept' else 'cancelled')
    await q.answer();await q.edit_message_text('Troca concluída.' if action=='accept' else 'Proposta recusada.')
    try:await ctx.bot.send_message(r[0],f"Proposta #{ident}: {'concluída' if action=='accept' else 'recusada'}.")
    except Exception:pass

async def market(update,ctx):
    uid=update.effective_user.id;args=ctx.args;cmd=update.effective_message.text.split()[0].split('@')[0]
    with tx() as cur:
        if cmd=='/oferecer':
            if len(args)<2:raise ValueError('Use /oferecer ID quantidade [#tag aceita]. Cartas ficam reservadas; /minhasofertas remove o oferta.')
            cid,n=int(args[0]),int(args[1]);lock_users(cur,uid);meta={c['id']:c for c in catalog(cur)}
            if n<1 or cid not in meta or inventory(cur,uid).get(cid,0)<n:raise ValueError('Quantidade indisponível.')
            accepted=' '.join(args[2:]).strip().lstrip('#')
            if len(accepted)>24 or ' ' in accepted:raise ValueError('Informe uma única #tag aceita ou deixe vazio para qualquer coleção.')
            cur.execute('INSERT INTO beta_market(owner,card,quantity,accepted) VALUES(%s,%s,%s,%s) RETURNING id',(uid,cid,n,accepted));ident=cur.fetchone()[0]
            event(cur,uid,'market_list',card=cid,quantity=n)
            text=f'Oferta #{ident} criado. As cópias continuam no ranking, mas ficam reservadas até troca ou cancelamento.'
        elif args and args[0]=='cancelar':
            lock_users(cur,uid);cur.execute('UPDATE beta_market SET active=FALSE WHERE id=%s AND owner=%s RETURNING id',(int(args[1]),uid))
            if not cur.fetchone():raise ValueError('Oferta não encontrado na sua conta.')
            text='Oferta cancelado; cópias liberadas no inventário.'
        else:
            term=' '.join(args).strip();own=cmd=='/minhasofertas'
            cur.execute("""SELECT m.id,c.id,c.nome,m.quantity,m.accepted,u.apelido FROM beta_market m JOIN cartas c ON c.id=m.card
               JOIN usuarios u ON u.user_id=m.owner WHERE m.active AND m.quantity>0
               AND (%s=FALSE OR m.owner=%s) AND (%s='' OR lower(c.nome) LIKE lower(%s) OR c.id::text=%s)
               ORDER BY m.id DESC LIMIT 12""",(own,uid,term,'%'+term+'%',term));rows=cur.fetchall()
            text='📡 <b>'+('Minhas ofertas' if own else 'Sintoniza · Ecco-Mix')+'</b>\n\n'
            text+='<blockquote>Suas repetidas podem completar outra coleção.</blockquote>\n\n'
            text+='\n'.join(f"• <b>{escape(r[2][:35])}</b> · {r[3]}x · #{r[0]}" for r in rows) or 'Nenhuma oferta encontrada.'
            buttons=[[B(('Retirar ' if own else 'Abrir ')+str(r[0]),callback_data=f"sint|{'remove' if own else 'open'}|{r[0]}")] for r in rows]
            buttons.append([B('🎴 Oferecer cartas',callback_data='sint|offer'),B('📋 Minhas ofertas',callback_data='sint|mine')])
            await update.effective_message.reply_text(text,parse_mode='HTML',reply_markup=K(buttons));return
    await update.effective_message.reply_text(text,parse_mode='HTML')

async def market_trade(update,ctx,session_token=None):
    ident,body=' '.join(ctx.args).split(',',1);left,right=map(parse_items,body.split(' - ',1));uid=update.effective_user.id
    if len(right)!=1:raise ValueError('Cada troca automática usa um único oferta e seu ID anunciado.')
    with tx() as cur:
        sessions.guard(cur)
        cur.execute('SELECT owner FROM beta_market WHERE id=%s',(int(ident),));owner=cur.fetchone()
        if not owner or owner[0]==uid:raise ValueError('Escolha um oferta de outro jogador.')
        sessions.require(cur,session_token,uid,owner[0],'sintoniza');cur.execute('SELECT card,quantity,accepted,active FROM beta_market WHERE id=%s FOR UPDATE',(int(ident),));listing=cur.fetchone()
        cid,n=next(iter(right.items()))
        if not listing or not listing[3] or cid!=listing[0] or n>listing[1]:raise ValueError('Oferta sem esse estoque.')
        from .transfer_safety import claim,operation_key
        q=getattr(update,'callback_query',None)
        if q:
            key=operation_key('sintoniza',uid,q.message.chat.id,q.message.message_id)
            if not claim(cur,key,uid,'sintoniza'):raise ValueError('Esta confirmação já foi processada; nenhuma carta foi transferida novamente.')
        meta={c['id']:c for c in catalog(cur)};check_trade(left,right,meta)
        stock=inventory(cur,uid)
        if any(stock.get(cid,0)<n for cid,n in left.items()):raise ValueError('Faltam cópias livres; troca não realizada.')
        if listing[2] and any(listing[2].casefold() not in [t.casefold() for t in meta[c]['tags']] for c in left):raise ValueError('O colecionador não autorizou as tags dessas cartas.')
        # Libera somente as cópias negociadas antes de retirá-las da reserva.
        cur.execute('UPDATE beta_market SET quantity=quantity-%s,active=(quantity>%s) WHERE id=%s',(n,n,int(ident)))
        transfer(cur,uid,owner[0],left);transfer(cur,owner[0],uid,right)
        event(cur,uid,'market_trade',other=owner[0],give=left,receive=right);event(cur,owner[0],'market_trade',other=uid,give=right,receive=left)
        sessions.finish(cur,session_token)
    await update.effective_message.reply_text('Troca automática concluída conforme as condições autorizadas pelo colecionador.')

async def sintoniza_callback(update,ctx):
    q=update.callback_query;await q.answer();parts=q.data.split('|');action=parts[1];uid=q.from_user.id
    if action=='offer':
        await q.message.reply_text('🎴 <b>Oferecer cartas</b>\n\nEnvie <code>/oferecer ID quantidade #tag</code>.\n<blockquote>A tag é opcional e limita as cartas aceitas. Suas cópias ficam reservadas até a troca ou retirada.</blockquote>',parse_mode='HTML');return
    if action=='mine':
        ctx.args=[]
        proxy=type('OfferMessage',(),{'text':'/minhasofertas','reply_text':q.message.reply_text})()
        await market(type('OfferUpdate',(),{'effective_user':q.from_user,'effective_message':proxy})(),ctx);return
    ident=int(parts[2]) if action in ("open","remove") else 0
    if action=='remove':
        with tx() as cur:
            lock_users(cur,uid);cur.execute('UPDATE beta_market SET active=FALSE WHERE id=%s AND owner=%s RETURNING id',(ident,uid))
            if not cur.fetchone():raise ValueError('Esta oferta não pertence a você.')
        await q.edit_message_text('Oferta retirada. As cópias estão livres na coleção.');return
    if action=='open':
        with tx() as cur:
            cur.execute('SELECT owner,card,quantity,accepted FROM beta_market WHERE id=%s AND active',(ident,));r=cur.fetchone()
            if not r:raise ValueError('Oferta encerrada.')
            token=sessions.begin(cur,uid,r[0],'sintoniza')
        ctx.user_data['sintoniza_pick']=(ident,r[1],r[2],token)
        await q.message.reply_text(f'📡 <b>Oferta #{ident}</b>\nCarta #{r[1]} · {r[2]} cópias disponíveis\nAceita: {escape(r[3] or "qualquer coleção")}\n\n<blockquote>Envie a quantidade desejada, seguida de | e das suas cartas.\nExemplo: <code>1 | 699x2, 700</code></blockquote>',parse_mode='HTML');return
    if action=='confirm':
        quote=ctx.user_data.pop('sintoniza_quote',None)
        if not quote or quote[0]!=parts[2]:raise ValueError('Revisão expirada. Abra a oferta novamente.')
        _,offer,give,cid,n,session_token=quote
        ctx.args=[f'{offer},',give,'-',f'{cid}x{n}']
        await market_trade(update,ctx,session_token)
        await q.edit_message_reply_markup(reply_markup=None)

async def sintoniza_text(update,ctx):
    pick=ctx.user_data.get('sintoniza_pick');text=update.effective_message.text or ''
    if not pick:return
    if text.startswith('/'):
        sessions.cancel(update.effective_user.id,pick[3])
        ctx.user_data.pop('sintoniza_pick',None);return
    from telegram.ext import ApplicationHandlerStop
    try:
        amount,raw=text.split('|',1);n=int(amount.strip());offer,cid,stock,session_token=pick
        if not 1<=n<=stock:raise ValueError('Quantidade indisponível.')
        left=parse_items(raw)
        with tx() as cur:
            meta={c['id']:c for c in catalog(cur)};check_trade(left,{cid:n},meta)
            have=inventory(cur,update.effective_user.id)
            if any(have.get(c,0)<q for c,q in left.items()):raise ValueError('Faltam cópias livres na sua coleção.')
        token=secrets.token_hex(8);ctx.user_data['sintoniza_quote']=(token,offer,raw.strip(),cid,n,session_token)
        ctx.user_data.pop('sintoniza_pick',None)
        await update.effective_message.reply_text(f'📡 <b>Revisar sintonia</b>\n\nVocê entrega:\n{describe(left,meta)}\n\nVocê recebe:\n{describe({cid:n},meta)}\n\n<blockquote>Equivalência atendida. O estoque será conferido novamente ao confirmar.</blockquote>',parse_mode='HTML',reply_markup=K([[B('✅ Confirmar troca',callback_data='sint|confirm|'+token)]]))
    except (ValueError,KeyError) as error:
        await update.effective_message.reply_text(str(error) if isinstance(error,ValueError) else 'Confira os IDs informados.')
    raise ApplicationHandlerStop
