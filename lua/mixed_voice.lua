-- Speech results in Rime's own candidate window, for the Windows voice frontend.
--
-- The frontend (voice/windows) owns the speech session: the trigger key, the core process, word
-- revision and the decision to commit or cancel. Rime only draws. The frontend writes what to show
-- into a small view file and presses F24 in the window it is speaking into; on F24 this processor
-- reads the file and puts it on screen, as the input text with its candidate menu, or commits it.
-- Weasel cannot be reached from outside any other way, and a key keeps the view in the input
-- context it belongs to.
--
-- The native reader opens only the current user's DPAPI-protected view. Its payload is UTF-8:
--   rime-flow-voice 1
--   ID            the session, a number
--   OP            show | commit | clear
--   CURSOR        highlighted candidate, 0-based, or -1
--   PREEDIT       the text shown in place of the input
--   CANDIDATE...  zero or more
--   end
--
-- Any other key while a view is shown ends it and then does its normal work: the frontend let the
-- key through because the user went on typing, and has already cancelled the session itself.
-- On a host without %LOCALAPPDATA% (Linux, Android) this does nothing.
local M = {}

local kAccepted, kNoop = 1, 2
local F24 = 0xffd5
local PROPERTY = 'rime_flow_voice'
local root = os.getenv('LOCALAPPDATA')
local dir = root and (root .. '\\rime-flow\\voice\\')

local reader

function M.parse(data)
    local lines = {}
    for line in (data .. '\n'):gmatch('([^\n]*)\n') do lines[#lines + 1] = line:gsub('\r$', '') end
    while #lines > 0 and lines[#lines] == '' do lines[#lines] = nil end
    if lines[1] ~= 'rime-flow-voice 1' or lines[#lines] ~= 'end' or #lines < 6 then return nil end
    local id, op, cursor = lines[2], lines[3], tonumber(lines[4])
    if not id:match('^%d+$') or not cursor or not (op == 'show' or op == 'commit' or op == 'clear') then
        return nil
    end
    local candidates = {}
    for i = 6, #lines - 1 do candidates[#candidates + 1] = lines[i] end
    return { id = id, op = op, cursor = cursor, preedit = lines[5], candidates = candidates }
end

local function read_view()
    if reader == nil then
        reader = false
        if type(package.loadlib) == 'function' then
            local path = rime_api.get_user_data_dir() .. '/mixed-input/rime_mixed_input.dll'
            reader = package.loadlib(path, 'luaopen_rime_mixed_voice') or false
        end
    end
    local data = reader and reader()
    return data and M.parse(data)
end

local function acknowledge(id)
    local file = io.open(dir .. 'ack', 'wb')
    if file then
        file:write(id)
        file:close()
    end
end

local function hide(ctx)
    ctx:set_property(PROPERTY, '')
    ctx:clear()
end

local function rows(view, len)
    for _, text in ipairs(view.candidates) do
        local cand = Candidate('rime_flow_voice', 0, len, text, '')
        cand.preedit = view.preedit
        yield(cand)
    end
end

-- The input becomes the text to show, in one segment whose menu is the view's candidates. The
-- host composed the new input with every translator; that menu is replaced, as the Switcher does.
local function show(ctx, view)
    ctx:set_property(PROPERTY, view.id)
    if ctx.input ~= view.preedit then ctx.input = view.preedit end
    local segs = ctx.composition:toSegmentation()
    while not segs:empty() do segs:pop_back() end
    local seg = Segment(0, #view.preedit)
    seg.tags = Set({ PROPERTY })
    segs:add_segment(seg)
    seg = segs:back()
    seg.status = 'kGuess'
    local menu = Menu()
    menu:add_translation(Translation(rows, view, #view.preedit))
    seg.menu = menu
    seg.selected_index = math.max(view.cursor, 0)
end

function M.func(key, env)
    if not dir then return kNoop end
    local ctx = env.engine.context
    if key.keycode == F24 then -- with whatever modifiers the user holds at that moment
        if key:release() then return kAccepted end
        local view = read_view()
        if not view then return kAccepted end
        local shown = ctx:get_property(PROPERTY)
        if view.op == 'show' then
            show(ctx, view)
            acknowledge(view.id)
        elseif view.op == 'commit' and shown == view.id then
            -- Only once, and only where this session is on screen.
            hide(ctx)
            env.engine:commit_text(view.preedit)
        elseif view.op == 'clear' and shown ~= '' then
            hide(ctx)
        end
        return kAccepted
    end
    if ctx:get_property(PROPERTY) == '' then return kNoop end
    if key.keycode >= 0xffe1 and key.keycode <= 0xffee then
        -- A modifier alone is kept from Rime: a Shift tap would switch to ASCII and commit
        -- the shown text as typed input.
        return kAccepted
    end
    if not key:release() then hide(ctx) end
    return kNoop
end

-- Runs ahead of `processor`, the one this is chained in front of.
function M.wrap(processor)
    return {
        init = processor.init,
        fini = processor.fini,
        func = function(key, env)
            local result = M.func(key, env)
            if result ~= kNoop then return result end
            return processor.func(key, env)
        end,
    }
end

return M
