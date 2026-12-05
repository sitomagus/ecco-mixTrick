import io
import os
import re
import html
import time
import random
import asyncio
from collections import Counter
from handlers.public_menu import default_commands
from handlers.shop_rules import SHOP_TEXTS, SHOP_VARS
from music import runtime as music_runtime
from handlers import beta_platform, beta_store
from handlers.button_guard import OwnedBot, guard as button_guard
from telegram.request import HTTPXRequest
import psycopg2
from psycopg2.pool import ThreadedConnectionPool, PoolError
from datetime import date, datetime, time as datetime_time, timedelta
from zoneinfo import ZoneInfo
from aiohttp import web
from PIL import Image, ImageOps
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters,
)

# ==========================================
# CONFIGURAÇÕES DO ECCO-MIX TRICK
# ==========================================
TOKEN = os.environ["BOT_TOKEN"].strip()
DATABASE_URL = os.environ["DATABASE_URL"].strip()
WEBHOOK_URL = os.environ["WEBHOOK_URL"].strip().rstrip("/")
PORT = int(os.environ.get("PORT", 8080))

_super_admin_ids_raw = os.environ.get("SUPER_ADMIN_IDS", "").strip()
if _super_admin_ids_raw:
    try:
        SUPER_ADMINS = list(dict.fromkeys(int(value) for value in re.split(r"[,;\s]+", _super_admin_ids_raw) if value.strip()))
    except ValueError as exc:
        raise RuntimeError("SUPER_ADMIN_IDS deve conter IDs numéricos separados por vírgula.") from exc
else:
    try:
        SUPER_ADMINS = [int(os.environ["SUPER_ADMIN_ID"].strip())]
    except (KeyError, ValueError) as exc:
        raise RuntimeError("Configure SUPER_ADMIN_IDS ou SUPER_ADMIN_ID nas variáveis de ambiente do Render.") from exc
if not SUPER_ADMINS:
    raise RuntimeError("Configure pelo menos um ID em SUPER_ADMIN_IDS.")
SUPER_ADMIN_ID = SUPER_ADMINS[0]

GIROS_DIARIOS = 10
FUSO_GIROS = ZoneInfo("America/Sao_Paulo")
LARGURA_CARTA = 900
ALTURA_CARTA = 1200
ED_PAGE_SIZE = 10
CAT_PAGE_SIZE = 15

# Trava em memória para evitar clique duplo simultâneo no giro
GIROS_EM_ANDAMENTO: set[int] = set()

# Pool de conexões e cache em memória para textos/emojis
DB_POOL: ThreadedConnectionPool | None = None
_CONFIG_CACHE: dict[str, str] = {}
_CONFIG_LOADED = False

TIERS_CONFIG = {
    6: {"nome": "SS+ (Ultra raro)", "curto": "SS+", "emoji": "💠", "peso": 1},
    1: {"nome": "Tier 1 (Comum)", "curto": "Tier 1", "emoji": "🌱", "peso": 48},
    2: {"nome": "Tier 2 (Incomum)", "curto": "Tier 2", "emoji": "💧", "peso": 27},
    3: {"nome": "Tier 3 (Raro)", "curto": "Tier 3", "emoji": "🦋", "peso": 15},
    4: {"nome": "Tier 4 (Épico)", "curto": "Tier 4", "emoji": "🔮", "peso": 7},
    5: {"nome": "Tier 5 (Lendário)", "curto": "Tier 5", "emoji": "💠", "peso": 3},
}
CHANCE_SS_PLUS = 0.001

TEXTOS_PADRAO = {
    "musica_menu": music_runtime.HELP,
    "info_musica": (
        "🎧 <b>Sua cápsula musical</b>\n\n"
        "Use /musica para conectar Last.fm ou Spotify e gerar sua retrospectiva em imagem. "
        "A cápsula reúne os artistas e músicas do mês escolhido.\n\n"
        "<blockquote>/lastfm usuario conecta o perfil público.\n"
        "/capsula AAAA-MM consulta o mês no Last.fm.\n"
        "/setspotify abre o login; /spotify AAAA-MM consulta as reproduções disponíveis.</blockquote>\n\n"
        "O login Spotify pode mostrar um histórico parcial. Para minutos, envie o JSON/ZIP musical "
        "com a legenda /spotify AAAA-MM.\n\n/apagar remove só seus dados musicais, com confirmação."
    ),
    "start_texto": (
        "🎧 <b>Ecco-Mix Trick</b>\n\n"
        "🫧 Jogador: <b>{apelido}</b>\n"
        "{emoji_mix} <b>{giros}</b> mixes disponíveis\n\n"
        "<b>Por onde começar?</b>\n"
        "• /mixar — Encontrar novas cartas\n"
        "• /colecao — Abrir sua coleção\n"
        "• /info — Entender como funciona\n"
        "• /comandos — Ver os comandos por assunto"
    ),
    "canal_obrigatorio_prompt": (
        "🔒 Para começar no Ecco-Mix Trick, entre no canal oficial "
        "<a href=\"https://t.me/eccomixclub\">@eccomixclub</a> e toque em "
        "<b>Já entrei · verificar</b>."
    ),
    "comandos_texto": default_commands(),
    "info_inicio": (
        "📘 <b>Bem-vinde ao Ecco-Mix Trick!</b>\n\n"
        "Aqui você coleciona cartas, completa álbuns e interage com outros jogadores.\n\n"
        "Use /start para abrir seu painel e /comandos para consultar a lista completa de comandos."
    ),
    "info_giros": (
        "🎲 <b>Como mixar</b>\n\n"
        "Use /mixar, escolha uma categoria e a quantidade. Você recebe cartas aleatórias entre as disponíveis nessa categoria.\n\n"
        "<blockquote>Você recebe 10 mixes por dia. Eles são repostos à meia-noite, no horário de São Paulo, e acumulam.</blockquote>\n\n"
        "Para fazer vários mixes, use /mixar multiplo. Escolha 1, 5 ou 10 nos botões, ou digite outra quantidade.\n\n"
        "Atalho: /mixar musica abre a quantidade para Música. Até 100 mixes por vez; somente o painel mais recente funciona."
    ),
    "info_cartas": (
        "🎴 <b>Cartas e coleção</b>\n\n"
        "Use /colecao para ver suas cartas e o total de cópias. Para consultar uma carta específica, use /carta com o nome ou o ID.\n\n"
        "Use /colecao com o nome da categoria, subcategoria ou sub-subcategoria para filtrar suas cartas. Para tags, use /col nome ou /col #nome; /tag abre as opções da tag.\n\n"
        "Na coleção, os símbolos mostram seu progresso por artista ou personagem:\n\n"
        "<blockquote>✴️ Você tem uma carta SS+ deste artista ou personagem.\n"
        "❇️ Você já tem todas as versões cadastradas.\n"
        "🛜 O conjunto tem tier único, é de evento ou ainda está incompleto.</blockquote>\n\n"
        "Sua wishlist reúne as cartas que você procura. Toque em 🪼 na carta para curtir e adicioná-la à wishlist."
    ),
    "info_tiers": (
        "🎴 <b>Tiers · raridade das cartas</b>\n\n"
        "Os tiers mostram o quão rara é cada carta:\n\n"
        "<blockquote>🩵 Tier 1\n"
        "🩷 Tier 2\n"
        "💚 Tier 3\n"
        "🧡 Tier 4\n"
        "❤️ Tier 5\n"
        "🟪 SS+ · tier especial e extremamente raro</blockquote>\n\n"
        "Um mesmo artista, personagem ou item pode ter cartas em mais de um tier. Cada versão é uma carta separada, com ID e cópias próprios.\n\n"
        "🎄 Cartas de evento têm identificação própria e não usam esses tiers."
    ),
    "info_vitrine_intro": (
        "🪟 <b>Vitrine</b>\n"
        "A cada marco alcançado pela primeira vez, ganhe mixes bônus!\n"
        "Confira seu progresso em /vitrine."
    ),
    "info_vitrine": (
        "Só cópias obtidas em mixes avançam os marcos, por ID e jogador. "
        "Vender, doar ou trocar preserva esse progresso. Cada prêmio é único.\n\n"
        "Trocas, doações e compras contam normalmente na coleção e no ranking, "
        "mas não avançam a Vitrine. Eventos ficam fora; unitários seguem T1.\n\n"
        "O histórico novo começa nesta atualização; bônus já resgatados permanecem registrados."
    ),
    "info_comunidade": (
        "🫧 <b>Seu perfil e a comunidade</b>\n\n"
        "No /perfil, personalize sua bio, música favorita e carta favorita. A interação nos grupos do bot também gera XP.\n\n"
        "Você pode propor casamento, trocar cartas ou doar cartas para outras pessoas. Confira as regras de cada ação nos respectivos comandos."
    ),
    "info_loja_eventos": (
        "💠 <b>Loja e eventos</b>\n\n"
        "Na /loja, venda cartas por EccoCoins. Cada mix custa 60 EC.\n\n"
        "🛍️ /semanal oferece até cinco cartas pessoais, fixas até segunda-feira à meia-noite de São Paulo. "
        "Compre uma cópia por oferta com EccoCoins ou entregando cartas do mesmo tier. "
        "Os IDs são revisados antes do pagamento. Comprada, a oferta vira OUT; eventos ficam fora.\n\n"
        "🔁 /sintoniza encontra anúncios de jogadores; /oferecer reserva suas cópias para trocas equivalentes.\n\n"
        "Use /eventos para conferir as atividades disponíveis. Presentes e recursos de evento podem ter regras próprias, mostradas no menu do evento."
    ),
    "cadastro_apelido_prompt": (
        "✨ <b>Bem-vinde ao Ecco-Mix Trick!</b>\n\n"
        "Escolha seu nome de usuário para o jogo. Ele será único e ficará fixo depois da confirmação.\n"
        "Use letras, números, ponto ou sublinhado, sem espaços e sem @. O bot não define um tamanho máximo.\n\n"
        "Envie o nome que quer usar:"
    ),
    "cadastro_apelido_confirmar": (
        "Seu nome no jogo será <b>{apelido}</b>.\n\n"
        "Depois de confirmar, ele não poderá ser alterado. Quer usar esse apelido?"
    ),
    "cadastro_apelido_concluido": (
        "✅ Cadastro concluído! Seu nome no Ecco-Mix Trick é <b>{apelido}</b> e ficará fixo.\n\n"
        "📘 Use /info para conhecer o bot ou /comandos para ver a lista completa de comandos."
    ),
    "colecao_texto": (
        "🫧 <b>{titulo}</b>\n"
        "🎼 Cartas reunidas no Ecco-Mix Trick:\n\n"
        "{itens}\n\n"
        "♻️ <b>{copias}</b> cópias · <b>{qtd_cartas}</b> nomes reunidos\n"
        "🎲 Álbum {pagina}/{paginas}"
    ),
    "vitrine_texto": (
        "🪟 <b>Vitrine de {apelido}</b> · cativeiro\n"
        "Cartas da coleção que atingiram o marco do tier. O bônus é único por carta e jogador e depende das obtenções em mixes.\n\n"
        "{itens}\n\n"
        "💠 {total} carta(s) na Vitrine · 🌿 {mixes} mixes disponíveis\n"
        "🧭 Página {pagina}/{paginas}"
    ),
    "vitrine_vazia": (
        "💧 Nenhuma carta da coleção atingiu o marco ainda.\n"
        "🩵 T1: 50 · 🩷 T2: 40 · 💚 T3: 35 · 🧡 T4: 30 · ❤️ T5: 10 · 🟪 SS+: 1.\n"
        "Trocas e compras também aparecem aqui ao atingir o marco; o bônus conta apenas obtenções em mixes."
    ),
    "vitrine_recompensa": "• #{carta_id} {carta} · {tier} · {marco} · 🌿 +{recompensa} mixes bônus",
    "carta_texto": (
        "{tier_label} · <b>{carta_id}. {nome}</b>\n"
        "💿 <b>{cat_codigo}. {local}</b>\n"
        "♻️ Você possui: <b>{quantidade}</b>{tags}"
    ),
    "menu_girar": (
        "🫧 <b>{apelido}</b> • 🍃 Mixes restantes: <b>{giros}</b>\n"
        "Escolha a categoria:"
    ),
    "giro_resultado": (
        "🌐 <b>MIX SINTONIZADO! Você desbloqueou:</b>\n\n"
        "{tier_emoji} <b>{carta_id}. {nome}.</b> <i>[{tier_curto}]</i>\n"
        "💿 <b>{cat_codigo}. {local}</b>\n\n"
        "🫧 <b>{apelido}.</b> ({qtd}x) ({tiers_obtidos}/{tiers_cadastrados})\n"
        "🌿 <i>Mixes restantes: <b>{giros_restantes}</b></i>"
    ),
    "giro_multi": (
        "🌐 <b>MIX MÚLTIPLO SINTONIZADO ({qtd_giros}x)!</b>\n"
        "🫧 <b>{apelido}</b> • 🌿 <i>Mixes restantes: <b>{giros_restantes}</b></i>"
    ),
    "giro_multi_item": "{tier_emoji} <code>#{carta_id}</code> <b>{nome}</b> <i>[{tier_curto}]</i>{vezes_txt}{tag_nova}",
    "giro_rodape": (
        "🎰 <b>Mix realizado por {apelido}!</b>\n"
        "<i>Digite /mixar para mixar novamente.</i>"
    ),
    "sem_giros": "⏳ Seus giros acabaram por hoje! Volte amanhã.",
    "troca_proposta": (
        "🔄 <b>Proposta de troca #{troca_id}</b>\n\n"
        "🫧 <b>{remetente}</b> oferece <b>{oferecida}</b> (Tier {tier_oferecida})\n"
        "em troca de <b>{pedida}</b> (Tier {tier_pedida})."
    ),
    "troca_enviada": "✅ Proposta enviada para <b>{destinatario}</b>.",
    "troca_aceita": "✅ <b>Troca #{troca_id} concluída!</b>",
    "troca_recusada": "❌ Troca #{troca_id} recusada.",
    "troca_status_privado": "🔔 Atualização da troca #{troca_id}: {status}.",
    "troca_status_grupo": "🔔 {remetente} e {destinatario}: troca #{troca_id} {status}.",
    "doacao_prompt": "Escolha a carta que deseja doar para <b>{destinatario}</b>:",
    "doacao_quantidade": "Quantas cópias de <b>{carta}</b> deseja doar? Você tem {quantidade}.",
    "doacao_recebida": "🎁 Você recebeu {quantidade}x <b>{carta}</b> de <b>{remetente}</b>!",
    "doacao_enviada": "✅ Você doou {quantidade}x <b>{carta}</b> para <b>{destinatario}</b>.",
    "doacao_privado_enviada": "🎁 Você doou {quantidade}x <b>{carta}</b> para <b>{destinatario}</b>.",
    "doacao_grupo": "🎁 {remetente} doou {quantidade}x <b>{carta}</b> para {destinatario}!",
    "wishlist_titulo": "💧 <b>Wishlist de {jogador}</b>",
    "wishlist_vazia": "<i>A wishlist está vazia.</i>",
    "wishlist_adicionar": "Escolha uma carta para adicionar à wishlist:",
    "wishlist_remover": "Escolha uma carta para remover da wishlist:",
    "wishlist_busca": "Digite o nome de uma carta ou artista para buscar na wishlist:",
    "wishlist_sem_resultados": "Não encontrei cartas com <b>{busca}</b>.",
    "wishlist_resultados": "🔍 Resultados para <b>{busca}</b>:",
    "perfil_texto": (
        "⠀⢏⢢⣀⡔⡹  ⊹   <b>{display}</b>\n"
        "💧 : {bio}\n♻️ : {cartas} cartas no inventário\n"
        "🖥 : Nível {nivel} · {xp} XP ({progresso}/100 para o próximo nível)\n"
        "🌱 : {musica}\n🖱 : {carta}{tags}\n{parceiro}"
    ),
    "casamento_proposta": "💌 <b>Proposta de casamento</b>\n{remetente} quer se casar com você.",
    "casamento_enviada": "💌 Proposta enviada no privado. A pessoa pode aceitar ou recusar por lá.",
    "casamento_fallback": "💌 Não consegui enviar no privado; deixei a proposta aqui no chat.",
    "casamento_uso": "Use <code>/casar @pessoa</code> ou responda à mensagem dela com <code>/casar</code>.",
    "casamento_nao_encontrada": "Não encontrei essa pessoa. Ela precisa iniciar o bot com /start.",
    "casamento_inativo": "Essa pessoa precisa iniciar o bot antes de receber propostas.",
    "casamento_auto": "Você não pode propor casamento a si mesmo.",
    "casamento_indisponivel": "Uma das pessoas já está em um casamento. Para encerrar, use /divorciar.",
    "casamento_pendente": "Você já enviou uma proposta que ainda está aguardando resposta.",
    "casamento_recusado": "🙅 A proposta de casamento foi recusada.",
    "casamento_aceito": "💍 <b>Casamento confirmado!</b> Parabéns ao novo casal!",
    "casamento_cancelado": "Essa proposta foi cancelada porque uma das pessoas já está casada.",
    "casamento_divorciado": "💔 O casamento foi encerrado.",
    "casamento_sem_ativo": "Seu perfil não mostra um casamento ativo.",
    "casamento_botao_aceitar": "💍 Aceitar",
    "casamento_botao_recusar": "🙅 Recusar",
    "casamento_alert_inexistente": "Proposta não encontrada.",
    "casamento_alert_nao_destinatario": "Só o destinatário pode responder a esta proposta.",
    "casamento_alert_respondida": "Essa proposta já foi respondida.",
    "casamento_alert_recusada": "Proposta recusada.",
    "casamento_alert_conflito": "Uma das pessoas já se casou; proposta cancelada.",
    "casamento_alert_aceito": "Vocês agora estão casados! 💍",
    "studio_inicio_admin": "🎛️ <b>Ecco-Mix Studio</b>\n\n🎲 10 mixes diários; reposição à meia-noite de São Paulo; mixes acumulam.\n\nEscolha uma seção:",
    "studio_inicio_editor": "📝 <b>Editor do Studio</b>\n\nEdite os textos públicos e gerencie tags de artistas/personagens em lote.",
    "studio_pagina": "🎛️ <b>Ecco-Mix Studio · Página {pagina}/3</b>\n\n🎲 10 mixes diários; reposição à meia-noite de São Paulo; mixes acumulam.",
}

