"""大村公式サイト優先。未確認値は補完せず、時点と出典を保存する。芦屋の収集プログラムと同じ形で保存する。"""
import argparse, json, re, unicodedata, time, shutil
from datetime import datetime, timedelta, timezone
from itertools import permutations
from pathlib import Path
from urllib.parse import urlencode, urlparse, parse_qs
import ability, extras, form, omura, scoring, stats, wind

JST=timezone(timedelta(hours=9))
BASE='https://omurakyotei.jp/'
NATIONAL='https://www.boatrace.jp/owpc/pc/race/'
LANES=set(str(i) for i in range(1,7))
COMBOS={'-'.join(x) for x in permutations('123456',3)}
EARLY=('entry','racer_stats','motor_rate','comments','motor_history','motor_previous_evaluation','meeting_results','meeting_st','reporter_prediction','course_last10','course_stats','score_rate')
LATER=('exhibition_st','entry_order','exhibition_time','lap_time','turn_time','straight_time','tilt','parts','exhibition_weather','start_exhibition_evaluation','odds','result','payout','race_weather')
# 大村公式だけにある項目
VENUE_EARLY=('pre_inspection_time','leg_evaluation')
NATIONAL_EARLY=('ability',)  # 全国公式の期別成績から入れる
WIND=('venue_wind_stats','wind_match')  # 風と波ごとの大村の傾向。wind_matchは展示の風と突き合わせた結果
SCORE=('qualification_scenarios','qualification_battle')  # 公式の得点率から計算する
VENUE_LATER=('scratched','expert_prediction','exhibition_rating','latest_comments')
FORM=('period_stats',)  # 期間ごとのコース別成績
FREEZE={'comments','score_rate','leg_evaluation'}
ALL=EARLY+LATER+extras.EXTRA+VENUE_EARLY+NATIONAL_EARLY+SCORE+WIND+FORM+VENUE_LATER
# レース前に出る項目だけを集めるモード。prefetchは前日の先取りで、朝の値で更新できる。
EARLY_PHASES=('prefetch','morning')
OK=('verified','derived','backup')

def now(): return datetime.now(JST).isoformat(timespec='seconds')

def clean(v): return unicodedata.normalize('NFKC',str(v or '')).strip()

def compact(v): return re.sub(r'\s+','',clean(v))

def number(v,low,high):
    s=compact(v).replace(',','')
    if not re.fullmatch(r'[+-]?(?:\d+(?:\.\d+)?|\.\d+)',s): return None
    n=float(s)
    return n if low<=n<=high else None

def st(v):
    s=compact(v)
    if re.fullmatch(r'[FL]\.\d{2}',s): return s
    n=number(s,0,1)
    return n

def national_url(page, day, race): return NATIONAL+page+'?'+urlencode({'hd':day.replace('-',''),'jcd':'24','rno':race})

def cell(row,i): return row[i]['text']

def field(d,name,value,url,phase,detail=None,status='verified'):
    d[name]={'status':status,'value':value,'source':url,'collected_at':now(),'phase':phase}
    if detail: d[name]['detail']=detail

def failure(d, names, url, phase, exc):
    for n in names:
        if n not in d: field(d,n,None,url,phase,str(exc)[:250],'missing')

def local_url(page, day=None, race=None, **q):
    if day: q['day']=day.replace('-','')
    if race: q['race']=f'{int(race):02}'
    return BASE+page+('?'+urlencode(q) if q else '')

def fetch(page, url, parse, tries=2):
    """ページを開いて読み取る。読み込み途中で失敗したときだけ1回やり直す。"""
    for attempt in range(tries):
        try:
            page.goto(url,wait_until='load',timeout=30000)
            return parse(omura.soup(page.content()))
        except Exception as e:
            if attempt==tries-1 or '更新待ち' in str(e): raise
            time.sleep(2)
        finally: time.sleep(.5)

def complete(v): return all(x is not None for x in v.values())

