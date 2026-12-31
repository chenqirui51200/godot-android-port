import sys,re,json,subprocess as sp,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from input_audit import summarize
mode,p,*arg=sys.argv[1:];p=Path(p).resolve()
def need(ok,msg):
    if not ok:raise SystemExit(msg)
if mode=='inspect':
    need(not (p/'project.godot').is_symlink(),'symlink')
    t=(p/'project.godot').read_text(encoding='utf-8-sig')
    print('\n'.join(l for l in t.splitlines() if l.startswith(('config/features','run/main_scene','renderer/','common/physics','window/','run/max_fps'))))
    print('input_audit:',json.dumps(summarize(p),ensure_ascii=False))
    risk=[str(x.relative_to(p)) for x in p.rglob('*') if x.is_symlink() or x.suffix.lower() in ('.cs','.csproj','.gdextension','.so','.aar','.jks','.keystore','.p12') or x.name in ('addons','android','export_credentials.cfg','.env')]
    print('review:',risk[:60]);need(not risk and re.search(r'(?m)^config/features\s*=.*"4\.8"',t),'转人工复核')
elif mode in ('log','stdout','stderr'):
    # In mixed logs, unknown ERROR lines require review, not silent acceptance.
    serious = re.compile(r'SCRIPT ERROR|Parse Error|libc\.musl|calling init: /(?:usr/)?lib/|Segmentation fault|corrupted size')
    engine = re.compile(r'^ERROR:\s*(?:Failed|Cannot|Could not|Unable|Condition |Invalid|No |Error |Resource |Class |Method |Node |Attempt |Script |File |Parameter |FATAL)',re.I)
    bad=[]; review=[]
    lines=p.read_text(errors='replace').splitlines()
    for i,line in enumerate(lines):
        error=line.lstrip().startswith('ERROR:')
        trace=i+1<len(lines) and lines[i+1].lstrip().startswith(('at:','at '))
        if serious.search(line) or (error and (mode=='stderr' or engine.match(line.lstrip()) or trace)):
            bad.append(i+1)
        elif error:
            review.append(i+1)
    if review: print(f'需人工复核 {p.name} 普通输出或不明确 ERROR 行：{review[:20]}',file=sys.stderr)
    need(not bad,f'检查失败：{p.name} 行 {bad[:20]}：'+(repr(lines[bad[0]-1][:240]) if bad else ''))
elif mode=='apk':
    with zipfile.ZipFile(p) as z:
        names=set(z.namelist());need(len(names)==len(z.infolist()) and z.testzip() is None,'ZIP/CRC')
        need({'AndroidManifest.xml','classes.dex','lib/arm64-v8a/libgodot_android.so'}<=names,'APK layout')
        need({n.split('/')[1] for n in names if n.startswith('lib/') and n.endswith('.so')}=={'arm64-v8a'},'ABI')
        need(any(n.startswith('assets/') and n.endswith(('project.binary','.pck','project.godot')) for n in names),'payload')
        need(not any(n.lower().endswith(('.jks','.keystore','.p12','export_credentials.cfg','.env')) for n in names),'private files')
    t=sp.check_output(['/usr/bin/java','-jar',arg[0],'verify','--verbose','--print-certs',str(p)],text=True,env={'PATH':'/usr/bin:/bin','LANG':'C'})
    for v in ('v2','v3'):need(re.search('Verified using '+v+' scheme .*: true',t),v)
    cert=re.findall(r'(?m)^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})',t)
    need(len(cert)==1,'signer');print('ZIP ABI v2 v3 OK, cert SHA256:',cert[0])
else:raise SystemExit('inspect | log | apk')
