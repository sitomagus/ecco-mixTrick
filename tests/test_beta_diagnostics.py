import io,json,unittest,zipfile
from types import SimpleNamespace as N
from contextlib import contextmanager
from unittest.mock import patch
from handlers import beta_diagnostics as d

class DiagnosticsTests(unittest.TestCase):
    def test_commands_exclude_arguments_and_deduplicate(self):
        calls=[]
        @contextmanager
        def tx():yield N(execute=lambda *args:calls.append(args))
        with patch.object(d,'tx',tx):
            d.record_command(N(update_id=1,effective_user=N(id=2),effective_message=N(text='/trocar@bot segredo privado',chat=N(type='private'))))
        self.assertEqual(calls[0][1],(1,2,'private','/trocar'))
        self.assertIn('ON CONFLICT DO NOTHING',calls[0][0])

    def test_archive_is_machine_readable(self):
        output=io.BytesIO()
        with zipfile.ZipFile(output,'w') as z:
            d.write_archive(z,{'manifesto':{'schema_version':1},'cliques':[{'user_id':2,'button':'<teste>'}]})
        with zipfile.ZipFile(io.BytesIO(output.getvalue())) as z:
            self.assertEqual(json.loads(z.read('diagnostico/cliques.jsonl'))['user_id'],2)
            self.assertIn('GUIA-ANALISE.txt',' '.join(z.namelist()))
