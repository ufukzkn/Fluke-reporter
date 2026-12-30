"""arayuz.html'deki saf işlevler gerçek dosyadan alınıp node ile çalıştırılır (node yoksa atlanır)."""
import pathlib
import json
import re
import shutil
import sqlite3
import subprocess
import unittest

from ortak import KOK
import arayuz_ortak as ao

NODE = shutil.which('node')
HTML = (KOK / 'arayuz.html').read_text(encoding='utf-8')
SIRA = ('esc', 'uniq', 'opts', 'qs', 'pdfu', 'TRC', 'sirala', 'ckAyir', 'ckUst', 'yerD', 'yerTam', 'yerUy', 'yerSade', 'trDuz', 'coklu', 'ozetSay', 'farkYaz', 'plUy', 'gunTr', 'tarAra', 'sure', 'dkYaz')


def tanim(ad):
    """İşlevin / sabitin satırları: tanım satırından, node'un kabul ettiği ilk tam ifadeye dek."""
    L = HTML.splitlines(); i = next((n for n, x in enumerate(L) if re.match(rf'((?:async )?function {ad}\(|const {ad}=)', x)), None)
    if i is None:
        raise AssertionError(f'arayuz.html içinde {ad} bulunamadı')
    son = next((n for n in range(i + 1, len(L)) if re.match(r'(function|const|let|var|async|/\*|//|document|window|\$|</script)', L[n])), len(L))
    return '\n'.join(L[i:son])


DONGU = """require('readline').createInterface({input:process.stdin}).on('line',s=>{let r;const{derle,kod}=JSON.parse(s);
try{r=derle?(new(require('vm').Script)(kod),{d:1}):{d:new Function(kod)()}}catch(e){r={hata:String(e.stack).slice(0,800)}}console.log(JSON.stringify(r))})"""


@unittest.skipUnless(NODE, 'node kurulu değil')
class Node(unittest.TestCase):
    """Tek node süreci: süreç açmak pahalı, her deneme satır satır aynı sürece gider."""
    @classmethod
    def setUpClass(cls):
        cls.n = subprocess.Popen([NODE, '-e', DONGU], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)); cls.addClassCleanup(cls.kapat)

    @classmethod
    def kapat(cls):
        cls.n.kill(); cls.n.stdin.close(); cls.n.stdout.close(); cls.n.wait(30)

    def calistir(self, kod, derle=False):
        self.n.stdin.write(json.dumps({'kod': kod, 'derle': derle}) + '\n'); self.n.stdin.flush(); r = json.loads(self.n.stdout.readline()); self.assertNotIn('hata', r); return r['d']


