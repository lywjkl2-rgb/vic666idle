-- C07 synthetic fixture for mod/VIC666Journal (plain Lua 5.1, no game files).
-- Usage: lua5.1 mock_journal.lua mod/VIC666Journal/UI/VIC666Journal.lua
-- Prints the journal lines to stdout, then "MOCK step <n>" markers and a final
-- "MOCK violations <n>". check_c07_mock.py validates the output.
local MOD = arg[1] or "mod/VIC666Journal/UI/VIC666Journal.lua"
-- arg[2] = "load_error": C07.5 scenario, a snapshot part fails while envoys, a governor,
-- a government and filled policy slots already exist before the load.
local SCENARIO = arg[2]

-- C07 live: the game's Lua treats bytes 0x80-0x9F and 0xAD as %c (escaped as \u009d, \u008f,
-- \u00ad ... inside Korean text). Emulate that locale for every pattern that uses %c.
do
	local gsub = string.gsub
	string.gsub = function(s, pat, ...)
		if type(pat) == "string" then pat = gsub(pat, "%%c", "%%z\1-\31\127-\159\173") end
		return gsub(s, pat, ...)
	end
end

violations = {}
local function violate(what) table.insert(violations, what) end
local function val(v) return function() return v end end

-- Events -------------------------------------------------------------------
local handlers = {}
Events = setmetatable({}, {__index = function(t, name)
	local ev = {Add = function(fn) handlers[name] = handlers[name] or {}; table.insert(handlers[name], fn) end}
	rawset(t, name, ev); return ev end})
local function fire(name, ...) for _, fn in ipairs(handlers[name] or {}) do fn(...) end end

-- Game config ----------------------------------------------------------------
hotseat = false
GameConfiguration = {IsHotseat = function() return hotseat end, IsAnyMultiplayer = val(false), GetStartTurn = val(0)}
GameCapabilities = {HasCapability = val(false)}
turn = 17
Game = {GetLocalPlayer = val(0), GetCurrentGameTurn = function() return turn end}
ComponentType = {UNIT = 1, CITY = 2, DISTRICT = 3}
CombatResultParameters = {ATTACKER = "A", DEFENDER = "D", ID = "ID", LOCATION = "L",
	MAX_HIT_POINTS = "MAX", FINAL_DAMAGE_TO = "FIN", DAMAGE_TO = "DMG"}
Locale = {Lookup = function(tag) return KO[tag] or tag end}

-- The map, other players' cities/units lists and other visibility must never be touched.
Map = setmetatable({}, {__index = function(_, k) violate("Map." .. k) return function() end end})

-- GameInfo with index, type and hash lookup ------------------------------------
local function tableOf(rows, typeKey)
	local t = {}
	for i, r in ipairs(rows) do
		r.Index = i - 1; r.Hash = 1000 + (r.HashSeed or i); t[i - 1] = r; t[r[typeKey]] = r; t[r.Hash] = r
	end
	return setmetatable(t, {__call = function()
		local i = -1
		return function() i = i + 1; return rows[i + 1] end
	end})
