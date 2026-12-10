"""Paper figures from immutable completed aggregates. No model calls."""
import json,hashlib,statistics as st
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/phase2_main50_paper_figures_v2_20261208';OUT.mkdir(exist_ok=True)
font_manager.fontManager.addfont('/System/Library/Fonts/AppleSDGothicNeo.ttc')
plt.rcParams.update({'font.family':'Apple SD Gothic Neo','axes.unicode_minus':False,'font.size':11,'axes.spines.top':False,'axes.spines.right':False,'pdf.fonttype':42})
SRC=ROOT/'outputs/phase2_main50_v53_live/completion_analysis_20261205/paths_private.json'
raw=SRC.read_bytes();sha=hashlib.sha256(raw).hexdigest();ps=json.loads(raw)
cs=['B','C','D0','D1'];labels=['B 무지급','C 현금','D0 CBDC\n만료 없음','D1 CBDC\n만료 있음'];colors=['#777777','#2166AC','#32936F','#CC6677']
idx={(p['household'],p['condition']):p for p in ps};hs=sorted({p['household'] for p in ps});assert len(hs)==50 and len(idx)==200
assert all(len(p['months'])==24 and p['completed_cycles']==24 for p in ps)
vals={c:[sum(m['real_consumption'] for m in idx[h,c]['months'])/24/10000 for h in hs] for c in cs}
plot_data={}
def save(fig,name):
 plot_data[name]=[dict(xlabel=ax.get_xlabel(),ylabel=ax.get_ylabel(),title=ax.get_title(),lines=[dict(x=list(map(float,line.get_xdata())),y=list(map(float,line.get_ydata()))) for line in ax.lines],bars=[p.get_height() for p in ax.patches if hasattr(p,"get_height")],collections=[dict(offsets=c.get_offsets().tolist()) for c in ax.collections],texts=[t.get_text() for t in ax.texts]) for ax in fig.axes]
 fig.savefig(OUT/(name+'.png'),dpi=220,bbox_inches='tight');fig.savefig(OUT/(name+'.pdf'),bbox_inches='tight');plt.close(fig)
fig,ax=plt.subplots(figsize=(8.5,5));bp=ax.boxplot([vals[c] for c in cs],tick_labels=labels,showfliers=False,patch_artist=True,medianprops={'color':'black'})
for box,col in zip(bp['boxes'],colors):box.set_facecolor(col);box.set_alpha(.22)
for i,c in enumerate(cs,1):
 ax.scatter(np.full(50,i)+np.linspace(-.15,.15,50),vals[c],s=12,alpha=.6,color=colors[i-1]);ax.scatter(i,st.mean(vals[c]),marker='D',color='black',s=35,zorder=5)
ax.set_ylabel('24개월 실질소비 월환산액 (만원, 2023년 가격)');ax.set_title('조건별 소비 분포: 각 점은 한 가구');ax.grid(axis='y',alpha=.18)
fig.text(.02,-.015,'상자: 사분위 범위 · 가로선: 중앙값 · 검은 마름모: 평균 · 모든 50가구 표시\n수염: 1.5×사분위 범위 내 관측값 · 신뢰구간이 아님 · 조건별 1회 실행',fontsize=9)
save(fig,'figure1_consumption_distribution')
fig,axs=plt.subplots(1,3,figsize=(12,4.5),sharey=True)
for ax,(a,b,title) in zip(axs,[('B','C','현금 - 무지급'),('C','D0','만료 없는 CBDC - 현금'),('D0','D1','만료 있는 CBDC - 만료 없는 CBDC')]):
 v=sorted(vals[b][i]-vals[a][i] for i in range(50));ax.bar(range(1,51),v,color=['#2166AC' if x>=0 else '#CC6677' for x in v],width=.85)
 ax.axhline(0,color='black',linewidth=.7);ax.set_title(title,fontsize=11);ax.set_xlabel('차이 크기순 가구 (패널별 별도 정렬)');ax.text(.04,.96,f'증가 {sum(x>1e-7 for x in v)}/50\n평균 {st.mean(v):+.2f}만원\n중앙값 {st.median(v):+.2f}만원',transform=ax.transAxes,va='top',fontsize=9);ax.grid(axis='y',alpha=.15)
axs[0].set_ylabel('실질소비 월환산 차이 (만원, 2023년 가격)');fig.tight_layout();save(fig,'figure2_paired_differences')
fig,axs=plt.subplots(1,2,figsize=(11,4.5))
for c,label,col in zip(cs,labels,colors):
 group=[idx[h,c] for h in hs]
 for ax,k in zip(axs,['real_consumption','financial_assets_end']):
  ax.plot(range(1,25),[st.mean(p['months'][i][k] for p in group)/10000 for i in range(24)],label=label.replace('\n',' '),color=col,linewidth=2)
