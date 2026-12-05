import unittest
import asyncio
import json
from pathlib import Path
from telegram.error import ChatMigrated, Forbidden
from contextlib import contextmanager
from types import SimpleNamespace as N
from unittest.mock import patch,AsyncMock
from handlers import security_log as log

def query():return N(id='unique',data='weeklybuy|private-confirm-token',from_user=N(id=7,username='<user>'),message=N(chat=N(id=-100),message_id=2,reply_markup=N(inline_keyboard=[[N(callback_data='weeklybuy|private-confirm-token',text='Confirmar <compra>')]])))

class SecurityTests(unittest.TestCase):
    def test_identity_redacts_confirmation_token_and_keeps_label(self):
        fields=log.identity(query());self.assertNotIn('private-confirm-token',' '.join(fields));self.assertEqual(fields[3],'Confirmar <compra>')
        self.assertEqual(fields,log.identity(query()))

    def record(self,answers):
        executed=[];iterator=iter(answers)
        @contextmanager
        def fake():yield N(execute=lambda *a:executed.append(a),fetchone=lambda:next(iterator))
        with patch.object(log,'tx',fake):result=log.record(query(),log.identity(query()))
        return result,executed

    def test_replayed_callback_does_not_increment_or_alert(self):
        result,sql=self.record([None]);self.assertIsNone(result);self.assertEqual(len(sql),2)

    def test_below_threshold_does_not_alert(self):
        result,sql=self.record([('unique',),(4,4)]);self.assertIsNone(result)

    def test_same_button_threshold_produces_full_alert(self):
        result,sql=self.record([('unique',),(5,5),(42,)])
        ident,d=result;self.assertEqual(ident,42);self.assertEqual(d['same_button_3s'],5)
        message=log.alert_text(d);self.assertIn('&lt;user&gt;',message);self.assertIn('5 cliques',message)
        self.assertNotIn('private-confirm-token',message)

    def test_cross_button_threshold_and_throttle(self):
        result,sql=self.record([('unique',),(15,1),(42,)]);self.assertEqual(result[0],42)

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    def details(self):
        return dict(observed_at='2026-12-04T22:00:00+00:00',username='teste',user=7,
            flow='mix',action='confirmar',button='1',chat=-123,message=2,
            operation='reference',same_button_3s=10,clicks_10s=10)

    async def test_success_sends_text_and_only_then_marks_sent(self):
        bot=N(send_message=AsyncMock())
        with patch.object(log,'destination_id',return_value='-123'),patch.object(log,'pending',return_value=[(42,self.details())]),patch.object(log,'mark_sent') as mark:
            await log.deliver(bot)
            bot.send_message.assert_awaited_once()
            self.assertEqual(bot.send_message.call_args.args[0],-123)
            self.assertIn('Cliques incomuns',bot.send_message.call_args.args[1])
            mark.assert_called_once_with(42)

    async def test_delivery_failure_keeps_pending_and_retry_succeeds(self):
        bot=N(send_message=AsyncMock(side_effect=[Forbidden('denied'),None]))
        with patch.object(log,'destination_id',return_value='-123'),patch.object(log,'pending',return_value=[(42,self.details())]),patch.object(log,'mark_sent') as mark:
            with self.assertLogs(log.logger,level='ERROR'):
                await log.deliver(bot)
            mark.assert_not_called()
            await log.deliver(bot)
            mark.assert_called_once_with(42)

    async def test_migrated_group_reports_new_id_without_marking_sent(self):
        bot=N(send_message=AsyncMock(side_effect=ChatMigrated(-100123)))
        with patch.object(log,'destination_id',return_value='-123'),patch.object(log,'pending',return_value=[(42,self.details())]),patch.object(log,'mark_sent') as mark:
            with self.assertLogs(log.logger,level='ERROR') as captured:
                await log.deliver(bot)
            self.assertIn('-100123',' '.join(captured.output))
            mark.assert_not_called()

    async def test_worker_retries_without_callbacks_and_can_stop(self):
        with patch.object(log,'diagnose_destination',new=AsyncMock()) as diagnose,patch.object(log,'deliver',new=AsyncMock(side_effect=[RuntimeError('db unavailable'),None])) as delivery,patch.object(log.asyncio,'sleep',new=AsyncMock(side_effect=[None,asyncio.CancelledError()])):
            with self.assertLogs(log.logger,level='ERROR'):
                with self.assertRaises(asyncio.CancelledError):
                    await log.delivery_worker(N())
            self.assertEqual(delivery.await_count,2)
            diagnose.assert_awaited_once()

    async def test_report_shows_below_threshold_clicks_without_alerts(self):
        @contextmanager
        def fake():yield N(execute=lambda *a:None,fetchall=lambda:[])
        message=N(reply_text=AsyncMock())
        with patch.dict(log.S,{'SUPER_ADMINS':[7]}),patch.object(log,'tx',fake),patch.object(log,'diagnostics',return_value=([(7,'test','mix','<botao>',4,4,3,None)],[])):
            await log.report(N(effective_user=N(id=7),effective_message=message),N())
        text=message.reply_text.call_args_list[0].args[0]
        self.assertIn('4 no período',text)
        self.assertIn('&lt;botao&gt;',text)
        self.assertIn('Nenhuma ocorrência',text)

    async def test_missing_destination_keeps_alerts_persisted(self):
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':''}),patch.object(log,'pending') as pending:
            await log.deliver(N(send_message=AsyncMock()));pending.assert_not_called()

    async def test_observer_failure_does_not_repeat_or_trigger_transfer(self):
        with patch.object(log,'record',side_effect=RuntimeError('db down')),patch.object(log,'deliver',new=AsyncMock()) as delivery:
            await log.observe(N(callback_query=query()),N(bot=N()))
            delivery.assert_not_called()

class DestinationTests(unittest.TestCase):
    def test_updates_file_parses_and_has_unique_ids(self):
        data=json.loads((Path(__file__).resolve().parents[1]/'updates.json').read_text(encoding='utf-8'))
        ids=[r['id'] for r in data['releases']]
        self.assertEqual(len(ids),len(set(ids)))

    def test_authorized_default_and_explicit_disable(self):
        with patch.dict('os.environ',{},clear=True):self.assertEqual(log.destination_id(),'-1005899686211')
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':''}):self.assertEqual(log.destination_id(),'')
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':'-100123'}):self.assertEqual(log.destination_id(),'-100123')