def day_sources(page, day, phase):
    """1日に1回だけ読むページ。失敗した分は None のまま進める。"""
    out={}
    for name,url,parse in (('points',local_url('yosou/point.php',day),omura.points),('engines',local_url('yosou/motor.php',day),omura.engine_report),('pre',local_url('yosou/ranking_time.php',day),omura.pre_inspection)):
        try: out[name]=fetch(page,url,parse)
        except Exception as e: out[name]=None;print('1日分のページ取得失敗:',name,str(e)[:120])
    out['motors']={};return out

def by_entry(source, entry):
    if not source: raise ValueError('元のページ未取得')
    return {k:source.get(e['registration']) for k,e in entry.items()}

def local_race(page, d, day, race, phase, src, daily, done):
    """出走表・予想・直前情報は同じ1ページに載っている。doneの項目は取り直さない。"""
    url=local_url('yosou/syussou.php',day,race)
    def parse(s): omura.check_syussou(s,day,race);return s,omura.syussou(s,day,race)
    s,(entry,racers,motors,boats,marks,legs,meeting,mst)=fetch(page,url,parse)
    official=(src['program'] or {}).get(str(race))
    if official and any((official.get(k) or {}).get('registration')!=entry[k]['registration'] for k in LANES): raise ValueError('公式番組表と出走表の登録番号が違う')
    def put(name,make,u=url,**kw):
        if name in done: return
        try:
            v=make();field(d,name,v,u,phase,**{k:(x(v) if callable(x) else x) for k,x in kw.items()})
        except Exception as e: failure(d,[name],u,phase,e)
    put('entry',lambda:entry,detail='公式番組表と登録番号を照合済み' if official else '公式番組表との照合は未完了')
    def racer():
        # 大村公式に全国の平均STがないため、登録番号が合うときだけ Open API の値を入れる。
        try: api=src['open_api']['programs']['stadiums']['24']['races'][str(race)]['racers']
        except (KeyError,TypeError): api={}
        for k in LANES:
            x=api.get(k) or {}
            if str(x.get('number'))==entry[k]['registration']: racers[k]['average_st']=number(x.get('average_start_timing'),0.01,1)
        return racers
    put('racer_stats',racer,detail='平均STだけは Open API(非公式)の値。ほかは大村公式')
    put('motor_rate',lambda:motors,status=lambda v:'verified' if all(complete(x) for x in v.values()) else 'partial')
    put('meeting_results',lambda:meeting,detail='対象レースより前の結果だけを保存')
    put('meeting_st',lambda:mst,detail='今節平均ST。まだ走っていない艇は空欄',status=lambda v:'verified' if any(x['average_st'] is not None for x in v.values()) or not any(meeting.values()) else 'partial')
    put('leg_evaluation',lambda:legs,detail='日刊スポーツ記者による出足・伸び足・回り足とモーター評価(1〜7)')
    def comment():
        try: return omura.comments(s,entry)[0]
        except ValueError:
            u=local_url('yosou/comment.php',day)
            if 'comments' not in daily: daily['comments']=fetch(page,u,omura.all_comments)
            return {k:daily['comments'].get(e['registration'],'') for k,e in entry.items()}
    put('comments',comment,status=lambda v:'verified' if all(v.values()) else 'partial')
    put('reporter_prediction',lambda:{**omura.prediction(s),'marks':marks},detail='前日予想。買い目は画像のため保存できない')
    def course():
        v,span=omura.course_stats(s,entry);return v
    put('course_stats',course,detail='全国成績。艇番と同じコースだけが載る。その他は4着以下など。null はそのコースの成績が公式にない選手',status=lambda v:'verified' if all(x is None or (None not in x[0]['finish_rates'] and x[0]['average_st'] is not None) for x in v.values()) else 'partial')
    put('course_last10',lambda:omura.last10(s,entry),detail='枠番別。進入の空欄は枠なり',status=lambda v:'verified' if all(x['count']==10 for x in v.values()) else 'partial')
    full=lambda v:'verified' if complete(v) else 'partial'
    put('score_rate',lambda:by_entry((daily['points'] or [None])[0],entry),local_url('yosou/point.php',day),detail=(daily['points'] or [None,'未取得'])[1],status=full)
    put('motor_previous_evaluation',lambda:by_entry(daily['engines'],entry),local_url('yosou/motor.php',day),detail='エンジン通信簿。rating が今回、previous_rating が前日の評価',status=full)
    put('pre_inspection_time',lambda:by_entry(daily['pre'],entry),local_url('yosou/ranking_time.php',day),status=full)
    def history():
        out={}
        for k,m in motors.items():
            n=int(m['no'])
            if n not in daily['motors']: daily['motors'][n]=fetch(page,local_url('data/motor_d.php',key=n),lambda x:omura.motor_detail(x,day))
            out[k]=[{'motor_no':n,**r} for r in daily['motors'][n]]
        return out
    put('motor_history',history,local_url('data/motor_d.php'),detail='このモーターの直近3節。新しい節から順')
    if phase in EARLY_PHASES: return entry
    later=['scratched','exhibition_st','entry_order','exhibition_time','lap_time','turn_time','straight_time','tilt','parts','start_exhibition_evaluation','exhibition_rating']
    try: order,starts,v,at,out=omura.exhibition(s,day,race,entry)
    except Exception as e: failure(d,later+['expert_prediction','exhibition_weather'],url,phase,e)
    else:
        note=f'直前情報 {at} 更新'+(f'。{"・".join(out)}号艇は欠場' if out else '')
        boats=LANES-set(out);have=lambda x:'verified' if all(x.get(k) is not None for k in boats) else 'partial'
        field(d,'scratched',out,url,phase,detail=note)
        for n in ('exhibition_time','lap_time','turn_time','straight_time','tilt','parts','exhibition_rating'): field(d,n,v[n],url,phase,detail=note,status=have(v[n]))
        whole=set(order)==boats and complete(starts);state='verified' if whole else 'partial'
        field(d,'entry_order',order,url,phase,detail=note,status=state);field(d,'exhibition_st',starts,url,phase,detail=note,status=state)
        field(d,'start_exhibition_evaluation',{'order':order,'st':starts,'start_type':v['start_type'],'method':'official measured data only; no invented grade'},url,phase,detail=note,status='derived' if whole else 'partial')
        try:
            tip,w=omura.live_report(s);field(d,'expert_prediction',tip,url,phase,detail='日刊スポーツ記者の直前予想の買い目だけ(文章は転載できないため保存しない)。'+note,status='verified' if tip['focus'] else 'partial')
            if w: field(d,'exhibition_weather',w,url,phase,detail='直前予想の欄の気象。'+note)
            else: failure(d,['exhibition_weather'],url,phase,'気象がそろわない')
        except Exception as e: failure(d,['expert_prediction','exhibition_weather'],url,phase,e)
    def latest():
        v=omura.comments(s,entry)[1]
        if not any(v.values()): raise ValueError('更新待ち: 当日コメント')
        return v
    put('latest_comments',latest,detail='当日気配のコメント。レース後に話した内容を含むことがある。ない艇は空欄')
    return entry