class Saf(Node):
    def js(self, *ifade, on=''):
        kod = "'use strict';" + '\n'.join(map(tanim, SIRA)) + f"\nconst V={{}},$=k=>V[k];const _PLK={{T1:{{ad:['x','y'],cekim:2,bolge_ad:'Fırın'}}}};{on}\nreturn [{','.join(ifade)}]"
        return self.calistir(kod)

    def test_tarih_ve_sure(self):
        self.assertEqual(self.js("gunTr('2026-07-01 10:05:09')", "gunTr('2026-07-01')", "gunTr('01.07.2026')", 'gunTr(null)'), ['01.07.2026 10:05', '01.07.2026', '01.07.2026', ''])
        self.assertEqual(self.js("tarAra('a','b')", "tarAra('b','a')", "tarAra('a','c')", on="V.a={value:'2026-01-02'};V.b={value:'2026-03-04'};V.c={value:''};"), [{'bas': '2026-01-02', 'bit': '2026-03-04'}] * 2 + [{'bas': '2026-01-02', 'bit': ''}])
        self.assertEqual(self.js('sure(null)', 'sure(0)', 'sure(59.4)', 'sure(60)', 'sure(3599)', 'sure(3900)', 'dkYaz(89)', 'dkYaz(90)', 'dkYaz(9000)'), ['—', '0 sn', '59 sn', '1 dk', '1 sa 00 dk', '1 sa 05 dk', '89 sn önce', '2 dk önce', '2,5 sa önce'])

    def test_yakinlastirma_elle_yazilir(self):
        kod = tanim('zumYaz').replace('async function', 'function').replace('await ', '') + """
let _zum=125,m='';const toast=t=>m=t,zumBak=z=>_zum=z;return ['130','%90','9999','3','abc','-5','100,4'].map(v=>{m='';const e={value:v};zumYaz(e);return [e.value,!!m]})"""
        self.assertEqual(self.calistir(kod), [[130, False], [90, False], [500, True], [25, True], [25, True], [25, True], [100, False]])

    def test_kacis_ve_adres(self):
        self.assertEqual(self.js('''esc(`<a href="x">&'`)''', 'esc(null)', 'esc(0)', "qs({a:'',b:null,c:0,d:'ü &'})", "pdfu('A/B ü')", "opts(['<x>','y'],'Hepsi','y')", "uniq(['ş','s','','z',null,'s','ç'])"),
                         ['&lt;a href=&quot;x&quot;&gt;&amp;&#39;', '', '0', 'c=0&d=%C3%BC+%26', 'rapor/A%2FB%20%C3%BC/rapor.pdf', '<option value="">Hepsi</option><option>&lt;x&gt;</option><option selected>y</option>', ['ç', 's', 'ş', 'z']])

    def test_isaret_elemanin_yerini_yazar(self):   # çekim ve pano sayfası aynı tabloyu kullanır; yer yazılmazsa işaret yeni modelde kaybolur (elle.py)
        kod = '\n'.join(map(tanim, ('esc', 'nktUy', 'isrVar', 'satirAn', 'yerY', 'kapaliL', 'yanDerece', 'bulguTablo'))) + """
const pill=x=>x,SC={},gerekce=x=>x,isrD=()=>'',isrSev=()=>'';
const a={spots:[],dets:[{},{ir:[1,2,3,4]}],findings:[{sev:'Acil',eleman:'Kontaktör #2',no:2,tmax:80,aciklama:''}],elle_karar:[{karar:'seviye',no:2,ad:'Kontaktör #2',not_ad:'Kontaktör #7'}]};
return [false,true].map(dt=>bulguTablo('s',a,[{durum:'açık',etiket:'Seviye',metin:'Kontaktör #7 (80 °C, İzle): seviye Acil'}],undefined,dt)).map(h=>[h.includes('data-m="Kontaktör #2 (80 °C, Acil) · yer [1, 2, 3, 4]"'),h.includes('✓ Seviye')])"""
        self.assertEqual(self.calistir(kod), [[True, True], [True, True]])

    def test_coklu_secim_sunucuyla_ayni(self):
        d = ('', 'a', 'a|b', '!a', '!a|b', '!', 'yok'); js = self.js(*[f"['a','b','c'].filter(ckUy({json.dumps(x)}))" for x in d]); db = sqlite3.connect(':memory:'); self.addCleanup(db.close); db.execute('CREATE TABLE t(k)'); db.executemany('INSERT INTO t VALUES(?)', [('a',), ('b',), ('c',)])
        for x, j in zip(d, js):
            q, a = ao.coklu_kosul(x, lambda y: ('k=?', [y])); self.assertEqual([r[0] for r in db.execute(f'SELECT k FROM t WHERE {q} ORDER BY k', a)], j, x)
        self.assertEqual(self.js("ckTek('a')", "ckTek('!a')", "ckTek('a|b')", "ckTek('')"), [True, False, False, False]); h = self.js("coklu('ab','Alan',['x<',['d','Ad'],[null,'Başlık']])")[0]; [self.assertIn(p, h) for p in ('id="ab"', 'data-d="x&lt;"', '<div class="ck-b">Başlık</div>', 'data-q="ad"')]

    def test_yer_secimi(self):
        on = "const OPT={alanlar:[['A','x','1'],['A','x','2'],['A','x',''],['A','y',''],['B','z','']]};const say=v=>OPT.alanlar.filter(r=>yerUy(v)(...r)).length;"
        D = ('', 'A', 'A>x', 'A>x>1', 'A>x>', 'A>x>1|B', '!A', '!A>x>1', 'A>y|B>z', 'A>'); self.assertEqual(self.js(*[f'say({v!r})' for v in D], on=on), [5, 4, 3, 1, 1, 2, 1, 4, 2, 0])
        self.assertEqual(self.js("yerSade(OPT.alanlar)", "yerSade(OPT.alanlar.slice(0,4))", "yerSade(OPT.alanlar.slice(0,3))", "yerSade(OPT.alanlar.slice(1,3))", "yerSade([['A','x','1'],['B','z','']])", "yerD('A','','')", "yerD('A','x','1')", "yerD('','','')", "['A>x','A>x>1','B'].filter((x,_,S)=>!ckUst(x,S))", on=on),
                         ['', 'A', 'A>x', 'A>x>2|A>x>', 'A>x>1|B', 'A', 'A>x>1', '', ['A>x', 'B']])

    def test_kilavuz_cubugu_bolumlerle_ayni(self):
        """Üstte kalan çubuğun bölümleri sayfadakilerle aynı sırada; bölüm eklenip çubukta unutulursa yanlış yere gider."""
        s = (pathlib.Path(__file__).resolve().parents[1] / 'arayuz.html').read_text(encoding='utf-8')
        kv = re.search(r"const KV=(\[\[.*?\]\]);", s).group(1); cubuk = re.findall(r"\['(kv-\w)',", kv)
        self.assertEqual(cubuk, re.findall(r'<section id="(kv-\w)">', s)); self.assertGreater(len(cubuk), 5)
        self.assertLessEqual(set(re.findall(r"\['(kv-\w)','", s)), set(cubuk))

    def test_arama_katlamasi_sunucuyla_ayni(self):
        M = ['FIRIN', 'fırın', 'Ü2-90001', 'ÖÇŞĞ öçşğ', 'İzle', 'çift  boşluk\t', 'â î û']; js = self.js(*[f'trDuz({json.dumps(m)})' for m in M]); self.assertEqual(js, ['firin', 'firin', 'u2-90001', 'ocsg ocsg', 'izle', 'cift bosluk', 'a i u'])
        db = sqlite3.connect(':memory:'); self.addCleanup(db.close)
        for m, j in zip(M, js):   # arama kutusuna yazılan her metin sunucuda da kendini bulur
            for ara in (m, j):
                q, a = ao.metin_kosulu(ara, ['k']); self.assertEqual(db.execute(f'SELECT 1 FROM (SELECT ? k) WHERE {q}', (' '.join(m.split()), *a)).fetchall(), [(1,)], (m, ara))

    def test_siralama(self):
        on = "const O=(r,sd)=>{const o={rows:[...r],orig:r,sk:0,sd,sorts:[x=>x]};sirala(o);return o.rows};"; self.assertEqual(self.js("O([10,9,null,100],1)", "O([10,9,null,100],-1)", "O(['P10','P9','','ş','s'],1)", "(()=>{const o={rows:[2,1],orig:[1,2],sk:null,sorts:[]};sirala(o);return o.rows})()", on=on), [[9, 10, 100, None], [100, 10, 9, None], ['P9', 'P10', 's', 'ş', ''], [1, 2]])

    def test_yeni_cekim_farki(self):
        on = "const S=(...p)=>ozetSay({durum:p.map(([k,n])=>({anahtar:k,cekim:n}))});"; r = self.js("farkYaz(S(['a',1],['b',2]),S(['a',4],['b',2],['c',1]))", "farkYaz(S(['a',1]),S(['a',1]))", on=on); self.assertRegex(str(r[0]), r'4 .*2 pano'); self.assertNotEqual(r[0], r[1])

    def test_pano_listesi_suzgeci(self):
        r = "{kod:'Ü2-1',t:'T1',ad:'Ad'}"; b = "{kod:'',t:'T9',ad:'Ad'}"; self.assertEqual(self.js(*[f"plUy({q!r},{c!r})({x})" for x, q, c in ((r, 'firin', ''), (r, 'u2-1', 'var'), (r, '', 'yok'), (r, '', 'cift'), (b, '', 'yok'), (b, '', 'eksik'), (b, 'zzz', ''))]), [True, True, False, True, True, True, False])


