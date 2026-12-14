-- Single-player campaign bridge. No network, dynamic code, arbitrary paths or RNG calls.
local state_file = "strategy_3k_state.json"
local request_file = "strategy_3k_request.txt"
local session, revision, previous, receipt, last_write
local started = false
local array_mt = {}

local function quote(value)
    return '"' .. value:gsub('[%z\1-\31\\"]', function(c)
        if c == '"' or c == "\\" then return "\\" .. c end
        return string.format("\\u%04x", string.byte(c))
    end) .. '"'
end

-- Stable ordering keeps the revision unchanged while the world is unchanged.
local function json(value)
    local kind = type(value)
    if kind == "string" then return quote(value) end
    if kind == "boolean" then return tostring(value) end
    if kind == "number" then
        if value ~= value or math.abs(value) == math.huge then return "null" end
        return string.format("%.0f", value)
    end
    if kind ~= "table" then return "null" end
    local parts = {}
    if getmetatable(value) == array_mt then
        for i, v in ipairs(value) do parts[i] = json(v) end
        return "[" .. table.concat(parts, ",") .. "]"
    end
    for k, v in pairs(value) do parts[#parts + 1] = quote(k) .. ":" .. json(v) end
    table.sort(parts)
    return "{" .. table.concat(parts, ",") .. "}"
end

local function valid(obj)
    return obj and not obj:is_null_interface()
end

local function capture(model, faction)
    local current = model:world():whose_turn_is_it()
    local battle = model:pending_battle()
    local state = {
        single_player = true,
        campaign = model:campaign_name(),
        turn = model:turn_number(),
        year = model:calendar_year(),
        season = model:season(),
        faction = faction:name(),
        player_turn = valid(current) and current:name() == faction:name()
            and model:is_player_turn() or false,
        pending_battle = valid(battle) and battle:is_active() or false,
        treasury = faction:treasury(),
        projected_net_income = faction:projected_net_income(),
        trade_routes = faction:number_of_trade_routes(),
        research_idle = faction:research_queue_idle(),
        research_cooldown = faction:get_tech_research_cooldown(),
        regions = setmetatable({}, array_mt),
        armies = setmetatable({}, array_mt)
    }
    -- Handles live only for this callback. Never expose objects from other factions.
    local centers = {focus_region = {}, focus_army = {}}
    local regions = faction:region_list()
    for i = 0, regions:num_items() - 1 do
        local region = regions:item_at(i)
        if valid(region) then
            local settlement = region:settlement()
            if valid(settlement) then
                local key = region:name()
                state.regions[#state.regions + 1] = {
                    key = key, province = region:province_name(), order = region:public_order(),
                    buildings = region:num_buildings(), capital = region:is_province_capital(),
                    x = settlement:logical_position_x(), y = settlement:logical_position_y()
                }
                centers.focus_region[key] = settlement
            end
        end
    end
    local armies = faction:military_force_list()
    for i = 0, armies:num_items() - 1 do
        local army = armies:item_at(i)
        if valid(army) and army:has_general() and not army:is_armed_citizenry() then
            local general = army:general_character()
            if valid(general) then
                local cqi = army:command_queue_index()
                state.armies[#state.armies + 1] = {
                    cqi = cqi, general = general:generation_template_key(),
                    stance = army:active_stance(), units = army:unit_list():num_items(),
                    movement_pct = general:action_points_remaining_percent(),
                    x = general:logical_position_x(), y = general:logical_position_y(),
                    upkeep = army:upkeep(), replenishing = army:is_replenishing()
                }
                centers.focus_army[tostring(cqi)] = general
            end
        end
    end
    return state, centers
end

local function apply(name, arg, state, centers, faction)
    if not state.player_turn or state.pending_battle then return false, "not_ready" end
    if name == "end_turn" and arg == "yes" then
        cm:modify_scripting():end_turn()
        return true, "end_turn_requested"
    end
    if name == "begin_research" and state.research_idle and state.research_cooldown == 0 then
        local target = cm:modify_model():get_modify_faction(faction)
        if target:begin_tech_research(arg) then return true, "started" end
        return false, "research_refused"
    end
    local target = centers[name] and centers[name][arg]
    if target then
        local _, _, distance, bearing, height = cm:get_camera_position()
        cm:set_camera_position(target:display_position_x(), target:display_position_y(),
            distance, bearing, height)
        return true, "camera_requested"
    end
    return false, "action_unavailable"
end

local function read_request()
    local f = io.open(request_file, "rb")
    if not f then return end
    local line = f:read(321)
    f:close()
    if not line or #line > 320 then return end
    return line:match("^sg3k%-1 ([%d_]+) (%d+) (%x+) (%d+) ([a-z_]+) ([%w_.%-]+)\n$")
end

local function tick()
    local model = cm:query_model()
    if not valid(model) or model:is_multiplayer() then return end
    local faction = model:local_faction()
    if not valid(faction) or not faction:is_human() or faction:is_dead() then return end
    local now = os.time()
    local state, centers = capture(model, faction)
    local encoded = json(state)
    local changed = previous ~= encoded
    if changed then
        revision = revision + 1
        previous = encoded
    end
    local sid, rev, nonce, expiry, name, arg = read_request()
    if sid == session and #nonce == 24 and #arg <= 160 and
            (not receipt or receipt.nonce ~= nonce) then
        local accepted, status = false, "stale_revision"
        if tonumber(expiry) < now or tonumber(expiry) > now + 5 then
            status = "expired"
        elseif tonumber(rev) == revision then
            -- Consume before calling the game. Even a failed acknowledgement cannot
            -- cause a second call for this revision.
            revision = revision + 1
            local ok
            ok, accepted, status = pcall(apply, name, arg, state, centers, faction)
            if not ok then accepted, status = false, "game_api_error" end
            if accepted then
                -- This receipt describes dispatch. Block more orders on the old view.
                state.player_turn = false
                encoded = json(state)
                previous = nil
            end
        end
        receipt = {nonce = nonce, accepted = accepted, status = status}
        changed = true
    end
    if not changed and last_write == now then return end
    local envelope = '{"protocol":"sg3k-1","session":' .. quote(session)
        .. ',"revision":' .. json(revision) .. ',"timestamp":' .. json(now)
        .. ',"receipt":' .. json(receipt) .. ',"state":' .. encoded .. '}\n'
    local f = io.open(state_file, "wb")
    if not f then error("snapshot not writable") end
    local ok = f:write(envelope)
    f:close()
    if not ok then error("snapshot write failed") end
    last_write = now
end

local warned = false
local function poll()
    local ok = pcall(tick)
    if not ok and not warned then
        warned = true
        if out then out("strategy_3k: snapshot failed. Check script API and file permissions.") end
    end
end

local function start()
    local model = cm:query_model()
    if not valid(model) or model:is_multiplayer() then return end
    if not io or not io.open or not os or not os.time or not os.clock then
        if out then out("strategy_3k: file or clock APIs unavailable") end
        return
    end
    local now, counter = os.time(), math.floor(os.clock() * 1000000)
    session = string.format("%.0f_%.0f", now, counter)
    revision = now * 1000000 + counter % 1000000
    previous, receipt, last_write = nil, nil, nil
    cm:repeat_callback(poll, 0.5, "strategy_3k_poll")
    poll()
end

-- Support both direct execution and the campaign loader's filename entry point.
function strategy_3k()
    if started then return end
    started = true
    cm:add_first_tick_callback(start)
end

strategy_3k()
