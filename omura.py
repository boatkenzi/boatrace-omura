"""大村公式サイト(予想サイト)の読み取り。HTML文字列を受け取り、値だけを返す(通信はしない)。

見た目用のclass名には頼らず、表の見出しと行の並びで読む。並びが想定と違うときは例外にして、値を推測しない。
"""
import re, unicodedata
from urllib.parse import parse_qs, urlparse
from bs4 import BeautifulSoup

LANES=set('123456')

def soup(html): return BeautifulSoup(html,'html.parser')
def nfkc(v): return unicodedata.normalize('NFKC',str(v or ''))
def clean(v): return re.sub(r'\s+',' ',nfkc(v)).strip()
def compact(v): return re.sub(r'\s+','',nfkc(v))
def text(node): return clean(node.get_text(' ',strip=True)) if node else ''
def number(v,low,high):
    s=compact(v).replace(',','').rstrip('%')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)',s): return None
    n=float(s);return n if low<=n<=high else None
def st(v):
    s=compact(v);m=re.fullmatch(r'([FL])0?\.?(\d{2})',s)
    return f'{m[1]}.{m[2]}' if m else number(s,0,1)
def label(node):
    """文字と画像の代替文字を、並び順のままつなぐ。"""
    if node is None: return ''
    out=[]
    for x in node.descendants:
        if getattr(x,'name',None)=='img': out.append(x.get('alt') or '')
        elif isinstance(x,str): out.append(x)
    return compact(''.join(out))
def cells(row): return row.find_all(['td','th'],recursive=False)
def rows_of(t): return [r for r in t.find_all('tr') if r.find_parent('table') is t]
def find_table(s, *words):
    """最初の2行に指定の見出しがすべてある、いちばん内側の表を返す。"""
    for t in s.find_all('table'):
        if t.find('table'): continue
        head=compact(' '.join(r.get_text(' ') for r in rows_of(t)[:2]))
        if all(w in head for w in words): return t
    raise ValueError('表が見つからない: '+'・'.join(words))
def need(d,what):
    if set(d)!=LANES: raise ValueError(what+': 6艇そろわない')
    return dict(sorted(d.items()))

def page_race(s, race):
    """「8R 予選 20:59」の表でレース番号を確かめる。"""
    for t in s.find_all('table'):
        r=rows_of(t)
        if len(r)==1:
            c=[compact(x.get_text()) for x in cells(r[0])]
            if len(c)>=3 and re.fullmatch(r'\d{1,2}R',c[0]) and re.fullmatch(r'\d{1,2}:\d{2}',c[-1]):
                if c[0]!=f'{race}R': raise ValueError('レースが違うページ')
                return {'title':c[1],'closed_at':c[-1]}
    raise ValueError('レース番号を確認できない')
def check_syussou(s, day, race):
    info=page_race(s,race)
    want=f'{int(day[5:7])}月{int(day[8:10])}日'
    picked=[compact(o.get_text()) for o in s.select('option[selected]')]
    if want not in picked or day.replace('-','') not in compact(s.get_text()): raise ValueError('日付が違うページ')
    return info
def check_kekka(s, day, race):
    page_race(s,race)
    picked=[compact(o.get_text()) for o in s.select('option[selected]')]
    if any(w not in picked for w in (f'{int(day[:4])}年',f'{int(day[5:7])}月',f'{int(day[8:10])}日')): raise ValueError('日付が違うページ')

