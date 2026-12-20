from store import *
import tempfile, unittest, concurrent.futures

class Test(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"db"
        self.s=Store(connect(self.path),9,"sandbox","terms","support")
        self.send(9,"افزودن 5 test")
        with self.s.db:self.s.sql("insert into stock values(1,1,'DEMO123',null)")
    def send(self,u,text="",**fields):
        self.s.process(dict(update_id=self.s.one("select n from cursor")[0],message={"from":{"id":u},"chat":{"id":u,"type":"private"},"text":text,**fields}))
    def order(self):
        self.send(1,"خرید 1")
        self.send(1,"می‌پذیرم 1 5")
        return self.s.one("select ref from orders")[0]
    def test_payment(self):
        r=self.order()
        self.send(2,"لغو "+r)
        a=dict(invoice_payload=r,currency="XTR",total_amount=5)
        for u,n in [(2,5),(1,4),(1,5)]:
            q={**a,"from":{"id":u},"total_amount":n,"id":"q"}
            self.assertEqual(self.s.process(dict(update_id=self.s.one("select n from cursor")[0],pre_checkout_query=q))["ok"],u==1 and n==5)
        self.assertFalse(self.s.one("select 1 from jobs where method='deliver'"))
        for _ in range(2):self.send(1,successful_payment=dict(**a,telegram_payment_charge_id="charge"))
        s=Store(connect(self.path),9,"sandbox","terms","support")
        self.assertEqual(s.one("select count(*) from jobs where method='deliver'")[0],1)
        while s.one("select method from jobs order by id")[0]!="deliver":s.flush(lambda *a,**k:True)
        s.flush(lambda *a,**k:1/0)
        with s.db:s.sql("update jobs set due=0")
        out=[]
        s.flush(lambda m,**kw:out.append(kw["text"]))
        self.assertIn("DEMO123",out[0])
        for u in (2,9,9):self.send(u,"تاییدبازگشت charge")
        self.assertEqual(s.one("select count(*) from jobs where method='refundStarPayment'")[0],1)
        for _ in range(4):s.flush(lambda *a,**k:True)
        self.assertEqual(s.one("select state from orders")[0],"refunded")
        self.assertEqual(s.one("select ref from stock")[0],r)
    def test_demo(self):
        self.s.mode="demo"
        r=self.order()
        self.send(2,"آزمایش "+r)
        self.assertEqual(self.s.one("select state from orders")[0],"held")
        self.send(1,"آزمایش "+r)
        self.assertFalse(self.s.one("select 1 from jobs where method='sendInvoice'"))
        copydb(self.path,self.path.parent/"snapshot")
        copydb(self.path.parent/"snapshot",self.path.parent/"restored")
        self.assertEqual(connect(self.path.parent/"restored").execute("select state from orders").fetchone()[0],"paid")
    def test_off(self):
        self.s.enabled=False
        self.send(2,"بستن 1")
        self.send(1,"می‌پذیرم 1 5")
        self.assertFalse(self.s.one("select 1 from orders"))
        self.assertTrue(self.s.one("select active from product")[0])
        self.s.process({"update_id":0,"message":{}})
        self.assertEqual(self.s.one("select n from cursor")[0],3)
    def test_race(self):
        def buy(u):
            s=Store(connect(self.path),9,"demo")
            with s.db:
                s.sql("begin immediate")
                s.message(u,{"text":"می‌پذیرم 1 5"})
        with concurrent.futures.ThreadPoolExecutor() as pool:list(pool.map(buy,[1,2]))
        self.assertEqual(self.s.one("select count(*) from orders")[0],1)
        with self.s.db:self.s.sql("update orders set until=0")
        self.send(1,"/start")
        self.assertIsNone(self.s.one("select ref from stock")[0])
