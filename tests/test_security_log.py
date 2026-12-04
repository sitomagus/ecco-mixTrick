import unittest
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
        result,sql=self.record([('unique',),(9,9)]);self.assertIsNone(result)

    def test_same_button_threshold_produces_full_alert(self):
        result,sql=self.record([('unique',),(10,10),(7,),(42,)])
        ident,d=result;self.assertEqual(ident,42);self.assertEqual(d['same_button_3s'],10)
        message=log.alert_text(d);self.assertIn('&lt;user&gt;',message);self.assertIn('10 cliques',message)
        self.assertNotIn('private-confirm-token',message)

    def test_cross_button_threshold_and_throttle(self):
        result,sql=self.record([('unique',),(30,1),None]);self.assertIsNone(result)

class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_destination_keeps_alerts_persisted(self):
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':''}),patch.object(log,'pending') as pending:
            await log.deliver(N(send_message=AsyncMock()));pending.assert_not_called()

    async def test_observer_failure_does_not_repeat_or_trigger_transfer(self):
        with patch.object(log,'record',side_effect=RuntimeError('db down')),patch.object(log,'deliver',new=AsyncMock()) as delivery:
            await log.observe(N(callback_query=query()),N(bot=N()))
            delivery.assert_not_called()

class DestinationTests(unittest.TestCase):
    def test_authorized_default_and_explicit_disable(self):
        with patch.dict('os.environ',{},clear=True):self.assertEqual(log.destination_id(),'-5316431616')
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':''}):self.assertEqual(log.destination_id(),'')
        with patch.dict('os.environ',{'ADMIN_SECURITY_CHAT_ID':'-100123'}):self.assertEqual(log.destination_id(),'-100123')
