import os, sqlite3, secrets, hashlib, hmac, time, json, re
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import urlparse
from pathlib import Path
import transport
ROOT=Path(__file__).resolve().parent
DB=ROOT/'agromart.db'
def db():
 c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute('PRAGMA foreign_keys=ON'); return c
def hashpw(p,s): return hashlib.pbkdf2_hmac('sha256',p.encode(),bytes.fromhex(s),310000).hex()
def init():
 with db() as c:
  c.executescript('''CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,email TEXT UNIQUE NOT NULL,name TEXT NOT NULL,role TEXT NOT NULL,salt TEXT NOT NULL,pw TEXT NOT NULL,active INTEGER DEFAULT 1);
  CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id INTEGER,csrf TEXT,expires REAL);
  CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY,seller_id INTEGER REFERENCES users(id),name TEXT,category TEXT,price INTEGER,stock INTEGER,description TEXT,approved INTEGER DEFAULT 0);
  CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY,buyer_id INTEGER REFERENCES users(id),seller_id INTEGER REFERENCES users(id),product_id INTEGER REFERENCES products(id),quantity INTEGER,total INTEGER,status TEXT DEFAULT 'Pending',created TEXT DEFAULT CURRENT_TIMESTAMP);
  CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor INTEGER,action TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);''')
  transport.init(c)
  if not c.execute("SELECT 1 FROM users WHERE role='ceo'").fetchone():
   email=os.environ.get('AGROMART_CEO_EMAIL'); pw=os.environ.get('AGROMART_CEO_PASSWORD')
   if not email or not pw or len(pw)<12: raise SystemExit('Set AGROMART_CEO_EMAIL and AGROMART_CEO_PASSWORD (at least 12 characters) before first start.')
   s=secrets.token_hex(16); c.execute('INSERT INTO users(email,name,role,salt,pw) VALUES(?,?,?,?,?)',(email.lower(),'CEO','ceo',s,hashpw(pw,s)))
