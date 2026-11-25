import asyncio, json, subprocess, sys, time, urllib.request, websockets
PKG="com.qcreativo.crashpollito"; PORT=9222
IGNORE=("symphonia","mpa:","[log:verbose]","focus_tracker")
def sh(*a): return subprocess.run(["adb"]+list(a),capture_output=True,text=True)
def forward():
    pid=None
    for l in sh("shell","ps","-A").stdout.splitlines():
        if PKG in l: pid=l.split()[1]; break
    sh("forward","--remove-all")
    if pid: sh("forward","tcp:9222","localabstract:webview_devtools_remote_%s"%pid)
def ws_url():
    with urllib.request.urlopen("http://127.0.0.1:%d/json/list"%PORT,timeout=10) as r:
        for t in json.load(r):
            if t.get("type")=="page": return t["webSocketDebuggerUrl"]
    raise SystemExit("no page")
async def main():
    secs=float(sys.argv[1]) if len(sys.argv)>1 else 240.0
    out=sys.argv[2] if len(sys.argv)>2 else "tools/shots/user_play.log"
    forward()
    ws=await websockets.connect(ws_url(),max_size=None,open_timeout=20)
    await ws.send(json.dumps({"id":0,"method":"Runtime.enable"}))
    await ws.send(json.dumps({"id":1,"method":"Log.enable"}))
    end=time.time()+secs; f=open(out,"w",encoding="utf-8")
    f.write("== captura iniciada ==\n"); f.flush()
    while time.time()<end:
        try: raw=await asyncio.wait_for(ws.recv(),timeout=1.0)
        except asyncio.TimeoutError: continue
        m=json.loads(raw); meth=m.get("method"); text=None
        if meth=="Runtime.consoleAPICalled":
            p=m["params"]; text="[%s] %s"%(p.get("type")," ".join(str(a.get("value",a.get("description",""))) for a in p.get("args",[])))
        elif meth=="Runtime.exceptionThrown":
            d=m["params"].get("exceptionDetails",{}); text="[EXCEPTION] %s | %s"%(d.get("text"),d.get("exception",{}).get("description",""))
        elif meth=="Log.entryAdded":
            e=m["params"]["entry"]; text="[log:%s] %s"%(e.get("level"),e.get("text"))
        if text and not any(k in text for k in IGNORE):
            f.write(text.replace(chr(10),"\n    ")+"\n"); f.flush()
    f.write("== fin ==\n"); f.close()
asyncio.run(main())