TEXTOS_PADRAO.update(SHOP_TEXTS)

TEXTOS_META = {
    "musica_menu": {"titulo": "🎧 /musica · Conexões e comandos musicais", "vars": "(sem variáveis obrigatórias)"},
    "info_musica": {"titulo": "🎧 /info · Cápsulas musicais", "vars": "(sem variáveis obrigatórias)"},
    "start_texto": {
        "titulo": "🚀 Texto do /start",
        "vars": "{apelido}, {giros}, {dica_apelido}",
    },
    "canal_obrigatorio_prompt": {"titulo": "📣 Entrada obrigatória no canal", "vars": "(sem variáveis obrigatórias)"},
    "comandos_texto": {
        "titulo": "📜 Texto do /comandos",
        "vars": "(sem variáveis obrigatórias)",
    },
    "info_inicio": {"titulo": "📘 /info · Boas-vindas", "vars": "(sem variáveis obrigatórias)"},
    "info_giros": {"titulo": "🎲 /info · Mixes", "vars": "(sem variáveis obrigatórias)"},
    "info_cartas": {"titulo": "🎴 /info · Cartas", "vars": "(sem variáveis obrigatórias)"},
    "info_tiers": {"titulo": "🎴 /info · Tiers e raridade", "vars": "(sem variáveis obrigatórias)"},
    "info_vitrine_intro": {"titulo": "🪟 /info · Vitrine · Introdução", "vars": "(sem variáveis obrigatórias)"},
    "info_vitrine": {"titulo": "🪟 /info · Vitrine · Exemplo e regras", "vars": "(sem variáveis obrigatórias)"},
    "info_comunidade": {"titulo": "🫧 /info · Comunidade", "vars": "(sem variáveis obrigatórias)"},
    "info_loja_eventos": {"titulo": "💠 /info · Loja e eventos", "vars": "(sem variáveis obrigatórias)"},
    "cadastro_apelido_prompt": {"titulo": "✨ Cadastro de apelido · Instrução", "vars": "(sem variáveis obrigatórias)"},
    "cadastro_apelido_confirmar": {"titulo": "🫧 Cadastro de apelido · Confirmação", "vars": "{apelido}"},
    "cadastro_apelido_concluido": {"titulo": "✅ Cadastro de apelido · Conclusão", "vars": "{apelido}"},
    "colecao_texto": {
        "titulo": "📚 Texto do /colecao e álbum de tag",
        "vars": "{titulo}, {itens}, {copias}, {qtd_cartas}, {pagina}, {paginas}",
        "media": True,
    },
    "vitrine_texto": {
        "titulo": "🪟 Texto do /vitrine · cativeiro",
        "vars": "{apelido}, {itens}, {total}, {pagina}, {paginas}, {mixes}, {saldo}",
    },
    "vitrine_vazia": {"titulo": "💧 /vitrine · Nenhuma carta atingiu o corte", "vars": "(sem variáveis)"},
    "vitrine_recompensa": {
        "titulo": "🫧 /vitrine · Recompensa conquistada",
        "vars": "{carta_id}, {carta}, {tier}, {marco}, {corte}, {recompensa}",
    },
    "carta_texto": {
        "titulo": "🎴 Detalhes da carta · /carta e catálogo",
        "vars": "{tier_label}, {carta_id}, {nome}, {cat_codigo}, {local}, {quantidade}, {tags}",
    },
    "menu_girar": {
        "titulo": "🎰 Cabeçalho do /mixar",
        "vars": "{apelido}, {giros}",
    },
    "giro_resultado": {
        "titulo": "🌐 Resultado do Mix (1x)",
        "vars": "{apelido}, {carta_id}, {nome}, {tier_emoji}, {tier_curto}, {tier_nome}, {cat_codigo}, {local}, {qtd}, {tiers_obtidos}, {tiers_cadastrados}, {giros_restantes}",
    },
    "giro_multi": {
        "titulo": "🔥 Cabeçalho Multi-Mix",
        "vars": "{apelido}, {qtd_giros}, {giros_restantes}",
    },
    "giro_multi_item": {"titulo": "🔥 Linha de resultado Multi-Mix", "vars": "{tier_emoji}, {carta_id}, {nome}, {tier_curto}, {vezes_txt}, {tag_nova}"},
    "giro_rodape": {
        "titulo": "⬇️ Texto abaixo do Mix",
        "vars": "{apelido}, {qtd_giros}, {giros_restantes}",
    },
    "sem_giros": {
        "titulo": "⏳ Msg Sem Giros",
        "vars": "{apelido}",
    },
    "troca_proposta": {"titulo": "🔄 Proposta de Troca", "vars": "{troca_id}, {remetente}, {oferecida}, {tier_oferecida}, {pedida}, {tier_pedida}"},
    "troca_enviada": {"titulo": "✅ Troca enviada", "vars": "{destinatario}"},
    "troca_aceita": {"titulo": "✅ Troca aceita", "vars": "{troca_id}"},
    "troca_recusada": {"titulo": "❌ Troca recusada", "vars": "{troca_id}"},
    "troca_status_privado": {"titulo": "🔔 Atualização privada da troca", "vars": "{troca_id}, {status}"},
    "troca_status_grupo": {"titulo": "🔔 Aviso de troca no grupo", "vars": "{remetente}, {destinatario}, {troca_id}, {status}"},
    "doacao_prompt": {"titulo": "🎁 Menu de doação", "vars": "{destinatario}"},
    "doacao_quantidade": {"titulo": "🎁 Quantidade da doação", "vars": "{carta}, {quantidade}"},
    "doacao_recebida": {"titulo": "🎁 Carta recebida", "vars": "{quantidade}, {carta}, {remetente}"},
    "doacao_enviada": {"titulo": "🎁 Doação concluída", "vars": "{quantidade}, {carta}, {destinatario}"},
    "doacao_privado_enviada": {"titulo": "🎁 Confirmação privada de doação", "vars": "{quantidade}, {carta}, {destinatario}"},
    "doacao_grupo": {"titulo": "🎁 Aviso de doação no grupo", "vars": "{remetente}, {destinatario}, {quantidade}, {carta}"},
    "loja_menu": {"titulo": "🫧 Menu da loja", "vars": "{saldo}, {giros}"},
    "loja_venda_prompt": {"titulo": "💿 Escolher carta para vender", "vars": "(sem variáveis)"},
    "loja_venda_quantidade": {"titulo": "💿 Quantidade para vender", "vars": "{quantidade}, {carta}"},
    "loja_busca_prompt": {"titulo": "🔍 Buscar carta para vender", "vars": "(sem variáveis)"},
    "loja_busca_vazia": {"titulo": "🔍 Venda sem resultados", "vars": "{busca}"},
    "loja_custom_prompt": {"titulo": "✏️ Digitar quantidade da venda", "vars": "(sem variáveis)"},
    "loja_vendido": {"titulo": "💠 Venda concluída", "vars": "{quantidade}, {carta}, {saldo}"},
    "loja_compra_prompt": {"titulo": "🎲 Comprar mixes", "vars": "{max_giros}"},
    "loja_comprado": {"titulo": "🎲 Mixes comprados", "vars": "{quantidade}, {preco}, {saldo}, {giros}"},
    "wishlist_titulo": {"titulo": "💧 Título da Wishlist", "vars": "{jogador}"},
    "wishlist_vazia": {"titulo": "💧 Wishlist vazia", "vars": "(sem variáveis)"},
    "wishlist_adicionar": {"titulo": "💧 Adicionar à Wishlist", "vars": "(sem variáveis)"},
    "wishlist_remover": {"titulo": "💧 Remover da Wishlist", "vars": "(sem variáveis)"},
    "wishlist_busca": {"titulo": "🔍 Buscar cartas na Wishlist", "vars": "(sem variáveis)"},
    "wishlist_sem_resultados": {"titulo": "🔍 Busca sem resultados", "vars": "{busca}"},
    "wishlist_resultados": {"titulo": "🔍 Resultados da Wishlist", "vars": "{busca}"},
    "perfil_texto": {"titulo": "👤 Mensagem do /perfil", "vars": "{display}, {bio}, {cartas}, {nivel}, {xp}, {progresso}, {musica}, {parceiro}, {carta}, {tags}"},
    "casamento_proposta": {"titulo": "💌 /casar · Proposta enviada ao destinatário", "vars": "{remetente}", "media": True},
    "casamento_enviada": {"titulo": "💌 /casar · Confirmação ao remetente", "vars": "(sem variáveis)"},
    "casamento_fallback": {"titulo": "💌 /casar · Aviso de envio no chat", "vars": "(sem variáveis)"},
    "casamento_uso": {"titulo": "💌 /casar · Instrução de uso", "vars": "(sem variáveis)"},
    "casamento_nao_encontrada": {"titulo": "💌 /casar · Pessoa não encontrada", "vars": "(sem variáveis)"},
    "casamento_inativo": {"titulo": "💌 /casar · Pessoa precisa iniciar o bot", "vars": "(sem variáveis)"},
    "casamento_auto": {"titulo": "💌 /casar · Não permitir proposta para si", "vars": "(sem variáveis)"},
    "casamento_indisponivel": {"titulo": "💌 /casar · Uma pessoa já está casada", "vars": "(sem variáveis)"},
    "casamento_pendente": {"titulo": "💌 /casar · Proposta já pendente", "vars": "(sem variáveis)"},
    "casamento_recusado": {"titulo": "💔 /casar · Proposta recusada", "vars": "(sem variáveis)", "media": True},
    "casamento_aceito": {"titulo": "💍 /casar · Casamento confirmado", "vars": "(sem variáveis)", "media": True},
    "casamento_cancelado": {"titulo": "💍 /casar · Proposta cancelada", "vars": "(sem variáveis)"},
    "casamento_divorciado": {"titulo": "💔 /divorciar · Casamento encerrado", "vars": "(sem variáveis)", "media": True},
    "casamento_sem_ativo": {"titulo": "💔 /divorciar · Sem casamento ativo", "vars": "(sem variáveis)"},
    "casamento_botao_aceitar": {"titulo": "💌 /casar · Botão de aceitar", "vars": "(sem variáveis)"},
    "casamento_botao_recusar": {"titulo": "💌 /casar · Botão de recusar", "vars": "(sem variáveis)"},
    "casamento_alert_inexistente": {"titulo": "💌 /casar · Alerta de proposta não encontrada", "vars": "(sem variáveis)"},
    "casamento_alert_nao_destinatario": {"titulo": "💌 /casar · Alerta para outra pessoa", "vars": "(sem variáveis)"},
    "casamento_alert_respondida": {"titulo": "💌 /casar · Alerta de resposta duplicada", "vars": "(sem variáveis)"},
    "casamento_alert_recusada": {"titulo": "💌 /casar · Aviso de recusa", "vars": "(sem variáveis)"},
    "casamento_alert_conflito": {"titulo": "💌 /casar · Aviso de conflito", "vars": "(sem variáveis)"},
    "casamento_alert_aceito": {"titulo": "💌 /casar · Aviso de aceitação", "vars": "(sem variáveis)"},
    "studio_inicio_admin": {"titulo": "🎛️ Studio · Mensagem inicial do admin", "vars": "(sem variáveis)"},
    "studio_inicio_editor": {"titulo": "📝 Studio · Mensagem inicial do editor", "vars": "(sem variáveis)"},
    "studio_pagina": {"titulo": "🎛️ Studio · Cabeçalho e regras das páginas", "vars": "{pagina}"},
}

