"""Costruisce l'archivio SQLite dalle tabelle lasciate in $WORK da extract.sh.

Uso: WORK=<cartella> build.py <file.sqlite> <nome dell'archivio MusicBrainz>
Lavora a blocchi: con MEMORY=2GB e THREADS=2 bastano circa 2,2 GB di memoria e 6 GB di disco.
"""
import os, resource, sqlite3, sys, time
import duckdb
FORMAT=1  # da alzare quando lo schema cambia e chi legge non lo capirebbe più (una colonna in fondo non conta): chi legge l'archivio lo controlla
D=os.environ['WORK'].rstrip('/')+'/'; p,dump=sys.argv[1:3]; t0=time.time()
def log(*a): print(f"{time.time()-t0:6.0f}s",*a,f"[mem {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1e6:.1f}GB]",flush=True)
c=duckdb.connect(D+'work.duckdb'); c.execute(f"set memory_limit='{os.environ.get('MEMORY','2GB')}'; set temp_directory='{D}tmp'; set threads={int(os.environ.get('THREADS',2))}; set preserve_insertion_order=false")
c.execute(r"create or replace macro norm(s) as trim(regexp_replace(lower(strip_accents(s)),'[^a-z0-9]+',' ','g'))")
c.execute("create or replace macro akey(s) as array_to_string(list_sort(string_split(norm(s),' ')),' ')")
def T(n,q): c.execute(f"create or replace table {n} as {q}"); log(n,c.execute(f'select count(*) from {n}').fetchone()[0])
def load(t,sel):
    ncol=open(D+t,'rb').readline().count(b'\t')+1
    cols='{'+','.join(f"'c{i}':'VARCHAR'" for i in range(ncol))+'}'
    T(t,f"select {sel} from read_csv('{D}{t}',delim='\t',header=false,quote='',escape='',nullstr='\\N',columns={cols},max_line_size=4000000)"); os.remove(D+t)
def P(n,q,N=16):
    c.execute(f"create or replace table {n} as {q.replace('@',str(N)+'=0')}")
    for p in range(1,N): c.execute(f"insert into {n} {q.replace('@',str(N)+'='+str(p))}")
    c.execute('checkpoint'); log(n,c.execute(f'select count(*) from {n}').fetchone()[0])
def drop(*t):
    for x in t: c.execute(f'drop table {x}')
load('medium','c0::int id,c1::int release'); load('release','c0::int id,c1::int rg,c2::int status')
load('release_country','c0::int release,c1::int area,c2::int y,c3::int m,c4::int d'); load('release_unknown_country','c0::int release,c1::int y,c2::int m,c3::int d')
load('release_group','c0::int id,c1::uuid gid,c2 name,c3::int ac,c4::int type'); load('release_group_secondary_type_join','c0::int rg')
T('dd',"select release,min(y*10000+coalesce(m,99)*100+coalesce(d,99)) dt from (select * exclude(area) from release_country union all select * from release_unknown_country) where y is not null group by 1")
load('iso_3166_1','c0::int area,c1 code')
# nazioni delle edizioni: né «Europa» e «tutto il mondo» (XE, XW), né le uscite digitali elencate in decine di Paesi
T('nz',"select release,list(distinct area::int) cs from release_country join iso_3166_1 using(area) where code not in ('XE','XW') group by 1 having count(*)<=30")
T('rel',"""select r.id,r.rg,dd.dt,((case when coalesce(r.status,1)<>1 then 4 else 0 end)+(case when s.rg is not null then 2 else 0 end)+(case when coalesce(g.type,0) in (1,2,3) then 0 else 1 end))::tinyint rk,nz.cs
 from release r join release_group g on g.id=r.rg left join (select distinct rg from release_group_secondary_type_join) s on s.rg=r.rg left join dd on dd.release=r.id left join nz on nz.release=r.id""")
