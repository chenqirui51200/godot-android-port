import argparse,shutil,json,subprocess as sp,sys,os,re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as t
from input_audit import summarize
from runtime import check

def qa(mode,p):sp.run([sys.executable,'-I',str(t.HERE/'qa.py'),mode,str(p)],check=True)
def snapshot(src):
    return {str(f.relative_to(src)):t.digest(f) for f in sorted(src.rglob('*')) if f.is_file() and not {'.git','.godot'}.intersection(f.relative_to(src).parts)}

def build(source,out,app,code,version):
    s=Path(source).resolve(strict=True);w=Path(out).resolve()
    check(not w.exists() and not w.is_relative_to(s),'new external work directory required')
    check(re.fullmatch('[a-z][a-z0-9_]*(?:[.][a-z][a-z0-9_]*)+',app) and 0<int(code)<=2100000000 and code==str(int(code)) and re.fullmatch('[0-9A-Za-z.+_-]+',version),'package/version')
    qa('inspect',s)
    check(not (s/'export_presets.cfg').exists(),'existing presets: manual route')
    before=snapshot(s)
    check(not any(re.search(r'(?i)(?:[.](?:pem|key|pfx|apk|aab|zip)|[.]env.*|credentials.*|secrets.*)$',x) for x in before),'review private files')
    t.doctor();w.mkdir(parents=True);p=w/'project';h=w/'home';p.mkdir()
    report=dict(package=app,code=code,version=version,device='untested',runtime=t.REV,input=summarize(s),touch_mapping_verified=False,passed=[])
    def state(n):
        report['phase']=n;t.write_json(w/'build-state.json',report)
    state('stage');t.write_json(w/'inputs.json',before)
    for f in before:
        dst=p/f;dst.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(s/f,dst)
    check(before==snapshot(p),'stage mismatch');t.configure(h)
    (p/'export_presets.cfg').write_text(f'''[preset.0]
name="Android"
platform="Android"
runnable=true
export_filter="all_resources"
advanced_options=false
include_filter=""
exclude_filter=""
export_path=""
script_export_mode=2
[preset.0.options]
custom_template/release={json.dumps(str(t.TEMPLATE))}
gradle_build/use_gradle_build=false
architectures/arm64-v8a=true
architectures/armeabi-v7a=false
architectures/x86=false
architectures/x86_64=false
package/unique_name="{app}"
package/signed=false
version/code={code}
version/name="{version}"
''')
    apk=w/'unsigned.apk'
    for name,args in [('import',['--editor','--import']),('start',['--quit-after','90']),('export',['--export-release','Android',str(apk)])]:
        state(name);log=w/(name+'.log')
        err=w/(name+'.stderr.log')
        print(f'[{name}] {log} | {err}',flush=True)
        with log.open('xb') as f, err.open('xb') as e:
            result=sp.run(t.godot(p,*args),cwd=p,env=dict(t.env(h),LD_DEBUG='libs'),stdout=f,stderr=e,timeout=420)
        report.setdefault('exit_codes',{})[name]=result.returncode
        state(name)
        qa('stderr',err);qa('stdout',log);result.check_returncode()
        report['passed'].append(name)
    check(snapshot(s)==before,'source changed');report['sha256']=t.digest(apk);state('unsigned');print(apk)

os.umask(0o077)
cmd,*a=sys.argv[1:]
if cmd=='setup' and a in ([],['--offline']):print(t.setup(a==['--offline']))
elif cmd=='doctor':print(t.doctor())
elif cmd=='build' and len(a)==5:build(*a)
else:raise SystemExit('setup [--offline] | doctor | build SRC NEW_DIR ID CODE VERSION')
