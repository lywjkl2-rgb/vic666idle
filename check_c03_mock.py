"""C03 mock test for mod/VIC666Scout (Claude).

Runs the Scout Lua in a clean Lua 5.1 VM with a synthetic game, then checks
the printed lines. Same setup as check_t032_mock.py: set VIC666_LUA51 to the
absolute path of a trusted Lua 5.1 DLL and run from the repository root:

    python -B check_c03_mock.py

Checked:
  * a fogged tile is never read (Map.GetPlot asserts on it)
  * IsComplete returning nil keeps the district as "under construction"
  * a rival tile whose purchase city is ours is not attached to our city and
    is not counted in our own territory
  * tooltip hint only from a visible cursor tile, dropped when it fogs
  * camp/hut "seen" and "gone" only on visible tiles
  * pantheon candidates only while the chooser gate is open
  * every VIC666S| line is accepted by the unchanged T03 collector
"""
import ctypes as c
import json
import os
import sqlite3
from pathlib import Path

from collector import Collector

FIXTURE = r"""
local function val(v) return function() return v end end
local function event() local t={} t.Add=function(fn) t.fn=fn end return t end
out={}
function print(s) assert(type(s)=="string","print takes one string") table.insert(out,s) end

Events={LoadScreenClose=event(),LocalPlayerTurnBegin=event(),UnitMoveComplete=event(),
  UnitMoved=event(),DiplomacyMeet=event(),PlotVisibilityChanged=event(),
  GameCoreEventPublishComplete=event()}
GameConfiguration={IsHotseat=val(false),IsAnyMultiplayer=val(false),GetStartTurn=val(1)}
GameCapabilities={HasCapability=val(false)}
Locale={Lookup=function(n) return n end}
turn=15
Game={GetLocalPlayer=val(0),GetCurrentGameTurn=function() return turn end}

-- tiles 0..5 on one row
vis={true,true,true,true,true,true}            -- index x+1
impr={-1,-1,-1,-1,1,2}                          -- x=4 hut, x=5 camp
local W=6
PlayersVisibility={[0]={IsVisible=function(_,x,y) return vis[x+1]==true end,IsRevealed=val(true)}}
Map={GetGridSize=function() return W,1 end,
     GetPlotDistance=function(x,y,a,b) return math.abs(x-a) end}
Map.GetPlotByIndex=function(id) return {GetX=val(id%W),GetY=val(0)} end  -- coordinates only

local stirling={GetName=val("스털링"),GetOwner=val(1),
  GetDistricts=val({IsPillaged=val(false),IsComplete=function() return nil end})}
local mycity={GetName=val("로마"),GetOwner=val(0),GetX=val(2),GetY=val(0)}
Cities={GetPlotPurchaseCity=function(p)
  local x=p:GetX() if x==3 then return mycity end
  if x<=1 then return stirling end return nil end}

local owners={1,1,0,1,-1,-1}
Map.GetPlot=function(x,y)
  assert(vis[x+1],"fogged tile read")
  return {GetOwner=val(owners[x+1]),GetX=val(x),GetY=val(y),GetIndex=val(x),
    GetImprovementType=function() return impr[x+1] end,
    GetFeatureType=val(x==2 and 0 or (x==3 and 0 or -1)),
    GetDistrictID=val(x==1 and 7 or -1),GetDistrictType=val(x==1 and 3 or -1),
    GetWonderType=val(-1),IsCity=val(x==0)}
end

GameInfo={Civilizations={},Buildings={},
  Districts={[3]={Name="캠퍼스",DistrictType="DISTRICT_CAMPUS"}},
  Features={[0]={FeatureType="FEATURE_MARSH"}},
  Improvements={[1]={ImprovementType="IMPROVEMENT_GOODY_HUT"},[2]={ImprovementType="IMPROVEMENT_BARBARIAN_CAMP"}}}
local beliefs={[10]={Index=10,BeliefType="BELIEF_GOD_OF_THE_SEA",Name="바다의 신",BeliefClassType="BELIEF_CLASS_PANTHEON"},
  [11]={Index=11,BeliefType="BELIEF_DIVINE_SPARK",Name="신성의 반짝임",BeliefClassType="BELIEF_CLASS_PANTHEON"},
  [12]={Index=12,BeliefType="BELIEF_CHORAL_MUSIC",Name="합창",BeliefClassType="BELIEF_CLASS_FOLLOWER"}}
GameInfo.Beliefs=setmetatable(beliefs,{__call=function(t)
  local keys={10,11,12} local i=0 return function() i=i+1 return keys[i] and t[keys[i]] end end})
Game.GetReligion=val({IsInSomePantheon=function(_,i) return i==11 end,IsInSomeReligion=val(false)})

pantheon=-1
canPantheon=true
metScotland=false
local function actors() return {Members=function() return ipairs({mycity}) end} end
Players={[0]={IsTurnActive=val(true),GetUnits=actors,GetCities=actors,
  GetDiplomacy=val({HasMet=function(_,id) return id==1 and metScotland end}),
  GetReligion=val({GetPantheon=function() return pantheon end,CanCreatePantheon=function() return canPantheon end})},
  [1]={},[2]={}}
PlayerConfigurations={[1]={GetCivilizationShortDescription=val("스코틀랜드")}}
PlayerManager={GetAliveMajors=val({{GetID=val(1)}}),GetAliveMinors=val({})}

cursor=-1
tip=false
UI={GetCursorPlotID=function() return cursor end}
UIManager={GetMouseOverWorld=val(true)}
ContextPtr={SetUpdate=function(self,fn) self.fn=fn end}
ContextPtr.LookUpControl=function(self,path)
  if path=="/InGame/PlotToolTip/TooltipMain" then return {IsHidden=function() return not tip end} end
  if path=="/InGame/PlotToolTip/PlotDetails" then
    return {GetText=val("초원[NEWLINE]소유자: 스코틀랜드(스털링)[NEWLINE]------------------[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1 과학")}
  end
end
function mark(s) table.insert(out,"#"..s) end
"""

