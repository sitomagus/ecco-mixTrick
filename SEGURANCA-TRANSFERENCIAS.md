# Transferências e mixes: proteção e observação

## Sessões e consistência

Uma sessão persistente ocupa os dois participantes desde a abertura válida de troca, doação ou revisão de Sintoniza. A chave primária de `negotiation_participants.user_id` impede duas sessões para a mesma pessoa. Ofertas passivas não ocupam sessão. `/cancelarnegociacao` funciona para qualquer participante, inclusive após reinício. A validade é de 15 minutos pelo relógio do banco; a próxima abertura limpa sessões vencidas. Uma confirmação vencida é sempre recusada, mesmo antes dessa limpeza.

Todos os caminhos de negociação adquirem primeiro o bloqueio consultivo do domínio, depois as contas em ordem crescente e então proposta/inventário. Esse bloqueio serializa transações de negociação curtas entre instâncias. Não há chamada ao Telegram durante a liquidação financeira. Débitos, créditos, eventos, recibos e encerramento pertencem ao mesmo commit; falhas revertem tudo. O estoque livre desconta reservas de ofertas. Propostas anteriores sem sessão não podem ser aceitas.

Não há reserva de estoque em rascunhos diretos: o estoque é reconferido ao aceitar. Gastá-lo em outra função pode impedir a troca, sem entregar apenas um lado. Cancelar ou expirar libera participantes, sem alterar o inventário.

## Mixes

`mix_panels` guarda o painel atual por pessoa. Abrir outro invalida o anterior, inclusive em outro chat. O painel vence em 15 minutos. A mesma transação bloqueia a conta, valida/consome o painel, grava o recibo, desconta saldo, adiciona cartas e registra progresso. Uma resposta perdida após commit não repete a operação; a coleção continua com as cartas recebidas. Eventos também usam recibo por painel, preservando sua seleção própria.

O trabalho financeiro do mix roda fora do laço assíncrono. O envio de mídia só começa após commit. A espera por rede não segura o saldo. `/mixar` aceita apenas categorias principais, com quantidade máxima de 100 por pedido. Privacidade e liberação do catálogo são preservadas. Atualizações simultâneas foram limitadas a 16, com timeout de espera por bloqueio de 5 segundos e por consulta de 15 segundos nas transações de negociação/mix.

O reset global limpa sessões e painéis além da economia; recibos antigos permanecem para invalidar confirmações antigas. A migração é automática na inicialização; nenhum reset de produção é necessário para ativar a proteção.

## Observação e destino

O grupo padrão autorizado é `-5316431616`; o bot precisa participar com permissão para enviar. `ADMIN_SECURITY_CHAT_ID` substitui o destino; vazio desativa o envio. `/seguranca`, exclusivo do superadmin, exporta os últimos 200 alertas e tenta entregar os pendentes. Mensagens são enviadas pelo bot depois da implantação, nunca pelo Telegram pessoal do proprietário.

Callbacks únicos são registrados antes da validação de dono. Dez cliques no mesmo botão em 3 segundos ou trinta em 10 segundos geram alerta, limitado a um alerta de frequência por pessoa a cada 30 segundos. Confirmações bloqueadas também geram alerta sem depender desse limiar, deduplicado por pessoa/operação/motivo. Incluem jogador, fluxo, botão, chat, mensagem, horário de São Paulo e contagens observadas. Tokens são substituídos por hashes.

A fila de alertas fica no banco. Falha de envio mantém pendência; enviar e cair antes de marcar como entregue pode repetir o alerta, sem repetir transferência. Cliques que não chegaram ao bot não podem ser contados. Não há acusação ou banimento automático. Logs ainda não possuem limpeza automática. Monitoramento não substitui as regras transacionais.

## Validação isolada

`tests/test_postgres_concurrency.py` usa PostgreSQL real em loopback e schema aleatório descartável. Só roda quando `ECCO_TEST_PG_DSN` é definido; rejeita hosts remotos. Exemplo em um servidor local exclusivo de testes:

    ECCO_TEST_PG_DSN=postgresql://postgres@127.0.0.1:55439/postgres
    python -m unittest discover -s tests -p test_postgres_concurrency.py -v

Cobre propostas cruzadas e de fluxos diferentes, replays de doação, aceite simultâneo dos dois lados, cancelamento concorrente, expiração com nova sessão, rollback após débito, lotes repetidos, autoclick de mix, categoria/privacidade, falha no envio depois do commit e rajada de callbacks registrada. Testes de interface cobrem menus antigos e seleção principal.

Executado localmente com PostgreSQL 18.7; sem contas, tokens ou dados de produção. Isso valida os cenários listados e não é promessa de ausência de qualquer falha. A conferência da versão implantada e da entrega de alertas no Telegram permanece uma etapa operacional.
