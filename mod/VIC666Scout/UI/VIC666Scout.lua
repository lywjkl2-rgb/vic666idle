-- ===========================================================================
-- VIC666Scout.lua · C03 (Claude) · based on T03.3 (t03-scout 8671f4c)
-- Read-only. Reads only:
--   * the local player's own data (units, cities, owned visible tiles, pantheon),
--   * public names of players the local player has met (plus the civ short
--     name the game itself prints in plot tooltips),
--   * tiles that are visible to the local player right now.
-- Fogged tiles are never inspected. Tooltip text is used only when the tile
-- under the cursor is currently visible.
--
-- Output (one line each):
--   VIC666S|{"v":2,...}   unchanged T03 schema (scout.py validate)
--   VIC666E|{"v":1,"turn":T,"event":"seen"|"gone","kind":"camp"|"hut","x":X,"y":Y}
--   VIC666E|{"v":1,"turn":T,"event":"tip","x":X,"y":Y}
--   VIC666R|{"v":1,"turn":T,"pantheon":...,"can":B,"candidates":[...],"own":{...}}
--   VIC666 Scout ...      diagnostics (never contain tooltip text)
-- Every print() call passes a single string.
-- ===========================================================================

local VERSION = "C03"
local last = nil          -- last VIC666S line (dedupe)
local lastR = nil         -- last VIC666R line (dedupe)

local function log(s) print(s) end

local function displayTurn()
    local turn = Game.GetCurrentGameTurn()
    if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
        turn = turn - GameConfiguration.GetStartTurn() + 1
    end
    return turn
end

local function quote(name)
    if not name then return nil end
    local s = Locale.Lookup(name)
    if not s or #s == 0 or #s > 180 or s:find('[%z\1-\31"\\]') then return nil end
    return '"' .. s .. '"'
end

-- Game database type names only (ASCII identifiers).
local function typeName(s)
    if type(s) == "string" and s:match("^[%w_]+$") then return s end
    return nil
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

local function distance(me, x, y, kind)
    local best = -1
    local actors
    if kind == "camp" then actors = Players[me]:GetCities() else actors = Players[me]:GetUnits() end
    for _, actor in actors:Members() do
        local d = Map.GetPlotDistance(x, y, actor:GetX(), actor:GetY())
        if d >= 0 and (best < 0 or d < best) then best = d end
    end
    return best
end

-- ---------------------------------------------------------------------------
-- Diagnostics: each (code, tile) is printed once per turn.
-- ---------------------------------------------------------------------------
local reported = {}
local function note(code)
    if not reported["tip:" .. code] then
        reported["tip:" .. code] = true
        log("VIC666 Scout tip " .. code)
    end
end
local function skip(reason, x, y)
    local key = "site:" .. reason .. ":" .. x .. "," .. y
    if not reported[key] then
        reported[key] = true
        log(string.format("VIC666 Scout site skip %s %d,%d", reason, x, y))
    end
end

-- ---------------------------------------------------------------------------
-- Barbarian camps and goody huts: existence and disappearance are recorded
-- only from tiles that are visible in this scan. seenPoints remembers what
-- was last seen in this load; a remembered tile that is visible again without
-- the improvement produces a "gone" event. Fogged tiles keep their last record
-- and produce nothing.
-- ---------------------------------------------------------------------------
local seenPoints = {}     -- [plotIndex] = { kind = "camp"|"hut", x = X, y = Y }

local function pointKind(p)
    if not p.GetImprovementType then return nil end
    local i = p:GetImprovementType()
    local row = i and i >= 0 and GameInfo.Improvements[i]
    if not row then return nil end
    if row.ImprovementType == "IMPROVEMENT_GOODY_HUT" then return "hut" end
    if row.ImprovementType == "IMPROVEMENT_BARBARIAN_CAMP" then return "camp" end
    return nil
end

local function pointEvent(turn, event, kind, x, y)
    log(string.format('VIC666E|{"v":1,"turn":%d,"event":"%s","kind":"%s","x":%d,"y":%d}',
        turn, event, kind, x, y))
end

local function point(p, me, points, turn)
    local x, y, idx = p:GetX(), p:GetY(), p:GetIndex()
    local k = pointKind(p)
    local old = seenPoints[idx]
    if old and old.kind ~= k then
        pointEvent(turn, "gone", old.kind, x, y)
        seenPoints[idx] = nil
    end
    if k then
        if not seenPoints[idx] then
            seenPoints[idx] = { kind = k, x = x, y = y }
            pointEvent(turn, "seen", k, x, y)
        end
        local ok, d = pcall(distance, me, x, y, k)
        table.insert(points, string.format('[%d,%d,"%s",%d]', x, y, k, ok and d or -1))
    end
