import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import omura
from fixture import syussou,kekka
from collector import st,merge

class ReliabilityTests(unittest.TestCase):
    def test_odds_retry_then_success(self):
        from unittest import mock
        import collector as c
        with mock.patch.object(c,'read_national_odds',side_effect=[ValueError('odds rows not 20'),None]) as m, mock.patch.object(c.time,'sleep'):
            c.national_odds(None,{},'2026-12-31',1,'live',{})
        self.assertEqual(m.call_count,2)

    def test_odds_retry_gives_up(self):
        from unittest import mock
        import collector as c
        with mock.patch.object(c,'read_national_odds',side_effect=ValueError('x')) as m, mock.patch.object(c.time,'sleep'):
            with self.assertRaises(ValueError): c.national_odds(None,{},'2026-12-31',1,'live',{})
        self.assertEqual(m.call_count,3)

    def test_prefetch_is_frozen_against_after_race_values(self):
        import collector as c
        v=lambda x,ph,s='verified':{'status':s,'value':x,'phase':ph}
        old=c.merge({'score_rate':v('前日','prefetch')},{'score_rate':v('レース後','archive')},'archive')
        self.assertEqual(old['score_rate']['value'],'前日')
        old=c.merge({'score_rate':v(None,'prefetch','missing')},{'score_rate':v('当日','archive')},'archive')
        self.assertEqual(old['score_rate']['value'],'当日')

    def test_morning_replaces_prefetch_but_stays_frozen(self):
        import collector as c
        v=lambda x,ph:{'status':'verified','value':x,'phase':ph}
        old=c.merge({'comments':v('先取り','prefetch')},{'comments':v('朝','morning')},'morning')
        self.assertEqual(old['comments']['value'],'朝')
        old=c.merge(old,{'comments':v('夕方','archive')},'archive')
        self.assertEqual(old['comments']['value'],'朝')

K="""24KBGN
   1R       サンライズＶ                 H1800m  雨　  風  無風　 0m  波　  1cm
  着 艇 登番 　選　手　名　　ﾓｰﾀｰ ﾎﾞｰﾄ 展示 進入 ｽﾀｰﾄﾀｲﾐﾝｸ ﾚｰｽﾀｲﾑ 差し　　　
  01  2 4709 岡　村　　将　也 23  120  6.72   2    0.10     1.47.0
  02  1 5382 山　下　　心　一 51  114  6.82   1    0.18     1.49.2
  F   3 5271 杉　山　　太　陽 56  125  6.75   3   F0.01      .  . 
24KEND
"""

class ExtraItemTests(unittest.TestCase):
    def test_parse_results_and_techniques(self):
        import stats
        rows=stats.parse_results(K,'2026-12-30')
        self.assertEqual(rows,[['2026-12-30','24','1','差し','5382:2:0.18','4709:1:0.10','5271:F:F0.01','','','']])
        v=stats.venue_stats(rows,'2026-12-31')
        self.assertEqual(v['courses']['2']['winning_techniques'],{'差し':1}); self.assertEqual(v['courses']['3']['starts'],0)
        r=stats.racer_stats(rows,'2026-12-31',['5382','5271'])
        self.assertEqual(r['5382']['1']['lost_to'],{'差し':1}); self.assertEqual(r['5271']['3']['fl'],1)
    def test_no_result_lookahead(self):
        import stats
        rows=stats.parse_results(K,'2026-12-31')
        self.assertEqual(stats.venue_stats(rows,'2026-12-31')['races'],0)
        self.assertEqual(stats.racer_stats(rows,'2026-12-31',['5382']),{'5382':{}})
    def test_history_round_trip(self):
        import stats,tempfile
        rows=stats.parse_results(K,'2026-12-30')
        with tempfile.TemporaryDirectory() as d:
            stats.save(rows,d); self.assertEqual(stats.load(d),rows)
    def test_program_line(self):
        import extras
        t='24BBGN\n　１Ｒ  サンライズＶ          Ｈ１８００ｍ\n1 4566塩田北斗39福岡54A1 6.69 43.10 6.77 47.89 40 25.60151 31.33 1 5522      10\n24BEND'
        self.assertEqual(extras.parse_program(t)['1']['1'],{'registration':'4566','weight':54.0,'motor_no':40,'boat_no':151,'boat_2rate':31.33})
    def test_rank_ties_and_missing(self):
        import extras
        self.assertEqual(extras.rank({'1':6.7,'2':6.6,'3':6.7,'4':None},False),{'1':2,'2':1,'3':2})
    def test_roster_mismatch_rejected(self):
        import extras
        with self.assertRaises(ValueError): extras.extra_rates({'program':{'1':{'1':{'registration':'1'}}},'open_api':None},1,{'1':{'registration':'2'}})

