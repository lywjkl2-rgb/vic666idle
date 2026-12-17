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
turn=15
local metScotland=false
Players[0].GetDiplomacy=val({HasMet=function(_,id) return id~=1 or metScotland end})
PlayerConfigurations[1]={GetCivilizationShortDescription=val("스코틀랜드")}
PlayerConfigurations[2]={GetCivilizationShortDescription=val("바티칸 시국")}
PlayerManager.GetAliveMajors=val({{GetID=val(1)}})
PlayerManager.GetAliveMinors=val({{GetID=val(2)},{GetID=val(62)}})
Players[62]={IsFreeCities=val(true)}
Cities.GetPlotPurchaseCity=val({GetName=val("스털링"),GetDistricts=val({IsComplete=val(false)})})
Map.GetGridSize=function() return 5,1 end
PlayersVisibility[0].IsVisible=function(_,x) return x<4 end
GameInfo.Improvements={[1]={ImprovementType="IMPROVEMENT_GOODY_HUT"},[2]={ImprovementType="IMPROVEMENT_BARBARIAN_CAMP"}}
local function actors() return {Members=function() return ipairs({{GetX=val(0),GetY=val(0)}}) end} end
Players[0].GetUnits=actors
Players[0].GetCities=actors
Map.GetPlotDistance=function(x,y,a,b) return x-a end
Map.GetPlot=function(x,y)
 assert(x<4,"hidden tile")
 return {GetOwner=val(x<2 and 1 or -1),GetX=val(x),GetY=val(y),GetIndex=val(x),
 GetImprovementType=val(x-1),GetDistrictID=val(x==1 and 3 or -1),
 IsCity=val(x==0 and metScotland),GetWonderType=val(-1),GetDistrictType=val(x==1 and 3 or -1)}
end
UI={GetCursorPlotID=val(1)}
local tip=false
ContextPtr.LookUpControl=function(self,path)
 if path:find("TooltipMain/InfoStack/PlotDetails",1,true) then
   return {GetText=val("초원[NEWLINE]소유자 : [COLOR_BLUE]스코틀랜드 [ENDCOLOR](스털링)\\r\\n[ICON_SCIENCE] 캠퍼스 (건설 중)[NEWLINE]1 과학")}
 end
 if path:match("TooltipMain$") then return {IsHidden=function() return not tip end} end
end
"""+Path("mod/VIC666Scout/UI/VIC666Scout.lua").read_text(encoding="utf8")+"""
Events.LoadScreenClose.fn()
turn=16
metScotland=true
Events.DiplomacyMeet.fn(1,0)
PlayersVisibility[0].IsVisible=function(_,x) return x==0 end
Events.PlotVisibilityChanged.fn()
Events.GameCoreEventPublishComplete.fn()
PlayersVisibility[0].IsVisible=function(_,x) return x<2 end
tip=true
for i=1,5 do ContextPtr.fn(0.3) end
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
assert len(results)==4
a,b,c,d=results
assert "공식 조우 전" in a and "스코틀랜드 스털링" in a
assert "도심" not in a and "도심" in b and "공식 조우 전" not in b
assert "부족 마을" in a and "야만인 주둔지" in a and "시험 가중치 6" in a
assert "외교 화면" in b and "캠퍼스 (1, 0) · 공사 중 확인" in b
assert "현재 미상" in c and "야만인 주둔지" not in c
assert "툴팁 16턴 · 스코틀랜드 스털링 · 캠퍼스" in d
assert all("자유 도시" not in x and "정찰 거부" not in x for x in results)
