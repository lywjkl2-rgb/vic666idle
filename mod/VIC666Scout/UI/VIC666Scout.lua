-- Proposed read-only companion. For plots not IsVisible, only visibility flags and the on-screen
-- tooltip text are read; Map.GetPlot is never called on them.
-- C04: tooltip stages with coordinates, point sight exit/return, pantheon UI checks.
-- C05: poll without a frame tick (event + clock), cursor plot by index, silent tooltip stages,
--      pantheon read on the chooser's own events.
-- C05.1 (C05 live): tooltip label must match the visible tile, pantheon reason changes are
--      logged (closed -> chosen), fog logged only under construction text.
-- C06: revealed fog (IsRevealed, not IsVisible) construction tooltips are read from the on-screen
--      text only and printed as work status "fog_tooltip"; unexplored plots have no tooltip.
-- C06.1 (C06 live, turn 19): a completed district has no "(건설 중)" text, so the fogged
--      Stirling campus printed nothing. Completed district and wonder names are matched against
--      GameInfo and printed as "fog_complete" / "site_complete"; hint stays construction only.
--      Final review: any "약탈" text rejects the tooltip; every work line (fog or sight) is
--      printed once per turn per exact array.
-- C06.2 (C07 live, turn 23): a barbarian camp seen only while a unit moved was found later in
--      revealed fog, and nothing was logged. A hut or camp named on a revealed-fog tooltip is
--      logged once as point "seen" with detail "fog_tooltip" (text only, no plot read).
-- C06.3 (C07.1 live, turn 17): the camp under the cursor in revealed fog still gave no line.
--      Hut and camp names now come from direct GameInfo lookups (row iteration is only the
--      fallback, and each() accepts userdata tables), a tooltip line may carry a suffix after
--      the name, and the name counts are printed once at load: "ui":["names",work,point].
--      A revealed-fog tooltip that mentions a barbarian or village but matches no name is
--      logged once per tile per turn as tip "fog_point_miss" with the line, for the next live test.
local VERSION = "C06.3"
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

local function gameTurn()
    local turn=Game.GetCurrentGameTurn()
    if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
        turn=turn-GameConfiguration.GetStartTurn()+1
    end
    return turn
end

-- One VIC666C03 line. body is the JSON members after "turn".
local function event(body)
    print('VIC666C03|{"turn":'..gameTurn()..','..body..'}')
end

-- reported/tipSeen reset every turn; remembered/inSight/uiSeen reset on load.
local reported, remembered, inSight, tipSeen, uiSeen = {}, {}, {}, {}, {}
local function note(code)
    if not reported[code] then
        reported[code]=true
        print("VIC666 Scout tip "..code)
    end
end

-- Which UI path answered, once per load and per result.
local function uiPath(name,where)
    local key=name..":"..where
    if not uiSeen[key] then
        uiSeen[key]=true
        event(string.format('"ui":["%s","%s"]',name,where))
    end
end

-- Returns true only for a definite read. Unknown reads never change memory.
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
    return true
end

-- point: [action, kind, x, y, detail]
--   seen  kind first read on a visible tile                  detail "new"
--   gone  remembered kind absent on a visible tile, once     detail "in_sight" | "on_return"
--   out   remembered tile left current sight, kept in memory detail ""
--   back  remembered tile visible again, same kind read      detail ""
-- visibleNow[key] is "read" (definite read), "unread" (visible, read failed) or nil (not visible).
local function publishChanges(turn,changes,visibleNow)
    local function emit(action,kind,key,detail)
        print(string.format('VIC666C03|{"turn":%d,"point":["%s","%s",%s,"%s"]}',turn,action,kind,key,detail))
    end
    local changed={}
    for _,c in ipairs(changes) do
        changed[c.key]=true
        if c.old then emit("gone",c.old,c.key,inSight[c.key]==true and "in_sight" or "on_return") end
        if c.new then emit("seen",c.new,c.key,"new") end
        remembered[c.key]=c.new
        inSight[c.key]=c.new and true or nil
    end
    local keys={}
    for key in pairs(remembered) do
        if not changed[key] then table.insert(keys,key) end
    end
    table.sort(keys)
    for _,key in ipairs(keys) do
        local state=visibleNow[key]
        if state=="read" then
            if inSight[key]==false then emit("back",remembered[key],key,"") end
            inSight[key]=true
        elseif state==nil and inSight[key]~=false then
            emit("out",remembered[key],key,"")
            inSight[key]=false
        end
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
local lastPantheon, lastChosen, chooserEvent, lastCursor
local function lookup(path)
    local ok,control=pcall(function() return ContextPtr:LookUpControl(path) end)
    if ok then return control end
