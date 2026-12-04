# Transferências: mapa de riscos e observação

Este commit implementa observação de cliques, não a reestruturação transacional das transferências. Muitos cliques não demonstram clonagem. Não há banimento automático.

## Alertas

O destino padrão autorizado é `-5316431616`. Inclua o bot nesse grupo com permissão para enviar mensagens. `ADMIN_SECURITY_CHAT_ID` pode substituir o destino; um valor vazio desativa o envio. Sem destino, os alertas permanecem no banco. `/seguranca`, exclusivo de superadmin, exporta os últimos 200 alertas e tenta entregar os pendentes. Um novo alerta também tenta entregar até 20 pendentes. Não existe envio ao Telegram antes da configuração do destino.

São contados callbacks únicos recebidos: 10 no mesmo botão/mensagem em 3 segundos, ou 30 em qualquer botão em 10 segundos. O jogador pode gerar no máximo um alerta a cada 30 segundos. Os demais cliques continuam registrados, inclusive os de outros fluxos. O registro precede os bloqueios de permissão/dono. Reentrega do mesmo callback ID não aumenta a contagem. Não é possível observar toques que não chegaram ao Telegram/bot.

O alerta inclui ID e username, fluxo, ação, rótulo do botão, chat/mensagem, horário de São Paulo e contagem. Tokens de confirmação são substituídos por referência hash. O resultado financeiro não é inferido desses cliques. O banco de alertas deve permanecer restrito à equipe. Não encaminhar esses arquivos ao canal público.

O envio usa fila persistente. Falha de envio mantém o alerta pendente. Uma queda após enviar e antes de registrar a confirmação pode repetir o alerta: isso não repete uma transferência. No momento, não há atualização contínua de uma mensagem de alerta já enviada nem contagem de cliques feitos em comandos de texto.

## Cenários a bloquear na próxima etapa transacional

| Cenário | Invariante necessária |
|---|---|
| Aceites simultâneos de ambos ou de aparelhos diferentes | Destinatário validado; transição pendente→concluída única no banco |
| Repetição da doação após resposta perdida | Chave persistente de operação; uma retirada/entrega por operação |
| Aceitar versus cancelar/expirar | Uma única decisão final sob bloqueio |
| Duas propostas cruzadas | Ordem consistente de bloqueios; uma negociação por participante |
| Doar, vender, trocar ou comprar usando o mesmo estoque | Reservas compartilhadas e saldo livre validado no commit |
| Receber e imediatamente usar cartas da própria troca | Conferir ambos os estoques antes de creditar qualquer lado |
| Falha entre retirada e entrega | Uma transação indivisível com rollback |
| Banco concluiu, Telegram falhou | Reapresentar o resultado persistido; nunca repetir a transferência |
| Reinício e múltiplos processos | Estado, unicidade e reservas persistentes; memória não é autoridade |
| Botões antigos, parâmetros alterados, outro usuário | Vincular operação/dono/destinatário e revalidar tudo no servidor |
| ID apagado, tier/tag alterados ou conta excluída | Revalidar condições e encerrar sem transferência parcial |
| Quantidades negativas, zero, enormes, repetição do mesmo ID | Normalização, limites e quantidade positiva antes de movimentar |
| Reset da economia concorrente | Invalidar operações antigas e preservar consistência do reset |
| Inundação para prejudicar o monitoramento | Retenção/limpeza, limites de fila e capacidade precisam de política própria |

Os casos exigem testes concorrentes contra PostgreSQL real, incluindo dois processos e falhas injetadas antes/depois do commit. Testes apenas com SQLite ou respostas simuladas não comprovam exclusão mútua em produção. A monitoração não substitui essas garantias. Os registros ainda não possuem limpeza automática; definir retenção antes de operação prolongada.


## Recibos de confirmação implementados

Doações usam chave persistente composta por tipo, remetente, chat e mensagem de confirmação. Quantidades diferentes no mesmo painel compartilham a chave. O recibo é inserido antes da retirada e confirmado junto com a entrega. Falhas revertem o recibo e os saldos; respostas do Telegram ocorrem após o commit. Sintoniza usa a mesma estratégia por mensagem de revisão. Recebimentos não podem financiar o pagamento da própria operação: o estoque original é verificado antes dos créditos.

Trocas diretas/beta continuam com validação do destinatário e estado sob bloqueio da proposta. Ações desconhecidas são recusadas. Painéis de doação antigos são recusados por mensagem. Tentativas bloqueadas especificadas nas notas geram alertas sem limiar de frequência.

Os testes de recibos cobrem replays paralelos e rollback em um banco SQLite isolado. Isso não substitui validação concorrente contra PostgreSQL real. Ainda pendentes: uma negociação ativa por ambos os participantes, reservas duráveis de propostas diretas, expiração/cancelamento unificados e auditoria dos caminhos de eventos. Não há garantia de cobertura de todas as formas de abuso.
