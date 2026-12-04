"""Ofertas individuais persistentes; compra única e reroll transacional."""
import asyncio,base64,io,json,secrets,logging
from datetime import datetime
from pathlib import Path
from html import escape
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K,InputMediaPhoto
from .beta_common import S,tx,lock_users,catalog,inventory,transfer,decode,describe
from .beta_rules import week_key,offers,PRICES,PAY_CARDS
from .beta_store import event

TRANSPARENT='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg=='
ROOT=Path(__file__).resolve().parents[1]

def get_set(uid):
    week=week_key()
    with tx() as cur:
        lock_users(cur,uid)
        cur.execute('SELECT offers FROM weekly_sets WHERE user_id=%s AND week=%s',(uid,week));row=cur.fetchone()
        if row and decode(row[0]):return week,decode(row[0])
        data=offers(catalog(cur,True))
        if not data:return week,[]
        for c in data:c.update(bought=False,token=secrets.token_hex(4))
        cur.execute('INSERT INTO weekly_sets(user_id,week,offers) VALUES(%s,%s,%s::jsonb) ON CONFLICT(user_id,week) DO UPDATE SET offers=EXCLUDED.offers',(uid,week,json.dumps(data)))
        event(cur,uid,'weekly_offers',week=week,offers=[{'id':c['id'],'tier':c['effective_tier'],'price':c['price']} for c in data])
        return week,data

async def art(bot,card):
    try:
        file=await bot.get_file(card['file_id']);buf=io.BytesIO();await file.download_to_memory(buf)
        from PIL import Image
        try:
            im=Image.open(buf);im.seek(0);out=io.BytesIO();im.convert('RGB').save(out,'PNG');raw=out.getvalue()
        except Exception:
            proc=await asyncio.create_subprocess_exec('ffmpeg','-v','error','-i','pipe:0','-frames:v','1','-f','image2pipe','-vcodec','png','pipe:1',stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
            try:raw,_=await asyncio.wait_for(proc.communicate(buf.getvalue()),20)
            except BaseException:proc.kill();await proc.wait();raise
            if not raw:raise ValueError('Prévia indisponível')
        return 'data:image/png;base64,'+base64.b64encode(raw).decode()
    except Exception:
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(300,400),'#dfeef7');d=ImageDraw.Draw(im);d.text((30,170),f"#{card['id']}\nPrevia indisponivel",fill='#35556a');b=io.BytesIO();im.save(b,'PNG')
        return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()

async def show(target,ctx,uid):
    week,data=await asyncio.to_thread(get_set,uid)
    if not data:
        await target.reply_text('Ainda não há ofertas públicas suficientes. A loja renova na segunda-feira, à meia-noite de São Paulo.');return
    from music.runtime import render
    arts=await asyncio.gather(*(art(ctx.bot,c) for c in data))
    image_data={'cards':[{'art':raw,'frame':TRANSPARENT} for raw in arts],
                'sold':[i+1 for i,c in enumerate(data) if c['bought']]}
    try:png=await render(image_data,template=ROOT/'assets/templates/weekly.html')
    except Exception as error:
        logging.getLogger(__name__).warning('Render semanal indisponível; usando composição oficial de reserva (%s)',type(error).__name__)
        from .weekly_render import render_fallback
        png=await asyncio.to_thread(render_fallback,image_data)
    lines=['🛍️ <b>Seleção da semana</b>',f'Semana de {week} · ofertas pessoais','']
    buttons=[]
    for i,c in enumerate(data):
        t=c['effective_tier'];label='SS+' if t==6 else f'Tier {t}'
        lines.append(f"{i+1}. <b>{escape(c['name'][:48])}</b> · {label} · "+('OUT' if c['bought'] else f"{c['price']} EC ou {c['pay']} cartas do mesmo tier"))
        if not c['bought']:buttons.append([B(f"{i+1} · Escolher pagamento",callback_data=f"weekly|{week}|{i}|{c['token']}")])
    lines+=['','Uma cópia por oferta. Trocas/loja não avançam a Vitrine.']
    buttons.append([B('🫧 Renovar ofertas · VIP',callback_data=f'weeklyroll|{week}')])
    payload=dict(caption='\n'.join(lines),parse_mode='HTML')
    if getattr(target,'photo',None):
        await target.edit_media(InputMediaPhoto(io.BytesIO(png),**payload),reply_markup=K(buttons))
        ctx.user_data['weekly_panel']=target
    else:
        sent=await target.reply_photo(io.BytesIO(png),reply_markup=K(buttons),**payload)
        ctx.user_data['weekly_panel']=sent

