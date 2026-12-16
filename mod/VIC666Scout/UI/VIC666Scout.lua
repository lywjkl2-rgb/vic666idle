-- Proposed read-only companion. Only visibility flags are read before IsVisible.
local last = nil
local function quote(name)
    if not name then return nil end
    local s = Locale.Lookup(name)
    if not s or #s == 0 or #s > 180 or s:find('[%z\1-\31"\\]') then return nil end
    return '"' .. s .. '"'
end

local function publicName(cfg)
    if not cfg then return nil end
    if cfg.GetCivilizationShortDescription then
        local ok, label = pcall(function() return quote(cfg:GetCivilizationShortDescription()) end)
        if ok and label then return label end
    end
    local row = GameInfo.Civilizations[cfg:GetCivilizationTypeName()]
    return row and quote(row.Name)
end

local function excluded(id)
    local pl = Players[id]
    if pl and ((pl.IsFreeCities and pl:IsFreeCities()) or (pl.IsBarbarian and pl:IsBarbarian())) then return true end
    local cfg = PlayerConfigurations[id]
    local typ = cfg and cfg.GetCivilizationTypeName and cfg:GetCivilizationTypeName()
    return typ == "CIVILIZATION_FREE_CITIES" or typ == "CIVILIZATION_BARBARIAN"
end

local function distance(me,x,y,kind)
    local best = -1
    local actors
    if kind=="camp" then actors=Players[me]:GetCities() else actors=Players[me]:GetUnits() end
    for _,actor in actors:Members() do
        local d=Map.GetPlotDistance(x,y,actor:GetX(),actor:GetY())
        if d>=0 and (best<0 or d<best) then best=d end
    end
    return best
end

local function point(p,me,points)
    if not p.GetImprovementType then return end
    local i=p:GetImprovementType()
    local row=i and i>=0 and GameInfo.Improvements[i]
    if not row then return end
    local k
    if row.ImprovementType=="IMPROVEMENT_GOODY_HUT" then k="hut"
    elseif row.ImprovementType=="IMPROVEMENT_BARBARIAN_CAMP" then k="camp" end
    if k then
        local x,y=p:GetX(),p:GetY()
        local ok,d=pcall(distance,me,x,y,k)
        table.insert(points,string.format('[%d,%d,"%s",%d]',x,y,k,ok and d or -1))
    end
end

-- Read the same owner and city labels as PlotToolTip on a visible plot.
-- Never use the owning city's coordinates for a border observation.
local function site(p, known, me, lands)
    local owner = p:GetOwner()
    if not owner or owner<0 or owner==me or excluded(owner) then return end
    local name=known[owner] or publicName(PlayerConfigurations[owner])
    if not name then return end
    local city=Cities.GetPlotPurchaseCity(p)
    local cn=city and city.GetName and quote(city:GetName()) or '""'
    local center=p:IsCity()
    local key=tostring(owner)..":"..cn
    if center or not lands[key] then
        lands[key]=string.format('[%d,%s,%s,%d,%d,%s]',owner,name,cn,p:GetX(),p:GetY(),tostring(center))
    end
    local w, d = p:GetWonderType(), p:GetDistrictType()
    local row, kind, complete
    if w and w >= 0 then
        row = GameInfo.Buildings[w]
        kind = "wonder"
        complete = p:IsWonderComplete()
    elseif d and d >= 0 and p:GetDistrictID() ~= -1 and not center then
        row = GameInfo.Districts[d]
        if not row or row.InternalOnly then return nil end
        if not city then return nil end
        kind = "district"
        local ds=city:GetDistricts()
        if not ds or (ds.IsPillaged and ds:IsPillaged(d,p:GetIndex())) then return end
        complete = ds:IsComplete(d,p:GetIndex())
    end
    if not row or type(complete) ~= "boolean" then return nil end
    local label = quote(row.Name)
    if not label then return nil end
    return string.format('[%d,%d,%d,"%s",%s,%s]',owner,p:GetX(),p:GetY(),kind,label,tostring(complete))
end

-- For fogged tiles only consume text already shown by the Korean UI.
-- No plot data, mouse position or full tooltip is logged.
local hint = "null"
local reported={}
local function note(code)
    if not reported[code] then
        reported[code]=true
        print("VIC666 Scout tip "..code)
    end
end

local function lookup(path)
    local ok,control=pcall(function() return ContextPtr:LookUpControl(path) end)
    if ok then return control end
end

