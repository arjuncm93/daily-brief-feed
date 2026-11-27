#!/usr/bin/env python3
"""Publish sanitized news JSON only. Site credentials stay in memory / Actions secrets."""
import subprocess
import argparse, concurrent.futures, datetime as dt, getpass, hashlib, html, json, os, pathlib, re, sys, urllib.request, urllib.error
ORIGIN='https://daily-news-briefing.arjuncm93.chatgpt.site'
ROOT=pathlib.Path(__file__).resolve().parents[1]/'public'
IDS=['kerala','india','global','technology','design','architecture']
FIELDS=['title','source','time','url','summary','takeaway']
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs): return None

def valid_date(value):
 if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',value): raise ValueError('Invalid edition date')
 dt.date.fromisoformat(value);return value

def clean_edition(raw,expected):
 if raw.get('date')!=valid_date(expected):raise ValueError('Edition date mismatch')
 sections=raw.get('sections',[])
 if len(sections)!=6 or [s.get('id') for s in sections]!=IDS:raise ValueError('Incomplete or unordered categories')
 result={k:raw[k] for k in ['date','intro','coverage']}
 if not all(isinstance(v,str) for v in result.values()):raise ValueError('Invalid edition text')
 result['readMinutes']=int(raw.get('readMinutes',10));result['sections']=[]
 for section in sections:
  items=[]
  if not isinstance(section.get('items'),list) or len(section['items'])>40:raise ValueError('Invalid stories')
  for item in section['items']:
   clean={k:item[k] for k in FIELDS}
   if not all(isinstance(v,str) for v in clean.values()):raise ValueError('Invalid story text')
   from urllib.parse import urlparse
   url=urlparse(clean['url'])
   if url.scheme not in ('http','https') or not url.hostname:raise ValueError('Invalid publisher URL')
   items.append(clean)
  result['sections'].append({'id':section['id'],'name':str(section['name']),'items':items})
 return result

def fetch(path,token):
 if os.environ.get('FEED_LOCAL_CURL')=='1':
  config='url = "'+ORIGIN+path+'"\nheader = "Accept: application/json"\nheader = "OAI-Sites-Authorization: Bearer '+token+'"\n'
  result=subprocess.run(['curl','--config','-','--silent','--show-error','--fail','--max-time','25','--max-filesize','2000000'],input=config.encode(),capture_output=True)
  if result.returncode:raise RuntimeError('Source request failed (curl '+str(result.returncode)+')')
  return json.loads(result.stdout)
 request=urllib.request.Request(ORIGIN+path,headers={'Accept':'application/json','OAI-Sites-Authorization':'Bearer '+token})
 try:
  with urllib.request.build_opener(NoRedirect).open(request,timeout=25) as response:
   if 'application/json' not in response.headers.get('Content-Type','').lower():raise ValueError('Source did not return JSON')
   data=response.read(2000001)
   if len(data)>2000000:raise ValueError('Source response too large')
   return json.loads(data)
 except urllib.error.HTTPError as error:raise RuntimeError('Source returned HTTP '+str(error.code)) from None

def payload(data):return (json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n').encode()
def write(path,data):
 path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists() and path.read_bytes()==data:return False
 temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_bytes(data);os.replace(temporary,path);return True

def sync(token):
 entries=fetch('/api/editions',token)
 if not isinstance(entries,list) or not entries:raise ValueError('Empty or invalid archive')
 dates=sorted({valid_date(entry['date']) for entry in entries[:120]},reverse=True)
 latest=dates[0];editions={};errors=[]
 def load(date):
  try:return date,clean_edition(fetch('/api/editions/'+date,token),date),None
  except Exception as error:
   cached=ROOT/'feed'/'editions'/(date+'.json')
   if date!=latest and cached.exists():
    try:return date,clean_edition(json.loads(cached.read_text()),date),str(error)
    except Exception:pass
   return date,None,str(error)
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
  for date,edition,error in pool.map(load,dates):
   if edition:editions[date]=edition
   if error:errors.append(date)
 if latest not in editions:raise RuntimeError('Latest edition unavailable; published feed preserved')
 changed=False
 for date,edition in editions.items():changed=write(ROOT/'feed'/'editions'/(date+'.json'),payload(edition)) or changed
 index=[{'date':date,'stories':sum(len(s['items']) for s in editions[date]['sections'])} for date in dates if date in editions]
 changed=write(ROOT/'feed'/'index.json',payload(index)) or changed
 changed=write(ROOT/'.nojekyll',b'') or changed
 page=('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Daily Brief feed</title><style>body{font:17px/1.6 system-ui;max-width:720px;margin:64px auto;padding:24px;color:#211b32;background:#f6f5fa}a{color:#664af2}h1{line-height:1.1}</style><h1>Daily Brief</h1><p>Public read-only news feed. Latest edition: <strong>'+html.escape(latest)+'</strong>.</p><p>'+str(len(index))+' dated editions · Kerala, India, Global, Technology, Design, Architecture.</p><p><a href="feed/index.json">Archive JSON</a> · <a href="feed/editions/'+html.escape(latest)+'.json">Latest edition JSON</a></p><p>The Android app reads these files without sign-in. This feed contains summaries and source links; original reporting belongs to the linked publishers.</p></html>')
 changed=write(ROOT/'index.html',page.encode()) or changed
 if changed or not (ROOT/'feed/status.json').exists():write(ROOT/'feed/status.json',payload({'latestDate':latest,'editions':len(index),'publishedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'schemaVersion':1}))
 print(json.dumps({'latestDate':latest,'editions':len(index),'changed':changed,'olderFetchWarnings':len(errors)}))

if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--token-stdin',action='store_true');args=parser.parse_args()
 token=getpass.getpass('Site access token (hidden): ') if args.token_stdin else os.environ.get('SITES_READ_ACCESS','')
 if args.token_stdin:os.environ['FEED_LOCAL_CURL']='1'
 if not token:raise SystemExit('SITES_READ_ACCESS secret is required')
 try:sync(token)
 except Exception as error:print('Feed sync failed: '+str(error),file=sys.stderr);raise SystemExit(1)