end
KO = {
	LOC_CITY_ARRETIUM = "아레티움", LOC_CITY_ROMA = "로마", LOC_DISTRICT_CAMPUS = "캠퍼스",
	LOC_DISTRICT_CITY_CENTER = "도심", LOC_UNIT_WARRIOR = "전사", LOC_UNIT_SCOUT = "정찰병",
	LOC_BUILDING_MONUMENT = "기념비", LOC_BUILDING_PYRAMIDS = "피라미드", LOC_FEATURE_EVEREST = "에베레스트산",
	LOC_CIV_SCOTLAND = "스코틀랜드", LOC_STATE_NEUTRAL = "중립", LOC_STATE_DENOUNCED = "규탄함",
	LOC_BELIEF_GOD_OF_FORGE = "대장간의 신", LOC_TECH_MINING = "채광", LOC_CIVIC_CRAFTSMANSHIP = "장인정신",
	LOC_POLICY_AGOGE = "아고게", LOC_POLICY_DISCIPLINE = "규율", LOC_PROMO_BATTLECRY = "함성",
	LOC_PROMO_TORTOISE = "거북", LOC_GOV_MAGNUS = "마그누스", LOC_GOVPROMO_GROUNDBREAKER = "선구자",
	LOC_GOODY_GOLD = "금 획득", LOC_QUOTE_CITY = 'Q"uo\\te\n도시', LOC_PROJECT_X = "프로젝트",
	LOC_GOODY_HEAL = "[COLOR_FLOAT_MILITARY]유닛의 체력이 회복되었습니다.[ENDCOLOR]",
	LOC_CITY_KOREAN = "투석병사 난마돌 청동 기술 정부 청사 중립적 신성의 반짝임",
	LOC_TECH_BRONZE = "청동 기술", LOC_CIVIC_POLITICAL = "정치 철학",
	LOC_GOV_OLIGARCHY = "과두제", LOC_GOV_CHIEFDOM = "족장제", LOC_GOV_VICTOR = "빅토르", LOC_CIV_MOHENJO = "모헨조다로",
	LOC_IMP_FARM = "농장", LOC_IMP_MINE = "광산", LOC_RE_FLOOD = "포스강 범람",
}
GameInfo = {
	Districts = tableOf({{DistrictType = "DISTRICT_CITY_CENTER", Name = "LOC_DISTRICT_CITY_CENTER"},
		{DistrictType = "DISTRICT_CAMPUS", Name = "LOC_DISTRICT_CAMPUS", HashSeed = 21}}, "DistrictType"),
	Units = tableOf({{UnitType = "UNIT_WARRIOR", Name = "LOC_UNIT_WARRIOR", HashSeed = 31},
		{UnitType = "UNIT_SCOUT", Name = "LOC_UNIT_SCOUT", HashSeed = 32}}, "UnitType"),
	Buildings = tableOf({{BuildingType = "BUILDING_MONUMENT", Name = "LOC_BUILDING_MONUMENT", HashSeed = 41},
		{BuildingType = "BUILDING_PYRAMIDS", Name = "LOC_BUILDING_PYRAMIDS", IsWonder = true, HashSeed = 42}}, "BuildingType"),
	Projects = tableOf({{ProjectType = "PROJECT_X", Name = "LOC_PROJECT_X", HashSeed = 51}}, "ProjectType"),
	Features = tableOf({{FeatureType = "FEATURE_EVEREST", Name = "LOC_FEATURE_EVEREST"}}, "FeatureType"),
	Civilizations = tableOf({{CivilizationType = "CIVILIZATION_SCOTLAND", Name = "LOC_CIV_SCOTLAND"}}, "CivilizationType"),
	DiplomaticStates = tableOf({{StateType = "DIPLO_STATE_NEUTRAL", Name = "LOC_STATE_NEUTRAL"},
		{StateType = "DIPLO_STATE_DENOUNCED", Name = "LOC_STATE_DENOUNCED"}}, "StateType"),
	Beliefs = tableOf({{BeliefType = "BELIEF_GOD_OF_THE_FORGE", Name = "LOC_BELIEF_GOD_OF_FORGE"}}, "BeliefType"),
	Technologies = tableOf({{TechnologyType = "TECH_MINING", Name = "LOC_TECH_MINING"},
		{TechnologyType = "TECH_BRONZE_WORKING", Name = "LOC_TECH_BRONZE"}}, "TechnologyType"),
	Civics = tableOf({{CivicType = "CIVIC_CRAFTSMANSHIP", Name = "LOC_CIVIC_CRAFTSMANSHIP"},
		{CivicType = "CIVIC_POLITICAL_PHILOSOPHY", Name = "LOC_CIVIC_POLITICAL"}}, "CivicType"),
	Governments = tableOf({{GovernmentType = "GOVERNMENT_CHIEFDOM", Name = "LOC_GOV_CHIEFDOM"},
		{GovernmentType = "GOVERNMENT_OLIGARCHY", Name = "LOC_GOV_OLIGARCHY"}}, "GovernmentType"),
	RandomEvents = tableOf({{RandomEventType = "RANDOM_EVENT_FLOOD_MODERATE", Name = "LOC_RE_FLOOD"}}, "RandomEventType"),
	Improvements = tableOf({{ImprovementType = "IMPROVEMENT_FARM", Name = "LOC_IMP_FARM"},
		{ImprovementType = "IMPROVEMENT_MINE", Name = "LOC_IMP_MINE"}}, "ImprovementType"),
	Policies = tableOf({{PolicyType = "POLICY_AGOGE", Name = "LOC_POLICY_AGOGE"},
		{PolicyType = "POLICY_DISCIPLINE", Name = "LOC_POLICY_DISCIPLINE"}}, "PolicyType"),
	GovernmentSlots = tableOf({{GovernmentSlotType = "SLOT_MILITARY"}, {GovernmentSlotType = "SLOT_ECONOMIC"}}, "GovernmentSlotType"),
	UnitPromotions = tableOf({{UnitPromotionType = "PROMOTION_BATTLECRY", Name = "LOC_PROMO_BATTLECRY"},
		{UnitPromotionType = "PROMOTION_TORTOISE", Name = "LOC_PROMO_TORTOISE"}}, "UnitPromotionType"),
	Governors = tableOf({{GovernorType = "GOVERNOR_THE_RESOURCE_MANAGER", Name = "LOC_GOV_MAGNUS"}}, "GovernorType"),
	GovernorPromotions = tableOf({{GovernorPromotionType = "GOVERNOR_PROMOTION_RESOURCE_MANAGER_GROUNDBREAKER",
		Name = "LOC_GOVPROMO_GROUNDBREAKER"}}, "GovernorPromotionType"),
	GoodyHutSubTypes = tableOf({{SubTypeGoodyHut = "GOODYHUT_SMALL_GOLD", Description = "LOC_GOODY_GOLD", HashSeed = 61},
		{SubTypeGoodyHut = "GOODYHUT_HEAL", Description = "LOC_GOODY_HEAL", HashSeed = 62},
		{SubTypeGoodyHut = "GOODYHUT_NO_TEXT", HashSeed = 63}}, "SubTypeGoodyHut"),
}