end

-- Tooltip stage log: tip [x, y, stage, detail]. Once per turn per tile, stage and detail.
-- suffix is printed but not part of the once-per-turn key.
local tipStage = "none"
local function tipLog(x,y,stage,detail,suffix)
    tipStage=stage
    detail=detail or ""
    local key=x..","..y..","..stage..","..detail
    if tipSeen[key] then return end
    tipSeen[key]=true
    event(string.format('"tip":[%d,%d,"%s","%s"]',x,y,stage,detail..(suffix or "")))
end

-- Same contexts the game uses: /InGame/<LuaContext>/<control>, containers skipped.
local function tooltip()
    for _,base in ipairs({"/InGame/PlotToolTip/","../PlotToolTip/"}) do
        local root=lookup(base.."TooltipMain")
        if root then
            local ctl=lookup(base.."PlotDetails") or lookup(base.."TooltipMain/InfoStack/PlotDetails")
            if ctl then
                uiPath("PlotToolTip",base)
                return root,ctl
            end
        end
    end
    uiPath("PlotToolTip","missing")
end

local function normalize(text)
    return (text:gsub("%[NEWLINE%]","\n"):gsub("\r","\n"):gsub("%[[^%]]+%]","")
        :gsub("\239\187\191",""):gsub("\194\160"," "))
end

-- C06.1: names the tooltip prints for a completed district or wonder, from GameInfo.
-- City centres and internal-only districts are left out.
local workNames
local function each(t,fn)
    -- C06.3: GameInfo tables may be userdata with a __call iterator.
    if type(t)~="table" and type(t)~="userdata" then return end
    local ok,it=pcall(function() return t() end)
    if ok and type(it)=="function" then
        for row in it do fn(row) end
    else
        if type(t)~="table" then return end
        for _,row in pairs(t) do if type(row)=="table" then fn(row) end end
    end
end
local function names()
    if workNames then return workNames end
    workNames={}
    local function add(row)
        local ok,s=pcall(Locale.Lookup,row.Name)
        if ok and type(s)=="string" and #s>0 then workNames[s]=true end
    end
    each(GameInfo.Districts,function(row)
        if row.DistrictType~="DISTRICT_CITY_CENTER" and row.InternalOnly~=true and row.InternalOnly~=1 then add(row) end
    end)
    each(GameInfo.Buildings,function(row)
        if row.IsWonder==true or row.IsWonder==1 then add(row) end
    end)
    return workNames
end

-- Work label and completion from normalized tooltip text; no logging.
-- "<name> (건설 중)" -> false; a line that is exactly a district or wonder name -> true.
-- Pillaged text anywhere -> nil,nil,"pillaged" (the name may sit on its own line).
-- Two different names -> nil,nil,"multi".
local function extractWork(text)
    if text:find("약탈",1,true) then return nil,nil,"pillaged" end
    local work=text:match("\n[ \t]*([^\n]-)%s*%(건설%s*중%s*%)")
    if work then return work,false end
    local set,found=names(),nil
    for line in text:gmatch("[^\n]+") do
        local s=line:match("^%s*(.-)%s*$")
        if set[s] then
            if found and found~=s then return nil,nil,"multi" end
            found=s
        end
    end
    if found then return found,true end