end

-- ---------------------------------------------------------------------------
-- Foreign territory and work sites on a visible tile.
-- C03 changes: completion flags use the same truthiness as PlotToolTip.lua
-- (a nil from IsComplete no longer drops the site silently); the purchase
-- city must belong to the tile owner; every dropped district/wonder tile is
-- reported once with a reason code.
-- ---------------------------------------------------------------------------
local function site(p, known, me, lands)
    local owner = p:GetOwner()
    if not owner or owner < 0 or owner == me or excluded(owner) then return nil end
    local x, y = p:GetX(), p:GetY()
    local w, d = p:GetWonderType(), p:GetDistrictType()
    local hasWonder = w ~= nil and w >= 0
    local hasDistrict = d ~= nil and d >= 0
    local name = known[owner] or publicName(PlayerConfigurations[owner])
    if not name then
        if hasWonder or hasDistrict then skip("name", x, y) end
        return nil
    end
    local city = Cities.GetPlotPurchaseCity(p)
    if city and city.GetOwner and city:GetOwner() ~= owner then
        city = nil      -- never attach another player's city to this tile
    end
    local cn = city and city.GetName and quote(city:GetName()) or '""'
    local center = p:IsCity()
    local key = tostring(owner) .. ":" .. cn
    if center or not lands[key] then
        lands[key] = string.format('[%d,%s,%s,%d,%d,%s]', owner, name, cn, x, y, tostring(center))
    end
    local row, kind, complete
    if hasWonder then
        row = GameInfo.Buildings[w]
        kind = "wonder"
        complete = p.IsWonderComplete ~= nil and p:IsWonderComplete() == true
    elseif hasDistrict and not center then
        if p:GetDistrictID() == -1 then skip("noid", x, y) return nil end
        row = GameInfo.Districts[d]
        if not row then skip("row", x, y) return nil end
        if row.InternalOnly then return nil end
        if not city then skip("city", x, y) return nil end
        kind = "district"
        local ds = city:GetDistricts()
        if not ds then skip("districts", x, y) return nil end
        if ds.IsPillaged and ds:IsPillaged(d, p:GetIndex()) then skip("pillaged", x, y) return nil end
        complete = ds:IsComplete(d, p:GetIndex()) == true
    else
        return nil
    end
    if not row then skip("row", x, y) return nil end
    local label = quote(row.Name)
    if not label then skip("label", x, y) return nil end
    return string.format('[%d,%d,%d,"%s",%s,%s]', owner, x, y, kind, label, tostring(complete))
end

-- ---------------------------------------------------------------------------
-- Own territory summary for pantheon evaluation. Strict owner filter:
-- only tiles whose owner is the local player. Purchase cities are not used,
-- so a rival city's tiles (e.g. Stirling) can never be counted as ours.
-- ---------------------------------------------------------------------------
local function countType(t, name)
    name = typeName(name)
    if name then t[name] = (t[name] or 0) + 1 end
end

local function ownTile(p, own)
    own.tiles = own.tiles + 1
    if p.GetFeatureType then
        local f = p:GetFeatureType()
        local row = f and f >= 0 and GameInfo.Features[f]
        if row then countType(own.features, row.FeatureType) end
    end
    if p.GetImprovementType then
        local i = p:GetImprovementType()
        local row = i and i >= 0 and GameInfo.Improvements[i]
        if row then countType(own.improvements, row.ImprovementType) end
    end
    if p.GetDistrictType then
        local d = p:GetDistrictType()
        local row = d and d >= 0 and GameInfo.Districts[d]
        if row then countType(own.districts, row.DistrictType) end
    end
end

local function encodeCounts(t)
    local keys = {}
    for k in pairs(t) do table.insert(keys, k) end
    table.sort(keys)
    local parts = {}
    for _, k in ipairs(keys) do table.insert(parts, string.format('"%s":%d', k, t[k])) end
    return "{" .. table.concat(parts, ",") .. "}"
end