def api_doc(course=None):
    ks='123456'
    return {'programs':{'stadiums':{'24':{'races':{'1':{'racers':{k:{'number':4000+int(k)} for k in ks},'preview':{'racers':{k:{'course_number':int(k),'start_timing_source':'F.01' if k=='2' else '.1'+k,'exhibition_time':6.7,'tilt_adjustment':0,'parts':[]} for k in ks}}}}}}}}

class BackupTests(unittest.TestCase):
    entry={k:{'registration':str(4000+int(k)),'name':'x'} for k in '123456'}
    def run_backup(self,f):
        import collector as c,extras
        return extras.backup_exhibition(f,{'open_api':api_doc()},1,'archive',c.field,st)
    def test_fills_only_gaps(self):
        f={'entry':{'value':self.entry},'exhibition_time':{'status':'verified','value':'公式'},'tilt':{'status':'missing','value':None}}
        done=self.run_backup(f)
        self.assertNotIn('exhibition_time',done);self.assertEqual(f['exhibition_time']['value'],'公式')
        self.assertEqual(f['tilt']['status'],'backup');self.assertEqual(f['exhibition_st']['value']['2'],st('F.01'));self.assertIn('Open API',f['tilt']['detail'])
    def test_official_value_replaces_backup(self):
        f={'entry':{'value':self.entry}};self.run_backup(f)
        merge(f,{'tilt':{'status':'verified','value':'公式','phase':'archive'}},'archive');self.assertEqual(f['tilt']['value'],'公式')
        merge(f,{'exhibition_time':{'status':'missing','value':None,'phase':'archive'}},'archive');self.assertEqual(f['exhibition_time']['status'],'backup')
    def test_roster_mismatch_not_used(self):
        e=dict(self.entry,**{'1':{'registration':'9999','name':'x'}});self.assertEqual(self.run_backup({'entry':{'value':e}}),[])
    def test_fixed_races(self):
        import extras
        t='24BBGN\n　３Ｒ  サンライズＸ          Ｈ１８００ｍ\n　４Ｒ  サンライズＹ 進入固定 Ｈ１８００ｍ\n24BEND'
        self.assertEqual(extras.fixed_races(t),{'3':False,'4':True})
    def test_propeller_marks(self):
        import collector as c
        rows=[{'reg':str(4000+int(k)),'head':'枠 プロペラ','cells':[k,'','名','52.0kg','6.70','0.0','新' if k=='3' else ' ','','']} for k in '123456']
        m=c.propeller_marks(rows,self.entry);self.assertEqual([k for k in m if m[k]['mark']=='新'],['3'])
        with self.assertRaises(ValueError): c.propeller_marks(rows[:5],self.entry)

