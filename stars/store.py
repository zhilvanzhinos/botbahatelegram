import sqlite3, time, secrets, json, os, sys, re, fcntl, getpass
from pathlib import Path
from urllib.request import Request, urlopen

def connect(path):
    db = sqlite3.connect(path, timeout=2)
    db.row_factory = sqlite3.Row
    if db.execute("pragma user_version").fetchone()[0] == 0:
        db.executescript("""
        begin immediate;
        create table product(id integer primary key,title text,price int,active int);
        create table stock(id integer primary key,p int,code text unique,ref text unique);
        create table orders(ref text primary key,u int,p int,title text,price int,state text,until int,q text unique,charge text unique);
        create table receipts(charge text primary key,u int,ref text,state text);
        create table jobs(id integer primary key,method text,args text,ref text,due int);
        create table cursor(n int);
        insert into cursor values(0);
        pragma user_version=1;
        commit;
        """)
    if db.execute("pragma user_version").fetchone()[0]!=1:
        raise RuntimeError("schema")
    return db

class Store:
    def __init__(self,db,admin,mode="off",terms="",support=""):
        self.db,self.admin,self.mode,self.terms,self.support=db,admin,mode,terms.strip(),support.strip()
        self.enabled=mode=="demo" or mode in ("LIVE-XTR","sandbox") and self.terms and self.support
        self.sql=db.execute

    def one(self,s,*a):
        return self.sql(s,a).fetchone()

    def expire(self):
        self.sql("update orders set state='expired' where state in ('held','checking') and until<=unixepoch()")
        self.sql("update stock set ref=null where ref in (select ref from orders where state in ('expired','cancelled'))")

    def job(self,method,ref="",**kw):
        self.sql("insert into jobs(method,args,ref,due) values(?,?,?,0)",(method,json.dumps(kw),ref))

    def process(self,event):
        with self.db:
            self.sql("begin immediate")
            if event["update_id"]<self.one("select n from cursor")[0]:
                return
            self.expire()
            q=event.get("pre_checkout_query")
            if q:
                answer=self.checkout(q)
            else:
                answer=None
                m=event.get("message",{})
                u=m.get("from",{}).get("id")
                if u and m.get("chat",{}).get("type")=="private" and m["chat"]["id"]==u:
                    self.message(u,m)
            self.sql("update cursor set n=?",(event["update_id"]+1,))
            return answer

    def checkout(self,q):
        r=q["invoice_payload"]
        ok=bool(self.mode!="demo" and self.enabled and q["currency"]=="XTR" and self.one(
            """select 1 from orders o join stock s on s.ref=o.ref and s.p=o.p
            join product p on p.id=o.p where o.ref=? and o.u=? and o.price=?
            and p.active and p.price=o.price and o.state='held'""",r,q["from"]["id"],q["total_amount"]))
        if ok:
            self.sql("update orders set state='checking',q=?,until=unixepoch()+1800 where ref=?",(q["id"],r))
        return dict(pre_checkout_query_id=q["id"],ok=ok,**({} if ok else {"error_message":"سفارش معتبر نیست. دوباره خرید کنید."}))

    def message(self,u,m):
        def say(text,*buttons):
            self.job("sendMessage",chat_id=u,text=text[:4000],reply_markup={"keyboard":[[{"text":b}] for b in (*buttons,"فروشگاه","سفارش‌ها","/terms","/paysupport",*(["مدیریت"] if u==self.admin else []))],"resize_keyboard":True})
        a=m.get("successful_payment") or m.get("refunded_payment")
        if self.mode=="demo" and a:return
        if a:
            c,r=a["telegram_payment_charge_id"],a["invoice_payload"]
            if "refunded_payment" in m:
                self.refunded(c)
                return
            if not self.sql("insert or ignore into receipts values(?,?,?,'review')",(c,u,r)).rowcount:
                return
            if a["currency"]=="XTR" and self.sql("""update orders set state='paid',charge=?
                where ref=? and u=? and price=? and state='checking'
                and exists(select 1 from stock where ref=?)""",(c,r,u,a["total_amount"],r)).rowcount:
                self.sql("update receipts set state='paid' where charge=?",(c,))
                self.job("deliver",r)
            else:
                self.job("sendMessage",chat_id=self.admin,text="پرداخت نیازمند بررسی و بازگشت\n"+c)
                say("پرداخت نیازمند بررسی است. /paysupport")
            return
        text=m.get("text","").strip()
        cmd,_,arg=text.partition(" ")
        if cmd=="/terms": return say(self.terms or "شرایط هنوز ثبت نشده است")
        if cmd in ("/support","/paysupport"): return say(self.support or "پشتیبانی هنوز تنظیم نشده است")
        if cmd=="سفارش‌ها":
            rows=list(self.sql("select * from orders where u=? order by rowid desc limit 20",(u,)))
            states=dict(held="رزرو",checking="در انتظار پرداخت",expired="منقضی",cancelled="لغو",paid="در صف تحویل",sent="تحویل",refunded="بازگشت",refund="در انتظار بازگشت")
            return say("\n".join(f"{o['ref']} {o['title']} {o['price']} ⭐ {states[o['state']]}" for o in rows) or "سفارشی ندارید",*["لغو "+o["ref"] for o in rows if o["state"]=="held"])
        if self.mode=="demo" and cmd=="آزمایش":
            if self.sql("update orders set state='paid',charge=? where ref=? and u=? and state='held'",("demo-"+arg,arg,u)).rowcount:
                self.sql("insert into receipts values(?,?,?,'paid')",("demo-"+arg,u,arg))
                self.job("deliver",arg)
                return
            return say("نامعتبر یا تکراری")
        if cmd=="لغو":
            n=self.sql("update orders set state='cancelled' where u=? and ref=? and state='held'",(u,arg)).rowcount
            self.expire()
            return say("لغو شد" if n else "قابل لغو نیست")
        if cmd=="خرید":
            p=self.one("select * from product where id=? and active",arg)
            if not self.enabled or not p: return say("فروش بسته است")
            return say((self.terms or "فقط آزمایشی و رایگان")+"\n"+p["title"]+" ⭐"+str(p["price"]),f"می‌پذیرم {p['id']} {p['price']}")
        if cmd=="می‌پذیرم":
            pid,_,price=arg.partition(" ")
            p=self.one("select * from product where id=? and price=? and active",pid,price)
            if not self.enabled or not p or self.one("select 1 from orders where u=? and state in ('held','checking')",u):
                return say("محصول یا سفارش را بررسی کنید")
            ref=secrets.token_hex(8)
            if not self.sql("update stock set ref=? where id=(select id from stock where p=? and ref is null limit 1)",(ref,pid)).rowcount:
                return say("ناموجود")
            self.sql("insert into orders values(?,?,?,?,?,'held',unixepoch()+900,null,null)",(ref,u,pid,p["title"],p["price"]))
            if self.mode=="demo":return say("سفارش آزمایشی بدون پرداخت "+ref,"آزمایش "+ref,"لغو "+ref)
            self.job("sendInvoice",ref,chat_id=u,title=p["title"],description="رزرو ۱۵ دقیقه‌ای • "+ref,payload=ref,provider_token="",currency="XTR",start_parameter=ref,prices=[dict(label=p["title"],amount=p["price"])])
            return
        admin=u==self.admin
        if admin and cmd in ("افزودن","ویرایش"):
            if cmd=="ویرایش": pid,_,arg=arg.partition(" ")
            price,_,title=arg.partition(" ")
            if not re.fullmatch("[1-9][0-9]{0,3}",price) or not 1<=len(title.strip())<=32: return say("قیمت ۱ تا ۹۹۹۹ با ارقام لاتین و نام لازم است")
            if cmd=="افزودن": self.sql("insert into product(title,price,active) values(?,?,1)",(title,price))
            elif not self.sql("update product set title=?,price=?,active=1 where id=?",(title,price,pid)).rowcount: return say("یافت نشد")
            return say("ذخیره شد")
        if admin and cmd=="بستن":
            self.sql("update product set active=0 where id=?",(arg,))
            return say("فهرست را بررسی کنید")
        if admin and cmd=="بازگشت":
            row=self.one("select * from receipts where (charge=? or ref=?) and state in ('paid','review') order by state limit 1",arg,arg)
            return say("بازگشت کامل و غیرقابل لغو "+arg,"تاییدبازگشت "+row["charge"]) if row else say("یافت نشد")
        if admin and cmd=="تاییدبازگشت":
            if self.mode=="off":return say("غیرفعال")
            row=self.one("select * from receipts where charge=? and state in ('paid','review')",arg)
            if not row: return say("نامعتبر یا تکراری")
            self.sql("update receipts set state='refund' where charge=?",(arg,))
            self.sql("update orders set state='refund' where charge=?",(arg,))
            if self.mode=="demo":
                self.refunded(arg)
                return say("بازگشت آزمایشی ثبت شد")
            self.job("refundStarPayment",arg,user_id=row["u"],telegram_payment_charge_id=arg)
            return say("در صف بازگشت")
        manage=admin and cmd=="مدیریت"
        rows=list(self.sql("select *, (select count(*) from stock where p=product.id and ref is null) qty from product where active or ? limit 50",(manage,)))
        head="افزودن قیمت نام\nویرایش شماره قیمت نام\nبستن شماره\nبازگشت شناسه‌سفارش\nورود کد فقط روی سرور" if manage else ("فروشگاه" if self.enabled else "فروش غیرفعال")
        say(head+"\n"+"\n".join(f"{p['id']} {p['title']} ⭐{p['price']} موجودی {p['qty']}"+("" if p["active"] else " بسته") for p in rows),*[("بستن " if manage else "خرید ")+str(p["id"]) for p in rows if p["active"] and (manage or p["qty"])])

    def refunded(self,c):
        self.sql("update receipts set state='refunded' where charge=?",(c,))
        self.sql("update orders set state='refunded' where charge=?",(c,))

    def flush(self,api):
        j=self.one("select * from jobs where due<=unixepoch() order by id limit 1")
        if not j:return
        method,r,args=j["method"],j["ref"],json.loads(j["args"])
        o=self.one("select * from orders where ref=?",r)
        try:
            if method=="deliver":
                if o["state"]=="paid":
                    code=self.one("select code from stock where ref=?",r)[0]
                    api("sendMessage",chat_id=o["u"],text="سفارش "+r+"\n"+code,protect_content=True)
            elif method=="refundStarPayment":
                if self.mode=="off":raise ValueError
                if self.one("select state from receipts where charge=?",r)[0]=="refund":api(method,**args)
            elif method!="sendInvoice" or o["state"]=="held" and self.enabled:api(method,**args)
        except Exception:
            with self.db:self.sql("update jobs set due=unixepoch()+60 where id=?",(j["id"],))
            return
        with self.db:
            if method=="deliver":self.sql("update orders set state='sent' where ref=? and state='paid'",(r,))
            if method=="refundStarPayment":self.refunded(r)
            self.sql("delete from jobs where id=?",(j["id"],))

