"""Ofertas individuais persistentes; compra única e reroll transacional."""
import asyncio,base64,io,json,secrets,logging,hashlib
from collections import OrderedDict
from datetime import datetime
from pathlib import Path
from html import escape
from telegram import InlineKeyboardButton as B,InlineKeyboardMarkup as K,InputMediaPhoto
from .beta_common import S,tx,lock_users,catalog,inventory,transfer,decode,describe
from .beta_rules import week_key,offers,PRICES,PAY_CARDS
from .beta_store import event

TRANSPARENT='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGNgYGBgAAAABQABpfZFQAAAAABJRU5ErkJggg=='
ROOT=Path(__file__).resolve().parents[1]
NUMBERS=('1️⃣','2️⃣','3️⃣','4️⃣','5️⃣')
_ART_CACHE=OrderedDict()
_ART_PENDING={}
_IMAGE_CACHE=OrderedDict()

def _remember(cache,key,value,limit):
    cache[key]=value;cache.move_to_end(key)
    while len(cache)>limit:cache.popitem(last=False)

def refresh_media(cur,data):
    cur.execute('SELECT id,nome,file_id,media_type FROM cartas WHERE id=ANY(%s)',([c['id'] for c in data],))
    live={row[0]:row[1:] for row in cur.fetchall()}
    for c in data:
        if c['id'] in live:c['name'],c['file_id'],c['media_type']=live[c['id']]
    return data

def tier_icon(tier):
    from .emoji_rules import BASIC_TIERS
    import re
    icon=S.get('obter_emoji_tier',lambda t:BASIC_TIERS[t])(tier)
    match=re.search(r'emoji-id=["\'](\d+)["\']',icon)
    return f'<tg-emoji emoji-id="{match[1]}">{BASIC_TIERS[tier]}</tg-emoji>' if match else BASIC_TIERS[tier]

def panel(week,data):
    lines=['🛍️ <b>Sua seleção semanal</b>','']
    available=[]
    for i,c in enumerate(data):
        state=' · <b>OUT</b>' if c['bought'] else ''
        lines.append(f"{NUMBERS[i]} {tier_icon(c['effective_tier'])} <b>{escape(c['name'][:32])}</b>{state}")
        if not c['bought']:available.append(B(NUMBERS[i],callback_data=f"weekly|{week}|{i}|{c['token']}"))
    lines+=['','<blockquote>Toque no número para ver o preço e pagar.\nUma cópia por oferta · renova segunda.</blockquote>']
    rows=[available] if available else []
    rows.append([B('🔄 Atualizar',callback_data='weeklyrefresh'),B('🫧 Renovar · VIP',callback_data=f'weeklyroll|{week}')])
    return '\n'.join(lines),K(rows)


def get_set(uid):
    week=week_key()
    with tx() as cur:
        lock_users(cur,uid)
        cur.execute('SELECT offers FROM weekly_sets WHERE user_id=%s AND week=%s',(uid,week));row=cur.fetchone()
        if row and decode(row[0]):return week,refresh_media(cur,decode(row[0]))
        data=offers(catalog(cur,True))
        if not data:return week,[]
        for c in data:c.update(bought=False,token=secrets.token_hex(4))
        cur.execute('INSERT INTO weekly_sets(user_id,week,offers) VALUES(%s,%s,%s::jsonb) ON CONFLICT(user_id,week) DO UPDATE SET offers=EXCLUDED.offers',(uid,week,json.dumps(data)))
        event(cur,uid,'weekly_offers',week=week,offers=[{'id':c['id'],'tier':c['effective_tier'],'price':c['price']} for c in data])
        return week,data

def _photo(raw):
    from PIL import Image,ImageOps
    with Image.open(io.BytesIO(raw)) as im:
        im.seek(0);im=ImageOps.exif_transpose(im).convert('RGB')
        im=ImageOps.fit(im,(300,400),method=Image.Resampling.LANCZOS)
        out=io.BytesIO();im.save(out,'JPEG',quality=90)
    return 'data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode()