INFO=re.compile(r'(\d{4})(\D+?)\((.+?)\)([AB][12])/(\d{2})歳/([\d.]+)kg')
def pair(c): return [clean(x) for x in c.stripped_strings]
def syussou(s, day, race):
    """出走表 -> entry, racer_stats, motors, boats, marks, legs, meeting, meeting_st"""
    t=find_table(s,'選手情報','今節成績','事故率')
    rows=[cells(r) for r in rows_of(t)];out=[{} for _ in range(8)]
    entry,racers,motors,boats,marks,legs,meeting,mst=out
    starts=[i for i,c in enumerate(rows) if len(c)>10 and re.fullmatch(r'[1-6]号艇',compact(c[1].get_text()))]
    if len(starts)!=6: raise ValueError('出走表: 6艇そろわない')
    for i in starts:
        block=rows[i:i+4];k=compact(block[0][1].get_text())[0]
        if k in entry or len(block)!=4: raise ValueError('出走表の並び')
        at=[]
        for c,word in zip(block,('R','進','ST','着')):
            p=[j for j,x in enumerate(c) if compact(x.get_text())==word]
            if not p or len(c)<p[0]+15: raise ValueError('今節成績の並び: '+word)
            at.append(p[0])
        a,b,c,d=block;r0,r1,r2,r3=at
        if r0!=9 or r1!=2 or r2!=6 or r3!=2 or len(a)!=r0+18: raise ValueError('出走表の列数')
        if [compact(a[5].get_text()),compact(b[0].get_text()),compact(c[2].get_text()),compact(d[0].get_text())]!=['出','伸','回','M']: raise ValueError('データ欄の並び')
        m=INFO.search(compact(a[3].get_text()))
        if not m: raise ValueError('選手情報')
        early=compact(a[-1].get_text())
        entry[k]={'registration':m[1],'name':m[2],'grade':m[4],'branch':m[3],'age':int(m[5]),'weight':float(m[6]),'early_race':early}
        nat,loc,mot,boat=pair(a[7]),pair(c[4]),pair(a[8]),pair(c[5])
        v=lambda x,i,lo,hi:number(x[i],lo,hi) if len(x)>i else None
        fl=''.join(f'{n}{int(x)}' for n,x in (('F',compact(a[4].get_text())),('L',compact(c[1].get_text()))) if x.isdigit() and int(x))
        racers[k]={'average_st':None,'national_win':v(nat,0,0,10),'national_2rate':v(nat,1,0,100),'local_win':v(loc,0,0,10),'local_2rate':v(loc,1,0,100),'f_l':fl,'accident_rate':number(a[-2].get_text(),0,20)}
        motors[k]={'no':v(mot,0,1,999),'two_rate':v(mot,1,0,100)};boats[k]={'no':v(boat,0,1,999),'two_rate':v(boat,1,0,100)}
        marks[k]={'former_racer':label(a[0]),'nikkan':label(c[0])}
        legs[k]={'出足':label(a[6]),'伸び足':label(b[1]),'回り足':label(c[3]),'モーター評価':number(d[1].get_text(),1,7)}
        mst[k]={'average_st':st(a[-3].get_text())};runs=[]
        for j in range(14):
            no,course,start,fin=(x[p+1+j] for x,p in zip(block,at))
            f=label(fin)
            if not f: continue
            link=fin.find('a');q=parse_qs(urlparse(link['href']).query) if link and link.get('href') else {}
            rno=number(no.get_text(),1,12);when=(q.get('day') or [''])[0]
            # 対象レース以後の結果は先読みになるので捨てる。日付が分からない結果も使わない。
            if not when or rno is None or (when,int(rno))>=(day.replace('-',''),int(race)): continue
            cn=compact(course.get_text())
            runs.append({'day':when,'race':int(rno),'finish':f,'course':int(cn) if cn in LANES else None,'st':st(start.get_text())})
        meeting[k]=runs
    if len({e['registration'] for e in entry.values()})!=6: raise ValueError('登録番号の重複')
    return tuple(need(x,'出走表') for x in out)

def comments(s, entry):
    """選手コメント。「(当日気配)」より後ろは当日のコメントとして分ける。"""
    t=find_table(s,'枠番','選手名','コメント','モーター');base={};latest={};score={}
    for r in rows_of(t):
        c=cells(r);k=compact(c[0].get_text()) if c else ''
        if k not in LANES or len(c)<4: continue
        check(entry,k,c[1]);a,_,b=text(c[2]).partition('(当日気配)')
        base[k]=a.strip();latest[k]=b.strip();m=re.search(r'([1-7])点',compact(c[3].get_text()));score[k]=int(m[1]) if m else None
    return need(base,'コメント'),latest,score
def all_comments(s):
    """全選手コメントのページ -> {登録番号: コメント}。レースのページにコメント欄がないときに使う。"""
    t=find_table(s,'選手名','コメント','モーター');out={}
    for r in rows_of(t):
        c=cells(r);a=r.find('a',href=re.compile(r'toban=\d{4}'))
        if a and len(c)>=3:
            i=next(j for j,x in enumerate(c) if a in x.descendants)
            out[re.search(r'toban=(\d{4})',a['href'])[1]]=text(c[i+1]).partition('(当日気配)')[0].strip()
    if not out: raise ValueError('全選手コメントがない')
    return out