def local_result(page, d, day, race, phase, entry):
    url=local_url('yosou/kekka.php',day,race)
    def parse(s):
        omura.check_kekka(s,day,race);r=omura.result(s,entry)
        try: w=omura.race_weather(s)
        except ValueError as e: w=str(e)
        return r,w
    try: (r,pays,tech),w=fetch(page,url,parse)
    except Exception as e: failure(d,['result','payout','race_weather'],url,phase,e);return
    field(d,'result',r,url,phase,detail='決まり手: '+(tech or '不明'),status='local_only');d['result']['technique']=tech
    if pays: field(d,'payout',pays,url,phase,status='local_only')
    else: failure(d,['payout'],url,phase,'三連単の払戻がない')
    if isinstance(w,str): failure(d,['race_weather'],url,phase,w)
    else: field(d,'race_weather',w,url,phase)

def odds_rows(rows):
    if len(rows)!=20: raise ValueError('odds rows not 20')
    out={};second=[]
    for i,row in enumerate(rows):
        step=3 if i%4==0 else 2
        if len(row)!=step*6: raise ValueError('odds matrix shape')
        if step==3: second=[cell(row,j*step) for j in range(6)]
        for j in range(6):
            third=cell(row,j*step+step-2); raw=cell(row,j*step+step-1)
            k=f'{j+1}-{second[j]}-{third}'
            if k not in COMBOS or k in out: raise ValueError('odds combination mismatch')
            out[k]=number(raw,1,100000000)
    if set(out)!=COMBOS: raise ValueError('odds 120 combinations mismatch')
    return out

