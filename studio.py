"""Private on-demand picture jobs for the local Codex and Claude Code skills."""
import os,sys,json,subprocess as sp,time,tempfile,hashlib,shutil,msvcrt
from pathlib import Path
from fractions import Fraction
from contextlib import ExitStack
from PIL import Image,ImageChops,ImageStat
import numpy as np
import psutil
root=Path('C:/Users/jason')
home=root/'Creative Tools/AAA Local Studio 02'
seed=home.parent/'AAA Studio Test 01'
app=home.parent/'WanGP-21.21'
ff=(root/'scoop/apps/ffmpeg-shared/current/bin').resolve()  # "current" links to the installed version
base=Path('C:/Program Files')
tools={s.lower():base/'ArtCraft'/(s+'Craft')/(s.lower()+'craft-cli.exe') for s in 'Ani Deck Effect Fig Film Light Pdf Photo Sound Vector'.split()}
tools.update(texture=base/'TextureCraft/texturecraft-cli.exe',solid=base/'SolidCraft/solidcraft-cli.exe',catalog=base/'Craft Anything/craft-anything-cli.exe',probe=ff/'ffprobe.exe',decode=ff/'ffmpeg.exe')
def local(p):
 p=Path(p)
 if not p.is_relative_to(root) or '..' in p.parts or 'onedrive' in str(p).lower() or ':' in str(p)[2:]:raise ValueError('Use an approved absolute local path')
 for d in [root,*[x for x in reversed(p.parents) if x!=root and x.is_relative_to(root)],p]:
  if d.resolve(strict=True)!=d or d.lstat().st_file_attributes & 1024:raise ValueError('Redirected path refused')
 return p
def call(key,*args):
 start=time.monotonic()
 if not Path(tools[key]).is_file():raise RuntimeError('Missing program: '+key)
 p=sp.run([str(tools[key]),*map(str,args)],cwd=out,capture_output=True,timeout=240,creationflags=sp.CREATE_NO_WINDOW)
 rep['steps'].append([key,round(time.monotonic()-start,3),p.returncode])
 if p.returncode:raise RuntimeError(key+' '+(p.stderr or p.stdout).decode('utf8','replace')[-450:])
 return p.stdout
