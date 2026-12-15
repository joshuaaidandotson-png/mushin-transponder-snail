"""Plan or apply the approved Mushin panel release. This does not call the old provision routine."""
from __future__ import annotations
import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import time
import urllib.request
import urllib.error
import uuid
import content as C

ROOT=Path(__file__).resolve().parent
GUILD="1567848255138566154"
REVIEW="1580841251278819358"
REVIEW_START=1582457731246198857
APPROVED_EVENT="1582460771974123651"
SAFE={"parse":[],"replied_user":False}
SPECS={
 "welcome":("1571648237532741715",42,"02-welcome.png",r"welcome.*mushin|welcome to mushin"),
 "rules":("1571648256130416801",34,"03-rules.png",r"rules & guidelines|rules and guidelines"),
 "ack":("1571648256130416801",40,None,r"rule acknowledgment"),
 "join":("1571648274983682068",41,"04-join-mushin.png",r"joining mushin|interested in joining|mushin membership"),
 "roles":("1571648295174938784",43,"05-roles.png",r"^mushin(?:'s| guild)?\s*(?:•\s*)?roles(?:\s*•.*)?$"),
 "info":("1579619053079756941",22,"06-information.png",r"information desk|^mushin(?:'s| guild)?.{0,3}information(?:\s*•.*)?$"),
 "wave":("1582153590582153367",27,"12-wave-alliance.png",r"mushin's alliance information|w\.a\.v\.e.*(?:alliance|information)"),
 "events":("1571648368839491674",None,"09-events.png",r"mushin's events & giveaways|event information|events & giveaways"),
 "missions":("1579775316732149770",45,"10-missions.png",r"mission board|^mushin guild • orders"),
}
RENAMES={"1571648329442525204":("告・announcements","布・empire-announcements"),
         "1571649068768174080":("議・guild-hall","議・empire-hall")}
ICON="mushin-server-icon.png"
BANNER="mushin-server-banner-16x9.png"

def button(label,id,style=1):
 return {"type":2,"label":label,"style":style,"custom_id":id}
def rows(buttons):
 return [{"type":1,"components":buttons[n:n+5]} for n in range(0,len(buttons),5)]
def controls(key):
 if key=="info": return rows([button(v[0],"mushin:info:"+k) for k,v in C.INFO.items()])
 if key=="rules": return rows([button(label,"mushin:rule:"+key) for key,label in zip(C.RULES,("Conduct & Behavior","Content & NSFW","Spam, Mentions & Ads","Voice Chat","Roblox & Discord ToS"),strict=True)])
 if key=="roles": return rows([button(label,"mushin:rc:"+key+":"+str(mx)) for key,(label,_,mx) in C.ROLE_CATS.items()])
 if key=="join": return rows([button("Join Mushin","mushin:join")])
 if key=="ack": return rows([button("I Acknowledge","mushin:ack")])
 return []
def clean_embed(e):
 out={key:copy.deepcopy(e[key]) for key in ("title","description","color","timestamp","fields","footer","author") if key in e}
 for k,x in (("footer",("text","icon_url")),("author",("name","url","icon_url"))):
  if k in out: out[k]={a:out[k][a] for a in x if a in out[k]}
 return out
def source_match(key,m):
 pat=SPECS[key][3]
 return any(re.search(pat,(e.get("title","")).replace("’","'"),re.I) for e in m.get("embeds",[]))
def find_targets(key, msgs, identity):
 own=[m for m in msgs if m["author"]["id"]==identity and source_match(key,m)]
 if len(own)>1: raise ValueError(f"{key}: ambiguous existing bot panels; refusing to choose {[m['id'] for m in own]}")
 if not own and any(source_match(key,m) for m in msgs):
  raise ValueError(f"{key}: a matching panel exists but is not owned by Den Den Mushi; refusing to duplicate it.")
 return own[0] if own else None
def payload(keys, sources):
 embeds=[]; cs=[]; files=[]
 for key in keys:
  e=clean_embed(sources[key]["embeds"][0])
  a=SPECS[key][2]
  if a:
   e["image"]={"url":"attachment://"+a}
   files.append(a)
  embeds.append(e); cs+=controls(key)
 p={"embeds":embeds,"components":cs,"attachments":[{"id":i,"filename":f} for i,f in enumerate(files)],"allowed_mentions":SAFE}
 assert len(cs)<=5
 return p,files