def copydb(src,dst):
    if not src.is_file():raise ValueError
    dst.touch(exist_ok=False,mode=0o600)
    a,b=sqlite3.connect(src),sqlite3.connect(dst)
    try:
        a.backup(b)
        if b.execute("pragma integrity_check").fetchone()[0]!="ok" or b.execute("pragma user_version").fetchone()[0]!=1:raise ValueError
    finally:a.close();b.close()

def main():
    os.umask(0o077)
    root=Path("/data")
    mode=Path("/settings/mode").read_text().strip()
    if mode not in ("demo","off","LIVE-XTR"):raise ValueError
    path=root/("demo.db" if mode=="demo" else "shop.db")
    cmd=sys.argv[1]
    if cmd in ("backup","restore") and not re.fullmatch(r"[A-Za-z0-9_-]+[.]bak",sys.argv[2]):raise ValueError
    if cmd=="check":
        key=Path("/settings/key")
        if not os.getuid() or key.stat().st_mode & 0o077 or not os.access(root,os.W_OK):raise ValueError
        token,admin=key.read_text().splitlines()
        if not re.fullmatch("[0-9]+:[A-Za-z0-9_-]{30,}",token) or int(admin)<=0:raise ValueError
        return
    if cmd=="backup":return copydb(path,root/sys.argv[2])
    if cmd=="restore":return copydb(root/sys.argv[2],path)
    db=connect(path)
    if cmd=="stock":
        pid=int(sys.argv[2])
        if not db.execute("select 1 from product where id=?",(pid,)).fetchone():raise ValueError
        code="DEMO-"+secrets.token_hex(6) if mode=="demo" else getpass.getpass("Authorized activation code only: ")
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,128}",code):raise ValueError
        with db:db.execute("insert into stock(p,code) values(?,?)",(pid,code))
        return
    if cmd=="audit":
        for row in db.execute("select ref,state from orders order by rowid desc limit 50"):print(*row)
        print("Pending",db.execute("select count(*) from jobs").fetchone()[0])
        return
    if cmd!="serve":raise ValueError
    lock=open(root/"lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    token,admin=Path("/settings/key").read_text().splitlines()
    if not re.fullmatch("[0-9]+:[A-Za-z0-9_-]{30,}",token) or int(admin)<=0:raise ValueError
    store=Store(db,int(admin),mode,Path("/settings/terms").read_text(),Path("/settings/support").read_text())
    if mode=="demo" and not store.one("select 1 from product"):
        with db:
            db.execute("insert into product values(1,'کد آزمایشی',1,1)")
            for i in range(5):db.execute("insert into stock(p,code) values(1,?)",("DEMO-"+secrets.token_hex(6),))
    def api(method,**params):
        if mode=="demo":
            if method not in ("getUpdates","sendMessage","answerPreCheckoutQuery"):raise ValueError
            if method=="sendMessage":params["text"]="آزمایشی • بدون پرداخت\n"+params["text"]
        req=Request("https://api.telegram.org/bot"+token+"/"+method,data=json.dumps(params).encode(),headers={"Content-Type":"application/json"})
        with urlopen(req,timeout=5) as response:result=json.load(response)
        if not result["ok"]:raise ValueError
        return result["result"]
    while True:
        try:
            events=api("getUpdates",offset=store.one("select n from cursor")[0],timeout=1,allowed_updates=["message","pre_checkout_query"])
            Path("/tmp/poll").touch()
            for event in events:
                answer=store.process(event)
                if answer:api("answerPreCheckoutQuery",**answer)
            store.flush(api)
        except Exception:time.sleep(2)

if __name__=="__main__":
    try:main()
    except Exception:sys.exit("Operation failed. Check settings, permissions and database.")
