"""Interface por categoria; nenhum acesso à conta ou Telegram real."""
import asyncio,unittest
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,patch
from test_shop import bot
from handlers import spins,mix_safety

class MixPanelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.user=NS(id=1,username='local')
        self.message=NS(message_id=100,chat_id=10,reply_text=AsyncMock())
        self.q=NS(data='rcat|1|0|1',from_user=self.user,message=self.message,answer=AsyncMock(),edit_message_text=AsyncMock())
        self.update=NS(callback_query=self.q,effective_message=self.message,effective_user=self.user,effective_chat=NS(id=10))
        self.ctx=NS(args=[],user_data={},bot_data={},bot=NS())

    async def test_category_goes_directly_to_amount_without_sub_queries(self):
        with patch.object(mix_safety,'check',new=AsyncMock(return_value=True)),patch.object(spins,'verificar_usuario',return_value=50),patch.object(spins,'get_db',side_effect=AssertionError('Subcategoria não deve ser consultada')):
            await spins.callback_girar_categoria(self.update,self.ctx)
        buttons=self.q.edit_message_text.call_args.kwargs['reply_markup'].inline_keyboard
        data=[b.callback_data for row in buttons for b in row]
        self.assertTrue(all(d.startswith('rqtd|1|all|all|') for d in data))

    async def test_obsolete_subcategory_buttons_never_spin(self):
        with patch.object(spins,'executar_sorteio',new=AsyncMock()) as draw:
            await spins.callback_girar_subcategoria(self.update,self.ctx)
            await spins.callback_girar_subsubcategoria(self.update,self.ctx)
        draw.assert_not_called()

    async def test_old_panel_stops_before_any_draw(self):
        self.q.data='rqtd|1|all|all|5|1'
        with patch.object(mix_safety,'check',new=AsyncMock(return_value=False)),patch.object(spins,'executar_sorteio',new=AsyncMock()) as draw:
            await spins.callback_girar_quantidade(self.update,self.ctx)
        draw.assert_not_called()

    async def test_menu_only_contains_main_categories(self):
        cursor=NS(execute=lambda sql:None,fetchall=lambda:[(1,'Jogos'),(2,'Música')],close=lambda:None)
        connection=NS(cursor=lambda:cursor,close=lambda:None)
        with patch.object(spins,'verificar_usuario',return_value=50),patch.object(spins,'obter_apelido',return_value=('Local',True)),patch.object(spins,'get_db',return_value=connection),patch.object(spins,'obter_texto_publico',return_value='Menu'),patch.object(spins,'renderizar_template',return_value='Menu'),patch.object(mix_safety,'send',new=AsyncMock()) as send:
            await spins.cmd_girar(self.update,self.ctx)
        markup=send.call_args.args[3]
        self.assertEqual([b.callback_data for row in markup.inline_keyboard for b in row],['rcat|1|0|1','rcat|2|0|1'])

