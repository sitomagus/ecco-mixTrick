"""Páginas curtas do guia administrativo."""

INFOADMIN_PAGES = [
    """🎛️ <b>Seu ponto de partida</b>

Abra /studio para cadastrar e organizar o bot pelos botões. As setas mudam de página; os botões de retorno levam à área anterior.

<blockquote>🖥️ /console lista todos os comandos da equipe, em páginas curtas.
📖 /infoadmin ou /admininfo abre este guia.</blockquote>

Cada integrante vê as áreas permitidas para sua função. Ações restritas continuam exigindo permissão, mesmo por comando.

🧭 Equipe 1/19""",
    """🎴 <b>Cadastrar pelo Studio</b>

Use /addcarta ou <b>Nova carta</b>. Escolha categoria, subcategoria e, se necessário, sub-subcategoria; depois informe o nome e envie a imagem.

<blockquote><b>Cadastro automático:</b> cada imagem preenche o próximo tier livre do mesmo nome.
<b>Escolher tier:</b> permite cadastrar só a versão desejada.</blockquote>

O pedido mostra o tier e seu emoji. Nomes unitários pulam a escolha de tier. Digite /cancel para encerrar o cadastro contínuo.

🧭 Equipe 2/19""",
    """⚡ <b>Criar sem percorrer menus</b>

Use /criar para iniciar a sequência ou responda à foto ou GIF. Para um nome existente, basta informar nome e tier:

<code>/criar Hatsune Miku, 2 #VirtualSinger</code>

Para um nome novo, inclua o caminho:

<code>/criar Angel, Música, EDM, 1 #UG</code>

<blockquote>Separe os campos por vírgulas. A sub-subcategoria é opcional, antes do tier. SS+ corresponde a 6.</blockquote>

Nomes existentes aceitam minúsculas e preservam a grafia cadastrada. Novos nomes ficam como você escreveu. O bot verifica tiers repetidos.

🧭 Equipe 3/19""",
    """↩️ <b>Corrigir a última foto</b>

Use /refazerfoto ou <b>Refazer foto anterior</b> para substituir a última imagem que você cadastrou ou editou. Cada editor tem sua própria última carta.

<blockquote>Se o automático já pediu Tier 2, você pode corrigir Tier 1 sem refazer o cadastro. Depois, o pedido de Tier 2 é retomado.</blockquote>

A carta mantém o ID e as cópias nos inventários. Digite /cancelar para desistir da substituição: a imagem anterior permanece e o fluxo continua de onde parou.

🧭 Equipe 4/19""",
    """🏷️ <b>Tags: padrão + adicional da carta</b>

Na legenda da foto ou no /criar, separe com +:
<code>#VirtualSinger + #LeoNeed</code>

<blockquote>Antes do +: define o padrão do nome.
Depois do +: adiciona só à carta enviada.
Já tem padrão? Use apenas + #LeoNeed.</blockquote>

A próxima foto sem legenda segue somente o padrão. Mudanças no padrão preservam adicionais e exclusões por ID. Versões antigas com lista própria continuam independentes. Cada carta pode ter até 3 tags efetivas.

🧭 Equipe 5/19""",
    """📋 <b>Tags em vários nomes</b>

<code>/tags adicionar Zhongli, Xiao, Ganyu #Liyue</code>

<blockquote><b>adicionar</b> preserva as tags existentes.
<b>definir</b> substitui o padrão.
<b>remover</b> retira só as tags informadas.</blockquote>

Separe nomes por vírgulas. O padrão é compartilhado pelo nome, mesmo em outros caminhos. Listas próprias por carta são preservadas; versões vinculadas acompanham a mudança, mantendo seus adicionais. Se alguma carta passar de 3 tags, o comando inteiro é cancelado.

🧭 Equipe 6/19""",
    """🎴 <b>Tags por ID de carta</b>

<code>/tags adicionar 699, 700 #LeoNeed</code>

<blockquote>Por nome: muda o padrão compartilhado.
Por ID: muda só as versões indicadas.</blockquote>

<b>adicionar</b> cria adicionais exclusivos. <b>remover</b> retira tags só desses IDs, inclusive ocultando uma herdada. <b>definir</b> cria uma lista própria, independente do padrão.

<code>/tags restaurar 699, 700</code>
Limpa as exceções e volta ao padrão atual. Também há o botão ♻️ no editor da carta.

🧭 Equipe 7/19""",
    """💎 <b>Tiers por conjunto ou nome</b>

Abra <b>Configurar tiers</b> nas categorias ou <b>Regra de tiers deste nome</b> no editor da carta.

<blockquote>A regra mais específica prevalece:
categoria → subcategoria → sub-subcategoria → nome.</blockquote>

Um jogo pode ser unitário e a Miku ter tiers liberados só naquele caminho. Ao tornar um conjunto unitário, escolha aplicar aos nomes existentes ou apenas aos próximos. Para existentes, o bot mantém Tier 1 e exclui Tier 2 a SS+, após confirmação.

🧭 Equipe 8/19""",
    """📋 <b>Conversão com pendências</b>

Se faltar Tier 1 em algum nome, o bot lista as pendências e impede concluir a conversão para unitário.

Toque em <b>Cadastrar pendentes agora</b>. Cada pedido mostra nome, caminho, Tier 1 e seu emoji; após enviar a imagem, o bot passa ao próximo nome automaticamente.

<blockquote>Nenhuma versão é apagada durante esse cadastro. Com tudo pronto, o bot explica novamente o efeito e pede uma nova confirmação.</blockquote>

A exclusão inclui as cópias dos tiers removidos nos inventários.

🧭 Equipe 9/19""",
    """🗂️ <b>Organizar e excluir cartas</b>

Use /categorias para gerenciar os caminhos e /editcarta para buscar uma carta por nome ou ID. <b>Mover artista</b>, no Studio, transfere o conjunto sem recadastrar imagens.

<blockquote>/delcarta ID exclui apenas aquela versão.
/delnome Nome completo mostra a prévia para excluir todas as versões daquele nome, incluindo eventos.</blockquote>

A exclusão de nome exige confirmação e remove os dados associados às cartas, incluindo cópias, wishlist e curtidas. Não pode ser desfeita pelo bot.

🧭 Equipe 10/19""",
    """📝 <b>Textos e molduras</b>

Abra /textos para buscar mensagens por comando ou assunto e editar o texto ou a mídia. Envie formatação e emojis Premium diretamente pelo Telegram. O painel permite alternar a versão Premium/básica e revisar a básica.

<blockquote>/molduras mostra as molduras salvas.
Responda a um PNG como arquivo com /moldura tier.
/remmoldura tier remove a moldura.</blockquote>

Use 1 a 5 para os tiers comuns e 6 para SS+. As imagens originais são preservadas.

🧭 Equipe 11/19""",
    """🎨 <b>Emojis padrão do bot</b>

Use /setaremoji ou <b>Emojis padrão</b> no editor de mensagens. Escolha mixes, EccoCoins, coleção, wishlist, Vitrine, perfil, tags, curtida ou um tier; depois envie o emoji comum ou Premium.

<blockquote>O padrão atualiza mensagens vinculadas. Um emoji alterado manualmente dentro de um texto continua exclusivo desse texto.</blockquote>

Os botões de cartas mostram cor e tier. Quando o Premium não estiver disponível, usam a reserva 🩵 🩷 💚 🧡 ❤️ 🟪.

🧭 Equipe 12/19""",
    """🎉 <b>Eventos</b>

Abra <b>Eventos</b> no Studio ou use /evento. Cada evento usa as categorias e subcategorias do catálogo normal, com suas próprias cartas e moldura.

<blockquote>/addcarta-nomedoevento abre o cadastro pelo slug. Também aceita /addcarta_slug.</blockquote>

No menu, configure agenda, ativação manual, mixes de presente, texto e mídia. O modo de teste é exclusivo da equipe autorizada. Cartas de evento mantêm sua identificação própria e suas molduras após o encerramento.

🧭 Equipe 13/19""",
    """👥 <b>Equipe e acesso</b>

Use /veradms para consultar integrantes e permissões. Superadmins gerenciam cargos pelo painel <b>Ver administradores</b>; /addadm, /addeditor e /remadm são os atalhos.

<blockquote>Admins têm acesso administrativo; editores e funções parciais usam as permissões recebidas. Só superadmins delegam cargos e permissões.</blockquote>

O Studio inclui busca e botões para banir ou desbanir. Banir bloqueia o uso do bot. Comandos administrativos ficam silenciosos para usuários comuns.

🧭 Equipe 14/19""",
    """🎲 <b>Mixes e inventários</b>

Use /darmixes respondendo a alguém, ou informe o destino e a quantidade:

<code>/darmixes @usuario 50</code>

O destino também pode ser ID ou apelido. Há botões de quantidades e opção de digitar. /dargiros é um alias.

<blockquote>Os mixes diários são repostos à meia-noite de São Paulo e acumulam.</blockquote>

/deleteall zera inventários, mixes, EccoCoins, XP, conquistas, ofertas e negociações de todos, com confirmação temporária de superadmin. Os rankings de coleção e XP zeram junto; catálogo e contas permanecem. Essa ação é diferente de excluir uma conta individual.

🧭 Equipe 15/19""",
    """🧹 <b>Excluir uma conta de teste</b>

Só superadmins veem <b>Excluir conta de usuário</b> na área de equipe do Studio. Busque por apelido, @ ou ID e revise a conta antes de confirmar.

<blockquote>Remove cadastro, apelido, inventário, saldo, mixes, perfil, wishlist, curtidas, marcos e vínculos sociais da pessoa. O apelido fica livre.</blockquote>

Integrantes com cargo ativo não podem ser excluídos. Remova o cargo primeiro. As cartas, categorias, textos e outras contribuições que a pessoa criou permanecem no bot.

🧭 Equipe 16/19""",
    """🛍️ <b>Loja: venda e compra</b>

A loja calcula 1 mix por 60 EccoCoins. Valores de venda por cópia:

<blockquote>🩵 T1: 2 · 🩷 T2: 3 · 💚 T3: 6
🧡 T4: 12 · ❤️ T5: 20 · 🟪 SS+: 1.200
🎄 Evento: 120 · Unitário: regra de T1</blockquote>

O jogador pesquisa por nome/ID ou navega pelos nomes do inventário. Escolhe versão e quantidade e revisa o valor antes de confirmar. O lote comum exclui SS+ e eventos, que precisam ser escolhidos separadamente.

Todos os textos desse fluxo estão no editor, pesquisando /loja.

🧭 Equipe 17/19""",
    """🎧 <b>Música no Ecco-Mix</b>

Use /musica no privado para abrir os comandos. Last.fm gera artistas, músicas e scrobbles do mês; Spotify usa as reproduções disponibilizadas pelo login.

<blockquote>/lastfm usuario · /capsula AAAA-MM
/setspotify · /spotify AAAA-MM</blockquote>

Para minutos reais do Spotify, envie JSON/ZIP musical com /spotify AAAA-MM na legenda. O login pode ter cobertura parcial. Arquivos: até 19 MB; não alteram cartas, moedas ou mixes.

🧭 Equipe 18/19""",
    """🛠️ <b>Ativar e administrar música</b>

O guia ATIVAR-MUSICA.md explica Docker, Last.fm, Spotify e migração do banco antigo. Use /musicastatus para conferir o módulo e a presença das credenciais sem revelar os segredos.

<blockquote>O retorno Spotify usa /spotify/callback no domínio do Ecco-Mix.
Mesmo banco? Os perfis musicais antigos são reaproveitados.</blockquote>

/setnickname muda só a cápsula. /apagar pede confirmação e remove só dados musicais. A exclusão da conta pelo Studio também limpa esses vínculos. O menu /musica e sua página da /info estão no editor de textos.

🧭 Equipe 19/19""",
]

