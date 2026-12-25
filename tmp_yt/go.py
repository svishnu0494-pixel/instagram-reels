import sys,json,os,requests; sys.path.insert(0,'.')
from reels.youtube import access_token
E=os.environ
g=lambda u,t,**p:requests.get(u,params=p,headers={'Authorization':'Bearer '+t},timeout=40).json()
i=g('https://graph.facebook.com/v23.0/18167300347506487',E['IG_ACCESS_TOKEN'],fields='thumbnail_url,permalink,like_count')
open('tmp_yt/ig.jpg','wb').write(requests.get(i['thumbnail_url'],timeout=30).content)
v=g('https://www.googleapis.com/youtube/v3/videos',access_token(),part='snippet,status,statistics',id='x0hZ10VInMY')['items'][0]
th=v['snippet']['thumbnails']; u=(th.get('maxres') or th['high'])['url']
open('tmp_yt/yt.jpg','wb').write(requests.get(u,timeout=30).content)
json.dump([i.get('permalink'),v['snippet']['title'],v['status']['privacyStatus'],v['statistics'],{k:x['url'] for k,x in th.items()}],open('tmp_yt/result.json','w'),ensure_ascii=False)