-- ---------------------------------------------------------------------------
-- Pantheon: the same gate and filter as the game's own chooser.
--   gate   : LaunchBar.lua   GetPantheon() < 0 and CanCreatePantheon()
--   filter : PantheonChooser.lua CanSelectBelief()
-- Candidates are listed only while the gate is open; otherwise the list is
-- empty, so nothing beyond what the chooser shows is read.
-- ---------------------------------------------------------------------------
local function religionLine(me, turn, own)
    local pl = Players[me]
    local rel = pl and pl.GetReligion and pl:GetReligion()
    if not rel then return nil end
    local pantheon = rel:GetPantheon()
    local chosen = "null"
    if type(pantheon) == "number" and pantheon >= 0 then
        local row = GameInfo.Beliefs[pantheon]
        local t = row and typeName(row.BeliefType)
        chosen = t and ('"' .. t .. '"') or "true"
    end
    local can = chosen == "null" and rel:CanCreatePantheon() == true
    local cands = {}
    if can then
        local g = Game.GetReligion()
        for row in GameInfo.Beliefs() do
            if row.BeliefClassType == "BELIEF_CLASS_PANTHEON"
                and not g:IsInSomePantheon(row.Index)
                and not g:IsInSomeReligion(row.Index) then
                local t, n = typeName(row.BeliefType), quote(row.Name)
                if t and n then table.insert(cands, string.format('["%s",%s]', t, n)) end
            end
        end
        table.sort(cands)
    end
    local ownJson = string.format('{"tiles":%d,"features":%s,"improvements":%s,"districts":%s}',
        own.tiles, encodeCounts(own.features), encodeCounts(own.improvements), encodeCounts(own.districts))
    return string.format('VIC666R|{"v":1,"turn":%d,"pantheon":%s,"can":%s,"candidates":[%s],"own":%s}',
        turn, chosen, tostring(can), table.concat(cands, ","), ownJson)
end

-- ---------------------------------------------------------------------------
-- Tooltip cross-check. Text is read from the game's own plot tooltip, and
-- kept only if (1) the mouse is over the world, (2) the tooltip is shown,
-- (3) the tile under the cursor is visible right now, and (4) the same
-- result is read twice in a row (~0.5 s), so text that has not faded in yet
-- is not taken. Coordinates are logged only for that visible tile.
-- ---------------------------------------------------------------------------
local hint = "null"
local hintX, hintY = nil, nil   -- visible tile the current hint was read from
local candidate, candidateCount = nil, 0

local function lookup(path)
    local ok, control = pcall(function() return ContextPtr:LookUpControl(path) end)
    if ok then return control end
end

local function cursorTile(me)
    if not (UI and UI.GetCursorPlotID) then return nil end
    local id = UI.GetCursorPlotID()
    if type(id) ~= "number" or id < 0 then return nil end
    local p = Map.GetPlotByIndex(id)
    if not p then return nil end
    return p:GetX(), p:GetY()
end

local function readTip(me)
    if UIManager and UIManager.GetMouseOverWorld and not UIManager:GetMouseOverWorld() then
        return "null"
    end
    local root, ctl
    for _, base in ipairs({ "/InGame/PlotToolTip/", "../PlotToolTip/" }) do
        root = lookup(base .. "TooltipMain")
        if root then
            if root:IsHidden() then return "null" end
            ctl = lookup(base .. "PlotDetails") or lookup(base .. "TooltipMain/InfoStack/PlotDetails")
            if ctl then break end
        end
    end
    if not ctl then note("missing") return "null" end
    local text = ctl:GetText()
    if not text or text == "" then return "null" end
    note("text")
    text = text:gsub("%[NEWLINE%]", "\n"):gsub("\r", "\n"):gsub("%[[^%]]+%]", ""):gsub("\239\187\191", ""):gsub("\194\160", " ")
    local work = text:match("\n[ \t]*([^\n]-)%s*%(건설%s*중%s*%)")
    if not work then return "null" end
    local x, y = cursorTile(me)
    if not x then note("cursor") return "null" end
    if not PlayersVisibility[me]:IsVisible(x, y) then note("fog") return "null" end
    local civ, city = text:match("소유자%s*:%s*([^%(\n]-)%s*%(%s*([^%)\n]-)%s*%)")
    local a, b, c = quote(civ), quote(city), quote(work)
    if a and b and c then
        note("matched")
        return "[" .. a .. "," .. b .. "," .. c .. "]", x, y
    end
    note("format")
    return "null"
end

