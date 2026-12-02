import tempfile,unittest,concurrent.futures
from shopping.database.store import Store,StoreError

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Store(self.tmp.name)
        self.session=self.store.handle('login',{'email':'demo@local.test','password':'DemoShop42!'})
        self.uid=self.session['user']['id']
    def test_password_hash_and_session(self):
        self.assertNotIn('password',self.session['user'])
        self.assertEqual(self.store.handle('session',{'token':self.session['token']})['id'],self.uid)
        self.store.handle('logout',{'token':self.session['token']})
        self.assertIsNone(self.store.handle('session',{'token':self.session['token']}))
        with self.assertRaises(StoreError):self.store.handle('login',{'email':'demo@local.test','password':'wrong'})
    def test_checkout_is_atomic_and_idempotent(self):
        product=next(p for p in self.store.handle('catalog',{}) if p['id']=='headphones')
        self.store.handle('cart',{'user_id':self.uid,'product_id':'headphones','qty':2})
        data={'user_id':self.uid,'request_key':'retry-key-001','total':1}
        first=self.store.handle('checkout',data);again=self.store.handle('checkout',data)
        self.assertEqual(first['id'],again['id']);self.assertTrue(again['replayed'])
        self.assertEqual(first['total'],2*product['price'])
        self.assertEqual(next(p for p in self.store.handle('catalog',{}) if p['id']=='headphones')['stock'],product['stock']-2)
        self.assertEqual(len(self.store.handle('orders',{'user_id':self.uid})),1)
        self.assertEqual(self.store.handle('get_cart',{'user_id':self.uid})['items'],[])
    def test_cancel_restores_stock_once_and_checks_ownership(self):
        self.store.handle('cart',{'user_id':self.uid,'product_id':'headphones','qty':2})
        order=self.store.handle('checkout',{'user_id':self.uid,'request_key':'cancel-test-001'})
        with self.assertRaises(StoreError):self.store.handle('cancel_order',{'user_id':'someone-else','order_id':order['id']})
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda _:self.store.handle('cancel_order',{'user_id':self.uid,'order_id':order['id']}),range(2)))
        self.assertEqual(sum(not r['replayed'] for r in results),1)
        self.assertEqual(next(p for p in self.store.handle('catalog',{}) if p['id']=='headphones')['stock'],24)
        self.store.initialize()
        self.assertEqual(len(self.store.handle('catalog',{})),56)
        self.assertEqual(self.store.handle('orders',{'user_id':self.uid})[0]['status'],'demo_cancelled')
    def test_quantity_and_parameterization(self):
        for qty in [-1,11,True,1.5]:
            with self.assertRaises(StoreError):self.store.handle('cart',{'user_id':self.uid,'product_id':'headphones','qty':qty})
        with self.assertRaises(StoreError):self.store.handle('cart',{'user_id':self.uid,'product_id':"' OR 1=1 --",'qty':1})
        self.assertEqual(len(self.store.handle('catalog',{})),56)
    def test_orders_scoped_by_customer(self):
        other=self.store.handle('register',{'name':'Test','email':'other@local.test','password':'TestPass123!'})['user']['id']
        self.store.handle('cart',{'user_id':self.uid,'product_id':'bottle','qty':1})
        self.store.handle('checkout',{'user_id':self.uid,'request_key':'order-001'})
        self.assertEqual(self.store.handle('orders',{'user_id':other}),[])
    def test_concurrent_last_item_no_oversell(self):
        ids=[self.store.handle('register',{'name':'Buyer','email':f'buyer{i}@local.test','password':'TestPass123!'})['user']['id'] for i in range(3)]
        for uid in ids:self.store.handle('cart',{'user_id':uid,'product_id':'bottle','qty':1})
        db=self.store.connect();db.execute("UPDATE products SET stock=1 WHERE id='bottle'");db.commit();db.close()
        def buy(uid):
            try:return self.store.handle('checkout',{'user_id':uid,'request_key':'concurrent-001'})
            except StoreError:return None
        with concurrent.futures.ThreadPoolExecutor(3) as pool:results=list(pool.map(buy,ids))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(next(p for p in self.store.handle('catalog',{}) if p['id']=='bottle')['stock'],0)
    def test_failed_order_keeps_cart(self):
        self.store.handle('cart',{'user_id':self.uid,'product_id':'bottle','qty':1})
        db=self.store.connect();db.execute("UPDATE products SET stock=0 WHERE id='bottle'");db.commit();db.close()
        with self.assertRaises(StoreError):self.store.handle('checkout',{'user_id':self.uid,'request_key':'fail-001'})
        self.assertEqual(len(self.store.handle('get_cart',{'user_id':self.uid})['items']),1)
        self.assertEqual(len(self.store.handle('orders',{'user_id':self.uid})),0)
if __name__=='__main__':unittest.main()
