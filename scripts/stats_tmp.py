import os, json, requests, time
from concurrent.futures import ThreadPoolExecutor as P
E=os.environ; out={}
def clean(o):
    if isinstance(o,dict): return {k:clean(v) for k,v in o.items() if k!='paging'}
    return [clean(x) for x in o] if isinstance(o,list) else o
def g(u,tok,**p):
    try: return requests.get(u,params=p,headers={'Authorization':'Bearer '+tok},timeout=40).json()
    except Exception as e: return {'error':type(e).__name__}
G='https://graph.facebook.com/v23.0/'; T=E['IG_ACCESS_TOKEN']; U=E['IG_USER_ID']
out['ig_acct']=g(G+U,T,fields='username,followers_count,media_count,biography,website')
d=g(G+U+'/media',T,limit=100,fields='id,caption,timestamp,permalink,media_type,like_count,comments_count')
def ins(m):
    r=g(G+m['id']+'/insights',T,metric='views,reach,saved,shares,ig_reels_avg_watch_time,reels_skip_rate')
    m['ins']={x['name']:x['values'][0]['value'] for x in r['data']} if 'data' in r else r
    return m
with P(5) as p: out['ig']=list(p.map(ins,d.get('data',[]))) or d
now=int(time.time())
out['ig_reach']=g(G+U+'/insights',T,metric='views',period='day',metric_type='total_value',breakdown='follow_type',since=now-7*86400,until=now)
FT=E['FB_PAGE_TOKEN']; F=E['FB_PAGE_ID']
out['fb_page']=g(G+F,FT,fields='name,followers_count,fan_count,about')
out['fb_perms']=g('https://graph.facebook.com/debug_token',FT,input_token=FT).get('data',{}).get('scopes')
f=[];u=G+F+'/video_reels';p=dict(limit=50,fields='id,description,title,views,created_time,permalink_url,likes.summary(true).limit(0),comments.summary(true).limit(0)')
for _ in range(4):
    r=g(u,FT,**p); f+=r.get('data',[r]); a=(r.get('paging')or{}).get('cursors',{}).get('after')
    if not a or not r.get('data'): break
    p['after']=a
out['fb']=f
r=requests.post('https://oauth2.googleapis.com/token',data=dict(client_id=E['YT_CLIENT_ID'],client_secret=E['YT_CLIENT_SECRET'],refresh_token=E['YT_REFRESH_TOKEN'],grant_type='refresh_token'),timeout=30).json()
out['yt_scope']=r.get('scope') or r.get('error'); Y=r.get('access_token','')
B='https://www.googleapis.com/youtube/v3/'
c=g(B+'channels',Y,part='snippet,statistics,contentDetails,brandingSettings',mine='true'); out['yt_ch']=c
v=[]
try:
    pl=c['items'][0]['contentDetails']['relatedPlaylists']['uploads']; q=dict(part='contentDetails',playlistId=pl,maxResults=50)
    while 1:
        r=g(B+'playlistItems',Y,**q)
        ids=','.join(i['contentDetails']['videoId'] for i in r['items'])
        v+=g(B+'videos',Y,part='snippet,statistics,contentDetails,status',id=ids)['items']
        if 'nextPageToken' not in r: break
        q['pageToken']=r['nextPageToken']
except Exception as e: out['yt_err']=repr(e)[:80]
out['yt']=v
json.dump(clean(out),open('/tmp/s.json','w'),ensure_ascii=False)
