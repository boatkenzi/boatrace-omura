"""得点率早見と勝負駆け。公式の得点率ランキングから計算する(公式の早見表ではない)。

点数表は 2026-12-31(初日)の全レース結果と、翌日の公式得点を突き合わせて確かめた値。
"""
import math

POINTS={'予選':(10,8,6,4,2,1),'予選特選':(11,9,7,6,4,3),'発祥地選抜':(12,10,9,8,7,None)}
BORDER=18  # 準優勝戦3レース分。節によって変わることがある。

def table(title):
    """-> (1着〜6着の点, 確かめた点数表か)"""
    return (POINTS[title],True) if title in POINTS else (POINTS['予選'],False)

def border_rate(points, border=BORDER):
    r=sorted((x['rate'] for x in points.values() if x['rate'] is not None),reverse=True)
    return r[border-1] if len(r)>=border else None

def race_fields(day, race, entries, titles, points, asof, last):
    """早見表と勝負駆け。

    day: 何日目 / entries: {レース: {艇番: 登録番号}} 当日全レース / titles: {レース: 種別}
    asof: 得点率の集計時点(日目,レース) / last: 予選の最後(日目,レース)
    """
    if asof>=(day,race): raise ValueError('得点率の時点が対象レースより後なので使わない')
    if (day,race)>last: raise ValueError('予選ではないレース')
    line=border_rate(points);scen={};battle={};final=day==last[0];sure=table(titles.get(race,''))[1]
    def open_race(r): return (day,r)>asof and (day,r)<=last
    for k,reg in entries[race].items():
        x=points.get(reg) or {'rate':None,'rank':None,'starts':0,'total':0}
        n,total=int(x['starts'] or 0),x['total'] or 0
        scen[k]=[{'finish':i,'points':p,'rate':round((total+p)/(n+1),2) if p is not None else None} for i,p in enumerate(table(titles.get(race,''))[0],1)]
        today=sorted(r for r,e in entries.items() if reg in e.values() and open_race(r));m=len(today)
        b={'rate':x['rate'],'rank':x['rank'],'races_left_today':today,'border_rate':line,'needed_points':None,'label':'計算できない','condition':''}
        if line is not None and m:
            need=max(0,math.ceil(round(line*(n+m)-total,6)));tables=[[p for p in table(titles.get(r,''))[0] if p is not None] for r in today]
            b['needed_points']=need
            if need<=sum(min(t) for t in tables): b.update(label='安全圏',condition='完走すれば届く')
            elif need>sum(max(t) for t in tables): b.update(label='届かない',condition='今日すべて1着でも届かない')
            elif m==1:
                worst=max(y['finish'] for y in scen[k] if y['points'] is not None and y['points']>=need)
                b.update(label='勝負駆け',condition=f'{worst}着以内')
            else: b.update(label='勝負駆け',condition=f'今日の{m}走で合計{need}点')
        # 最終日より前は翌日以降で挽回できるため、勝負駆けと言い切らない。
        if not final: b['label']={'安全圏':'今日は線の上を保てる','勝負駆け':'今日の着順しだいで線の上','届かない':'今日中は線に届かない'}.get(b['label'],b['label'])
        battle[k]=b
    return scen,{'stage':'予選最終日' if final else '予選の途中(目安)','border':BORDER,'boats':battle},sure
