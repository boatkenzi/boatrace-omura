"""大村公式(2026-12-31 8R)で確かめた表の並びを再現した、テスト用の最小ページ。"""
B=[('1','4822','百武翔','佐賀','A2/34歳/52.0kg','0','6.26','46.0','75','28.8%','5.81','39.1','86','23.7%','5','',''),
('2','3576','白水勝也','福岡','A1/54歳/51.5kg','0','6.17','42.3','44','45.0%','6.50','46.1','11','43.5%','6','',''),
('3','5261','岡暢祐','長崎','B1/28歳/52.0kg','1','4.84','27.8','46','36.9%','4.04','21.0','56','37.9%','5','.25',('1','5','.25','４')),
('4','4523','中村辰也','長崎','A2/38歳/52.2kg','0','6.11','38.7','19','32.6%','5.55','41.5','19','30.1%','4','',''),
('5','4966','田川大貴','長崎','B1/29歳/53.3kg','0','5.10','32.5','49','33.5%','5.51','40.0','66','37.9%','5','.14',('3','3','.14','３')),
('6','3906','飯山晃三','長崎','B1/49歳/60.8kg','0','3.83','21.0','13','42.3%','4.16','23.7','58','26.0%','5','.21',('2','4','.21','４'))]
td=lambda *v:''.join(f'<td>{x}</td>' for x in v)
def head(race='8'): return f'<table><tr><th>{race}R</th><td>予選</td><td>20:59</td></tr></table>'
def syussou(day='20261231',race='8',live_race='8',opt='12月31日',late=False,out=''):
    h=f'<select><option selected>{opt}</option></select>{day}'+head(race)
    h+='<table><tr><th>予想</th><th>艇</th><th colspan=2>選手情報</th><th>F</th><th>データ</th><th>全国</th><th>モーター</th><th>今節成績</th><th>今節<br>平均<br>ST</th><th>事故率</th><th>早見</th></tr><tr><th>L</th><th>当地</th><th>ボート</th></tr>'
    for b,(k,reg,n,br,i,f,nw,n2,mo,m2,lw,l2,bo,b2,ev,avg,run) in enumerate(B):
        runs=[[''],[''],[''],['']] if not run else [[x] for x in run]
        if run: runs[3][0]=f'<a href="/yosou/kekka.php?day=20261231&race={int(run[0]):02}">{run[3]}</a>'
        if late and k=='1': runs=[['8'],['1'],['.10'],['<a href="/yosou/kekka.php?day=20261231&race=08">１</a>']]
        r=[x+['']*13 for x in runs]
        h+=f'<tr>{td("◎",f"{k}<br>号<br>艇","<a></a>",f"{reg}<a>{n}</a>({br})<br>{i}",f,"出","○",f"{nw}<br>{n2}",f"<a>{mo}</a><br>{m2}","R",*r[0],avg,"0.94","1R")}</tr>'
        h+=f'<tr>{td("伸","◎","進",*r[1])}</tr><tr>{td("△","0","回","○",f"{lw}<br>{l2}",f"{bo}<br>{b2}","ST",*r[2])}</tr><tr>{td("M",ev,"着",*r[3])}</tr>'
    h+=f'</table><h2>展示航走終了後の直前生予想</h2><h3>2026年12月31日ただいま<strong><a>第{live_race}R</a></strong>（更新時間：<strong>20:39</strong>）</h3>'
    h+='<table><tr><th>進入</th><th>名前</th><th>ST</th><th>展示T</th><th>一周</th><th>回り足</th><th>直線</th><th>チルト</th><th>部品交換</th><th>スタート</th><th>評価</th></tr>'
    for b,s in zip(B,('.01','.06','F.08','.06','.10','.12')):
        if b[0]==out: h+=f'<tr><th>{b[0]}</th><th>{b[2]}</th>{td("","","","","","","欠場","","")}</tr>';continue
        h+=f'<tr><th>{b[0]}</th><th>{b[2]}</th>{td(s,"6.91","36.76","6.27","7.35","-0.5","","S","5")}</tr>'
    h+='</table><h2>記者の直前予想</h2><p>【見出し】<strong>百武が負けられない</strong>【本命】１ー２＝４５【狙い目】なし【短評】百武が逃げる。</p><p>【天候】くもり【気温】１１度【水温】１２度【波高】１センチ</p><p>【スタートライン】向い風【風向】北東【風速】１Ｍ</p><h2>6選手のコメント及び評価</h2>'
    h+='<table><tr><th>枠番</th><th>選手名</th><th>コメント</th><th>モーター</th><th>過去の<br>コメント</th></tr>'
    for b in B: h+=f'<tr><th>{b[0]}</th>{td(b[2][0]+"　"+b[2][1:],"出足は良さそう。"+("<br>(当日気配)「調整した」" if b[0]=="1" else ""),f"<p>{b[14]}点</p><p>{b[8]}号機</p>","過去のコメント")}</tr>'
    h+='</table><h2>前日予想</h2><p>本 命 度 ：80%</p><p>イン逃げ率 ：75%</p><p>進入枠なり率：70%</p><p><img alt="予想コメント"></p>百武がインからミスなく運ぶ<p><img alt="進入予想"></p>'
    h+='<table><tr>'+td('<img alt="←">','<img alt="1"><img alt="2"><img alt="3">','｜','<img alt="4"><img alt="5"><img alt="6">','<img alt="→">')+'</tr><tr>'+td('IN','スロー','','ダッシュ','OUT')+'</tr></table>'
    h+='<h2>全国コース別成績</h2><table><tr><th>枠番</th><th>選手名</th><th>■１着率 ■２着率 ■３着率 ■その他</th></tr><tr><th>コース別３連率</th><th>コース別平均ST</th><th>コース別平均ST順位</th></tr>'
    for b in B: h+=f'<tr><th rowspan=3>{b[0]}</th>{td(b[2],"<div><p>68</p><p>18</p><p>0</p><p>13</p></div>")}</tr><tr>{td("86.4%","0.13","2.40")}</tr><tr>{td("")}</tr>'
    h+='</table>※上記の値は2025年11月1日～2026年4月30日の値<table><tr><th>枠番</th><th>選手名</th><th></th>'+''.join(f'<th>{i}走</th>' for i in range(10,0,-1))+'<th>枠番<br>勝率</th><th>枠番<br>平均ST</th></tr>'
    for b in B: h+=f'<tr><th>{b[0]}</th>{td(b[2],"コース",*(["6"]+[""]*9),"9.20",".13")}</tr><tr>{td("着順",*"１１２１１１２２２Ｆ")}</tr><tr>{td("ST",*["24"]*10)}</tr>'
    return h+'</table>'
