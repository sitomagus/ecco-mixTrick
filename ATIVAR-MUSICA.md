# Ativar as cápsulas musicais no Ecco-Mix

As funções do Ecco-Music agora usam o mesmo bot e serviço HTTP do Ecco-Mix. Não precisa do token do Ecco-Music. O jogo conserva `/start`, `/ajuda`, cadastro, coleção e Studio.

## 1. Publicação no Render

O projeto inclui um `Dockerfile` que instala Python, dependências e Chromium. Publique usando runtime **Docker**, health check `/` e deixe o Docker executar `python bot.py`. O servidor lê `PORT` fornecida pelo Render.

Se o serviço atual executa Python nativo e não permite trocar o runtime, prepare um novo Web Service Docker para este repositório, com o **mesmo banco e token do Ecco-Mix**. Ao fazer a troca, deixe apenas um serviço Ecco-Mix ativo para evitar que os dois registrem o mesmo webhook.

Mantenha as variáveis atuais do jogo, inclusive `BOT_TOKEN`, `DATABASE_URL`, `SUPER_ADMIN_IDS` e `WEBHOOK_URL`. Esta última deve ser a URL pública HTTPS do serviço Ecco-Mix, sem `/webhook` e sem barra final.

Acrescente no painel de Environment do Render, sem colocar valores secretos no GitHub:

| Variável | Valor necessário |
|---|---|
| `MUSIC_ENABLED` | `true` (padrão). Use `false` para desligar apenas a área musical. |
| `LASTFM_API_KEY` | Sua chave da API Last.fm. |
| `SPOTIFY_CLIENT_ID` | Client ID do aplicativo Spotify. |
| `SPOTIFY_CLIENT_SECRET` | Client Secret desse aplicativo. |

Importar um JSON/ZIP Spotify não exige credenciais Spotify; conectar pelo login exige Client ID e Secret. Nenhuma dessas funções altera o saldo ou concede cartas/mixes.

## 2. Spotify

No [Spotify Dashboard](https://developer.spotify.com/dashboard), reutilize o aplicativo antigo se quiser preservar as autorizações. Cadastre como Redirect URI **exatamente**:

```text
https://SEU-ECCO-MIX.onrender.com/spotify/callback
```

Substitua pelo domínio real que está em `WEBHOOK_URL`. O bot solicita apenas `user-read-recently-played`. As exigências de acesso e usuários de teste dependem do modo e das regras vigentes do aplicativo no Spotify Dashboard.

No privado do Ecco-Mix, conclua `/start` e depois envie `/setspotify`. O link é pessoal, de uso único e vale por dez minutos. Depois use `/spotify` ou `/spotify AAAA-MM`.

**O login não garante o histórico completo de um mês.** A API retorna reproduções disponíveis; a cápsula identifica cobertura parcial e não inventa minutos. Para minutos reais, envie o histórico exportado.

Referências: [OAuth](https://developer.spotify.com/documentation/web-api/tutorials/code-flow), [reproduções recentes](https://developer.spotify.com/documentation/web-api/reference/get-recently-played).

## 3. Last.fm e arquivos

1. Crie/reutilize sua [chave Last.fm](https://www.last.fm/api/account/create) e configure `LASTFM_API_KEY`.
2. No bot, envie `/lastfm seu_usuario`.
3. Use `/capsula` para o mês anterior ou `/capsula AAAA-MM` para escolher o mês. A contagem é de scrobbles.
4. Para Spotify exportado, envie o JSON musical ou ZIP com a legenda `/spotify AAAA-MM`. Aceita os formatos StreamingHistory e Streaming_History_Audio; até 19 MB enviados e 80 MB descompactados.

O nome padrão da cápsula é seu apelido no Ecco-Mix. `/setnickname outro nome` personaliza **só a cápsula**, sem mudar o apelido permanente do jogo. `/musica` mostra todas as instruções.

## 4. Perfis do bot antigo

Se os dois bots usam o mesmo `DATABASE_URL`, a tabela `ecco_music_perfis` já é reutilizada; não é necessário importar nada.

Se usam bancos diferentes, configure temporariamente `MUSIC_LEGACY_DATABASE_URL` no Ecco-Mix com a conexão do banco antigo. No próximo início, os perfis são copiados numa transação, sem apagar o banco antigo nem sobrescrever perfis já existentes. A importação fica marcada para não recriar perfis apagados em futuros reinícios. Remova a variável depois da migração bem-sucedida.

Para preservar o login Spotify, mantenha o mesmo Client ID e Client Secret antigos. Se trocou o Secret ou não consegue reutilizar o aplicativo, cada jogador reconecta em `/setspotify`. Arquivos e mensagens que estavam no chat do Ecco-Music não são transferidos pelo Telegram; o usuário pode reenviar o arquivo ao Ecco-Mix.

**Desligue o serviço Ecco-Music antigo somente depois de testar os caminhos abaixo.** Não apague o banco antigo antes de conferir a migração.

## 5. Conferência

- Admin: `/musicastatus` mostra se o módulo e as credenciais estão disponíveis, sem revelar os valores.
- Público: `/musica`, `/lastfm usuario`, `/capsula AAAA-MM`.
- Spotify: `/setspotify`, concluir login, `/spotify AAAA-MM`.
- Arquivo: enviar JSON/ZIP com legenda `/spotify AAAA-MM` e conferir minutos.
- Preferências: `/setnickname nome`; conferir que `/perfil` conserva o apelido original.
- Exclusão: `/apagar`, cancelar e depois confirmar. Só vínculos/preferências musicais são apagados.
- Admin: excluir uma conta de teste pelo Studio também remove seus vínculos musicais.

O menu musical e a página musical da `/info` podem ser editados no Studio, pesquisando “música”. Os demais comandos também aparecem em `/comandos`. O guia da equipe está em `/admininfo`.

## Operação

O navegador inicia na primeira imagem e é reutilizado; uma imagem é renderizada por vez. Arquivos e PNGs são processados em memória. O JSON enviado e a imagem recebida continuam no chat do Telegram. Os refresh tokens são criptografados no banco, no mesmo formato do Ecco-Music original.

O Chromium usa memória adicional: acompanhe o serviço ao testar juntamente com as cartas. Para desativar temporariamente a parte musical sem desligar o jogo, use `MUSIC_ENABLED=false` e reinicie. Erros na inicialização musical não impedem a inicialização do jogo.
