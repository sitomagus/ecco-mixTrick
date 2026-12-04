# Ativação e conferência da beta

O banco é preparado automaticamente na inicialização. A imagem estática oficial fica em `assets/vitrine.png`. Guarde o serviço antigo até validar a versão nova; nada nesta mudança cobra dinheiro.

## Render e imagens

O Dockerfile instala Chromium e FFmpeg. Use esse Dockerfile no serviço Render, sem trocar as credenciais existentes. Fora do Docker, instale as dependências de `requirements.txt`. A loja usa o FFmpeg do sistema ou o executável incluído em imageio-ffmpeg; as cápsulas musicais exigem também `python -m playwright install chromium`. `MUSIC_ENABLED=false` desliga conexões musicais, mas não impede o renderizador da loja de funcionar.

`/semanal` gera a imagem pessoal compondo o fundo e o selo oficiais, derivados de `assets/templates/weekly.html`. O HTML mantém o contrato `renderEcco(data)` do Ecco-Music para editar e regenerar o desenho. O banco guarda ofertas e compras, não uma imagem por usuário. Reabrir o comando reapresenta a mesma seleção; uma compra marca OUT. GIFs/vídeos usam uma prévia estática. Se a mídia foi apagada no Telegram, o espaço é identificado como prévia indisponível, sem alterar a oferta.

O template completo da Vitrine está em `assets/templates/vitrine.html`; altere apenas `assets/templates/vitrine.json` para mudar os textos e valores e regenere:

    python tools/render_vitrine.py

No Windows é possível indicar o Edge com `--browser "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"`. O HTML também pode ser aberto diretamente para conferir o desenho. O PNG oficial só muda quando o gerador for executado.

## Comandos para conferir no Telegram

- `/semanal`: cinco espaços pessoais, até cinco compras por semana; catálogo pequeno pode produzir menos ofertas. Reabre sem sortear novamente.
- `/semanal pagar 699x2, 700`: entrega IDs escolhidos, conforme o tier e a quantidade da oferta selecionada. Sempre há confirmação.
- `/trocar @pessoa, 699x2 - 700`: proposta de lotes equivalentes; destinatário aceita ou recusa no privado. O fluxo antigo por botões continua disponível para 1:1 equivalente.
- `/oferecer 699 3 #Liyue`: reserva três cópias; aceita cartas com a tag indicada. Sem tag, aceita qualquer coleção, respeitando equivalência.
- `/sintoniza 699`, `/sintoniza cancelar 14`, `/sintoniza 14, 700x2 - 699`: localizar, cancelar anúncio próprio ou cumprir condições de outro lojista. Em `/sintoniza`, esquerda é o que você entrega e direita o que recebe.
- `/conferir Genshin #Liyue | Zhongli, Xiao, Hu Tao`: compara o recorte com a lista. ‘Não cadastrado’ também pode significar que a tag ainda não foi atribuída. Sem `| nomes`, lista tudo no recorte, por caminho e tags, com exportação.
- `/liberar Zhongli, Xiao`: arquivo de revisão com todos os caminhos encontrados e confirmação para desprivar o lote.
- `/criar Teste, Project Sekai, 1 #VirtualSinger`: inicia o cadastro sequencial; a próxima foto aceita `+ #LeoNeed`. `/refazerfoto` corrige a última mídia; `/cancelar` encerra.
- `/beta 7`: relatório interno ZIP, com resumo e eventos. `/beta teste ID` e `/beta normal ID` classificam contas artificiais; só superadmin.
- `/vipbeta ID 30`: só superadmin; teste sem cobrança. Três rerolls por ciclo, apenas nos espaços não comprados, sem melhorar drops nem repor compras OUT. Reativar antes do vencimento não repõe rerolls. A concessão para pessoa precisa de conta cadastrada.

## Avisos e canal

A atualização da equipe usa apenas as mudanças desta versão, começa com Atualização do dia e recomenda `/admininfo`. Nesta versão, a exceção pedida pelo proprietário preserva o aviso anterior.

O bot precisa ser admin de `@eccomixclub`, autorizado a postar. `/publicar` cria uma prévia no chat do admin: Edite texto → envie o texto completo com formatação/emojis → revise a nova prévia → Publicar. Só esse botão envia ao canal. Uma prévia antiga não publica uma revisão nova. Falha incerta de rede deixa o envio em verificação: confira o canal antes de criar outro rascunho, para evitar duplicatas.

