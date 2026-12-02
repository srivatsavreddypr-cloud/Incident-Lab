import hashlib,hmac,json,secrets,sqlite3,time
from pathlib import Path
from shopping.catalog import PRODUCTS

class StoreError(ValueError):pass

def password_hash(password,salt=None):
    salt=salt or secrets.token_hex(16)
    digest=hashlib.pbkdf2_hmac('sha256',password.encode(),salt.encode(),180000).hex()
    return salt+':'+digest

class Store:
    def __init__(self,root,backend='sqlite',mysql_config=None):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.backend=backend;self.mysql_config=mysql_config
        self.initialize()
    def connect(self):
        if self.backend=='mysql':
            import pymysql
            return pymysql.connect(**self.mysql_config,cursorclass=pymysql.cursors.DictCursor,autocommit=False,connect_timeout=5)
        db=sqlite3.connect(self.root/'shop.sqlite',timeout=15);db.row_factory=sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON');return db
    def execute(self,db,sql,args=()):
        c=db.cursor();c.execute(sql.replace('?', '%s') if self.backend=='mysql' else sql,args);return c
    def rows(self,db,sql,args=()):return [dict(r) for r in self.execute(db,sql,args).fetchall()]
    def one(self,db,sql,args=()):
        row=self.execute(db,sql,args).fetchone();return dict(row) if row else None
    def initialize(self):
        db=self.connect()
        schema=[
         'CREATE TABLE IF NOT EXISTS products (id VARCHAR(60) PRIMARY KEY,name VARCHAR(160) NOT NULL,category VARCHAR(60) NOT NULL,price INTEGER NOT NULL,stock INTEGER NOT NULL,color VARCHAR(30),icon VARCHAR(40),description TEXT)',
         'CREATE TABLE IF NOT EXISTS users (id VARCHAR(40) PRIMARY KEY,email VARCHAR(160) NOT NULL UNIQUE,name VARCHAR(100) NOT NULL,password_hash VARCHAR(200) NOT NULL)',
         'CREATE TABLE IF NOT EXISTS sessions (token VARCHAR(64) PRIMARY KEY,user_id VARCHAR(40) NOT NULL,expires BIGINT NOT NULL)',
         'CREATE TABLE IF NOT EXISTS carts (user_id VARCHAR(40) NOT NULL,product_id VARCHAR(60) NOT NULL,qty INTEGER NOT NULL,PRIMARY KEY(user_id,product_id))',
         'CREATE TABLE IF NOT EXISTS orders (id VARCHAR(40) PRIMARY KEY,user_id VARCHAR(40) NOT NULL,request_key VARCHAR(80) NOT NULL,total INTEGER NOT NULL,status VARCHAR(30) NOT NULL,created BIGINT NOT NULL,UNIQUE(user_id,request_key))',
         'CREATE TABLE IF NOT EXISTS order_items (order_id VARCHAR(40) NOT NULL,product_id VARCHAR(60) NOT NULL,name VARCHAR(160) NOT NULL,qty INTEGER NOT NULL,price INTEGER NOT NULL,PRIMARY KEY(order_id,product_id))']
        try:
            for sql in schema:self.execute(db,sql)
            for p in PRODUCTS:
                if not self.one(db,'SELECT id FROM products WHERE id=?',(p['id'],)):
                    self.execute(db,'INSERT INTO products(id,name,category,price,stock,color,icon,description) VALUES(?,?,?,?,?,?,?,?)',tuple(p[k] for k in ['id','name','category','price','stock','color','icon','description']))
            if not self.one(db,'SELECT id FROM users WHERE email=?',('demo@local.test',)):
                self.execute(db,'INSERT INTO users(id,email,name,password_hash) VALUES(?,?,?,?)',('demo-customer','demo@local.test','Demo customer',password_hash('DemoShop42!')))
            db.commit()
        finally:db.close()
    def handle(self,action,payload):
        db=self.connect()
        try:
            if self.backend=='sqlite':db.execute('BEGIN IMMEDIATE' if action in {'checkout','cancel_order','cart','register','login','logout'} else 'BEGIN')
            else:db.begin()
            result=self.dispatch(db,action,payload);db.commit();return result
        except Exception:db.rollback();raise
        finally:db.close()
    def dispatch(self,db,action,p):
        if action=='health':self.execute(db,'SELECT 1');return {'ok':True,'backend':self.backend}
        if action=='catalog':return self.rows(db,'SELECT * FROM products ORDER BY name')
        if action=='register':
            email=str(p.get('email','')).strip().lower();name=str(p.get('name','')).strip();password=str(p.get('password',''))
            if '@' not in email or len(email)>160 or not 1<=len(name)<=100 or not 8<=len(password)<=128:raise StoreError('Provide a name, email, and password of 8–128 characters.')
            if self.one(db,'SELECT id FROM users WHERE email=?',(email,)):raise StoreError('An account already exists for this email.')
            uid=secrets.token_hex(16);self.execute(db,'INSERT INTO users(id,email,name,password_hash) VALUES(?,?,?,?)',(uid,email,name,password_hash(password)))
            return self.make_session(db,uid)
        if action=='login':
            user=self.one(db,'SELECT * FROM users WHERE email=?',(str(p.get('email','')).strip().lower(),))
            stored=user['password_hash'] if user else 'missing:'+('0'*64)
            attempt=password_hash(str(p.get('password','')),stored.split(':')[0])
            if not user or not hmac.compare_digest(stored,attempt):raise StoreError('Email or password is incorrect.')
            return self.make_session(db,user['id'])
        if action=='session':
            return self.one(db,'SELECT u.id,u.name,u.email FROM sessions s JOIN users u ON s.user_id=u.id WHERE s.token=? AND s.expires>?',(hashlib.sha256(str(p.get('token','')).encode()).hexdigest(),int(time.time())))
        if action=='logout':
            self.execute(db,'DELETE FROM sessions WHERE token=?',(hashlib.sha256(p['token'].encode()).hexdigest(),));return {'ok':True}
        if action=='probe':
            product=self.one(db,'SELECT id,stock,price FROM products WHERE id=?',('headphones',));return {'available':product['stock']>0}
        uid=p.get('user_id')
        if not uid:raise StoreError('Sign in to continue.')
        if action=='cart':
            pid=p.get('product_id');qty=p.get('qty')
            if isinstance(qty,bool) or not isinstance(qty,int) or not 0<=qty<=10:raise StoreError('Quantity must be between 0 and 10.')
            product=self.one(db,'SELECT * FROM products WHERE id=?',(pid,))
            if not product or qty>product['stock']:raise StoreError('That quantity is not available.')
            self.execute(db,'DELETE FROM carts WHERE user_id=? AND product_id=?',(uid,pid))
            if qty:self.execute(db,'INSERT INTO carts(user_id,product_id,qty) VALUES(?,?,?)',(uid,pid,qty))
            return self.cart(db,uid)
        if action=='get_cart':return self.cart(db,uid)
        if action=='orders':
            orders=self.rows(db,'SELECT * FROM orders WHERE user_id=? ORDER BY created DESC',(uid,))
            for order in orders:order['items']=self.rows(db,'SELECT * FROM order_items WHERE order_id=?',(order['id'],));order.pop('request_key',None)
            return orders
        if action=='cancel_order':
            order=self.one(db,'SELECT * FROM orders WHERE id=? AND user_id=?'+(' FOR UPDATE' if self.backend=='mysql' else ''),(p.get('order_id'),uid))
            if not order:raise StoreError('Order not found.')
            if order['status']=='demo_cancelled':return {'ok':True,'replayed':True}
            if order['status']!='demo_confirmed':raise StoreError('This order cannot be cancelled.')
            items=self.rows(db,'SELECT product_id,qty FROM order_items WHERE order_id=? ORDER BY product_id',(order['id'],))
            for item in items:self.execute(db,'UPDATE products SET stock=stock+? WHERE id=?',(item['qty'],item['product_id']))
            self.execute(db,"UPDATE orders SET status='demo_cancelled' WHERE id=?",(order['id'],))
            return {'ok':True,'replayed':False}
        if action=='checkout':
            key=p.get('request_key','')
            if not isinstance(key,str) or not 8<=len(key)<=80:raise StoreError('Invalid checkout request key.')
            # Serialize each customer's order transactions so concurrent retries cannot double charge stock.
            self.one(db,'SELECT id FROM users WHERE id=?'+(' FOR UPDATE' if self.backend=='mysql' else ''),(uid,))
            existing=self.one(db,'SELECT id,total,status FROM orders WHERE user_id=? AND request_key=?',(uid,key))
            if existing:return dict(existing,replayed=True)
            cart=self.cart(db,uid)
            if not cart['items']:raise StoreError('Your cart is empty.')
            oid='ORD-'+secrets.token_hex(5).upper()
            for item in sorted(cart['items'],key=lambda r:r['id']):
                updated=self.execute(db,'UPDATE products SET stock=stock-? WHERE id=? AND stock>=?',(item['qty'],item['id'],item['qty']))
                if updated.rowcount!=1:raise StoreError('Stock changed. Refresh your cart and try again.')
                self.execute(db,'INSERT INTO order_items(order_id,product_id,name,qty,price) VALUES(?,?,?,?,?)',(oid,item['id'],item['name'],item['qty'],item['price']))
            self.execute(db,'INSERT INTO orders(id,user_id,request_key,total,status,created) VALUES(?,?,?,?,?,?)',(oid,uid,key,cart['total'],'demo_confirmed',int(time.time())))
            self.execute(db,'DELETE FROM carts WHERE user_id=?',(uid,))
            return {'id':oid,'total':cart['total'],'status':'demo_confirmed','replayed':False}
        raise StoreError('Unknown database operation')
    def cart(self,db,uid):
        items=self.rows(db,'SELECT p.*,c.qty FROM carts c JOIN products p ON c.product_id=p.id WHERE c.user_id=? ORDER BY p.id',(uid,))
        return {'items':items,'total':sum(i['price']*i['qty'] for i in items),'currency':'INR'}
    def make_session(self,db,uid):
        token=secrets.token_urlsafe(32)
        self.execute(db,'INSERT INTO sessions(token,user_id,expires) VALUES(?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,int(time.time())+86400))
        return {'token':token,'user':self.one(db,'SELECT id,name,email FROM users WHERE id=?',(uid,))}