async def command(update,ctx):
    uid=update.effective_user.id;S['verificar_usuario'](uid,update.effective_user.username)
    if ctx.args and ctx.args[0].lower()=='pagar':
        pending=ctx.user_data.get('weekly_payment')
        if not pending:await update.effective_message.reply_text('Escolha uma oferta pelo /semanal.');return
        from .beta_rules import parse_items
        items=parse_items(' '.join(ctx.args[1:]));week,index,token=pending
        await preview(update.effective_message,ctx,uid,week,index,token,items)
    else:await show(update.effective_message,ctx,uid)

def validate_offer(cur,uid,week,index,token):
    if week!=week_key():raise ValueError('A semana mudou. Abra /semanal novamente.')
    lock_users(cur,uid)
    cur.execute('SELECT offers FROM weekly_sets WHERE user_id=%s AND week=%s FOR UPDATE',(uid,week));row=cur.fetchone()
    if not row:raise ValueError('Abra /semanal para gerar suas ofertas.')
    data=decode(row[0])
    if index<0 or index>=len(data):raise ValueError('Oferta inválida.')
    c=data[index]
    if c['token']!=token or c['bought']:raise ValueError('Oferta comprada ou renovada. Abra /semanal.')
    return data,c

def check_payment(cur,uid,c,items):
    meta={x['id']:x for x in catalog(cur,True)}
    if c['id'] not in meta:raise ValueError('Esta oferta deixou de estar disponível.')
    effective=meta[c['id']]['tier'] if meta[c['id']]['usa_tiers'] else 1
    if effective!=c['effective_tier']:raise ValueError('O tier desta oferta mudou. Tente na próxima seleção.')
    if items is not None:
        have=inventory(cur,uid)
        if sum(items.values())!=c['pay']:raise ValueError(f"Entregue exatamente {c['pay']} cópias.")
        allmeta={x['id']:x for x in catalog(cur)}
        for cid,n in items.items():
            v=allmeta.get(cid)
            if not v or v['event_id'] or (v['tier'] if v['usa_tiers'] else 1)!=c['effective_tier']:raise ValueError('Todas as cartas devem ser do mesmo tier da oferta, sem eventos.')
            if have.get(cid,0)<n:raise ValueError(f'Faltam cópias disponíveis de #{cid}.')
        return describe(items,allmeta)
    cur.execute('SELECT aqua_coins FROM usuarios WHERE user_id=%s',(uid,))
    if cur.fetchone()[0]<c['price']:raise ValueError('EccoCoins insuficientes. Você pode entregar cartas do mesmo tier.')
    return f"{c['price']} EccoCoins"

async def preview(msg,ctx,uid,week,index,token,items):
    with tx() as cur:
        _,c=validate_offer(cur,uid,week,index,token);payment=check_payment(cur,uid,c,items)
    nonce=secrets.token_hex(5);ctx.user_data['weekly_quote']=(nonce,week,index,token,items)
    await msg.reply_text(f"Receber: <b>#{c['id']} {escape(c['name'])}</b>\n\nEntregar:\n{payment}\n\nA confirmação consome o pagamento e encerra esta oferta.",parse_mode='HTML',reply_markup=K([[B('✅ Confirmar',callback_data='weeklybuy|'+nonce)],[B('Cancelar',callback_data='weeklycancel')]]))

