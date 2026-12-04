"""Páginas curtas do guia administrativo."""

INFOADMIN_PAGES = [
    """🎛️ <b>Seu ponto de partida</b>

Abra /studio para cadastrar e organizar o bot pelos botões. As setas mudam de página; os botões de retorno levam à área anterior.

<blockquote>🖥️ /console lista todos os comandos da equipe, em páginas curtas.
📖 /infoadmin ou /admininfo abre este guia.</blockquote>

Cada integrante vê as áreas permitidas para sua função. Ações restritas continuam exigindo permissão, mesmo por comando.

🧭 Equipe 1/15""",
    """🎴 <b>Cadastrar pelo Studio</b>

Use /addcarta ou <b>Nova carta</b>. Escolha categoria, subcategoria e, se necessário, sub-subcategoria; depois informe o nome e envie a imagem.

<blockquote><b>Cadastro automático:</b> cada imagem preenche o próximo tier livre do mesmo nome.
<b>Escolher tier:</b> permite cadastrar só a versão desejada.</blockquote>

O pedido mostra o tier e seu emoji. Nomes unitários pulam a escolha de tier. Digite /cancel para encerrar o cadastro contínuo.

🧭 Equipe 2/15""",
    """⚡ <b>Criar sem percorrer menus</b>

Responda à foto ou GIF com /criar. Para um nome existente, basta informar nome e tier:

<code>/criar Hatsune Miku, 2 #VirtualSinger</code>

Para um nome novo, inclua o caminho:

<code>/criar Angel, Música, EDM, 1 #UG</code>

<blockquote>Separe os campos por vírgulas. A sub-subcategoria é opcional, antes do tier. SS+ corresponde a 6.</blockquote>

Nomes existentes aceitam minúsculas e preservam a grafia cadastrada. Novos nomes ficam como você escreveu. O bot verifica tiers repetidos.

🧭 Equipe 3/15""",
    """↩️ <b>Corrigir a última foto</b>

Use /refazerfoto ou <b>Refazer foto anterior</b> para substituir a última imagem que você cadastrou ou editou. Cada editor tem sua própria última carta.

<blockquote>Se o automático já pediu Tier 2, você pode corrigir Tier 1 sem refazer o cadastro. Depois, o pedido de Tier 2 é retomado.</blockquote>

A carta mantém o ID e as cópias nos inventários. Digite /cancelar para desistir da substituição: a imagem anterior permanece e o fluxo continua de onde parou.

🧭 Equipe 4/15""",
    """🏷️ <b>Tags: padrão ou versão</b>

Um nome pode ter até <b>3 tags padrão</b>. Elas agrupam cartas sem mudar categoria ou subcategoria.

<blockquote>Sem tags no /criar: a carta acompanha o padrão do nome.
Com #tags: substitui a lista inteira apenas dessa versão.
Nome novo: as primeiras tags definem o padrão inicial.</blockquote>

No cadastro por botões, envie #tags na legenda da imagem. No automático, elas continuam nas próximas fotos do mesmo nome até encerrar ou mudar de nome.

🧭 Equipe 5/15""",
    """📋 <b>Tags em vários nomes</b>

Separe os nomes por vírgulas e escreva de uma a três #tags:

<code>/tags definir Kuru, Angel, Lucy Bedroque #UG #Duo</code>

<blockquote><b>definir</b> substitui o padrão desses nomes.
<b>adicionar</b> acrescenta tags e preserva as outras.
<b>remover</b> retira só as tags informadas.</blockquote>

Exemplo: <code>/tags adicionar Kuru, Angel #Duo</code>. Se algum nome não existir ou exceder três tags, a operação inteira é cancelada. Versões personalizadas preservam suas próprias tags.

🧭 Equipe 6/15""",
    """♻️ <b>Restaurar tags padrão</b>

No /editcarta, <b>Editar tags</b> altera só o ID selecionado. Envie <code>limpar</code> para deixá-lo sem tags.

Para voltar ao padrão do nome, use <b>♻️ Tags padrão</b> ou informe vários IDs de uma vez:

<code>/tags restaurar 685, 687</code>

<blockquote>As versões restauradas voltam a acompanhar mudanças futuras do padrão. As demais versões personalizadas continuam como estão.</blockquote>

/tag, /col e a visualização da carta usam as tags efetivas de cada versão.

🧭 Equipe 7/15""",
    """💎 <b>Tiers por conjunto ou nome</b>

Abra <b>Configurar tiers</b> nas categorias ou <b>Regra de tiers deste nome</b> no editor da carta.

<blockquote>A regra mais específica prevalece:
categoria → subcategoria → sub-subcategoria → nome.</blockquote>

Um jogo pode ser unitário e a Miku ter tiers liberados só naquele caminho. Ao tornar um conjunto unitário, escolha aplicar aos nomes existentes ou apenas aos próximos. Para existentes, o bot mantém Tier 1 e exclui Tier 2 a SS+, após confirmação.

🧭 Equipe 8/15""",
    """📋 <b>Conversão com pendências</b>

Se faltar Tier 1 em algum nome, o bot lista as pendências e impede concluir a conversão para unitário.

Toque em <b>Cadastrar pendentes agora</b>. Cada pedido mostra nome, caminho, Tier 1 e seu emoji; após enviar a imagem, o bot passa ao próximo nome automaticamente.

<blockquote>Nenhuma versão é apagada durante esse cadastro. Com tudo pronto, o bot explica novamente o efeito e pede uma nova confirmação.</blockquote>

A exclusão inclui as cópias dos tiers removidos nos inventários.

🧭 Equipe 9/15""",
    """🗂️ <b>Organizar e excluir cartas</b>

Use /categorias para gerenciar os caminhos e /editcarta para buscar uma carta por nome ou ID. <b>Mover artista</b>, no Studio, transfere o conjunto sem recadastrar imagens.

<blockquote>/delcarta ID exclui apenas aquela versão.
/delnome Nome completo mostra a prévia para excluir todas as versões daquele nome, incluindo eventos.</blockquote>

A exclusão de nome exige confirmação e remove os dados associados às cartas, incluindo cópias, wishlist e curtidas. Não pode ser desfeita pelo bot.

🧭 Equipe 10/15""",
    """📝 <b>Textos e molduras</b>

Abra /textos para buscar mensagens por comando ou assunto e editar o texto ou a mídia. Envie formatação e emojis Premium diretamente pelo Telegram. O painel permite alternar a versão Premium/básica e revisar a básica.

<blockquote>/molduras mostra as molduras salvas.
Responda a um PNG como arquivo com /moldura tier.
/remmoldura tier remove a moldura.</blockquote>

Use 1 a 5 para os tiers comuns e 6 para SS+. As imagens originais são preservadas.

🧭 Equipe 11/15""",
    """🎉 <b>Eventos</b>

Abra <b>Eventos</b> no Studio ou use /evento. Cada evento usa as categorias e subcategorias do catálogo normal, com suas próprias cartas e moldura.

<blockquote>/addcarta-nomedoevento abre o cadastro pelo slug. Também aceita /addcarta_slug.</blockquote>

No menu, configure agenda, ativação manual, mixes de presente, texto e mídia. O modo de teste é exclusivo da equipe autorizada. Cartas de evento mantêm sua identificação própria e suas molduras após o encerramento.

🧭 Equipe 12/15""",
    """👥 <b>Equipe e acesso</b>

Use /veradms para consultar integrantes e permissões. Superadmins gerenciam cargos pelo painel <b>Ver administradores</b>; /addadm, /addeditor e /remadm são os atalhos.

<blockquote>Admins têm acesso administrativo; editores e funções parciais usam as permissões recebidas. Só superadmins delegam cargos e permissões.</blockquote>

O Studio inclui busca e botões para banir ou desbanir. Banir bloqueia o uso do bot. Comandos administrativos ficam silenciosos para usuários comuns.

🧭 Equipe 13/15""",
    """🎲 <b>Mixes e inventários</b>

Use /darmixes respondendo a alguém, ou informe o destino e a quantidade:

<code>/darmixes @usuario 50</code>

O destino também pode ser ID ou apelido. Há botões de quantidades e opção de digitar. /dargiros é um alias.

<blockquote>Os mixes diários são repostos à meia-noite de São Paulo e acumulam.</blockquote>

/deleteall zera os inventários de todos e exige confirmação de superadmin. Essa ação é diferente de excluir uma conta individual.

🧭 Equipe 14/15""",
    """🧹 <b>Excluir uma conta de teste</b>

Só superadmins veem <b>Excluir conta de usuário</b> na área de equipe do Studio. Busque por apelido, @ ou ID e revise a conta antes de confirmar.

<blockquote>Remove cadastro, apelido, inventário, saldo, mixes, perfil, wishlist, curtidas, marcos e vínculos sociais da pessoa. O apelido fica livre.</blockquote>

Integrantes com cargo ativo não podem ser excluídos. Remova o cargo primeiro. As cartas, categorias, textos e outras contribuições que a pessoa criou permanecem no bot.

🧭 Equipe 15/15""",
]