def digest(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  while b:=f.read(1<<20):h.update(b)
 return h.hexdigest()
def stamp(p):
 s=p.stat()
 if not s.st_size:raise ValueError(p.name+' is empty')
 return s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
def pin(p):
 """Keep writers and renames out while Windows programs read this file."""
 if os.name=='nt':
  import _winapi
  handle=_winapi.CreateFile(str(p),_winapi.GENERIC_READ,1,0,_winapi.OPEN_EXISTING,0,0)
  holds.callback(_winapi.CloseHandle,handle)
 return stamp(p)
def sources(paths):
 originals[:]=[(p,pin(p)) for p in paths]
 rep['sources']=[dict(name=p.name,sha256=digest(p)) for p in paths]
 return paths
def inspect(p,require_silent=False):
 if p.suffix.lower() not in ['.mp4','.mov','.mkv']:raise ValueError('Use MP4, MOV or MKV')
 data=json.loads(call('probe','-v','error','-protocol_whitelist','file','-read_intervals','%+#7201',
                      '-show_streams','-show_frames','-show_entries','frame=best_effort_timestamp','-of','json',p))
 s=data['streams']
 v=[x for x in s if x['codec_type']=='video']
 if len(v)!=1 or (require_silent and len(s)!=1):raise ValueError('Unexpected stream layout')
 v=v[0]
 if any(round(float(x.get('rotation') or 0))%180 for x in v.get('side_data_list',[])):raise ValueError(p.name+' is marked as turned on its side. Export it upright first')
 if v['r_frame_rate']!=v['avg_frame_rate']:raise ValueError('Use constant frame rate picture')
 if not str(v.get('nb_frames','')).isdigit() or not int(v['nb_frames']):raise ValueError(p.name+' does not state its frame count. Use an MP4 or MOV that does')
 try:fps=Fraction(v['avg_frame_rate'])
 except (ValueError,ZeroDivisionError):raise ValueError(p.name+' does not state a frame rate') from None
 if fps<=0:raise ValueError(p.name+' does not state a frame rate')
 n=int(v['nb_frames'])
 if 'time_base' in v or 'frames' in data:
  times=[int(x['best_effort_timestamp']) for x in data.get('frames',[])]
  if len(times)!=n:raise ValueError(p.name+' playable frame count differs from its header')
  step=1/(fps*Fraction(v['time_base']))
  if any(abs(t-times[0]-i*step)>step/100 for i,t in enumerate(times)):
   raise ValueError(p.name+' has uneven frame timing')
 return v['width'],v['height'],fps,n
def verify(p,w,h,fps,n):
 checked[p.name]=pin(p)
 actual=inspect(p,True)
 if actual!=(w,h,fps,n):raise ValueError('Unexpected video properties '+str(actual))
 call('decode','-nostdin','-v','error','-xerror','-i',p,'-f','null','-')
 rep['picture']=[w,h,str(fps),n]
def title(text):
 if not text.strip() or len(text)>28 or not text.isprintable():raise ValueError('Use a short title of 1 to 28 characters')
 size=min(52,530//len(text))
 job=[dict(command='comp.new',params=dict(name='Test',width=640,height=360,duration=4,frameRate=24,background='#16354b')),dict(command='layer.newText',params=dict(text=text,position=[320,180],size=size,fill='#fff0c6'))]
 with (out/'title.json').open('x') as f:json.dump(job,f)
 call('effect','--empty','run','--commands','title.json','--save-as','title.ecproj','--json')
 call('effect','--project','title.ecproj','render','--out','title.mp4','--format','h264','--audio','off')
 verify(out/'title.mp4',640,360,24,96)
 import io
 # Static type: retain only pixels bright throughout all 96 frames (running minimum).
 frame=Image.open(io.BytesIO(call('decode','-v','error','-i',out/'title.mp4','-vf',
  r'format=gray,negate,lagfun=decay=1,negate,select=eq(n\,95)','-frames:v','1','-f','image2pipe','-c:v','png','-'))).convert('L')
 bounds=frame.point(lambda x:255 if x>140 else 0).getbbox()
 if not bounds or bounds[0]<24 or bounds[2]>616 or bounds[1]<18 or bounds[3]>342:raise ValueError('Title is missing or too close to frame edge')
 letters=sum(c.isalnum() for c in text)
 if letters and (bounds[2]-bounds[0]<.1*size*letters or bounds[3]-bounds[1]<.35*size):raise ValueError('Most of the title is missing')
 rep['title_bounds']=bounds
 return out/'title.mp4'
def frames(p):
 """Every picture as a player shows it, very small."""
 raw=call('decode','-nostdin','-v','error','-i',p,'-an','-vf','scale=32:18:flags=area','-pix_fmt','rgb24','-f','rawvideo','-')
 return np.frombuffer(raw,np.uint8).reshape(-1,18*32*3).astype(np.float32)
def apart(a,b):return np.sqrt(((a-b)**2).mean(1))
def compare(paths,made):
 """Each clip is in the result, whole and in its place. Right cuts differ by up to 15 here, other pictures by 60 and more."""
 clips=[frames(p) for p in paths]
 whole=frames(made)
 if len(whole)!=sum(map(len,clips)):raise ValueError('The finished cut does not play as many pictures as its clips')
 at=0
 for p,clip in zip(paths,clips):
  part=whole[at:at+len(clip)];at+=len(clip)
  own=apart(part,clip)
  if (own>np.maximum(18,.35*clip.std(1))).any():raise ValueError('The finished cut does not show '+p.name+' in its place')
  # Two takes of one scene look alike, so the right one must also be the nearest.
  if any(apart(part,x).mean()<own.mean()-.5 for x in clips if len(x)==len(clip)):raise ValueError('The finished cut shows another clip in the place of '+p.name)
def cut(paths):
 if not 1<=len(paths)<=24:raise ValueError('Use 1 to 24 clips')
 specs=[inspect(p,True) for p in paths]
 w,h,f,_=specs[0]
 n=sum(x[-1] for x in specs)
 if f.denominator!=1 or not 1<=f<=60 or w>1920 or h>1920 or n>120*f or any(x[:3]!=specs[0][:3] for x in specs):raise ValueError('Match dimensions and integer fps, up to 2 min, 1920 per side')
 call('film','--save-as','bins.fcproj','import',*paths)
 call('film','--project','bins.fcproj','--save-as','edit.fcproj','exec','file.newSequence',json.dumps(dict(name='Local review',width=w,height=h,fps=int(f),fromItems=list(range(1,len(paths)+1)))))
 call('film','--project','edit.fcproj','export','review.mp4','--format','h264','--gpu-rendering','off','--no-audio')
 verify(out/'review.mp4',w,h,f,n)
 compare(paths,out/'review.mp4')
def board(p):
 with Image.open(p) as im:
  if im.format not in ('PNG','JPEG') or im.width*9!=im.height*16:raise ValueError('Use 16 by 9 PNG or JPEG')
  im.verify()
 with Image.open(p) as im:reference=im.convert('RGB').resize((320,180))
 call('deck','run','--cmd','insert.picture='+json.dumps(dict(path=str(p),rect=[0,0,960,540])),'--save','board.deckcraft')
 call('deck','convert','board.deckcraft','board.pdf')
 checked['board.pdf']=pin(out/'board.pdf')
 call('pdf','render','board.pdf','--page','1','--dpi','72','--out','page.png')
 checked['page.png']=pin(out/'page.png')
 with Image.open(out/'page.png') as im:
  if im.convert('L').getextrema()[0]==im.convert('L').getextrema()[1]:raise ValueError('Blank page')
  diff=ImageChops.difference(reference,im.convert('RGB').resize(reference.size))
  if im.width*9!=im.height*16 or max(ImageStat.Stat(diff).rms)>max(6,.1*max(ImageStat.Stat(reference).stddev)):raise ValueError('Page does not match the selected picture')
  rep['page']=im.size
def conform(source):
 w,h,f,n=inspect(source,True)
 if f!=60 or n%2!=1 or n>239 or max(w,h)>1280:raise ValueError('Expected a 60 fps odd-frame short RIFE preview')
 call('decode','-nostdin','-n','-v','error','-i',source,'-an','-vf','tpad=stop=1:stop_mode=clone','-c:v','libx264','-crf','14','-preset','fast','-pix_fmt','yuv420p',out/'aligned.mp4')
 verify(out/'aligned.mp4',w,h,f,n+1)
 rep['note']='Held the last video frame for one additional frame to match 30 fps guide length.'
USAGE='doctor | title TEXT | board IMAGE | cut CLIPS... | align RIFE_MP4'
def main(a):
 if not a:raise ValueError(USAGE)
 mode=a[0];args=a[1:]
 if mode=='doctor' and not args:
  missing=[k for k,v in tools.items() if not v.is_file()]
  rep['unavailable']=['GPU jobs pending thermal guard recovery','demo media missing','Director assets absent']
  rep['resolve']={'installed':(base/'Blackmagic Design/DaVinci Resolve/Resolve.exe').is_file(),'running':any((pr.info.get('name') or '').lower()=='resolve.exe' for pr in psutil.process_iter(['name']))}
  rep.update(missing=missing,paths={k:str(v) for k,v in tools.items()},free_GiB=shutil.disk_usage(home).free//2**30)
  if missing:raise RuntimeError('Missing programs: '+', '.join(missing))
 elif mode=='align' and len(args)==1:conform(*sources([local(args[0])]))
 elif mode=='title' and len(args)==1:title(args[0])
 elif mode=='cut':cut(sources([local(p) for p in args]))
 elif mode=='board' and len(args)==1:board(*sources([local(args[0])]))
 elif mode in ('demo','smooth','camera','prop'):raise ValueError('Missing original fixtures or thermal guard. Operation disabled.')
 else:raise ValueError(USAGE)
 for (p,before),s in zip(originals,rep.get('sources',[])):
  if stamp(p)!=before or digest(p)!=s['sha256']:raise ValueError(p.name+' changed while the job was running. Nothing was registered')
if __name__=='__main__':
 local(home)
 os.environ['PATH']=os.pathsep.join(p for p in os.environ['PATH'].split(os.pathsep) if p.lower().startswith('c:\\') and 'onedrive' not in p.lower())
 os.chdir(home)
 out=Path(tempfile.mkdtemp(prefix='job-',dir=home))
 start=time.monotonic()
 originals=[]
 checked={}
 rep=dict(folder=str(out),steps=[],mode=sys.argv[1:2],ok=False)
 try:
  if shutil.disk_usage(home).free<4*1024**3:raise ValueError('Low disk space')
  with ExitStack() as holds:
   main(sys.argv[1:])
   rep['files']={x.name:x.stat().st_size for x in out.iterdir() if x.is_file()}
   rep['sha256']={name:digest(out/name) for name in rep['files']}
   for name,before in checked.items():
    if stamp(out/name)!=before:raise ValueError(name+' changed during verification')
   rep['ok']=True
 except (Exception,SystemExit) as err:rep['error']=str(err)
 rep['seconds']=round(time.monotonic()-start,2)
 with (out/'receipt.json').open('x') as f:json.dump(rep,f,indent=2)
 print(json.dumps(rep))
 raise SystemExit(int(not rep['ok']))
