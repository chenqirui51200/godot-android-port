import os, json, subprocess as sp, sys, tempfile, secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as t
from runtime import check,digest,write_json
os.umask(0o077)
check(__debug__,'do not use -O')
w=Path(sys.argv[1]).resolve();u=w/'unsigned.apk';apk=w/'candidate.apk'
r=json.loads((w/'build-state.json').read_text())
check(r['phase']=='unsigned' and digest(u)==r['sha256'] and r['runtime']==t.REV,'stale unsigned input')
check(not apk.exists() and not apk.is_symlink(),'candidate exists')
t.doctor();test=sys.argv[2:]==['--test']
with tempfile.TemporaryDirectory() as d:
    h=Path(d);e=t.env(h)
    if test:
        k=h/'trial2.jks';a='trial2';e['PORT_STORE']=e['PORT_KEY']=secrets.token_hex(24)
        sp.run([t.JAVA/'bin/keytool','-genkeypair','-keystore',k,'-alias',a,'-keyalg','RSA','-keysize','2048','-validity','60','-dname','CN=Local Trial','-storepass:env','PORT_STORE','-keypass:env','PORT_KEY'],env=e,check=True,timeout=90)
    else:
        check(len(sys.argv)==4,'W --test | W KEYSTORE ALIAS');k=Path(sys.argv[2]).resolve(strict=True);a=sys.argv[3]
        check(not k.is_relative_to(w),'keep key outside work')
        for n in ('PORT_STORE','PORT_KEY'):e[n]=os.environ[n]
    sp.run(t.SIGN+['sign','--ks',k,'--ks-key-alias',a,'--ks-pass','env:PORT_STORE','--key-pass','env:PORT_KEY','--v2-signing-enabled','true','--v3-signing-enabled','true','--v4-signing-enabled','false','--out',apk,u],env=e,check=True,timeout=180)
cert=sp.check_output([sys.executable,'-I',t.HERE/'qa.py','apk',apk,t.JAR],text=True,timeout=180).strip()
print(cert)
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
perms=[a.get('name') for t,a,_,_ in elements if t=='uses-permission']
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
report=dict(test_key=test,sha256=digest(apk),signature=cert,manifest=m,sdk=s,launchers=launchers,permissions=perms,device='untested')
write_json(w/'verification.json',report)
print('verified',report['sha256'])