for _shop_key,_shop_vars in SHOP_VARS.items():
    TEXTOS_META.setdefault(_shop_key,{'titulo':'🛍️ /loja · '+_shop_key.removeprefix('loja_').replace('_',' '),'vars':_shop_vars})
    TEXTOS_META[_shop_key]['vars']=_shop_vars
del _shop_key,_shop_vars


CATALOGO_INICIAL = {
    "Animes": [],
    "Séries": [],
    "Filmes": [],
    "Música": [
        "Alt Bands",
        "Emo Bands",
        "Underground Rap",
        "Brazilian Underground",
        "Alt / Underground",
        "Hyperpop",
        "EDM",
        "K-pop",
    ],
    "Brainrots": [],
}

# Estados do assistente /addcarta
(
    ST_CAT,
    ST_NEW_CAT,
    ST_ASK_SUB_CHOICE,
    ST_SUB,
    ST_NEW_SUB,
    ST_ASK_SUBSUB_CHOICE,
    ST_SUBSUB,
    ST_NEW_SUBSUB,
    ST_NOME,
    ST_NEW_NOME,
    ST_MIDIA,
    ST_TIER,
    ST_TIER_MODE,
) = range(13)

# Estados do assistente /editcarta
(
    ED_MENU,
    ED_NOME,
    ED_CAT,
    ED_NEW_CAT,
    ED_ASK_SUB,
    ED_SUB,
    ED_NEW_SUB,
    ED_ASK_SUBSUB,
    ED_SUBSUB,
    ED_NEW_SUBSUB,
    ED_MIDIA,
    ED_TIER,
) = range(12, 24)

# Estados do gerenciador /categorias
(
    CM_HOME,
    CM_CAT_VIEW,
    CM_NEW_CAT,
    CM_REN_CAT,
    CM_SUB_VIEW,
    CM_NEW_SUB,
    CM_REN_SUB,
    CM_SUBSUB_VIEW,
    CM_NEW_SUBSUB,
    CM_REN_SUBSUB,
) = range(24, 34)

# Estados do gerenciador de textos públicos /textos
(
    TX_HOME,
    TX_VIEW,
    TX_EDIT_VAL,
    TX_START_MEDIA,
    TX_TIERS_MENU,
    TX_TIER_EDIT,
) = range(34, 40)

MV_ARTIST_NAME = 40

def esc(texto: str) -> str:
    return html.escape(str(texto), quote=False)

def _tags_por_carta(carta_ids: list[int]) -> dict[int, list[str]]:
    ids=list({int(cid) for cid in carta_ids if cid is not None})
    if not ids: return {}
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT ct.carta_id,ARRAY_AGG(t.nome ORDER BY LOWER(t.nome)) FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id WHERE ct.carta_id=ANY(%s) GROUP BY ct.carta_id",(ids,))
    result={cid:names for cid,names in cur.fetchall()}; cur.close(); conn.close()
    return result

def _texto_tags(carta_ids: list[int], tags_map: dict[int,list[str]] | None = None) -> str:
    tags_map=tags_map if tags_map is not None else _tags_por_carta(carta_ids)
    names=sorted({tag for cid in carta_ids for tag in tags_map.get(int(cid),[])},key=str.lower)
    return obter_emoji_padrao("tags")+" <b>Tags:</b> " + ", ".join(f"#{esc(name)}" for name in names) if names else ""

def texto_limpo_botao(html_str: str) -> str:
    """Remove tags HTML (como <tg-emoji>) para exibir em botões inline."""
    return re.sub(r"<[^>]+>", "", str(html_str))

def renderizar_template(template: str, **kwargs) -> str:
    resultado = template
    for k, v in kwargs.items():
        resultado = resultado.replace("{" + k + "}", str(v))
    return resultado

def formatar_local_carta(
    cid_cat: int,
    nome_cat: str,
    cid_sub: int | None,
    nome_sub: str | None,
    cid_subsub: int | None = None,
    nome_subsub: str | None = None,
) -> tuple[int, str]:
    """Retorna (codigo_exibicao, caminho_formatado) suportando até 3 níveis."""
    cat_codigo = cid_subsub if cid_subsub else (cid_sub if cid_sub else cid_cat)
    partes = [esc(nome_cat)]
    if nome_sub:
        partes.append(esc(nome_sub))
    if nome_subsub:
        partes.append(esc(nome_subsub))
    return cat_codigo, " • ".join(partes)

def extrair_html_com_custom_emojis(message) -> str:
    """Converte entidades de formatação do Telegram em HTML aceito pelo Bot API."""
    texto = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []
    if not texto:
        return ""
    if not entities:
        return texto

    utf16_bytes = texto.encode("utf-16-le")
    total_bytes = len(utf16_bytes)
    eventos = {}

    for ordem, ent in enumerate(entities):
        inicio = max(0, min(total_bytes, ent.offset * 2))
        fim = max(inicio, min(total_bytes, (ent.offset + ent.length) * 2))
        tipo = ent.type
        abre = fecha = None
        if tipo == "bold":
            abre, fecha = "<b>", "</b>"
        elif tipo == "italic":
            abre, fecha = "<i>", "</i>"
        elif tipo == "underline":
            abre, fecha = "<u>", "</u>"
        elif tipo == "strikethrough":
            abre, fecha = "<s>", "</s>"
        elif tipo == "spoiler":
            abre, fecha = "<tg-spoiler>", "</tg-spoiler>"
        elif tipo == "blockquote":
            abre, fecha = "<blockquote>", "</blockquote>"
        elif tipo == "expandable_blockquote":
            abre, fecha = "<blockquote expandable>", "</blockquote>"
        elif tipo == "code":
            abre, fecha = "<code>", "</code>"
        elif tipo == "pre":
            language = getattr(ent, "language", "") or ""
            if language:
                abre = f'<pre><code class="language-{html.escape(language, quote=True)}">'
                fecha = "</code></pre>"
            else:
                abre, fecha = "<pre>", "</pre>"
        elif tipo == "text_link" and getattr(ent, "url", None):
            abre = f'<a href="{html.escape(ent.url, quote=True)}">'
            fecha = "</a>"
        elif tipo == "text_mention" and getattr(ent, "user", None):
            abre = f'<a href="tg://user?id={int(ent.user.id)}">'
            fecha = "</a>"
        elif tipo in ("url", "email"):
            valor = utf16_bytes[inicio:fim].decode("utf-16-le", errors="replace")
            href = f"mailto:{valor}" if tipo == "email" else valor
            abre = f'<a href="{html.escape(href, quote=True)}">'
            fecha = "</a>"
        elif tipo == "custom_emoji" and getattr(ent, "custom_emoji_id", None):
            abre = f'<tg-emoji emoji-id="{html.escape(str(ent.custom_emoji_id), quote=True)}">'
            fecha = "</tg-emoji>"

        if abre is not None:
            tamanho = fim - inicio
            eventos.setdefault(inicio, {"fecha": [], "abre": []})["abre"].append((tamanho, ordem, abre))
            eventos.setdefault(fim, {"fecha": [], "abre": []})["fecha"].append((tamanho, ordem, fecha))

    partes = []
    cursor = 0
    for pos in sorted(eventos):
        if pos > cursor:
            partes.append(html.escape(utf16_bytes[cursor:pos].decode("utf-16-le", errors="replace"), quote=False))
        evento = eventos[pos]
        # Para intervalos empatados, feche em ordem inversa à abertura.
        partes.extend(tag for _, _, tag in sorted(evento["fecha"], key=lambda item: (item[0], -item[1])))
        partes.extend(tag for _, _, tag in sorted(evento["abre"], key=lambda item: (-item[0], item[1])))
        cursor = pos
    if cursor < total_bytes:
        partes.append(html.escape(utf16_bytes[cursor:].decode("utf-16-le", errors="replace"), quote=False))
    return "".join(partes)