for ax in axs:ax.set_xlabel('실험 개월');ax.set_xticks([1,6,12,18,24]);ax.grid(alpha=.15);ax.legend(fontsize=8)
axs[0].set_title('월별 평균 생활소비');axs[0].set_ylabel('실질 월소비 (만원, 2023년 가격)')
axs[1].set_title('월말 평균 금융자산');axs[1].set_ylabel('명목 금융자산 (만원)')
fig.text(.04,-.025,'각 선은 50가구 평균. 13개월부터 실질소비 환산계수 변경(111.59/114.18).\n금융자산 = 현금 + 예금 + ETF 평가액; CBDC 잔액 제외, 부채·미납 차감 전.',fontsize=9)
fig.tight_layout();save(fig,'figure3_time_paths')
lines=['# 본문용 표·그림 묶음','', '2026-12-08. 50가구×4조건×24개월 전체 사용. 원집계 해시 불변, 추가유료0. 아래 표의 표준편차는 가구 간 차이이며 LLM 반복변동이나 표본추출 신뢰구간이 아니다.','', '## 표1. 조건별 수준','', '| 조건 | 실질소비 월환산 평균 | 중앙값 | 표준편차 | 명목 기말 금융자산 평균 |','|---|---:|---:|---:|---:|']
for c,label in zip(cs,labels):lines.append(f"| {label.replace(chr(10),' ')} | {st.mean(vals[c]):.2f} | {st.median(vals[c]):.2f} | {st.stdev(vals[c]):.2f} | {st.mean(idx[h,c]['months'][-1]['financial_assets_end'] for h in hs)/10000:.2f} |")
lines+=['','단위: 만원. 소비는2023가격 실질 누적÷24, 기말 금융자산은명목. 서로 다른 가격 기준을 동일한 실질 자산으로 오인하지 않는다.','', '## 표2. 동일가구 6쌍 차이','', '| 비교 | 평균 | 중앙값 | 표준편차 | 증가 | 동일 | 감소 |','|---|---:|---:|---:|---:|---:|---:|']
from itertools import combinations
for a,b in combinations(cs,2):
 v=[vals[b][i]-vals[a][i] for i in range(50)];lines.append(f"| {b}-{a} | {st.mean(v):+.2f} | {st.median(v):+.2f} | {st.stdev(v):.2f} | {sum(x>1e-7 for x in v)} | {sum(abs(x)<=1e-7 for x in v)} | {sum(x< -1e-7 for x in v)} |")
lines+=['','단위: 2023년 가격 실질소비 월환산 차이(만원). 비교명은 앞 조건−뒤 조건이며, 각 가구의24개월 누적 차이를24로 나눈 후 가구 간 요약했다. 동일한50가구·가중치에서는 평균의 차이와 차이의 평균이 같지만, 중앙값과 증감가구수는 반드시 가구별 차이로 계산한다. 표시값은 원정밀도에서 각각 반올림해 표1의 반올림값끼리 뺀 값과0.01만원 차이가 날 수 있다.','', '## 그림과 본문 캡션','', '그림1. 조건별24개월 실질소비 월환산 분포. 전체50가구를 표시하며 상자·점·평균으로 이질성을 보여준다.','', '그림2. 주요3쌍 동일가구 소비 차이. 모든50가구 포함, 패널별 독립정렬로 같은 x위치가 같은 가구는 아니다. 증가·감소가 함께 존재하며 정책만의 인과효과를 분리한 그림은 아니다.','', '그림3. 월별50가구 평균 경로. 소비는2023년 가격 실질 월액, 금융자산은각 월말 명목 잔액이다. 13개월부터 실질환산계수가 바뀌므로 해당월 하락을 전부 행동 변화로 해석하지 않는다. 평균경로를 모든가구의 행동으로 해석하지 않는다. 금융자산 증가를 예금 순입금이나 경제학적 총저축과 동일시하지 않는다.','', '최신 PNG와PDF는 outputs/phase2_main50_paper_figures_v2_20261208에 보존했다. 이전판은 별도 보존했다. 실험방법/가구선정/단회실행/형식복구·별도재시도/의미진단/비교모형 범위/재현자료 목록은 최종 제출 문서에 함께 연결해야 한다. 이 파일만으로 최종 제출 완료는 아니다.']
(ROOT/'research/phase2_main50_paper_tables_figures_20261208.md').write_text('\n'.join(lines)+'\n')
assert hashlib.sha256(SRC.read_bytes()).hexdigest()==sha
(OUT/'validation.json').write_text(json.dumps(dict(households=50,paths=200,months=4800,source_sha256=sha,source_unchanged=True,paid_calls=0),indent=2))
print(OUT)

(OUT/'plot_data.json').write_text(json.dumps(plot_data,ensure_ascii=False,indent=2))
