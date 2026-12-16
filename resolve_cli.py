"""Local, bounded Resolve handoff. No launch, project mutation or rendering."""
import sys, os, time, hashlib, json, subprocess as sp, tempfile, re, stat, importlib.util
from pathlib import Path
import psutil
BASE=Path('C:/Users/jason/Creative Tools/AAA Local Studio 02')
APP=Path('C:/Program Files/Blackmagic Design/DaVinci Resolve')
API=Path('C:/ProgramData/Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules/DaVinciResolveScript.py')
FIX=Path('C:/Users/jason/Documents/Codex/AAA PC Studio Bridge - TEST 01/jobs/test-28d31826df164bf084ee24b946a9a532')
RESULTS=BASE/'Phone/Results'
FF=Path('C:/Users/jason/scoop/apps/ffmpeg-shared/9.0.2/bin/ffprobe.exe')
def safe(p):
 if not p.is_absolute() or '..' in p.parts or 'onedrive' in str(p).lower() or p.drive!='C:' or p.resolve(strict=True)!=p: raise ValueError('Unsafe path')
 for d in [*p.parents,p]:
  if d.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT: raise ValueError('Redirected path')
 if p.is_file() and p.stat().st_nlink!=1:raise ValueError('Hard link')
 return p
def host():
 return dict(installed=(APP/'Resolve.exe').is_file(),running=any((p.info.get('name') or '').casefold()=='resolve.exe' for p in psutil.process_iter(['name'])),sdk=API.is_file() and (APP/'fusionscript.dll').is_file())
def probe():
 d=host()
 d.update(connected=False,project_changed=False)
 if not all(d[k] for k in ('installed','running','sdk')):
  return dict(d,reason='Resolve closed' if not d['running'] else 'Missing program or SDK')
 try:
  proc=sp.run([sys.executable,'-I','-B',str(safe(Path(__file__))),'sdk-read'],timeout=9,cwd=BASE,capture_output=True,creationflags=sp.CREATE_NO_WINDOW)
  d.update(json.loads(proc.stdout.decode().strip().splitlines()[-1]))
 except Exception as e:d['reason']='No SDK response: '+type(e).__name__
 return d
def sdk_read():
 if not host()['running']:return dict(connected=False,reason='Resolve closed')
 try:
  os.environ['RESOLVE_SCRIPT_LIB']=str(safe(APP/'fusionscript.dll'))
  with os.add_dll_directory(str(safe(APP))):
   spec=importlib.util.spec_from_file_location('DaVinciResolveScript',safe(API))
   api=importlib.util.module_from_spec(spec)
   spec.loader.exec_module(api)
   app=api.scriptapp('Resolve')
   if app:return dict(connected=True,product=app.GetProductName(),version=app.GetVersionString())
   return dict(connected=False,reason='Local scripting returned no handle. Check edition and local scripting availability.')
 except Exception as e:return dict(connected=False,reason=type(e).__name__+': '+str(e)[:160])
def tc(f,fps):
 if not 0<=f<24*3600*fps:raise ValueError('Timecode out of range')
 return '%02d:%02d:%02d:%02d'%(f//(3600*fps),f//(60*fps)%60,f//fps%60,f%fps)
def timeline(segments,fps,frames,name):
 if type(fps)!=int or fps not in (24,25,30,48,50,60) or type(segments)!=list or not 1<=len(segments)<=99:raise ValueError('Use 1-99 ranges at a supported whole frame rate')
 if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}\.mp4',name,re.I):raise ValueError('Unsafe clip name')
 pos=fps*3600
 lines=['TITLE: AAA RESOLVE HANDOFF','FCM: NON-DROP FRAME','']
 for i,pair in enumerate(segments,1):
  if type(pair)!=list or len(pair)!=2 or any(type(x)!=int for x in pair):raise ValueError('Integer [in,exclusive out] required')
  a,b=pair
  if not 0<=a<b<=frames:raise ValueError('Range outside source')
  lines+=['%03d  AX       V     C        %s %s %s %s'%(i,tc(a,fps),tc(b,fps),tc(pos,fps),tc(pos+b-a,fps)),'* FROM CLIP NAME: '+name,'']
  pos+=b-a
 if pos>fps*3600+fps*120:raise ValueError('Two-minute private proxy limit')
 return '\n'.join(lines)+'\n',pos-fps*3600
