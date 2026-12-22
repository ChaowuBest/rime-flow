-- Run with Lua 5.4 from the project root. No disk or Rime installation required.
local recent = dofile('lua/mixed_recent.lua')
local opened, writes = 0, 0
rime_api = { get_user_data_dir = function() return 'dummy' end }
io.open = function(_, mode)
    opened = opened + 1
    if mode == 'rb' then return nil, 'missing', 2 end
    assert(mode == 'ab')
    return {
        seek = function() return 0 end,
        write = function() writes = writes + 1; return nil, 'disk full', 28 end,
        close = function() return nil, 'disk full', 28 end,
    }
end
local function start(disk)
    local config = {
        get_bool = function(_, name)
            if name == 'mixed_input/recent' then return true end
            if name == 'mixed_input/recent_file' then return disk end
        end,
        get_string = function() end,
        get_int = function() end,
    }
    local prop = ''
    local ctx = {
        get_option = function() return false end,
        get_property = function() return prop end,
        set_property = function(_, _, value) prop = value end,
        commit_notifier = {connect = function() return {disconnect = function() end} end},
    }
    local env = { engine = {schema = {config = config}, context = ctx} }
    recent.init(env)
    return env, ctx
end
local function choose(ctx) recent.confirmed(ctx, {}, {{code = 'ba', text = '把'}}) end
local disk, d = start(true)
local memory, m = start(nil)
local explicit, e = start(false)
choose(e)
assert(opened == 1 and writes == 0 and #memory.settings.store.recent.ba == 1)
recent.fini(explicit)
choose(m)
assert(opened == 1 and writes == 0 and not disk.settings.store.recent.ba)
choose(d)
choose(d)
assert(writes == 1 and #disk.settings.store.recent.ba == 2)
assert(#memory.settings.store.recent.ba == 2)
recent.fini(disk)
choose(m)
assert(opened == 2 and writes == 1)
recent.fini(memory)
print('recent: storage isolation and failed append passed')
