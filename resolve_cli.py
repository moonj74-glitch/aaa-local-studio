"""Local, bounded Resolve handoff. No launch, project mutation or rendering."""
import sys, os, time, hashlib, json, subprocess as sp, tempfile, re, stat, importlib.util
from pathlib import Path
import psutil
BASE=Path('C:/Users/jason/Creative Tools/AAA Local Studio 02')
APP=Path('C:/Program Files/Blackmagic Design/DaVinci Resolve')
API=Path('C:/ProgramData/Blackmagic Design/DaVinci Resolve/Support/Developer/Scripting/Modules/DaVinciResolveScript.py')
FIX=Path('C:/Users/jason/Documents/Codex/AAA PC Studio Bridge - TEST 01/jobs/test-28d31826df164bf084ee24b946a9a532')
RESULTS=BASE/'Phone/Results'
FF=Path('C:/Users/jason/scoop/apps/ffmpeg-shared/current/bin/ffprobe.exe').resolve()  # "current" links to the installed version
def safe(p):
 if not p.is_absolute() or '..' in p.parts or 'onedrive' in str(p).lower() or p.drive!='C:' or p.resolve(strict=True)!=p: raise ValueError('Unsafe path')
 for d in [*p.parents,p]:
  if d.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT: raise ValueError('Redirected path')
 if p.is_file() and p.stat().st_nlink!=1:raise ValueError('Hard link')
 return p