class API:
 def __init__(self):
  self.token=os.environ["DISCORD_TOKEN"]
  self.identity=None
  self.dest={v[0] for v in SPECS.values()} | set(RENAMES)
 def req(self,method,path,p=None,files=()):
  chan=re.fullmatch(r"/channels/(\d+)(?:/messages(?:/(\d+)|\?.*)?)?",path)
  allowed=(method=="GET" and (path in ("/users/@me",f"/guilds/{GUILD}",f"/guilds/{GUILD}/channels")
                 or chan and chan[1] in self.dest|{REVIEW}))
  if chan and chan[1] in self.dest:
   allowed=allowed or (method=="PATCH" and (chan[2] or path==f"/channels/{chan[1]}"))
   allowed=allowed or (method=="POST" and path==f"/channels/{chan[1]}/messages")
  allowed=allowed or (method=="PATCH" and path==f"/guilds/{GUILD}" and set(p or {})<={"icon","banner"})
  if not allowed: raise RuntimeError("Outside approved release scope")
  h={"Authorization":"Bot "+self.token,"User-Agent":"MushinRelease/1.0"}
  raw=None if p is None else json.dumps(p,ensure_ascii=False).encode()
  if raw is not None: h["Content-Type"]="application/json"
  if files:
   b=uuid.uuid4().hex
   def part(name, data, extra=""):
    return (f"--{b}\r\nContent-Disposition: form-data; name=\"{name}\"{extra}\r\n").encode()+data+b"\r\n"
   raw=part("payload_json",b"Content-Type: application/json\r\n\r\n"+raw)
   for i,f in enumerate(files):
    raw+=part(f"files[{i}]",b"Content-Type: image/png\r\n\r\n"+(ROOT/"assets"/f).read_bytes(),f'; filename="{f}"')
   raw+=f"--{b}--\r\n".encode()
   h["Content-Type"]="multipart/form-data; boundary="+b
  for i in range(4):
   try:
    with urllib.request.urlopen(urllib.request.Request("https://discord.com/api/v10"+path,data=raw,headers=h,method=method),timeout=10) as r:
     return json.load(r)
   except urllib.error.HTTPError as exc:
    if exc.code!=429 or i==3: raise
    wait=float(json.load(exc).get("retry_after",1))
    if not 0<=wait<=20: raise
    time.sleep(wait+.15)
 def history(self,ch,stop_after=None):
  seen=[];lowest=None
  for _ in range(30):
   part=self.req("GET",f"/channels/{ch}/messages?limit=100"+(f"&before={lowest}" if lowest else ""))
   seen.extend(part)
   if len(part)<100 or (stop_after and all(int(m["id"])<stop_after for m in part)):
    return seen
   lowest=min(int(m["id"]) for m in part)
  raise ValueError(f"History for channel {ch} exceeded preflight limit; cannot confirm there is no existing panel.")

def read_review(api,identity):
 by_num={}
 event=None
 for m in api.history(REVIEW,REVIEW_START):
  if m["author"]["id"]!=identity or m["channel_id"]!=REVIEW or int(m["id"])<=REVIEW_START: continue
  if m["id"]==APPROVED_EVENT: event=m
  found=re.match(r"^([0-9]{1,2})/49\b",m.get("content",""))
  if found:
   n=int(found[1]); assert n not in by_num; by_num[n]=m
 sources={k:(event if v[1] is None else by_num[v[1]]) for k,v in SPECS.items()}
 assert all(m and len(m["embeds"])==1 for m in sources.values())
 assert len(sources["info"]["components"][0]["components"])==3
 assert "statistics" not in sources["info"]["embeds"][0]["description"].lower()
 return sources

def plan(api):
 me=api.req("GET","/users/@me")
 assert me["bot"]
 guild=api.req("GET",f"/guilds/{GUILD}")
 assert guild["id"]==GUILD
 channels={c["id"]:c for c in api.req("GET",f"/guilds/{GUILD}/channels")}
 for v in SPECS.values(): assert channels[v[0]]["type"] in (0,5)
 src=read_review(api,me["id"])
 history={cid:api.history(cid) for cid in {v[0] for v in SPECS.values()}}
 out={}
 for k,(cid,*_) in SPECS.items():
  m=find_targets(k,history[cid],me["id"])
  out[k]=m["id"] if m else None
 # Acknowledgment built into the main rules message is edited as a single unit below.
 return me,guild,channels,src,out

