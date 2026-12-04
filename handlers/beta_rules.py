"""Regras versionadas: sem probabilidades nos textos públicos."""
from collections import defaultdict
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import random
import re

VERSION='beta-2026-12-04-v2'
SS_CHANCE=.001
WEIGHTS={1:48,2:27,3:15,4:7,5:3}
CUTS={1:50,2:40,3:35,4:30,5:10,6:1}
BONUS={1:5,2:7,3:9,4:12,5:15,6:50}
PRICES={1:20,2:40,3:80,4:160,5:240,6:3000}
PAY_CARDS={1:3,2:3,3:3,4:2,5:2,6:2}
POINTS={1:1,2:2,3:4,4:8,5:16}
SLOTS=({1:65,2:35},{1:65,2:35},{2:20,3:55,4:25},{2:20,3:55,4:25},{3:45,4:35,5:19,6:1})

def week_key(now=None):
    now=now or datetime.now(ZoneInfo('America/Sao_Paulo'))
    now=now.astimezone(ZoneInfo('America/Sao_Paulo'))
    return (now.date()-timedelta(days=now.weekday())).isoformat()

def draw(cards,count,rng=random):
    """Tuplas do catálogo: id em 0, tier em 8; sorteia tier, depois ID."""
    pools=defaultdict(list)
    for card in cards:pools[int(card[8])].append(card)
    common=[t for t in WEIGHTS if pools[t]]
    if not common:raise ValueError('Este conjunto não possui cartas comuns disponíveis para mixar.')
    result=[]
    for _ in range(count):
        tier=6 if pools[6] and rng.random()<SS_CHANCE else rng.choices(common,weights=[WEIGHTS[t] for t in common],k=1)[0]
        result.append(rng.choice(pools[tier]))
    return result

def offers(cards,rng=random,slots=None):
    """Lista de dicts: id, tier, usa_tiers, event_id. Nunca repete ID."""
    selected=[];used=set()
    eligible=[c for c in cards if not c.get('event_id')]
    for index in (range(5) if slots is None else slots):
        distribution=SLOTS[index]
        pools=defaultdict(list)
        for c in eligible:
            tier=c['tier'] if c['usa_tiers'] else 1
            if c['id'] not in used:pools[tier].append(c)
        available=[t for t in distribution if pools[t]]
        # SS+ nunca vira garantido por falta dos tiers comuns da posição.
        if not any(t!=6 for t in available):
            available=[t for t in WEIGHTS if pools[t]]
        if not available:break
        weights=[distribution.get(t,WEIGHTS.get(t,1)) for t in available]
        tier=rng.choices(available,weights=weights,k=1)[0]
        c=dict(rng.choice(pools[tier]));used.add(c['id']);c.update(slot=index+1,price=PRICES[tier],pay=PAY_CARDS[tier],effective_tier=tier)
        selected.append(c)
    return selected

def offers_for_slots(cards,slots,rng=random):return offers(cards,rng,slots)

def parse_items(text):
    """699x2, 700 ou #699. Formato canônico: IDxquantidade."""
    items={}
    for token in re.split(r'[,;\s]+',text.strip()):
        if not token:continue
        m=re.fullmatch(r'#?(\d+)(?:[x×](\d+))?',token,re.I)
        if not m:raise ValueError('Use IDs e quantidades: 699x2, 700x1.')
        cid,n=int(m[1]),int(m[2] or 1)
        if cid<1 or n<1 or n>1000000:raise ValueError('Quantidade inválida.')
        items[cid]=items.get(cid,0)+n
    if not items or len(items)>30:raise ValueError('Informe de 1 a 30 IDs por operação.')
    return items

def score(items,metadata):
    normal=0;ss=0;events={}
    for cid,n in items.items():
        c=metadata[cid]
        if c.get('event_id'):events[c['event_id']]=events.get(c['event_id'],0)+n
        elif c['usa_tiers'] and c['tier']==6:ss+=n
        else:normal+=POINTS[c['tier'] if c['usa_tiers'] else 1]*n
    return normal,ss,events

def equivalent(left,right,metadata):
    return score(left,metadata)==score(right,metadata)
