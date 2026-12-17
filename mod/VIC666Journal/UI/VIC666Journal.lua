-- ===========================================================================
-- VIC666Journal.lua  (vic666idle C07, v1; build C07.3)
-- Read-only play journal for live-test cross-checks.
-- C07.1 (C07 live, turns 14~23): the game's Lua counts bytes 0x80-0x9F and 0xAD as %c,
--   so JsonString escaped bytes inside Korean UTF-8 and 28 of 41 lines were not UTF-8.
--   Escapes are now ASCII-only. district_added pct, goody hut reward text and the
--   killed unit's type (UnitKilledInCombat fires after the unit is gone) are fixed.
-- C07.2 (C07.1 live, turns 13~24): builder improvements, tech/civic boosts and completions
--   were not written; the turn 18 policy swap left no line (slots are now also compared at
--   the local player's turn end and turn start); turn 24 wrote one district completion twice.
-- C07.3 (C07.2 live, turns 13~24): the turn 18 river flood, the turn 20 escort formation and
--   the scout's "promotion available" state left no line. The local player's own notifications
--   (type and the text the notification panel shows) are now written once each, a random event
--   on a revealed plot is written when the game reports one, and an own unit that becomes able
--   to promote is written at the local player's turn start or end.
--   VIC666J|{"v":1,"turn":17,"my_turn":true,"kind":"city_founded",...}
--
-- Independent of VIC666Scout and VIC666Collector: no shared code, no shared
-- state, own prefix. Only events whose actor (or one side) is the local
-- player are written. Other players are read only through what the game
-- already shows the local player: public civilization name, the relationship
-- text of the diplomacy screen, and the type of a unit or city that is in
-- combat with one of the local player's units. Never changes game state.
-- Never scans the map. Plain Lua 5.1 (no type annotations).
-- ===========================================================================

local PREFIX  = "VIC666J|";
local VERSION = 1;
local MARKER  = "VIC666 Journal loaded (C07 v1)";   -- unchanged: extractors split on it
local BUILD   = "VIC666 Journal build C07.3";

local m_ready     = false;  -- true after LoadScreenClose and the first snapshot
local m_me        = -1;
local m_cities    = {};     -- cityID -> true      (already known own cities)
local m_districts = {};     -- districtID -> true  (already known own districts)
local m_prod      = {};     -- cityID -> production hash last written / seen
local m_research  = -1;
local m_civic     = -1;
local m_slots     = {};     -- slot index -> policy index (-1 = empty)
local m_promos    = {};     -- unitID -> { [promotionIndex] = true }
local m_met       = {};     -- playerID -> true (diplo_meet already written)
local m_diplo     = {};     -- playerID -> DiplomaticStates index last written
local m_errors    = {};     -- handler name -> true (error reported once)
local m_labels    = {};     -- "player:unit" -> unit type text seen in Events.Combat
local m_done      = {};     -- "turn:city:order:object" -> true (prod_completed written)
local m_improved  = {};     -- "x,y" -> improvement index last written
local m_boosted   = {};     -- "tech:i" / "civic:i" -> true (boost written)
local m_finished  = {};     -- "tech:i" / "civic:i" -> true (completion written)
local m_notified  = {};     -- notification id / "turn:type:text" -> true
local m_ready_units = {};   -- unitID -> true while the unit can promote (promotion_ready written)

-- ---------------------------------------------------------------------------
-- JSON (one object per line, fixed key order)
-- ---------------------------------------------------------------------------
-- ASCII control bytes only. Never %c: in the game it also matches UTF-8 continuation
-- bytes (C07 live: "투석병사" was written as "투\xEC\x84\\u009d병사").
local function JsonString(s)
	s = string.gsub(s, '[%z\1-\31\127"\\]', function(c)
		if c == '"' then return '\\"' end
		if c == '\\' then return '\\\\' end
		return string.format("\\u%04x", string.byte(c));
	end);
	return '"' .. s .. '"';
end

local function JsonValue(v)
	local t = type(v);
	if t == "string" then
		return JsonString(v);
	elseif t == "boolean" then
		return tostring(v);
	elseif t == "number" and v == math.floor(v) and v > -2^53 and v < 2^53 then
		return string.format("%d", v);
	end
	return "null";   -- nil, non-integer numbers, tables, functions
end

-- ---------------------------------------------------------------------------
-- Small helpers
-- ---------------------------------------------------------------------------
local function GetDisplayTurn()
	local turn = Game.GetCurrentGameTurn();
	if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
		turn = (turn - GameConfiguration.GetStartTurn()) + 1;
	end
	return turn;
end

local function SinglePlayer()
	return not GameConfiguration.IsHotseat() and not GameConfiguration.IsAnyMultiplayer();
end

local function Me()
	return Players[m_me];
end

local function IsMe(playerID)
	return m_ready and m_me >= 0 and playerID == m_me;
end

-- Localized text in the game language (Korean client -> Korean text).
local function Text(tag)
	if tag == nil or tag == "" then return nil end
	local ok, s = pcall(Locale.Lookup, tag);
	if ok and type(s) == "string" and s ~= "" then
		return s;
	end
	return nil;
end

-- Markup removed, one line, at most about 200 bytes cut on a UTF-8 character boundary.
local function ShortText(text)
	if type(text) ~= "string" then return nil end
	text = string.gsub(text, "%[NEWLINE%]", " ");
	text = string.gsub(text, "%[[^%]]*%]", "");
	text = string.gsub(text, "[\r\n\t]+", " ");
	text = string.gsub(text, "^ +", "");
	text = string.gsub(text, " +$", "");
	if text == "" then return nil end
	if #text > 200 then
		local out = {};
		local n = 0;
		for ch in string.gmatch(text, "[\1-\127\194-\244][\128-\191]*") do
			if n + #ch > 200 then break end
			n = n + #ch;
			table.insert(out, ch);
		end
		text = table.concat(out) .. "...";
	end
	return text;
end

local function RowName(tbl, key)
	if tbl == nil or key == nil then return nil end
	local row = tbl[key];
	return row and Text(row.Name), row;
end

local function Emit(kind, fields)
	local myTurn = nil;
	local me = Me();
	if me ~= nil then myTurn = me:IsTurnActive() end
	local parts = {
		'"v":' .. VERSION,
		'"turn":' .. JsonValue(GetDisplayTurn()),
		'"my_turn":' .. JsonValue(myTurn),
		'"kind":' .. JsonString(kind),
	};
	for _, kv in ipairs(fields or {}) do
		table.insert(parts, JsonString(kv[1]) .. ":" .. JsonValue(kv[2]));
	end
	print(PREFIX .. "{" .. table.concat(parts, ",") .. "}");
end

-- Wrap a handler: never let one failure disable the rest, report it once.
local function Safe(name, fn)
	return function(...)
		if not m_ready or not SinglePlayer() then return end
		local ok, err = pcall(fn, ...);
		if not ok and not m_errors[name] then
			m_errors[name] = true;
			print("VIC666 Journal error " .. name .. ": " .. tostring(err));
		end
	end
end

local function MyCity(cityID)
	local me = Me();
	return me and me:GetCities():FindID(cityID);
end

local function CityName(city)
	return city and Text(city:GetName());
end

-- Public civilization name of another player (same text as the diplomacy
-- ribbon). Only called for players the local player has met.
local function PublicCivName(playerID)
	local cfg = PlayerConfigurations[playerID];
	if cfg == nil then return nil end
	local name = nil;
	if cfg.GetCivilizationShortDescription then
		name = Text(cfg:GetCivilizationShortDescription());
	end
	if name == nil and cfg.GetCivilizationTypeName then
		name = RowName(GameInfo.Civilizations, cfg:GetCivilizationTypeName());
	end
	return name;
end

-- ---------------------------------------------------------------------------
-- Production lookup (same tables the city banner uses for the hash)
-- ---------------------------------------------------------------------------
local function ProductionByHash(hash)
	if hash == nil or hash == 0 then return nil, nil end
	local row = GameInfo.Buildings[hash];
	if row then return Text(row.Name), (row.IsWonder and "wonder" or "building") end
	row = GameInfo.Districts[hash];
	if row then return Text(row.Name), "district" end
	row = GameInfo.Units[hash];
	if row then return Text(row.Name), "unit" end
	row = GameInfo.Projects[hash];
	if row then return Text(row.Name), "project" end
	return nil, nil;
end

local ORDER_TABLES = { [0] = "Units", [1] = "Buildings", [2] = "Districts", [3] = "Projects" };
local ORDER_CATEGORY = { [0] = "unit", [1] = "building", [2] = "district", [3] = "project" };

local function CurrentHash(city)
	local q = city and city:GetBuildQueue();
	return q and q:GetCurrentProductionTypeHash() or 0;
end

-- ---------------------------------------------------------------------------
-- Snapshots of the local player's own state (no output)
-- ---------------------------------------------------------------------------
local function PromotionSet(unit)
	local set = {};
	local exp = unit and unit:GetExperience();
	local list = exp and exp:GetPromotions();
	for _, p in ipairs(list or {}) do set[p] = true end
	return set;
end

local function ReadSlots()
	local slots = {};
	local culture = Me():GetCulture();
	for i = 0, culture:GetNumPolicySlots() - 1 do
		slots[i] = culture:GetSlotPolicy(i);
	end
	return slots;
end

local function Snapshot()
	local me = Me();
	for _, city in me:GetCities():Members() do
		m_cities[city:GetID()] = true;
		m_prod[city:GetID()] = CurrentHash(city);
	end
	for _, d in me:GetDistricts():Members() do
		m_districts[d:GetID()] = true;
	end
	for _, unit in me:GetUnits():Members() do
		m_promos[unit:GetID()] = PromotionSet(unit);
		local exp = unit:GetExperience();
		local ok, can = pcall(function() return exp and exp:CanPromote() end);
		if ok and can == true then m_ready_units[unit:GetID()] = true end
	end
	m_research = me:GetTechs():GetResearchingTech();
	m_civic    = me:GetCulture():GetProgressingCivic();
	m_slots    = ReadSlots();
end

-- ---------------------------------------------------------------------------
-- Event handlers. Signatures: see docs/submissions/C07.md (source per event).
-- ---------------------------------------------------------------------------

-- Events.CityAddedToMap(playerID, cityID, x, y)
local function OnCityAddedToMap(playerID, cityID, x, y)
	if not IsMe(playerID) or m_cities[cityID] then return end
	m_cities[cityID] = true;
	local city = MyCity(cityID);
	local acquired = nil;
	if city and city.GetOriginalOwner then
		acquired = (city:GetOriginalOwner() ~= m_me);
	end
	m_prod[cityID] = CurrentHash(city);
	Emit("city_founded", {
		{"city_id", cityID}, {"name", CityName(city)},
		{"x", x or (city and city:GetX())}, {"y", y or (city and city:GetY())},
		{"acquired", acquired},
	});
end

-- Events.DistrictAddedToMap(playerID, districtID, cityID, x, y, districtType, a7, a8, a9, ...)
-- C07 live: the 7th argument was -1851407529 for every district (an era or civilization
-- hash), not a percentage. pct is the 9th argument, else the 7th, only if 0..100.
local function Percent(v)
	if type(v) == "number" and v >= 0 and v <= 100 then return v end
	return nil;
end

local function OnDistrictAddedToMap(playerID, districtID, cityID, x, y, districtType, a7, a8, a9)
	local percentComplete = Percent(a9);
	if percentComplete == nil then percentComplete = Percent(a7) end
	if not IsMe(playerID) or m_districts[districtID] then return end
	m_districts[districtID] = true;
	local name, row = RowName(GameInfo.Districts, districtType);
	if row and row.DistrictType == "DISTRICT_CITY_CENTER" then return end  -- covered by city_founded
	Emit("district_added", {
		{"city", CityName(MyCity(cityID))}, {"name", name},
		{"x", x}, {"y", y}, {"pct", percentComplete},
	});
end

-- Events.CityProductionChanged(playerID, cityID)
local function OnCityProductionChanged(playerID, cityID)
	if not IsMe(playerID) then return end
	local city = MyCity(cityID);
	local hash = CurrentHash(city);
	if hash == 0 or m_prod[cityID] == hash then return end
	m_prod[cityID] = hash;
	local name, cat = ProductionByHash(hash);
	Emit("prod_changed", { {"city", CityName(city)}, {"name", name}, {"cat", cat} });
end

-- Events.CityProductionCompleted(playerID, cityID, orderType, objectType, canceled, typeModifier)
local function OnCityProductionCompleted(playerID, cityID, orderType, objectType, canceled)
	if not IsMe(playerID) or canceled then return end
	m_prod[cityID] = nil;   -- the next item is written again even if it is the same type
	-- C07.1 live turn 24: the same district completion fired twice.
	local key = GetDisplayTurn() .. ":" .. tostring(cityID) .. ":" .. tostring(orderType) .. ":" .. tostring(objectType);
	if m_done[key] then return end
	m_done[key] = true;
	local tbl = ORDER_TABLES[orderType];
	local name = tbl and RowName(GameInfo[tbl], objectType);
	local cat = ORDER_CATEGORY[orderType];
	if orderType == 1 and GameInfo.Buildings[objectType] and GameInfo.Buildings[objectType].IsWonder then
		cat = "wonder";
	end
	Emit("prod_completed", {
		{"city", CityName(MyCity(cityID))}, {"name", name}, {"cat", cat}, {"order", orderType},
	});
end

-- Events.GoodyHutReward(playerID, unitID, goodyTypeHash, goodySubTypeHash)
-- Position = the local player's own unit that entered the village.
-- Reward = the sub type's description text (the same reward the game shows), markup removed.
-- reward_type = the sub type itself, so a sub type without a description is still known
-- (C07 live: turns 14 and 21 wrote reward null).
local function RewardRow(subHash)
	if subHash == nil then return nil end
	local row = GameInfo.GoodyHutSubTypes[subHash];
	if row == nil then
		for r in GameInfo.GoodyHutSubTypes() do
			if r.Hash == subHash or (DB and DB.MakeHash and DB.MakeHash(r.SubTypeGoodyHut) == subHash) then
				row = r; break;
			end
		end
	end
	return row;
end

local function Plain(text)
	if text == nil then return nil end
	text = string.gsub(text, "%[[^%]]*%]", "");
	text = string.gsub(text, "^%s+", "");
	text = string.gsub(text, "%s+$", "");
	if text == "" then return nil end
	return text;
end

local function OnGoodyHutReward(playerID, unitID, goodyTypeHash, goodySubTypeHash)
	if not IsMe(playerID) then return end
	local unit = (unitID ~= nil and unitID >= 0) and Me():GetUnits():FindID(unitID) or nil;
	local ok, row = pcall(RewardRow, goodySubTypeHash);
	if not ok then row = nil end
	Emit("hut_reward", {
		{"x", unit and unit:GetX()}, {"y", unit and unit:GetY()},
		{"unit", unit and Text(unit:GetName())}, {"reward", row and Plain(Text(row.Description))},
		{"reward_type", row and row.SubTypeGoodyHut},
	});
end

-- Events.NaturalWonderRevealed(x, y, featureIndex, isFirstToFind)
-- Written only if the plot is revealed to the local player.
local function OnNaturalWonderRevealed(x, y, eFeature, isFirstToFind)
	local vis = PlayersVisibility[m_me];
	if vis == nil or not vis:IsRevealed(x, y) then return end
	Emit("wonder_found", {
		{"name", (RowName(GameInfo.Features, eFeature))}, {"x", x}, {"y", y}, {"first", isFirstToFind},
	});
end

-- Events.DiplomacyMeet(player1ID, player2ID)
local function OtherSide(p1, p2)
	if p1 == m_me then return p2 end
	if p2 == m_me then return p1 end
	return nil;
end

local function OnDiplomacyMeet(p1, p2)
	local other = OtherSide(p1, p2);
	if other == nil or other == m_me or m_met[other] then return end
	m_met[other] = true;
	local pOther = Players[other];
	local major = pOther and pOther.IsMajor and pOther:IsMajor();
	Emit("diplo_meet", {
		{"other_id", other}, {"other_name", PublicCivName(other)}, {"major", major},
	});
end

-- Events.DiplomacyRelationshipChanged(player1ID, player2ID), fires once per side.
-- State = the text the diplomacy screen shows for the other player toward us
-- (DiplomacyActionView: selectedPlayer:GetDiplomaticAI():GetDiplomaticStateIndex(localPlayer)).
local function OnDiplomacyRelationshipChanged(p1, p2)
	local other = OtherSide(p1, p2);
	if other == nil or other == m_me then return end
	if not Me():GetDiplomacy():HasMet(other) then return end
	local pOther = Players[other];
	if pOther == nil or (pOther.IsMajor and not pOther:IsMajor()) then return end
	local ok, idx = pcall(function() return pOther:GetDiplomaticAI():GetDiplomaticStateIndex(m_me) end);
	if not ok or idx == nil or idx < 0 or m_diplo[other] == idx then return end
	m_diplo[other] = idx;
	local name, row = RowName(GameInfo.DiplomaticStates, idx);
	Emit("diplo_state", {
		{"other_id", other}, {"other_name", PublicCivName(other)},
		{"state", name}, {"state_type", row and row.StateType},
		{"war", Me():GetDiplomacy():IsAtWarWith(other)},
	});
end

-- Events.PantheonFounded(playerID, beliefIndex)
local function OnPantheonFounded(playerID, belief)
	if not IsMe(playerID) then return end
	local name, row = RowName(GameInfo.Beliefs, belief);
	Emit("pantheon_founded", {
		{"belief_id", row and row.BeliefType}, {"belief_index", belief}, {"name", name},
	});
end

-- Events.ResearchChanged(playerID, techIndex)
local function OnResearchChanged(playerID, eTech)
	if not IsMe(playerID) or eTech == nil or eTech < 0 or eTech == m_research then return end
	m_research = eTech;
	Emit("research_changed", { {"name", (RowName(GameInfo.Technologies, eTech))} });
end

-- Events.CivicChanged(playerID, civicIndex)
local function OnCivicChanged(playerID, eCivic)
	if not IsMe(playerID) or eCivic == nil or eCivic < 0 or eCivic == m_civic then return end
	m_civic = eCivic;
	Emit("civic_changed", { {"name", (RowName(GameInfo.Civics, eCivic))} });
end

-- Events.GovernmentPolicyChanged(playerID, policyIndex)
-- The slot is not an event argument: diff the local player's own slots.
-- C07.1 live: the turn 18 swap (two slots) wrote nothing, so the same diff also runs at
-- the local player's turn end and turn start, and when the government changes.
-- src says which check found the change.
local function DiffPolicies(src)
	local now = ReadSlots();
	local culture = Me():GetCulture();
	for i, pol in pairs(now) do
		if m_slots[i] ~= pol then
			local slotType = nil;
			if culture.GetSlotType then
				local _, srow = RowName(GameInfo.GovernmentSlots, culture:GetSlotType(i));
				slotType = srow and srow.GovernmentSlotType;
			end
			Emit("policy_changed", {
				{"slot", i}, {"slot_type", slotType},
				{"name", (pol ~= nil and pol >= 0) and (RowName(GameInfo.Policies, pol)) or nil},
				{"src", src},
			});
		end
	end
	m_slots = now;
end

-- C07.3: own units that became able to promote (UnitExperience:CanPromote), at turn checks.
local function CheckPromotions(src)
	for _, unit in Me():GetUnits():Members() do
		local id = unit:GetID();
		local exp = unit:GetExperience();
		local ok, can = pcall(function() return exp and exp:CanPromote() end);
		if ok and can == true then
			if not m_ready_units[id] then
				m_ready_units[id] = true;
				Emit("promotion_ready", {
					{"unit_id", id}, {"unit", (RowName(GameInfo.Units, unit:GetType()))}, {"src", src},
				});
			end
		else
			m_ready_units[id] = nil;
		end
	end
end

local function TurnCheck(src)
	DiffPolicies(src);
	local ok, err = pcall(CheckPromotions, src);
	if not ok and not m_errors["promotion_ready"] then
		m_errors["promotion_ready"] = true;
		print("VIC666 Journal error promotion_ready: " .. tostring(err));
	end
end

local function OnGovernmentPolicyChanged(playerID)
	if not IsMe(playerID) then return end
	DiffPolicies("event");
end

-- Events.GovernmentChanged(playerID, governmentIndex)
local function OnGovernmentChanged(playerID)
	if not IsMe(playerID) then return end
	DiffPolicies("government");
end

-- Events.LocalPlayerTurnEnd()
local function OnLocalPlayerTurnEnd()
	TurnCheck("turn_end");
end

-- Events.PlayerTurnActivated(playerID, isFirstTime)
local function OnPlayerTurnActivated(playerID)
	if not IsMe(playerID) then return end
	TurnCheck("turn_start");
end

-- Events.TechBoostTriggered(playerID, techIndex, ...) / CivicBoostTriggered(playerID, civicIndex, ...)
-- Written once per tech or civic.
local function Boost(kind, tbl, playerID, index)
	if not IsMe(playerID) or type(index) ~= "number" or index < 0 then return end
	local key = kind .. ":" .. index;
	if m_boosted[key] then return end
	m_boosted[key] = true;
	Emit(kind .. "_boost", { {"name", (RowName(tbl, index))} });
end

local function OnTechBoostTriggered(playerID, eTech)
	Boost("tech", GameInfo.Technologies, playerID, eTech);
end

local function OnCivicBoostTriggered(playerID, eCivic)
	Boost("civic", GameInfo.Civics, playerID, eCivic);
end

-- Events.ResearchCompleted(playerID, techIndex, isCanceled) / CivicCompleted(playerID, civicIndex, isCanceled)
local function Completed(kind, tbl, playerID, index, canceled)
	if not IsMe(playerID) or canceled or type(index) ~= "number" or index < 0 then return end
	local key = kind .. ":" .. index;
	if m_finished[key] then return end
	m_finished[key] = true;
	Emit(kind == "tech" and "research_completed" or "civic_completed", {
		{"name", (RowName(tbl, index))}, {"boosted", m_boosted[key] == true},
	});
end

local function OnResearchCompleted(playerID, eTech, canceled)
	Completed("tech", GameInfo.Technologies, playerID, eTech, canceled);
end

local function OnCivicCompleted(playerID, eCivic, canceled)
	Completed("civic", GameInfo.Civics, playerID, eCivic, canceled);
end

-- Events.ImprovementAddedToMap(x, y, improvementIndex, ownerID, resource, isPillaged, isWorked)
-- Only the local player's own improvements (builder work); the plot is not read.
local function OnImprovementAddedToMap(x, y, eImprovement, owner, resource, isPillaged)
	if not IsMe(owner) or isPillaged == true or type(eImprovement) ~= "number" or eImprovement < 0 then return end
	local key = tostring(x) .. "," .. tostring(y);
	if m_improved[key] == eImprovement then return end
	m_improved[key] = eImprovement;
	local name, row = RowName(GameInfo.Improvements, eImprovement);
	Emit("improvement_added", {
		{"name", name}, {"type", row and row.ImprovementType}, {"x", x}, {"y", y},
	});
end

-- Events.UnitPromoted(playerID, unitID). Promotion = new entry in the unit's own list.
local function OnUnitPromoted(playerID, unitID)
	if not IsMe(playerID) then return end
	m_ready_units[unitID] = nil;   -- may become able to promote again later
	local unit = Me():GetUnits():FindID(unitID);
	if unit == nil then return end
	local now = PromotionSet(unit);
	local before = m_promos[unitID] or {};
	m_promos[unitID] = now;
	for p in pairs(now) do
		if not before[p] then
			local typeName = RowName(GameInfo.Units, unit:GetType());
			Emit("unit_promoted", {
				{"unit_id", unitID}, {"unit", typeName}, {"unit_name", Text(unit:GetName())},
				{"promo", (RowName(GameInfo.UnitPromotions, p))},
			});
		end
	end
end

-- Events.GovernorPromoted(playerID, governorIndex, promotionIndex)
local function OnGovernorPromoted(playerID, governorID, promotionID)
	if not IsMe(playerID) then return end
	Emit("governor_promoted", {
		{"gov", (RowName(GameInfo.Governors, governorID))},
		{"promo", (RowName(GameInfo.GovernorPromotions, promotionID))},
	});
end

-- Events.Combat(combatResult). Written only if one side belongs to the local player.
local function ComponentLabel(id)
	if id == nil then return nil end
	local isUnit = (ComponentType == nil) or (id.type == ComponentType.UNIT);
	if ComponentType ~= nil and id.type == ComponentType.CITY then
		local city = CityManager and CityManager.GetCity(id.player, id.id);
		return city and CityName(city);
	end
	if ComponentType ~= nil and id.type == ComponentType.DISTRICT then
		return "district";
	end
	if isUnit then
		local unit = UnitManager.GetUnit(id.player, id.id);
		local label = unit and (RowName(GameInfo.Units, unit:GetType()));
		if label and id.player ~= nil and id.id ~= nil then
			m_labels[id.player .. ":" .. id.id] = label;
		end
		return label;
	end
	return nil;
end

local function OnCombat(result)
	local P = CombatResultParameters;
	local att, def = result[P.ATTACKER], result[P.DEFENDER];
	local aID, dID = att and att[P.ID], def and def[P.ID];
	local side = nil;
	if aID and aID.player == m_me then side = "attacker"
	elseif dID and dID.player == m_me then side = "defender" end
	if side == nil then return end
	local function dead(t)
		local maxHP, fin = t and t[P.MAX_HIT_POINTS], t and t[P.FINAL_DAMAGE_TO];
		return type(maxHP) == "number" and type(fin) == "number" and maxHP > 0 and fin >= maxHP;
	end
	local outcome = "both_survived";
	if dead(def) then outcome = "defender_killed" elseif dead(att) then outcome = "attacker_killed" end
	local loc = result[P.LOCATION];
	Emit("combat", {
		{"src", "combat"}, {"side", side},
		{"attacker", ComponentLabel(aID)}, {"defender", ComponentLabel(dID)},
		{"result", outcome}, {"x", loc and loc.x}, {"y", loc and loc.y},
	});
end

-- Events.UnitKilledInCombat(killedPlayerID, killedUnitID, killerPlayerID, killerUnitID)
-- Field meaning here: attacker = killer, defender = killed unit.
local function OnUnitKilledInCombat(killedPlayer, killedUnit, killerPlayer, killerUnit)
	local result;
	if killedPlayer == m_me then result = "my_unit_lost"
	elseif killerPlayer == m_me then result = "enemy_unit_killed"
	else return end
	local function label(p, u)
		if p == nil or u == nil or p < 0 or u < 0 then return nil end
		local unit = UnitManager.GetUnit(p, u);
		local label = unit and (RowName(GameInfo.Units, unit:GetType()));
		-- The killed unit is usually gone already: use the type Events.Combat showed.
		return label or m_labels[p .. ":" .. u];
	end
	Emit("combat", {
		{"src", "killed"}, {"attacker", label(killerPlayer, killerUnit)},
		{"defender", label(killedPlayer, killedUnit)}, {"result", result},
	});
end

-- Events.NotificationAdded(playerID, notificationID)
-- C07.3: the local player's own notifications, as the notification panel shows them
-- (NotificationManager.Find, GetTypeName, GetSummary / GetMessage, GetLocation).
-- Per-turn prompts are left out. Location only if the plot is revealed to the local player.
local NOTIFY_SKIP = {
	NOTIFICATION_COMMAND_UNITS = true, NOTIFICATION_CHOOSE_CITY_PRODUCTION = true,
	NOTIFICATION_CHOOSE_TECH = true, NOTIFICATION_CHOOSE_CIVIC = true,
	NOTIFICATION_FILL_CIVIC_SLOT = true, NOTIFICATION_CHOOSE_PANTHEON = true,
	NOTIFICATION_CONSIDER_GOVERNMENT_CHANGE = true, NOTIFICATION_GIVE_INFLUENCE_TOKEN = true,
};

local function Call(obj, method)
	if obj == nil or obj[method] == nil then return nil end
	local ok, a, b = pcall(obj[method], obj);
	if ok then return a, b end
	return nil;
end

local function OnNotificationAdded(playerID, notificationID)
	if not IsMe(playerID) or notificationID == nil or m_notified[notificationID] then return end
	if NotificationManager == nil or NotificationManager.Find == nil then return end
	local n = NotificationManager.Find(playerID, notificationID);
	if n == nil then return end
	m_notified[notificationID] = true;
	local typeName = Call(n, "GetTypeName");
	if type(typeName) ~= "string" or NOTIFY_SKIP[typeName] then return end
	local text = ShortText(Call(n, "GetSummary")) or ShortText(Call(n, "GetMessage"));
	local key = GetDisplayTurn() .. ":" .. typeName .. ":" .. tostring(text);
	if m_notified[key] then return end
	m_notified[key] = true;
	local x, y = nil, nil;
	if Call(n, "IsLocationValid") == true then
		local lx, ly = Call(n, "GetLocation");
		local vis = PlayersVisibility[m_me];
		if type(lx) == "number" and type(ly) == "number" and vis ~= nil and vis:IsRevealed(lx, ly) then
			x, y = lx, ly;
		end
	end
	Emit("notification", { {"ntype", typeName}, {"text", text}, {"x", x}, {"y", y} });
end

-- Events.RandomEventOccurred(randomEventType, severity, x, y, mitigationLevel, ...)
-- (Gathering Storm: floods, storms, eruptions). Written only on a plot revealed to the local player.
local function OnRandomEventOccurred(eType, severity, x, y)
	local vis = PlayersVisibility[m_me];
	if type(x) ~= "number" or type(y) ~= "number" or vis == nil or not vis:IsRevealed(x, y) then return end
	local name, row = nil, nil;
	if GameInfo.RandomEvents ~= nil then name, row = RowName(GameInfo.RandomEvents, eType) end
	Emit("random_event", {
		{"name", name}, {"event_type", row and row.RandomEventType}, {"severity", severity},
		{"x", x}, {"y", y},
	});
end

-- ---------------------------------------------------------------------------
-- Load: events fired while the map is rebuilt (existing cities, districts)
-- are ignored; the local player's own state is snapshotted instead.
-- ---------------------------------------------------------------------------
local function OnLoadScreenClose()
	if m_ready or not SinglePlayer() then return end
	local id = Game.GetLocalPlayer();
	if id == nil or id < 0 or Players[id] == nil then return end   -- hold output
	m_me = id;
	local ok, err = pcall(Snapshot);
	if not ok then
		print("VIC666 Journal error snapshot: " .. tostring(err));
	end
	m_ready = true;
	print(MARKER);
	print(BUILD);
	Emit("journal_start", {});
end

-- ---------------------------------------------------------------------------
function Initialize()
	Events.LoadScreenClose.Add(OnLoadScreenClose);
	local handlers = {
		{"CityAddedToMap",               OnCityAddedToMap},
		{"DistrictAddedToMap",           OnDistrictAddedToMap},
		{"CityProductionChanged",        OnCityProductionChanged},
		{"CityProductionCompleted",      OnCityProductionCompleted},
		{"GoodyHutReward",               OnGoodyHutReward},
		{"NaturalWonderRevealed",        OnNaturalWonderRevealed},
		{"DiplomacyMeet",                OnDiplomacyMeet},
		{"DiplomacyRelationshipChanged", OnDiplomacyRelationshipChanged},
		{"PantheonFounded",              OnPantheonFounded},
		{"ResearchChanged",              OnResearchChanged},
		{"CivicChanged",                 OnCivicChanged},
		{"GovernmentPolicyChanged",      OnGovernmentPolicyChanged},
		{"GovernmentChanged",            OnGovernmentChanged},
		{"LocalPlayerTurnEnd",           OnLocalPlayerTurnEnd},
		{"PlayerTurnActivated",          OnPlayerTurnActivated},
		{"TechBoostTriggered",           OnTechBoostTriggered},
		{"CivicBoostTriggered",          OnCivicBoostTriggered},
		{"ResearchCompleted",            OnResearchCompleted},
		{"CivicCompleted",               OnCivicCompleted},
		{"ImprovementAddedToMap",        OnImprovementAddedToMap},
		{"NotificationAdded",            OnNotificationAdded},
		{"RandomEventOccurred",          OnRandomEventOccurred},
		{"UnitPromoted",                 OnUnitPromoted},
		{"GovernorPromoted",             OnGovernorPromoted},
		{"Combat",                       OnCombat},
		{"UnitKilledInCombat",           OnUnitKilledInCombat},
	};
	for _, h in ipairs(handlers) do
		local ev = Events[h[1]];
		if ev ~= nil then
			ev.Add(Safe(h[1], h[2]));
		else
			print("VIC666 Journal missing event " .. h[1]);
		end
	end
end
Initialize();
