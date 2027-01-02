"""AAA Local Studio • private stdio tools. No network listener, queue, polling, uploads or shell interface."""
from pathlib import Path
import sys,os,ntpath,json,time,re,hashlib,subprocess as sp,msvcrt,shutil,stat,datetime
from typing import Literal
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
import psutil
ROOT=Path('C:/Users/jason')
STUDIO=ROOT/'Creative Tools/AAA Local Studio 02'
ROOT2=STUDIO/'Phone'
SEED=STUDIO.parent/'AAA Studio Test 01'
PY=ROOT/'WanGP/environments/1e98bb6cb4e24b9f94e9c658cb6a7208/Scripts/python.exe'
INPUT=ROOT2/'Inputs'
RESULTS=ROOT2/'Results'
CHECK=ROOT2/'Checks'
SAMPLES={'moon.png':STUDIO/'moon.png','drum.png':SEED/'drum.png','garden.png':SEED/'garden.png','walk.mp4':SEED/'walk.mp4','duet.mp4':SEED/'duet2.mp4','island.mp4':SEED/'props.mp4'}
def guard(p,regular=False):
 if not p.is_relative_to(ROOT) or '..' in p.parts or 'onedrive' in str(p).lower() or ':' in str(p)[2:]:
  raise ValueError('Only studio media is accepted')
 for part in [*reversed(p.parents),p]:
  if part.is_relative_to(ROOT) and part.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
   raise ValueError('Redirected paths are disabled')
 if p.resolve(strict=True)!=p or (regular and (not p.is_file() or p.stat().st_nlink!=1)):
  raise ValueError('Use a regular studio file')
 return p
for d in (PY,STUDIO/'studio.py',ROOT2/'bridge.py',INPUT,RESULTS,CHECK):guard(d)
if Path(sys.executable)!=PY or Path(__file__)!=ROOT2/'bridge.py':raise SystemExit('Use the registered studio installation')
os.chdir(ROOT2)
mcp=FastMCP('AAA Local Studio',instructions='On-demand private local video tests only. Call studio_status first. Use approved assets from studio_assets. No screen, file upload, posting, email, song changes, payment or recurring work. Report failure if a tool stops. Never retry a thermal stop.')
R=ToolAnnotations(readOnlyHint=True,destructiveHint=False,openWorldHint=False)
W=ToolAnnotations(readOnlyHint=False,destructiveHint=False,idempotentHint=False,openWorldHint=False)
def reserved(name):
 """Does Windows keep this name for a device (CON.mp4, com1.png)? Path.is_reserved is gone in Python 3.15 and ntpath.isreserved came in 3.13, so older versions use the list."""
 if hasattr(ntpath,'isreserved'):return ntpath.isreserved(name)
 return bool(re.fullmatch('(CON|PRN|AUX|NUL|CONIN\\$|CONOUT\\$|(COM|LPT)[1-9\u00b9\u00b2\u00b3])',name.partition('.')[0].rstrip(' '),re.I)) or name.endswith(('.',' '))
def safe_name(name):
 return bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,72}\.(png|jpg|jpeg|mp4)',name,re.I)) and not reserved(name)
