"""Offline validation of the curated public package (no API or private inputs)."""
from pathlib import Path
import ast, hashlib, json, re
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'05_final_submission'
def main():
    failures=[]; python_count=json_count=links_count=0
    manifest=json.loads((BASE/'SOURCE_MANIFEST.json').read_text())
    for item in manifest['files']:
        p=ROOT/item['public']
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=item['public_sha256']:
            failures.append('hash: '+item['public'])
    texts=list(BASE.rglob('*.md'))+list(BASE.rglob('*.py'))+list(BASE.rglob('*.json'))
    texts += [ROOT/'README.md',ROOT/'EVIDENCE_INDEX.md',ROOT/'DATA_POLICY.md',ROOT/'CODE_MAP.md']
    for p in texts:
        text=p.read_text()
        if p.suffix=='.py':ast.parse(text);python_count+=1
        if p.suffix=='.json':json.loads(text);json_count+=1
        for pattern in [r'sk-[A-Za-z0-9_-]{16,}',r'/Users/[^\s]+',r'AKIA[A-Z0-9]{16}',r'-----BEGIN .*PRIVATE KEY']:
            if re.search(pattern,text):failures.append('sensitive pattern: '+str(p.relative_to(ROOT)))
        if p.suffix=='.md':
            for url in re.findall(r'\]\(([^)]+)\)',text):
                if url.startswith(('http:','https:','#')):continue
                links_count+=1
                if not (p.parent/url.split('#')[0]).exists():failures.append('link: '+str(p.relative_to(ROOT))+': '+url)
    print(json.dumps(dict(status='PASS' if not failures else 'FAIL',manifest_files=len(manifest['files']),python_syntax_files=python_count,json_files=json_count,local_links=links_count,failures=failures),ensure_ascii=False,indent=2))
    if failures:raise SystemExit(1)
if __name__=='__main__':main()
