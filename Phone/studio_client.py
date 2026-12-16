"""Call only the local studio connector. One operation over stdio, then exit."""
from pathlib import Path
import sys,json,asyncio,os
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
base=Path('C:/Users/jason/Creative Tools/AAA Local Studio 02/Phone')
assert base.resolve(strict=True)==base and Path(__file__).resolve()==base/'studio_client.py'
os.chdir(base)
async def main(args):
 if not args or args[0] not in ['status','assets','result','demo','title','cut','board','motion','resolve_status','resolve_edl']:
  raise SystemExit('resolve_status | resolve_edl ASSET RANGES | status | assets | result JOB | demo | title TEXT | cut ID... | board ID | motion smooth|align|camera|prop ID [DESCRIPTION]')
 key,*a=args
 kw={}
 if key in ['title','board','result'] and len(a)==1:kw[{'title':'text','result':'job_id','board':'image_id'}[key]]=a[0]
 elif key=='resolve_edl' and len(a)==2:kw=dict(asset_id=a[0],ranges=json.loads(a[1]))
 elif key=='cut' and a:kw['clip_ids']=a
 elif key=='motion' and len(a) in [2,3]:kw=dict(operation=a[0],asset_id=a[1],description=a[2] if len(a)==3 else '')
 elif key not in ['status','assets','demo','resolve_status'] or a:raise SystemExit('Invalid parameters')
 spec=StdioServerParameters(command=sys.executable,args=['-I','-B','-X','utf8',str(base/'bridge.py')],cwd=str(base))
 async with stdio_client(spec) as (read,write):
  async with ClientSession(read,write) as c:
   info=await c.initialize()
   if info.serverInfo.name!='AAA Local Studio':raise SystemExit('Unexpected server')
   answer=await c.call_tool('studio_'+key,kw)
   if answer.isError:
    print(answer.content[0].text);return 1
   data=answer.structuredContent or json.loads(answer.content[0].text)
   print(json.dumps(data,ensure_ascii=False))
   return int(not data.get('ok',True))
raise SystemExit(asyncio.run(main(sys.argv[1:])))