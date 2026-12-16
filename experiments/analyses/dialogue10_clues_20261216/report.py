"""Build a short Korean comparison, keeping per-position records behind disclosure controls."""
from pathlib import Path
import json
from html import escape as e
from collections import defaultdict
P=Path(__file__).resolve().parent/'private'
load=lambda p:json.loads((P/p).read_text(encoding='utf-8-sig'))
d=load('comparison.json')
a=load('rules.json')
s=d['stats']
summary=a['summary']
descriptions=load('observations.json')
assert list(descriptions)==[str(i) for i in range(1,11)]
def table(names,rows,cl=''):
    hd=''.join(f'<th>{e(v)}</th>' for v in names)
    body=''.join('<tr>'+''.join(f'<td>{v}</td>' for v in cells)+'</tr>' for cells in rows)
    return f'<div class="scroll"><table class="{cl}"><thead><tr>{hd}</tr></thead><tbody>{body}</tbody></table></div>'
def statistic(title,first,last):
    return f'<div>{title}<b>{first:,} → {last:,}</b></div>'
cards=statistic('검사에서 찾은 규칙',summary['prior']['matched_rules'],summary['expanded']['matched_rules'])
cards+=statistic('10문장에 보낸 규칙 종류',s['old_rules'],s['new_rules'])
cards+=statistic('문장 작성에 쓴 토큰',s['old_total_tokens'],s['new_total_tokens'])
rows=[];details=[];involved=defaultdict(set)
for x in d['cases']:
    i=x['n'];previous=x['before'];current=x['after']
    a1=previous['answer'];a2=current['answer']
    note=descriptions[str(i)]
    label=f"{i}. {e(x['text'])}"
    rows.append([f'<a href="#case{i}">{label}</a>',e(a1),e(a2),e(note)])
    old_keys=set(map(tuple,previous['ids']))
    content=[]
    for key,h in zip(current['ids'],current['hints']):
        involved[key[1]].add(i)
        changed=tuple(key) not in old_keys
        content.append(['<b>추가</b>' if changed else '기존',e(h['position']),e(' · '.join(h['candidate_forms'])),e(h['usage'])])
    order='<small>기존 후보 중 일부는 제시 순서도 달라졌습니다.</small>' if not x['old_order_preserved'] else ''
    details.append(f'<details id="case{i}"><summary>{label}<span>{len(old_keys)} → {len(content)}건</span></summary><article>{order}'+table(['후보','적용 위치','가능한 표현','쓰임'],content)+'</article></details>')
listing=[]
for k,r in sorted(a['rules'].items(),key=lambda item:(item[1]['prior'],item[1]['title'])):
    listing.append([e(r['title']),e(' · '.join(r['forms'])),'기존' if r['prior'] else '<b>새로 도달</b>',', '.join(map(str,sorted(involved[k]))) or '—'])