class Liste(Node):
    ON = "const _s={};const sessionStorage={getItem:k=>_s[k]??null,setItem:(k,v)=>{_s[k]=String(v)}},localStorage=sessionStorage,window={};\n"

    def test_sonraki_pano_ekrandaki_sirayi_izler(self):
        self.assertEqual(self.calistir(self.ON + '\n'.join(map(tanim, ('panoSira', 'panoYan'))) + """
panoSira(['Ü2-9','Ü2-1','Ü2-9',"P'5"].map(pano=>({grup:'G',pano})));return ['Ü2-9','Ü2-1'].map(kod=>{const y=panoYan({grup:'G',kod});return [y.i,y.n,y.ad,y.son.includes("'")]})"""), [[0, 3, 'Ü2-1', False], [1, 3, "P'5", False]])

    def test_gruplama_rapordan_cekim_dusurmez(self):   # "Panoya göre grupla" açıkken panonun yalnız bir çekimi rapora giriyordu (30.12.2026)
        for g in ('#agr', '#apg'):
            kod = self.ON + '\n'.join(map(tanim, ('uniq', 'SEVR', 'SEVB', 'ckAyir', 'panoSira', 'sonucYaz'))) + """
const PG={},SINIR=9,KESIK={},CKS=[0,0],AD={};let AR=[],govde;const el={'#GR':{checked:true}};const $=s=>el[s]??={value:'',checked:false};const bos=()=>{};const tamYok=bos,cipCiz=bos,suzVar=bos,suzKaydet=bos,tarAra=bos,qs=bos,pgBas=bos,paged=k=>PG[k]={},cpuSec=bos,isGit=bos;
const V=[['P1','a','Acil'],['P1','b','Acil'],['P2','d','İzle']].map(([pano,sha,sev])=>({grup:'G',pano,sha,sev,tmax:9,yol:pano+sha}));const al_=async()=>V;
""".replace('#GR', g) + tanim('al').replace('async function', 'function').replace("await J('api/ara?'+qs(p))", 'V.map(r=>({...r}))') + '\n' + tanim('aramaUret').replace('async function', 'function').replace("await dlg(", '(').replace('await istek(', '(govde=') + '\nal();const n=AR.length;aramaUret();return [n,govde.yollar]'
            self.assertEqual(self.calistir(kod), [3 if g == '#agr' else 2, ['P1a', 'P1b', 'P2d']])

    def test_not_turu_ve_aciklamasi(self):
        kod = "const OPT={};" + next(x for x in HTML.splitlines() if 'const notTur=' in x) + '\n' + tanim('turYaz') + """
const el={'#nt':{value:'mcb',selectedIndex:0,options:[{text:'Otomat (MCB)'}]},'#nm':{value:'kutu [1, 2, 3, 4] —'},'#nsv':{value:''}};const $=s=>el[s],o=[];
turYaz();o.push(notTur({metin:el['#nm'].value}));el['#nm'].value+=' vidası gevşek';el['#nsv'].value='Acil';turYaz();o.push(el['#nm'].value,notTur({metin:el['#nm'].value}));el['#nt'].value='';turYaz();o.push(el['#nm'].value);return o"""
        self.assertEqual(self.calistir(kod), ['Otomat (MCB)', 'kutu [1, 2, 3, 4] — vidası gevşek · tür: Otomat (MCB) (mcb) · seviye Acil', 'Otomat (MCB)', 'kutu [1, 2, 3, 4] — vidası gevşek'])

    def test_adinda_kesme_isareti_olan_cekim_secilir(self):
        d = re.search(r'onchange="(sepC\(.*?\))"></td>', HTML)[1]; self.assertNotIn("replace(/'/g,\"\\\\'\")", HTML)
        self.assertEqual(self.calistir(tanim('esc') + f"""
const r={{sha:'s',yol:"F'3/1.IS2",pano:"P'3"}},a=`{d}`.replace(/&#39;/g,"'").replace(/&quot;/g,'"');let c;new Function('sepC',a.replace('this.checked','1'))((...x)=>c=x);return c"""), ['s', "F'3/1.IS2", "P'3", 1])