def digest(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  while b:=f.read(1<<20):h.update(b)
 return h.hexdigest()
def host():
 return dict(installed=(APP/'Resolve.exe').is_file(),running=any((p.info.get('name') or '').casefold()=='resolve.exe' for p in psutil.process_iter(['name'])),sdk=API.is_file() and (APP/'fusionscript.dll').is_file())
def probe():
 d=host()
 d.update(connected=False,project_changed=False)
 if not all(d[k] for k in ('installed','running','sdk')):
  return dict(d,reason='Resolve closed' if not d['running'] else 'Missing program or SDK')
 try:
  proc=sp.run([sys.executable,'-I','-B',str(safe(Path(__file__))),'sdk-read'],timeout=9,cwd=BASE,stdin=sp.DEVNULL,capture_output=True,creationflags=sp.CREATE_NO_WINDOW)
  d.update(json.loads(proc.stdout.decode().strip().splitlines()[-1]))
  if d.get('reason')=='Resolve closed':d['running']=False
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
def aside(left):
 """An earlier handoff stopped half way. Keep what it left, under a name no job uses."""
 n=1
 while (kept:=left.with_name(left.name+'-incomplete-'+str(n))).exists():n+=1
 left.rename(kept)
def existing(folder,index,job,source_hash,asset_id,ranges,edl):
 """The finished handoff if there is one, None if it has still to be made."""
 if index.exists():
  try:
   try:left=json.loads(safe(index).read_bytes())
   except (json.JSONDecodeError,UnicodeDecodeError):left=None
   whole=isinstance(left,dict)
   mine=whole and [left.get(k) for k in ('job','source_sha256','ranges','source_id')]==[job,source_hash,ranges,asset_id]
   if not whole or mine and not os.path.lexists(folder):aside(index)  # half written, or its folder was tidied away: make it again
  except (OSError,ValueError):raise ValueError('Incomplete or conflicting handoff '+job) from None
 if index.exists():
  try:
   data=json.loads(safe(index).read_text('utf8'))
   if data['job']!=job or data['source_sha256']!=source_hash or data['ranges']!=ranges or data['source_id']!=asset_id or safe(folder/'timeline.edl').read_bytes()!=edl.encode() or safe(folder/'receipt.json').read_bytes()!=index.read_bytes():raise ValueError
  except (OSError,ValueError,KeyError,TypeError):raise ValueError('Incomplete or conflicting handoff '+job) from None
  return data
 if folder.exists():
  try:
   raw=safe(folder/'receipt.json').read_bytes()
   data=json.loads(raw)
   whole=data['job']==job and data['source_sha256']==source_hash and data['ranges']==ranges and data['source_id']==asset_id and safe(folder/'timeline.edl').read_bytes()==edl.encode()
  except (OSError,ValueError,KeyError,TypeError):whole=False
  if whole:
   with index.open('xb') as f:f.write(raw)
   return data
  aside(folder)
def prepare(asset_id,ranges):
 safe(BASE);safe(RESULTS)
 mark=None
 if asset_id=='synthetic':
  p=safe(FIX/'review.mp4')
  mark='da634e1782253205eea22c5bd4f6d0f2848341fb17b4e3612ebbee7e652f1e82'
  if digest(p)!=mark:raise ValueError('Changed fixture')
 else:
  if not re.fullmatch(r'job-[a-z0-9_-]{8}:[a-z0-9_-]{1,32}',asset_id):raise ValueError('Use registered silent result ID')
  jid,key=asset_id.split(':')
  try:
   rec=json.loads(safe(RESULTS/(jid+'.json')).read_text('utf8'))
   if rec['job']!=jid or not rec['ok']:raise ValueError
   name=rec['assets'][key]
   mark=(rec.get('sha256') or {}).get(key)
  except (OSError,ValueError,KeyError,TypeError,AttributeError):raise ValueError('Unknown result') from None
  if not re.fullmatch(r'[A-Za-z0-9_-]{1,80}\.mp4',name,re.I):raise ValueError('Use registered MP4')
  p=safe(BASE/jid/name)
  try:
   made=json.loads(safe(BASE/jid/'receipt.json').read_text('utf8'))
   size=made['files'][name]
   if made.get('sha256'):  # the record and the job's own receipt must agree; only older jobs have no fingerprint at all
    own=made['sha256'].get(name)
    if not own or mark not in (None,own):size=-1
    mark=own
  except (OSError,ValueError,KeyError,TypeError,AttributeError):size=None
  if (not mark and not size) or size not in (None,p.stat().st_size):raise ValueError('That result no longer matches the record of its job, so it is not used. Make it again')
 if p.stat().st_size>512*1024**2:raise ValueError('Proxy too large')
 source_hash=digest(p)
 if mark and source_hash!=mark:raise ValueError('That result no longer matches the record of its job, so it is not used. Make it again')
 probe=json.loads(sp.check_output([str(safe(FF)),'-v','error','-protocol_whitelist','file','-show_streams','-show_frames',
  '-show_entries','frame=best_effort_timestamp_time','-of','json',str(p)],stdin=sp.DEVNULL,timeout=120,creationflags=sp.CREATE_NO_WINDOW))
 v=probe['streams']
 if len(v)!=1 or v[0]['codec_type']!='video' or v[0]['avg_frame_rate']!=v[0]['r_frame_rate'] or not v[0]['avg_frame_rate'].endswith('/1') or not str(v[0].get('nb_frames','')).isdigit():raise ValueError('Only silent constant whole-rate picture')
 fps=int(v[0]['avg_frame_rate'].split('/')[0])
 if 'time_base' in v[0] or 'frames' in probe:
  times=[float(f['best_effort_timestamp_time']) for f in probe.get('frames',[])]
  if len(times)!=int(v[0]['nb_frames']) or any(abs((t-times[0])*fps-i)>.01 for i,t in enumerate(times)):
   raise ValueError('Proxy frame count or timing does not match the edit grid')
 edl,n=timeline(ranges,fps,int(v[0]['nb_frames']),p.name)
 if digest(p)!=source_hash:raise ValueError('The clip changed while it was being read')
 job='job-'+hashlib.sha256(json.dumps(['EDL1',source_hash,asset_id,ranges]).encode()).hexdigest()[:8]
 folder=BASE/job
 index=RESULTS/(job+'.json')
 done=existing(folder,index,job,source_hash,asset_id,ranges,edl)
 if done:return done
 rec=dict(job=job,ok=True,mode='resolve_edl',source_id=asset_id,source_sha256=source_hash,folder=str(folder),files=['timeline.edl'],assets={},asset_ids=[],fps=fps,frames=n,seconds=n/fps,ranges=ranges,edl_sha256=hashlib.sha256(edl.encode()).hexdigest(),note='Picture-only EDL. Relink original proxy. No native import or render.',resolve_at_export=host())
 data=json.dumps(rec,indent=2).encode()
 # Everything is written beside its final place and moved there in one step, so a stop half way leaves no half job.
 part=Path(tempfile.mkdtemp(prefix=job+'-part-',dir=BASE))
 for name,raw in (('timeline.edl',edl.encode()),('receipt.json',data)):
  with (part/name).open('xb') as f:f.write(raw)
  if safe(part/name).read_bytes()!=raw:raise IOError('EDL verification failed')
 part.rename(folder)
 with index.open('xb') as f:f.write(data)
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