def national_odds(page,d,day,race,phase,entry,tries=3):
    # 表の描き替え中に読むと行数が欠けるため、間を置いて読み直す。
    for attempt in range(tries):
        try: return read_national_odds(page,d,day,race,phase,entry)
        except Exception:
            if attempt==tries-1: raise
            time.sleep(2*(attempt+1))

def read_national_odds(page,d,day,race,phase,entry):
    url=national_url('odds3t',day,race)
    page.goto(url,wait_until='domcontentloaded',timeout=30000)
    if parse_qs(urlparse(page.url).query)!={'hd':[day.replace('-','')],'jcd':['24'],'rno':[str(race)]}: raise ValueError('national odds date/race mismatch')
    page.locator('table').first.wait_for(state='attached',timeout=12000)
    candidates=page.locator('table').evaluate_all('''ts=>ts.map((t,i)=>({i,h:t.querySelector('thead')?.textContent.trim()||'',n:t.querySelectorAll('tbody tr').length}))''')
    matches=[x for x in candidates if x['n']==20 and all(compact(v['name']) in compact(x['h']) for v in entry.values())]
    if len(matches)!=1: raise ValueError('national odds roster/matrix not unique')
    rows=page.locator('table').nth(matches[0]['i']).evaluate('''t=>Array.from(t.querySelectorAll('tbody tr')).map(r=>Array.from(r.cells).map(c=>({text:c.textContent.trim().normalize('NFKC').replace(/\\s+/g,' ').trim()})))''')
    value=odds_rows(rows)
    closed=page.get_by_text('締切時オッズ',exact=True).count()>0
    field(d,'odds',{'type':'closing' if closed else 'snapshot','combinations':value},url,phase,detail='全国公式補助。取得時点を記録',status='verified' if all(v is not None for v in value.values()) else 'partial')

def national_tables(tables,entry):
    finish={}; payouts=[]
    for table in tables:
        heads=[compact(x) for x in table['headers']]
        for row in table['rows']:
            r=[compact(x) for x in row]
            if {'着','枠','ボートレーサー','レースタイム'}.issubset(heads) and len(r)>=4 and r[1] in LANES:
                k=r[1]; e=entry[k]; ident=e['registration']+compact(e['name'])
                if k in finish or r[2]!=ident or not r[0]: raise ValueError('national result identity mismatch')
                finish[k]={'finish':r[0],'name_time':compact(e['name'])+r[3]}
            if {'勝式','組番','払戻金'}.issubset(heads) and len(r)>=3 and r[0]=='3連単':
                combo=r[1]; amount=re.fullmatch(r'¥?([0-9,]+)円?',r[2])
                if combo not in COMBOS or amount is None: raise ValueError('national payout layout mismatch')
                payouts.append({'combination':combo,'yen':int(amount.group(1).replace(',',''))})
    return finish,payouts