assert len(listing)==59
ratio=100*(s['new_total_tokens']/s['old_total_tokens']-1)
html=f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>검색을 넓힌 뒤 달라진 대화 10개</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;background:#fafbf8;color:#193229;font:16px/1.55 system-ui,'Malgun Gothic',sans-serif;word-break:keep-all}}
main{{max-width:1040px;margin:auto;padding:30px 20px 58px}}h1,h2{{letter-spacing:-.045em;line-height:1.28}}h1{{font-size:clamp(24px,4.2vw,35px);margin:8px 0 18px}}h2{{font-size:21px;margin:27px 0 10px}}small{{color:#465f53}}p{{margin:9px 0}}
.stats{{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}}.stats div{{font-size:14px;padding:14px;background:#D2E7D3;border-radius:11px}}.stats div:last-child{{background:#F6DDD0}}.stats b{{display:block;font-size:clamp(19px,3vw,27px);font-variant-numeric:tabular-nums}}
b,a{{color:#1b5a3d}}a{{text-underline-offset:3px}}.scroll{{overflow:auto;border-radius:10px;border:1px solid #d4e1d7}}table{{border-collapse:collapse;width:100%;font-size:15px;text-align:left;background:white}}th,td{{padding:11px;vertical-align:top;border-bottom:1px solid #e2ebe3}}th{{background:#e3f0e4;white-space:nowrap}}tr:last-child td{{border-bottom:0}}.cases{{table-layout:fixed}}.cases td:nth-child(3){{font-weight:600;background:#f0f7ee}}.cases tr:nth-child(2) td:nth-child(3),.cases tr:nth-child(4) td:nth-child(3){{background:#D2E7D3}}.cases td:nth-child(4){{color:#594031}}.focus{{border-left:5px solid #94B396;padding:8px 14px;margin:15px 0;background:#eff6ec}}details{{border-bottom:1px solid #cad9cd}}summary{{padding:12px 2px;cursor:pointer;font-weight:620}}summary span{{float:right;color:#43614b}}article{{padding:0 0 15px}}.bottom{{margin-top:25px;color:#52665b;font-size:14px}}
@media(max-width:730px){{main{{padding:17px 12px}}.stats{{grid-template-columns:1fr 1fr}}.stats div:last-child{{grid-column:1/-1}}.stats div{{padding:10px}}.cases,.cases tbody,.cases tr,.cases td{{display:block}}.cases thead{{display:none}}.cases tr{{border-bottom:3px solid #94B396}}.cases td{{padding:8px 12px}}.cases td:nth-child(2):before{{content:'이전　';color:#885139}}.cases td:nth-child(3):before{{content:'이번　';color:#265d40}}summary span{{float:none;display:block}}}}
</style></head><body><main>
<small>2026년 12월 16일　·　KG v3 유지　·　Qwen4</small>
<h1>‘샀노?’와 ‘먹었나?’가 나왔지만, 놓친 표현도 있습니다</h1>
<div class="stats">{cards}</div>
<div class="focus">기존에는 ‘샀어?’와 ‘먹었어?’ 모두 끝의 ‘어’로 찾았습니다. 이번에는 <b>어디를 묻는지, 예·아니오로 답하는지</b>도 검색에 썼습니다. 기존 후보는 모두 유지했습니다.</div>
<p>규칙마다 저장된 조건에서 검사값을 만들어 Neo4j에서 59개 규칙과 60개 조건 묶음을 확인했습니다. 실제 대화 10개에서는 그중 {s['new_rules']}종이 작성 모델에 전달됐습니다.</p>
<h2>최종 문장 비교</h2>
<small>원문을 누르면 그 위치에 보낸 후보가 펼쳐집니다. Qwen이 쓴 문장을 그대로 실었습니다.</small>
{table(['표준어','기존 검색','분석 단서 추가','확인한 점'],rows,'cases')}
<h2>다음에 확인할 점</h2>
<p>질문 하나를 찾아도 서로 다른 용법이 함께 옵니다. ‘남았어?’에 ‘-나’와 ‘-제’가 모두 전달됐고 결과는 ‘남았제?’였습니다. 다음에는 후보를 그대로 두고 문맥과 더 잘 맞는 표현을 먼저 보여주는 방법을 비교할 수 있습니다.</p>
<h2>자리별로 전달한 후보</h2>
<small>한 규칙이 여러 위치에 가거나 쓰임이 달라 반복될 수 있습니다. 전체 {s['old_hints']} → {s['new_hints']}건입니다.</small>
{''.join(details)}
<details><summary>규칙 59개 전체 확인표</summary><article><p>위쪽 9개는 이번에 검색으로 처음 도달했습니다. 문장 번호는 후보로 전달한 경우입니다. 해당 표현을 실제로 썼다는 뜻은 아닙니다.</p>{table(['문법 규칙','표현','검색','문장 번호'],listing)}</article></details>
<details><summary>실험 조건과 토큰 사용량</summary><article>
<p>이전과 같은 10문장의 형태·절·관계·뜻 분석을 그대로 사용했습니다. 지식 목록만 바꿔 Neo4j에서 읽고, 같은 지시로 Qwen에 문장별 한 번씩 작성을 요청했습니다. 질문 종류는 검색에 썼고 작성 입력에 별도 칸을 추가하지 않았습니다.</p>
<p>질문 종류와 보조용언·피동·‘-겠-’ 같은 구체적인 단서를 우선합니다. 문법 단서를 자리마다 최대 한 종류 추가합니다. 시제·높임이 맞으면 점수를 더하고, 일치하지 않아도 기존 후보를 빼지 않습니다. 같은 단서의 연결은 전부 따라갑니다.</p>
<p>작성 입력 {s['old_prompt_tokens']:,} → {s['new_prompt_tokens']:,}토큰, 출력 {s['old_completion_tokens']:,} → {s['new_completion_tokens']:,}토큰으로 총 {ratio:.1f}% 증가했습니다. 작성 요청의 경과 시간 합계는 {s['old_seconds']:.1f} → {s['new_seconds']:.1f}초입니다. 분석 비용은 제외했습니다.</p>
<p>10건 중 {s['old_order_changed']}건은 기존 후보의 순서도 바뀌었습니다. 각 방식당 한 번씩 생성했으므로 추가된 후보 하나가 결과를 바꿨다고 단정할 수 없습니다. 자연스러움은 따로 평가하지 않았습니다.</p></article></details>
<p class="bottom">비교용 실행입니다. 공용 웹 실험실의 기본 검색 방식과 KG는 유지했습니다.</p></main>
<script>function show(){{let t=document.getElementById(location.hash.slice(1));if(t&&t.tagName==='DETAILS'){{t.open=true;t.scrollIntoView()}}}}addEventListener('hashchange',show);show();document.querySelectorAll('a[href^="#case"]').forEach(a=>a.addEventListener('click',()=>document.getElementById(a.hash.slice(1)).open=true))</script>
</body></html>"""
(P/'report.html').write_text(html,encoding='utf-8')
print(len(rows),'inputs',len(listing),'rules',len(involved)-sum(not x for x in involved.values()),'sent')
if __name__=='__main__': assert len(rows)==10

