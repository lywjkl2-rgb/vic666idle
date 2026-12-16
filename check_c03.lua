-- From repository root: texlua check_c03.lua (or lua check_c03.lua)
local output=print
dofile("mock_scout.lua")
local function val(v) return function() return v end end
for _,name in ipairs({"UnitMoved","DiplomacyMeet","PlotVisibilityChanged",
    "GameCoreEventPublishComplete","ImprovementRemovedFromMap"}) do
    Events[name]={Add=function(fn) Events[name].fn=fn end}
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
local visible,owner,cityOwner,imp=true,1,1,1
local broken=false
GameInfo.Improvements={[1]={ImprovementType="IMPROVEMENT_GOODY_HUT"},
                       [2]={ImprovementType="IMPROVEMENT_BARBARIAN_CAMP"}}
local hiddenReads=0
PlayersVisibility[0].IsVisible=function(_,x) return visible and x<2 end
Map.GetPlot=function(x,y)
    if not visible or x>=2 then hiddenReads=hiddenReads+1 error("fog") end
    return {GetOwner=function() return owner end,GetX=val(x),GetY=val(y),GetIndex=val(x),
        GetImprovementType=function() if broken then error("fixture") end return x==0 and imp or 2 end,
        IsCity=val(false),GetDistrictID=val(-1),GetDistrictType=val(x==0 and 3 or -1)}
end
Cities.GetPlotPurchaseCity=val({GetOwner=function() return cityOwner end,GetName=val("스털링"),
    GetDistricts=val({IsComplete=val(false)})})
GameInfo.Districts[3].InternalOnly=0
UI={GetCursorPlotID=val(0)}
local panel,can,chosen,reads=false,false,-1,0
Players[0].GetReligion=val({GetPantheon=function() return chosen end,CanCreatePantheon=function() return can end})
Game.GetReligion=val({IsInSomePantheon=function(_,i) return i==2 end,
                       IsInSomeReligion=function(_,i) return i==3 end})
GameInfo.Beliefs=function()
    reads=reads+1
    local i=0
    return function()
        i=i+1
        if i<=4 then return {Index=i,Name="B"..i,BeliefClassType=i==4 and "OTHER" or "BELIEF_CLASS_PANTHEON"} end
    end
end
local tip=true
ContextPtr.LookUpControl=function(_,path)
    if path:match("PantheonChooser$") then return {IsHidden=function() return not panel end} end
    if path:match("TooltipMain$") then return {IsHidden=function() return not tip end} end
    if path:match("PlotDetails$") then
        return {GetText=val("소유자: 로마(스털링)[NEWLINE]캠퍼스 (건설 중)[NEWLINE]1 [ICON_SCIENCE]과학")}
    end
end
local function scan()
    Events.PlotVisibilityChanged.fn()
    Events.GameCoreEventPublishComplete.fn()
end
local function tick(n) for i=1,n do ContextPtr.fn(.25) end end
dofile("mod/VIC666Scout/UI/VIC666Scout.lua")
Events.LoadScreenClose.fn()
tick(3)
assert(has(out[#out],'"hint":null'))
tick(2)
assert(has(out[#out],'"hint":["로마","스털링","캠퍼스"]'))
assert(count('"캠퍼스",1,"site"')==1)
tip=false
tick(1)
assert(has(out[#out],'"hint":null'))
tip=true
tick(5)
visible=false
imp=-1
scan()
tick(6)
assert(has(out[#out],'"points":[]') and has(out[#out],'"hint":null'))
assert(count('"gone"')==0 and hiddenReads==0)
visible=true
broken=true
scan()
assert(has(out[#out],'"district","캠퍼스",false') and count('"gone"')==0)
broken=false
imp=999
scan()
assert(count('"gone"')==0)
imp=-1
Events.ImprovementRemovedFromMap.fn()
Events.GameCoreEventPublishComplete.fn()
scan()
assert(count('"gone","hut"')==1 and count('"seen","camp"')==1)
owner=0
scan()
tick(6)
assert(has(out[#out],'"lands":[]') and has(out[#out],'"sites":[]') and has(out[#out],'"hint":null'))
owner=1
cityOwner=0
scan()
tick(6)
assert(has(out[#out],'"sites":[]') and has(out[#out],'"hint":null'))
assert(reads==0)
panel=true
tick(1)
assert(reads==0)
can=true
tick(2)
assert(count('"pantheon":[[1,"B1"]]')==1 and reads==2)
chosen=1
tick(2)
assert(reads==2 and count('"pantheon":null')==1)
output("C03 OK")