def before_info(page,d,day,race,phase,entry):
    """全国公式の直前情報から、安定板の使用と新プロペラへの交換を読む。"""
    url=national_url('beforeinfo',day,race)
    page.goto(url,wait_until='domcontentloaded',timeout=30000)
    if parse_qs(urlparse(page.url).query)!={'hd':[day.replace('-','')],'jcd':['24'],'rno':[str(race)]}: raise ValueError('beforeinfo date/race mismatch')
    page.locator('a[href*="toban="]').first.wait_for(state='attached',timeout=12000)
    rows=page.locator('table tbody').evaluate_all('''bs=>bs.filter(b=>b.querySelector('a[href*="toban="]')).map(b=>({reg:(b.querySelector('a[href*="toban="]').href.match(/toban=(\\d{4})/)||[])[1],head:b.closest('table').querySelector('thead')?.textContent||'',cells:Array.from(b.querySelectorAll('td')).map(c=>c.textContent.trim())}))''')
    marks=propeller_marks(rows,entry)
    field(d,'stabilizer','安定板使用' in compact(page.locator('body').text_content()),url,phase,detail='全国公式の直前情報に「安定板使用」の表示があるか')
    # 展示タイム欄が空なら展示前。空欄を「交換なし」と決めつけない。
    if any(marks[k]['exhibition'] for k in LANES): field(d,'new_propeller',{k:v['mark']=='新' for k,v in marks.items()},url,phase)
    else: field(d,'new_propeller',None,url,phase,'展示前のため未確定','missing')

def propeller_marks(rows,entry):
    regs={e['registration']:k for k,e in entry.items()};out={}
    for r in rows:
        if r['reg'] in regs and 'プロペラ' in compact(r['head']) and len(r['cells'])>7:
            out[regs[r['reg']]]={'exhibition':clean(r['cells'][4]),'mark':clean(r['cells'][6])}
    if set(out)!=LANES or any(v['mark'] not in ('','新') for v in out.values()): raise ValueError('beforeinfo propeller layout mismatch')
    return out

def national_check(page,d,day,race,phase,entry):
    if not any(d.get(k,{}).get('value') for k in ('result','payout')): return
    url=national_url('raceresult',day,race)
    page.goto(url,wait_until='domcontentloaded',timeout=30000)
    if parse_qs(urlparse(page.url).query)!={'hd':[day.replace('-','')],'jcd':['24'],'rno':[str(race)]}: raise ValueError('national result date/race mismatch')
    tables=page.locator('table').evaluate_all('''ts=>ts.map(t=>({headers:Array.from(t.querySelectorAll('thead th')).map(x=>x.innerText.trim()),rows:Array.from(t.querySelectorAll('tbody tr')).map(r=>Array.from(r.cells).map(c=>c.innerText.trim()))}))''')
    finishes,payouts=national_tables(tables,entry)
    local=d.get('result',{}).get('value') or {}
    if set(finishes)==LANES and set(local)==LANES and all(compact(local[k]['finish'])==finishes[k]['finish'] and compact(local[k]['name_time'])==finishes[k]['name_time'] for k in LANES):
        d['result'].update(status='verified',crosscheck=url,crosschecked_at=now(),detail='全6艇の艇番・登録番号・氏名・着順・タイムを全国公式と照合')
    elif 'result' in d: d['result']['crosscheck_note']='全国公式の全着順照合未完了'
    localp=d.get('payout',{}).get('value') or []
    if payouts and sorted((p['combination'],p['yen']) for p in payouts)==sorted((p['combination'],p['yen']) for p in localp):
        d['payout'].update(status='verified',crosscheck=url,crosschecked_at=now(),detail='全国公式の三連単組番・払戻金と一致')
    elif 'payout' in d: d['payout']['crosscheck_note']='全国公式の三連単払戻照合未完了'