end

-- Work text -> quoted civ, city, label, science (number or nil) and completion.
-- Logs the parse stage and returns nil when the text names no district or wonder.
local function parseTip(text,x,y)
    local work,complete,bad=extractWork(text)
    if not work then
        if bad then tipLog(x,y,"parse_fail",bad)
        elseif text:find("건설",1,true) then tipLog(x,y,"parse_fail","work")
        else tipLog(x,y,"no_work","") end
        return
    end
    local civ,city=text:match("소유자%s*:%s*([^%(\n]-)%s*%(%s*([^%)\n]-)%s*%)")
    local a,b,c=quote(civ),quote(city),quote(work)
    if not (a and b and c) then
        note("format")
        tipLog(x,y,"parse_fail",(a and b) and "label" or "owner")
        return
    end
    -- Yield lines are "<n><icon><name>"; the icon may survive as a glyph.
    local science
    for line in text:gmatch("[^\n]+") do
        local n=line:match("^%s*%+?(%d+%.?%d*)[^%d\n]-과학%s*$") or line:match("^%s*과학%s*:?%s*%+?(%d+%.?%d*)%s*$")
        if n then
            if science then science=nil break end
            science=n
        end
    end
    return a,b,c,tonumber(science),complete
end

-- C06: owner id from the tooltip's civilization name, among players already met.
-- Returns me for my own name, nil when unknown or ambiguous. No plot state is read.
local function ownerByName(me,name)
    local ok,mine=pcall(function() return publicName(PlayerConfigurations[me]) end)
    if ok and mine==name then return me end
    local dip=Players[me]:GetDiplomacy()
    local found
    for _,group in ipairs({PlayerManager.GetAliveMajors(),PlayerManager.GetAliveMinors()}) do
        for _,player in ipairs(group) do
            local id=player:GetID()
            if id~=me and dip:HasMet(id) and not excluded(id) then
                local good,label=pcall(function() return publicName(PlayerConfigurations[id]) end)
                if good and label==name then
                    if found and found~=id then return nil end
                    found=id
                end
            end
        end
    end
    return found
end

-- The game rewrites the tooltip text only on mouse input (PlotToolTip.RealizeNewPlotTooltipMouse);
-- a cursor tile changed by scrolling keeps the previous tile's text. prevText is the last text
-- sampled on a different tile.
local tipCursor, lastText, prevText

-- Stages, in order: unexplored (no tooltip), fog (no construction text), fog_stale,
-- missing, text_empty, no_work, parse_fail, not_foreign, owner_mismatch / fog_owner_unknown,
-- plot_mismatch, then sampleTip adds dwell_short, matched or fog_matched.
-- Fogged plots: only IsVisible/IsRevealed and the on-screen tooltip text are read.
-- C06.2: hut/camp names as the tooltip prints them, from GameInfo.Improvements.
local pointNames
local POINT_TYPES={IMPROVEMENT_GOODY_HUT="hut",IMPROVEMENT_BARBARIAN_CAMP="camp"}
local function addPointName(row,k)
    if type(row)~="table" and type(row)~="userdata" then return end
    local ok,s=pcall(function() return Locale.Lookup(row.Name) end)
    if ok and type(s)=="string" and #s>0 then pointNames[s]=k end
end
local function points()
    if pointNames then return pointNames end
    pointNames={}
    for t,k in pairs(POINT_TYPES) do
        local ok,row=pcall(function() return GameInfo.Improvements[t] end)
        if ok then addPointName(row,k) end
    end
    each(GameInfo.Improvements,function(row)
        local k=POINT_TYPES[row.ImprovementType]
        if k then addPointName(row,k) end
    end)
    return pointNames
end
local function count(t)
    local n=0
    for _ in pairs(t) do n=n+1 end
    return n