class OmuraPageTests(unittest.TestCase):
    def setUp(self):
        self.s=omura.soup(syussou());self.v=omura.syussou(self.s,'2026-12-31',8);self.entry=self.v[0]
    def test_card(self):
        entry,racers,motors,boats,marks,legs,meeting,mst=self.v
        self.assertEqual(entry['3'],{'registration':'5261','name':'岡暢祐','grade':'B1','branch':'長崎','age':28,'weight':52.0,'early_race':'1R'})
        self.assertEqual((racers['1']['national_win'],racers['1']['local_2rate'],racers['3']['f_l'],racers['1']['f_l']),(6.26,39.1,'F1',''))
        self.assertEqual((motors['2'],boats['6']),({'no':44.0,'two_rate':45.0},{'no':58.0,'two_rate':26.0}))
        self.assertEqual(legs['2'],{'出足':'○','伸び足':'◎','回り足':'○','モーター評価':6.0})
        self.assertEqual(meeting['3'],[{'day':'20261231','race':1,'finish':'4','course':5,'st':0.25}]);self.assertEqual(meeting['1'],[]);self.assertEqual(mst['5'],{'average_st':0.14})
    def test_no_lookahead_in_meeting(self):
        v=omura.syussou(omura.soup(syussou(late=True)),'2026-12-31',8);self.assertEqual(v[6]['1'],[])
    def test_wrong_page_rejected(self):
        omura.check_syussou(self.s,'2026-12-31',8)
        for day,race in (('2026-12-31',7),('2027-01-01',8)):
            with self.assertRaises(ValueError): omura.check_syussou(self.s,day,race)
        with self.assertRaises(ValueError): omura.check_kekka(omura.soup(kekka()),'2026-12-30',8)
    def test_exhibition(self):
        order,starts,v,at,out=omura.exhibition(self.s,'2026-12-31',8,self.entry)
        self.assertEqual((order,starts['3'],starts['1'],at),(list('123456'),'F.08',0.01,'20:39'))
        self.assertEqual((v['lap_time']['1'],v['turn_time']['1'],v['straight_time']['1'],v['tilt']['6'],v['parts']['1']),(36.76,6.27,7.35,-0.5,'公式欄空白'))
        with self.assertRaises(ValueError): omura.exhibition(omura.soup(syussou(live_race='7')),'2026-12-31',8,self.entry)
    def test_scratched_boat(self):
        order,starts,v,at,out=omura.exhibition(omura.soup(syussou(out='3')),'2026-12-31',8,self.entry)
        self.assertEqual((order,out,'3' in starts,v['exhibition_time']['3']),(list('12456'),['3'],False,None))
    def test_course_stats_gaps(self):
        h=syussou().replace('<p>68</p><p>18</p><p>0</p><p>13</p>','<p>92</p><p>7</p><p>0</p>',1).replace('86.4%','100.0%',1)
        i=h.index('<tr><th rowspan=3>5</th>');j=h.index('<tr><th rowspan=3>6</th>');v,_=omura.course_stats(omura.soup(h[:i]+h[j:]),self.entry)
        self.assertEqual((v['1'][0]['finish_rates'],v['1'][0]['other_rate'],v['5']),([92.0,7.0,0.0],0.0,None))
    def test_all_comments(self):
        h='<table><tr><th>選手名</th><th>コメント</th><th>モーター</th><th>過去</th></tr><tr><td><a href="x?toban=4497">桑原 悠</a></td><td>普通くらい。</td><td>5点</td><td></td></tr></table>'
        self.assertEqual(omura.all_comments(omura.soup(h)),{'4497':'普通くらい。'})
    def test_prediction_comments_weather(self):
        p=omura.prediction(self.s);self.assertEqual((p['confidence'],p['inner_escape_rate'],p['lane_order_rate'],p['entry']),(80,75,70,'123/456'));self.assertNotIn('comment',p)
        base,latest,score=omura.comments(self.s,self.entry);self.assertEqual((base['1'],latest['1'],latest['2'],score['2']),('出足は良さそう。','「調整した」','',6))
        tip,w=omura.live_report(self.s);self.assertEqual(tip['focus'],'1ー2=45');self.assertEqual((w['wind'],w['direction'],w['wave']),('1M','北東(向い風)','1センチ'))
    def test_course_and_last10(self):
        v,span=omura.course_stats(self.s,self.entry);self.assertEqual(v['1'][0]['finish_rates'],[68.0,18.0,0.0]);self.assertEqual(v['1'][0]['top3_rate'],86.4);self.assertIn('2025年11月1日',span)
        x=omura.last10(self.s,self.entry)['3'];self.assertEqual((x['count'],x['runs'][0],x['runs'][1]['course'],x['runs'][9]['finish'],x['win_rate']),(10,{'runs_ago':10,'course':6,'finish':'1','st':0.24},3,'F',9.2))
    def test_result(self):
        s=omura.soup(kekka());omura.check_kekka(s,'2026-12-31',8);r,p,t=omura.result(s,self.entry)
        self.assertEqual((r['5']['finish'],r['1']['name_time'],p,t),('2','百武翔1\'49"4',[{'combination':'1-5-2','yen':1670}],'逃げ'));self.assertEqual(omura.race_weather(s)['wave'],'1cm')
        with self.assertRaises(ValueError): omura.result(omura.soup(kekka(empty=True)),self.entry)
    def test_daily_pages(self):
        e=omura.engine_report(omura.soup('<h2>モーター評価：7</h2><table><tr><td><a>30号機</a><br>[4352]下條 雄太郎<br>(前日評価：6)</td></tr></table><h2>モーター評価：5</h2><td>69号機<br>[3473]石川 真二<br>(前日評価：-)</td>'))
        self.assertEqual((e['4352'],e['3473']['rating']),({'motor_no':30,'rating':7,'previous_rating':6},5))
        m=omura.motor_detail(omura.soup('<p>2027.1.1 先の節</p><p>成績：</p><p>選手：</p><p>2026.12.24 年末感謝競走</p><table><tr><td>成績： 31211321①</td></tr><tr><td>選手： 長谷川晴哉</td></tr></table><p>2026.12.15 SG第41回グランプリ</p><p>成績：</p><p>選手：</p><p>2026.12.3 銀行杯</p><p>成績： 46235642</p><p>選手： 松田竜馬</p>'),'2027-01-01')
        self.assertEqual([(x['from'],x['racer'],x['results']) for x in m],[('2026-12-24','長谷川晴哉','31211321[1]'),('2026-12-03','松田竜馬','46235642')])
        h='<h1>1日目12レースまで</h1><p>※予選は４日目１１Rまでです。</p><table><tr><th>順位</th><th>登録番号</th><th>選手</th><th>得点率</th><th>出走回数</th><th>得点</th><th>減点</th><th>得点計</th></tr><tr><td>1</td><td>4315</td><td>山崎昂介</td><td>10.00</td><td>2</td><td>20</td><td>0</td><td>20</td></tr></table>'
        self.assertEqual(omura.points(omura.soup(h))[0]['4315']['rate'],10.0);self.assertEqual(omura.points(omura.soup(h))[1:],('1日目12レースまで',(1,12),(4,11)))
        t='<table><tr><th>順位</th><th>登番</th><th>選手名</th><th>前検タイム</th></tr><tr><td>1</td><td>4497</td><td>桑原悠</td><td>6.75</td><td>68</td><td>31.3%</td></tr></table>'
        self.assertEqual(omura.pre_inspection(omura.soup(t))['4497'],{'time':6.75,'motor_no':68.0})