async def _load_art(bot,card):
    file=await bot.get_file(card['file_id']);buf=io.BytesIO();await file.download_to_memory(buf)
    raw=buf.getvalue()
    try:return await asyncio.to_thread(_photo,raw)
    except Exception:pass
    # Animações do Telegram costumam ser MP4; arquivos locais permitem buscar o índice moov no fim.
    import shutil,tempfile
    executable=shutil.which('ffmpeg')
    if not executable:
        import imageio_ffmpeg
        executable=imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory(prefix='ecco-weekly-') as folder:
        source=Path(folder)/'animation.mp4';source.write_bytes(raw)
        proc=await asyncio.create_subprocess_exec(executable,'-v','error','-i',str(source),'-frames:v','1',
            '-vf','scale=300:400:force_original_aspect_ratio=increase,crop=300:400','-f','image2pipe','-vcodec','mjpeg','pipe:1',
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.DEVNULL)
        try:frame,_=await asyncio.wait_for(proc.communicate(),15)
        except BaseException:
            if proc.returncode is None:proc.kill();await proc.wait()
            raise
        if proc.returncode or not frame:raise ValueError('Animação sem prévia válida')
    return await asyncio.to_thread(_photo,frame)

def _art_finished(key,task):
    _ART_PENDING.pop(key,None)
    if task.cancelled():return
    try:_remember(_ART_CACHE,key,task.result(),96)
    except Exception as error:logging.getLogger(__name__).warning('Prévia de carta indisponível (%s)',type(error).__name__)

async def art(bot,card):
    key=(card['file_id'],card['media_type'])
    if key in _ART_CACHE:
        _ART_CACHE.move_to_end(key);return _ART_CACHE[key]
    task=_ART_PENDING.get(key)
    if task is None:
        task=asyncio.create_task(_load_art(bot,card));_ART_PENDING[key]=task
        task.add_done_callback(lambda t:_art_finished(key,t))
    try:return await asyncio.shield(task)
    except Exception:
        # Não guarda falhas: a próxima abertura tenta novamente.
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(300,400),'#dfeef7');d=ImageDraw.Draw(im);d.text((30,170),f"#{card['id']}\nPrevia indisponivel",fill='#35556a');b=io.BytesIO();im.save(b,'PNG')
        return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()

async def render_panel(image_data):
    key=hashlib.sha256(json.dumps(image_data,sort_keys=True).encode()).digest()
    if key in _IMAGE_CACHE:
        _IMAGE_CACHE.move_to_end(key);return _IMAGE_CACHE[key]
    from .weekly_render import render_fallback
    png=await asyncio.to_thread(render_fallback,image_data)
    _remember(_IMAGE_CACHE,key,png,16)
    return png

async def show(target,ctx,uid):
    week,data=await asyncio.to_thread(get_set,uid)
    if not data:
        await target.reply_text('Ainda não há ofertas públicas suficientes. A loja renova na segunda-feira, à meia-noite de São Paulo.');return
    arts=await asyncio.gather(*(art(ctx.bot,c) for c in data))
    image_data={'cards':[{'art':raw,'frame':TRANSPARENT} for raw in arts],
                'sold':[i+1 for i,c in enumerate(data) if c['bought']]}
    png=await render_panel(image_data)
    caption,markup=panel(week,data)
    payload=dict(caption=caption,parse_mode='HTML')
    if getattr(target,'photo',None):
        await target.edit_media(InputMediaPhoto(io.BytesIO(png),**payload),reply_markup=markup)
        ctx.user_data['weekly_panel']=target
    else:
        sent=await target.reply_photo(io.BytesIO(png),reply_markup=markup,**payload)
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
    await msg.reply_text(f"{tier_icon(c['effective_tier'])} <b>#{c['id']} {escape(c['name'][:48])}</b>\n\n<blockquote>Você entrega:\n{payment}</blockquote>\n\nConfirmar esta compra?",parse_mode='HTML',reply_markup=K([[B('✅ Confirmar',callback_data='weeklybuy|'+nonce),B('Cancelar',callback_data='weeklycancel')]]))

async def callback(update,ctx):
    q=update.callback_query;uid=q.from_user.id;p=q.data.split('|');await q.answer()
    if p[0]=='weeklyrefresh':
        await show(q.message,ctx,uid);return
    if p[0]=='weekly':
        week,index,token=p[1],int(p[2]),p[3]
        with tx() as cur:_,c=validate_offer(cur,uid,week,index,token)
        ctx.user_data['weekly_payment']=(week,index,token)
        await q.message.reply_text(
            f"{tier_icon(c['effective_tier'])} <b>{escape(c['name'][:48])}</b>\n\n"
            f"🎵 <b>{c['price']} EC</b>  ou  🔁 <b>{c['pay']} cartas do mesmo tier</b>\n\n"
            '<blockquote>Para entregar cartas, envie:\n<code>/semanal pagar 699x2, 700</code>\nVocê revisa antes de confirmar.</blockquote>',parse_mode='HTML',
            reply_markup=K([[B('🎵 Pagar moedas',callback_data=f'weeklycoins|{week}|{index}|{token}'),B('⬅️ Loja',callback_data='weeklyrefresh')]]))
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
