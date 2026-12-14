"""平成29年法律第63号の移行の検査を実行し、結果を docs/validation/ に保存する。

使い方:
  python -X utf8 docs/verify.py VALIDATOR REGISTRY HOLIDAY [VALIDATOR_COMMIT]

VALIDATOR は loj-validator の実行ファイル、REGISTRY は登録台帳の作業ツリー、
HOLIDAY は祝日法（19480720-law-178）の main の作業ツリー。
"""
from pathlib import Path
import hashlib, json, re, subprocess, sys, tempfile

repo = Path(__file__).resolve().parents[1]
exe, registry, holiday = (Path(a).resolve() for a in sys.argv[1:4])
revs = ['x4et1w5x', 'vwna0v95', 'ew4rzqkk']
frozen = 'f38956e9bf8c9dba6805ad2079959c0b616b3c42'
root = '86d502af6c64265ea96269ffeb6e160aef8139fa'
out = repo / 'docs/validation'
out.mkdir(exist_ok=True)
jobs = []
for rev in revs:
    v = repo / 'versions' / rev
    jobs += [(f'{rev}-L0', [v, '--level', 'L0']), (f'{rev}-L1', [v, '--level', 'L1'])]
jobs += [
    ('history-L3', [repo, '--level', 'L3']),
    ('rebuild', [repo, '--check', 'rebuild']),
    ('registry', [registry, '--check', 'registry', '--registration-space', 'law-of-japan']),
    ('relations-L4', ['--registry', registry, '--repository', repo, '--repository', holiday,
                      '--level', 'L4', '--registration-space', 'law-of-japan']),
]
with tempfile.TemporaryDirectory() as tmp:
    bundle = Path(tmp) / 'repo.bundle'
    subprocess.run(['git', '-C', str(repo), 'bundle', 'create', str(bundle), '--all'], check=True, capture_output=True)
    head = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
    jobs.append(('change', [bundle, '--base', root, '--head', head, '--legacy-boundary', root]))
    results = []
    for name, args in jobs:
        args = [str(a) for a in args]
        r = subprocess.run([str(exe), 'check', *args, '--format', 'json'], capture_output=True)
        report = json.loads(r.stdout)
        # 保存する結果から、この環境の絶対パスを除く。
        text = json.dumps(report, ensure_ascii=False, indent=2)
        for label, p in (('<repo>', repo), ('<registry>', registry), ('<holiday>', holiday), ('<bundle>', bundle)):
            for form in (str(p), str(p).replace('\\', '/')):
                text = text.replace(json.dumps(form)[1:-1], label)
        (out / f'{name}.json').write_bytes((text + '\n').encode())
        shown = [a if not Path(a).is_absolute() else Path(a).name for a in args]
        results.append({'name': name, 'exitCode': r.returncode, 'args': shown, 'results': report.get('results')})
        print(name, r.returncode, report.get('results'))
assert all(r['exitCode'] == 0 for r in results), 'Unexpected validation result'

for d in json.loads((repo / 'docs/sources/downloads.json').read_text(encoding='utf-8')):
    assert hashlib.sha256((repo / 'docs/sources' / d['file']).read_bytes()).hexdigest() == d['sha256'], d['file']

# 各版の本文が同じであること（段階施行の版は制定時の全文）。
texts = {(repo / 'versions' / r / f).read_bytes() for r in revs for f in ('main.md',)}
assert len(texts) == 1

# 旧本文（凍結点）と版の字句が、リンク・マーカー・見出し・項番号・空白を除いて一致すること（記録した差を除く）。
def show(path):
    return subprocess.check_output(['git', '-C', str(repo), 'show', f'{frozen}:{path}']).decode()
title = '天皇の退位等に関する皇室典範特例法'
def norm(t):
    t = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'<!--.*?-->', '', t)
    t = re.sub(r'^#+ ' + re.escape(title) + '$', '', t, flags=re.M)
    t = re.sub(r'附　則（[^）]*）', '附　則', t).replace('附　則', '')
    t = re.sub(r'^[>\s]*(#+\s*)?', '', t, flags=re.M)
    t = re.sub(r'^\s*(- |\d+\.\s*)', '', t, flags=re.M)
    t = re.sub(r'^[０-９]+　', '', t, flags=re.M)
    t = re.sub(r'^[一二三四五六七八九十]+　', '', t, flags=re.M)
    return re.sub(r'[\s\\　]', '', t)
v = repo / 'versions' / revs[0]
old = norm(show('article.md') + show('supplementary_provision.md'))
new = norm((v / 'main.md').read_text(encoding='utf-8') + (v / 'supplement.md').read_text(encoding='utf-8'))
for legacy_text, recorded in [('平成二十九年法律第▼▼▼号', '平成二十九年法律第六十三号'), ('平成二十九年法律第▼▼▼号', '平成二十九年法律第六十三号'), ('平成二十九年法律第▼▼▼号', '平成二十九年法律第六十三号')]:
    old = old.replace(legacy_text, recorded)
assert old == new, 'legacy wording differs'

# 旧ブランチの先端が凍結点のままであること。
assert subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'refs/remotes/origin/master'], text=True).strip() == frozen

def head_of(p):
    return subprocess.check_output(['git', '-C', str(p), 'rev-parse', 'HEAD'], text=True).strip()
summary = {
    'revisions': revs,
    'checks': results,
    'sourceHashesMatch': True,
    'versionTextsIdentical': True,
    'legacyWordingMatches': True,
    'legacyRefsUnchanged': True,
    'heads': {'law': head_of(repo), 'loj-registry': head_of(registry), '19480720-law-178': head_of(holiday),
              'loj-validator': sys.argv[4] if len(sys.argv) > 4 else None},
    'binarySha256': hashlib.sha256(exe.read_bytes()).hexdigest(),
}
(out / 'summary.json').write_bytes((json.dumps(summary, ensure_ascii=False, indent=2) + '\n').encode())
