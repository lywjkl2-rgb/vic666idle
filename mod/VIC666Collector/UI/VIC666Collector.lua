-- ===========================================================================
-- VIC666Collector.lua  (vic666idle C01, v0.1)
-- Read-only. At the local player's turn start, prints one line to Lua.log:
--   VIC666|{"v":1,"kind":"turn_start","turn":<int>,"cities":<int>}
-- Reads only: the game turn, the local player's id, and the local player's
-- own city count. Never reads other players, never changes game state.
-- ===========================================================================

local PREFIX  = "VIC666|";
local VERSION = 1;

-- Last turn printed in this UI context. The context is rebuilt on every game
-- load, so a reload prints the same turn again (by design: the collector
-- starts a new run segment). Within one load, the same turn prints once.
local m_lastPrintedTurn = -1;

-- ---------------------------------------------------------------------------
-- Turn number as shown in the top panel.
-- Same formula as Base/Assets/UI/TopPanel.lua RefreshTurnsRemaining().
-- ---------------------------------------------------------------------------
local function GetDisplayTurn()
	local turn = Game.GetCurrentGameTurn();
	if GameCapabilities.HasCapability("CAPABILITY_DISPLAY_NORMALIZED_TURN") then
		turn = (turn - GameConfiguration.GetStartTurn()) + 1;
	end
	return turn;
end

-- ---------------------------------------------------------------------------
-- Local player object, or nil while no local player is set.
-- ---------------------------------------------------------------------------
local function GetLocalPlayerObject()
	local playerID = Game.GetLocalPlayer();
	if playerID == nil or playerID < 0 then
		return nil;
	end
	return Players[playerID];
end

local function IsNonNegativeInteger(n)
	return type(n) == "number" and n >= 0 and n == math.floor(n);
end

-- ---------------------------------------------------------------------------
local function PrintTurnStart()
	-- Single player scope: in hotseat the local player switches every turn.
	if GameConfiguration.IsHotseat() then
		return;
	end

	local pPlayer = GetLocalPlayerObject();
	if pPlayer == nil then
		return;   -- No local player yet: hold output.
	end

	local turn = GetDisplayTurn();
	if not IsNonNegativeInteger(turn) or turn == m_lastPrintedTurn then
		return;
	end

	local cities = pPlayer:GetCities():GetCount();
	if not IsNonNegativeInteger(cities) then
		return;
	end

	m_lastPrintedTurn = turn;
	print(string.format('%s{"v":%d,"kind":"turn_start","turn":%d,"cities":%d}',
		PREFIX, VERSION, turn, cities));
end

-- ---------------------------------------------------------------------------
function OnLocalPlayerTurnBegin()
	PrintTurnStart();
end

-- The turn can begin before this UI context exists (turn 1 of a new game,
-- or loading a save). Base/Assets/UI/Popups/PlayerChange.lua handles that
-- case the same way: on LoadScreenClose, check IsTurnActive().
function OnLoadScreenClose()
	local pPlayer = GetLocalPlayerObject();
	if pPlayer ~= nil and pPlayer:IsTurnActive() then
		PrintTurnStart();
	end
end

-- ---------------------------------------------------------------------------
function Initialize()
	Events.LocalPlayerTurnBegin.Add(OnLocalPlayerTurnBegin);
	Events.LoadScreenClose.Add(OnLoadScreenClose);
	-- Load marker without the VIC666| prefix, so the collector ignores it.
	print("vic666 collector loaded (C01 v0.1)");
end
Initialize();