-- Local player 0 -----------------------------------------------------------------
local function list(items) return {Members = function() local i = 0
	return function() i = i + 1; if items[i] then return i, items[i] end end end,
	FindID = function(_, id) for _, x in ipairs(items) do if x:GetID() == id then return x end end end} end
local function mkCity(id, nameTag, x, y, hash)
	local c = {id = id, hash = hash or 0}
	function c:GetID() return self.id end
	function c:GetName() return nameTag end
	function c:GetX() return x end
	function c:GetY() return y end
	function c:GetOriginalOwner() return 0 end
	function c:GetBuildQueue() local s = self; return {GetCurrentProductionTypeHash = function() return s.hash end} end
	return c
end
local function mkUnit(owner, id, typeIdx, x, y, promos)
	local u = {owner = owner, id = id, promos = promos}
	function u:GetID() return self.id end
	function u:GetType() return typeIdx end
	function u:GetName() return GameInfo.Units[typeIdx].Name end
	function u:GetX() return x end
	function u:GetY() return y end
	function u:GetExperience() local s = self; return {GetPromotions = function() return s.promos end,
		CanPromote = function() return s.canPromote == true end,
		GetExperiencePoints = function() return s.xp or 0 end,
		GetExperienceForNextLevel = function() return 15 end} end
	return u