class Sozlesme(Node):
    def test_derece_okuma_olcegi(self):   # kutular kamera ekranındaysa W=640'tır, dönüşüm yine 1280×960'a göredir (fluke_rapor.to_ir)
        kod = """let ok=[];const bos=()=>{},rd={style:{}},st={getBoundingClientRect:()=>({left:0,top:0,width:100,height:100})},f={dataset:{},addEventListener:bos,querySelector:s=>s==='.st'?st:rd,parentNode:{querySelector:()=>null},getBoundingClientRect:()=>({left:0,top:0})};
const sicaklik=(x,y)=>{ok=[x,y];return null},IX={hz:1,a:{W:640,H:480,affine:[.6,10,.6,20]}},imlec=bos;""" + tanim('figBagla') + "\nfigBagla(f,'v');f.onmousemove({clientX:50,clientY:50});return ok.map(Math.round)"
        self.assertEqual(self.calistir(kod), [394, 308])
        kod = kod.replace("figBagla(f,'v')", "figBagla(f,'t',{tw:848,a:IX.a})").replace('width:100,height:100', 'width:848,height:636')   # pano sayfası: termalin sağında ölçek var, görsel ortalanmış
        self.assertEqual(self.calistir(kod.replace('clientX:50,clientY:50', 'clientX:400,clientY:230')), [400, 200])

    def test_iki_resim_arasi_konum(self):   # imleç ve çizilen kutu öteki resimde: gidiş-dönüş aynı yer; hizalama yoksa hiç gösterilmez
        kod = "const IX={hz:1,a:{W:640,H:480,affine:[.6,10,.5,20]}};" + tanim('esle') + "\nconst t=esle('v',320,240),v=esle('t',...t);IX.hz=0;return [...t,...v.map(Math.round),esle('v',1,1)]"
        self.assertEqual(self.calistir(kod), [394, 260, 320, 240, None])

    def test_betik_derlenir(self):
        for i, k in enumerate(re.findall(r'<script>(.*?)</script>', HTML, re.S)):
            with self.subTest(i):
                self.calistir(k, True)

    def test_dugmelerin_islevi_var(self):   # onclick="x()" yazılmış ama x kalmamış
        ad = {x for v in re.findall(r'\bon(?:click|change|input|toggle|submit|keydown)="([^"]*)"', HTML) for x in re.findall(r'(?<![.\w$])([A-Za-z_]\w*)\(', v)} - {'if', 'catch', 'fetch', 'setTimeout', 'encodeURIComponent', 'String', 'Number', 'confirm', 'scrollTo', 'open'}; self.assertGreater(len(ad), 40)
        self.assertEqual(sorted(a for a in ad if not re.search(rf'(function {a}\b|(?:const|let|var|,)\s*{a}\s*=|window\.{a}\s*=)', HTML)), [])


if __name__ == '__main__':
    unittest.main()