# ==========================================
# POOL DE CONEXÕES & BANCO DE DADOS
# ==========================================
class _PooledConn:
    """Wrapper transparente que devolve a conexão ao pool ao chamar .close()."""
    def __init__(self, pool: ThreadedConnectionPool | None, conn, pooled: bool = True):
        self._pool = pool
        self._conn = conn
        self._pooled = pooled
        self._returned = False

    def cursor(self, *args, **kwargs):
        return self._conn.cursor(*args, **kwargs)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        if self._returned:
            return
        self._returned = True
        if not self._pooled or self._pool is None:
            try:
                self._conn.close()
            except Exception:
                pass
            return
        try:
            if self._conn.closed != 0:
                self._pool.putconn(self._conn, close=True)
            else:
                self._conn.rollback()
                self._pool.putconn(self._conn)
        except Exception:
            try:
                self._pool.putconn(self._conn, close=True)
            except Exception:
                pass

def init_pool():
    global DB_POOL
    if DB_POOL is None:
        DB_POOL = ThreadedConnectionPool(
            minconn=1,
            maxconn=12,
            dsn=DATABASE_URL,
            connect_timeout=10,
            keepalives=1,
            keepalives_idle=30,
            keepalives_interval=10,
            keepalives_count=5,
        )

def get_db():
    init_pool()
    for _ in range(3):
        try:
            conn = DB_POOL.getconn()
        except PoolError:
            time.sleep(0.15)
            continue

        try:
            if conn.closed != 0:
                DB_POOL.putconn(conn, close=True)
                continue
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            conn.rollback()
            return _PooledConn(DB_POOL, conn, pooled=True)
        except Exception:
            try:
                DB_POOL.putconn(conn, close=True)
            except Exception:
                pass

    raw = psycopg2.connect(
        DATABASE_URL,
        connect_timeout=10,
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=5,
    )
    return _PooledConn(None, raw, pooled=False)

def carregar_cache_config():
    global _CONFIG_LOADED
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT chave, valor FROM config_textos")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    _CONFIG_CACHE.clear()
    for k, v in rows:
        _CONFIG_CACHE[k] = v
    _CONFIG_LOADED = True