def merge(old,new,phase):
    for key,v in new.items():
        existing=old.get(key,{})
        # Never erase successfully collected values or morning snapshots with a later failure.
        # レース前に取れた値は、レース後の値で上書きしない。前日の先取りは当日朝の値でだけ更新できる。
        if key in FREEZE and existing.get('value') is not None and (existing.get('phase')=='morning' or (existing.get('phase')=='prefetch' and phase not in EARLY_PHASES)): continue
        if existing.get('status') in ('verified','derived') and v['status'] in ('missing','partial','local_only'): continue
        if phase=='morning' or v['status'] not in ('missing','partial') or existing.get('value') is None:
            old[key]=v
        elif existing.get('status')!='verified' and v.get('value') is not None: old[key]=v
    return old

def meeting_status(page, day):
    url=NATIONAL+'index?'+urlencode({'hd':day.replace('-','')})
    page.goto(url,wait_until='domcontentloaded',timeout=30000)
    expected=f'{int(day[5:7])}月{int(day[8:10])}日のレース情報'
    if not page.get_by_text(expected,exact=True).count(): return 'unknown'
    links=page.locator('a[href*="/race/racelist"]').evaluate_all('xs=>xs.map(x=>x.href)')
    dates=[parse_qs(urlparse(x).query) for x in links]
    venues={q['jcd'][0] for q in dates if q.get('hd')==[day.replace('-','')] and q.get('jcd')}
    return 'held' if '24' in venues else ('not_held' if venues else 'unknown')

def download(page, url):
    r=page.context.request.get(url,timeout=60000)
    if not r.ok: raise ValueError(f'HTTP {r.status}')
    return r.body()

def set_ability(f, index, phase):
    entry=(f.get('entry') or {}).get('value')
    if not entry or (f.get('ability') or {}).get('status')=='verified': return
    if not index: failure(f,['ability'],ability.URL.format('YYMM'),phase,'期別成績を取得できない');return
    table,url,span=index;v={k:table.get(e['registration']) for k,e in entry.items()}
    field(f,'ability',v,url,phase,detail=f'全国公式のレーサー期別成績。算出期間 {span}。半年ごとの値で、最近の調子は反映しない',status='verified' if complete(v) else 'partial')

def set_scores(doc, race, snap, src, phase):
    """早見表と勝負駆け。対象レースより前の得点率だけを使い、レース後は上書きしない。"""
    f=doc['races'][str(race)]['fields'];url=local_url('yosou/point.php',doc['date'])
    try:
        if not snap: raise ValueError('得点率ランキング未取得')
        points,label,asof,last=snap
        if not asof or not last: raise ValueError('集計時点または予選の最終日が読めない')
        api=src['open_api']['programs']['stadiums']['24']['races'];day=int(api[str(race)]['day_number'])
        entries={int(n):{k:e['registration'] for k,e in x['fields']['entry']['value'].items()} for n,x in doc['races'].items() if (x['fields'].get('entry') or {}).get('value')}
        if len(entries)!=len(api): raise ValueError('当日の全レースの出走表がそろっていない')
        titles={int(n):compact(x.get('subtitle')) for n,x in api.items()}
        scen,battle,sure=scoring.race_fields(day,race,entries,titles,points,asof,last)
    except Exception as e:
        why=f'{type(e).__name__}: {e}' if not isinstance(e,ValueError) else str(e)
        failure(f,SCORE,url,phase,why);return
    note=f'{label}の公式得点率から計算。種別 {titles[race]}'+('' if sure else '(点数表が未確認のため予選の点で計算)')
    state='derived' if sure else 'partial'
    field(f,'qualification_scenarios',scen,url,phase,detail=note+'。このレースだけを足した得点率',status=state)
    field(f,'qualification_battle',battle,url,phase,detail=note+'。18位を準優の線とみなす。線は他の選手の結果で動く',status=state)

def results_with_weather(day):
    """競走成績を1回だけ取り、風と波も一緒に保存する。"""
    text=stats.download('K',day)
    try: wind.add(text,day)
    except Exception as e: print('風と波の保存失敗:',day,str(e)[:100])
    return text

