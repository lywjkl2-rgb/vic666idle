-- From repository root: lua check_c03.lua (Lua 5.1; texlua also works)
-- Set VIC666_DEBUG=1 to print every VIC666C03 line.
local output=print
dofile("mock_scout.lua")
local function val(v) return function() return v end end
for _,name in ipairs({"UnitMoved","DiplomacyMeet","PlotVisibilityChanged",
    "GameCoreEventPublishComplete","ImprovementRemovedFromMap","PantheonFounded"}) do
    Events[name]={Add=function(fn) Events[name].fn=fn end}
end
LuaEvents={}
for _,name in ipairs({"PantheonChooser_OpenReligion","PantheonChooser_CloseReligion"}) do
    LuaEvents[name]={Add=function(fn) LuaEvents[name].fn=fn end}
end
local extra={}
local capture=print
function print(line,err)
    if line:find("VIC666C03|",1,true) then table.insert(extra,line) end
    if line:find("tile error",1,true) then return end -- injected below
    capture(line,err)
end
local function has(line,part) return line and line:find(part,1,true) end
local function count(part)
    local n=0
    for _,v in ipairs(extra) do if has(v,part) then n=n+1 end end
    return n
end
local visible,owner,cityOwner,imp,camp=true,1,1,1,2
local wonder,done=-1,false                                   -- C06.1: wonder on tile 0, completion
local broken=false
GameInfo.Improvements={[1]={ImprovementType="IMPROVEMENT_GOODY_HUT",Name="부족 마을"},
                       [2]={ImprovementType="IMPROVEMENT_BARBARIAN_CAMP",Name="야만인 전초기지"}}
local hiddenReads=0
PlayersVisibility[0].IsVisible=function(_,x) return visible and x<2 end
Map.GetPlot=function(x,y)
    if not visible or x>=2 then hiddenReads=hiddenReads+1 error("fog") end
    return {GetOwner=function() return owner end,GetX=val(x),GetY=val(y),GetIndex=val(x),
        GetImprovementType=function() if broken then error("fixture") end return x==0 and imp or camp end,
        IsCity=val(false),GetDistrictID=val(-1),GetDistrictType=val(x==0 and 3 or -1),
        GetWonderType=function() return x==0 and wonder or -1 end,
        IsWonderComplete=function() return done end}
end
Cities.GetPlotPurchaseCity=val({GetOwner=function() return cityOwner end,GetName=val("스털링"),
    GetDistricts=val({IsComplete=function() return done end})})
GameInfo.Districts[3].InternalOnly=0
GameInfo.Districts[3].DistrictType="DISTRICT_CAMPUS"
GameInfo.Districts[5]={Name="도심",DistrictType="DISTRICT_CITY_CENTER"}
GameInfo.Buildings[4].IsWonder=true
local cursorId=0
UI={GetCursorPlotID=function() return cursorId end}
local panel,can,chosen,reads,chooserCtl=false,false,-1,0,true
Players[0].GetReligion=val({GetPantheon=function() return chosen end,CanCreatePantheon=function() return can end})
Game.GetReligion=val({IsInSomePantheon=function(_,i) return i==2 end,
                       IsInSomeReligion=function(_,i) return i==3 end})
local function belief(i) return {Index=i,Name="B"..i,BeliefClassType=i==4 and "OTHER" or "BELIEF_CLASS_PANTHEON"} end
-- Like the game: iterable and indexable.
GameInfo.Beliefs=setmetatable({},{
    __call=function()
        reads=reads+1
        local i=0
        return function()
            i=i+1
            if i<=4 then return belief(i) end
        end
    end,
    __index=function(_,i) if type(i)=="number" and i>=1 and i<=4 then return belief(i) end end})
local tip=true
local TEXT="소유자: 로마(스털링)[NEWLINE]------------------[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1[ICON_Science]과학"
local tipText=TEXT
ContextPtr.LookUpControl=function(_,path)
    if path:match("PantheonChooser$") then
        if chooserCtl then return {IsHidden=function() return not panel end} end
        return nil
    end
    if path:match("TooltipMain$") then return {IsHidden=function() return not tip end} end
    if path:match("PlotDetails$") then
        return {GetText=function() return tipText end}
    end