def check(entry,k,node):
    if compact(node.get_text())!=compact(entry[k]['name']): raise ValueError('選手名が出走表と違う')

def section(s, start, stops):
    """見出しから次の見出しまでの文章。"""
    x=clean(s.get_text(' '));i=x.find(start)
    if i<0: raise ValueError('見出しがない: '+start)
    x=x[i+len(start):];ends=[j for j in (x.find(w) for w in stops) if j>=0]
    return x[:min(ends)] if ends else x
def prediction(s):
    """前日予想。買い目は画像で、代替文字がないため読まない。"""
    x=section(s,'前日予想',('全国コース別成績','枠番別過去10走'));y=compact(x);out={}
    for key,word in (('confidence','本命度'),('inner_escape_rate','イン逃げ率'),('lane_order_rate','進入枠なり率')):
        m=re.search(word+r':?(\d{1,3})%',y);out[key]=int(m[1]) if m else None
    if all(v is None for v in out.values()): raise ValueError('前日予想がない')
    m=re.search(r'進入枠なり率\s*:?\s*\d+%\s*(.*?)\s*(?:｜|\||IN\s|$)',x);out['comment']=m[1].strip() if m else ''
    for t in s.find_all('table'):
        r=rows_of(t)
        if len(r)==2 and 'スロー' in r[1].get_text() and 'ダッシュ' in r[1].get_text():
            e=re.sub(r'[^1-6|]','',label(r[0]));
            if sorted(e.replace('|',''))==list('123456'): out['entry']=e.replace('|','/')
    return out

def course_stats(s, entry):
    """全国コース別成績。その艇番と同じコースの値だけが載っている。"""
    t=find_table(s,'枠番','選手名','コース別3連率');rows=[cells(r) for r in rows_of(t)];out={}
    for i,c in enumerate(rows):
        k=compact(c[0].get_text()) if c else ''
        if k not in LANES or len(c)!=3 or i+1>=len(rows) or len(rows[i+1])!=3: continue
        check(entry,k,c[1]);v=[number(x,0,100) for x in c[2].stripped_strings];n=rows[i+1]
        top3=number(n[0].get_text(),0,100)
        # 「その他」が0%のときは欄ごと省かれる。3連率と合うときだけ0とみなす。
        if len(v)==3 and None not in v and top3 is not None and top3>=99.9 and abs(sum(v)-top3)<=3: v=v+[0.0]
        if len(v)!=4: v=[None]*4
        out[k]=[{'course':k,'finish_rates':v[:3],'other_rate':v[3],'top3_rate':top3,'average_st':st(n[1].get_text()),'start_rank':number(n[2].get_text(),1,6)}]
    m=re.search(r'(\d{4}年\d+月\d+日)\D{1,3}(\d{4}年\d+月\d+日)の値',compact(s.get_text()))
    if not out: raise ValueError('コース別成績がない')
    for k in LANES: out.setdefault(k,None)  # そのコースの成績がない選手は行が載らない
    return need(out,'コース別成績'),(f'{m[1]}〜{m[2]}' if m else '期間不明')

def last10(s, entry):
    """枠番別の過去10走。コースの空欄は枠なり。"""
    t=find_table(s,'枠番','選手名','10走','1走');rows=[cells(r) for r in rows_of(t)];out={}
    for i,c in enumerate(rows):
        k=compact(c[0].get_text()) if c else ''
        if k not in LANES or len(c)!=15: continue
        check(entry,k,c[1]);f,g=rows[i+1],rows[i+2]
        if compact(c[2].get_text())!='コース' or len(f)!=11 or len(g)!=11 or compact(f[0].get_text())!='着順' or compact(g[0].get_text())!='ST': raise ValueError('過去10走の並び')
        runs=[]
        for j in range(10):
            fin=label(f[j+1]);cn=compact(c[3+j].get_text());x=compact(g[j+1].get_text())
            if not fin or fin in ('-','―'): continue
            runs.append({'runs_ago':10-j,'course':int(cn) if cn in LANES else (int(k) if not cn else None),'finish':fin,'st':int(x)/100 if re.fullmatch(r'\d{2}',x) else st(x)})
        out[k]={'runs':runs,'count':len(runs),'win_rate':number(c[13].get_text(),0,10),'average_st':st(c[14].get_text())}
    return need(out,'過去10走')

