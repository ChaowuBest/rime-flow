-- Timing probe for eval/perf_replay.py --probe. It is installed as lua/mixed_split.lua and
-- loads the unchanged module under test as mixed_split_real, so any version can be measured.
-- It times the native split call, each host query and candidate fetch, and the time each
-- coroutine (translator or filter) actually runs; time spent waiting at `yield` is excluded.
-- Each line of mixed-input/perf.log: tag, event, length, microseconds, second figure, count.
-- The tag is the context property perf_seq, set by the replay before each step.
local root = rime_api.get_user_data_dir() .. '/mixed-input'
local clock = package.loadlib(root .. '/perf_clock.dll', 'luaopen_perf_clock')()
local log = io.open(root .. '/perf.log', 'a')
log:setvbuf('full')
local tag = '-'

local function out(event, len, us, us2, n)
    log:write(tag, '\t', event, '\t', len or 0, '\t', string.format('%.1f', us or 0), '\t',
              string.format('%.1f', us2 or 0), '\t', n or 0, '\n')
end

-- Running time per coroutine. `yield` hands control to Rime, which may run other
-- translators before resuming, so the clock stops while a coroutine waits there.
-- A filter is usually abandoned once Rime has a full page, so each coroutine also writes its
-- running total whenever it yields; the replay keeps the last line per call.
-- Weak keys: an abandoned filter coroutine must stay collectable, or the heap the garbage
-- collector walks grows with every key.
local running = setmetatable({}, { __mode = 'k' })
local report
local real_yield = yield
yield = function(...)
    local a = running[coroutine.running()]
    if a then
        a.us = a.us + clock() - a.t
        report(a)
    end
    local r = table.pack(real_yield(...))
    if a then a.t = clock() end
    return table.unpack(r, 1, r.n)
end

-- Counters of nested work; a timed coroutine reports what ran inside it.
local inner = { split = 0, split_n = 0, query = 0, query_n = 0, iter = 0, iter_n = 0, up = 0, up_n = 0 }
local function snapshot()
    local s = {}
    for k, v in pairs(inner) do s[k] = v end
    return s
end

local function timed_split(split)
    return function(input)
        local t = clock()
        local r = split(input)
        local us = clock() - t
        inner.split, inner.split_n = inner.split + us, inner.split_n + 1
        local lines, pieces = 0, 0
        for line in (r or ''):gmatch('[^\n]+') do
            lines = lines + 1
            for _ in line:gmatch('\tP:') do pieces = pieces + 1 end
        end
        out('split', #input, us, pieces, lines)
        return r
    end
end

local function timed_translation(t, code)
    local proxy = {}
    function proxy.iter()
        local f, s, c = t:iter()
        local n, us = 0, 0
        return function(_, ctrl)
            local t0 = clock()
            local cand = f(s, ctrl)
            local d = clock() - t0
            us, n = us + d, n + 1
            inner.iter, inner.iter_n = inner.iter + d, inner.iter_n + 1
            if cand == nil then out('iter_end', #code, us, 0, n) end
            return cand
        end, s, c
    end
    return setmetatable(proxy, { __index = function(_, k)
        local v = t[k]
        if type(v) == 'function' then return function(_, ...) return v(t, ...) end end
        return v
    end })
end

local function timed_translator(tr)
    local proxy = {}
    function proxy.query(_, code, seg)
        local t0 = clock()
        local t = tr:query(code, seg)
        local d = clock() - t0
        inner.query, inner.query_n = inner.query + d, inner.query_n + 1
        out('query', #code, d, 0, t and 1 or 0)
        return t and timed_translation(t, code)
    end
    return setmetatable(proxy, { __index = function(_, k)
        local v = tr[k]
        if type(v) == 'function' then return function(_, ...) return v(tr, ...) end end
        return v
    end })
end

local real_loadlib, real_translator = package.loadlib, Component.Translator
local function patched(fn, ...)
    package.loadlib = function(path, sym)
        local f = real_loadlib(path, sym)
        if not f or sym ~= 'luaopen_rime_mixed_split' then return f end
        return function(...)
            local split = f(...)
            return split and timed_split(split) or split
        end
    end
    Component.Translator = function(engine, ns, klass)
        local tr = real_translator(engine, ns, klass)
        if tr and klass == 'script_translator' then return timed_translator(tr) end
        return tr
    end
    local ok, err = pcall(fn, ...)
    package.loadlib, Component.Translator = real_loadlib, real_translator
    if not ok then error(err, 0) end
end

local M = require('mixed_split_real')

-- One line per coroutine and call: running time, nested native and host time, and for a
-- filter the time spent pulling candidates from upstream.
local calls = 0
report = function(a)
    local d = {}
    for k, v in pairs(inner) do d[k] = v - a.before[k] end
    out(a.event .. '#' .. a.id, a.len, a.us, d.split + d.query + d.iter, d.query_n)
    out(a.event .. '_inner#' .. a.id, a.len, d.split, d.up, d.up_n)
end

local function timed_body(event, fn, len, ...)
    calls = calls + 1
    local a = { id = calls, event = event, len = len, t = clock(), us = 0, before = snapshot() }
    running[coroutine.running()] = a
    local ok, err = pcall(fn, ...)
    a.us = a.us + clock() - a.t
    running[coroutine.running()] = nil
    report(a)
    if not ok then error(err, 0) end
end

local W = {}
function W.init(env)
    tag = env.engine.context:get_property('perf_seq')
    local t = clock()
    if M.init then patched(M.init, env) end
    out('init', 0, clock() - t, 0, 0)
    env.perf_tag = env.engine.context.property_update_notifier:connect(function(ctx, name)
        if name == 'perf_seq' then tag = ctx:get_property('perf_seq') end
    end)
end

function W.fini(env)
    if env.perf_tag then env.perf_tag:disconnect() end
    if M.fini then M.fini(env) end
    log:flush()
end

function W.func(input, seg, env)
    timed_body('translator', M.func, #input, input, seg, env)
end

if M.F then
    W.F = {}
    for k, v in pairs(M.F) do W.F[k] = v end
    function W.F.func(input, env)
        -- Time spent pulling from `input` is upstream work, counted apart from the filter.
        local up = {}
        function up.iter()
            local f, s, c = input:iter()
            return function(_, ctrl)
                local t0 = clock()
                local cand = f(s, ctrl)
                local d = clock() - t0
                inner.up, inner.up_n = inner.up + d, inner.up_n + 1
                return cand
            end, s, c
        end
        timed_body('filter', M.F.func, #env.engine.context.input,
                   setmetatable(up, { __index = function(_, k)
                       local v = input[k]
                       if type(v) == 'function' then return function(_, ...) return v(input, ...) end end
                       return v
                   end }), env)
    end
    W.F.init, W.F.fini = M.F.init, M.F.fini
end

W.P, W.D = M.P, M.D
return W