end
local function scan()
    Events.PlotVisibilityChanged.fn()
    Events.GameCoreEventPublishComplete.fn()
end
local function tick(n) for i=1,n do ContextPtr.fn(.25) end end
-- C05: fixed clock; only evtick advances it, so frame ticks keep their own timing.
local clock=100
os.clock=function() return clock end
local function evtick(n)
    for i=1,n do clock=clock+.25 Events.GameCoreEventPublishComplete.fn() end
end
dofile("mod/VIC666Scout/UI/VIC666Scout.lua")
Events.LoadScreenClose.fn()
assert(count('"version":"C06.3"')==1)
assert(count('"ui":["names",')==1 and count(',2]}')>=1)        -- C06.3: hut + camp names found

-- C03: hint after about one second on a visible foreign construction tooltip.
tick(3)
assert(has(out[#out],'"hint":null'))
tick(2)
assert(has(out[#out],'"hint":["로마","스털링","캠퍼스"]'))
assert(count('"캠퍼스",1,"site"')==1)                       -- science 1 parsed from "1<icon>과학"
assert(count('"ui":["PlotToolTip","/InGame/PlotToolTip/"]')==1)
assert(count('"tip":[0,0,"matched",""]')==1)
tip=false
tick(1)
assert(has(out[#out],'"hint":null'))
tip=true
tick(5)
assert(count('"tip":[0,0,"matched",""]')==1)                -- once per turn per tile

-- C04-2: leaving sight is "out", never "gone"; fogged plots are not read.
visible=false
imp=-1
scan()
tick(6)
assert(has(out[#out],'"points":[]') and has(out[#out],'"hint":null'))
assert(count('"gone"')==0 and hiddenReads==0)
assert(count('"point":["out","hut",0,0,""]')==1 and count('"point":["out","camp",1,0,""]')==1)
-- C04-1: fog stage with the cursor coordinates while the tooltip shows construction.
-- C06: the cursor stayed on tile 0 as it fell into revealed fog; its construction tooltip
-- is read from the screen text only (hiddenReads stays 0) and kept out of hint and sites.
assert(count('"tip":[0,0,"fog","work"]')==0)
assert(count('"tip":[0,0,"fog_matched",""]')==1 and count('"work":[1,0,0,"캠퍼스",1,"fog_tooltip"]')==1)
visible=true
broken=true
scan()
assert(has(out[#out],'"district","캠퍼스",false') and count('"gone"')==0)
assert(count('"back"')==0)                                  -- unreadable is not "back"
broken=false
imp=999
scan()
assert(count('"gone"')==0)
assert(count('"point":["back","camp",1,0,""]')==1 and count('"back","hut"')==0)
imp=-1
Events.ImprovementRemovedFromMap.fn()
Events.GameCoreEventPublishComplete.fn()
scan()
assert(count('"gone","hut"')==1 and count('"seen","camp"')==1)
assert(count('"point":["gone","hut",0,0,"on_return"]')==1)  -- vanished while out of sight
camp=-1
scan()
assert(count('"point":["gone","camp",1,0,"in_sight"]')==1)  -- vanished while in sight
scan()
tick(2)
assert(count('"gone"')==2 and count('"out"')==2)            -- each exactly once

-- Owner filter (C03), now with the tooltip stage.
owner=0
scan()
tick(6)
assert(has(out[#out],'"lands":[]') and has(out[#out],'"sites":[]') and has(out[#out],'"hint":null'))
owner=1
cityOwner=0
scan()
tick(6)
assert(has(out[#out],'"sites":[]') and has(out[#out],'"hint":null'))
assert(count('"tip":[0,0,"owner_mismatch","city_owner"]')==1)
assert(count('"tip":[0,0,"not_foreign","own"]')==1)          -- C05: silent stage, construction text only
cityOwner=1

-- C04-1: each drop stage with coordinates.
local function stage(text,part)
    tipText=text
    tick(1)
    assert(count(part)==1,part)
end
stage("",'"tip":[0,0,"text_empty",""]')
stage("소유자: 로마(스털링)[NEWLINE]초원",'"tip":[0,0,"no_work",""]')
stage("소유자: 로마(스털링)[NEWLINE]캠퍼스 건설 중",'"tip":[0,0,"parse_fail","work"]')
stage("초원[NEWLINE]캠퍼스 (건설 중)",'"tip":[0,0,"parse_fail","owner"]')
stage("소유자: 로마(에든버러)[NEWLINE]캠퍼스 (건설 중)",'"tip":[0,0,"owner_mismatch","city_name"]')
stage("소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스 (건설 중)",'"tip":[0,0,"owner_mismatch","civ_name"]')
tipText=TEXT
tick(3)                                                      -- first poll starts the clock: 0.5 s
cursorId=1                                                   -- move before one second
tick(1)
-- C05 live: the tooltip still shows the previous tile's campus text over tile 1,
-- which has no district. It is rejected, never accepted at tile 1.
assert(count('"tip":[0,0,"dwell_short","lost:plot_mismatch@0.50"]')==1)
assert(count('"tip":[1,0,"plot_mismatch","none"]')==1)
tick(4)
assert(count('"tip":[1,0,"matched",""]')==0)
cursorId=0
tick(1)
tip=false
tick(1)
assert(count('"tip":[0,0,"dwell_short","lost:hidden@')==1)  -- tooltip vanished first
tip=true

-- C04-3: pantheon candidates only while the chooser is open, null with a reason.
assert(count('"ui":["PantheonChooser","/InGame/PantheonChooser"]')==1)
assert(reads==0)
panel=true
tick(1)
assert(reads==0)                                             -- open but cannot found yet
can=true
tick(2)
assert(count('"pantheon":[[1,"B1"]]')==1 and reads==2)
panel=false
tick(1)
assert(count('"pantheon":null,"why":"closed"')==1 and reads==2)
-- Control not found: no-chooser, then the chooser's own events.
chooserCtl=false
tick(1)
assert(count('"ui":["PantheonChooser","missing"]')==1)
LuaEvents.PantheonChooser_OpenReligion.fn()
tick(1)
assert(count('"ui":["PantheonChooser","event"]')==1 and count('"pantheon":[[1,"B1"]]')==2)
LuaEvents.PantheonChooser_CloseReligion.fn()
tick(1)
assert(count('"pantheon":null,"why":"closed"')==2)
chooserCtl=true
panel=true
LuaEvents.PantheonChooser_OpenReligion.fn()                 -- Open() always fires it
tick(1)
assert(count('"pantheon":[[1,"B1"]]')==3)
chosen=1                                                     -- confirmed; panel still sliding out
local before=reads
tick(2)
assert(reads==before and count('"pantheon":null,"why":"chosen"')==1)
assert(count('"pantheon_chosen":[1,"B1"]')==1)
tick(2)
assert(count('"pantheon_chosen"')==1 and count('"pantheon":null')==5)            -- cannot, closed, no_chooser, closed, chosen
assert(count('"pantheon":null,"why":"cannot"')==1 and count('"pantheon":null,"why":"no_chooser"')==1)

-- C05: the live 14~17 turn log had no update-driven line at all. Reload into a game where
-- SetUpdate frames never arrive; only GameCoreEventPublishComplete (no dt) and the clock run.
turn=5
chosen,can,panel,chooserCtl=-1,true,false,true
local hide={hidden=true,set=0}
ContextPtr.IsHidden=function() return hide.hidden end
ContextPtr.SetHide=function(_,v) hide.hidden=v hide.set=hide.set+1 end
local byIndex=0
Map.GetPlotByIndex=function(id) byIndex=byIndex+1 return {GetX=val(id%3),GetY=val(0)} end
cursorId,tipText,tip,owner,cityOwner,visible,imp,camp=0,TEXT,true,1,1,true,1,2
Events.LoadScreenClose.fn()
assert(count('"turn":5,"version":"C06.3"')==1)
assert(count('"turn":5,"ui":["context","hidden"]')==1 and count('"turn":5,"ui":["context","unhidden"]')==1)
assert(hide.set==1 and hide.hidden==false)
evtick(5)
assert(count('"turn":5,"ui":["update","event"]')==1)
assert(count('"turn":5,"ui":["update","frame"]')==0)
assert(count('"turn":5,"tip":[0,0,"matched",""]')==1 and byIndex>0)
assert(count('"turn":5,"work":[1,0,0,"캠퍼스",1,"site"]')==1)   -- science 1 without frames
assert(has(out[#out],'"hint":["로마","스털링","캠퍼스"]'))
-- Pantheon by the chooser's own events, still no frames.
assert(count('"turn":5,"ui":["PantheonChooser","/InGame/PantheonChooser"]')==1)
panel=true
LuaEvents.PantheonChooser_OpenReligion.fn()
assert(count('"turn":5,"pantheon":[[1,"B1"]]')==1)
-- Live order (C05 log, turn 16): open, close without choosing, reopen, then
-- ConfirmPantheon -> Close() event first, the founded pantheon after it.
LuaEvents.PantheonChooser_CloseReligion.fn()
assert(count('"turn":5,"pantheon":null,"why":"closed"')==1)
LuaEvents.PantheonChooser_OpenReligion.fn()
assert(count('"turn":5,"pantheon":[[1,"B1"]]')==2)
LuaEvents.PantheonChooser_CloseReligion.fn()
assert(count('"turn":5,"pantheon":null,"why":"closed"')==2)
chosen=2
Events.PantheonFounded.fn(0)
assert(count('"turn":5,"pantheon":null,"why":"chosen"')==1)  -- missing in the C05 live log
assert(count('"turn":5,"pantheon_chosen":[2,"B2"]')==1)
panel=false
evtick(2)
assert(count('"turn":5,"pantheon_chosen"')==1 and count('"turn":5,"pantheon":null')==3)
-- Camp and hut seen again after the reload; leaving sight is out only.
assert(count('"turn":5,"point":["seen","camp",1,0,"new"]')==1)
visible=false
Events.PlotVisibilityChanged.fn()
evtick(1)
assert(count('"turn":5,"point":["out","camp",1,0,""]')==1 and count('"turn":5,"point":["gone"')==0)

-- C06: revealed fog vs unexplored, stale text, owner by name. Everything below is out of sight.
turn=6
local revealed=false
PlayersVisibility[0].IsRevealed=function() return revealed end
visible,cursorId,tipText,tip=false,1,"초원",true             -- start on a plain tile
hiddenReads=0
Events.LocalPlayerTurnBegin.fn()
evtick(2)
cursorId,tipText=0,TEXT
evtick(6)                                                    -- unexplored: the game has no tooltip
assert(count('"turn":6,"tip"')==0 and count('"turn":6,"work"')==0)
revealed=true
evtick(6)                                                    -- revealed fog, same tile, same text
assert(count('"turn":6,"tip":[0,0,"fog_matched",""]')==1)
assert(count('"turn":6,"work":[1,0,0,"캠퍼스",1,"fog_tooltip"]')==1)
evtick(6)
assert(count('"turn":6,"work"')==1)                          -- once per turn, tile and text
-- Cursor moved by scrolling: tile 1 still shows tile 0's text -> stale, never accepted.
cursorId=1
evtick(6)
assert(count('"turn":6,"tip":[1,0,"fog_stale",""]')==1 and count('"turn":6,"work":[1,1,0')==0)
-- Mouse input rewrites the text for tile 1.
tipText="소유자: 로마(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]2[ICON_Science]과학"
evtick(6)
assert(count('"turn":6,"tip":[1,0,"fog_matched",""]')==1)
assert(count('"turn":6,"work":[1,1,0,"캠퍼스",2,"fog_tooltip"]')==1)
-- A civilization not met yet: no owner, no work.
cursorId=0
tipText="소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1[ICON_Science]과학"
evtick(6)
assert(count('"turn":6,"tip":[0,0,"fog_owner_unknown",""]')==1)
assert(count('"turn":6,"work"')==2)
-- Fog never reaches Map.GetPlot, hint or sites.
assert(hiddenReads==0)
assert(has(out[#out],'"hint":null') and has(out[#out],'"sites":[]'))
visible,revealed,tipText=true,true,TEXT

-- C06.1 (C06 live, turn 19): a completed campus has no "(건설 중)" text.
turn=7
local DONE="소유자: 로마(스털링)[NEWLINE]------------------[NEWLINE]캠퍼스[NEWLINE]2[ICON_Science]과학"
done=true
cursorId,tipText=1,"초원"
Events.LocalPlayerTurnBegin.fn()
evtick(2)
-- Visible: accepted as site_complete, kept out of hint, sites says complete.
cursorId,tipText=0,DONE
evtick(6)
assert(count('"turn":7,"tip":[0,0,"matched",""]')==1)
assert(count('"turn":7,"work":[1,0,0,"캠퍼스",2,"site_complete"]')==1)
assert(has(out[#out],'"hint":null') and has(out[#out],'"district","캠퍼스",true'))
-- Tooltip and tile disagree on completion: rejected both ways.
cursorId,tipText=1,"초원"
evtick(2)
cursorId,tipText=0,TEXT                                     -- construction text, completed tile
evtick(6)
assert(count('"turn":7,"tip":[0,0,"plot_mismatch","complete"]')==1)
done=false
cursorId,tipText=1,"초원"
evtick(2)
cursorId,tipText=0,DONE                                     -- completed text, tile under construction
evtick(6)
assert(count('"turn":7,"work":[1,0,0,"캠퍼스",2,"site_complete"]')==1)  -- no second line
assert(count('"turn":7,"tip":[0,0,"matched",""]')==1)
done=true
-- Two different names on one tooltip are not guessed.
cursorId,tipText=1,"초원"
evtick(2)
cursorId,tipText=0,"소유자: 로마(스털링)[NEWLINE]캠퍼스[NEWLINE]피라미드"
evtick(4)
assert(count('"turn":7,"tip":[0,0,"parse_fail","multi"]')==1)
-- City centre name is not a work label.
cursorId,tipText=1,"초원"
evtick(2)
cursorId,tipText=0,"소유자: 로마(스털링)[NEWLINE]도심"
evtick(4)
assert(count('"turn":7,"tip":[0,0,"no_work",""]')==1)
-- Revealed fog: completed campus -> fog_complete once; pillaged and plain text stay silent.
visible=false
hiddenReads=0
Events.PlotVisibilityChanged.fn()
cursorId,tipText=1,"초원"
evtick(2)
cursorId,tipText=0,DONE
evtick(6)
assert(count('"turn":7,"tip":[0,0,"fog_matched",""]')==1)
assert(count('"turn":7,"work":[1,0,0,"캠퍼스",2,"fog_complete"]')==1)
evtick(6)
assert(count('"turn":7,"work":[1,0,0,"캠퍼스",2,"fog_complete"]')==1)
cursorId,tipText=1,"소유자: 로마(스털링)[NEWLINE]캠퍼스 (약탈됨)"
evtick(6)
cursorId,tipText=0,"소유자: 로마(스털링)[NEWLINE]초원"
evtick(6)
assert(count('"turn":7,"tip":[1,0,"fog')==0 and count('"turn":7,"tip":[1,0,"parse_fail')==0)
assert(count('"turn":7,"tip":[0,0,"fog_stale')==0 and count('"turn":7,"work"')==2)
assert(hiddenReads==0 and has(out[#out],'"hint":null'))
visible,done,tipText=true,false,TEXT

-- C06.1 final review: per-turn dedupe, science 0/null, wonders, pillage, owner change,
-- and no city or plot reads on fogged tiles.
turn=8
local fogCity=0
local purchase=Cities.GetPlotPurchaseCity
Cities.GetPlotPurchaseCity=function(p) if not visible then fogCity=fogCity+1 end return purchase(p) end
local function away() cursorId,tipText=1,"초원" evtick(2) end
local function hover(text) cursorId,tipText=0,text evtick(6) end
local function sci(n) return "소유자: 로마(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]"..n.."[ICON_Science]과학" end
Events.LocalPlayerTurnBegin.fn()
away() hover(TEXT) away() hover(TEXT)                        -- same tile, same text, twice
assert(count('"turn":8,"work":[1,0,0,"캠퍼스",1,"site"]')==1)
away() hover(sci(3))                                         -- science changed in the same turn
assert(count('"turn":8,"work":[1,0,0,"캠퍼스",3,"site"]')==1)
away() hover(sci(0))
assert(count('"turn":8,"work":[1,0,0,"캠퍼스",0,"site"]')==1)       -- 0 is a number, not null
away() hover("소유자: 로마(스털링)[NEWLINE]캠퍼스 (건설 중)")
assert(count('"turn":8,"work":[1,0,0,"캠퍼스",null,"site"]')==1)    -- no science line
away() hover("소유자: 로마(스털링)[NEWLINE]캠퍼스[NEWLINE]2[ICON_Science]과학")
assert(count('"turn":8,"tip":[0,0,"plot_mismatch","complete"]')==1)
done=true
away() hover("소유자: 로마(스털링)[NEWLINE]캠퍼스[NEWLINE]2[ICON_Science]과학")
assert(count('"turn":8,"work":[1,0,0,"캠퍼스",2,"site_complete"]')==1)
-- Visible pillage: the name on its own line is not taken as complete.
away() hover("소유자: 로마(스털링)[NEWLINE]캠퍼스[NEWLINE](약탈됨)")
assert(count('"turn":8,"tip":[0,0,"parse_fail","pillaged"]')==1)
-- Wonder: label from GameInfo.Buildings, completion from IsWonderComplete.
wonder,done=4,false
away() hover("소유자: 로마(스털링)[NEWLINE]피라미드 (건설 중)")
assert(count('"turn":8,"work":[1,0,0,"피라미드",null,"site"]')==1)
assert(has(out[#out],'[1,0,0,"wonder","피라미드",false]'))
done=true
away() hover("소유자: 로마(스털링)[NEWLINE]피라미드")
assert(count('"turn":8,"work":[1,0,0,"피라미드",null,"site_complete"]')==1)
-- Fog: completed wonder, pillage silent, owner change by the tooltip name.
visible=false
hiddenReads=0
Events.PlotVisibilityChanged.fn()
away() hover("소유자: 로마(스털링)[NEWLINE]피라미드")
assert(count('"turn":8,"work":[1,0,0,"피라미드",null,"fog_complete"]')==1)
away() hover("소유자: 로마(스털링)[NEWLINE]캠퍼스[NEWLINE](약탈됨)")
assert(count('"turn":8,"tip":[0,0,"fog')==1)                 -- only the wonder's fog_matched
PlayerConfigurations[2]={GetCivilizationTypeName=val("SCOTLAND")}
GameInfo.Civilizations.SCOTLAND={Name="스코틀랜드"}
local diplomacy=Players[0].GetDiplomacy
Players[0].GetDiplomacy=val({HasMet=function(_,id) return id==1 or id==2 end})
away() hover("소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1[ICON_Science]과학")
assert(count('"turn":8,"work":[2,0,0,"캠퍼스",1,"fog_tooltip"]')==1)  -- captured: new owner, new line
away() hover("소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1[ICON_Science]과학")
assert(count('"turn":8,"work":[2,0,0')==1)
-- Two science lines are not guessed.
away() hover("소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1[ICON_Science]과학[NEWLINE]2[ICON_Science]과학")
assert(count('"turn":8,"work":[2,0,0,"캠퍼스",null,"fog_tooltip"]')==1)
-- One line with two yields ending in another yield: no science.
away() hover("소유자: 스코틀랜드(스털링)[NEWLINE]캠퍼스[NEWLINE]2 과학 1 문화")
assert(count('"turn":8,"work":[2,0,0,"캠퍼스",null,"fog_complete"]')==1)
Players[0].GetDiplomacy=diplomacy
assert(hiddenReads==0 and fogCity==0)
-- Next turn: the same observation is printed again, once.
turn=9
Events.LocalPlayerTurnBegin.fn()
away() hover("소유자: 로마(스털링)[NEWLINE]피라미드")
away() hover("소유자: 로마(스털링)[NEWLINE]피라미드")
assert(count('"turn":9,"work":[1,0,0,"피라미드",null,"fog_complete"]')==1)
assert(hiddenReads==0 and fogCity==0)
visible,done,wonder,tipText=true,false,-1,TEXT

-- C06.2 (C07 live, turn 23): camp found in revealed fog by its tooltip, never by a plot read.
turn=10
local CAMP="평원 (언덕)[NEWLINE]------------------[NEWLINE]야만인 전초기지[NEWLINE]2[ICON_Production]생산력[NEWLINE]1[ICON_Food]식량"
Events.LocalPlayerTurnBegin.fn()
visible,revealed=false,false
hiddenReads=0
Events.PlotVisibilityChanged.fn()
cursorId,tipText=1,"초원" evtick(2)
cursorId,tipText=0,CAMP evtick(4)                            -- unexplored: nothing
assert(count('"turn":10,"point":["seen","camp"')==0)
revealed=true
cursorId,tipText=1,"초원" evtick(2)
cursorId,tipText=0,CAMP evtick(2)
assert(count('"turn":10,"point":["seen","camp",0,0,"fog_tooltip"]')==1)
cursorId,tipText=1,"초원" evtick(2)
cursorId,tipText=0,CAMP evtick(2)
assert(count('"turn":10,"point":["seen","camp",0,0,"fog_tooltip"]')==1)  -- once while remembered
cursorId=1 evtick(2)                                         -- scrolled: tile 1 keeps tile 0's text
assert(count('"turn":10,"tip":[1,0,"fog_stale","point"]')==1 and count('"turn":10,"point":["seen","camp",1,0')==0)
assert(count('"turn":10,"point":["gone","hut",0,0,"fog_tooltip"]')==1)  -- the hut remembered there
assert(hiddenReads==0 and fogCity==0)
-- Seen again in sight: "back" when it is there, then normal tracking.
visible=true
camp,imp=2,-1
cursorId,tipText=1,"초원"
scan()
assert(count('"turn":10,"point":["back","camp",0,0,""]')==0)   -- tile 0 holds no camp in this fixture
assert(count('"turn":10,"point":["gone","camp",0,0,"on_return"]')==1)
visible,camp,imp=true,2,1
tipText=TEXT

-- C06.3 (C07.1 live, turn 17): GameInfo.Improvements read by key only (no row iteration),
-- a suffix after the camp name, and a near miss logged with the line.
turn=11
GameInfo.Improvements=setmetatable({},{__index={
    IMPROVEMENT_GOODY_HUT={ImprovementType="IMPROVEMENT_GOODY_HUT",Name="부족 마을"},
    IMPROVEMENT_BARBARIAN_CAMP={ImprovementType="IMPROVEMENT_BARBARIAN_CAMP",Name="야만인 전초기지"}}})
Events.LoadScreenClose.fn()
assert(count('"turn":11,"ui":["names",')==1 and count('"turn":11,"ui":["names",-1')==0)
assert(count('"turn":11,"version":"C06.3"')==1)
visible,revealed=false,true
hiddenReads=0
Events.PlotVisibilityChanged.fn()
cursorId,tipText=1,"초원" evtick(2)
cursorId,tipText=0,"평원[NEWLINE]  야만인 전초기지 (약탈됨)  [NEWLINE]1[ICON_Food]식량" evtick(2)
assert(count('"turn":11,"point":["seen","camp",0,0,"fog_tooltip"]')==1)
cursorId,tipText=1,"초원[NEWLINE]야만인의 땅" evtick(2)
assert(count('"turn":11,"tip":[1,0,"fog_point_miss","야만인의 땅"]')==1)
assert(count('"turn":11,"point":["seen"')==1)
cursorId,tipText=0,"평원" evtick(2)
cursorId,tipText=1,"초원[NEWLINE]야만인의 땅" evtick(2)
assert(count('"turn":11,"tip":[1,0,"fog_point_miss"')==1)    -- once per tile per turn
assert(hiddenReads==0 and fogCity==0)
visible,revealed=true,true
tipText=TEXT

-- C05 live: fog is logged only under a construction tooltip (no per-tile noise).
assert(count('"fog",""]')==0)

-- Every C03 line is valid single-line JSON for collector.py.
for _,v in ipairs(extra) do
    assert(not v:find("\n",1,true) and v:find('^VIC666C03|{"turn":%d+,'),v)
end
if os and os.getenv and os.getenv("VIC666_DEBUG") then
    for _,v in ipairs(extra) do output(v) end
end
output("C03 OK (C04·C05·C06 checks included, "..#extra.." C03 lines)")
