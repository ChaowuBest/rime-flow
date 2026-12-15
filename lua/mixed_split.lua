-- Route B prototype: the native library only decides which letters are English; every
-- pinyin chunk is converted by the schema's own translator, so the user's dictionary,
-- grammar model and learning records keep applying to the Chinese text.
local M = {}
local split

local function load(env)
    if split ~= nil then return split end
    split = false
    local root = rime_api.get_user_data_dir() .. '/mixed-input'
    if type(package.loadlib) ~= 'function' then return split end
    local loader = package.loadlib(root .. '/rime_mixed_input.dll', 'luaopen_rime_mixed_split')
    if loader then split = loader(root) or false end
    return split
end

function M.init(env)
    env.cache = {}
    env.split = load(env)
    local ok, tr = pcall(Component.Translator, env.engine, 'translator', 'script_translator')
    env.zh = ok and tr or nil
end

-- Chunks before the cursor repeat on every key, so keep their text while one input is being
-- edited. A new input starts empty because a commit may have taught the user dictionary.
local function refresh_cache(env, input)
    local last = env.last or ''
    local n = math.min(#last, #input)
    if #input < 2 or last:sub(1, n) ~= input:sub(1, n) then env.cache = {} end
    env.last = input
end

local function query(env, code)
    local seg = Segment(0, #code)
    seg.tags = Set({ 'abc' })
    local ok, t = pcall(env.zh.query, env.zh, code, seg)
    if not ok or not t then return nil end
    local n = 0
    for cand in t:iter() do
        if cand._end == #code then return cand.text end
        n = n + 1
        if n >= 8 then break end
    end
    return nil
end

local function convert(env, code)
    local text = env.cache[code]
    if text == nil then
        text = query(env, code) or false
        env.cache[code] = text
    end
    return text
end

function M.func(input, seg, env)
    local ctx = env.engine.context
    if not env.split or not env.zh or seg.start ~= 0 or input ~= ctx.input or not seg:has_tag('abc')
       or ctx:get_option('ascii_mode') or ctx:get_option('mixed_input_off') then return end
    refresh_cache(env, input)
    local res = env.split(input)
    if not res then return end
    local fields = {}
    for f in res:gmatch('[^\t]+') do fields[#fields + 1] = f end
    local primary = fields[1] == '1'
    -- Rime ranks longer candidates first whatever their quality, so a fallback would take the
    -- first place whenever the host can only read part of the input.
    if not primary and not convert(env, input) then return end
    local out, prev_ascii = {}, nil
    for i = 3, #fields do
        local f = fields[i]
        local text
        if f:sub(1, 2) == 'E:' then
            text = f:sub(3)
        else
            local a, b = f:match('^P:(%d+):(%d+)$')
            text = convert(env, input:sub(tonumber(a) + 1, tonumber(b)))
            if not text then return end
        end
        local ascii = not text:find('[\128-\255]')
        if prev_ascii ~= nil and (ascii or prev_ascii) then out[#out + 1] = ' ' end
        out[#out + 1] = text
        prev_ascii = ascii
    end
    local cand = Candidate('mixed_input', seg.start, seg._end, table.concat(out), '')
    cand.quality = primary and 0.5 or -1
    yield(cand)
end

return M
