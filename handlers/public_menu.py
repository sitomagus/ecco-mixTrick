"""Lista pública canônica: ordem fixa, sem aliases repetidos ou atalhos sazonais."""
import re

SECTIONS=[
    ('🎧 <b>Mixes e coleção</b>',[
        ('mixar','Escolher categoria e fazer mixes; /mixar multiplo para vários.'),
        ('colecao [coleção]','Ver seu inventário ou filtrar uma coleção.'),
        ('carta nome ou ID','Ver uma carta; acrescente T2, T3… ou SS+ para filtrar.'),
        ('catalogo','Explorar e pesquisar as cartas cadastradas.'),
        ('artista nome','Consultar as versões e seu progresso de um nome.'),
    ]),
    ('🫧 <b>Wishlist, trocas e doações</b>',[
        ('wishlist [pessoa]','Editar sua wishlist ou consultar a de outra pessoa.'),
        ('trocar @pessoa ou apelido','Propor uma troca com aceite ou recusa.'),
        ('doar @pessoa ou apelido','Escolher cartas e quantidades para doar.'),
    ]),
    ('🔁 <b>Central de Trocas</b>',[
        ('trocar @pessoa, 699x2 - 700','Propor lotes equivalentes; o destinatário confirma.'),
        ('mercado [nome ou ID]','Buscar anúncios; /mbuscar também funciona.'),
        ('anunciar ID quantidade [#tag]','Reservar cópias para troca; tag limita o que aceita.'),
        ('mercado cancelar anúncio','Cancelar seu anúncio e liberar as cópias.'),
        ('mtrocar anúncio, 699x2 - 700','Trocar com condições previamente autorizadas pelo lojista.'),
    ]),
    ('🪟 <b>Progresso e tags</b>',[
        ('ranking nome','Ver o ranking de um artista ou personagem.'),
        ('vitrine','Ver seu progresso pessoal por carta obtida em mixes.'),
        ('col tag','Ver suas cartas de uma tag; também aceita #tag.'),
        ('tag nome','Abrir Minha coleção ou Catálogo de uma tag.'),
    ]),
    ('🖥️ <b>Perfil e casal</b>',[
        ('perfil [pessoa]','Ver perfil, bio, música, favorita e wishlist.'),
        ('casar @pessoa ou apelido','Propor casamento.'),
        ('divorciar','Encerrar seu casamento.'),
        ('apelido nome','Registrar seu apelido permanente, se ainda não tiver um.'),
    ]),
    ('🎧 <b>Cápsulas musicais</b>',[
        ('musica','Abrir o guia musical, fontes e importação de histórico.'),
        ('lastfm usuario','Conectar seu perfil público do Last.fm.'),
        ('capsula [AAAA-MM]','Gerar a cápsula Last.fm; sem mês, usa o anterior.'),
        ('setspotify','Conectar ou trocar sua conta Spotify no privado.'),
        ('spotify [AAAA-MM]','Gerar pelo login ou enviar JSON/ZIP com este comando na legenda.'),
    ]),
    ('🫧 <b>Preferências musicais</b>',[
        ('setnickname nome','Alterar só o nome da cápsula musical; não muda seu apelido do jogo.'),
        ('apagar','Apagar apenas vínculos e preferências musicais, com confirmação.'),
    ]),
    ('🌐 <b>Loja, eventos e ajuda</b>',[
        ('loja','Vender cartas e comprar mixes com EccoCoins.'),
        ('semanal','Abrir suas ofertas semanais e escolher o pagamento.'),
        ('novidades','Ler o resumo; detalhes no canal @eccomixclub.'),
        ('eventos','Consultar eventos ativos e seus comandos próprios.'),
        ('info','Ler o guia de funcionamento do bot.'),
        ('start','Voltar à tela inicial; /ajuda também funciona.'),
    ]),
]
ALIASES={'girar':'mixar','cartas':'catalogo','top':'ranking','ajuda':'start','comados':'comandos'}


def default_commands():
    lines=['📜 <b>Comandos do Ecco-Mix Trick</b>']
    for heading,entries in SECTIONS:
        lines.extend(['',heading])
        lines.extend(f'• /{label} — {description}' for label,description in entries)
    return '\n'.join(lines)


def command_page(saved,page):
    """Descrições editáveis; a lista de comandos e a ordem seguem o registro atual."""
    custom={}
    for line in saved.splitlines():
        m=re.match(r'\s*•\s*/(\w+)[^—]*—\s*(.*)',line)
        if not m:continue
        name=ALIASES.get(m.group(1).lower(),m.group(1).lower())
        if name not in custom and not re.search(r'/(?:natalpresente|pular)\b',m.group(2),re.I):
            custom[name]=m.group(2)
    page=max(0,min(page,len(SECTIONS)-1))
    heading,entries=SECTIONS[page]
    lines=['📜 <b>Comandos do Ecco-Mix Trick</b>','',heading,'']
    for label,default in entries:
        name=label.split()[0]
        lines.extend([f'<code>/{label}</code>',custom.get(name,default),''])
    lines.append(f'🧭 Comandos {page+1}/{len(SECTIONS)}')
    return '\n'.join(lines),page,len(SECTIONS)