class AbilityTests(unittest.TestCase):
    def raw(self,end='20261031'):
        def one(i):
            b=bytearray(b' '*416);b[0:4]=str(3000+i).encode();b[4:12]='選手名前'.encode('cp932');b[39:41]=b'A1';b[166:174]=b'74007512';b[174:179]=b'20271';b[179:195]=b'20260501'+end.encode();return bytes(b)
        return b'\r\n'.join(one(i) for i in range(1200))
    def test_periods(self):
        import ability
        self.assertEqual([ability.periods(d) for d in ('2027-01-01','2027-04-30','2027-05-01','2027-11-02')],[['2610','2604'],['2610','2604'],['2610','2604'],['2704','2610']])
    def test_load_fallback_and_cache(self):
        import ability,tempfile
        from unittest import mock
        def get(u):
            if '2704' in u: raise ValueError('HTTP 404')
            return self.raw()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(ability,'unpack',side_effect=lambda x:x):
            t,url,span=ability.load('2027-07-03',get,d);self.assertEqual(t['3005'],{'index':75.12,'previous_index':74.0});self.assertIn('2610',url);self.assertEqual(span,'20260501〜20261031')
            self.assertEqual(ability.load('2027-01-01',None,d)[0]['3005']['index'],75.12)
        with self.assertRaises(ValueError): ability.parse(self.raw(end='20260430'),'2610')
    def test_field_and_rank(self):
        import collector as c,extras
        f={'entry':{'value':{k:{'registration':str(3000+int(k))} for k in '123456'}}};t={str(3000+i):{'index':50.0+i,'previous_index':None} for i in range(1,6)}
        c.set_ability(f,(t,'u','s'),'morning');self.assertEqual((f['ability']['status'],f['ability']['value']['6']),('partial',None));self.assertEqual(extras.field_ranks(f)['ability'],{'5':1,'4':2,'3':3,'2':4,'1':5})