INFOADMIN_PAGES.extend([
    """🧭 <b>Conferir uma coleção</b>

<code>/conferir Genshin Impact</code>
Lista os nomes já cadastrados nessa coleção, com tags, IDs e tiers presentes e faltantes.

<code>/conferir Genshin Impact #Liyue</code>
Mostra somente cartas que já têm essa tag.

<code>/conferir Genshin Impact #Liyue | Zhongli, Xiao, Hu Tao</code>
Compara essa lista com o recorte do banco. Use <b>| antes dos nomes</b> e separe cada nome por <b>vírgula ou uma linha</b>; espaços fazem parte de nomes como Hu Tao.

‘Não cadastrado’ significa não encontrado nesse filtro: tire #Liyue para procurar também os nomes sem a tag. Use as setas ou Exportar lista.""",
    """⚡ <b>Cadastro e liberação em lote</b>

<code>/criar Teste, Project Sekai, 1 #VirtualSinger</code>
Inicia o cadastro contínuo pelo tier informado. Envie as fotos; o bot indica o próximo tier e seu ícone. Na legenda, + #LeoNeed personaliza só aquela versão.

<blockquote>/refazerfoto corrige a última mídia.
/cancelar encerra o fluxo.</blockquote>

<code>/liberar Zhongli, Xiao</code>
Mostra um arquivo com os caminhos encontrados antes da confirmação para desprivar os nomes. Essa ação não cadastra nem altera tags.""",
    """📊 <b>Análise da beta</b>

Studio → Análise da beta ou /beta 7 exporta um ZIP interno com resumo e registros do período. Aceita de 1 a 90 dias.

<blockquote>O superadmin usa /beta teste ID para excluir contas artificiais das médias; /beta normal ID desfaz.</blockquote>

O registro começa nesta versão: não reconstrói a origem do estoque antigo. O ranking segue o inventário; a Vitrine conta apenas obtenções pessoais em mixes. /vipbeta ID dias ativa somente testes de três rerolls por ciclo, sem pagamentos.""",
    """📣 <b>Revisar e publicar novidades</b>

/publicar cria uma prévia particular do artigo detalhado desta versão. O resumo curto fica só em /novidades e no aviso privado dos jogadores. Use Editar texto e envie a mensagem completa com a formatação e os emojis desejados. Revise a nova prévia e só então toque em Publicar no canal oficial.

<blockquote>O bot precisa ser administrador de @eccomixclub com permissão para postar. Nenhum post é enviado automaticamente ao canal.</blockquote>

/novidades e o aviso privado dos jogadores trazem só o resumo público. A atualização da equipe fica separada em /atualizacoes, com acesso ao /admininfo.""",
])

import re as _re
INFOADMIN_PAGES=[_re.sub(r'\n*🧭 Equipe \d+/\d+\s*$','',page).rstrip()+f'\n\n🧭 Equipe {i+1}/{len(INFOADMIN_PAGES)}' for i,page in enumerate(INFOADMIN_PAGES)]