def exhibition(s, day, race, entry):
    """展示後の表。別のレースの表が出ているときは使わない。欠場の艇は進入とSTから除く。"""
    if '展示航走終了後の直前生予想' not in compact(s.get_text()): raise ValueError('更新待ち: 直前情報')
    head=next((compact(h.get_text()) for h in s.find_all(['h2','h3','h4']) if '更新時間' in h.get_text()),'')
    m=re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日.*?第(\d{1,2})R.*?更新時間:?(\d{1,2}:\d{2})',head)
    if not m or f'{m[1]}-{int(m[2]):02}-{int(m[3]):02}'!=day or int(m[4])!=int(race): raise ValueError('更新待ち: 直前情報が対象レースのものではない')
    t=find_table(s,'進入','展示T','回り足','直線','チルト');names=('exhibition_time','lap_time','turn_time','straight_time','tilt','parts','start_type','exhibition_rating')
    out={n:{} for n in names};order=[];starts={};scratched=[];lane={compact(e['name']):k for k,e in entry.items()}
    for r in rows_of(t)[1:]:
        c=cells(r)
        if len(c)!=11: raise ValueError('直前情報の列数')
        k=lane.get(compact(c[1].get_text()))
        if k is None or compact(c[0].get_text())!=k: raise ValueError('直前情報の艇番と選手名')
        v=[x.get_text() for x in c]
        if '欠場' in compact(r.get_text()): scratched.append(k)
        else: order.append(k);starts[k]=st(v[2])
        for n,i,lo,hi in (('exhibition_time',3,5,9),('lap_time',4,20,60),('turn_time',5,3,15),('straight_time',6,3,15),('tilt',7,-2,4),('exhibition_rating',10,1,7)): out[n][k]=number(v[i],lo,hi)
        out['parts'][k]=text(c[8]) or '公式欄空白';out['start_type'][k]=compact(v[9])
    if not order or len(set(order))!=len(order): raise ValueError('直前情報が空')
    for n in names:
        for k in LANES: out[n].setdefault(k,None)
    return order,starts,out,m[5],sorted(scratched)

def brackets(x): return {k.strip():v.strip() for k,v in re.findall(r'【(.+?)】\s*([^【]*)',x)}
def live_report(s):
    """記者の直前予想と、その欄に書かれた展示時の気象。"""
    b=brackets(section(s,'記者の直前予想',('6選手のコメント','前日予想')))
    tip={'title':b.get('見出し',''),'focus':b.get('本命',''),'longshot':b.get('狙い目',''),'comment':b.get('短評','')}
    w={k:b.get(j,'') for k,j in (('weather','天候'),('direction','風向'),('wind','風速'),('wave','波高'),('air_temp','気温'),('water_temp','水温'))}
    if b.get('スタートライン'): w['direction']+=f"({b['スタートライン']})"
    return tip,(w if all(w.values()) else None)

def result(s, entry):
    t=find_table(s,'着','枠','選手名','コース','タイム');out={}
    for r in rows_of(t)[1:]:
        c=cells(r)
        if len(c)!=6: raise ValueError('結果の列数')
        k=compact(c[1].get_text());f=label(c[0])
        if k not in LANES or not f: raise ValueError('更新待ち: 結果')
        check(entry,k,c[2]);out[k]={'finish':f,'name_time':compact(c[2].get_text())+compact(c[5].get_text()),'course':number(c[3].get_text(),1,6),'st':st(c[4].get_text())}
    pays=[];on=False;tech=''
    for t in s.find_all('table'):
        if t.find('table'): continue
        for r in rows_of(t):
            c=cells(r)
            if not c: continue
            if c[0].name=='th':
                h=label(c[0]);on=h=='3連勝単式'
                if h=='決まり手' and len(c)>1: tech=label(c[1])
                c=c[1:]
            if on and len(c)>=2:
                combo=re.sub(r'[ー―−–]','-',label(c[0]));yen=re.fullmatch(r'([\d,]+)円',compact(c[1].get_text()))
                if re.fullmatch(r'[1-6]-[1-6]-[1-6]',combo) and yen: pays.append({'combination':combo,'yen':int(yen[1].replace(',',''))})
    return need(out,'結果'),pays,tech