class ScoringTests(unittest.TestCase):
    def setUp(self):
        self.p={str(100+i):{'rate':10.0-i*0.25,'rank':i,'starts':2,'total':20-i*0.5} for i in range(1,31)}
        self.p['900']={'rate':5.0,'rank':31,'starts':4,'total':20};self.p['901']={'rate':9.0,'rank':4,'starts':5,'total':45};self.p['902']={'rate':1.0,'rank':40,'starts':5,'total':5}
        self.e={1:dict(zip('123456',('900','901','902','101','102','103'))),5:dict(zip('123456',('104','105','106','107','108','101')))};self.t={1:'予選',5:'予選特選'}
    def run_it(self,day=4,race=1,asof=(3,12)):
        import scoring
        return scoring.race_fields(day,race,self.e,self.t,self.p,asof,(4,11))
    def test_points_match_official_first_day(self):
        import scoring
        g=lambda t,i:scoring.POINTS[t][i-1]
        for a,b,total in ((('予選',1),('予選特選',6),13),(('予選',5),('予選特選',1),13),(('予選',2),('予選特選',2),17),(('予選',4),('予選特選',4),10),(('予選',4),('予選特選',5),8),(('予選',3),('発祥地選抜',3),15),(('予選',1),('発祥地選抜',4),18),(('予選',4),('発祥地選抜',5),11),(('予選',2),('発祥地選抜',1),20),(('予選',2),('発祥地選抜',2),18)): self.assertEqual(g(*a)+g(*b),total)
    def test_battle(self):
        s,b,sure=self.run_it();x=b['boats'];line=x['1']['border_rate'];self.assertEqual(line,sorted((v['rate'] for v in self.p.values()),reverse=True)[17]);self.assertTrue(sure)
        self.assertEqual(s['1'][0],{'finish':1,'points':10,'rate':6.0});self.assertEqual(b['stage'],'予選最終日')
        import math
        need=math.ceil(line*5-20);self.assertEqual(x['1']['needed_points'],need);self.assertEqual(x['1']['condition'],f"{max(i for i,p in enumerate((10,8,6,4,2,1),1) if p>=need)}着以内")
        self.assertEqual((x['2']['label'],x['3']['label']),('安全圏','届かない'));self.assertEqual(x['4']['races_left_today'],[1,5])
    def test_no_lookahead_and_final(self):
        with self.assertRaises(ValueError): self.run_it(asof=(4,1))
        with self.assertRaises(ValueError): self.run_it(day=5)
        self.assertIn('目安',self.run_it(day=3,asof=(2,12))[1]['stage'])
        self.assertEqual({v['label'] for v in self.run_it(day=3,asof=(2,12))[1]['boats'].values()}&{'勝負駆け','届かない','安全圏'},set())
    def test_unknown_title(self):
        self.t[1]='謎の選抜';self.assertFalse(self.run_it()[2])

class WindTests(unittest.TestCase):
    T="24KBGN\n   1R       予選　　　　                 H1800m  曇り  風  北東　 4m  波　  3cm\n  10R       Ｓ戦一般戦　                 H1800m  晴　  風  無風　 0m  波　  1cm\n24KEND"
    def test_parse_and_save(self):
        import tempfile,wind
        self.assertEqual(wind.parse(self.T,'2026-12-31'),[['2026-12-31','1','曇り','北東','4','3'],['2026-12-31','10','晴','無風','0','1']])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'w.csv';wind.add(self.T,'2026-12-31',p);wind.add('24KBGN\n24KEND','2026-12-31',p);wind.add(self.T,'2026-12-31',p);self.assertEqual(len(wind.load(p)),2)
    def test_match_falls_back_and_ignores_future(self):
        import wind
        from unittest import mock
        patch=mock.patch.object(wind,'MIN',60);patch.start();self.addCleanup(patch.stop)
        row=lambda d,r,w:[d,'24',str(r),'逃げ' if w==1 else '差し']+[f'{4000+c}:{1 if c==w else 2}:0.10' for c in range(1,7)]
        H=[row('2026-12-01',i,1 if i%2 else 2) for i in range(1,101)]+[row('2027-01-01',1,6)];W=[['2026-12-01',str(i),'晴','北' if i<=70 else '西','6' if i<=10 else '1','3'] for i in range(1,101)]+[['2027-01-01','1','晴','北','6','3']]
        t=wind.table(H,W,'2027-01-01');self.assertEqual((t['全体']['races'],t['風向き:向い風']['races'],t['全体']['win_rates']['1']),(100,70,50.0))
        m=wind.match(t,{'direction':'北東(向い風)','wind':'6M'});self.assertEqual((m['condition'],m['races'],m['verdict']),('風向き:向い風',70,'全体と変わらない'))
        self.assertEqual(wind.match(t,{'direction':'南西(追い風)','wind':'1M'})['condition'],'全体');self.assertEqual(wind.read_exhibition({'direction':'','wind':'0M'}),('無風',0))
        with self.assertRaises(ValueError): wind.match(t,{'direction':'?','wind':'3M'})