end
cities = {mkCity(100, "LOC_CITY_ROMA", 10, 10, 1031)}
units = {mkUnit(0, 200, 0, 12, 11, {0})}
districts = {{GetID = val(9)}}
slots = {[0] = 0, [1] = -1}
techNow, civicNow = -1, -1
diploState = 0   -- what player 1's diplomacy screen shows toward us
local me = {
	GetID = val(0), IsTurnActive = val(true),
	GetCities = function() return list(cities) end,
	GetUnits = function() return list(units) end,
	GetDistricts = function() return list(districts) end,
	GetTechs = function() return {GetResearchingTech = function() return techNow end} end,
	GetCulture = function() return {
		GetProgressingCivic = function() return civicNow end,
		GetNumPolicySlots = val(2),
		GetCurrentGovernment = function() return govNow end,
		GetSlotPolicy = function(_, i) return slots[i] end,
		GetSlotType = function(_, i) return i end} end,
	GetGovernors = function() return {GetGovernorList = function()
		local out = {}
		for _, g in ipairs(governors) do
			table.insert(out, {GetType = function() return g.t end, IsEstablished = function() return g.est end,
				GetAssignedCity = function() return g.city and Players[0]:GetCities():FindID(g.city) or nil end})
		end
		return out end} end,
	GetTreasury = function() return {GetGoldBalance = function() return gold end} end,
	GetDiplomacy = function() return {HasMet = function(_, id) return id == 1 or (metCS and id == 6) end,
		IsAtWarWith = function(_, id) return false end} end,
}
-- Other players: only the methods the diplomacy screen itself uses are allowed.
govNow, gold, governors, metCS = -1, 100.5, {}, false
csEnvoys, csSuzerain = 0, -1
local function other(id, major)
	return setmetatable({GetID = val(id), IsMajor = val(major),
		GetDiplomaticAI = function() return {GetDiplomaticStateIndex = function(_, who)
			if who ~= 0 then violate("state toward non-local " .. tostring(who)) end
			return diploState end} end},
		{__index = function(_, k) violate("Players[" .. id .. "]." .. k) return function() return list({}) end end})
end
Players = {[0] = me, [1] = other(1, true), [2] = other(2, true), [5] = other(5, false), [6] = other(6, false)}
-- The city-state screen's own read: envoys toward the local player and the suzerain.
rawset(Players[6], "GetInfluence", function() return {
	GetTokensReceived = function(_, who) if who ~= 0 then violate("tokens toward " .. tostring(who)) end return csEnvoys end,
	GetSuzerain = function() return csSuzerain end} end)
PlayerConfigurations = setmetatable({[1] = {GetCivilizationShortDescription = val("LOC_CIV_SCOTLAND")},
	[6] = {GetCivilizationShortDescription = val("LOC_CIV_MOHENJO")}},
	{__index = function(_, k) violate("PlayerConfigurations[" .. tostring(k) .. "]") end})
PlayersVisibility = setmetatable({[0] = {IsRevealed = function(_, x, y) return x < 5 end}},
	{__index = function(_, k) violate("PlayersVisibility[" .. tostring(k) .. "]") end})
enemyUnits = {[1] = {[900] = mkUnit(1, 900, 1, 13, 11, {})}}
inCombat = false
UnitManager = {GetUnit = function(p, id)
	if p ~= 0 and not inCombat then violate("UnitManager.GetUnit other outside combat") end
	if p == 0 then return me:GetUnits():FindID(id) end
	return enemyUnits[p] and enemyUnits[p][id] end}
CityManager = {GetCity = function(p, id) return p == 0 and me:GetCities():FindID(id) or nil end}

local function step(n) print("MOCK step " .. n) end
dofile(MOD)