def iniciar_banco():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS admins (
            user_id BIGINT PRIMARY KEY,
            funcao TEXT NOT NULL DEFAULT 'admin' CHECK (funcao IN ('admin','editor'))
        );
        CREATE TABLE IF NOT EXISTS admin_permissoes (
            user_id BIGINT NOT NULL REFERENCES admins(user_id) ON DELETE CASCADE,
            permissao TEXT NOT NULL,
            PRIMARY KEY (user_id, permissao)
        );
        CREATE TABLE IF NOT EXISTS banimentos (
            user_id BIGINT PRIMARY KEY,
            aplicado_por BIGINT NOT NULL,
            criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS categorias (
            id SERIAL PRIMARY KEY,
            nome TEXT UNIQUE NOT NULL,
            usa_tiers BOOLEAN NOT NULL DEFAULT TRUE
        );
        CREATE TABLE IF NOT EXISTS subcategorias (
            id SERIAL PRIMARY KEY,
            categoria_id INTEGER NOT NULL REFERENCES categorias(id) ON DELETE CASCADE,
            nome TEXT NOT NULL,
            UNIQUE(categoria_id, nome)
        );
        CREATE TABLE IF NOT EXISTS subsubcategorias (
            id SERIAL PRIMARY KEY,
            subcategoria_id INTEGER NOT NULL REFERENCES subcategorias(id) ON DELETE CASCADE,
            nome TEXT NOT NULL,
            UNIQUE(subcategoria_id, nome)
        );
        CREATE TABLE IF NOT EXISTS molduras (
            tier INTEGER PRIMARY KEY CHECK (tier BETWEEN 1 AND 6),
            png_bytes BYTEA NOT NULL
        );
        CREATE TABLE IF NOT EXISTS config_textos (
            chave TEXT PRIMARY KEY,
            valor TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS usuarios (
            user_id BIGINT PRIMARY KEY,
            username TEXT,
            nome TEXT,
            apelido TEXT,
            giros_restantes INTEGER DEFAULT 10,
            ultimo_reset TEXT,
            aqua_coins INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS cartas (
            id SERIAL PRIMARY KEY,
            nome TEXT NOT NULL,
            categoria_id INTEGER NOT NULL REFERENCES categorias(id),
            subcategoria_id INTEGER REFERENCES subcategorias(id),
            subsubcategoria_id INTEGER REFERENCES subsubcategorias(id),
            tier INTEGER NOT NULL CHECK (tier BETWEEN 1 AND 6),
            peso_drop INTEGER NOT NULL,
            file_id TEXT NOT NULL,
            media_type TEXT NOT NULL DEFAULT 'photo',
            original_file_id TEXT,
            event_id INTEGER
        );
        CREATE TABLE IF NOT EXISTS liberacoes_giro (
            chave TEXT PRIMARY KEY,
            categoria_id INTEGER NOT NULL REFERENCES categorias(id) ON DELETE CASCADE,
            subcategoria_id INTEGER,
            subsubcategoria_id INTEGER,
            event_id INTEGER,
            nome TEXT NOT NULL,
            liberado_por BIGINT,
            disponivel BOOLEAN NOT NULL DEFAULT TRUE,
            atualizado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS bot_migrations (
            versao TEXT PRIMARY KEY,
            aplicado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS tags (
            id SERIAL PRIMARY KEY,
            nome TEXT UNIQUE NOT NULL
        );
        CREATE TABLE IF NOT EXISTS carta_tags (
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
            PRIMARY KEY (carta_id, tag_id)
        );
        CREATE TABLE IF NOT EXISTS carta_curtidas (
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            user_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            criada_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (carta_id, user_id)
        );
        CREATE TABLE IF NOT EXISTS pedidos_casamento (
            id SERIAL PRIMARY KEY,
            proponente_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            destinatario_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            chat_id BIGINT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pendente' CHECK (status IN ('pendente','aceito','recusado','cancelado')),
            criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
        CREATE TABLE IF NOT EXISTS casamentos (
            id SERIAL PRIMARY KEY,
            usuario_a BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            usuario_b BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            chat_id BIGINT,
            ativo BOOLEAN NOT NULL DEFAULT TRUE,
            criado_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            encerrado_em TIMESTAMPTZ,
            CHECK (usuario_a < usuario_b)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_casamento_ativo_a ON casamentos(usuario_a) WHERE ativo;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_casamento_ativo_b ON casamentos(usuario_b) WHERE ativo;
        CREATE UNIQUE INDEX IF NOT EXISTS idx_pedido_casamento_pendente ON pedidos_casamento(proponente_id,destinatario_id) WHERE status='pendente';
        CREATE TABLE IF NOT EXISTS inventario (
            id SERIAL PRIMARY KEY,
            user_id BIGINT REFERENCES usuarios(user_id),
            carta_id INTEGER REFERENCES cartas(id) ON DELETE CASCADE,
            quantidade INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS trocas (
            id SERIAL PRIMARY KEY,
            remetente_id BIGINT NOT NULL,
            destinatario_id BIGINT NOT NULL,
            carta_oferecida_id INTEGER NOT NULL,
            carta_pedida_id INTEGER NOT NULL,
            status TEXT DEFAULT 'pendente'
        );
        CREATE TABLE IF NOT EXISTS wishlists (
            user_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            criada_em TIMESTAMP NOT NULL DEFAULT NOW(),
            PRIMARY KEY (user_id, carta_id)
        );
        CREATE TABLE IF NOT EXISTS curtidas_wishlist_auto (
            user_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            PRIMARY KEY (user_id, carta_id)
        );
        CREATE TABLE IF NOT EXISTS conquistas_vitrine (
            user_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            tier SMALLINT NOT NULL CHECK (tier BETWEEN 1 AND 6),
            corte INTEGER NOT NULL,
            recompensa_eccocoins INTEGER NOT NULL,
            conquistada_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (user_id, carta_id)
        );
        CREATE TABLE IF NOT EXISTS conquistas_vitrine_mixes (
            user_id BIGINT NOT NULL REFERENCES usuarios(user_id) ON DELETE CASCADE,
            carta_id INTEGER NOT NULL REFERENCES cartas(id) ON DELETE CASCADE,
            tier SMALLINT NOT NULL CHECK (tier BETWEEN 1 AND 6),
            corte INTEGER NOT NULL,
            recompensa_mixes INTEGER NOT NULL,
            conquistada_em TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            PRIMARY KEY (user_id, carta_id)
        );
    """)

    # Preserve one-time claims already recorded by the previous EccoCoin version.
    # SS+ is intentionally excluded: its new bonus is only claimable from a mix.
    cur.execute("""
        INSERT INTO conquistas_vitrine_mixes(user_id, carta_id, tier, corte, recompensa_mixes)
        SELECT user_id, carta_id, tier, corte, 0
        FROM conquistas_vitrine
        WHERE tier BETWEEN 1 AND 5
        ON CONFLICT (user_id, carta_id) DO NOTHING
    """)

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='curtidas_wishlist_sync_v1'")
    if not cur.fetchone():
        cur.execute("""
            WITH novas AS (
                INSERT INTO wishlists(user_id,carta_id)
                SELECT user_id,carta_id FROM carta_curtidas
                ON CONFLICT DO NOTHING
                RETURNING user_id,carta_id
            )
            INSERT INTO curtidas_wishlist_auto(user_id,carta_id)
            SELECT user_id,carta_id FROM novas
            ON CONFLICT DO NOTHING
        """)
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('curtidas_wishlist_sync_v1') ON CONFLICT DO NOTHING")

    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS aqua_coins INTEGER NOT NULL DEFAULT 0;")
    cur.execute("ALTER TABLE admins ADD COLUMN IF NOT EXISTS funcao TEXT NOT NULL DEFAULT 'admin';")
    cur.execute("ALTER TABLE admins DROP CONSTRAINT IF EXISTS admins_funcao_check;")
    cur.execute("ALTER TABLE admins ADD CONSTRAINT admins_funcao_check CHECK (funcao IN ('admin','editor','parcial'));")
    cur.execute("INSERT INTO admin_permissoes(user_id,permissao) SELECT user_id,'textos' FROM admins WHERE funcao='editor' ON CONFLICT DO NOTHING;")
    cur.execute("INSERT INTO admin_permissoes(user_id,permissao) SELECT user_id,'tags' FROM admins WHERE funcao='editor' ON CONFLICT DO NOTHING;")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS bio TEXT NOT NULL DEFAULT '';")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS xp BIGINT NOT NULL DEFAULT 0;")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS xp_ultimo_em TIMESTAMPTZ;")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS musica_favorita TEXT NOT NULL DEFAULT '';")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS carta_favorita_id INTEGER REFERENCES cartas(id) ON DELETE SET NULL;")
    cur.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS casado_com BIGINT REFERENCES usuarios(user_id) ON DELETE SET NULL;")
    cur.execute("ALTER TABLE trocas ADD COLUMN IF NOT EXISTS origin_chat_id BIGINT;")
    cur.execute("ALTER TABLE cartas DROP CONSTRAINT IF EXISTS cartas_tier_check;")
    cur.execute("ALTER TABLE cartas ADD CONSTRAINT cartas_tier_check CHECK (tier BETWEEN 1 AND 6);")
    cur.execute("ALTER TABLE molduras DROP CONSTRAINT IF EXISTS molduras_tier_check;")
    cur.execute("ALTER TABLE molduras ADD CONSTRAINT molduras_tier_check CHECK (tier BETWEEN 1 AND 6);")
    cur.execute("ALTER TABLE cartas ADD COLUMN IF NOT EXISTS original_file_id TEXT;")
    cur.execute("ALTER TABLE cartas ADD COLUMN IF NOT EXISTS event_id INTEGER;")
    cur.execute("UPDATE cartas SET original_file_id = file_id WHERE original_file_id IS NULL;")
    cur.execute("ALTER TABLE liberacoes_giro ADD COLUMN IF NOT EXISTS event_id INTEGER;")
    cur.execute("ALTER TABLE liberacoes_giro ADD COLUMN IF NOT EXISTS disponivel BOOLEAN NOT NULL DEFAULT TRUE;")
    cur.execute("""
        UPDATE liberacoes_giro
        SET chave = categoria_id::text || ':' || COALESCE(subcategoria_id::text, '-') || ':' ||
                    COALESCE(subsubcategoria_id::text, '-') || ':' || COALESCE(event_id::text, '-') || ':' ||
                    LOWER(TRIM(nome))
    """)

    cur.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'categorias' AND column_name = 'usa_tiers'
    """)
    if not cur.fetchone():
        cur.execute("ALTER TABLE categorias ADD COLUMN usa_tiers BOOLEAN NOT NULL DEFAULT TRUE;")
        cur.execute("""
            UPDATE categorias SET usa_tiers = FALSE
            WHERE LOWER(TRIM(nome)) IN ('animes', 'séries', 'series', 'filmes', 'variedades')
        """)

    # Migração segura: coluna apelido em usuarios
    cur.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'usuarios' AND column_name = 'apelido'
    """)
    if not cur.fetchone():
        cur.execute("ALTER TABLE usuarios ADD COLUMN apelido TEXT;")

    # Migração segura: coluna subsubcategoria_id em cartas (3º nível para grupos de K-pop, etc.)
    cur.execute("""
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'cartas' AND column_name = 'subsubcategoria_id'
    """)
    if not cur.fetchone():
        cur.execute("ALTER TABLE cartas ADD COLUMN subsubcategoria_id INTEGER REFERENCES subsubcategorias(id);")

    cur.execute("""
        SELECT 1 FROM pg_indexes
        WHERE tablename = 'usuarios' AND indexname = 'idx_usuarios_apelido_unico'
    """)
    if not cur.fetchone():
        cur.execute("""
            CREATE UNIQUE INDEX idx_usuarios_apelido_unico
                ON usuarios (LOWER(TRIM(apelido)))
                WHERE apelido IS NOT NULL AND TRIM(apelido) <> '';
        """)

    # O padrão fica independente da primeira carta; exceções sobrevivem ao restart.
    cur.execute("""
        ALTER TABLE cartas ADD COLUMN IF NOT EXISTS tags_personalizadas BOOLEAN NOT NULL DEFAULT FALSE;
        CREATE TABLE IF NOT EXISTS nome_tags_padrao (
            nome TEXT PRIMARY KEY,
            tags TEXT[] NOT NULL DEFAULT '{}'
        );
        INSERT INTO nome_tags_padrao(nome,tags)
        SELECT LOWER(TRIM(c.nome)), ARRAY(
            SELECT t.nome FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id
            WHERE ct.carta_id=c.id ORDER BY t.nome LIMIT 3
        )
        FROM cartas c
        WHERE c.id=(SELECT MIN(p.id) FROM cartas p WHERE LOWER(TRIM(p.nome))=LOWER(TRIM(c.nome)))
        ON CONFLICT DO NOTHING;
    """)

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='tags_padrao_excecoes_v1'")
    if not cur.fetchone():
        # Preserve qualquer diferença antiga como uma exceção por ID.
        cur.execute("""
            UPDATE cartas c SET tags_personalizadas=TRUE
            FROM nome_tags_padrao p
            WHERE p.nome=LOWER(TRIM(c.nome)) AND p.tags IS DISTINCT FROM ARRAY(
                SELECT t.nome FROM carta_tags ct JOIN tags t ON t.id=ct.tag_id
                WHERE ct.carta_id=c.id ORDER BY t.nome
            )
        """)
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('tags_padrao_excecoes_v1') ON CONFLICT DO NOTHING")

    # Exceções aditivas não substituem as listas personalizadas já existentes.
    cur.execute("""
        ALTER TABLE cartas ADD COLUMN IF NOT EXISTS tags_adicionais TEXT[] NOT NULL DEFAULT '{}';
        ALTER TABLE cartas ADD COLUMN IF NOT EXISTS tags_removidas TEXT[] NOT NULL DEFAULT '{}';
    """)

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='menu_publico_20261204_v1'")
    if not cur.fetchone():
        # Preserva a cópia anterior, mas aplica o redesenho solicitado a estas duas telas.
        cur.execute("""INSERT INTO config_textos(chave,valor)
            SELECT 'backup_menu_20261204_'||chave,valor FROM config_textos
            WHERE chave IN ('start_texto','comandos_texto') ON CONFLICT DO NOTHING""")
        cur.execute("DELETE FROM config_textos WHERE chave IN ('start_texto','comandos_texto','texto_emojis_livres_start_texto','texto_emojis_livres_comandos_texto')")
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('menu_publico_20261204_v1')")

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='loja_precos_60_v1'")
    if not cur.fetchone():
        keys=list(SHOP_TEXTS)
        cur.execute("""INSERT INTO config_textos(chave,valor)
            SELECT 'backup_loja_20261204_'||chave,valor FROM config_textos WHERE chave=ANY(%s)
            ON CONFLICT DO NOTHING""",(keys,))
        cur.execute('DELETE FROM config_textos WHERE chave=ANY(%s)',(keys,))
        cur.execute('DELETE FROM config_textos WHERE chave=ANY(%s)',(['texto_emojis_livres_'+key for key in keys],))
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('loja_precos_60_v1')")

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='beta_public_texts_v2'")
    if not cur.fetchone():
        keys=['info_vitrine','info_vitrine_intro','info_loja_eventos','vitrine_texto','vitrine_vazia','comandos_texto']
        cur.execute("INSERT INTO config_textos(chave,valor) SELECT 'backup_beta_v2_'||chave,valor FROM config_textos WHERE chave=ANY(%s) ON CONFLICT DO NOTHING",(keys,))
        cur.execute('DELETE FROM config_textos WHERE chave=ANY(%s)',(keys,))
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('beta_public_texts_v2')")

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao='vitrine_display_stock_v3'")
    if not cur.fetchone():
        keys=['vitrine_texto','vitrine_vazia']
        cur.execute("INSERT INTO config_textos(chave,valor) SELECT 'backup_vitrine_v3_'||chave,valor FROM config_textos WHERE chave=ANY(%s) ON CONFLICT DO NOTHING",(keys,))
        cur.execute('DELETE FROM config_textos WHERE chave=ANY(%s)',(keys,))
        cur.execute("INSERT INTO bot_migrations(versao) VALUES('vitrine_display_stock_v3')")

    from handlers.tier_rules import create_schema
    create_schema(cur)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_inventario_user_carta ON inventario (user_id, carta_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_cartas_cat_sub_subsub ON cartas (categoria_id, subcategoria_id, subsubcategoria_id);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_cartas_lower_nome ON cartas (LOWER(nome));")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_liberacoes_giro_local_nome ON liberacoes_giro (categoria_id, subcategoria_id, subsubcategoria_id, event_id, LOWER(TRIM(nome)));")

    cur.execute("SELECT 1 FROM bot_migrations WHERE versao = 'giros_visibilidade_v2'")
    if not cur.fetchone():
        # Os conjuntos já cadastrados continuam disponíveis, mesmo que incompletos.
        cur.execute("""
            INSERT INTO liberacoes_giro
                (chave, categoria_id, subcategoria_id, subsubcategoria_id, event_id, nome, disponivel)
            SELECT c.categoria_id::text || ':' || COALESCE(c.subcategoria_id::text, '-') || ':' ||
                   COALESCE(c.subsubcategoria_id::text, '-') || ':' || COALESCE(c.event_id::text, '-') || ':' ||
                   LOWER(TRIM(c.nome)),
                   c.categoria_id, c.subcategoria_id, c.subsubcategoria_id, c.event_id,
                   MIN(TRIM(c.nome)), TRUE
            FROM cartas c
            GROUP BY c.categoria_id, c.subcategoria_id, c.subsubcategoria_id, c.event_id, LOWER(TRIM(c.nome))
            ON CONFLICT (chave) DO UPDATE SET disponivel = TRUE, atualizado_em = NOW()
        """)
        cur.execute("INSERT INTO bot_migrations (versao) VALUES ('giros_visibilidade_v2') ON CONFLICT DO NOTHING")

    cur.execute("SELECT COUNT(*) FROM categorias")
    if cur.fetchone()[0] == 0:
        for cat_nome, subs in CATALOGO_INICIAL.items():
            nomes_sem_tiers = {"animes", "séries", "series", "filmes", "variedades"}
            usa_tiers = cat_nome.strip().lower() not in nomes_sem_tiers
            cur.execute("INSERT INTO categorias (nome, usa_tiers) VALUES (%s, %s) RETURNING id", (cat_nome, usa_tiers))
            cat_id = cur.fetchone()[0]
            for sub_nome in subs:
                cur.execute(
                    "INSERT INTO subcategorias (categoria_id, nome) VALUES (%s, %s)",
                    (cat_id, sub_nome)
                )
    else:
        # Garante que a subcategoria K-pop exista dentro de Música mesmo em bancos já iniciados
        cur.execute("SELECT id FROM categorias WHERE LOWER(nome) IN ('música', 'musica') LIMIT 1")
        r_mus = cur.fetchone()
        if r_mus:
            mus_id = r_mus[0]
            cur.execute(
                "SELECT 1 FROM subcategorias WHERE categoria_id = %s AND LOWER(nome) IN ('k-pop', 'kpop') LIMIT 1",
                (mus_id,)
            )
            if not cur.fetchone():
                cur.execute("INSERT INTO subcategorias (categoria_id, nome) VALUES (%s, %s)", (mus_id, "K-pop"))

    from eventos import criar_schema_eventos
    criar_schema_eventos(conn)

    conn.commit()
    cur.close()
    conn.close()
    carregar_cache_config()

def obter_config_valor(chave: str, padrao: str = "") -> str:
    if not _CONFIG_LOADED:
        carregar_cache_config()
    return _CONFIG_CACHE.get(chave, padrao)

def salvar_config_valor(chave: str, valor: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO config_textos (chave, valor) VALUES (%s, %s)
        ON CONFLICT (chave) DO UPDATE SET valor = EXCLUDED.valor
    """, (chave, valor))
    conn.commit()
    cur.close()
    conn.close()
    _CONFIG_CACHE[chave] = valor

def remover_config_valor(chave: str):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM config_textos WHERE chave = %s", (chave,))
    conn.commit()
    cur.close()
    conn.close()
    _CONFIG_CACHE.pop(chave, None)

def obter_versao_textos_publicos() -> str:
    modo = obter_config_valor("textos_publicos_modo", "premium").strip().lower()
    return "basico" if modo in ("basico", "básico", "basic") else "premium"

def converter_emojis_premium_para_basicos(texto: str) -> str:
    """Remove o entity premium mantendo o emoji Unicode de fallback do Telegram."""
    return re.sub(r"<tg-emoji\b[^>]*>(.*?)</tg-emoji>", r"\1", str(texto), flags=re.IGNORECASE | re.DOTALL)

def obter_texto_publico(chave: str, versao: str | None = None) -> str:
    texto = obter_config_valor(chave, TEXTOS_PADRAO.get(chave, ""))
    # Corrige modelos salvos antes da Vitrine passar a pagar mixes bônus.
    if chave == "vitrine_texto":
        texto = texto.replace("🫧 Saldo: {saldo} EccoCoins", "🌿 {mixes} mixes disponíveis")
    elif chave == "vitrine_recompensa":
        texto = texto.replace("{corte} cópias", "{marco}")
        texto = texto.replace("🫧 +{recompensa} EccoCoins", "🌿 +{recompensa} mixes bônus")
    elif chave == "vitrine_vazia":
        texto = texto.replace("(+5 EccoCoins)", "(+5 mixes)")
        texto = texto.replace("Tier 2: 40 (+10)", "Tier 2: 40 (+7 mixes)")
        texto = texto.replace("Tier 3: 35 (+15)", "Tier 3: 35 (+9 mixes)")
        texto = texto.replace("Tier 4: 30 (+25)", "Tier 4: 30 (+12 mixes)")
        texto = texto.replace("Tier 5: 10 (+50)", "Tier 5: 10 (+15 mixes)")
        texto = texto.replace("SS+: 1 (+100)", "SS+: primeira obtenção em mix (+50 mixes)")
    from handlers.emoji_rules import resolve_roles
    texto = resolve_roles(texto,chave,obter_config_valor,versao or obter_versao_textos_publicos(),
                          obter_config_valor('texto_emojis_livres_'+chave,'0')!='1')
    # Textos personalizados antigos continuam funcionando com a nova nomenclatura.
    texto = re.sub(r"(?<![\w{])girar(?![\w}])", "mixar", texto, flags=re.IGNORECASE)
    texto = re.sub(r"(?<![\w{])giro\(s\)(?![\w}])", "mixes", texto, flags=re.IGNORECASE)
    texto = re.sub(r"(?<![\w{])giros?(?![\w}])", lambda m: "mixes" if m.group(0).lower().endswith("s") else "mix", texto, flags=re.IGNORECASE)
    texto = re.sub(r"/mixar\s+tudo\b", "/mixar multiplo", texto, flags=re.IGNORECASE)
    if (versao or obter_versao_textos_publicos()) == "basico":
        texto = converter_emojis_premium_para_basicos(texto)
    return texto

def obter_emoji_padrao(role: str) -> str:
    from handlers.emoji_rules import role_emoji
    return role_emoji(role,obter_config_valor,obter_versao_textos_publicos())


def obter_emoji_tier(tier: int, versao: str | None = None) -> str:
    from handlers.emoji_rules import BASIC_TIERS
    if (versao or obter_versao_textos_publicos()) == 'basico':
        return BASIC_TIERS[tier]
    return obter_config_valor(f'tier_emoji_{tier}',BASIC_TIERS[tier])


def categoria_usa_tiers(cat_id: int, sub_id=None, subsub_id=None, nome='', event_id=None) -> bool:
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT ecco_usa_tiers(%s,%s,%s,%s,%s)", (cat_id, sub_id, subsub_id, nome, event_id))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return bool(row[0]) if row else True

def eh_admin(user_id: int) -> bool:
    if user_id in SUPER_ADMINS:
        return True
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM admins WHERE user_id = %s AND funcao = 'admin'", (user_id,))
    achou = cur.fetchone() is not None
    cur.close()
    conn.close()
    return achou

PERMISSOES_EQUIPE = {
    "cartas": "Cadastrar e editar cartas",
    "categorias": "Gerenciar categorias e subcategorias",
    "catalogo": "Acessar o catálogo administrativo",
    "mover": "Mover artistas/personagens",
    "textos": "Editar textos públicos",
    "tags": "Gerenciar tags",
    "molduras_eventos": "Gerenciar molduras e eventos",
    "banimentos": "Banir e desbanir usuários",
    "giros": "Adicionar mixes aos usuários",
}

def tem_permissao(user_id: int, permissao: str) -> bool:
    if user_id in SUPER_ADMINS or eh_admin(user_id):
        return True
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT 1 FROM admin_permissoes WHERE user_id=%s AND permissao=%s",(user_id,permissao))
    allowed=cur.fetchone() is not None
    cur.close(); conn.close()
    return allowed

def permissoes_usuario(user_id: int) -> set[str]:
    if user_id in SUPER_ADMINS or eh_admin(user_id):
        return set(PERMISSOES_EQUIPE)
    conn=get_db(); cur=conn.cursor()
    cur.execute("SELECT permissao FROM admin_permissoes WHERE user_id=%s",(user_id,))
    result={r[0] for r in cur.fetchall()}
    cur.close(); conn.close()
    return result

def eh_editor(user_id: int) -> bool:
    if user_id in SUPER_ADMINS:
        return True
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT funcao FROM admins WHERE user_id=%s", (user_id,))
    row = cur.fetchone(); cur.close(); conn.close()
    return bool(row and row[0] in ("admin", "editor", "parcial"))

def _hoje_sao_paulo() -> date:
    return datetime.now(FUSO_GIROS).date()

def _dias_desde_reposicao(ultimo_reset, hoje: date) -> int:
    try:
        ultima_data = date.fromisoformat(str(ultimo_reset))
    except (TypeError, ValueError):
        return 1
    return max(0, (hoje - ultima_data).days)

def repor_giros_diarios():
    """Adds one daily allotment at São Paulo midnight, catching up missed dates."""
    hoje = _hoje_sao_paulo()
    hoje_txt = hoje.isoformat()
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        "SELECT user_id, ultimo_reset FROM usuarios WHERE ultimo_reset IS DISTINCT FROM %s FOR UPDATE",
        (hoje_txt,),
    )
    from handlers.beta_store import event
    for user_id, ultimo_reset in cur.fetchall():
        dias = _dias_desde_reposicao(ultimo_reset, hoje)
        if dias:
            cur.execute(
                "UPDATE usuarios SET giros_restantes = COALESCE(giros_restantes, 0) + %s, ultimo_reset = %s WHERE user_id = %s",
                (dias * GIROS_DIARIOS, hoje_txt, user_id),
            )
            event(cur,user_id,"daily_mixes",quantity=dias*GIROS_DIARIOS)
    conn.commit()
    cur.close()
    conn.close()

async def loop_reposicao_diaria():
    while True:
        agora = datetime.now(FUSO_GIROS)
        amanha = agora.date() + timedelta(days=1)
        meia_noite = datetime.combine(amanha, datetime_time.min, tzinfo=FUSO_GIROS)
        await asyncio.sleep(max(1, (meia_noite - agora).total_seconds()))
        try:
            await asyncio.to_thread(repor_giros_diarios)
        except Exception as e:
            print(f"⚠️ Falha ao repor giros diários: {e}", flush=True)

def verificar_usuario(user_id: int, username: str = "") -> int:
    conn = get_db()
    cur = conn.cursor()
    hoje_data = _hoje_sao_paulo()
    hoje = hoje_data.isoformat()
    username_limpo = (username or "").lstrip("@").lower()

    cur.execute(
        "INSERT INTO usuarios (user_id, username, giros_restantes, ultimo_reset) VALUES (%s, %s, %s, %s) ON CONFLICT (user_id) DO NOTHING",
        (user_id, username_limpo, GIROS_DIARIOS, hoje),
    )
    if cur.rowcount:
        from handlers.beta_store import event
        event(cur,user_id,'initial_mixes',quantity=GIROS_DIARIOS)
    cur.execute("SELECT giros_restantes, ultimo_reset, username FROM usuarios WHERE user_id = %s FOR UPDATE", (user_id,))
    row = cur.fetchone()
    giros, ultimo_reset, uname_atual = row
    if username_limpo and username_limpo != (uname_atual or ""):
        cur.execute("UPDATE usuarios SET username = %s WHERE user_id = %s", (username_limpo, user_id))
    dias = _dias_desde_reposicao(ultimo_reset, hoje_data)
    if dias:
        giros = (giros or 0) + dias * GIROS_DIARIOS
        cur.execute(
            "UPDATE usuarios SET giros_restantes = %s, ultimo_reset = %s WHERE user_id = %s",
            (giros, hoje, user_id),
        )
        from handlers.beta_store import event
        event(cur,user_id,"daily_mixes",quantity=dias*GIROS_DIARIOS)
    conn.commit()

    cur.close()
    conn.close()
    return giros

def obter_apelido(user_id: int, username: str = "") -> tuple[str, bool]:
    """Retorna (nome_exibicao, tem_apelido_personalizado). Nunca usa o nome real do Telegram."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT apelido, username FROM usuarios WHERE user_id = %s", (user_id,))
    row = cur.fetchone()
    cur.close()
    conn.close()

    if row:
        apelido_db, uname_db = row
        if apelido_db and apelido_db.strip():
            return apelido_db.strip(), True
        uname = (username or uname_db or "").lstrip("@")
        if uname:
            return f"@{uname}", False

    uname_fallback = (username or "").lstrip("@")
    if uname_fallback:
        return f"@{uname_fallback}", False
    return f"Mixer #{str(user_id)[-4:]}", False

def _compor_imagem_com_moldura(image_bytes: bytes, moldura_bytes: bytes | None) -> io.BytesIO:
    img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
    base = ImageOps.fit(img, (LARGURA_CARTA, ALTURA_CARTA), method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    if moldura_bytes:
        moldura = Image.open(io.BytesIO(bytes(moldura_bytes))).convert("RGBA")
        if moldura.size != (LARGURA_CARTA, ALTURA_CARTA):
            moldura = moldura.resize((LARGURA_CARTA, ALTURA_CARTA), Image.Resampling.LANCZOS)
        final_img = Image.alpha_composite(base, moldura)
    else:
        final_img = base

    saida = io.BytesIO()
    final_img.convert("RGB").save(saida, format="JPEG", quality=92)
    saida.seek(0)
    return saida

def processar_imagem_carta(image_bytes: bytes, tier: int) -> io.BytesIO:
    """Padroniza a carta e aplica a moldura cadastrada para o tier, se houver."""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT png_bytes FROM molduras WHERE tier = %s", (tier,))
    row = cur.fetchone()
    cur.close()
    conn.close()
    return _compor_imagem_com_moldura(image_bytes, row[0] if row else None)

async def _regenerar_cartas_moldura_tier(context, tier: int, moldura_bytes: bytes | None, chat_id: int):
    conn = get_db()
    cur = conn.cursor()
    cur.execute("SELECT id, original_file_id, media_type FROM cartas WHERE tier=%s AND event_id IS NULL AND media_type='photo'", (tier,))
    cartas = cur.fetchall()
    cur.close()
    conn.close()
    atualizadas = 0
    for carta_id, original_id, media_type in cartas:
        if not original_id:
            continue
        try:
            tg_file = await context.bot.get_file(original_id)
            original = io.BytesIO()
            await tg_file.download_to_memory(original)
            resultado = await asyncio.to_thread(_compor_imagem_com_moldura, original.getvalue(), moldura_bytes)
            enviada = await context.bot.send_photo(chat_id=chat_id, photo=resultado)
            novo_file_id = enviada.photo[-1].file_id
            await enviada.delete()
            conn = get_db()
            cur = conn.cursor()
            cur.execute("UPDATE cartas SET file_id=%s WHERE id=%s", (novo_file_id, carta_id))
            conn.commit()
            cur.close()
            conn.close()
            atualizadas += 1
        except Exception as exc:
            print(f"Falha ao atualizar moldura da carta #{carta_id}: {exc}", flush=True)
    return atualizadas

async def _regenerar_cartas_moldura_evento(context, event_id: int, moldura_bytes: bytes, chat_id: int):
    conn = get_db(); cur = conn.cursor()
    cur.execute("SELECT id,original_file_id FROM cartas WHERE event_id=%s AND media_type='photo'", (event_id,))
    cards = cur.fetchall(); cur.close(); conn.close()
    atualizadas = 0
    for card_id, original_id in cards:
        if not original_id:
            continue
        try:
            tg_file = await context.bot.get_file(original_id)
            original = io.BytesIO(); await tg_file.download_to_memory(original)
            resultado = await asyncio.to_thread(_compor_imagem_com_moldura, original.getvalue(), moldura_bytes)
            enviada = await context.bot.send_photo(chat_id=chat_id, photo=resultado)
            novo_file_id = enviada.photo[-1].file_id; await enviada.delete()
            conn = get_db(); cur = conn.cursor()
            cur.execute("UPDATE cartas SET file_id=%s WHERE id=%s", (novo_file_id, card_id))
            conn.commit(); cur.close(); conn.close(); atualizadas += 1
        except Exception as exc:
            print(f"Falha ao atualizar moldura do evento na carta #{card_id}: {exc}", flush=True)
    return atualizadas

async def enviar_midia_carta(message, file_id: str, media_type: str, legenda: str, bot=None, reply_markup=None):
    """Envia a foto/GIF da carta com fallback seguro para grupos com restrições."""
    from handlers.emoji_rules import send_with_emoji_fallback
    try:
        if media_type == "animation":
            await send_with_emoji_fallback(message.reply_animation,animation=file_id,caption=legenda,parse_mode="HTML",reply_markup=reply_markup)
        else:
            await send_with_emoji_fallback(message.reply_photo,photo=file_id,caption=legenda,parse_mode="HTML",reply_markup=reply_markup)
        return
    except Exception:
        pass

    bot_ref = bot or message.get_bot()
    chat_id = message.chat_id
    thread_id = getattr(message, "message_thread_id", None)
    kwargs = {"chat_id": chat_id, "caption": legenda, "parse_mode": "HTML", "reply_markup": reply_markup}
    if thread_id:
        kwargs["message_thread_id"] = thread_id

    try:
        if media_type == "animation":
            await bot_ref.send_animation(animation=file_id, **kwargs)
        else:
            await bot_ref.send_photo(photo=file_id, **kwargs)
    except Exception:
        text_kwargs = {"chat_id": chat_id, "text": legenda, "parse_mode": "HTML", "reply_markup": reply_markup}
        if thread_id:
            text_kwargs["message_thread_id"] = thread_id
        await bot_ref.send_message(**text_kwargs)

async def enviar_texto_seguro(chat_id: int, texto: str, bot, thread_id=None, reply_to_message=None):
    """Envia mensagem de texto no chat/tópico mesmo se a mensagem original tiver sido apagada."""
    if reply_to_message:
        try:
            await reply_to_message.reply_text(texto, parse_mode="HTML")
            return
        except Exception:
            pass

    kwargs = {"chat_id": chat_id, "text": texto, "parse_mode": "HTML"}
    if thread_id:
        kwargs["message_thread_id"] = thread_id
    await bot.send_message(**kwargs)

# ==========================================
# COMANDOS DE JOGADORES COMUNS
# ==========================================
async def main():
    print("🚀 [1/4] Iniciando servidor HTTP...", flush=True)
    app = (
        Application.builder()
        .bot(OwnedBot(TOKEN,request=HTTPXRequest(connection_pool_size=64,connect_timeout=30,read_timeout=30,write_timeout=30)))
        .concurrent_updates(16)
        .build()
    )

    beta_platform.register(app,globals())
    app.add_handler(MessageHandler(filters.ALL,button_guard),group=-200)
    app.add_handler(CallbackQueryHandler(button_guard,pattern=r'.'),group=-200)
    # Antes de canal, cadastro e XP: comandos da equipe ficam invisíveis ao público.
    app.add_handler(MessageHandler(filters.COMMAND, handler_loja_comando), group=-5)
    app.add_handler(MessageHandler(filters.ALL, handler_admin_silencioso), group=-100)
    app.add_handler(CallbackQueryHandler(handler_admin_silencioso, pattern=r"."), group=-100)
    app.add_handler(CallbackQueryHandler(callback_conta_reset, pattern=r"^conta_reset\|"), group=-4)
    app.add_handler(MessageHandler(filters.TEXT, handler_conta_reset_busca), group=-4)
    app.add_handler(CallbackQueryHandler(callback_setaremoji, pattern=r'^emojiadm\|'), group=-3)
    app.add_handler(MessageHandler(filters.TEXT, handler_setaremoji), group=-3)
    app.add_handler(MessageHandler(filters.ALL, handler_acesso_canal), group=-1)
    app.add_handler(CallbackQueryHandler(handler_acesso_canal, pattern=r"."), group=-1)
    music_runtime.register(app, obter_apelido, eh_editor, obter_texto_publico)
    app.add_handler(CommandHandler("musicastatus", music_runtime.status))
    app.add_handler(CommandHandler('refazerfoto', cmd_refazerfoto), group=-2)
    app.add_handler(CommandHandler(['cancelar', 'cancel'], cmd_cancelar_media), group=-2)
    app.add_handler(MessageHandler(filters.Sticker.ALL, _admin_studio_handlers.handler_radar_sticker), group=-3)
    app.add_handler(MessageHandler(filters.PHOTO | filters.ANIMATION | filters.Document.IMAGE, handler_studio_photo), group=-2)
    app.add_handler(CallbackQueryHandler(callback_refazerfoto, pattern=r'^redofoto\|'))
    app.add_handler(CallbackQueryHandler(callback_tiercfg, pattern=r'^tiercfg\|'))

    from eventos import GerenciadorEventos
    eventos_manager = GerenciadorEventos({
        "get_db": get_db, "esc": esc, "eh_admin": lambda uid: tem_permissao(uid,"molduras_eventos"),
        "resolver_jogador": _resolver_jogador, "verificar_usuario": verificar_usuario,
        "executar_sorteio": executar_sorteio,
        "tier_nome": lambda tier: TIERS_CONFIG[tier]["nome"],
        "tags_por_carta": _tags_por_carta,
        "retirar_inventario": _retirar_inventario, "adicionar_inventario": _adicionar_inventario,
        "regenerar_moldura_evento": _regenerar_cartas_moldura_evento,
    })
    eventos_manager.registrar(app)

    async def evento_midia_handler(update, context):
        if await handler_studio_moldura_media(update, context):
            return
        if context.user_data.get("evento_pendente"):
            manager = context.application.bot_data.get("eventos_manager")
            if manager:
                await manager.processar_midia(update, context)

    # Assistente interativo /addcarta (com 3 níveis)
    conv_carta = ConversationHandler(
        entry_points=[
            MessageHandler(filters.COMMAND & filters.Regex(r"^/addcarta[-_].+"), wiz_start_event_command),
            CommandHandler("addcarta", wiz_start),
            CallbackQueryHandler(wiz_start, pattern=r"^studio_go\|addcarta$"),
            CallbackQueryHandler(wiz_start_event, pattern=r"^studio_go\|addevent\|\d+$"),
            CallbackQueryHandler(wiz_start_add_tier, pattern=r"^studio_go\|addtier\|"),
        ],
        states={
            ST_CAT: [CallbackQueryHandler(wiz_escolher_cat, pattern=r"^wiz_(cat\|.+|new_cat)$")],
            ST_NEW_CAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, wiz_receber_nova_cat)],
            ST_ASK_SUB_CHOICE: [CallbackQueryHandler(wiz_decidir_sub, pattern=r"^wiz_sub_(sim|nao)$")],
            ST_SUB: [CallbackQueryHandler(wiz_escolher_sub, pattern=r"^wiz_(sub\|.+|new_sub)$")],
            ST_NEW_SUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, wiz_receber_nova_sub)],
            ST_ASK_SUBSUB_CHOICE: [CallbackQueryHandler(wiz_decidir_subsub, pattern=r"^wiz_subsub_(sim|nao)$")],
            ST_SUBSUB: [CallbackQueryHandler(wiz_escolher_subsub, pattern=r"^wiz_(subsub\|.+|new_subsub|no_subsub)$")],
            ST_NEW_SUBSUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, wiz_receber_nova_subsub)],
            ST_NOME: [
                CallbackQueryHandler(wiz_escolher_nome, pattern=r"^wiz_(nome\|.+|new_nome|new_sub|new_subsub_from_nome|choose_subsub|change_location)$"),
                CallbackQueryHandler(wiz_finish, pattern=r"^wiz_finish$"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, wiz_receber_novo_nome),
            ],
            ST_NEW_NOME: [MessageHandler(filters.TEXT & ~filters.COMMAND, wiz_receber_novo_nome)],
            ST_MIDIA: [MessageHandler(filters.PHOTO | filters.Document.IMAGE | filters.ANIMATION, wiz_receber_midia)],
            ST_TIER_MODE: [CallbackQueryHandler(wiz_escolher_modo_tier, pattern=r"^wiz_mode\|(auto|manual|release|privacy|back)$")],
            ST_TIER: [CallbackQueryHandler(wiz_escolher_tier, pattern=r"^wiz_tier")],
        },
        fallbacks=[
            CommandHandler("cancel", wiz_cancel),
            CommandHandler("cancelar", wiz_cancel),
            CallbackQueryHandler(wiz_cancel, pattern=r"^wiz_cancel$"),
        ],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
    )
    app.add_handler(conv_carta)

    # Assistente interativo /editcarta (com paginação & 3 níveis)
    conv_edit_carta = ConversationHandler(
        entry_points=[
            CommandHandler("editcarta", ed_start),
            CallbackQueryHandler(ed_start, pattern=r"^studio_go\|editcarta$"),
        ],
        states={
            ED_MENU: [
                CallbackQueryHandler(ed_menu_callback, pattern=r"^(ed_(pick\||page\||searchpage\||search$|tags(_restore)?$|delete(_confirm|_cancel)?$|back_list$|noop$|op\||salvar$)|studio_menu$)"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, ed_receber_id_texto),
            ],
            ED_NOME: [MessageHandler(filters.TEXT & ~filters.COMMAND, ed_receber_nome)],
            ED_CAT: [CallbackQueryHandler(ed_escolher_cat, pattern=r"^ed_(cat\||new_cat$|voltar$)")],
            ED_NEW_CAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, ed_receber_nova_cat)],
            ED_ASK_SUB: [CallbackQueryHandler(ed_decidir_sub, pattern=r"^ed_sub_(sim|nao)$")],
            ED_SUB: [CallbackQueryHandler(ed_escolher_sub, pattern=r"^ed_(sub\||new_sub$|sem_sub$)")],
            ED_NEW_SUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, ed_receber_nova_sub)],
            ED_ASK_SUBSUB: [CallbackQueryHandler(ed_decidir_subsub, pattern=r"^ed_subsub_(sim|nao)$")],
            ED_SUBSUB: [CallbackQueryHandler(ed_escolher_subsub, pattern=r"^ed_(subsub\||new_subsub$|sem_subsub$)")],
            ED_NEW_SUBSUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, ed_receber_nova_subsub)],
            ED_MIDIA: [MessageHandler(filters.PHOTO | filters.Document.IMAGE | filters.ANIMATION, ed_receber_midia)],
            ED_TIER: [CallbackQueryHandler(ed_escolher_tier, pattern=r"^ed_(tier\||tlock\||voltar$)")],
        },
        fallbacks=[
            CommandHandler("cancelar", ed_cancel),
            CallbackQueryHandler(ed_cancel, pattern=r"^ed_cancel$"),
        ],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
    )
    app.add_handler(conv_edit_carta)

    # Gerenciador interativo /categorias (com 3 níveis)
    conv_catmgr = ConversationHandler(
        entry_points=[
            CommandHandler("categorias", catmgr_start),
            CallbackQueryHandler(catmgr_start, pattern=r"^studio_go\|categorias$"),
        ],
        states={
            CM_HOME: [CallbackQueryHandler(catmgr_callback, pattern=r"^catmgr\|(cat\||new_cat$|search\||home$|close$|studio_menu$)")],
            CM_CAT_VIEW: [CallbackQueryHandler(catmgr_callback, pattern=r"^catmgr\|(ren_cat$|toggle_tiers$|tiers_confirm$|tiers_cancel$|new_sub$|del_cat$|search\||sub\||home$|close$|studio_menu$)")],
            CM_NEW_CAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_nova_cat)],
            CM_REN_CAT: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_ren_cat)],
            CM_SUB_VIEW: [CallbackQueryHandler(catmgr_callback, pattern=r"^catmgr\|(ren_sub$|new_subsub$|del_sub$|search\||subsub\||cat\||home$|close$|studio_menu$)")],
            CM_NEW_SUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_nova_sub)],
            CM_REN_SUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_ren_sub)],
            CM_SUBSUB_VIEW: [CallbackQueryHandler(catmgr_callback, pattern=r"^catmgr\|(ren_subsub$|del_subsub$|sub\||home$|close$)")],
            CM_NEW_SUBSUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_nova_subsub)],
            CM_REN_SUBSUB: [MessageHandler(filters.TEXT & ~filters.COMMAND, catmgr_receber_ren_subsub)],
        },
        fallbacks=[
            CommandHandler("cancelar", catmgr_cancel),
            CallbackQueryHandler(catmgr_cancel, pattern=r"^catmgr\|close$"),
        ],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
    )
    app.add_handler(conv_catmgr)

    # Gerenciador de textos públicos, GIF do /start e emojis Premium (/textos)
    conv_txmgr = ConversationHandler(
        entry_points=[
            CommandHandler("textos", txmgr_start),
            CallbackQueryHandler(txmgr_start, pattern=r"^studio_go\|textos$"),
        ],
        states={
            TX_HOME: [
                CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|(item\||page\||searchpage\||mode\||basic(list|page|item)\||noop$|start_media$|tiers$|close$)"),
                CommandHandler(["start","ajuda","comandos","comados","apelido","info","perfil","casar","divorciar","meuid","mixar","girar","catalogo","cartas","colecao","col","vitrine","artista","ranking","top","tag","carta","trocar","doar","wishlist","loja","eventos","natalpresente","pular"],txmgr_selecionar_texto),
                MessageHandler(filters.TEXT & ~filters.COMMAND,txmgr_selecionar_texto),
            ],
            TX_VIEW: [CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|(item\||edit$|reset$|home$|basicpage\||text_media\||del_text_media\|)")],
            TX_EDIT_VAL: [CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|home$"), MessageHandler(filters.TEXT & ~filters.COMMAND, txmgr_receber_texto)],
            TX_START_MEDIA: [
                MessageHandler(filters.ANIMATION | filters.PHOTO, txmgr_receber_start_media),
                CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|(del_start_media$|del_text_media\||home$)"),
            ],
            TX_TIERS_MENU: [CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|(tier\||home$)")],
            TX_TIER_EDIT: [CallbackQueryHandler(txmgr_callback, pattern=r"^txmgr\|home$"), MessageHandler(filters.TEXT & ~filters.COMMAND, txmgr_receber_tier_emoji)],
        },
        fallbacks=[
            CommandHandler("cancelar", txmgr_cancel),
            CallbackQueryHandler(txmgr_cancel, pattern=r"^txmgr\|close$"),
        ],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
    )
    app.add_handler(conv_txmgr)

    conv_mover_artista = ConversationHandler(
        entry_points=[CallbackQueryHandler(studio_moverartista_start, pattern=r"^studio_go\|moverartista$")],
        states={
            MV_ARTIST_NAME: [CallbackQueryHandler(studio_moverartista_lista_callback, pattern=r"^mvlist\|"), MessageHandler(filters.TEXT & ~filters.COMMAND, studio_moverartista_buscar)],
        },
        fallbacks=[CommandHandler("cancelar", studio_moverartista_cancelar)],
        allow_reentry=True,
        per_user=True,
        per_chat=True,
    )
    app.add_handler(conv_mover_artista)

    # Comandos de Jogadores
    app.add_handler(CommandHandler(["start", "ajuda"], cmd_start))
    app.add_handler(CommandHandler(["comandos", "comados"], cmd_comandos))
    app.add_handler(CallbackQueryHandler(callback_comandos, pattern=r"^comandos\|"))
    app.add_handler(CommandHandler("info", cmd_info))
    app.add_handler(CallbackQueryHandler(callback_info, pattern=r"^info\|"))
    app.add_handler(CommandHandler("apelido", cmd_apelido))
    app.add_handler(CallbackQueryHandler(callback_cadastro_apelido, pattern=r"^apelido_registro\|"))
    app.add_handler(CommandHandler("perfil", cmd_perfil))
    app.add_handler(CallbackQueryHandler(callback_perfil, pattern=r"^perfil\|"))
    app.add_handler(CommandHandler("casar", cmd_casar))
    app.add_handler(CommandHandler("divorciar", cmd_divorciar))
    app.add_handler(CallbackQueryHandler(callback_casamento, pattern=r"^casar\|"))
    app.add_handler(CommandHandler("meuid", cmd_meu_id))
    app.add_handler(CommandHandler(["mixar", "girar"], cmd_girar))
    app.add_handler(CommandHandler(["catalogo", "cartas"], cmd_catalogo))
    app.add_handler(CommandHandler("artista", cmd_artista))
    app.add_handler(CommandHandler(["ranking", "top"], cmd_ranking))
    app.add_handler(CommandHandler(["colecao", "col"], cmd_colecao))
    app.add_handler(CallbackQueryHandler(callback_colecao, pattern=r"^colecao\|"))
    app.add_handler(CommandHandler("vitrine", cmd_vitrine))
    app.add_handler(CallbackQueryHandler(callback_vitrine, pattern=r"^vitrine\|"))
    app.add_handler(CommandHandler("tag", cmd_tag))
    app.add_handler(CommandHandler("tags", cmd_tags_admin))
    app.add_handler(CallbackQueryHandler(callback_tagadm, pattern=r"^tagadm\|"))
    app.add_handler(CallbackQueryHandler(callback_tag, pattern=r"^tag\|"))
    app.add_handler(CallbackQueryHandler(callback_col_tag, pattern=r"^col\|"))
    app.add_handler(CommandHandler("carta", cmd_carta))
    app.add_handler(CallbackQueryHandler(callback_carta_busca, pattern=r"^carta\|"))
    app.add_handler(CommandHandler("trocar", cmd_trocar))
    app.add_handler(CommandHandler("doar", cmd_doar))
    app.add_handler(CommandHandler("wishlist", cmd_wishlist))
    app.add_handler(CommandHandler("loja", cmd_loja))

    # Comandos de Admin (Studio)
    app.add_handler(CommandHandler("studio", cmd_studio_help))
    app.add_handler(CommandHandler(["infoadmin", "admininfo"], cmd_infoadmin))
    app.add_handler(CommandHandler("console", cmd_console))
    app.add_handler(CommandHandler("setaremoji", cmd_setaremoji))
    app.add_handler(CallbackQueryHandler(callback_console, pattern=r"^console\|"))
    app.add_handler(CommandHandler("atualizacoes", cmd_atualizacoes))
    app.add_handler(CallbackQueryHandler(callback_atualizacoes, pattern=r"^adminnews\|"))
    app.add_handler(CallbackQueryHandler(callback_infoadmin, pattern=r"^infoadmin\|"))
    app.add_handler(CommandHandler("criar", cmd_criar_carta))
    app.add_handler(CommandHandler("filtrartier", studio_filter_tier_cmd))
    app.add_handler(CallbackQueryHandler(studio_menu_callback, pattern=r"^studio_menu$"))
    app.add_handler(CallbackQueryHandler(studio_ui_callback, pattern=r"^studio_ui\|"))
    app.add_handler(CommandHandler("moldura", cmd_set_moldura))
    app.add_handler(CommandHandler("remmoldura", cmd_rem_moldura))
    app.add_handler(CommandHandler("molduras", cmd_status_molduras))
    app.add_handler(CommandHandler("radarsticker", _admin_studio_handlers.cmd_radar_sticker))
    app.add_handler(CommandHandler("listacat", cmd_lista_cat))
    app.add_handler(CommandHandler("editcat", cmd_edit_cat))
    app.add_handler(CommandHandler("editsub", cmd_edit_sub))
    app.add_handler(CommandHandler("delcarta", cmd_del_carta))
    app.add_handler(CommandHandler("delnome", cmd_delnome))
    app.add_handler(CallbackQueryHandler(callback_delnome, pattern=r"^delnome\|"))
    app.add_handler(CommandHandler("deleteall", cmd_deleteall))
    app.add_handler(CallbackQueryHandler(callback_deleteall, pattern=r"^deleteall\|"))
    app.add_handler(CallbackQueryHandler(callback_moverartista, pattern=r"^mvartist\|"))
    app.add_handler(CommandHandler(["darmixes", "dargiros"], cmd_dar_giros))
    app.add_handler(CommandHandler("addadm", cmd_add_adm))
    app.add_handler(CommandHandler("remadm", cmd_rem_adm))
    app.add_handler(CommandHandler("addeditor", cmd_add_editor))
    app.add_handler(CommandHandler("veradms", cmd_ver_adms))

    # Botões Interativos do Jogo
    app.add_handler(CallbackQueryHandler(callback_girar_categoria, pattern=r"^rcat\|"))
    app.add_handler(CallbackQueryHandler(callback_girar_subcategoria, pattern=r"^rsub\|"))
    app.add_handler(CallbackQueryHandler(callback_girar_subsubcategoria, pattern=r"^rsubsub\|"))
    app.add_handler(CallbackQueryHandler(callback_girar_mais_opcoes, pattern=r"^rmore\|"))
    app.add_handler(CallbackQueryHandler(callback_girar_quantidade, pattern=r"^rqtd\|"))
    app.add_handler(CallbackQueryHandler(callback_dargiros, pattern=r"^darg\|"))
    app.add_handler(CallbackQueryHandler(callback_ranking_cid, pattern=r"^rank_cid\|"))
    app.add_handler(CallbackQueryHandler(callback_catalogo, pattern=r"^catlist\|"))
    app.add_handler(CallbackQueryHandler(cmd_catalogo, pattern=r"^studio_go\|catalogo$"))
    app.add_handler(CallbackQueryHandler(callback_troca, pattern=r"^trade\|"))
    app.add_handler(CallbackQueryHandler(callback_troca_ui, pattern=r"^tradeui\|"))
    app.add_handler(CallbackQueryHandler(callback_doarui, pattern=r"^doarui\|"))
    app.add_handler(CallbackQueryHandler(callback_wishlist, pattern=r"^wish\|"))
    app.add_handler(CallbackQueryHandler(callback_loja, pattern=r"^loja\|"))

    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handler_pesquisas_e_venda))
    app.add_handler(MessageHandler(filters.PHOTO | filters.ANIMATION | filters.Document.ALL, evento_midia_handler))
    # Listener de quantidade personalizada de giros (group=1 para não conflitar com wizards admin)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handler_custom_spin_texto), group=1)
    app.add_handler(MessageHandler(filters.ALL, handler_xp_grupo), group=2)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handler_cadastro_apelido), group=3)

    async def handle_webhook(request):
        try:
            data = await request.json()
            update = Update.de_json(data, app.bot)
            await app.update_queue.put(update)
        except Exception as e:
            print(f"⚠️ Erro ao processar update no webhook: {e}", flush=True)
        return web.Response(text="OK")

    async def handle_health(request):
        return web.Response(text="Ecco-Mix Trick online!")

    web_app = web.Application()
    web_app.router.add_post("/webhook", handle_webhook)
    web_app.router.add_get("/", handle_health)
    web_app.router.add_get("/spotify/callback", music_runtime.oauth_callback)
    async def cleanup_music(_):
        await music_runtime.stop()
    web_app.on_cleanup.append(cleanup_music)

    runner = web.AppRunner(web_app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    print(f"✅ [2/4] Porta {PORT} aberta com sucesso!", flush=True)

    print("🗄️ [3/4] Conectando e verificando banco de dados...", flush=True)
    await asyncio.to_thread(iniciar_banco)
    await asyncio.to_thread(beta_store.initialize,get_db)
    print("✅ [3/4] Banco de dados pronto!", flush=True)

    await app.initialize()
    await music_runtime.start()
    await app.start()
    from handlers.security_log import delivery_worker
    security_delivery_task = asyncio.create_task(delivery_worker(app.bot))
    asyncio.create_task(eventos_manager.loop_agendado(app.bot))
    await asyncio.to_thread(repor_giros_diarios)
    asyncio.create_task(loop_reposicao_diaria())

    from handlers.public_menu import SECTIONS
    await app.bot.set_my_commands([
        BotCommand(label.split()[0],description[:256])
        for _,entries in SECTIONS for label,description in entries
    ]+[BotCommand('comandos','Ver todos os comandos por assunto')])


    await app.bot.set_webhook(url=f"{WEBHOOK_URL}/webhook", allowed_updates=Update.ALL_TYPES)
    asyncio.create_task(notificar_atualizacao_admins(app.bot))
    print(f"✅ [4/4] Bot online e webhook configurado em {WEBHOOK_URL}/webhook", flush=True)

    try:
        await asyncio.Event().wait()
    finally:
        security_delivery_task.cancel()
        await asyncio.gather(security_delivery_task, return_exceptions=True)
        await runner.shutdown()
        await app.stop()
        await runner.cleanup()
        await app.shutdown()

# Handlers organizados por funcionalidade; serviços compartilhados são ligados após a importação.
from handlers import player as _player_handlers
from handlers import spins as _spin_handlers
from handlers import catalog as _catalog_handlers
from handlers import economy as _economy_handlers
from handlers import trading as _trading_handlers
from handlers import card_studio as _card_studio_handlers
from handlers import categories as _category_handlers
from handlers import text_editor as _text_editor_handlers
from handlers import admin_studio as _admin_studio_handlers
from handlers import subscription as _subscription_handlers
from handlers import vitrine as _vitrine_handlers
from handlers import name_delete as _name_delete_handlers
from handlers import admin_updates as _admin_updates_handlers
from handlers import studio_tiers as _studio_tiers_handlers
from handlers import redo_photo as _redo_photo_handlers
from handlers import admin_access as _admin_access_handlers
from handlers import account_reset as _account_reset_handlers
from handlers import emoji_admin as _emoji_admin_handlers
from handlers import shop as _shop_handlers

_HANDLER_MODULES = (
    _player_handlers, _spin_handlers, _catalog_handlers, _economy_handlers,
    _trading_handlers, _card_studio_handlers, _category_handlers,
    _text_editor_handlers, _admin_studio_handlers, _subscription_handlers,
    _vitrine_handlers, _name_delete_handlers, _admin_updates_handlers,
    _studio_tiers_handlers, _redo_photo_handlers,
    _admin_access_handlers, _account_reset_handlers, _emoji_admin_handlers, _shop_handlers,
)
for _handler_module in _HANDLER_MODULES:
    _handler_module.bind_namespace(globals())
for _handler_module in _HANDLER_MODULES:
    for _handler_name in _handler_module.__all__:
        globals()[_handler_name] = getattr(_handler_module, _handler_name)
for _handler_module in _HANDLER_MODULES:
    _handler_module.bind_namespace(globals())

del _handler_module, _handler_name

if __name__ == "__main__":
    asyncio.run(main())

