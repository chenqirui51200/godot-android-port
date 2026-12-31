import os, json, subprocess as sp, sys, tempfile, secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as t
from runtime import check,digest,write_json
from triage import verify_assets
from handoff import save
os.umask(0o077)
check(__debug__,'do not use -O')
if len(sys.argv)<3:raise SystemExit('W --test | W KEYSTORE ALIAS [approved-policy.json]')
w=Path(sys.argv[1]).resolve();u=w/'unsigned.apk';apk=w/'candidate.apk'
check(not u.is_symlink() and not (w/'build-state.json').is_symlink(),'linked input')
if not w.is_dir():raise SystemExit('missing work directory')
try:
    with t.locked(w), tempfile.TemporaryDirectory(dir=w,prefix='.checking-') as private:
        r=json.loads((w/'build-state.json').read_text())
        check(r['phase']=='unsigned' and digest(u)==r['sha256'] and r['runtime']==t.REV,'stale unsigned input')
        check(not apk.exists() and not apk.is_symlink(),'candidate exists')
        check(r.get('skill')=='0.9.6' and r.get('passed')==['import','start','export'],'incomplete build')
        check(r.get('assertions')==('markers_observed' if r.get('expected') else 'untested'),'assertions incomplete')
        check(not any((w/n).exists() or (w/n).is_symlink() for n in ('verification.json','verification.pending')), 'already verified or interrupted')
        for name in ('inputs.json','WORKLOG.md','HANDOFF.md'):
            check(not (w/name).is_symlink(),'linked evidence file')
        check(digest(w/'inputs.json')==r['input_manifest'],'input manifest changed')
        for stage in r['passed']:
            for suffix in ('.log','.stderr.log'):
                n=stage+suffix
                check(not (w/n).is_symlink() and digest(w/n)==r['logs'][n],'log changed: '+n)
        check(r.get('exit_codes')=={k:0 for k in r['passed']},'incomplete phase exits')
        check(r.get('assets_checked')==len(r['assets']),'incomplete asset count')
        check(not r.get('missing') and set(r['expected'])<=set((w/'start.log').read_text(errors='replace').splitlines()),'incomplete assertion log')
        originals=json.loads((w/'inputs.json').read_text())
        check(all(originals.get(k)==v for k,v in r['assets'].items()),'incomplete raw source manifest')
        for name in r['passed']:
            for kind,suffix in [('stdout','.log'),('stderr','.stderr.log')]:
                sp.run([sys.executable,'-IB',t.HERE/'qa.py',kind,w/(name+suffix)],check=True,timeout=60)
        verify_assets(u,r['assets'])
        t.doctor();test=sys.argv[2:]==['--test']
        policy=None
        final=apk
        apk=Path(private)/'checking.apk'
        if not test:
            check(len(sys.argv) in (4,5),'W --test | W KEYSTORE ALIAS [approved-policy.json]')
            if len(sys.argv)==5:
                policy=json.loads(Path(sys.argv[4]).read_text())
                check(set(policy)=={'package','signer_sha256','permissions','min_sdk','target_sdk','orientation'},'invalid policy fields')
                check(policy['package']==r['package'] and isinstance(policy['permissions'],list) and all(type(x)==str for x in policy['permissions']),'check expected package/permissions')
                check(type(policy['signer_sha256'])==str and t.re.fullmatch('[A-Fa-f0-9]{64}',policy['signer_sha256']),'malformed signer')
                check(type(policy['min_sdk']) is int and type(policy['target_sdk']) is int and (type(policy['orientation']) is int or policy['orientation'] is None),'invalid SDK or orientation type')
        with tempfile.TemporaryDirectory() as d:
            h=Path(d);e=t.env(h)
            if test:
                k=h/'trial2.jks';a='trial2';e['PORT_STORE']=e['PORT_KEY']=secrets.token_hex(24)
                sp.run([t.JAVA/'bin/keytool','-genkeypair','-keystore',k,'-alias',a,'-keyalg','RSA','-keysize','2048','-validity','60','-dname','CN=Local Trial','-storepass:env','PORT_STORE','-keypass:env','PORT_KEY'],env=e,check=True,timeout=90)
            else:
                k=Path(sys.argv[2]).resolve(strict=True);a=sys.argv[3]
                check(not k.is_relative_to(w),'keep key outside work')
                for n in ('PORT_STORE','PORT_KEY'):e[n]=os.environ[n]
            sp.run(t.SIGN+['sign','--ks',k,'--ks-key-alias',a,'--ks-pass','env:PORT_STORE','--key-pass','env:PORT_KEY','--v2-signing-enabled','true','--v3-signing-enabled','true','--v4-signing-enabled','false','--out',apk,u],env=e,check=True,timeout=180)
        verify_assets(apk,r['assets'])
        cert=sp.check_output([sys.executable,'-I',t.HERE/'qa.py','apk',apk,t.JAR],text=True,timeout=180).strip()
        print(cert)
        if policy is not None:check(policy['signer_sha256'].lower()==cert.split()[-1].lower(),'unexpected signer')
        from pathlib import Path
        import struct, sys, zipfile

        with zipfile.ZipFile(apk) as z:
            manifest=z.read('AndroidManifest.xml')
        U16=lambda at: struct.unpack_from('<H',manifest,at)[0]
        U32=lambda at: struct.unpack_from('<I',manifest,at)[0]
        assert U16(0)==3
        pool=[]; elements=[]; stack=[]

        def var8(i):
            n=manifest[i]; i+=1
            if n&128: n=((n&127)<<8)|manifest[i]; i+=1
            return n,i

        def var16(i):
            n=U16(i); i+=2
            if n&32768: n=((n&32767)<<16)|U16(i); i+=2
            return n,i

        def text(i):
            return pool[i] if i<len(pool) else None

        pos=U16(2)
        while pos<len(manifest):
            kind,header,size=struct.unpack_from('<HHI',manifest,pos)
            assert size>=header and size>0
            if kind==1:
                count=U32(pos+8); utf8=U32(pos+16)&256; start=pos+U32(pos+20)
                for idx in range(count):
                    i=start+U32(pos+header+4*idx)
                    if utf8:
                        _,i=var8(i); n,i=var8(i); pool.append(manifest[i:i+n].decode('utf8'))
                    else:
                        n,i=var16(i); pool.append(manifest[i:i+2*n].decode('utf-16-le'))
            if kind==0x102:
                e=pos+16; name=text(U32(e+4)); off,asz,n=struct.unpack_from('<HHH',manifest,e+8); attrs={}
                for j in range(n):
                    p=e+off+j*asz; k=text(U32(p+4)); raw=text(U32(p+8)); typ=manifest[p+15]; val=U32(p+16)
                    attrs[k]=text(val) if typ==3 else bool(val) if typ==18 else val if typ in (16,17) else raw
                elements.append((name,attrs,tuple(stack),len(elements)))
                stack.append((name,len(elements)-1))
            elif kind==0x103:
                assert stack and stack[-1][0]==text(U32(pos+20))
                stack.pop()
            pos+=size
        assert not stack
        m=next(a for tag,a,_,_ in elements if tag=='manifest'); s=next(a for tag,a,_,_ in elements if tag=='uses-sdk'); app=next(a for tag,a,_,_ in elements if tag=='application')
        activities={a['name']:a for t,a,_,_ in elements if t=='activity'}
        launchers=[]
        for kind,a,_,idx in elements:
            if kind not in ('activity','activity-alias') or not a.get('exported'): continue
            for t,_,parents,filter_idx in elements:
                if t!='intent-filter' or not parents or parents[-1][1]!=idx: continue
                details={(k,b.get('name')) for k,b,anc,_ in elements if anc and anc[-1][1]==filter_idx}
                if {('action','android.intent.action.MAIN'),('category','android.intent.category.LAUNCHER')}<=details:
                    launchers.append((a['name'],activities[a.get('targetActivity',a['name'])]))
        perms=[a.get('name') for t,a,_,_ in elements if t in ('uses-permission','uses-permission-sdk-23','uses-permission-sdk-m')]
        print('Manifest:',m,'SDK:',s,sep='\n'); print('Launcher and target:',launchers,'Permissions:',perms,sep='\n'); print('Native libs extracted:',app.get('extractNativeLibs','platform default'), 'debuggable:',app.get('debuggable',False))

        with zipfile.ZipFile(apk) as z:
            if app.get('extractNativeLibs') is False:
                with open(apk,'rb') as disk:
                    for i in z.infolist():
                        if not(i.filename.startswith('lib/') and i.filename.endswith('.so')): continue
                        disk.seek(i.header_offset+26); a,b=struct.unpack('<HH',disk.read(4)); offset=i.header_offset+30+a+b
                        assert i.compress_type==0 and offset%4096==0, f'{i.filename}: incompatible with extractNativeLibs=false'

        check(m.get('package')==r['package'] and int(r['code'])==m.get('versionCode') and r['version']==m.get('versionName'),'identity')
        check(launchers and not app.get('debuggable',False) and s.get('minSdkVersion') and s.get('targetSdkVersion'),'launcher/sdk/debug')
        if policy is not None:
            check(sorted(perms)==sorted(policy['permissions']),'unexpected permissions')
            check((s['minSdkVersion'],s['targetSdkVersion'])==(policy['min_sdk'],policy['target_sdk']),'unexpected SDK')
            check(all(a.get('screenOrientation')==policy['orientation'] for _,a in launchers),'unexpected orientation')
        report=dict(test_key=test,assets=r['assets'],assertions=r['assertions'],gameplay='untested',policy_review='matched_declared_fields' if policy is not None else 'required',sha256=digest(apk),signature=cert,manifest=m,sdk=s,launchers=launchers,permissions=perms,device='untested')
        check(digest(u)==r['sha256'],'unsigned input changed during verification')
        check(not final.exists() and not final.is_symlink(),'candidate exists')
        apk.rename(final)
        try:
            save(w,r,report)
            write_json(w/'verification.json',report)
        except BaseException:
            final.rename(apk)
            raise
        print('verified',report['sha256'])
except (OSError,ValueError,KeyError,sp.SubprocessError) as exc:
    raise SystemExit('finish stopped: '+str(exc))