def set_wind(f, table, phase):
    if not table: failure(f,WIND,stats.OD2,phase,'風と波の記録がない');return
    field(f,'venue_wind_stats',table,stats.OD2,phase,detail='公式競走成績から自作集計。対象日より前の過去365日。風と波は各レースの公式記録',status='derived')
    w=f.get('exhibition_weather') or {}
    if not w.get('value'): failure(f,['wind_match'],stats.OD2,phase,'展示前のため未確定');return
    try: field(f,'wind_match',wind.match(table,w['value']),stats.OD2,phase,detail='展示時の風(レース中の風ではない)に合う過去の傾向。course1_range は1コース1着率の95%区間',status='derived')
    except (ValueError,KeyError) as e: failure(f,['wind_match'],stats.OD2,phase,e)

def tally(rec):
    rec['missing']=[k for k in ALL if rec['fields'].get(k,{}).get('status') not in OK]
    rec['missing_rate']=round(len(rec['missing'])/len(ALL),4)

def unfinished(doc, race):
    f=(doc['races'].get(str(race)) or {}).get('fields',{})
    return any((f.get(n) or {}).get('value') is None for n in ('result','payout'))

def finished_early(doc, race):
    """朝の項目がもうそろっていれば、1日分のページは読み直さない。"""
    need=('score_rate','motor_previous_evaluation','pre_inspection_time')
    return all(((doc['races'].get(str(r)) or {}).get('fields',{}).get(n) or {}).get('status') in OK for r in ([race] if race else range(1,13)) for n in need)

