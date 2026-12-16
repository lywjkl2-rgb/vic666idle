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

local reported, remembered = {}, {}
local function note(code)
    if not reported[code] then
        reported[code]=true
        print("VIC666 Scout tip "..code)
    end
end

-- Unknown reads and fog never clear a remembered observation.
local function point(p,me,points,changes)
    if not p.GetImprovementType then return end
    local i=p:GetImprovementType()
    if type(i)~="number" or i < -1 then return end
    local row=i>=0 and GameInfo.Improvements[i]
    if i>=0 and (not row or not row.ImprovementType) then return end
    local k
    if row and row.ImprovementType=="IMPROVEMENT_GOODY_HUT" then k="hut"
    elseif row and row.ImprovementType=="IMPROVEMENT_BARBARIAN_CAMP" then k="camp" end
    local x,y=p:GetX(),p:GetY()
    local key=x..","..y
    if k then
        local ok,d=pcall(distance,me,x,y,k)
        table.insert(points,string.format('[%d,%d,"%s",%d]',x,y,k,ok and d or -1))
    end
    if remembered[key]~=k then
        table.insert(changes,{key=key,old=remembered[key],new=k})
    end
end

local function publishChanges(turn,changes)
    for _,c in ipairs(changes) do
        for _,action in ipairs({"gone","seen"}) do
            local kind=c.new
            if action=="gone" then kind=c.old end
            if kind then
                print(string.format('VIC666C03|{"turn":%d,"point":["%s","%s",%s]}',
                    turn,action,kind,c.key))
            end
        end
        remembered[c.key]=c.new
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
    if city and city.GetOwner and city:GetOwner()~=owner then
        note("owner-mismatch")
        return
    end
    local cn=city and city.GetName and quote(city:GetName()) or '""'
    local center=p:IsCity()
    local key=tostring(owner)..":"..cn
    if center or not lands[key] then
        lands[key]=string.format('[%d,%s,%s,%d,%d,%s]',owner,name,cn,p:GetX(),p:GetY(),tostring(center))
    end
    local w = p.GetWonderType and p:GetWonderType()
    local d = p.GetDistrictType and p:GetDistrictType()
    local row, kind, complete
    if w and w >= 0 then
        row = GameInfo.Buildings[w]
        kind = "wonder"
        complete = p:IsWonderComplete()
    elseif d and d >= 0 and not center then
        row = GameInfo.Districts[d]
        if not row or row.InternalOnly==true or row.InternalOnly==1 then return end
        if not city then note("no-city") return end
        kind = "district"
        local ds=city:GetDistricts()
        if not ds or (ds.IsPillaged and ds:IsPillaged(d,p:GetIndex())) then return end
        complete = ds:IsComplete(d,p:GetIndex())
    end
    if not row then return end
    if type(complete) ~= "boolean" then note("unknown-completion") return end
    local label = quote(row.Name)
    if not label then return nil end
    return string.format('[%d,%d,%d,"%s",%s,%s]',owner,p:GetX(),p:GetY(),kind,label,tostring(complete))
end

local hint, candidate, held = "null", nil, 0
local lastPantheon, lastDetail, lastCursor
local function lookup(path)
    local ok,control=pcall(function() return ContextPtr:LookUpControl(path) end)
    if ok then return control end
end

local function cursor(me)
    local id=UI and UI.GetCursorPlotID and UI.GetCursorPlotID()
    local width,height=Map.GetGridSize()
    if type(id)~="number" or id<0 or id>=width*height then note("cursor") return end
    local x,y=id%width,math.floor(id/width)
    if not PlayersVisibility[me]:IsVisible(x,y) then note("fog") return end
    local plot=Map.GetPlot(x,y)
    local owner=plot:GetOwner()
    if not owner or owner<0 or owner==me or excluded(owner) then return end
    return plot,owner
end

local function readTip(me)
    local plot,owner=cursor(me)
    if not plot then return end
    local root,ctl
    for _,base in ipairs({"/InGame/PlotToolTip/","../PlotToolTip/"}) do
        root=lookup(base.."TooltipMain")
        if root then
            if root:IsHidden()~=false then note("hidden") return end
            ctl=lookup(base.."PlotDetails") or lookup(base.."TooltipMain/InfoStack/PlotDetails")
            if ctl then break end
        end
    end
    if not ctl then note("missing") return end
    local text=ctl:GetText()
    if not text or text=="" then return end
    note("text")
    text=text:gsub("%[NEWLINE%]","\n"):gsub("\r","\n"):gsub("%[[^%]]+%]",""):gsub("﻿",""):gsub(" "," ")
    local work=text:match("\n[ \t]*([^\n]-)%s*%(건설%s*중%s*%)")
    if not work then return end
    local civ,city=text:match("소유자%s*:%s*([^%(\n]-)%s*%(%s*([^%)\n]-)%s*%)")
    local a,b,c=quote(civ),quote(city),quote(work)
    if not (a and b and c) then note("format") return end
    local owning=Cities.GetPlotPurchaseCity(plot)
    if not owning or (owning.GetOwner and owning:GetOwner()~=owner)
        or quote(owning:GetName())~=b or publicName(PlayerConfigurations[owner])~=a then
        note("owner-mismatch")
        return
    end
    local science
    for line in text:gmatch("[^\n]+") do
        local n=line:match("^%s*%+?([%d%.]+)%s*과학%s*$") or line:match("^%s*과학%s*:?%s*%+?([%d%.]+)%s*$")
        if n then
            if science then science=nil break end
            science=n
        end
    end
    return {value="["..a..","..b..","..c.."]", id=plot:GetIndex(),owner=owner,
        label=c,science=tonumber(science)}
