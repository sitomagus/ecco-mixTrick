"""Preços e planejamento da loja: uma fonte para cálculo e apresentação."""
MIX_PRICE=60
SALE_PRICES={1:2,2:3,3:6,4:12,5:20,6:1200}
EVENT_SALE_PRICE=120


def sale_value(tier,event_id=None,uses_tiers=True):
    if event_id is not None:return EVENT_SALE_PRICE
    return SALE_PRICES[int(tier) if uses_tiers else 1]


def sale_plan(cards,quantity):
    """Distribui por versão em O(n), sem criar um item por cópia do inventário."""
    if quantity<1:raise ValueError('Informe uma quantidade maior que zero.')
    remaining=quantity;plan=[]
    for card in sorted(cards,key=lambda c:(c['tier'],c['id'])):
        amount=min(remaining,int(card['quantity']))
        if amount:
            plan.append({'id':card['id'],'quantity':amount,'unit':sale_value(card['tier'],card['event_id'],card['uses_tiers']),
                         'name':card['name'],'label':card['event_name'] or ('SS+' if card['tier']==6 else f"Tier {card['tier']}" if card['uses_tiers'] else 'Unitário')})
            remaining-=amount
        if not remaining:break
    if remaining:raise ValueError('Você não tem essa quantidade disponível.')
    return plan,sum(row['quantity']*row['unit'] for row in plan)


SHOP_TEXTS={
'loja_menu':'{emoji_eccocoin} <b>ECCOCOIN</b>\n\n🫧 Saldo: <b>{saldo}</b> EccoCoins\n{emoji_mix} Mixes disponíveis: <b>{giros}</b>\n\n<blockquote>💿 <b>Valor de venda por cópia</b>\n{tabela}</blockquote>\n\n<b>1 mix = {preco_mix} EccoCoins</b>\nVenda cartas ou troque suas moedas por novos mixes.',
'loja_venda_prompt':'🔎 <b>Qual nome você quer vender?</b>\n\nDigite o nome, um trecho ou o ID da carta. Você verá as versões e os valores antes de confirmar.',
'loja_venda_quantidade':'💿 <b>{carta}</b>\n{detalhes}\n\nVocê tem <b>{quantidade}</b> cópias disponíveis. Escolha quantas quer vender.',
'loja_busca_prompt':'🔎 Envie o nome ou ID da carta que deseja vender.',
'loja_busca_vazia':'Não encontrei cartas suas com <b>{busca}</b>. Tente outro nome ou navegue pelo inventário.',
'loja_custom_prompt':'✏️ Envie a quantidade que deseja vender: de <b>1 a {maximo}</b>.',
'loja_venda_confirmacao':'💿 <b>Revisar venda</b>\n\n{itens}\n\n<blockquote>♻️ Total: <b>{quantidade}</b> cópias\n{emoji_eccocoin} Você recebe: <b>{recebido}</b> EccoCoins</blockquote>\n\nAs cópias vendidas saem do inventário. Confirmar?',
'loja_vendido':'✅ <b>Venda concluída</b>\n\n♻️ {quantidade} cópias vendidas\n{emoji_eccocoin} Recebeu: <b>{recebido}</b> EccoCoins\nSaldo atual: <b>{saldo}</b> EccoCoins',
'loja_compra_prompt':'{emoji_mix} <b>Comprar mixes</b>\n\nCada mix custa <b>{preco_mix} EccoCoins</b>.\nSaldo: <b>{saldo}</b> EccoCoins · até <b>{max_giros}</b> mixes.\n\nEscolha uma quantidade ou digite outra.',
'loja_compra_confirmacao':'{emoji_mix} <b>Revisar compra</b>\n\n<b>{quantidade}</b> mixes por <b>{preco}</b> EccoCoins.\nSaldo após a compra: <b>{saldo_depois}</b> EccoCoins.\n\nConfirmar?',
'loja_compra_custom':'✏️ Quantos mixes deseja comprar? Envie de <b>1 a {maximo}</b>. Cada mix custa {preco_mix} EccoCoins.',
'loja_comprado':'✅ <b>Mixes comprados</b>\n\n{emoji_mix} +<b>{quantidade}</b> mixes · <b>{preco}</b> EccoCoins\nSaldo: <b>{saldo}</b> EccoCoins\nMixes disponíveis: <b>{giros}</b>',
}
SHOP_VARS={
'loja_menu':'{saldo}, {giros}, {tabela}, {preco_mix}',
'loja_venda_prompt':'(sem variáveis)', 'loja_venda_quantidade':'{carta}, {detalhes}, {quantidade}',
'loja_busca_prompt':'(sem variáveis)', 'loja_busca_vazia':'{busca}', 'loja_custom_prompt':'{maximo}',
'loja_venda_confirmacao':'{itens}, {quantidade}, {recebido}', 'loja_vendido':'{quantidade}, {recebido}, {saldo}',
'loja_compra_prompt':'{preco_mix}, {saldo}, {max_giros}', 'loja_compra_confirmacao':'{quantidade}, {preco}, {saldo_depois}',
'loja_compra_custom':'{maximo}, {preco_mix}', 'loja_comprado':'{quantidade}, {preco}, {saldo}, {giros}',
}