drop('release','release_country','release_unknown_country','release_group_secondary_type_join','dd','nz')
load('track','c0::int recording,c1::int medium')
# le tre migliori uscite per la copertina: posto unico = grado, data, gruppo
c.execute("create or replace macro spot(rk,dt,rg) as (rk::bigint*100000000+coalesce(dt,99999999))*16777216+rg")
P('rs',"select t.recording,min(l.dt) dt,min(spot(l.rk,l.dt,l.rg),3) sp,count(*)::int n,flatten(list(l.cs) filter (where l.cs is not null)) cs from track t join medium m on m.id=t.medium join rel l on l.id=m.release where t.recording%@ group by 1")
drop('track','medium')
load('link','c0::int id,c1::int lt'); load('link_type','c0::int id,c1 name'); load('l_recording_work','c0::int link,c1::int recording,c2::int work')
T('rw',"select l.recording,min(l.work) work from l_recording_work l join link k on k.id=l.link join link_type t on t.id=k.lt and t.name='performance' group by 1"); drop('l_recording_work')
load('recording','c0::int id,c1::uuid gid,c2 name,c3::int ac,c4::int ms')
P('src',"select r.ac,norm(r.name) tk,r.name nm,s.dt,s.sp,s.n,s.cs,rw.work,(round(r.ms/1000.0))::int len,r.id rec from recording r join rs s on s.recording=r.id left join rw on rw.recording=r.id where norm(r.name)<>'' and r.id%@")
T('gid',"select id,gid from recording"); drop('recording','rs','rw')
P('gs',"select g.ac,norm(g.name) tk,min(l.dt) dt,min(spot(l.rk,l.dt,l.rg),3) sp from release_group g join rel l on l.rg=g.id where g.ac%@ group by 1,2"); drop('rel')
P('a1',"select ac,tk,arg_max(nm,n) nm,min(dt) dt,min(sp[1]) s1,min(sp[2]) s2,min(sp[3]) s3,sum(n)::int n,arg_max(len,n) len,arg_max(rec,(n,-rec)) rec,flatten(list(cs) filter (where cs is not null)) cs from src where ac%@ group by ac,tk")
# un brano può avere più opere (originale, traduzione, adattamento): vale quella delle incisioni più pubblicate
P('wk',"select ac,tk,arg_max(work,(wn,-work)) work,max(wn)::int wn from (select ac,tk,work,sum(n) wn from src where work is not null and ac%@ group by ac,tk,work) group by ac,tk"); drop('src')
P('one',"""select a.ac,a.tk,a.nm,least(a.dt,g.dt) dt,list_sort(list_distinct(list_filter([a.s1,a.s2,a.s3]||coalesce(g.sp,[]),lambda x: x is not null)))[1:3] sp,a.n,wk.work,wk.wn,a.len,a.rec,a.cs from a1 a left join gs g on g.ac=a.ac and g.tk=a.tk left join wk on wk.ac=a.ac and wk.tk=a.tk where a.ac%@"""); drop('a1','gs','wk')
load('artist_credit_name','c0::int ac,c1::int pos,c2::int aid,c3 name'); load('artist_credit','c0::int id,c1 name')
T('acn',"select ac,aid,count(*) over (partition by ac)::int parts from (select distinct ac,aid from artist_credit_name)")
# solista prima dei duetti; anno più vecchio fra le versioni della stessa opera dello stesso artista
P('two',"""select aid,tk,arg_min(nm,(parts>1,-n)) nm,arg_min(ac,(parts>1,-n)) ac,min(dt) dt,min(sp[1]) s1,min(sp[2]) s2,min(sp[3]) s3,arg_min(work,(parts>1,-wn)) filter (where work is not null) work,sum(n)::int n,arg_min(len,(parts>1,-n)) len,arg_min(rec,(parts>1,-n)) rec,flatten(list(cs) filter (where cs is not null)) cs from one join acn using(ac) where aid%@ group by aid,tk"""); drop('one')
P('wy',"select aid,work,min(dt) dt from two where work is not null and aid%@ group by 1,2")
P('fin',"select two.*exclude(dt),(least(two.dt,wy.dt)//10000)::smallint y from two left join wy using(aid,work) where two.aid%@"); drop('two','wy')
load('artist','c0::int id,c1 name,c2::int area'); load('artist_alias','c0::int artist,c1 name')
T('nu',"""select akey(name) k,id aid,0::tinyint p from artist union all select akey(name),artist,1 from artist_alias union all select akey(name),aid,0 from (select distinct name,aid from artist_credit_name)
  union all select akey(a.name),n.aid,0 from artist_credit a join artist_credit_name n on n.ac=a.id and n.pos=0""")
# artisti noti con i nomi usati nei file: intero (alias 0), cognome o «t ferro» (1), solo il nome (2). Così «stop dimentica t.ferro.mid» si riconosce
T('big',"select aid,sum(n)::int n from fin group by 1 having sum(n)>=10")
T('kw',"select aid,n,string_split(name,' ') w from (select id aid,norm(name) name from artist union select aid,norm(name) from artist_credit_name) join big using(aid) where name<>''")
T('who',"""select array_to_string(list_sort(w),' ') k,aid,min(alias)::tinyint alias from (
 select w,aid,0 alias from kw where len(w)>1 or n>=50
 union all select w[2:],aid,1 from kw where n>=50 and len(w) between 2 and 4
 union all select w[-1:],aid,1 from kw where n>=50 and len(w) between 2 and 4
 union all select [w[1][1]]||w[2:],aid,1 from kw where n>=50 and len(w) between 2 and 4
 union all select w[1:1],aid,2 from kw where n>=50 and len(w) between 2 and 4
 union all select string_split(norm(a.name),' '),n.aid,0 from artist_credit a join artist_credit_name n on n.ac=a.id and n.pos=0 join (select ac from acn where parts between 2 and 3 group by 1) m on m.ac=a.id join big on big.aid=n.aid) group by 1,2 having k<>''"""); drop('big','kw')
