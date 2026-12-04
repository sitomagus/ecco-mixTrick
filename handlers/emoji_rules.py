"""Símbolos globais, cores de reserva e compatibilidade de botões Premium."""
import re
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest

BASIC_TIERS={1:'🩵',2:'🩷',3:'💚',4:'🧡',5:'❤️',6:'🟪'}
_ICON_FALLBACKS={}
ROLES={
    'mix':('Mixes','🎲'), 'eccocoin':('EccoCoins','🫧'),
    'colecao':('Coleção','🫧'), 'wishlist':('Wishlist','💧'),
    'vitrine':('Vitrine','🪟'), 'perfil':('Perfil','🖥️'),
    'tags':('Tags','🏷️'), 'curtida':('Curtida','🪼'),
}
_ROLE_BY_KEY={'giro':'mix','menu_girar':'mix','sem_giros':'mix','loja_':'eccocoin',
              'colecao_':'colecao','wishlist_':'wishlist','vitrine_':'vitrine','perfil_':'perfil'}


def role_emoji(role,getter,mode='premium'):
    if mode=='basico': return getter('emoji_basico_'+role,ROLES[role][1])
    return getter('emoji_padrao_'+role,ROLES[role][1])


def resolve_roles(text,key,getter,mode,linked=True):
    # Marcadores explícitos funcionam mesmo em textos personalizados.
    # Símbolos Premium já escritos manualmente são preservados como exceções.
    if linked:
        role=next((v for prefix,v in _ROLE_BY_KEY.items() if key.startswith(prefix)),None)
        if key in ('info_giros','start_texto'): role='mix'
        if role:
            symbols={'mix':('🎲','🍃','🌿'),'eccocoin':('🫧',),'colecao':('🫧',),
                     'wishlist':('💧',),'vitrine':('🪟',),'perfil':('🖥️',)}.get(role,())
            chunks=re.split(r'(<tg-emoji\b[^>]*>.*?</tg-emoji>)',text,flags=re.S|re.I)
            for i in range(0,len(chunks),2):
                for symbol in symbols: chunks[i]=chunks[i].replace(symbol,'{emoji_'+role+'}')
            text=''.join(chunks)
    for role in ROLES:
        text=text.replace('{emoji_'+role+'}',role_emoji(role,getter,mode))
    return text


def tier_button(label,tier,callback_data,emoji,mode):
    suffix='SS+' if tier==6 else f'T{tier}'
    text=f'{label} {suffix}'.strip()
    match=re.search(r'<tg-emoji\b[^>]*emoji-id=["\'](\d+)["\']',emoji)
    if mode=='premium' and match:
        _ICON_FALLBACKS[match.group(1)]=BASIC_TIERS[tier]
        return InlineKeyboardButton(text,callback_data=callback_data,api_kwargs={'icon_custom_emoji_id':match.group(1)})
    symbol=emoji if mode=='premium' and '<' not in emoji else BASIC_TIERS[tier]
    return InlineKeyboardButton(f'{symbol} {text}',callback_data=callback_data)


def fallback_markup(markup):
    if not markup: return markup
    rows=[]
    for row in markup.inline_keyboard:
        buttons=[]
        for button in row:
            data=button.to_dict()
            icon=data.pop('icon_custom_emoji_id',None)
            if icon:
                m=re.search(r'\bT([1-6])\b|SS\+',data['text'])
                tier=(int(m.group(1)) if m and m.group(1) else 6)
                data['text']=_ICON_FALLBACKS.get(icon,BASIC_TIERS[tier])+' '+data['text']
            buttons.append(InlineKeyboardButton.de_json(data,None))
        rows.append(buttons)
    return InlineKeyboardMarkup(rows)


async def send_with_emoji_fallback(send,**kwargs):
    try:
        return await send(**kwargs)
    except BadRequest as exc:
        message=str(exc).lower()
        if not any(word in message for word in ('emoji','premium','button_icon')) or not kwargs.get('reply_markup'):
            raise
        plain=fallback_markup(kwargs['reply_markup'])
        if plain.to_dict()==kwargs['reply_markup'].to_dict(): raise
        kwargs['reply_markup']=plain
        return await send(**kwargs)


def symbol_button(label,callback_data,emoji,basic,mode):
    match=re.search(r'<tg-emoji\b[^>]*emoji-id=["\'](\d+)["\']',emoji)
    if mode=='premium' and match:
        _ICON_FALLBACKS[match.group(1)]=basic
        return InlineKeyboardButton(label,callback_data=callback_data,api_kwargs={'icon_custom_emoji_id':match.group(1)})
    plain=re.sub('<[^>]+>','',emoji)
    return InlineKeyboardButton(plain+' '+label,callback_data=callback_data)
