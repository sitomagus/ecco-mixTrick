# Guia de arquitetura do Ecco-Mix Trick

Este documento explica o repositório para outra pessoa ou IA continuar o desenvolvimento com segurança. O Ecco-Mix Trick é um bot de cartas para Telegram escrito em Python, usando `python-telegram-bot` e PostgreSQL. O ponto de entrada é `bot.py`; os módulos em `handlers/` concentram as funcionalidades.

## Regra principal

Qualquer operação que altere inventário, moedas, giros, compras, trocas ou doações precisa ser atômica: validar, bloquear as contas, retirar, creditar, registrar o evento e confirmar tudo na mesma transação. Não faça chamadas ao Telegram enquanto uma transação financeira estiver aberta. Faça o commit primeiro e envie a resposta depois.

Nunca use banco, token ou conta de produção em testes. Use PostgreSQL local ou schema temporário. Não use `git reset --hard` para apagar alterações sem autorização.

## Inicialização e fluxo de updates

`bot.py` carrega ambiente, pool PostgreSQL, configurações, textos e helpers. `handlers/beta_store.py` cria tabelas auxiliares e migrações idempotentes no startup. Depois, os módulos recebem helpers de `bot.py` por `bind_namespace` ou `beta_common.configure`.

O aplicativo processa até 16 updates concorrentes. Callbacks precisam validar dono do painel e estado no banco: o usuário pode clicar várias vezes, abrir dois painéis ou responder depois de uma queda de internet.

```text
Telegram update -> observação de segurança -> dono/painel -> handler
-> transação PostgreSQL -> commit -> resposta Telegram
```

## Arquivos da raiz

- `bot.py`: ponto de entrada, pool, textos, helpers e registro dos handlers. Evite colocar funcionalidade nova diretamente nele.
- `eventos.py`: eventos, molduras, presentes e mídia de evento. Eventos possuem regras próprias.
- `updates.json`: histórico de avisos. Use ID novo, preserve entradas anteriores e mantenha `public_summary` separado de `public_article`.
- `AGENTS.md`: regras de manutenção e commits.
- `Dockerfile`: Python 3.12, FFmpeg, dependências e Chromium Playwright.
- `requirements.txt`: Telegram, PostgreSQL, Pillow, Playwright, mídia e timezone.
- `BETA-LOJA-STUDIO.md`: loja, renderização e Studio.
- `ATIVAR-MUSICA.md`: ativação do subsistema musical.
- `SEGURANCA-TRANSFERENCIAS.md`: invariantes e testes de segurança.

## Módulos `handlers/`

### Usuário, catálogo e economia

- `player.py`: `/start`, perfil, XP, apelido e casamento.
- `spins.py`: `/mixar`, categorias, sorteio, consumo de giros e ranking.
- `economy.py`: wishlist, venda, consulta de carta e inventário.
- `catalog.py`: `/colecao`, `/col`, tags e navegação da coleção.
- `categories.py`: categorias e subcategorias.
- `tag_rules.py`: tags efetivas e exceções por ID.
- `emoji_rules.py`, `emoji_admin.py`: emojis de tiers.
- `vitrine.py`: marcos obtidos em mixes e prêmios únicos.
- `tier_rules.py`: resolução de tier por caminho, nome e evento.

### Administração e Studio

- `card_studio.py`: cadastro e edição de cartas, incluindo `/criar`.
- `studio_check.py`: `/conferir`, comparação de nomes e ausências.
- `studio_tiers.py`: configuração e conversão de tiers.
- `admin_studio.py`: equipe, permissões, molduras e ações administrativas.
- `admin_access.py`: comandos administrativos.
- `admin_guide.py`: páginas do `/admininfo`.
- `admin_updates.py`: avisos privados da equipe.
- `public_updates.py`: rascunho, revisão, edição e publicação pública.
- `public_menu.py`: `/comandos`.
- `text_editor.py`: edição de textos públicos e do Studio.
- `name_delete.py`, `account_reset.py`, `economy_reset.py`: exclusões e resets. O reset global também invalida sessões e painéis.

### Transferências e segurança

- `trading.py`: troca e doação pelo fluxo legado de botões.
- `beta_market.py`: lotes, Sintoniza, ofertas e confirmações.
- `beta_rules.py`: parser de IDs, equivalência e regras econômicas.
- `beta_common.py`: transações, bloqueio ordenado de usuários, catálogo, inventário e transferências.
- `beta_store.py`: ledger `beta_events`, obtenções, ofertas semanais e schema beta.
- `negotiations.py`: sessão persistente; uma negociação ativa por participante, expiração em 15 minutos e `/cancelarnegociacao`.
- `transfer_safety.py`: recibos idempotentes, doação/troca atômica e alertas de tentativa bloqueada.
- `mix_safety.py`: painel de mix atual por usuário; abrir outro invalida o anterior.
- `security_log.py`: callbacks, limiares de clique, alertas e entrega no grupo administrativo.
- `button_guard.py`: registra o dono dos painéis e bloqueia cliques de terceiros.