P('nm',"select k,aid,min(p) p from nu where k<>'' and hash(k)%@ group by k,aid"); drop('nu'); drop('artist_alias','artist_credit_name','acn')
load('l_artist_work','c0::int link,c1::int artist,c2::int work'); load('work_language','c0::int work,c1::int lang'); load('language','c0::int id,c1 iso1,c2 name,c3 iso3')
T('au',"""select work,string_agg(name,', ' order by o,name) names from (select l.work,a.name,min(case t.name when 'composer' then 0 when 'writer' then 1 else 2 end) o from l_artist_work l join link k on k.id=l.link join link_type t on t.id=k.lt and t.name in ('composer','lyricist','writer','librettist') join artist a on a.id=l.artist group by 1,2) group by work""")
T('la',"select work,string_agg(distinct coalesce(iso1,iso3),',') langs from work_language join language l on l.id=lang group by work")
if os.path.exists(p): os.remove(p)
s=sqlite3.connect(p); s.executescript("pragma journal_mode=off; pragma synchronous=off; pragma page_size=8192; create table info(key text primary key,value text) without rowid; create table song(aid int,tk text,title text,ac int,y int,rg int,rg2 int,rg3 int,work int,n int,len int,countries text,mbid blob,primary key(aid,tk)) without rowid; create table nm(k text,aid int,p int,primary key(k,aid)) without rowid; create table who(k text,aid int,alias int,primary key(k,aid)) without rowid; create table rg(id integer primary key,gid blob); create table ac(id integer primary key,name text); create table work(id integer primary key,authors text,langs text)")
def cp(q,ins,change=None):
    r=c.execute(q)
    while b:=r.fetchmany(50000): s.executemany(ins,map(change,b) if change else b)
    s.commit(); log('scritta',ins.split()[2],round(os.path.getsize(p)/1e9,2),'GB')
CODE=dict(c.execute('select area,code from iso_3166_1').fetchall())
def countries(r):
    # prima la nazione dell'artista, poi le altre da quella con più edizioni: «IT,ES,DE»
    *rest,home,cs,gid=r; count={}
    for x in cs or (): count[x]=count.get(x,0)+1
    codes=[CODE[x] for x in sorted(count,key=lambda x:(x!=home,-count[x],CODE[x]))]
    if home in CODE and home not in count and CODE[home] not in ('XE','XW'): codes.insert(0,CODE[home])
    return *rest,','.join(codes) or None,gid
# codice della registrazione più pubblicata, per tutti: anche un successo può avere una sola uscita («Bellissimissima»)
M=c.execute('select max(aid) from fin').fetchone()[0]
for lo in range(0,M+1,M//16+1): cp(f"select aid,tk,nm,ac,y,s1%16777216,s2%16777216,s3%16777216,work,n,len,artist.area,cs,from_hex(replace(gid.gid::varchar,'-','')) from fin left join artist on artist.id=aid left join gid on gid.id=fin.rec where aid>={lo} and aid<{lo+M//16+1} order by aid,tk",'insert into song values(?,?,?,?,?,?,?,?,?,?,?,?,?)',countries)
cp("select id,from_hex(replace(gid::varchar,'-','')) from release_group where id in (select (s1%16777216)::int from fin union select (s2%16777216)::int from fin union select (s3%16777216)::int from fin) order by id",'insert into rg values(?,?)')
cp('select id,name from artist_credit where id in (select ac from fin) order by id','insert into ac values(?,?)')
cp('select k,aid,p from nm order by 1,2','insert into nm values(?,?,?)')
cp('select k,aid,alias from who order by 1,2','insert into who values(?,?,?)')
cp('select w.work,names,langs from (select distinct work from fin where work is not null) w left join au using(work) left join la using(work) where names is not null or langs is not null order by 1','insert into work values(?,?,?)')
s.executemany('insert into info values(?,?)',[('format',str(FORMAT)),('dump',dump),('data_date',open(D+'TIMESTAMP').read()[:10]),('songs',str(s.execute('select count(*) from song').fetchone()[0])),('source','MusicBrainz core data, CC0 1.0')])
s.commit(); s.close()