def safe_channel_renames(api,channels):
 changes={}
 for cid,(old,new) in RENAMES.items():
  current=channels.get(cid)
  if current is None or current["name"] not in (old,new): raise RuntimeError(f"Channel name precondition failed: {cid}")
  changes[cid]=new
 board=[c for c in channels.values() if c["type"]==4 and c["name"] in ("Guild Board","Empire Board")]
 if len(board)!=1 or channels[SPECS["info"][0]].get("parent_id")!=board[0]["id"]:
  raise RuntimeError("Empire Board category could not be matched to the Information channel.")
 # Categories are allowed only after exact verified ID/output, and only for this migration.
 api.dest.add(board[0]["id"])
 changes[board[0]["id"]]="Empire Board"
 return changes

def run(args=None):
 p=argparse.ArgumentParser()
 p.add_argument("--apply-reviewed-plan",type=Path)
 p.add_argument("--server-after-deploy",action="store_true")
 args=p.parse_args(args)
 api=API()
 me,guild,channels,src,targets=plan(api)
 out={"targets":targets,"features":guild["features"],"channel_renames":safe_channel_renames(api,channels)}
 if args.apply_reviewed_plan is None:
  print(json.dumps(out,ensure_ascii=False,indent=2));return
 approved=json.loads(args.apply_reviewed_plan.read_text())
 if approved!=out: raise RuntimeError("Current targets differ from captured preflight. Nothing changed.")
 grouped={}
 for k,m in targets.items():
  grouped.setdefault((SPECS[k][0],m or k),[]).append(k)
 if targets["rules"] and not targets["ack"]:
  merged=grouped[(SPECS["rules"][0],targets["rules"])]
  # Preserve an already-present acknowledgment button, even if it has no separate embed.
  before=api.req("GET",f"/channels/{SPECS['rules'][0]}/messages/{targets['rules']}")
  if any(c.get("custom_id") in ("mushin:ack","mushin:accept") for row in before.get("components",[]) for c in row["components"]):
   merged.append("ack");grouped.pop((SPECS["ack"][0],"ack"))
 for (cid,ident),keys in grouped.items():
  body,files=payload(keys,src)
  existing=any(targets[k] for k in keys)
  if not existing:
   body.update({"flags":4096,"nonce":hashlib.sha256(("release-v18-"+ident).encode()).hexdigest()[:24],"enforce_nonce":True})
  result=api.req("PATCH" if existing else "POST",f"/channels/{cid}/messages"+("/"+ident if existing else ""),body,files)
  assert result["author"]["id"]==me["id"] and result["channel_id"]==cid
  reread=api.req("GET",f"/channels/{cid}/messages/{result['id']}")
  assert not reread.get("attachments"), f"{keys}: visual verification needed, attachments not fully embedded"
  for sent,returned in zip(body["embeds"],reread["embeds"],strict=True):
   if "image" in sent: assert sent["image"]["url"].split("//",1)[1] in returned.get("image",{}).get("url","")
  assert [e["title"] for e in result["embeds"]]==[e["title"] for e in body["embeds"]]
  if existing: assert result["id"]==ident
  print("PANEL",",".join(keys),"updated" if existing else "created",result["id"],flush=True)
 if args.server_after_deploy:
  for cid,name in out["channel_renames"].items():
   if channels[cid]["name"]==name: continue
   assert api.req("PATCH",f"/channels/{cid}",{"name":name})["name"]==name
  image=lambda f:"data:image/png;base64,"+base64.b64encode((ROOT/"assets"/f).read_bytes()).decode()
  patch={"icon":image(ICON)}
  if "BANNER" in guild["features"]: patch["banner"]=image(BANNER)
  else: print("SERVER_BANNER unavailable: Discord guild feature BANNER not present",flush=True)
  confirmed=api.req("PATCH",f"/guilds/{GUILD}",patch)
  assert confirmed.get("icon") and ("banner" not in patch or confirmed.get("banner"))
  print("SERVER_ART", "icon and banner" if "banner" in patch else "icon only",flush=True)

if __name__=="__main__": run()