end
-- A line is the name alone, or the name and a suffix after a space or bracket.
-- Trim with explicit ASCII blanks: in the game %s may also match bytes inside Korean UTF-8.
local function pointKind(line)
    line=line:gsub("^[ \t]+",""):gsub("[ \t]+$","")
    local k=pointNames[line]
    if k then return k end
    for name,kind in pairs(pointNames) do
        if line:sub(1,#name)==name then
            local rest=line:sub(#name+1,#name+1)
            if rest==" " or rest=="(" then return kind end
        end
    end
end
local MISS_WORDS={"야만인","마을","Barbarian","Village"}
local function fogPoint(x,y,raw,stale)
    points()
    local found
    local text=normalize(raw)
    for line in text:gmatch("[^\n]+") do
        local k=pointKind(line)
        if k then
            if found and found~=k then return end
            found=k
        end
    end
    if not found then
        if stale then return end
        for _,w in ipairs(MISS_WORDS) do
            local line=text:match("[^\n]*"..w.."[^\n]*")
            if line then
                line=line:gsub('[%z\1-\31\127"\\]',"")
                if #line>180 then line="long" end
                tipLog(x,y,"fog_point_miss",line)
                return
            end
        end
        return
    end
    if stale then tipLog(x,y,"fog_stale","point") return end
    local key=x..","..y
    if remembered[key]==found then return end
    -- The tooltip shows the tile as it is now: a different remembered kind is gone.
    if remembered[key] then
        print(string.format('VIC666C03|{"turn":%d,"point":["gone","%s",%d,%d,"fog_tooltip"]}',gameTurn(),remembered[key],x,y))
    end
    -- Remembered as out of sight: seeing it later gives "back", its absence "gone".
    remembered[key]=found
    inSight[key]=false
    print(string.format('VIC666C03|{"turn":%d,"point":["seen","%s",%d,%d,"fog_tooltip"]}',gameTurn(),found,x,y))
end

local function readTip(me)
    tipStage="cursor"
    local id=UI and UI.GetCursorPlotID and UI.GetCursorPlotID()
    local width,height=Map.GetGridSize()
    if type(id)~="number" or id<0 or id>=width*height then note("cursor") return end
    local x,y=id%width,math.floor(id/width)
    -- Same lookup as PlotToolTip.ShowPlotInfo; coordinates only, no plot state.
    if Map.GetPlotByIndex then
        local ok,p=pcall(Map.GetPlotByIndex,id)
        if ok and p then x,y=p:GetX(),p:GetY() end
    end
    local root,ctl=tooltip()
    local shown=root and root:IsHidden()==false
    local raw=ctl and ctl:GetText()
    if id~=tipCursor then prevText,tipCursor=lastText,id end
    lastText=raw
    -- Construction text, or (C06.1) a completed district or wonder name.
    local hasWork=type(raw)=="string" and extractWork(normalize(raw))~=nil
    local vis=PlayersVisibility[me]
    if not vis:IsVisible(x,y) then
        note("fog")
        tipStage="fog"
        -- Unexplored: the game shows no tooltip (PlotToolTip.ShowPlotInfo checks IsRevealed).
        if not vis:IsRevealed(x,y) then tipStage="unexplored" return end
        if shown and type(raw)=="string" and raw~="" then fogPoint(x,y,raw,raw==prevText) end
        -- C05 live: one line per fogged tile under the cursor was noise; construction text only.
        if not (shown and hasWork) then return end
        -- C06: revealed fog. The tooltip shows the plot's current state; read only that text.
        if raw==prevText then tipLog(x,y,"fog_stale","") return end
        local a,b,c,science,complete=parseTip(normalize(raw),x,y)
        if not a then return end
        local owner=ownerByName(me,a)
        if owner==me then tipLog(x,y,"not_foreign","own") return end
        if not owner then tipLog(x,y,"fog_owner_unknown","") return end
        tipStage="candidate"
        return {value="["..a..","..b..","..c.."]",id=id,owner=owner,
            label=c,science=science,x=x,y=y,fog=true,complete=complete}
    end
    local plot=Map.GetPlot(x,y)
    local owner=plot:GetOwner()
    if not owner or owner<0 or owner==me or excluded(owner) then
        tipStage="not_foreign"
        -- Logged only while a construction tooltip is on screen.
        if shown and hasWork then
            local why="excluded"
            if not owner or owner<0 then why="none" elseif owner==me then why="own" end
            tipLog(x,y,"not_foreign",why)
        end
        return
    end
    if not ctl then note("missing") tipLog(x,y,"missing","") return end
    if not shown then note("hidden") tipStage="hidden" return end
    if type(raw)~="string" or raw=="" then tipLog(x,y,"text_empty","") return end
    note("text")
    local a,b,c,science,complete=parseTip(normalize(raw),x,y)
    if not a then return end
    local owning=Cities.GetPlotPurchaseCity(plot)
    local why
    if not owning then why="nocity"
    elseif owning.GetOwner and owning:GetOwner()~=owner then why="city_owner"
    elseif quote(owning:GetName())~=b then why="city_name"
    elseif publicName(PlayerConfigurations[owner])~=a then why="civ_name" end
    if why then
        note("owner-mismatch")
        tipLog(x,y,"owner_mismatch",why)
        return
    end
    -- The tooltip keeps the previous tile's text until it refreshes (C05 live: campus text
    -- from fogged (15,25) read at the visible city centre). The visible tile must carry the label.
    local w=plot.GetWonderType and plot:GetWonderType()
    local d=plot.GetDistrictType and plot:GetDistrictType()
    local row
    if w and w>=0 then row=GameInfo.Buildings[w]
    elseif d and d>=0 and not plot:IsCity() then row=GameInfo.Districts[d] end
    if not row or quote(row.Name)~=c then
        tipLog(x,y,"plot_mismatch",row and "label" or "none")
        return
    end
    -- C06.1: the visible tile must also agree on completion.
    local actual
    if w and w>=0 then actual=plot:IsWonderComplete()
    else
        local ds=owning:GetDistricts()
        actual=ds and ds:IsComplete(d,plot:GetIndex())
    end
    if type(actual)=="boolean" and actual~=complete then
        tipLog(x,y,"plot_mismatch","complete")
        return
    end
    tipStage="candidate"
    return {value="["..a..","..b..","..c.."]", id=plot:GetIndex(),owner=owner,
        label=c,science=science,x=x,y=y,complete=complete}
end

-- Work lines already printed this turn, keyed by the exact array text
-- (owner, x, y, label, science, status). Fog and sight lines share it.
local workSent={}
local function workLine(owner,x,y,label,science,status)
    local body=string.format('[%d,%d,%d,%s,%s,"%s"]',owner,x,y,label,
        science and tostring(science) or "null",status)
    if workSent[body] then return end
    workSent[body]=true
    event('"work":'..body)
    return true
end

-- Revalidate even on immediate event scans between UI polls.
-- A candidate dropped before about one second is logged as dwell_short with the reason.
local function sampleTip(me,dt)
    local ok,t=pcall(readTip,me)
    if not ok then note("error") tipStage="error" t=nil end
    local same=t and candidate and candidate.id==t.id and candidate.owner==t.owner
        and candidate.value==t.value and candidate.science==t.science and candidate.fog==t.fog
        and candidate.complete==t.complete
    if same then
        held=held+dt
        t.accepted=candidate.accepted
    else
        if candidate and not candidate.accepted then
            local why
            if not t then why="lost:"..tipStage
            elseif t.id==candidate.id then why="changed"
            else why="moved" end
            tipLog(candidate.x,candidate.y,"dwell_short",why,string.format("@%.2f",held))
        end
        held=0
    end
    candidate=t
    if t and held>=1 then
        if not t.accepted then
            t.accepted=true
            if t.fog then
                tipLog(t.x,t.y,"fog_matched","")
                workLine(t.owner,t.x,t.y,t.label,t.science,t.complete and "fog_complete" or "fog_tooltip")
            else
                tipLog(t.x,t.y,"matched","")
            end
        end
        note("matched")
        -- hint and sites stay current-sight only; fog observations are the work line above.
        -- A visible completed candidate returns its value for the work line; scan keeps it out of hint.
        if t.fog then return "null" end
        return t.value
    end
    return "null"
end

-- Open state: chooser context control first, the chooser's own LuaEvents as fallback.
local function chooserOpen()
    for _,path in ipairs({"/InGame/PantheonChooser","../PantheonChooser"}) do
        local panel=lookup(path)
        if panel then
            uiPath("PantheonChooser",path)
            -- Close() fires its event before the slide-out ends and the context hides.
            return panel:IsHidden()==false and chooserEvent~=false
        end
    end
    if chooserEvent~=nil then
        uiPath("PantheonChooser","event")
        return chooserEvent
    end
    uiPath("PantheonChooser","missing")
    note("no-chooser")
end

-- Returns value, reason, own pantheon index (-1 if none).
-- Candidates mirror PantheonChooser.CanSelectBelief and are read only while the chooser is open.
local function pantheon(me)
    local religion=Players[me]:GetReligion()
    local chosen=religion:GetPantheon()
    if type(chosen)~="number" then chosen=-1 end
    if chosen>=0 then return "null","chosen",chosen end
    local open=chooserOpen()
    if open==nil then return "null","no_chooser",chosen end
    if not open then return "null","closed",chosen end
    if religion:CanCreatePantheon()~=true then return "null","cannot",chosen end
    local world=Game.GetReligion()
    local choices={}
    for row in GameInfo.Beliefs() do
        local i=row.Index
        if row.BeliefClassType=="BELIEF_CLASS_PANTHEON"
            and not world:IsInSomePantheon(i) and not world:IsInSomeReligion(i) then
            local name=quote(row.Name)
            if name then table.insert(choices,string.format('[%d,%s]',i,name)) end
        end
    end
    table.sort(choices)
    return "["..table.concat(choices,",").."]","open",chosen
end

local function pollPantheon(me)
    local ok,value,why,chosen=pcall(pantheon,me)
    if not ok then note("pantheon-error") value,why,chosen="null","error",nil end
    -- The reason is part of the state: Close() fires before the pantheon is founded,
    -- so "closed" is followed by "chosen" (C05 live missed the second line).
    local key=value=="null" and "null:"..tostring(why) or value
    if key~=lastPantheon then
        if lastPantheon or value~="null" then
            if value=="null" then event('"pantheon":null,"why":"'..why..'"')
            else event('"pantheon":'..value) end
        end
        lastPantheon=key
    end
    -- Own choice, once, when it changes after load. A save loaded with a pantheon prints nothing.
    if chosen then
        if lastChosen and chosen~=lastChosen and chosen>=0 then
            local ok,name=pcall(function()
                local row=GameInfo.Beliefs[chosen]
                return row and quote(row.Name)
            end)
            if not ok or not name then name="null" end
            event(string.format('"pantheon_chosen":[%d,%s]',chosen,name))
        end
        lastChosen=chosen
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
    local changes, visibleNow={}, {}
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
                local good,read=pcall(point,plot,me,points,changes)
                local key=x..","..y
                if remembered[key] then visibleNow[key]=(good and read) and "read" or "unread" end
                local ok,item=pcall(site,plot,known,me,lands)
                if not good or not ok then
                    print("VIC666 Scout tile error",x,y)
                end
                if ok and item then table.insert(sites,item) end
                if hint~="null" and plot:GetIndex()==candidate.id then
                    local status="tooltip-only"
                    if ok and item then
                        local done=candidate.complete==true
                        status=item:find(","..candidate.label..","..tostring(done).."]",1,true)
                            and (done and "site_complete" or "site") or "conflict"
                    end
                    note(status)
                    workLine(candidate.owner,x,y,candidate.label,candidate.science,status)
                end
            elseif vis:IsRevealed(x,y) then
                revealed = revealed + 1
            end
        end
    end
    -- C06.1: hint keeps its C03 meaning, a foreign construction under the cursor.
    local hintOut=hint
    if hint~="null" and candidate and candidate.complete then hintOut="null" end
    publishChanges(turn,changes,visibleNow)
    local rows={}
    for _,v in pairs(lands) do table.insert(rows,v) end
    table.sort(rows)
    local line = string.format('VIC666S|{"v":2,"turn":%d,"visible":%d,"revealed":%d,"contacts":[%s],"sites":[%s],"lands":[%s],"points":[%s],"hint":%s}',
        turn,visible,revealed,table.concat(contacts,","),table.concat(sites,","),table.concat(rows,","),table.concat(points,","),hintOut)
    if line ~= last then print(line) last = line end
    pollPantheon(me)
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
-- Wall clock, as WorldInput.lua uses it. nil if unavailable.
local function now()
    if os and os.clock then
        local ok,t=pcall(os.clock)
        if ok and type(t)=="number" then return t end
    end
end
-- C04 polled only on SetUpdate frames; the 14~17 turn live log shows none arrived.
-- Calls from GameCoreEventPublishComplete carry no dt, so the clock supplies it.
local elapsed, lastClock = 0, nil
local function update(dt)
    local t=now()
    local source="frame"
    if type(dt)~="number" then
        source="event"
        dt=(t and lastClock) and (t-lastClock) or nil
    end
    if t then lastClock=t end
    if type(dt)=="number" and dt>=0 and not GameConfiguration.IsHotseat() and not GameConfiguration.IsAnyMultiplayer()
        and Players[Game.GetLocalPlayer()] and Players[Game.GetLocalPlayer()]:IsTurnActive() then
        uiPath("update",source)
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
    reported,tipSeen,candidate,held,hint,elapsed,lastCursor={},{},nil,0,"null",0,nil
    workSent={}
    refresh()
end
Events.LoadScreenClose.Add(function()
    remembered,inSight,uiSeen,last,lastPantheon,lastChosen={},{},{},nil,nil,nil
    event('"version":"'..VERSION..'"')
    pointNames,workNames=nil,nil
    local okw,w=pcall(names)
    local okp,p=pcall(points)
    event(string.format('"ui":["names",%d,%d]',okw and count(w) or -1,okp and count(p) or -1))
    -- SetUpdate frames need a shown context. This context has no controls, so showing it draws nothing.
    local ok,hidden=pcall(function() return ContextPtr:IsHidden() end)
    if ok and hidden~=nil then
        uiPath("context",hidden and "hidden" or "shown")
        if hidden and pcall(function() ContextPtr:SetHide(false) end) then uiPath("context","unhidden") end
    end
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
-- Pantheon is read on the chooser's own Open()/Close() events and on PantheonFounded,
-- so it does not depend on update ticks.
local function pantheonNow()
    local me=Game.GetLocalPlayer()
    if me>=0 and Players[me] and not GameConfiguration.IsHotseat() and not GameConfiguration.IsAnyMultiplayer() then
        pollPantheon(me)
    end
end
if LuaEvents then
    pcall(function()
        LuaEvents.PantheonChooser_OpenReligion.Add(function() chooserEvent=true pantheonNow() end)
        LuaEvents.PantheonChooser_CloseReligion.Add(function() chooserEvent=false pantheonNow() end)
    end)
end
if Events.PantheonFounded then
    Events.PantheonFounded.Add(function(player)
        if player==Game.GetLocalPlayer() then pantheonNow() end
    end)
end
ContextPtr:SetUpdate(update)
print("VIC666 Scout ready C03")
