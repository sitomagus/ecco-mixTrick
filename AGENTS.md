# Atualizações da equipe

Ao concluir mudanças funcionais neste repositório, preparar as notas em `updates.json` antes do commit e fazer commit e push, conforme preferência do proprietário.

- O modelo aprovado usa páginas curtas por assunto, em português, emojis da temática Ecco-Mix, títulos em negrito, citações HTML do Telegram e exemplos de comandos. Cerca de 400–750 caracteres por página. A navegação é adicionada pelo bot.
- Toda página de aviso deve começar com **Atualização do dia · DD/MM/AAAA**. Registrar a data editorial em `date` (AAAA-MM-DD), usando o dia de São Paulo; o bot acrescenta o cabeçalho automaticamente.
- Logo abaixo de **Atualização do dia**, recomendar sempre **📖 Guia da equipe: /admininfo**, em todas as páginas e em cada novo aviso, inclusive várias atualizações no mesmo dia. Ao publicar, entregar o novo aviso e remover o anterior rastreado; a data igual nunca impede a substituição.
- Agrupar páginas por assuntos relacionados, com subtítulos e exemplos curtos. Ao refazer um aviso, criar novo ID e indicar os IDs substituídos em `supersedes`, para não duplicar o conteúdo no histórico. O novo envio substitui as mensagens anteriores rastreadas.
- Explicar adições, melhorias e correções com efeito para usuários, admins e editores. Não publicar segredos, IDs privados ou detalhes internos sem utilidade para a equipe.
- Acrescentar uma entrada em `releases` com `id` curto e único, `notify: true` e `pages`. Preservar entradas antigas para os botões de avisos já enviados continuarem funcionando.
- Nunca alterar o ID de uma atualização já publicada nem reutilizá-lo em outra mudança. A última entrada representa a atualização atual.
- Se o proprietário disser para não notificar, usar uma nova entrada com `notify: false`. Implementar e enviar normalmente. Não reenviar notas antigas no lugar dela.
- O envio acontece pelo bot, no privado da equipe, após a inicialização da versão no servidor. Não mandar mensagens pelo Telegram do proprietário.
- Confirmar no resultado o commit enviado e distinguir verificações locais de validação no Telegram/Render.
- Primeiro discutir e alinhar novas ideias com o proprietário; implementar quando ele autorizar.
- Nos avisos paginados, mostrar a atualização mais nova primeiro, seguida das anteriores. Registrar o ID de cada aviso enviado e tentar remover o anterior após entregar o novo. O Telegram pode impedir apagar avisos antigos; avisos legados sem ID salvo não podem ser localizados pela API do bot.

# Envio ao GitHub

- Fazer commits automaticamente ao concluir os ajustes autorizados.
- Para push, usar somente comando ou conector apropriado. Não controlar GitHub Desktop, navegador ou outra interface do computador para enviar commits. Se o envio por comando falhar, deixar o commit pronto e informar o impedimento.