SCRIPT = r"""
mark("load15")
Events.LoadScreenClose.fn()
mark("tip-visible")
tip=true cursor=1
ContextPtr.fn(0.3) ContextPtr.fn(0.3)
mark("tip-fog")
vis[2]=false
Events.PlotVisibilityChanged.fn()
ContextPtr.fn(0.3) ContextPtr.fn(0.3)
mark("turn16")
tip=false cursor=-1
turn=16 metScotland=true
vis={true,true,true,true,true,false}   -- camp tile fogged
impr[5]=-1                             -- hut popped (visible)
impr[6]=-1                             -- camp cleared while fogged
pantheon=10 canPantheon=false
Events.LocalPlayerTurnBegin.fn()
mark("camp-visible")
vis[6]=true
Events.PlotVisibilityChanged.fn()
ContextPtr.fn(0.3)
return table.concat(out,"\n")
"""


def run_lua():
    lua = c.CDLL(os.environ["VIC666_LUA51"])
    lua.luaL_newstate.restype = c.c_void_p
    lua.lua_tolstring.restype = c.c_char_p
    state = c.c_void_p(lua.luaL_newstate())
    lua.luaL_openlibs(state)
    mod = Path("mod/VIC666Scout/UI/VIC666Scout.lua").read_text(encoding="utf8")
    code = FIXTURE + "\n" + mod + "\n" + SCRIPT
    rc = lua.luaL_loadstring(state, code.encode()) or lua.lua_pcall(state, 0, 1, 0)
    raw = lua.lua_tolstring(state, -1, None)
    lua.lua_close(state)
    assert not rc, raw
    return raw.decode("utf8").splitlines()


def sections(lines):
    part, result = None, {}
    for line in lines:
        if line.startswith("#"):
            part = line[1:]
            result[part] = []
        elif part:
            result[part].append(line)
    return result


def payloads(lines, prefix):
    return [json.loads(x.split(prefix, 1)[1]) for x in lines if prefix in x]


def main():
    lines = run_lua()
    print(*lines, sep="\n")
    assert "VIC666 Scout ready C03" in lines
    bad = [x for x in lines if any(k in x for k in ("tile error", "scan failed", "religion failed"))]
    assert not bad, bad
    s = sections(lines)

    # turn 15: campus with IsComplete()==nil is kept as under construction
    first = payloads(s["load15"], "VIC666S|")[-1]
    assert [1, 1, 0, "district", "캠퍼스", False] in first["sites"], first["sites"]
    # rival tile x=3 has our purchase city: not attached to our city
    assert [1, "스코틀랜드", "", 3, 0, False] in first["lands"], first["lands"]
    assert all(row[2] != "로마" for row in first["lands"])
    ev = payloads(s["load15"], "VIC666E|")
    assert {(e["event"], e["kind"], e["x"]) for e in ev} == {("seen", "hut", 4), ("seen", "camp", 5)}, ev
    rel = payloads(s["load15"], "VIC666R|")[-1]
    assert rel["can"] is True and rel["pantheon"] is None
    assert rel["candidates"] == [["BELIEF_GOD_OF_THE_SEA", "바다의 신"]], rel["candidates"]
    # only tile x=2 is ours; x=3 (Scotland) has a marsh too but must not count
    assert rel["own"] == {"tiles": 1, "features": {"FEATURE_MARSH": 1},
                          "improvements": {}, "districts": {}}, rel["own"]

    # tooltip on a visible campus
    assert "VIC666 Scout tip matched" in s["tip-visible"]
    tip_ev = payloads(s["tip-visible"], "VIC666E|")
    assert tip_ev == [{"v": 1, "turn": 15, "event": "tip", "x": 1, "y": 0}], tip_ev
    assert payloads(s["tip-visible"], "VIC666S|")[-1]["hint"] == ["스코틀랜드", "스털링", "캠퍼스"]

    # campus tile fogs: hint dropped, fog diagnosed, site no longer current
    assert "VIC666 Scout tip fog" in s["tip-fog"]
    fogged = payloads(s["tip-fog"], "VIC666S|")[-1]
    assert fogged["hint"] is None and fogged["sites"] == [], fogged

    # turn 16: hut popped on a visible tile -> gone; camp cleared in fog -> nothing yet
    ev16 = payloads(s["turn16"], "VIC666E|")
    assert ev16 == [{"v": 1, "turn": 16, "event": "gone", "kind": "hut", "x": 4, "y": 0}], ev16
    rel16 = payloads(s["turn16"], "VIC666R|")[-1]
    assert rel16["pantheon"] == "BELIEF_GOD_OF_THE_SEA" and rel16["can"] is False
    assert rel16["candidates"] == []
    # camp tile visible again -> gone
    ev_camp = payloads(s["camp-visible"], "VIC666E|")
    assert ev_camp == [{"v": 1, "turn": 16, "event": "gone", "kind": "camp", "x": 5, "y": 0}], ev_camp

    # unchanged T03 collector accepts every sample
    cc = Collector(sqlite3.connect(":memory:"))
    results = [cc.feed(x.encode()) for x in lines if "VIC666S|" in x]
    assert results and all(r and "정찰 거부" not in r for r in results), results
    print("C03 mock: all checks passed")


if __name__ == "__main__":
    main()