end

-- Revalidate even on immediate event scans between UI polls.
local function sampleTip(me,dt)
    local ok,t=pcall(readTip,me)
    if not ok then note("error") t=nil end
    if not t or not candidate or candidate.id~=t.id or candidate.owner~=t.owner
        or candidate.value~=t.value or candidate.science~=t.science then
        held=0
    else
        held=held+dt
    end
    candidate=t
    if t and held>=1 then note("matched") return t.value end
    return "null"
end

local function gameTurn()
    local turn=Game.GetCurrentGameTurn()
    if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
        turn=turn-GameConfiguration.GetStartTurn()+1
    end
    return turn
end

local function pantheon(me)
    local panel=lookup("/InGame/PantheonChooser") or lookup("../PantheonChooser")
    if not panel then note("no-chooser") return "null" end
    if panel:IsHidden()~=false then return "null" end
    local religion=Players[me]:GetReligion()
    if religion:GetPantheon()>=0 or religion:CanCreatePantheon()~=true then return "null" end
    local world=Game.GetReligion()
    local choices={}
    for row in GameInfo.Beliefs() do
        local i=row.Index
        if row.BeliefClassType=="BELIEF_CLASS_PANTHEON"
            and world:IsInSomePantheon(i)==false and world:IsInSomeReligion(i)==false then
            local name=quote(row.Name)
            if name then table.insert(choices,string.format('[%d,%s]',i,name)) end
        end
    end
    table.sort(choices)
    return "["..table.concat(choices,",").."]"
end

local function pollPantheon(me)
    local ok,value=pcall(pantheon,me)
    if not ok then note("pantheon-error") value="null" end
    if value~=lastPantheon then
        if lastPantheon or value~="null" then
            print('VIC666C03|{"turn":'..gameTurn()..',"pantheon":'..value..'}')
        end
        lastPantheon=value
    end
end

local function scan()
    if GameConfiguration.IsHotseat() or GameConfiguration.IsAnyMultiplayer() then return end
    local me = Game.GetLocalPlayer()
    if me < 0 or not Players[me] or not Players[me]:IsTurnActive() then return end
    local vis = PlayersVisibility[me]
    local dip = Players[me]:GetDiplomacy()
    if not vis or not dip then return end
    local turn=gameTurn()
    hint=sampleTip(me,0)
    local changes={}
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
                local good=pcall(point,plot,me,points,changes)
                local ok,item=pcall(site,plot,known,me,lands)
                if not good or not ok then
                    print("VIC666 Scout tile error",x,y)
                end
                if ok and item then table.insert(sites,item) end
                if hint~="null" and plot:GetIndex()==candidate.id then
                    local status="tooltip-only"
                    if ok and item then
                        status=item:find(","..candidate.label..",false]",1,true) and "site" or "conflict"
                    end
                    note(status)
                    local detail=string.format('VIC666C03|{"turn":%d,"work":[%d,%d,%d,%s,%s,"%s"]}',
                        turn,candidate.owner,x,y,candidate.label,tostring(candidate.science or "null"),status)
                    if detail~=lastDetail then print(detail) lastDetail=detail end
                end
            elseif vis:IsRevealed(x,y) then
                revealed = revealed + 1
            end
        end
    end
    if hint=="null" then lastDetail=nil end
    publishChanges(turn,changes)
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
            local me=Game.GetLocalPlayer()
            local value=sampleTip(me,math.min(elapsed,0.35))
            elapsed=0
            pollPantheon(me)
            if value~=hint or (value~="null" and candidate.id~=lastCursor) then pending=true end
            lastCursor=candidate and candidate.id
        end
    end
    if pending then refresh() end
end
local function beginTurn()
    reported,candidate,held,hint,elapsed,lastDetail,lastCursor={},nil,0,"null",0,nil,nil
    refresh()
end
Events.LoadScreenClose.Add(function()
    remembered,last,lastPantheon={},nil,nil
    beginTurn()
end)
Events.LocalPlayerTurnBegin.Add(beginTurn)
for _,name in ipairs({"ImprovementAddedToMap","ImprovementRemovedFromMap","DistrictAddedToMap"}) do
    if Events[name] then Events[name].Add(dirty) end
end
Events.UnitMoveComplete.Add(queue)
Events.UnitMoved.Add(queue)
Events.DiplomacyMeet.Add(met)
Events.PlotVisibilityChanged.Add(dirty)
Events.GameCoreEventPublishComplete.Add(function() update() end)
ContextPtr:SetUpdate(update)
print("VIC666 Scout ready C03")
