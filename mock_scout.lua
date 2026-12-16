-- Synthetic fixture. Run in a clean Lua 5.1 VM before the companion.
local function val(v) return function() return v end end
local function event() local t={} t.Add=function(fn) t.fn=fn end return t end
Events={LoadScreenClose=event(),LocalPlayerTurnBegin=event(),UnitMoveComplete=event()}
ContextPtr={SetUpdate=function(self,fn) self.fn=fn end}
GameConfiguration={IsHotseat=val(false),IsAnyMultiplayer=val(false)}
GameCapabilities={HasCapability=val(false)}
turn=4
Game={GetLocalPlayer=val(0),GetCurrentGameTurn=function() return turn end}
Players={[0]={IsTurnActive=val(true),GetDiplomacy=val({HasMet=function(_,id) return id==1 end})}}
PlayerManager={GetAliveMajors=val({{GetID=val(1)},{GetID=val(2)}}),GetAliveMinors=val({})}
PlayerConfigurations=setmetatable({[1]={GetCivilizationTypeName=val("ROME")}},
 {__index=function() error("unmet identity") end})
GameInfo={Civilizations={ROME={Name="로마"}},Buildings={[4]={Name="피라미드"}},Districts={[3]={Name="캠퍼스"}}}
Locale={Lookup=function(n) return n end}
hidden=99
PlayersVisibility={[0]={IsVisible=function(_,x) return x<2 end,IsRevealed=val(true)}}
Cities={GetPlotPurchaseCity=val({GetDistricts=val({IsComplete=val(false)})})}
Map={GetGridSize=val(3)}
Map.GetGridSize=function() return 3,1 end
Map.GetPlot=function(x,y)
 assert(x<2,"hidden tile accessed")
 return {GetOwner=val(1),GetX=val(x),GetY=val(y),GetIndex=val(x),GetDistrictID=val(3),
 IsCity=val(false),GetWonderType=val(x==0 and 4 or -1),GetDistrictType=val(3),IsWonderComplete=val(false)}
end
out={}
function print(s,err) if err then error(err) end if s:find("VIC666S|",1,true) then table.insert(out,s) end end