-- ---------------------------------------------------------------------------
local function scan()
    if GameConfiguration.IsHotseat() or GameConfiguration.IsAnyMultiplayer() then return end
    local me = Game.GetLocalPlayer()
    if me < 0 or not Players[me] or not Players[me]:IsTurnActive() then return end
    local vis = PlayersVisibility[me]
    local dip = Players[me]:GetDiplomacy()
    if not vis or not dip then return end
    local turn = displayTurn()
    -- A hint is only valid while its tile stays visible.
    if hint ~= "null" and not (hintX and vis:IsVisible(hintX, hintY)) then
        hint, hintX, hintY = "null", nil, nil
    end
    local contacts, known, sites, lands, points = {}, {}, {}, {}, {}
    local own = { tiles = 0, features = {}, improvements = {}, districts = {} }
    local function add(group, kind)
        for _, player in ipairs(group) do
            local id = player:GetID()
            if id ~= me and dip:HasMet(id) and not excluded(id) then
                local ok, label = pcall(publicName, PlayerConfigurations[id])
                if ok and label then
                    known[id] = label
                    table.insert(contacts, string.format('[%d,"%s",%s]', id, kind, label))
                else
                    log(string.format("VIC666 Scout missing public name %d %s %d", turn, kind, id))
                end
            end
        end
    end
    add(PlayerManager.GetAliveMajors(), "major")
    add(PlayerManager.GetAliveMinors(), "minor")
    table.sort(contacts)
    local width, height = Map.GetGridSize()
    local visible, revealed = 0, 0
    for y = 0, height - 1 do
        for x = 0, width - 1 do
            if vis:IsVisible(x, y) then
                visible = visible + 1
                revealed = revealed + 1
                local plot = Map.GetPlot(x, y)
                local good = pcall(point, plot, me, points, turn)
                local ok, item = pcall(site, plot, known, me, lands)
                local mine = pcall(function()
                    if plot:GetOwner() == me then ownTile(plot, own) end
                end)
                if not good or not ok or not mine then
                    log(string.format("VIC666 Scout tile error %d %d", x, y))
                elseif item then
                    table.insert(sites, item)
                end
            elseif vis:IsRevealed(x, y) then
                revealed = revealed + 1
            end
        end
    end
    local rows = {}
    for _, v in pairs(lands) do table.insert(rows, v) end
    table.sort(rows)
    local line = string.format('VIC666S|{"v":2,"turn":%d,"visible":%d,"revealed":%d,"contacts":[%s],"sites":[%s],"lands":[%s],"points":[%s],"hint":%s}',
        turn, visible, revealed, table.concat(contacts, ","), table.concat(sites, ","),
        table.concat(rows, ","), table.concat(points, ","), hint)
    if line ~= last then log(line) last = line end
    local okR, r = pcall(religionLine, me, turn, own)
    if not okR then
        log("VIC666 Scout religion failed " .. tostring(r))
    elseif r and r ~= lastR then
        log(r)
        lastR = r
    end
end

local pending = false
local function refresh()
    pending = false
    local ok, err = pcall(scan)
    if not ok then log("VIC666 Scout scan failed " .. tostring(err)) end
end
local function queue(player)
    if player == Game.GetLocalPlayer() then pending = true end
end
local function dirty()
    pending = true
end
local function met(a, b)
    local me = Game.GetLocalPlayer()
    if me >= 0 and (a == me or b == me) then
        refresh()
        dirty()
    end
end

local elapsed = 0
local function update(dt)
    local me = Game.GetLocalPlayer()
    if type(dt) == "number" and not GameConfiguration.IsHotseat() and not GameConfiguration.IsAnyMultiplayer()
        and Players[me] and Players[me]:IsTurnActive() then
        elapsed = elapsed + dt
        if elapsed >= 0.25 then
            elapsed = 0
            local ok, value, x, y = pcall(readTip, me)
            if not ok then note("error") value, x, y = "null", nil, nil end
            if value == candidate then
                candidateCount = candidateCount + 1
            else
                candidate, candidateCount = value, 1
            end
            if candidateCount >= 2 and value ~= hint then
                hint, hintX, hintY = value, x, y
                if value ~= "null" then
                    pending = true
                    if x then
                        log(string.format('VIC666E|{"v":1,"turn":%d,"event":"tip","x":%d,"y":%d}',
                            displayTurn(), x, y))
                    end
                end
            end
        end
    end
    if pending then refresh() end
end

Events.LoadScreenClose.Add(refresh)
Events.LocalPlayerTurnBegin.Add(function()
    hint, hintX, hintY = "null", nil, nil
    candidate, candidateCount = nil, 0
    reported = {}
    refresh()
end)
Events.UnitMoveComplete.Add(queue)
Events.UnitMoved.Add(queue)
Events.DiplomacyMeet.Add(met)
Events.PlotVisibilityChanged.Add(dirty)
Events.GameCoreEventPublishComplete.Add(function() update() end)
ContextPtr:SetUpdate(update)
log("VIC666 Scout ready " .. VERSION)