Jogadores recebem um resumo público uma vez por versão quando usam um comando no privado; `/novidades` permite reler. O resumo remete ao canal e não divulga as probabilidades internas. Menus em grupos registram o dono; menus legados sem dono pedem para reabrir o comando. Propostas validam o destinatário, que pode responder.

## Regras e transição

Regras versionadas em `handlers/beta_rules.py`. Mixes comuns sorteiam tier e depois ID; SS+ tem chance de 0,1% quando elegível. Tiers comuns: pesos 48/27/15/7/3, ajustados aos tiers disponíveis. SS+ não é garantido em conjuntos sem comuns. Eventos preservam seu sorteio próprio. Cartas privadas ficam fora da seleção semanal. Os valores de venda e preço de 60 EC por mix permanecem na loja de conversão.

Vitrine: contam somente obtenções em mixes registradas a partir desta versão. Não se presume que o inventário antigo veio de mixes. Prêmios já resgatados não se repetem. Vender ou transferir não apaga o progresso; recebimentos por loja, troca e doação entram normalmente no inventário/ranking, sem conceder bônus da Vitrine.

O relatório exclui contas marcadas como teste e inclui versão da regra, entradas/saídas de moedas e mixes, tiers obtidos, compras, rerolls, transferências e interesse em wishlist. O tempo de espera é parcial, apenas para interesses e drops observados no período. Nunca representa um histórico anterior à instrumentação.

Cobrança de VIP, pacotes de mixes pagos e preços em dinheiro continuam pendentes. Esta versão não os anuncia como disponíveis. A ativação musical continua documentada em `ATIVAR-MUSICA.md`.


## Correções de abertura e reset completo

`/semanal` usa os assets oficiais `assets/weekly-background.png` e `assets/weekly-out.png`, gerados pelo HTML/Canvas, para compor as ofertas sem inicializar um navegador por abertura. Nenhuma compra é refeita por falha de imagem. Seleções vazias podem ser geradas quando o catálogo ganhar cartas elegíveis.

A Vitrine lista o inventário que atingiu os cortes, inclusive estoque antigo e adquirido por troca. O bônus continua dependendo exclusivamente do histórico pessoal em mixes; essa exibição não cria recompensas.

`/deleteall` agora pede confirmação temporária e zera a economia de todos: inventários, mixes, EccoCoins, XP, wishlist/curtidas, conquistas, ofertas, VIP de teste e negociações. Os rankings que derivam de inventário/XP zeram junto. Mantém catálogo, contas, apelidos, cargos e vínculos musicais. O registro de reposição fica no dia atual, impedindo receber mixes imediatamente ao consultar; a reposição retorna no próximo dia. Registros contábeis e comprovantes de bônus de eventos já entregues são mantidos para auditoria e para impedir reentrega automática. O código deste reset não deve ser executado em produção para testar a implementação.

O campo `public_article` de cada release é o texto detalhado para `/publicar`; `public_summary` é somente o aviso curto do jogador. A aprovação no botão continua obrigatória.


## Loja compacta e prévias atuais

O painel usa os emojis Premium dos tiers com reserva colorida, cinco botões numéricos na mesma linha e citação curta. Preços e pagamento aparecem ao selecionar uma oferta. Atualizar ou reabrir consulta os arquivos atuais dos IDs sorteados sem renovar as ofertas.

A composição reaproveita o fundo e o selo oficiais gerados pelo HTML/Canvas, sem precisar abrir Chromium por visita. O cache de mídia usa arquivo/tipo como chave, até 96 prévias; o cache de composição guarda até 16 imagens. Falhas não ficam no cache de mídia. Arquivo novo e mudanças em OUT geram uma composição nova.

GIFs verdadeiros usam o primeiro frame. MP4s do Telegram são lidos por arquivo temporário, permitindo buscar o índice de vídeo no final. O FFmpeg do sistema tem preferência; `imageio-ffmpeg` fornece o executável quando ausente, inclusive fora do Docker. A primeira abertura ainda depende da conexão com o Telegram; as seguintes reaproveitam o processamento.