def audit(c,u,a): c.execute('INSERT INTO audit(actor,action) VALUES(?,?)',(u,a))
class Handler(BaseHTTPRequestHandler):
 server_version='AgroMart/1.0'
 def log_message(self,*args): pass
 def send(self,status,data,ctype='application/json',cookie=None):
  b=json.dumps(data).encode() if ctype=='application/json' else data
  self.send_response(status); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(b))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('X-Frame-Options','DENY'); self.send_header('Referrer-Policy','same-origin'); self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
  if cookie: self.send_header('Set-Cookie',cookie)
  self.end_headers(); self.wfile.write(b)
 def session(self,c):
  try:
   ck=SimpleCookie(self.headers.get('Cookie','')); token=ck['agro_session'].value
   return c.execute('SELECT u.id,u.name,u.email,u.role,u.active,s.csrf FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.token=? AND s.expires>? AND u.active=1',(hashlib.sha256(token.encode()).hexdigest(),time.time())).fetchone()
  except (KeyError,ValueError): return None
 def do_GET(self):
  path=urlparse(self.path).path
  if path in ['/','/app.js','/style.css']:
   f=ROOT/({'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[path]); self.send(200,f.read_bytes(),{'/':'text/html; charset=utf-8','/app.js':'text/javascript','/style.css':'text/css'}[path]); return
  if not path.startswith('/api/'): self.send(404,{'error':'Not found'}); return
  with db() as c:
   u=self.session(c)
   if path=='/api/me': self.send(200,{'user':dict(u) if u else None}); return
   if not u: self.send(401,{'error':'Sign in first'}); return
   if path=='/api/data':
    role=u['role']; uid=u['id']; out={}
    if role=='ceo':
     out['users']=[dict(r) for r in c.execute('SELECT id,name,email,role,active FROM users ORDER BY id DESC')]; out['products']=[dict(r) for r in c.execute('SELECT p.*,u.name seller FROM products p JOIN users u ON u.id=p.seller_id ORDER BY p.id DESC')]; out['orders']=[dict(r) for r in c.execute('SELECT o.*,p.name product,b.name buyer,s.name seller FROM orders o JOIN products p ON p.id=o.product_id JOIN users b ON b.id=o.buyer_id JOIN users s ON s.id=o.seller_id ORDER BY o.id DESC')]; out['audit']=[dict(r) for r in c.execute('SELECT * FROM audit ORDER BY id DESC LIMIT 30')]
    elif role=='seller':
     out['products']=[dict(r) for r in c.execute('SELECT * FROM products WHERE seller_id=? ORDER BY id DESC',(uid,))]; out['orders']=[dict(r) for r in c.execute('SELECT o.*,p.name product,b.name buyer FROM orders o JOIN products p ON p.id=o.product_id JOIN users b ON b.id=o.buyer_id WHERE o.seller_id=? ORDER BY o.id DESC',(uid,))]
    elif role in ('buyer','client'):
     out['products']=[dict(r) for r in c.execute('SELECT p.*,u.name seller FROM products p JOIN users u ON u.id=p.seller_id WHERE p.approved=1 AND u.active=1 AND p.stock>0 ORDER BY p.id DESC')]; out['orders']=[dict(r) for r in c.execute('SELECT o.*,p.name product FROM orders o JOIN products p ON p.id=o.product_id WHERE o.buyer_id=? ORDER BY o.id DESC',(uid,))]
    out.update(transport.data(c,u)); self.send(200,out); return
  self.send(404,{'error':'Not found'})
 def do_POST(self):
  path=urlparse(self.path).path
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n<1 or n>20000: raise ValueError('Invalid request size')
   if self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('JSON required')
   origin=self.headers.get('Origin')
   if origin and urlparse(origin).netloc!=self.headers.get('Host'): raise ValueError('Invalid origin')
   d=json.loads(self.rfile.read(n));
   if not isinstance(d,dict): raise ValueError('Invalid request')
   with db() as c:
    u=self.session(c)
    if path in ['/api/login','/api/register']:
     email=str(d.get('email','')).strip().lower(); pw=str(d.get('password',''))
     if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254 or not 12<=len(pw)<=128: raise ValueError('Enter a valid email and a password of 12–128 characters')
     if path=='/api/register':
      role=d.get('role'); name=str(d.get('name','')).strip()[:100]
      if role not in ('buyer','seller','client','driver') or not name: raise ValueError('Name and valid account type required')
      s=secrets.token_hex(16); c.execute('INSERT INTO users(email,name,role,salt,pw) VALUES(?,?,?,?,?)',(email,name,role,s,hashpw(pw,s))); uid=c.execute('SELECT last_insert_rowid()').fetchone()[0]; audit(c,uid,'Account registered')
     else:
      row=c.execute('SELECT * FROM users WHERE email=? AND active=1',(email,)).fetchone()
      if not row or not hmac.compare_digest(hashpw(pw,row['salt']),row['pw']): self.send(401,{'error':'Invalid credentials'}); return
      uid=row['id']; audit(c,uid,'Signed in')
     token=secrets.token_urlsafe(32); csrf=secrets.token_urlsafe(24); c.execute('INSERT INTO sessions VALUES(?,?,?,?)',(hashlib.sha256(token.encode()).hexdigest(),uid,csrf,time.time()+86400)); c.execute('DELETE FROM sessions WHERE expires<?',(time.time(),)); cookie='agro_session='+token+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400'+('; Secure' if os.environ.get('AGROMART_HTTPS')=='1' else ''); self.send(200,{'ok':True},cookie=cookie); return
    if not u: self.send(401,{'error':'Sign in first'}); return
    if not hmac.compare_digest(self.headers.get('X-CSRF-Token',''),u['csrf']): self.send(403,{'error':'Invalid security token'}); return
    uid=u['id']; role=u['role']
    if path=='/api/logout':
     ck=SimpleCookie(self.headers.get('Cookie','')); c.execute('DELETE FROM sessions WHERE token=?',(hashlib.sha256(ck['agro_session'].value.encode()).hexdigest(),)); self.send(200,{'ok':True},cookie='agro_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict'); return
    if path in ('/api/quote','/api/rates','/api/trips','/api/driver-approve','/api/dispatch','/api/trip-status'):
     result=transport.post(c,u,path,d,audit)
     self.send(200 if result else 403,result or {'error':'Not permitted'}); return
    if path=='/api/products' and role=='seller':
     name=str(d.get('name','')).strip()[:100]; cat=str(d.get('category','')).strip()[:60]; desc=str(d.get('description','')).strip()[:500]; price=int(d.get('price',0)); stock=int(d.get('stock',0))
     if not name or not cat or not 1<=price<=100000000 or not 1<=stock<=1000000: raise ValueError('Invalid product details')
     c.execute('INSERT INTO products(seller_id,name,category,price,stock,description) VALUES(?,?,?,?,?,?)',(uid,name,cat,price,stock,desc)); audit(c,uid,'Submitted product '+name)
    elif path=='/api/approve' and role=='ceo':
     pid=int(d['id']); approved=int(d['approved']);
     if approved not in (0,1): raise ValueError('Invalid approval')
     c.execute('UPDATE products SET approved=? WHERE id=?',(approved,pid)); audit(c,uid,'Changed product approval '+str(pid))
    elif path=='/api/user' and role=='ceo':
     target=int(d['id']); active=int(d['active']);
     if target==uid or active not in (0,1): raise ValueError('Cannot change this account')
     c.execute('UPDATE users SET active=? WHERE id=?',(active,target)); audit(c,uid,'Changed account status '+str(target))
    elif path=='/api/order' and role in ('buyer','client'):
     pid=int(d['id']); qty=int(d['quantity']);
     if not 1<=qty<=10000: raise ValueError('Invalid quantity')
     c.execute('BEGIN IMMEDIATE'); p=c.execute('SELECT p.* FROM products p JOIN users u ON u.id=p.seller_id WHERE p.id=? AND p.approved=1 AND u.active=1',(pid,)).fetchone()
     if not p or p['stock']<qty: raise ValueError('Product unavailable or insufficient stock')
     c.execute('UPDATE products SET stock=stock-? WHERE id=?',(qty,pid)); c.execute('INSERT INTO orders(buyer_id,seller_id,product_id,quantity,total) VALUES(?,?,?,?,?)',(uid,p['seller_id'],pid,qty,qty*p['price'])); audit(c,uid,'Placed order')
    elif path=='/api/status' and role=='seller':
     oid=int(d['id']); status=d.get('status');
     if status not in ('Accepted','Dispatched','Delivered'): raise ValueError('Invalid status')
     row=c.execute('SELECT status FROM orders WHERE id=? AND seller_id=?',(oid,uid)).fetchone(); transitions={'Pending':'Accepted','Accepted':'Dispatched','Dispatched':'Delivered'}
     if not row or transitions.get(row['status'])!=status: raise ValueError('Invalid order transition')
     c.execute('UPDATE orders SET status=? WHERE id=?',(status,oid)); audit(c,uid,'Updated order '+str(oid))
    else: self.send(403,{'error':'Not permitted'}); return
    self.send(200,{'ok':True})
  except sqlite3.IntegrityError: self.send(400,{'error':'Email already registered or invalid record'})
  except (ValueError,KeyError,TypeError,json.JSONDecodeError) as e: self.send(400,{'error':str(e)})
if __name__=='__main__':
 init(); host=os.environ.get('AGROMART_HOST','127.0.0.1'); port=int(os.environ.get('PORT','8000')); print(f'Agro Mart running at http://{host}:{port}',flush=True); ThreadingHTTPServer((host,port),Handler).serve_forever()
