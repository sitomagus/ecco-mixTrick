"""Exportação interna explícita: sem tokens, mensagens privadas ou credenciais."""
import asyncio
import json
import logging
import os
from collections import Counter
from datetime import datetime, timezone
from .beta_common import tx

SCHEMA = '''CREATE TABLE IF NOT EXISTS beta_usage(
 update_id BIGINT PRIMARY KEY, at TIMESTAMPTZ NOT NULL DEFAULT now(),
 user_id BIGINT, chat_type TEXT, command TEXT);
 CREATE INDEX IF NOT EXISTS beta_usage_at ON beta_usage(at);'''

def record_command(update):
    msg=update.effective_message
    command=(msg.text or '').split()[0].split('@')[0].lower()[:64]
    with tx() as cur:
        cur.execute('INSERT INTO beta_usage(update_id,user_id,chat_type,command) VALUES(%s,%s,%s,%s) ON CONFLICT DO NOTHING',
            (update.update_id,update.effective_user.id if update.effective_user else None,msg.chat.type,command))

async def observe_command(update,ctx):
    try:await asyncio.to_thread(record_command,update)
    except Exception:logging.getLogger(__name__).exception('Falha na telemetria de comandos da beta')

def collect(since):
    queries={
      'comandos':('SELECT update_id,at,user_id,chat_type,command FROM beta_usage WHERE at>=%s ORDER BY at',(since,)),
      'cliques':('SELECT at,user_id,username,flow,action,operation,button,chat_id,message_id FROM security_clicks WHERE at>=%s ORDER BY at',(since,)),
      'alertas':('SELECT id,at,user_id,details,sent FROM security_alerts WHERE at>=%s ORDER BY id',(since,)),
      'economia_incluindo_testes':('SELECT id,at,version,user_id,kind,details FROM beta_events WHERE at>=%s ORDER BY id',(since,)),
      'contas_teste':('SELECT user_id FROM beta_test_accounts',()),
      'saldos_atuais':('SELECT user_id,aqua_coins,giros_restantes FROM usuarios ORDER BY user_id',()),
      'inventario_atual':('SELECT user_id,carta_id,quantidade FROM inventario ORDER BY user_id,carta_id',()),
      'negociacoes_atuais':('SELECT kind,source,destination,status,phase,expires FROM negotiation_sessions ORDER BY expires',()),
      'mix_paineis_atuais':('SELECT user_id,chat,message,active,expires FROM mix_panels ORDER BY user_id',()),
      'ofertas_semanais_atuais':('SELECT user_id,week,offers FROM weekly_sets ORDER BY week,user_id',()),
      'anuncios_atuais':('SELECT id,owner,card,quantity,accepted,active FROM beta_market ORDER BY id',()),
    }
    result={}
    with tx() as cur:
        cur.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        for name,(query,args) in queries.items():
            cur.execute(query+' LIMIT 100001',args)
            columns=[d[0] for d in cur.description]
            rows=cur.fetchall()
            if len(rows)>100000:raise ValueError(f'Exportação excede 100 mil registros em {name}. Reduza o período; snapshots atuais exigem exportação assistida.')
            result[name]=[dict(zip(columns,r)) for r in rows]
    result['manifesto']={
        'schema_version':1,'generated_at':datetime.now(timezone.utc).isoformat(),'since':since.isoformat(),
        'deploy_commit':os.getenv('RENDER_GIT_COMMIT','desconhecido'),
        'counts':{k:len(v) for k,v in result.items()},
        'commands':dict(Counter(r['command'] for r in result['comandos'])),
        'flows':dict(Counter(r['flow'] for r in result['cliques'])),
        'limits':['Comandos sem argumentos; sem conteúdo de conversas ou tokens de confirmação.',
          'Cliques são solicitações recebidas e processadas pelo observador, não toques físicos.',
          'Telemetria de comandos inicia nesta versão. Não reconstrói uso anterior.',
          'Arquivos *_atuais são snapshots, não estados históricos no início do período.',
          'Contas de teste incluídas neste diagnóstico e identificadas separadamente; resumo econômico original as exclui.',
          'Alertas são sinais para revisão; repetição não prova intenção, clonagem ou benefício recebido.',
          'Bloqueios repetidos podem ser agrupados pelo detector. Falhas de banco podem impedir registro.',
          'Não inclui logs do Render nem medição de latência, erros globais ou comandos não recebidos.'],
        'detector':{'same_button_3s':5,'user_10s':15,'blocked_repeat_seconds':10},
    }
    return result

def write_archive(z,data):
    for name,rows in data.items():
        if name=='manifesto':
            z.writestr('diagnostico/manifesto.json',json.dumps(rows,ensure_ascii=False,indent=2,default=str))
        else:
            z.writestr(f'diagnostico/{name}.jsonl','\n'.join(json.dumps(r,ensure_ascii=False,default=str) for r in rows))
    z.writestr('diagnostico/GUIA-ANALISE.txt',
        'Leia manifesto.json antes de analisar. Cruze user_id, horário UTC, operação, chat e mensagem.\n'
        'Separe contas_teste de jogadores reais. Investigue sequências de cliques e alertas junto aos eventos econômicos.\n'
        'Compare saldos e inventário atuais sem inferir origem de cartas antigas. Não trate alertas como prova de fraude.\n'
        'Procure operações repetidas com múltiplos créditos, estoque negativo, sessões sobrepostas e alertas não entregues.\n'
        'Diferencie hipótese, evidência e lacunas. Proponha testes de concorrência antes de recomendar punição ou correção.\n')