def race_weather(s):
    t=next((t for t in s.find_all('table') if not t.find('table') and [label(cells(r)[0]) for r in rows_of(t) if cells(r)][:4]==['天候','波高','風向','風速']),None)
    if t is None: raise ValueError('水面気象がない')
    v={label(cells(r)[0]):text(cells(r)[1]) for r in rows_of(t) if len(cells(r))>1}
    w={k:v.get(j,'') for k,j in (('weather','天候'),('direction','風向'),('wind','風速'),('wave','波高'),('air_temp','気温'),('water_temp','水温'))}
    if any(x in ('','-','─') for x in w.values()): raise ValueError('水面気象が空')
    return w

def points(s):
    """得点率ランキング -> ({登録番号: 値}, 集計の時点, (日目,レース) または None, 予選の最後 または None)"""
    t=find_table(s,'登録番号','得点率') if any('登録番号' in x.get_text() for x in s.find_all('table')) else find_table(s,'登番','得点率');out={}
    for r in rows_of(t):
        v=[compact(x.get_text()) for x in cells(r)]
        if len(v)>=8 and re.fullmatch(r'\d{4}',v[1]): out[v[1]]={'rate':number(v[3],-20,20),'rank':number(v[0],1,99),'starts':number(v[4],0,30),'points':number(v[5],-99,300),'penalty':number(v[6],-99,99),'total':number(v[7],-99,300)}
    if not out: raise ValueError('得点率がない')
    x=compact(s.get_text());m=re.search(r'(\d+)日目(\d+)レースまで',x);e=re.search(r'予選は(\d+)日目(?:(\d+)R)?まで',x)
    return out,(m[0] if m else '時点不明'),((int(m[1]),int(m[2])) if m else None),((int(e[1]),int(e[2] or 12)) if e else None)
def engine_report(s):
    """エンジン通信簿 -> {登録番号: 評価}"""
    out={};x=clean(s.get_text(' '))
    now=None
    for m in re.finditer(r'モーター評価\s*:\s*(\d)|(\d{1,3})\s*号機\s*\[(\d{4})\][^\[\(]*\(前日評価\s*:\s*([\d-]?)\s*\)',x):
        if m[1]: now=int(m[1])
        elif now: out[m[3]]={'motor_no':int(m[2]),'rating':now,'previous_rating':int(m[4]) if m[4].isdigit() else None}
    if not out: raise ValueError('エンジン通信簿がない')
    return out
def motor_detail(s, day, meetings=3):
    """モーターごとの節の成績。対象日より前に始まった節だけを、新しい順に返す。"""
    raw=re.sub('[①-⑥]',lambda c:f'[{ord(c[0])-9311}]',s.get_text(' '));out=[]  # 丸数字は優勝戦
    for part in re.split(r'(?=20\d\d\.\d{1,2}\.\d{1,2}\s)',clean(raw)):
        m=re.match(r'(20\d\d)\.(\d{1,2})\.(\d{1,2})\s+(.*?)\s*成績\s*:?\s*(.*?)\s*選手\s*:?\s*(\S*)',part)
        if not m: continue
        d=f'{m[1]}-{int(m[2]):02}-{int(m[3]):02}'
        if d<day and m[5] and m[6]: out.append({'from':d,'title':m[4],'results':compact(m[5]),'racer':m[6]})
    if not out: raise ValueError('モーターの成績がない')
    return sorted(out,key=lambda r:r['from'],reverse=True)[:meetings]
def pre_inspection(s):
    out={}
    for t in s.find_all('table'):
        if '前検タイム' not in t.get_text(): continue
        for r in rows_of(t):
            v=[compact(x.get_text()) for x in cells(r)]
            if len(v)>=5 and re.fullmatch(r'\d{4}',v[1]): out[v[1]]={'time':number(v[3],5,9),'motor_no':number(v[4],1,999)}
    if not out: raise ValueError('前検タイムがない')
    return out