def prepare(asset_id,ranges):
 safe(BASE);safe(RESULTS)
 if asset_id=='synthetic':
  p=safe(FIX/'review.mp4')
  if hashlib.sha256(p.read_bytes()).hexdigest()!='da634e1782253205eea22c5bd4f6d0f2848341fb17b4e3612ebbee7e652f1e82':raise ValueError('Changed fixture')
 else:
  if not re.fullmatch(r'job-[a-z0-9_-]{8}:[a-z0-9_-]{1,32}',asset_id):raise ValueError('Use registered silent result ID')
  jid,key=asset_id.split(':')
  rec=json.loads(safe(RESULTS/(jid+'.json')).read_text('utf8'))
  if rec['job']!=jid or not rec['ok'] or key not in rec['assets']:raise ValueError('Unknown result')
  name=rec['assets'][key]
  if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}\.mp4',name,re.I):raise ValueError('Use registered MP4')
  p=safe(BASE/jid/name)
 if p.stat().st_size>512*1024**2:raise ValueError('Proxy too large')
 v=json.loads(sp.check_output([str(safe(FF)),'-v','error','-protocol_whitelist','file','-show_streams','-of','json',str(p)],timeout=12,creationflags=sp.CREATE_NO_WINDOW))['streams']
 if len(v)!=1 or v[0]['codec_type']!='video' or v[0]['avg_frame_rate']!=v[0]['r_frame_rate'] or not v[0]['avg_frame_rate'].endswith('/1'):raise ValueError('Only silent constant whole-rate picture')
 fps=int(v[0]['avg_frame_rate'].split('/')[0])
 edl,n=timeline(ranges,fps,int(v[0]['nb_frames']),p.name)
 source_hash=hashlib.sha256(p.read_bytes()).hexdigest()
 job='job-'+hashlib.sha256(json.dumps(['EDL1',source_hash,asset_id,ranges]).encode()).hexdigest()[:8]
 folder=BASE/job
 index=RESULTS/(job+'.json')
 if folder.exists() or index.exists():
  data=json.loads(safe(index).read_text('utf8'))
  if data['job']!=job or data['source_sha256']!=source_hash or data['ranges']!=ranges or data['source_id']!=asset_id or safe(folder/'timeline.edl').read_bytes()!=edl.encode() or safe(folder/'receipt.json').read_bytes()!=index.read_bytes():raise ValueError('Incomplete or conflicting handoff')
  return data
 folder.mkdir()
 with (folder/'timeline.edl').open('xb') as f:f.write(edl.encode())
 if safe(folder/'timeline.edl').read_bytes()!=edl.encode():raise IOError('EDL verification failed')
 rec=dict(job=job,ok=True,mode='resolve_edl',source_id=asset_id,source_sha256=source_hash,folder=str(folder),files=['timeline.edl'],assets={},asset_ids=[],fps=fps,frames=n,seconds=n/fps,ranges=ranges,edl_sha256=hashlib.sha256(edl.encode()).hexdigest(),note='Picture-only EDL. Relink original proxy. No native import or render.',resolve_at_export=host())
 data=json.dumps(rec,indent=2).encode()
 for dest in [folder/'receipt.json',index]:
  with dest.open('xb') as f:f.write(data)
 return rec
if __name__=='__main__':
 safe(BASE)
 args=sys.argv[1:]
 if args==['status']:result=probe()
 elif args==['sdk-read']:result=sdk_read()
 elif args==['check']:result=prepare('synthetic',[[0,48],[96,144]])
 elif len(args)==3 and args[0]=='edl':result=prepare(args[1],json.loads(args[2]))
 else:raise SystemExit('status | check | edl RESULT:ASSET [[in,out],...]')
 print(json.dumps(result))