async def callback(update,ctx):
    q=update.callback_query;uid=q.from_user.id;p=q.data.split('|');await q.answer()
    if p[0]=='weekly':
        week,index,token=p[1],int(p[2]),p[3]
        with tx() as cur:_,c=validate_offer(cur,uid,week,index,token)
        ctx.user_data['weekly_payment']=(week,index,token)
        await q.message.reply_text(f"{c['name']} · {c['price']} EC ou {c['pay']} cartas.\n\nPara entregar cartas: /semanal pagar IDxquantidade, IDxquantidade\nEx.: /semanal pagar 699x2, 700\nVocê revisará os IDs antes de confirmar.",reply_markup=K([[B('🎵 Pagar EccoCoins',callback_data=f'weeklycoins|{week}|{index}|{token}')]]))
    elif p[0]=='weeklycoins':await preview(q.message,ctx,uid,p[1],int(p[2]),p[3],None)
    elif p[0]=='weeklycancel':
        ctx.user_data.pop('weekly_quote',None);await q.edit_message_reply_markup(reply_markup=None)
    elif p[0]=='weeklybuy':
        quote=ctx.user_data.pop('weekly_quote',None)
        if not quote or quote[0]!=p[1]:raise ValueError('Confirmação expirada. Abra /semanal.')
        _,week,index,token,items=quote
        with tx() as cur:
            data,c=validate_offer(cur,uid,week,index,token);check_payment(cur,uid,c,items)
            if items is None:cur.execute('UPDATE usuarios SET aqua_coins=aqua_coins-%s WHERE user_id=%s',(c['price'],uid))
            else:transfer(cur,uid,None,items)
            S['_adicionar_inventario'](cur,uid,c['id'],1);c['bought']=True
            cur.execute('UPDATE weekly_sets SET offers=%s::jsonb WHERE user_id=%s AND week=%s',(json.dumps(data),uid,week))
            event(cur,uid,'weekly_buy',card=c['id'],tier=c['effective_tier'],coins=-c['price'] if items is None else 0,cards=items)
        await q.edit_message_reply_markup(reply_markup=None)
        # Atualiza a mensagem original do painel sempre que ela ainda estiver acessível.
        message=ctx.user_data.get('weekly_panel')
        if message:
            try:await show(message,ctx,uid);return
            except Exception:pass
        await show(q.message,ctx,uid)
    elif p[0]=='weeklyroll':
        nonce=secrets.token_hex(8)
        ctx.user_data['weekly_roll_quote']=(nonce,p[1])
        await q.message.reply_text('Renovar somente as ofertas não compradas? As compras OUT permanecem. Seu VIP inclui três renovações por ciclo mensal.',reply_markup=K([[B('Confirmar renovação',callback_data='weeklyrollok|'+nonce)]]))
    elif p[0]=='weeklyrollok':
        quote=ctx.user_data.pop('weekly_roll_quote',None)
        if not quote or quote[0]!=p[1]:raise ValueError('Confirmação expirada. Abra /semanal para renovar.')
        week=quote[1]
        with tx() as cur:
            lock_users(cur,uid)
            if week!=week_key():raise ValueError('Semana expirada.')
            cur.execute('SELECT expires,cycle,rerolls FROM beta_vip WHERE user_id=%s FOR UPDATE',(uid,));vip=cur.fetchone()
            if not vip or vip[0].timestamp()<=datetime.now().timestamp() or vip[2]<=0:raise ValueError('Não há renovações VIP disponíveis neste ciclo.')
            cur.execute('SELECT offers FROM weekly_sets WHERE user_id=%s AND week=%s FOR UPDATE',(uid,week));row=cur.fetchone()
            if not row:raise ValueError('Abra /semanal primeiro.')
            old=decode(row[0]);pending=[i for i,c in enumerate(old) if not c['bought']]
            if not pending:raise ValueError('Todas as ofertas desta semana já foram compradas.')
            used={c['id'] for c in old if c['bought']}
            # Cada posição mantém sua distribuição; posições compradas não são substituídas.
            from .beta_rules import offers_for_slots
            fresh=offers_for_slots([c for c in catalog(cur,True) if c['id'] not in used],pending)
            if len(fresh)!=len(pending):raise ValueError('Catálogo insuficiente para renovar sem repetir cartas. Nenhum reroll foi gasto.')
            for i,c in zip(pending,fresh):c.update(bought=False,token=secrets.token_hex(4));old[i]=c
            cur.execute('UPDATE weekly_sets SET offers=%s::jsonb WHERE user_id=%s AND week=%s',(json.dumps(old),uid,week))
            cur.execute('UPDATE beta_vip SET rerolls=rerolls-1 WHERE user_id=%s',(uid,));event(cur,uid,'weekly_reroll',cycle=vip[1])
        await q.edit_message_reply_markup(reply_markup=None);await show(q.message,ctx,uid)