def digest(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  while b:=f.read(1<<20):h.update(b)
 return h.hexdigest()
def usable(x):
 try:return safe_name(x.name) and guard(x,True).stat().st_size<=512*1024**2
 except (ValueError,OSError):return False
def submitted():
 return [x.name for x in INPUT.iterdir() if usable(x)]
def receipt(job):
 if not re.fullmatch('job-[a-z0-9_-]{8}',job):raise ValueError('Use a job ID from this connector')
 try:info=json.loads(guard(RESULTS/(job+'.json'),True).read_text('utf8'))
 except FileNotFoundError:raise ValueError('No completed job has that ID') from None
 except json.JSONDecodeError:raise ValueError('The record of that job is damaged') from None
 if type(info)!=dict or not {'job','ok'}<=set(info) or type(info.get('assets',{}))!=dict or type(info.get('files',[]))!=list:raise ValueError('The record of that job is damaged')
 if info['job']!=job or not info['ok']:raise ValueError('Use a completed studio job')
 return info
def altered(info):
 """Names of the job's results that are missing or no longer what the job made. The fingerprint is in the record and in the job's own receipt, and
 both must agree with the file. Older jobs hold no fingerprints at all: those are checked by size.
 Project files are there to be edited, so for those only being there counts."""
 folder=STUDIO/info['job'];sizes={};made=info.get('assets',{});proof={}
 try:
  proof=json.loads(guard(folder/'receipt.json',True).read_text('utf8'))
  sizes=proof.get('files')
 except (OSError,ValueError,AttributeError):proof={}
 own=proof.get('sha256') if isinstance(proof,dict) else None
 own=own if isinstance(own,dict) else {}
 marks={made[k]:v for k,v in (info.get('sha256') or {}).items() if k in made}
 bad=[name for name in made.values() if own and (not own.get(name) or marks.setdefault(name,own[name])!=own[name])]
 if 'board.pdf' in info.get('files',[]):
  marks['board.pdf']=info.get('pdf_sha256') or own.get('board.pdf')
 if info.get('mode')=='resolve_edl':
  marks['timeline.edl']=info.get('edl_sha256')
  source=info.get('source_id','')
  if source!='synthetic':
   try:
    job,key=source.split(':')
    proxy=guard(STUDIO/job/receipt(job)['assets'][key],True)
    if proxy.parent!=STUDIO/job or digest(proxy)!=info['source_sha256']:bad.append(source)
   except (ValueError,OSError,KeyError,TypeError):bad.append(source)
 for name in dict.fromkeys([*info.get('files',[]),*made.values()]):
  try:
   f=guard(folder/name,True)
   if f.parent!=folder:bad.append(name)
   elif marks.get(name):
    if digest(f)!=marks[name]:bad.append(name)
   elif name in made.values() or name=='board.pdf':
    if not isinstance(sizes,dict) or not sizes.get(name) or f.stat().st_size!=sizes[name]:bad.append(name)
  except (OSError,ValueError):bad.append(name)
 return list(dict.fromkeys(bad))
def asset(name,ext,expected=None):
 mark=None
 if name in SAMPLES:p=SAMPLES[name]
 elif name.startswith('input:') and name[6:] in submitted():p=INPUT/name[6:]
 elif name.count(':')==1:
  ident,label=name.split(':')
  record=receipt(ident)
  if label not in record.get('assets',{}):raise ValueError('Unknown result label')
  if record['assets'][label] in altered(record):raise ValueError('That result file was changed or removed after the job finished. Make it again')
  mark=(record.get('sha256') or {}).get(label)
  p=STUDIO/ident/record['assets'][label]
 else:raise ValueError('Choose an ID from studio_assets. Paths are refused.')
 if p.suffix.lower() not in ext:raise ValueError('Wrong media type')
 p=guard(p,True)
 if expected is not None:expected.append(mark or digest(p))
 return str(p)
def media(mode,names,ext):
 expected=[]
 paths=[asset(name,ext,expected) for name in names]
 return invoke(mode,*paths,expected=expected)
def invoke(mode,*args,expected=None):
 with open(ROOT2/'session.lock','a+b') as lock:
  try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:return {'ok':False,'message':'A studio command is already running. No job queued.'}
  if shutil.disk_usage(STUDIO).free<8*1024**3:return {'ok':False,'message':'Insufficient free space.'}
  env={k:v for k,v in os.environ.items() if k.upper() in {'SYSTEMROOT','WINDIR','COMSPEC','TEMP','TMP','LOCALAPPDATA','APPDATA','USERPROFILE','PROGRAMDATA','PROGRAMFILES','PROGRAMFILES(X86)','NUMBER_OF_PROCESSORS','PROCESSOR_ARCHITECTURE','HOMEDRIVE','HOMEPATH','USERNAME','PATHEXT','COMMONPROGRAMFILES','SYSTEMDRIVE'}}
  # MCP clients can pass a minimal environment. NVML on this PC requires ProgramFiles.
  env.update(PROGRAMFILES=r'C:\Program Files',PROGRAMDATA=r'C:\ProgramData',WINDIR=r'C:\Windows',SYSTEMROOT=r'C:\Windows',SYSTEMDRIVE='C:',COMSPEC=r'C:\Windows\System32\cmd.exe',USERPROFILE=str(ROOT),LOCALAPPDATA=str(ROOT/'AppData/Local'),APPDATA=str(ROOT/'AppData/Roaming'),TEMP=str(ROOT/'AppData/Local/Temp'),TMP=str(ROOT/'AppData/Local/Temp'),NUMBER_OF_PROCESSORS=str(os.cpu_count() or 1))
  env.update(PATH=str(PY.parent)+';'+str((ROOT/'scoop/apps/ffmpeg-shared/current/bin').resolve())+r';C:\Windows\System32;C:\Windows',PYTHONUTF8='1',HF_HUB_OFFLINE='1',GRADIO_ANALYTICS_ENABLED='False',HF_HUB_DISABLE_TELEMETRY='1')
  p=sp.run([str(PY),'-I','-B','-X','utf8',str(guard(STUDIO/'studio.py',True)),mode,*args],cwd=STUDIO,env=env,stdin=sp.DEVNULL,capture_output=True,creationflags=sp.CREATE_NO_WINDOW)
  try:data=json.loads(p.stdout.decode('utf8').strip().splitlines()[-1])
  except Exception:return {'ok':False,'message':'Launcher failed. Check local studio.'}
  folder=guard(Path(data['folder']))
  if folder.parent!=STUDIO or not re.fullmatch('job-[a-z0-9_-]{8}',folder.name):raise RuntimeError('Unexpected job folder')
  if json.loads(guard(folder/'receipt.json',True).read_text('utf8'))!=data:raise RuntimeError('Receipt validation failed')
  if p.returncode or not data['ok']:
   text=re.sub(re.escape(str(ROOT)).replace(re.escape(os.sep),r'[\\/]+'),'~',str(data.get('stop') or data.get('error') or 'Job failed'),flags=re.I)
   fail={'ok':False,'job':folder.name,'message':text[:150],'retry':False}
   if data.get('missing'):fail['missing']=data['missing']
   return fail
  if mode=='doctor':
   return dict(ok=True,version='repair-1',unavailable=data.get('unavailable'),resolve=data.get('resolve'),missing=data.get('missing'),free_GiB=data.get('free_GiB'),executables=len(data['paths']),desktop_control=False,queue=False,job=folder.name)
  if expected is not None and expected!=[s['sha256'] for s in data.get('sources',[])]:
   return dict(ok=False,message='Selected media changed before launch. Nothing registered.',retry=False)
  files=[];assets={}
  for n,size in data['files'].items():
   f=guard(folder/n,True)
   if f.parent!=folder or f.stat().st_size!=size or data['sha256'][n]!=digest(f):raise RuntimeError('File verification failed')
   if f.suffix.lower() in ('.mp4','.glb','.tcraft','.png','.fcproj','.ecproj','.pdf','.deckcraft'):files.append(f.name)
   if f.suffix.lower() in ('.mp4','.png'):
    key=f.stem if f.stem in ('review','title','aligned','preview','page') else ('video' if f.suffix.lower()=='.mp4' else 'image')
    if key in assets:key=re.sub('[^a-z0-9_-]','_',f.name.lower())[:32]
    if key in assets:raise RuntimeError('Two results share one label')
    assets[key]=f.name
  result=dict(ok=True,job=folder.name,mode=mode,seconds=data['seconds'],folder=str(folder),files=files,assets=assets,asset_ids=[folder.name+':'+key for key in assets],sha256={k:data['sha256'][n] for k,n in assets.items()})
  if 'board.pdf' in files:result['pdf_sha256']=data['sha256']['board.pdf']
  for k in ['sources','picture','page','temperature_C','note','title_bounds']:
   if k in data:result[k]=data[k]
  with (RESULTS/(folder.name+'.json')).open('x',encoding='utf8') as fp:json.dump(result,fp,indent=2)
  return result
@mcp.tool(annotations=R)
def studio_status()->dict:
 """Check this PC's studio dependencies and disk availability. Creates a local diagnostic receipt only. No render."""
 return invoke('doctor')
@mcp.tool(annotations=R)
def studio_assets()->dict:
 """List sample IDs, deliberately staged input names and up to 12 recent connector job IDs. No file contents."""
 good=submitted()
 found=dict(samples=[k for k,v in SAMPLES.items() if v.is_file()],inputs=['input:'+n for n in good][:60],jobs=[p.stem for p in sorted(RESULTS.glob('job-*.json'),key=lambda f:f.stat().st_mtime,reverse=True)[:12]])
 other=sum(1 for _ in INPUT.iterdir())-len(good)
 if other:found['inputs_not_usable']=other
 return found
@mcp.tool(annotations=R)
def studio_result(job_id:str)->dict:
 """Read a completed studio job receipt by its ID. Returns file names and measurements only. Says so if the files have changed since."""
 info=receipt(job_id)
 bad=altered(info)
 return dict(info,ok=False,changed_or_missing=bad,message='The job finished, but these files were changed or removed since: '+', '.join(bad)) if bad else info
@mcp.tool(annotations=W)
def studio_demo()->dict:
 """Unavailable until matching fixtures are recovered."""
 return dict(ok=False,message='Demo media unavailable. No render.')
@mcp.tool(annotations=W)
def studio_title(text:str)->dict:
 """Make one four-second silent editable title. Use 1 to 28 characters."""
 if not text.strip() or len(text)>28 or not text.isprintable():raise ValueError('Use a short title')
 return invoke('title',text)
@mcp.tool(annotations=W)
def studio_board(image_id:str)->dict:
 """Make a one-page storyboard PDF, proof and editable slide from an approved 16:9 image, e.g. moon.png."""
 return media('board',[image_id],{'.png','.jpg','.jpeg'})
@mcp.tool(annotations=W)
def studio_cut(clip_ids:list[str])->dict:
 """Join 1 to 12 different matching MP4 IDs in order into a silent FilmCraft test cut under two minutes. Use studio_assets IDs and studio_result asset_ids."""
 if not 1<=len(clip_ids)<=12 or len(set(clip_ids))!=len(clip_ids):raise ValueError('Use 1 to 12 distinct clip IDs')
 return media('cut',clip_ids,{'.mp4'})
@mcp.tool(annotations=W)
def studio_motion(operation:Literal['smooth','align','camera','prop'],asset_id:str,description:str='')->dict:
 """Only alignment of an approved prior RIFE result is available. GPU jobs on hold."""
 if operation!='align':return dict(ok=False,message='GPU disabled pending validated thermal guard.')
 if ':' not in asset_id or receipt(asset_id.split(':')[0]).get('mode')!='smooth':raise ValueError('Use a previous RIFE result')
 return media(operation,[asset_id],{'.mp4'})
@mcp.tool(annotations=R)
def studio_storyboard(shots:list[dict])->dict:
 """Director source assets are unavailable. No execution."""
 return dict(ok=False,message='Director and validated assets missing. No render or plan created.')
@mcp.tool(annotations=R)
def studio_perform(plan_id:str)->dict:
 """Performance is on hold. No execution."""
 return dict(ok=False,message='Director offline. No production or retry.')
def resolve_adapter():
 import importlib.util
 spec=importlib.util.spec_from_file_location('aaa_resolve',guard(STUDIO/'resolve_cli.py',True))
 module=importlib.util.module_from_spec(spec)
 spec.loader.exec_module(module)
 return module
@mcp.tool(annotations=R)
def studio_resolve_status()->dict:
 """Read native Resolve connection and edition if running. Never launches or changes projects."""
 return resolve_adapter().probe()
@mcp.tool(annotations=W)
def studio_resolve_edl(asset_id:str,ranges:list[list[int]])->dict:
 """Prepare picture EDL from an authorized registered silent MP4 job asset. Whole-frame [in,exclusive out] pairs. No live import or render."""
 return resolve_adapter().prepare(asset_id,ranges)
if __name__=='__main__':
 try:
  parents=[p.name().lower() for p in psutil.Process().parents()[:4]]
  tag='client' if 'claude.exe' in parents else 'test'
  marker=CHECK/(tag+'-'+str(os.getpid())+'-'+str(time.time_ns())+'.json')
  marker.write_text(json.dumps(dict(started=datetime.datetime.now().isoformat(),client=tag)),encoding='utf8')
 except (psutil.Error,OSError):pass
 mcp.run(transport='stdio')
