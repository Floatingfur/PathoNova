"""Create a chapter-ordered memory sheet and an explicit, privacy-preserving split index."""
from pathlib import Path
from collections import Counter,defaultdict
import csv,json
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'models/study'
M=ROOT/'data/manifests'
def load(f):return json.loads(f.read_text(encoding='utf-8-sig'))
def main():
    book=load(D/'book.json')
    atlas=load(D/'atlas.json')
    chapters='一 二 三 四 五 六 七 八 九 十 十一 十二 十三 十四 十五 十六 十七 十八 十九 二十'.split()
    seen=defaultdict(list)
    for r in atlas:seen[r['id']].append(r)
    lines=['# 病理学看图默写要点','','据《病理学》第 10 版整理。括号内为纸书页码。单张图可能只显示部分特征，待核对题签请看本地图谱的提示。','']
    current=''
    for k in sorted(seen,key=lambda k:chapters.index(book[k]['chapter'][1:].split('章')[0])):
        c=book[k]
        if current!=c['chapter']:
            current=c['chapter']
            lines+=['## '+current,'']
        lines+=['### '+c['name'],'']
        for kind,cn in [('gross','大体'),('micro','镜下')]:
            subset=[r for r in seen[k] if r['kind']==kind]
            if not subset:continue
            mark=' · 题签待核对' if all('需核对' in r['note'] for r in subset) else ''
            lines+=['**%s** （第 %s 页%s）'%(cn,c[kind+'_pages'],mark),'']
            lines+=['%d. %s'%(i+1,v) for i,v in enumerate(c[kind])]
            lines+=['']
            if c.get(kind+'_note'):lines+=['> '+c[kind+'_note'],'']
    (ROOT/'docs/考前默写要点.md').write_text('\n'.join(lines),encoding='utf8')
    latest=load(D/'report.json').get('version')=='2.1'
    rows=load(M/('study_v21_split.json' if latest else 'study_split.json'))
    table=[]
    for r in rows:
        final='train' if latest and r['kind']=='gross' and r['split']=='val' else r['split']
        table.append([r['split'],final,r['kind'],r['id'],book[r['id']]['name'],r['source'],r['group'],r.get('train_path',r['path']),r['path'],
                      '|'.join(p['path'] for p in r.get('patches',[])),r.get('url',''),r.get('license',''),r['key']])
    with (M/('study_v21_index.csv' if latest else 'study_index.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['split','final_classifier','kind','id','病名','来源','分组','模型输入','原图或全景','配对局部','来源网址','许可','组合校验值'])
        w.writerows(table)
    with (M/'atlas_index.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['章节','病名','类型','来源','考试资料页序','图谱文件','用途','图像提示','教材依据','纸书页码','教材提示'])
        for r in atlas:
            c=book[r['id']];k=r['kind']
            w.writerow([c['chapter'],c['name'],k,r['source'],r['page'] or '','models/study/atlas/%d.jpg'%r['i'],r['split'],r['note'],
                        ' / '.join(c[k]),c[k+'_pages'],c.get(k+'_note','')])
    print('cards',len(seen),'entries',len(atlas),'samples',len(table))
if __name__=='__main__':main()
