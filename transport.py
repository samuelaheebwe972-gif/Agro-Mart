"""Transport extension. All prices in whole UGX; distance is user-entered km."""
import math
CATEGORIES=['Seeds & seedlings','Hay & animal feed','Manure & organic fertilizer','Fertilizer & soil inputs','Veterinary services','Farm tools & equipment','Raw materials','Livestock supplies','Other farm supplies']
VEHICLES=['Motorcycle','Pickup','Truck']
def init(c):
 c.executescript('''CREATE TABLE IF NOT EXISTS transport_rates(id INTEGER PRIMARY KEY, vehicle TEXT UNIQUE NOT NULL, base INTEGER NOT NULL, per_km INTEGER NOT NULL, per_kg INTEGER NOT NULL, active INTEGER NOT NULL DEFAULT 1);
 CREATE TABLE IF NOT EXISTS trips(id INTEGER PRIMARY KEY, requester INTEGER NOT NULL REFERENCES users(id), driver INTEGER REFERENCES users(id), pickup TEXT NOT NULL, dropoff TEXT NOT NULL, vehicle TEXT NOT NULL, distance REAL NOT NULL, weight REAL NOT NULL, cargo TEXT NOT NULL, price INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'Requested', created TEXT DEFAULT CURRENT_TIMESTAMP);
 CREATE TABLE IF NOT EXISTS driver_approval(user_id INTEGER PRIMARY KEY REFERENCES users(id), approved INTEGER NOT NULL DEFAULT 0);''')
 for v,b,k,w in [('Motorcycle',3000,1000,0),('Pickup',15000,2500,20),('Truck',40000,4000,35)]:
  c.execute('INSERT OR IGNORE INTO transport_rates(vehicle,base,per_km,per_kg) VALUES(?,?,?,?)',(v,b,k,w))
def number(v,lo,hi):
 n=float(v)
 if not math.isfinite(n) or not lo<=n<=hi: raise ValueError('Invalid distance or weight')
 return n
def quote(c,d):
 v=d.get('vehicle'); r=c.execute('SELECT * FROM transport_rates WHERE vehicle=? AND active=1',(v,)).fetchone()
 if not r: raise ValueError('Vehicle rate unavailable')
 km=number(d.get('distance'),0.1,2000); kg=number(d.get('weight'),0,100000)
 return math.ceil(r['base']+km*r['per_km']+kg*r['per_kg']),km,kg

def data(c,u):
 role=u['role']; uid=u['id']; out={'rates':[dict(r) for r in c.execute('SELECT * FROM transport_rates ORDER BY id')], 'categories':CATEGORIES}
 if role=='ceo':
  out['trips']=[dict(r) for r in c.execute('SELECT t.*,a.name requester_name,b.name driver_name FROM trips t JOIN users a ON a.id=t.requester LEFT JOIN users b ON b.id=t.driver ORDER BY t.id DESC')]
  out['drivers']=[dict(r) for r in c.execute("SELECT u.id,u.name,COALESCE(a.approved,0) approved FROM users u LEFT JOIN driver_approval a ON a.user_id=u.id WHERE u.role='driver' AND u.active=1")]
 elif role=='driver':
  a=c.execute('SELECT approved FROM driver_approval WHERE user_id=?',(uid,)).fetchone(); out['driver_approved']=bool(a and a[0]); out['trips']=[dict(r) for r in c.execute('SELECT * FROM trips WHERE driver=? ORDER BY id DESC',(uid,))]
 else:
  out['trips']=[dict(r) for r in c.execute('SELECT * FROM trips WHERE requester=? ORDER BY id DESC',(uid,))]
 return out

def post(c,u,path,d,audit):
 uid=u['id']; role=u['role']
 if path=='/api/quote' and role in ('buyer','client','seller','ceo'):
  price,_,_=quote(c,d); return {'price':price}
 if path=='/api/rates' and role=='ceo':
  v=d.get('vehicle'); vals=[]
  if v not in VEHICLES: raise ValueError('Invalid vehicle')
  for k in ('base','per_km','per_kg'):
   n=int(d[k]);
   if not 0<=n<=10000000: raise ValueError('Invalid rate')
   vals.append(n)
  active=int(d.get('active',1));
  if active not in (0,1): raise ValueError('Invalid status')
  c.execute('UPDATE transport_rates SET base=?,per_km=?,per_kg=?,active=? WHERE vehicle=?',(*vals,active,v)); audit(c,uid,'Updated transport rates '+v)
 elif path=='/api/trips' and role in ('buyer','client','seller'):
  price,km,kg=quote(c,d); pickup=str(d.get('pickup','')).strip()[:200]; dropoff=str(d.get('dropoff','')).strip()[:200]; cargo=str(d.get('cargo','')).strip()[:200]
  if not pickup or not dropoff or not cargo: raise ValueError('Pickup, destination and cargo required')
  c.execute('INSERT INTO trips(requester,pickup,dropoff,vehicle,distance,weight,cargo,price) VALUES(?,?,?,?,?,?,?,?)',(uid,pickup,dropoff,d['vehicle'],km,kg,cargo,price)); audit(c,uid,'Requested transport')
 elif path=='/api/driver-approve' and role=='ceo':
  target=int(d['id']); approved=int(d['approved']);
  if approved not in (0,1) or not c.execute("SELECT 1 FROM users WHERE id=? AND role='driver' AND active=1",(target,)).fetchone(): raise ValueError('Invalid driver')
  c.execute('INSERT INTO driver_approval VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET approved=excluded.approved',(target,approved)); audit(c,uid,'Changed driver approval '+str(target))
 elif path=='/api/dispatch' and role=='ceo':
  tid=int(d['id']); driver=int(d['driver']);
  if not c.execute("SELECT 1 FROM users u JOIN driver_approval a ON a.user_id=u.id WHERE u.id=? AND u.role='driver' AND u.active=1 AND a.approved=1",(driver,)).fetchone(): raise ValueError('Approved driver required')
  if c.execute("UPDATE trips SET driver=?,status='Assigned' WHERE id=? AND status='Requested'",(driver,tid)).rowcount!=1: raise ValueError('Trip not available')
  audit(c,uid,'Assigned transport '+str(tid))
 elif path=='/api/trip-status' and role=='driver':
  tid=int(d['id']); status=d.get('status'); a=c.execute('SELECT approved FROM driver_approval WHERE user_id=?',(uid,)).fetchone()
  if not a or not a[0]: raise ValueError('Driver approval required')
  t=c.execute('SELECT status FROM trips WHERE id=? AND driver=?',(tid,uid)).fetchone(); transitions={'Assigned':'Picked up','Picked up':'Delivered'}
  if not t or transitions.get(t['status'])!=status: raise ValueError('Invalid trip transition')
  c.execute('UPDATE trips SET status=? WHERE id=?',(status,tid)); audit(c,uid,'Updated transport '+str(tid))
 else: return None
 return {'ok':True}
