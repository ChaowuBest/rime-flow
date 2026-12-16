-- Recent explicit choices: when the user keeps choosing a candidate below the first one for the
-- same input, it leads that input from then on, whatever the host's long-term order says.
--
-- Only a commit made by selecting counts: a segment whose chosen row was not the first one shown,
-- or, for an input that already has such choices, the first row taken by space (so that a rare
-- slip ages out instead of adding up). Paging, previews, Escape, focus loss (a commit without a
-- selection) and sentences being revised teach nothing. The key is the segment's letters and the
-- chosen text, never a row number. Short words only: at most 4 characters of Chinese or one
-- ASCII word. Off unless the schema sets `mixed_input/recent: true`; `recent_file: false` keeps
-- the choices in memory only. Turning it off leaves the host's order untouched.
local M = {}

local K, CODES, SCAN = 3, 256, 60
-- A runtime option that stops the layer at once, without a redeploy; the file is kept.
local OFF = 'mixed_recent_off'
-- Per input, the last (2K - 1) explicit choices: a text leads with K of them, so one slip
-- among recent choices neither makes nor breaks a preference.
-- Sessions with identical storage and window settings share choices. A context
-- owns its listener and policy. A memory-only context never acquires a file.
local stores, contexts, serial = {}, {}, 0
local LIMIT = 1024 * 1024

local function now(ctx) return os.time() end

local function valid_code(code) return #code <= 24 and code:find("^[a-z][a-z']*$") ~= nil end

local function valid_text(text)
    if text:find('^%w[%w %-%.]*$') then return #text <= 24 end
    if text:find('[%z\1-\127]') then return false end
    local n = utf8.len(text)
    return n ~= nil and n >= 1 and n <= 4
end

local function disabled(ctx)
    return ctx:get_option(OFF) or ctx:get_option('mixed_input_off') or ctx:get_option('ascii_mode')
end

-- Wanxiang puts a space before an English word that follows English; it is the same word.
local function trim(text) return (text:gsub('^%s+', ''):gsub('%s+$', '')) end

