import sqlite3,tempfile,threading,unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from handlers.transfer_safety import claim,operation_key

class Cursor:
    def __init__(self,db):self.db=db;self.cur=db.cursor()
    def execute(self,sql,args):self.cur.execute(sql.replace('%s','?'),args)
    def fetchone(self):return self.cur.fetchone()

class TransferTests(unittest.TestCase):
    def test_operation_identity_is_independent_of_click_or_quantity(self):
        self.assertEqual(operation_key('donation',1,2,3),operation_key('donation',1,2,3))
        self.assertNotEqual(operation_key('donation',1,2,3),operation_key('donation',1,2,4))

    def test_parallel_replays_transfer_once_and_conserve_total(self):
        with tempfile.TemporaryDirectory() as folder:
            path=str(Path(folder)/'isolated.db');db=sqlite3.connect(path)
            db.executescript('CREATE TABLE transfer_receipts(operation TEXT PRIMARY KEY,user_id INTEGER,kind TEXT);CREATE TABLE stock(uid INTEGER PRIMARY KEY,n INTEGER);INSERT INTO stock VALUES(1,20),(2,0);');db.close()
            start=threading.Barrier(12)
            def attempt(i):
                conn=sqlite3.connect(path,timeout=15);start.wait()
                try:
                    conn.execute('BEGIN IMMEDIATE');cur=Cursor(conn)
                    accepted=claim(cur,'same-operation',1,'donation')
                    if accepted:
                        conn.execute('UPDATE stock SET n=n-1 WHERE uid=1');conn.execute('UPDATE stock SET n=n+1 WHERE uid=2')
                    conn.commit();return accepted
                finally:conn.close()
            with ThreadPoolExecutor(max_workers=12) as pool:results=list(pool.map(attempt,range(12)))
            db=sqlite3.connect(path)
            self.assertEqual(sum(results),1);self.assertEqual(db.execute('SELECT n FROM stock ORDER BY uid').fetchall(),[(19,),(1,)]);db.close()

    def test_failure_rolls_back_receipt_and_stock_allowing_safe_retry(self):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close)
        db.executescript('CREATE TABLE transfer_receipts(operation TEXT PRIMARY KEY,user_id INTEGER,kind TEXT);CREATE TABLE stock(n INTEGER);INSERT INTO stock VALUES(5);')
        self.assertTrue(claim(Cursor(db),'key',1,'donation'));db.execute('UPDATE stock SET n=4');db.rollback()
        self.assertEqual(db.execute('SELECT n FROM stock').fetchone()[0],5)
        self.assertTrue(claim(Cursor(db),'key',1,'donation'));db.commit()
        self.assertFalse(claim(Cursor(db),'key',1,'donation'))

class DonationIntegrationTests(unittest.TestCase):
    def test_actual_donation_is_once_and_failure_rolls_back(self):
        from unittest.mock import patch
        from test_shop import Connection
        from handlers import trading
        from handlers.beta_common import S
        from handlers.transfer_safety import atomic_donation
        conn=Connection();self.addCleanup(conn.db.close)
        with patch.dict(S,{'get_db':lambda:conn,'_retirar_inventario':trading._retirar_inventario,'_adicionar_inventario':trading._adicionar_inventario}):
            from handlers.negotiations import begin
            from handlers.beta_common import tx
            with tx() as cur:token=begin(cur,1,2,'donation')
            self.assertEqual(atomic_donation(1,2,1,3,'one',token),'Miku')
            with self.assertRaises(ValueError):atomic_donation(1,2,1,3,'one',token)
            self.assertEqual(conn.db.execute('SELECT quantidade FROM inventario WHERE user_id=1 AND carta_id=1').fetchone()[0],27)
            self.assertEqual(conn.db.execute('SELECT quantidade FROM inventario WHERE user_id=2 AND carta_id=1').fetchone()[0],23)
            with tx() as cur:token=begin(cur,1,2,'donation')
            with patch.dict(S,{'_adicionar_inventario':lambda *a:(_ for _ in ()).throw(RuntimeError('fail'))}):
                with self.assertRaises(RuntimeError):atomic_donation(1,2,1,5,'two',token)
            self.assertEqual(conn.db.execute('SELECT quantidade FROM inventario WHERE user_id=1 AND carta_id=1').fetchone()[0],27)
            self.assertEqual(conn.db.execute("SELECT COUNT(*) FROM transfer_receipts WHERE operation='two'").fetchone()[0],0)
