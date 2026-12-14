const $=id=>document.getElementById(id), names={B:'무지급',C:'현금',D0:'비만료형 CBDC',D1:'만료형 CBDC'}, keys=Object.keys(names)
const metrics={real_consumption:'생활소비',financial_assets_end:'금융자산',arrears_end:'미납액'}
const bands={high:'상위',below_cutoff:'기준 미만',missing_score:'미연결'}
let A='D1',B='C',m='real_consumption',n=24,timer,rows,selected,policy,month
const fmt=(v,d=2)=>(v/10000).toLocaleString('ko-KR',{minimumFractionDigits:d,maximumFractionDigits:d})
const sign=v=>(v>0?'+':'')+fmt(v),sum=a=>a.reduce((s,v)=>s+v,0),mean=a=>sum(a)/a.length
const val=(h,c,i=n)=>m==='real_consumption'?sum(h[c].slice(0,i).map(r=>r[m]))/i:h[c][i-1][m]
const diff=h=>val(h,A)-val(h,B),cls=v=>v>0?'up':v<0?'down':''
const sel=(id,obj,value,title)=>'<select id="'+id+'" aria-label="'+title+'">'+Object.entries(obj).map(([k,v])=>'<option value="'+k+'" '+(value===k?'selected':'')+'>'+v+'</option>').join('')+'</select>'
const table=(head,body)=>'<table><thead><tr>'+head.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+body.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table>'
$('policies').innerHTML=sel('a',names,A,'비교 정책')+' − '+sel('b',names,B,'기준 정책')+'<button id="swap" aria-label="비교 순서 바꾸기">⇄</button>'
function setPair(a,b){A=a;B=b;$('a').value=A;$('b').value=B;draw()}
$('swap').onclick=()=>setPair(B,A)
$('a').onchange=e=>setPair(e.target.value,e.target.value===B?A:B)
$('b').onchange=e=>setPair(e.target.value===A?B:A,e.target.value)
$('filters').innerHTML=[['income','잔여소득',{'0':'없음','1':'있음'}],['low','초기 예금',{'1':'3개월 미만','0':'3개월 이상'}],['band','KDI AI 노출도',bands]].map(([id,t,o])=>'<label>'+t+sel(id,{'':'전체',...o},'',t)+'</label>').join('')+'<button id="reset">초기화</button>'
const filters=[...$('filters').querySelectorAll('select')]
filters.forEach(f=>f.onchange=()=>{stop();draw()})
$('reset').onclick=()=>{stop();filters.forEach(f=>f.value='');n=24;m='real_consumption';setPair('D1','C')}
function stop(){clearInterval(timer);timer=null;$('play').textContent='▶ 재생'}
function seek(i){n=i;draw()}
$('time').oninput=e=>{stop();seek(+e.target.value)}
$('play').onclick=()=>{if(timer)return stop();if(n===24)seek(1);$('play').textContent='Ⅱ 정지';timer=setInterval(()=>{seek(n+1);if(n>=24)stop()},800)}
function panel(id){stop();$(id).showModal()}
let focusHouse=null,cacheKey='',paths,scale
const num=v=>v.toLocaleString('ko-KR',{maximumFractionDigits:2,minimumFractionDigits:2})
const signed=v=>(v>0?'+':'')+num(v)
function bounds(values,ticks){
 const min=Math.min(0,...values),max=Math.max(0,...values),span=max-min||1
 const step=[1,2,2.5,5,10].map(v=>v*10**Math.floor(Math.log10(span/ticks))).find(v=>v>=span/ticks)||span/ticks
 const lo=Math.floor(min/step)*step,hi=Math.ceil(max/step)*step
 const width=hi-lo||step,labels=[]
 for(let v=lo;v<=hi+step*.001;v+=step)labels.push(+v.toFixed(4))
 return {labels,pos:v=>4+92*(v-lo)/width}
}
function prepare(){
 paths=rows.map(h=>{
 let total=0
 return h[A].map((r,i)=>{
 const b=h[B][i];total+=r.real_consumption-b.real_consumption
 return {x:total/10000/(i+1),y:(r.financial_assets_end-b.financial_assets_end)/10000}
 })
 })
 const all=paths.flat(),X=bounds(all.map(p=>p.x),6),Y=bounds(all.map(p=>p.y),5)
 scale=p=>[X.pos(p.x),100-Y.pos(p.y)]
 $('axes').innerHTML=[X,Y].map((axis,j)=>axis.labels.map(v=>'<i class="'+(j?'h':'v')+(v===0?' zero':'')+'" style="'+(j?'top:'+(100-axis.pos(v)):'left:'+axis.pos(v))+'%"><span>'+v.toLocaleString('ko-KR')+'</span></i>').join('')).join('')
 $('which').innerHTML='<option value="">전체 '+rows.length+'가구</option>'+rows.map(h=>'<option value="'+h.id+'">가구 '+h.id+'</option>').join('')
 $('points').innerHTML=rows.map(h=>'<button aria-label="가구 '+h.id+'"></button>').join('')
 ;[...$('points').children].forEach((el,i)=>{
 el.onclick=()=>{stop();focusHouse=focusHouse===rows[i]?null:rows[i];draw()}
 el.onfocus=el.onmouseenter=()=>{
 const p=paths[i][n-1], [x,y]=scale(p),t=$('tip')
 t.textContent='가구 '+rows[i].id+' · 소비 '+signed(p.x)+' / 자산 '+signed(p.y)+(question==='arrears'?' / 미납 '+sign(rows[i][A][n-1].arrears_end-rows[i][B][n-1].arrears_end):'')
 t.style.left='clamp(110px,'+x+'%,100% - 110px)';t.style.top=(y<15?'calc('+y+'% + 56px)':y+'%');t.hidden=false
 }
 el.onblur=el.onmouseleave=()=>$('tip').hidden=true
 })
}
$('which').onchange=e=>{stop();focusHouse=rows.find(h=>h.id===e.target.value)||null;draw()}
const questions={
 both:{match:p=>p.x>0&&p.y<0,label:'월평균 생활비 지출은 더 많고<br>월말 금융자산은 더 적었습니다.'},
 spend:{match:p=>p.x>0,label:'월평균 생활비 지출이<br>더 많았습니다.'},
 assets:{match:p=>p.y>0,label:'월말 금융자산이<br>더 많았습니다.'},
 arrears:{match:(p,h)=>h[A][n-1].arrears_end>h[B][n-1].arrears_end,label:'월말 미납액이<br>더 많았습니다.'}
}
let question='both'
$('question').onchange=e=>{stop();question=e.target.value;focusHouse=null;draw()}
function draw(){
 const q=questions[question]
 const payment={C:'현금',D0:'비만료형 CBDC',D1:'만료형 CBDC'}
 const via=c=>payment[c]+(c==='C'?'으로':'로')
 $('scenario').textContent=A==='B'?'기본소득을 '+via(B)+' 받는 경우와 받지 않는 경우를 비교하면':B==='B'?'기본소득이 없을 때와 비교해 '+via(A)+' 받으면':'기본소득을 '+payment[B]+' 대신 '+via(A)+' 받으면'
 if($('question').selectedOptions)$('prompt').textContent=$('question').selectedOptions[0].textContent
 $('compareLabel').textContent=names[B]+' 대비 '+names[A]

 rows=households.filter(h=>filters.every(f=>!f.value||String(h[f.id])===f.value))
 if(!rows.includes(focusHouse))focusHouse=null
 $('filterTitle').textContent=rows.length===50?'가구 필터':'필터 · '+rows.length+'가구'
 $('sample').textContent=rows.length+'가구 선택됨'
 $('more').disabled=$('play').disabled=!rows.length
 $('time').value=n;$('month').textContent=n+' / 24개월';$('asof').textContent=n+'개월 차'
 $('tip').hidden=true
 const key=A+B+rows.map(h=>h.id).join('')
 if(key!==cacheKey){cacheKey=key;prepare()}
 $('which').value=focusHouse?.id||''
 $('points').className=focusHouse?'focused':''
 $('trail').innerHTML=''
 if(!rows.length){$('summary').textContent='해당하는 가구가 없습니다.';$('stats').innerHTML='';$('extra').innerHTML='<button onclick="panel(\'filter\')">필터 조정</button>';return}
 const ps=paths.map(path=>path[n-1])
 ;[...$('points').children].forEach((el,i)=>{
 const p=ps[i],[x,y]=scale(p),active=rows[i]===focusHouse
 el.style.left=x+'%';el.style.top=y+'%'
 el.className=(q.match(p,rows[i])?'hit':'other')+(active?' active':'')
 el.setAttribute('aria-label','가구 '+rows[i].id+' 소비 '+signed(p.x)+' 금융자산 '+signed(p.y))
 el.setAttribute('aria-pressed',String(active))
 if(active)$('trail').innerHTML='<polyline vector-effect="non-scaling-stroke" fill="none" stroke="#468cde" stroke-width="2" opacity=".65" points="'+paths[i].slice(0,n).map(v=>scale(v).join(',')).join(' ')+'"/>'
 })
 const group=focusHouse?[focusHouse]:rows
 const avg=k=>mean(group.map(h=>ps[rows.indexOf(h)][k]))
 const stock=k=>mean(group.map(h=>(h[A][n-1][k]-h[B][n-1][k])/10000))
 
 
 let stats=[['월평균 실질 소비',avg('x')],['월말 금융자산',avg('y')]]
 if(!focusHouse){
 const count=ps.filter((p,i)=>q.match(p,rows[i])).length
 const share=(count/rows.length).toLocaleString('ko-KR',{style:'percent',maximumFractionDigits:1})
 $('summary').innerHTML='<strong class="share">'+share.slice(0,-1)+'<span>%</span></strong><small class="base">'+rows.length+'가구 중 '+count+'가구</small>'+q.label
 stats.push(['월말 미납액',stock('arrears_end')])
 if(question==='assets')stats.unshift(stats.splice(1,1)[0])
 if(question==='arrears')stats.unshift(stats.pop())
 $('extra').innerHTML='<span class="pos">●</span> 조건에 해당　<span style="color:#a4adbb">●</span> 그 외'+(question==='arrears'?'<br>점의 색은 미납액 차이를 나타냅니다.':'')
 }else{
 $('summary').innerHTML='<strong>가구 '+focusHouse.id+'</strong>'+names[B]+' 대비 '+names[A]
 stats.push(['월말 예금',stock('deposit_end')],['월말 ETF',stock('etf_end')])
 $('extra').innerHTML='<p id="quote"></p><button onclick="openHouse(rows.indexOf(focusHouse))">판단 기록과 지출 내역 ↗</button>　<button onclick="focusHouse=null;draw()">전체 보기</button>'
 $('quote').textContent=names[A]+' · '+(focusHouse[A][n-1].notes[1]||'')
 }
 $('stats').innerHTML='<small>'+ (focusHouse?'가구별 차이':'평균 차이')+' · 만 원</small>'+stats.map(([k,v])=>'<div>'+k+'<b>'+signed(v)+'</b></div>').join('')
 $('results').innerHTML='<b>'+rows.length+'가구 · '+n+'개월 차</b>'+table(['지급 조건','월평균 실질 소비','금융자산','미납 가구'],keys.map(c=>[names[c],fmt(mean(rows.map(h=>val(h,c)))),fmt(mean(rows.map(h=>h[c][n-1].financial_assets_end))),rows.filter(h=>h[c][n-1].arrears_end>0).length]))+'<small>금액은 만 원 단위입니다. 소비는 첫 달부터의 월평균, 금융자산과 미납은 월말 기준입니다.</small>'
 $('flows').innerHTML='<h2>지급한 CBDC는 어디로 갔을까?</h2><p>'+n+'개월간 선택한 가구의 명목 지급총액 기준입니다. 사용액에는 현금 결제를 대체한 금액도 포함됩니다.</p><div class="pair">'+['D0','D1'].map(c=>{
 const total=k=>sum(rows.map(h=>sum(h[c].slice(0,n).map(r=>r[k]))))
 const pct=v=>(v*100/total('cbdc_grant')).toFixed(2)+'%'
 return '<div><b>'+names[c]+'</b>'+[['사용',total('cbdc_consumption'),'up'],['만료',total('cbdc_expired'),'down'],['유효 잔액',sum(rows.map(h=>h[c][n-1].cbdc_end)),'']].map(([label,v,color])=>'<div class="row spread">'+label+'<b>'+pct(v)+'</b></div><div class="bar"><i class="'+color+'" style="width:'+pct(v)+'"></i></div>').join('')+'</div>'
 }).join('')+'</div>'
}
const itemNames={clothing:'의류',communication:'통신',daily_necessities:'생활용품',dining_out:'외식',durables:'내구재',food:'식비',healthcare:'의료',housing:'기타 주거',other_living:'기타 생활',private_education:'사교육',public_education:'공교육',public_transport:'대중교통',recreation:'오락',vehicle_maintenance:'차량 유지'}
const dlg=$('detail')
function openHouse(i){
 stop();selected=rows[i];month=n;policy=A
 dlg.innerHTML='<div class="row spread top"><b>가구 '+selected.id+'</b><button onclick="dlg.close()">닫기 ×</button></div><p>잔여소득 '+(selected.income?'있음':'없음')+' · 예금 '+(selected.low?'3개월 미만':'3개월 이상')+' · KDI AI 노출도 '+bands[selected.band]+'</p><div class="row"><input id="local" type="range" min="1" max="24" value="'+month+'" aria-label="가구 월 선택"><output id="localMonth"></output></div><div id="body"></div>'
 $('local').oninput=e=>{month=+e.target.value;showMonth()}
 showMonth();dlg.showModal();dlg.scrollTop=0
}
function showMonth(){
 const h=selected,i=month-1,r=h[policy][i]
 $('localMonth').textContent=month+'개월 차'
 const compare=(k,t)=>[t,...[A,B].map(c=>fmt(h[c][i][k]))]
 $('body').innerHTML='<h3>네 조건의 당월 결과</h3><small>만 원 · 소비는 2023년 가격, 금융자산과 미납액은 명목 월말 잔액</small>'+table(['정책','실질 소비','금융자산','미납액'],keys.map(c=>[names[c],...Object.keys(metrics).map(k=>fmt(h[c][i][k]))]))+
 '<details><summary>당월 집행 내역 비교 · 명목 만 원</summary>'+table(['항목',names[A],names[B]],[compare('consumption','생활소비 합계'),...Object.entries(itemNames).map(([k,t])=>[t,...[A,B].map(c=>fmt(h[c][i].items[k]))]),...[['rent_current','당월 월세'],['other_cash_spending','기타 현금 지출'],['payment','납부'],['cbdc_grant','CBDC 지급'],['cbdc_consumption','CBDC 사용'],['cbdc_expired','CBDC 만료'],['cbdc_end','CBDC 잔액'],['deposit_in','예금 입금'],['deposit_out','예금 인출'],['buy','ETF 매수'],['sell','ETF 매도'],['cash_end','현금 잔액'],['deposit_end','예금 잔액'],['etf_end','ETF 평가액']].map(([k,t])=>compare(k,t))])+'</details>'+
 '<h3>모델의 판단 기록　'+sel('policy',names,policy,'판단 기록 정책')+'</h3><p>모델이 작성한 설명에는 계산 오류가 있을 수 있습니다. 금액은 위 집행 내역을 기준으로 보세요. 회고는 3개월마다 표시합니다.</p>'+r.notes.map((v,j)=>'<details '+(j===1?'open':'')+'><summary>'+['소비 계획','당월 선택','자산 운용','분기 회고'][j]+'</summary><p id="note'+j+'"></p></details>').join('')+'<br>'
 r.notes.forEach((v,j)=>$('note'+j).textContent=v||'기록 없음')
 $('policy').onchange=e=>{policy=e.target.value;showMonth()}
}
draw()