local function apply(store, time, code, text, op)
    local recent, order = store.recent, store.order
    local list = recent[code]
    if op == '-' then
        if not list then return end
        for i = #list, 1, -1 do if list[i].text == text then table.remove(list, i) end end
        return
    end
    if not list then
        list = {}
        recent[code] = list
        order[#order + 1] = code
        if #order > CODES then recent[table.remove(order, 1)] = nil end
    end
    list[#list + 1] = { text = text, time = time }
    while #list > store.window do table.remove(list, 1) end
end

-- The text that should lead `code`, if any.
local function leader(settings, code, at)
    local list = settings.store.recent[code]
    if not list then return nil end
    local counts, last = {}, nil
    local from = settings.days > 0 and at - settings.days * 86400 or nil
    for _, e in ipairs(list) do
        if not from or e.time >= from then
            counts[e.text] = (counts[e.text] or 0) + 1
            last = e.text
        end
    end
    if settings.mode == 'streak' then
        local n = 0
        for i = #list, 1, -1 do
            if list[i].text ~= last or (from and list[i].time < from) then break end
            n = n + 1
        end
        return n >= settings.k and last or nil
    end
    for text, n in pairs(counts) do if n >= settings.k then return text end end
    return nil
end

local function parse(line)
    local id, time, code, text, op = line:match("^(%d+%-%d+%-%d+)\t(%d+)\t([^\t]+)\t([^\t]+)\t([+-])\t%.$")
    if id and valid_code(code) and valid_text(text) then return id, tonumber(time), code, text, op end
end

local HEADER = '# mixed_recent v1'

-- Never rotate a live journal. Only the offline tool may replace it.
local function load(store, path)
    local f, _, err = io.open(path, 'rb')
    if not f then
        if err == 2 then store.file = path end -- ENOENT
        return
    end
    local bytes = f:read(LIMIT + 1)
    f:close()
    if not bytes or #bytes > LIMIT then return end
    if not bytes:match('^# mixed_recent v1\r?\n') then return end
    for version in bytes:gmatch('\n(# mixed_recent v[^\r\n]*)') do
        if version ~= HEADER then return end
    end
    local seen = {}
    for line in bytes:gmatch('[^\r\n]+') do
        local id, time, code, text, op = parse(line)
        if id and not seen[id] then
            seen[id] = true
            apply(store, time, code, text, op)
        end
    end
    store.file = path
end

local function remember(store, code, text, time)
    apply(store, time, code, text, '+')
    if not store.file then return end
    local f = io.open(store.file, 'ab')
    if not f then return end
    local size = f:seek('end')
    serial = serial + 1
    local id = ('%d-%d-%d'):format(time, math.random(0, 999999), serial)
    -- Separate this record from any partial tail left by an interrupted append.
    local line = (size == 0 and HEADER or '') .. '\n'
        .. table.concat({ id, time, code, text, '+', '.' }, '\t') .. '\n'
    local ok = size and size + #line <= LIMIT and f:write(line)
    if not f:close() or not ok then store.file = nil end
end

local function on_commit(settings, ctx)
    local segs = ctx.composition:toSegmentation():get_segments()
    local last = segs[#segs]
    -- A commit that no selection triggered, such as focus loss, teaches nothing.
    if not last or (last.status ~= 'kSelected' and last.status ~= 'kConfirmed') then return end
    if disabled(ctx) then return end
    local at = now(ctx)
    for _, s in ipairs(segs) do
        local cand = s:get_selected_candidate()
        if cand and cand.type ~= 'mixed_revise' then
            local code = ctx.input:sub(s.start + 1, s._end)
            local text = trim(cand.text)
            -- Taking the first row of an input that already has choices also counts (unless
            -- recent_confirm is false), so that rare slips age out of the window.
            local counts = s.selected_index > 0 or (settings.confirm and settings.store.recent[code] ~= nil)
            if counts and valid_code(code) and valid_text(text) then remember(settings.store, code, text, at) end
        end
    end
end

-- Called by mixed_split when the user confirms a revised sentence: each piece it did not have
-- before was chosen in the revision. Pieces left as they were teach nothing.
function M.confirmed(ctx, before, after)
    local settings = contexts[ctx:get_property('mixed_recent')]
    if not before or not settings or disabled(ctx) then return end
    local old = {}
    for _, p in ipairs(before) do
        local k = p.code .. '\t' .. p.text
        old[k] = (old[k] or 0) + 1
    end
    local at = now(ctx)
    for _, p in ipairs(after) do
        local k = p.code .. '\t' .. p.text
        if (old[k] or 0) > 0 then
            old[k] = old[k] - 1
        elseif valid_code(p.code) and valid_text(p.text) then
            remember(settings.store, p.code, p.text, at)
        end
    end
end

local function bool(config, name, default)
    local v = config:get_bool('mixed_input/' .. name)
    if v == nil then return default end
    return v
end

function M.init(env)
    local config = env.engine.schema.config
    env.on = bool(config, 'recent', false)
    if not env.on then return end
    local ctx = env.engine.context
    local id = ctx:get_property('mixed_recent')
    if contexts[id] then
        env.settings = contexts[id]
        return
    end
    local settings = {
        mode = config:get_string('mixed_input/recent_mode') == 'streak' and 'streak' or 'count',
        k = math.max(1, math.min(9, config:get_int('mixed_input/recent_k') or K)),
        days = math.max(0, config:get_int('mixed_input/recent_days') or 0),
        confirm = bool(config, 'recent_confirm', true),
    }
    local dir = rime_api.get_user_data_dir()
    local disk = bool(config, 'recent_file', true)
    local key = dir .. (disk and '/disk/' or '/memory/') .. settings.k
    if not stores[key] then
        local store = { recent = {}, order = {}, window = settings.k * 2 - 1 }
        if disk then load(store, dir .. '/mixed-input/recent.tsv') end
        stores[key] = store
    end
    settings.store = stores[key]
    serial = serial + 1
    id = tostring(serial)
    contexts[id], env.settings, env.id = settings, settings, id
    ctx:set_property('mixed_recent', id)
    env.commits = ctx.commit_notifier:connect(function(c) on_commit(settings, c) end)
end

function M.fini(env)
    if env.commits then
        env.commits:disconnect()
        contexts[env.id] = nil
        env.engine.context:set_property('mixed_recent', '')
    end
end

function M.func(input, env)
    local ctx = env.engine.context
    local seg = env.on and not disabled(ctx) and ctx.composition:back()
    local code = seg and ctx.input:sub(seg.start + 1, seg._end)
    local want = code and leader(env.settings, code, now(ctx))
    if not want then
        for cand in input:iter() do yield(cand) end
        return
    end
    local held, first = {}, nil
    for cand in input:iter() do
        first = first or cand
        -- Only a row covering what the first row covers, and never a sentence being revised.
        if trim(cand.text) == want and cand._end == first._end and cand.type ~= 'mixed_revise' then
            yield(cand)
            for _, c in ipairs(held) do yield(c) end
            held = nil
            break
        end
        held[#held + 1] = cand
        if #held >= SCAN then break end
    end
    for _, c in ipairs(held or {}) do yield(c) end
    for cand in input:iter() do yield(cand) end
end

return M
