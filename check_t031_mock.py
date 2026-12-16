import ctypes as c,sqlite3
from pathlib import Path
from collector import Collector
import os
l=c.CDLL(os.environ['VIC666_LUA51'])
l.luaL_newstate.restype=c.c_void_p
l.lua_tolstring.restype=c.c_char_p
s=c.c_void_p(l.luaL_newstate())
l.luaL_openlibs(s)
code=Path('mock_scout.lua').read_text(encoding='utf8')+"""
Events.UnitMoved=event()
Events.DiplomacyMeet=event()
Events.PlotVisibilityChanged=event()
Events.GameCoreEventPublishComplete=event()
turn=11
PlayerManager.GetAliveMinors=val({{GetID=val(9)},{GetID=val(10)}})
PlayerConfigurations[9]={GetCivilizationShortDescription=val("모헨조다로")}
PlayerConfigurations[10]={GetCivilizationShortDescription=val("바티칸 시국")}
metV=false
Players[0].GetDiplomacy=val({HasMet=function(_,id) return id==9 or (id==10 and metV) end})
"""+Path("mod/VIC666Scout/UI/VIC666Scout.lua").read_text(encoding="utf8")+"""
Events.LoadScreenClose.fn()
PlayersVisibility[0].IsVisible=function(_,x) return x==1 end
Events.PlotVisibilityChanged.fn()
Events.GameCoreEventPublishComplete.fn()
assert(#out==2)
metV=true
Events.DiplomacyMeet.fn(10,0)
Events.UnitMoved.fn(0)
Events.GameCoreEventPublishComplete.fn()
assert(#out==3)
turn=12
Events.LocalPlayerTurnBegin.fn()
return table.concat(out,"\\n")
"""
rc=l.luaL_loadstring(s,code.encode()) or l.lua_pcall(s,0,1,0)
raw=l.lua_tolstring(s,-1,None)
l.lua_close(s)
assert not rc,raw
db=sqlite3.connect(":memory:")
cc=Collector(db)
results=[cc.feed(x) for x in raw.splitlines()]
print(*results,sep="\n")
assert len(results)==4 and "바티칸 시국" not in results[1] and all("바티칸 시국 · 이 구간 첫 확인 11턴" in x for x in results[2:])