class FakePage:
    """URLに応じてテスト用ページを返す。"""
    def goto(self,url,**k): self.url=url
    def content(self):
        if 'kekka.php' in self.url: return kekka()
        if 'syussou.php' in self.url: return syussou()
        raise RuntimeError('ページなし')

class FlowTests(unittest.TestCase):
    src={'program':None,'fixed':{},'open_api':None};daily={'points':None,'engines':None,'pre':None,'motors':{}}
    def run_race(self,phase,done=()):
        from unittest import mock
        import collector as c
        d={}
        with mock.patch.object(c.time,'sleep'):
            e=c.local_race(FakePage(),d,'2026-12-31',8,phase,self.src,self.daily,set(done))
            if phase=='archive': c.local_result(FakePage(),d,'2026-12-31',8,phase,e)
        return d
    def test_morning_has_no_live_items(self):
        d=self.run_race('morning');self.assertNotIn('exhibition_time',d);self.assertNotIn('result',d);self.assertEqual(d['entry']['status'],'verified');self.assertEqual(d['score_rate']['status'],'missing')
    def test_archive_keeps_morning_items(self):
        d=self.run_race('archive',done=('entry','comments'));self.assertNotIn('comments',d)
        for n in ('exhibition_time','lap_time','entry_order','exhibition_weather','expert_prediction','race_weather'): self.assertEqual(d[n]['status'],'verified',n)
        self.assertEqual(d['payout']['value'],[{'combination':'1-5-2','yen':1670}]);self.assertEqual(d['result']['technique'],'逃げ')
    def test_unfinished(self):
        import collector as c
        doc={'races':{'1':{'fields':{'result':{'value':1},'payout':{'value':1}}},'2':{'fields':{'result':{'value':1}}}}}
        self.assertEqual([r for r in (1,2,3) if c.unfinished(doc,r)],[2,3])

class Form(unittest.TestCase):
    def test_period_stats(self):
        import form
        row=lambda d,v,t,a,b:[d,v,'1',t,f'4001:{a}',f'4002:{b}','4003:3:0.20','','','']
        rows=[row('2026-12-20','21','逃げ','1:0.10','2:0.15'),row('2026-10-20','24','差し','2:0.20','1:0.10'),row('2026-10-21','24','まくり','F:F.01','K:'),row('2026-12-31','21','逃げ','1:0.10','2:0.15')]
        e={str(i):{'registration':str(4000+i)} for i in range(1,7)};t=form.table(rows,e,'2026-12-31','21')
        a=t['1'];self.assertEqual((a['1か月']['starts'],a['1か月']['escape_rate'],a['3か月']['starts'],a['3か月']['fl'],a['3か月']['escape_rate'],a['3か月']['lost_to']),(1,100.0,2,1,50.0,{'差し':50.0}))
        b=t['2']['3か月'];self.assertEqual((b['starts'],b['win_rate'],b['let_inner_escape_rate'],b['average_st'],b['st_rank']),(2,50.0,50.0,.125,1.5));self.assertEqual(t['2']['当地1年']['starts'],1)
        self.assertEqual(form.table(rows,e,'2026-12-31','21',list('213456'))['1']['1年']['starts'],0);self.assertEqual(t['6']['1年']['win_rate'],None)

if __name__=='__main__': unittest.main()
