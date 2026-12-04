# Organização dos handlers

`bot.py` continua sendo o ponto de entrada: carrega as configurações, conecta o banco, mantém helpers compartilhados e registra os handlers do Telegram em `main()`.

Os fluxos do bot foram distribuídos assim:

- `player.py`: início, comandos, perfil, XP e casamento.
- `spins.py`: menus de giro, sorteios e ranking.
- `catalog.py`: catálogo, coleção, tags e ferramentas administrativas de tags.
- `tag_rules.py`: padrão independente por nome, exceções por ID e restauração; `carta_tags` guarda as tags efetivas usadas nas consultas públicas. `cartas.tags_personalizadas` protege exceções durante alterações em lote.
- `vitrine.py`: Vitrine automática do cativeiro e recompensas únicas por carta acumulada.
- `economy.py`: wishlist, loja, venda de cartas e consulta de carta.
- `trading.py`: inventário, trocas e doações.
- `card_studio.py`: cadastro e edição de cartas.
- `name_delete.py`: exclusão completa por nome, com lista paginada, prévia e confirmação vinculada ao administrador.
- `categories.py`: criação e edição de categorias e subcategorias.
- `text_editor.py`: editor de textos públicos e do Studio.
- `admin_studio.py`: painel Studio, equipe, permissões, banimentos, molduras e ações administrativas.
- `eventos.py` permanece na raiz e já contém o sistema de eventos.

Os módulos `handlers` não importam `bot.py`. No startup, `bot.py` liga os helpers compartilhados aos módulos com `bind_namespace`, reexporta as funções usadas pelos registros de comandos e callbacks e então inicia o bot. Ao adicionar um handler novo, coloque-o no módulo da funcionalidade correspondente e inclua o nome em `__all__` daquele módulo para que o registro principal consiga encontrá-lo.