if SCENARIO == "load_error" then
	metCS, csEnvoys, csSuzerain = true, 2, 0
	governors = {{t = 0, est = true, city = 100}}
	govNow = 1
	slots = {[0] = 1, [1] = 0}
	local getUnits = me.GetUnits
	me.GetUnits = function() error("units not ready") end
	step(1)  -- load: one snapshot part fails, the others are known
	fire("LoadScreenClose")
	me.GetUnits = getUnits
	step(2)  -- first turn checks: nothing that existed before the load is written
	fire("PlayerTurnActivated", 0, true)
	fire("LocalPlayerTurnEnd")
	step(3)  -- a real change after the load is still written
	csEnvoys = 3
	fire("PlayerTurnActivated", 0, true)
	print("MOCK violations " .. #violations)
	for _, v in ipairs(violations) do print("MOCK violation " .. v) end
	os.exit(0)
end

step(1)  -- map rebuild before the load screen closes: ignored
fire("CityAddedToMap", 0, 100, 10, 10)
fire("ResearchChanged", 0, 0)
step(2)  -- load screen closes: snapshot, marker, journal_start
fire("LoadScreenClose")
step(3)  -- known city again, other player's city: nothing
fire("CityAddedToMap", 0, 100, 10, 10)
fire("CityAddedToMap", 1, 300, 30, 30)
step(4)  -- new own city
table.insert(cities, mkCity(101, "LOC_CITY_ARRETIUM", 17, 34, 0))
fire("CityAddedToMap", 0, 101, 17, 34)
step(5)  -- district: once; city center skipped; other player skipped
fire("DistrictAddedToMap", 0, 50, 101, 18, 34, 1, 0)
fire("DistrictAddedToMap", 0, 50, 101, 18, 34, 1, 0)
fire("DistrictAddedToMap", 0, 51, 101, 17, 34, 0, 100)
fire("DistrictAddedToMap", 1, 52, 300, 31, 30, 1, 0)
step(6)  -- production change: once per item; other player skipped; wonder category
cities[2].hash = 1031
fire("CityProductionChanged", 0, 101)
fire("CityProductionChanged", 0, 101)
fire("CityProductionChanged", 1, 300)
cities[1].hash = 1042
fire("CityProductionChanged", 0, 100)
step(7)  -- completion; cancel skipped; same item again is written after completion
fire("CityProductionCompleted", 0, 101, 0, 0, false, 0)
fire("CityProductionCompleted", 0, 101, 1, 0, true, 0)
fire("CityProductionChanged", 0, 101)
step(8)  -- goody hut by own unit 200 at (12, 11)
fire("GoodyHutReward", 0, 200, 777, 1061)
fire("GoodyHutReward", 1, 900, 777, 1061)
step(9)  -- natural wonder: revealed plot only
fire("NaturalWonderRevealed", 3, 4, 0, true)
fire("NaturalWonderRevealed", 9, 9, 0, false)
step(10) -- meet: AI-AI skipped, once per player
fire("DiplomacyMeet", 1, 2)
fire("DiplomacyMeet", 0, 1)
fire("DiplomacyMeet", 1, 0)
step(11) -- relationship: AI-AI skipped, double fire collapsed, change written, unmet skipped
fire("DiplomacyRelationshipChanged", 1, 2)
fire("DiplomacyRelationshipChanged", 0, 1)
fire("DiplomacyRelationshipChanged", 1, 0)
diploState = 1
fire("DiplomacyRelationshipChanged", 1, 0)
fire("DiplomacyRelationshipChanged", 0, 2)
step(12) -- pantheon, research, civic
fire("PantheonFounded", 1, 0)
fire("PantheonFounded", 0, 0)
techNow = 0; fire("ResearchChanged", 0, 0); fire("ResearchChanged", 0, 0); fire("ResearchChanged", 1, 0)
civicNow = 0; fire("CivicChanged", 0, 0); fire("CivicChanged", 0, 0)
step(13) -- policy: slot 1 filled, then slot 0 emptied
slots[1] = 1; fire("GovernmentPolicyChanged", 0, 1)
slots[0] = -1; fire("GovernmentPolicyChanged", 0, 0)
fire("GovernmentPolicyChanged", 1, 0)
fire("LocalPlayerTurnEnd")   -- C07.4: written at the turn check, not on the event
step(14) -- unit promotion: only the new promotion
units[1].promos = {0, 1}; fire("UnitPromoted", 0, 200); fire("UnitPromoted", 1, 900)
step(15) -- governor
fire("GovernorPromoted", 0, 0, 0); fire("GovernorPromoted", 1, 0, 0)
step(16) -- combat: mine written, AI-AI skipped, kill event
inCombat = true
local P = CombatResultParameters
fire("Combat", {[P.ATTACKER] = {[P.ID] = {player = 0, id = 200, type = 1}, MAX = 100, FIN = 20},
	[P.DEFENDER] = {[P.ID] = {player = 1, id = 900, type = 1}, MAX = 100, FIN = 100}, [P.LOCATION] = {x = 13, y = 11}})
fire("Combat", {[P.ATTACKER] = {[P.ID] = {player = 1, id = 900, type = 1}, MAX = 100, FIN = 0},
	[P.DEFENDER] = {[P.ID] = {player = 2, id = 1, type = 1}, MAX = 100, FIN = 50}, [P.LOCATION] = {x = 40, y = 40}})
local dead = enemyUnits[1][900]
enemyUnits[1][900] = nil   -- as in the game: the killed unit is gone before the kill event
fire("UnitKilledInCombat", 1, 900, 0, 200)
fire("UnitKilledInCombat", 2, 1, 1, 900)
enemyUnits[1][900] = dead
inCombat = false
step(17) -- JSON escaping of a name with quote, backslash and newline
table.insert(cities, mkCity(102, "LOC_QUOTE_CITY", 20, 20, 0))
fire("CityAddedToMap", 0, 102, 20, 20)
step(18) -- a failing handler is reported once and does not stop the others
local saved = GameInfo.Technologies
GameInfo.Technologies = setmetatable({}, {__index = function() error("boom") end})
techNow = 5; fire("ResearchChanged", 0, 5); fire("ResearchChanged", 0, 6)
GameInfo.Technologies = saved
fire("CivicChanged", 0, -1)
fire("GovernorPromoted", 0, 0, 0)
step(19) -- hotseat: nothing at all
hotseat = true
fire("GovernorPromoted", 0, 0, 0)
fire("CityProductionChanged", 0, 100)
hotseat = false
step(20) -- C07.1: Korean text with bytes 0x80-0x9F / 0xAD stays raw UTF-8
table.insert(cities, mkCity(103, "LOC_CITY_KOREAN", 21, 21, 0))
fire("CityAddedToMap", 0, 103, 21, 21)
step(21) -- C07.1: live DistrictAddedToMap arguments (7th = hash), percent from the 9th
fire("DistrictAddedToMap", 0, 60, 101, 18, 33, 1, -1851407529, -12345, 0, 0, false)
fire("DistrictAddedToMap", 0, 61, 101, 19, 37, 1, -1851407529)
step(22) -- C07.1: reward markup removed, sub type kept, sub type without text
fire("GoodyHutReward", 0, 200, 777, 1062)
fire("GoodyHutReward", 0, 200, 777, 1063)
fire("GoodyHutReward", 0, 200, 777, 9999)
step(23) -- C07.2: builder improvements, boosts, completions, policy diff at turn end, duplicate completion
fire("ImprovementAddedToMap", 5, 5, 0, 0, -1, false, false)
fire("ImprovementAddedToMap", 5, 5, 0, 0, -1, false, false)
fire("ImprovementAddedToMap", 6, 6, 1, 0, -1, false, false)
fire("ImprovementAddedToMap", 7, 7, 0, 1, -1, false, false)
fire("ImprovementAddedToMap", 8, 8, 0, 0, -1, true, false)
fire("TechBoostTriggered", 0, 1, 50, 0); fire("TechBoostTriggered", 0, 1, 50, 0); fire("TechBoostTriggered", 1, 1, 50, 0)
fire("CivicBoostTriggered", 0, 1, 50, 0)
fire("ResearchCompleted", 0, 1, false); fire("ResearchCompleted", 0, 1, false)
fire("ResearchCompleted", 1, 0, false); fire("CivicCompleted", 0, 0, true); fire("CivicCompleted", 0, 0, false)
slots[0] = 1; slots[1] = 0
fire("PlayerTurnActivated", 1, true)
fire("LocalPlayerTurnEnd")
fire("PlayerTurnActivated", 0, true)
fire("GovernmentPolicyChanged", 0, 0)
turn = 24
fire("CityProductionCompleted", 0, 100, 2, 1, false, 0)
fire("CityProductionCompleted", 0, 100, 2, 1, false, 0)
turn = 25
fire("CityProductionCompleted", 0, 100, 2, 1, false, 0)
step(24) -- C07.3: own notifications once (prompts skipped), random event on a revealed plot, promotion ready
notes = {
	[1] = {t = "NOTIFICATION_RANDOM_EVENT_FLOOD", s = "[COLOR_RED]포스강 범람[ENDCOLOR]", loc = {3, 3}},
	[2] = {t = "NOTIFICATION_COMMAND_UNITS", s = "유닛 명령"},
	[3] = {t = "NOTIFICATION_UNIT_PROMOTION_AVAILABLE", s = "진급 가능", loc = {9, 9}},
	[4] = {t = "NOTIFICATION_RANDOM_EVENT_FLOOD", s = "[COLOR_RED]포스강 범람[ENDCOLOR]", loc = {3, 3}},
	[5] = {t = "NOTIFICATION_LONG", m = string.rep("가", 120)},
}
NotificationManager = {Find = function(p, id)
	if p ~= 0 then violate("NotificationManager.Find other " .. tostring(p)) end
	local d = notes[id]
	if d == nil then return nil end
	return {GetTypeName = function() return d.t end, GetSummary = function() return d.s end,
		GetMessage = function() return d.m end, IsLocationValid = function() return d.loc ~= nil end,
		GetLocation = function() return d.loc[1], d.loc[2] end}
end}
fire("NotificationAdded", 0, 1); fire("NotificationAdded", 0, 1); fire("NotificationAdded", 0, 2)
fire("NotificationAdded", 0, 3); fire("NotificationAdded", 0, 4); fire("NotificationAdded", 1, 1)
fire("NotificationAdded", 0, 5)
fire("RandomEventOccurred", 0, 2, 3, 3, 0); fire("RandomEventOccurred", 0, 2, 9, 9, 0)
units[1].canPromote = true
fire("LocalPlayerTurnEnd"); fire("PlayerTurnActivated", 0, true)
units[1].promos = {0, 1, 1}; fire("UnitPromoted", 0, 200)
units[1].canPromote = false; fire("PlayerTurnActivated", 0, true)
step(25) -- C07.4: transient empty slot ignored, government, envoys/suzerain, governor, tile, xp promotion, long text
slots[0] = -1; fire("GovernmentPolicyChanged", 0, 0); slots[0] = 1; fire("GovernmentPolicyChanged", 0, 0)
govNow = 1; fire("GovernmentChanged", 0, 1); fire("GovernmentChanged", 0, 1)
metCS = true; csEnvoys = 1; fire("InfluenceGiven", 0, 6)
csEnvoys = 3; csSuzerain = 0; fire("LocalPlayerTurnEnd")
fire("PlayerTurnActivated", 0, true)
table.insert(governors, {t = 0, est = false, city = 101}); fire("GovernorAssigned", 0, 0)
fire("GovernorAssigned", 0, 0)
gold = 60.2; fire("CityTileOwnershipChanged", 0, 100)
fire("CityTileOwnershipChanged", 1, 300)
table.insert(units, mkUnit(0, 201, 1, 12, 12, {})); units[2].xp = 15
fire("PlayerTurnActivated", 0, true)
notes[6] = {t = "NOTIFICATION_PRIDE_MOMENT_RECORDED", s = "백성들이 역사적 순간을 기념합니다! " .. string.rep("모헨조다로의 지배자가 ", 12)}
fire("NotificationAdded", 0, 6)
step(26) -- C07.5: governor established in the same city, government change without its event
governors[1].est = true
fire("PlayerTurnActivated", 0, true)
fire("LocalPlayerTurnEnd")
govNow = 0
fire("LocalPlayerTurnEnd")
fire("GovernmentChanged", 0, 0)
print("MOCK violations " .. #violations)
for _, v in ipairs(violations) do print("MOCK violation " .. v) end