### Loja, semanal e mídia

- `shop.py`, `shop_rules.py`: loja e venda.
- `weekly.py`: seleção semanal, confirmação e compra.
- `weekly_render.py`: imagem da seleção semanal.
- `vitrine.py`: imagem e dados da Vitrine.
- `redo_photo.py`, `editor_media.py`: substituição e recebimento de mídia.

### Música

`music/core.py`, `music/data.py`, `music/runtime.py` e `music/Aqua.html` formam o subsistema musical. Ele é integrado pelo `bot.py`; falhas de serviços externos não podem deixar uma transação de cartas aberta.

## Banco e transações

`get_db()` fornece uma conexão do pool. `beta_common.tx()` abre cursor, faz commit no sucesso e rollback em exceções.

Tabelas importantes: `usuarios` (conta, giros, moedas), `cartas` e hierarquia de categorias, `inventario`, `trocas`, `beta_trades`, `beta_market`, `beta_obtencoes`, `beta_events`, `weekly_sets`, `public_drafts`, `transfer_receipts`, `negotiation_sessions`, `negotiation_participants`, `mix_panels`, `security_clicks` e `security_alerts`.

Schemas ficam em `beta_store.py`, `security_log.py`, `transfer_safety.py`, `negotiations.py` e `mix_safety.py`. Use `CREATE TABLE IF NOT EXISTS`, `ALTER TABLE ... IF NOT EXISTS` e índices idempotentes. Nunca faça migração destrutiva automaticamente.

## Proteções contra clonagem

O inventário é conferido dentro da transação. Contas são bloqueadas em ordem numérica para reduzir deadlocks. Em uma troca, ambos os débitos acontecem antes dos créditos. Falhas revertem estoque, recibos, eventos e sessão.

Callbacks financeiros usam chaves idempotentes. Repetição, autoclick, update reenviado, resposta atrasada ou confirmação antiga não pode gerar outra carta. `negotiation_sessions` ocupa os dois participantes; anúncio passivo não ocupa sessão até abrir uma troca. `mix_panels` garante que somente o painel mais recente execute.

`security_log.py` observa callbacks antes do fluxo de negócio. Dez cliques no mesmo botão em 3 segundos ou 30 cliques em 10 segundos geram alerta. Tentativas bloqueadas também podem gerar alerta. Isso é sinal de revisão, não banimento automático.

O destino padrão é `-5316431616`; `ADMIN_SECURITY_CHAT_ID` pode substituir. O bot precisa ser administrador com permissão para ler e enviar mensagens. Os alertas são enviados automaticamente como mensagens legíveis. `/seguranca` exibe registros legíveis para superadmins.

## Como testar

```powershell
$env:PYTHONPATH='C:\caminho\para\work\test-deps'
$env:PYTHONDONTWRITEBYTECODE='1'
python -m unittest discover -s tests -q
```

`tests/test_postgres_concurrency.py` só roda com `ECCO_TEST_PG_DSN` apontando para PostgreSQL local. Ele rejeita hosts remotos, cria schema descartável e testa sessões cruzadas, aceite simultâneo, cancelamento, expiração, rollback, autoclick, painel antigo, Sintoniza e alertas. Nunca use o banco de produção nessa variável.

Use `AsyncMock` para Telegram. Para cada fluxo financeiro, teste repetição, falha depois do débito e concorrência. Não rode o processo principal do bot durante testes de unidade.

## Como adicionar uma funcionalidade

1. Escolha o módulo do domínio e não importe `bot.py` de dentro de `handlers/`.
2. Se alterar dinheiro, giros, inventário ou cartas, desenhe a transação antes da interface.
3. Valide dono, sessão, estado e estoque no banco.
4. Não aguarde Telegram dentro da transação.
5. Registre comando/callback no local correto e atualize `/comandos` ou `/admininfo` quando necessário.
6. Atualize `updates.json` com ID novo sem apagar avisos anteriores.
7. Rode a suíte completa e os testes PostgreSQL locais para mudanças concorrentes.
8. Faça commit claro; não faça deploy ou push sem autorização operacional.

## Prompt para outra IA

> Você está trabalhando no repositório Ecco-Mix Trick. Leia `AGENTS.md` e `GUIA-ARQUITETURA-ECCO-MIX.md` antes de editar. Preserve avisos antigos em `updates.json`. Não use produção em testes. Não altere saldo, inventário, giros, trocas, doações ou compras fora de uma transação PostgreSQL. Toda confirmação deve ser idempotente e validar dono, sessão e estado no banco. Não faça chamadas ao Telegram dentro da transação financeira. Rode `python -m unittest discover -s tests -q` e os testes PostgreSQL locais quando houver concorrência. Explique arquivos alterados e testes antes do commit.