def main():
    p=argparse.ArgumentParser();p.add_argument('--date',default=datetime.now(JST).date().isoformat());p.add_argument('--phase',choices=['prefetch','morning','archive','night','live'],default='live');p.add_argument('--race',type=int,choices=range(1,13));p.add_argument('--unfinished',action='store_true',help='結果か払戻がないレースだけ');p.add_argument('--check-unfinished',action='store_true',help='結果がそろっていなければ終了コード1');a=p.parse_args()
    datetime.strptime(a.date,'%Y-%m-%d');path=Path('data')/(a.date+'.json');path.parent.mkdir(exist_ok=True)
    doc=json.loads(path.read_text()) if path.exists() else {'schema':1,'venue':'大村','venue_code':'24','date':a.date,'races':{}}
    if a.check_unfinished:
        raise SystemExit(1 if doc['races'] and any(unfinished(doc,r) for r in range(1,13)) else 0)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,**({'channel':'chrome'} if shutil.which('google-chrome') else {}));context=browser.new_context(viewport={'width':1400,'height':900},locale='ja-JP',timezone_id='Asia/Tokyo');page=context.new_page()
        try: status=meeting_status(page,a.date)
        except Exception: status='unknown'
        doc['meeting_status']=status
        if status=='not_held' and not doc['races']:
            doc['updated_at']=now();path.write_text(json.dumps(doc,ensure_ascii=False,indent=2));print('非開催日: 欠損率の対象外');browser.close();return
        if a.phase=='prefetch':
            try: fetch(page,local_url('yosou/syussou.php',a.date,a.race or 1),lambda s:omura.check_syussou(s,a.date,a.race or 1))
            except Exception as e: print('先取り: 大村公式に翌日分がまだないため保存しない',str(e)[:100]);browser.close();return
        # 追加項目の元データは1回だけ用意する。失敗しても本体の収集は続ける。
        history=[];venue=None;src={'program':None,'fixed':{},'open_api':None}
        try: history=stats.update(datetime.now(JST).date().isoformat(),fetch=results_with_weather);venue=stats.venue_stats(history,a.date)
        except Exception as e: print('統計更新失敗:',str(e)[:200])
        breeze=None
        try: breeze=wind.table(history,wind.load(),a.date)
        except Exception as e: print('風の傾向の計算失敗:',str(e)[:200])
        try: src=extras.load_sources(a.date)
        except Exception as e: print('追加データ取得失敗:',str(e)[:200])
        index=None
        try: index=ability.load(a.date,lambda u:download(page,u))
        except Exception as e: print('能力指数の取得失敗:',str(e)[:200])
        daily=day_sources(page,a.date,a.phase) if not a.unfinished and (a.phase in EARLY_PHASES or a.phase!='night' and not finished_early(doc,a.race)) else {'points':None,'engines':None,'pre':None,'motors':{}}
        races=[a.race] if a.race else list(range(1,13))
        if a.unfinished: races=[r for r in races if unfinished(doc,r)];print('取り直すレース:',races or 'なし')
        for race in races:
            rec=doc['races'].setdefault(str(race),{'fields':{},'attempts':[]});old=rec['fields'];new={};entry=old.get('entry',{}).get('value')
            if a.phase!='night':
                done=set() if a.phase in EARLY_PHASES else {n for n in EARLY+VENUE_EARLY if old.get(n,{}).get('status') in OK}
                try: entry=local_race(page,new,a.date,race,a.phase,src,daily,done)
                except Exception as e: failure(new,[n for n in EARLY+VENUE_EARLY if n not in done],local_url('yosou/syussou.php',a.date,race),a.phase,e)
            if a.phase not in EARLY_PHASES and entry: local_result(page,new,a.date,race,a.phase,entry)
            if a.phase not in EARLY_PHASES and entry:
                try: national_odds(page,new,a.date,race,a.phase,entry)
                except Exception as e: failure(new,['odds'],national_url('odds3t',a.date,race),a.phase,e)
                try: before_info(page,new,a.date,race,a.phase,entry)
                except Exception as e: failure(new,['stabilizer','new_propeller'],national_url('beforeinfo',a.date,race),a.phase,e)
                try:
                    for k in ('result','payout'):
                        if k not in new and k in old: new[k]=old[k].copy()
                    national_check(page,new,a.date,race,a.phase,entry)
                except Exception as e: print(f'{race}R 結果の照合: {str(e)[:180]}')
            rec['fields']=merge(old,new,a.phase)
            # 締切前のオッズは、確定オッズで消えないよう別に残す。
            if (new.get('odds',{}).get('value') or {}).get('type')=='snapshot': rec['fields']['odds_before']=new['odds'].copy()
            try:
                if a.phase not in EARLY_PHASES and not (rec['fields'].get('scratched') or {}).get('value'):
                    filled=extras.backup_exhibition(rec['fields'],src,race,a.phase,field,st)
                    if filled: print(f'{race}R Open APIで補完:',', '.join(filled))
            except Exception as e: print(f'{race}R 展示の予備: {str(e)[:180]}')
            set_ability(rec['fields'],index,a.phase)
            set_wind(rec['fields'],breeze,a.phase);form.apply(rec['fields'],history,a.date,'24',a.phase,field,failure)
            try: extras.apply(rec['fields'],race,a.phase,src,venue,history,a.date,field)
            except Exception as e: print(f'{race}R 追加項目: {str(e)[:180]}')
            rec['attempts'].append({'at':now(),'phase':a.phase,'statuses':{k:v['status'] for k,v in new.items()}})
            tally(rec)
            print(f'{race}R: {len(ALL)-len(rec["missing"])}/{len(ALL)} verified; missing/partial: {", ".join(rec["missing"])}',flush=True)
            doc['updated_at']=now();tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2));tmp.replace(path)
        # 得点率早見と勝負駆けは、当日の全レースの出走表がそろってから計算する。
        if a.phase in EARLY_PHASES+('live',):
            snap=daily['points']
            if a.phase=='live':
                try: snap=fetch(page,local_url('yosou/point.php',a.date),omura.points)
                except Exception as e: print('得点率の取得失敗:',str(e)[:120])
            for race in races: set_scores(doc,race,snap,src,a.phase);tally(doc['races'][str(race)])
            tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(doc,ensure_ascii=False,indent=2));tmp.replace(path)
        browser.close()
    print(path)

if __name__=='__main__': main()