def kekka(race='8',empty=False):
    h='<select><option selected>2026年</option></select><select><option selected>12月</option></select><select><option selected>31日</option></select>'+head(race)
    if empty: return h
    h+='<table><tr><th>着</th><th>枠</th><th>選手名</th><th>コース</th><th>ST</th><th>タイム</th></tr>'
    N={b[0]:b[2] for b in B}
    for f,k,s,t in (('１','1','.10','1\'49"4'),('２','5','.11','1\'50"4'),('３','2','.14','1\'51"6'),('４','3','.12','1\'53"9'),('５','4','.09',''),('６','6','.16','')): h+=f'<tr><td>{f}</td><th>{k}</th>{td(N[k],k,s,t)}</tr>'
    i=lambda s:''.join(f'<img alt="{c}">' for c in s)
    h+=f'</table><table><tr><th><img alt="決まり手"></th><td>逃げ</td></tr></table><table><tr><th>2連勝単式</th>{td(i("1-5"),"1,090円","5番人気")}</tr><tr><th>3連勝単式</th>{td(i("1-5-2"),"1,670円","7番人気")}</tr><tr><th>3連勝複式</th>{td(i("1=2=5"),"330円","2番人気")}</tr></table>'
    return h+'<table>'+''.join(f'<tr><th>{a}</th><td>{b}</td></tr>' for a,b in (('天候','曇り'),('波高','1cm'),('風向','北東(向い風)'),('風速','1m'),('気温','11.0℃'),('水温','12.0℃'),('流速','─')))+'</table>'