local function readTip()
    local root,ctl
    for _,base in ipairs({"/InGame/PlotToolTip/","../PlotToolTip/"}) do
        root=lookup(base.."TooltipMain")
        if root then
            if root:IsHidden() then return "null" end
            ctl=lookup(base.."PlotDetails") or lookup(base.."TooltipMain/InfoStack/PlotDetails")
            if ctl then break end
        end
    end
    if not ctl then note("missing") return "null" end
    local text=ctl:GetText()
    if not text or text=="" then return "null" end
    note("text")
    text=text:gsub("%[NEWLINE%]","\n"):gsub("\r","\n"):gsub("%[[^%]]+%]",""):gsub("﻿",""):gsub(" "," ")
    local work=text:match("\n[ \t]*([^\n]-)%s*%(건설%s*중%s*%)")
    if not work then return "null" end
    local civ,city=text:match("소유자%s*:%s*([^%(\n]-)%s*%(%s*([^%)\n]-)%s*%)")
    local a,b,c=quote(civ),quote(city),quote(work)
    if a and b and c then
        note("matched")
        return "["..a..","..b..","..c.."]"
    end
    note("format")
    return "null"
end

local function scan()
    if GameConfiguration.IsHotseat() or GameConfiguration.IsAnyMultiplayer() then return end
    local me = Game.GetLocalPlayer()
    if me < 0 or not Players[me] or not Players[me]:IsTurnActive() then return end
    local vis = PlayersVisibility[me]
    local dip = Players[me]:GetDiplomacy()
    if not vis or not dip then return end
    local turn = Game.GetCurrentGameTurn()
    if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
        turn = turn - GameConfiguration.GetStartTurn() + 1
    end
    local contacts, known, sites, lands, points = {}, {}, {}, {}, {}
    local function add(group, kind)
        for _, player in ipairs(group) do
            local id = player:GetID()
            if id ~= me and dip:HasMet(id) and not excluded(id) then
                local ok, label = pcall(publicName,PlayerConfigurations[id])
                if ok and label then
                    known[id] = label
                    table.insert(contacts,string.format('[%d,"%s",%s]',id,kind,label))
                else
                    print("VIC666 Scout missing public name",turn,kind,id)
                end
            end
        end
    end
    add(PlayerManager.GetAliveMajors(),"major")
    add(PlayerManager.GetAliveMinors(),"minor")
    table.sort(contacts)
    local width,height = Map.GetGridSize()
    local visible,revealed = 0,0
    for y=0,height-1 do
        for x=0,width-1 do
            if vis:IsVisible(x,y) then
                visible = visible + 1
                revealed = revealed + 1
                local plot=Map.GetPlot(x,y)
                local good=pcall(point,plot,me,points)
                local ok,item=pcall(site,plot,known,me,lands)
                if not good or not ok then
                    print("VIC666 Scout tile error",x,y)
                elseif item then table.insert(sites,item) end
            elseif vis:IsRevealed(x,y) then
                revealed = revealed + 1
            end
        end
    end
    local rows={}
    for _,v in pairs(lands) do table.insert(rows,v) end
    table.sort(rows)
    local line = string.format('VIC666S|{"v":2,"turn":%d,"visible":%d,"revealed":%d,"contacts":[%s],"sites":[%s],"lands":[%s],"points":[%s],"hint":%s}',
        turn,visible,revealed,table.concat(contacts,","),table.concat(sites,","),table.concat(rows,","),table.concat(points,","),hint)
    if line ~= last then print(line) last = line end
end

local pending = false
local function refresh()
    pending = false
    local ok, err = pcall(scan)
    if not ok then print("VIC666 Scout scan failed",tostring(err)) end
end
local function queue(player)
    if player == Game.GetLocalPlayer() then pending = true end
end
local function dirty()
    pending = true
end
local function met(a,b)
    local me = Game.GetLocalPlayer()
    if me >= 0 and (a == me or b == me) then
        refresh()
        dirty()
    end
end
local elapsed=0
local function update(dt)
    if type(dt)=="number" and not GameConfiguration.IsHotseat() and not GameConfiguration.IsAnyMultiplayer()
        and Players[Game.GetLocalPlayer()] and Players[Game.GetLocalPlayer()]:IsTurnActive() then
        elapsed=elapsed+dt
        if elapsed>=0.25 then
            elapsed=0
            local ok,value=pcall(readTip)
            if not ok then note("error") value="null" end
            if value~=hint then
                hint=value
                if value~="null" then pending=true end
            end
        end
    end
    if pending then refresh() end
end
Events.LoadScreenClose.Add(refresh)
Events.LocalPlayerTurnBegin.Add(function() hint="null" refresh() end)
Events.UnitMoveComplete.Add(queue)
Events.UnitMoved.Add(queue)
Events.DiplomacyMeet.Add(met)
Events.PlotVisibilityChanged.Add(dirty)
Events.GameCoreEventPublishComplete.Add(function() update() end)
ContextPtr:SetUpdate(update)
print("VIC666 Scout ready T03.3")
