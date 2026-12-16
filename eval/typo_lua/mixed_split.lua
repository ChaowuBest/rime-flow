-- Route B prototype: the native library only decides which letters are English; every
-- pinyin chunk is converted by the schema's own translator, so the user's dictionary,
-- grammar model and learning records keep applying to the Chinese text.
--
-- Duet B experiment copy (eval/typo_lua). Differences from lua/mixed_split.lua, and nothing else:
-- 1. A pinyin field may carry a corrected code, "P:start:end:code"; the chunk is then
--    converted from `code` instead of the typed letters. The native library only sends it
--    when `segment.params` turns Chinese typo correction on, so stock output is unchanged.
-- 2. W.fix scores each corrected chunk (0 keeps the original model).
-- 3. With MIXED_TRACE set to a file path, every decision is appended to that file.
-- 4. With MIXED_NO_LEARN set, commits teach nothing, so evaluation cases stay independent.
local M = {}
local TRACE = os.getenv('MIXED_TRACE')
local NO_LEARN = os.getenv('MIXED_NO_LEARN')
local function trace(...)
    if not TRACE then return end
    local f = io.open(TRACE, 'a')
    if not f then return end
    local parts = {}
    for i = 1, select('#', ...) do parts[#parts + 1] = tostring(select(i, ...)) end
    f:write(table.concat(parts, '\t'), '\n')
    f:close()
end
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

-- English words the user picked (positive) or turned down (negative) in mixed candidates.
-- Shared by all sessions and kept in memory. Only words and small counts are stored, never
-- sentences, and only written to disk when the schema sets `mixed_input/remember: true`.
local learned, learned_size, learned_file = {}, 0, nil
local STEP, CAP, WORD_LIMIT = 2, 2, 2000

local function learn(words, change)
    local changed = false
    for _, word in ipairs(words) do
        word = word:lower()
        local old = learned[word] or 0
        if old ~= 0 or learned_size < WORD_LIMIT then
            local new = math.max(-3, math.min(3, old + change))
            if old == 0 and new ~= 0 then learned_size = learned_size + 1 end
            if old ~= 0 and new == 0 then learned_size = learned_size - 1 end
            changed = changed or new ~= old
            learned[word] = new ~= 0 and new or nil
        end
    end
    if not changed or not learned_file then return end
    local f = io.open(learned_file, 'w')
    if not f then return end
    for word, n in pairs(learned) do f:write(word, '\t', n, '\n') end
    f:close()
end

local function remember(path)
    if learned_file then return end
    learned_file = path
    local f = io.open(path, 'r')
    if not f then return end
    for line in f:lines() do
        local word, n = line:match('^([a-z]+)\t(-?[123])$')
        if word and not learned[word] and learned_size < WORD_LIMIT then
            learned[word], learned_size = tonumber(n), learned_size + 1
        end
    end
    f:close()
end

local function bonus(words)
    local sum = 0
    for _, word in ipairs(words) do sum = sum + (learned[word:lower()] or 0) end
    return math.max(-CAP, math.min(CAP, STEP * sum))
end

local function plain(text) return (text:gsub('%s+', ''):lower()) end

local function on_commit(env, ctx)
    local offer = env.offer
    env.offer = nil
    if NO_LEARN then return end
    -- English words picked on their own before the last part was chosen.
    for _, s in ipairs(ctx.composition:toSegmentation():get_segments()) do
        local cand = s._end < #ctx.input and s:get_selected_candidate()
        if cand and cand.type == 'mixed_input' and cand.text:find('^[%a ]+$') then
            local words = {}
            for word in cand.text:gmatch('%a+') do words[#words + 1] = word end
            learn(words, 1)
        end
    end
    if not offer or offer.typed ~= ctx.input then return end
    local cand = ctx:get_selected_candidate()
    if not cand then return end
    local text = plain(cand.text)
    for _, o in ipairs(offer) do
        if plain(o.text) == text then return learn(o.words, 1) end
    end
    -- Committing a candidate that covers the input instead of the first one turns it down.
    if offer.primary and cand._end == #offer.typed then learn(offer[1].words, -1) end
end

local function has_switch(config, name)
    for i = 0, config:get_list_size('switches') - 1 do
        if config:get_string('switches/@' .. i .. '/name') == name then return true end
    end
    return false
end

function M.init(env)
    env.cache = {}
    env.split = load(env)
    if not env.split then return end
    local ok, tr = pcall(Component.Translator, env.engine, 'translator', 'script_translator')
    env.zh = ok and tr or nil
    local config = env.engine.schema.config
    env.has_english_switch = has_switch(config, 'english')
    if config:get_bool('mixed_input/remember') then
        remember(rime_api.get_user_data_dir() .. '/mixed-input/learned.tsv')
    end
    env.commits = env.engine.context.commit_notifier:connect(function(ctx) on_commit(env, ctx) end)
end

function M.fini(env)
    if env.commits then env.commits:disconnect() end
end

-- Chunks before the cursor repeat on every key, so keep their text while one input is being
-- edited. A new input starts empty because a commit may have taught the user dictionary.
local function refresh_cache(env, input)
    local last = env.last or ''
    local n = math.min(#last, #input)
    if #input < 2 or last:sub(1, n) ~= input:sub(1, n) then env.cache = {} end
    env.last = input
end

-- Text and log weight of the best candidate that reads all of `code`, plus the runner-up's,
-- or nil.
local function query(env, code)
    local seg = Segment(0, #code)
    seg.tags = Set({ 'abc' })
    local ok, t = pcall(env.zh.query, env.zh, code, seg)
    if not ok or not t then return nil end
    local n, res = 0, nil
    for cand in t:iter() do
        if cand._end == #code then
            local phrase = cand:get_genuine():to_phrase()
            local weight = phrase and phrase.weight or -50
            if res then
                res.other, res.other_weight = cand.text, weight
                return res
            end
            res = { text = cand.text, weight = weight }
        end
        n = n + 1
        if n >= 8 then break end
    end
    return res
end

local function convert(env, code)
    local res = env.cache[code]
    if res == nil then
        res = query(env, code) or false
        env.cache[code] = res
    end
    return res
end

-- Weights of a linear model fitted on the public development sets: the segmenter's margin
-- combined with how likely the host finds the Chinese pieces and the whole input as pinyin.
-- A negative score favours the mixed reading; see docs/verification.md for the data.
local W = { bias = 1.728, margin = 0.485, host = 0.044, english = -0.047, chunks = -0.845, words = 0.726,
            unread = 2.575, unread_margin = 0.46, short = -0.637, host_worse = 0.113,
            fix = tonumber(os.getenv('MIXED_W_FIX') or '') or 0 }
local PRIMARY = -0.5
-- Below this margin the mixed reading wins whatever the host says about the whole input, so
-- the slowest query is skipped. Splits far behind the best one are not converted either.
local CERTAIN, GAP = -12, 6

-- The first part of the mixed reading, so that it can be picked alone and the rest chosen
-- piece by piece. The translator sets it and the filter below shows it.
local heads

local function join(pieces)
    local out, prev_ascii = {}, nil
    for _, text in ipairs(pieces) do
        local ascii = not text:find('[\128-\255]')
        if prev_ascii ~= nil and (ascii or prev_ascii) then out[#out + 1] = ' ' end
        out[#out + 1] = text
        prev_ascii = ascii
    end
    return table.concat(out)
end

local function read_split(env, input, line, whole)
    local fields = {}
    for f in line:gmatch('[^\t]+') do fields[#fields + 1] = f end
    local margin, english = tonumber(fields[1]), tonumber(fields[2])
    local pieces, words, cost, chunks, short, fixes = {}, {}, 0, 0, 0, 0
    local head, head_end -- the leading English words, or the leading Chinese chunk
    local swap_at, swap_text, swap_loss
    for i = 3, #fields do
        local f = fields[i]
        if f:sub(1, 2) == 'E:' then
            local word = f:sub(3)
            pieces[#pieces + 1], words[#words + 1] = word, word
            if #word <= 3 then short = short + 1 end
        else
            local a, b, code = f:match('^P:(%d+):(%d+):?(%l*)$')
            if code == '' then code = input:sub(tonumber(a) + 1, tonumber(b)) else fixes = fixes + 1 end
            local zh = convert(env, code)
            trace('chunk', input, a, b, code, zh and zh.text or '-', zh and zh.weight or '-',
                  zh and zh.other or '-', zh and zh.other_weight or '-')
            if not zh then return nil end
            if #pieces == 0 then
                head, head_end = zh.text, tonumber(b)
            elseif chunks == 0 then
                head, head_end = join(pieces) .. ' ', tonumber(a)
            end
            pieces[#pieces + 1] = zh.text
            chunks = chunks + 1
            cost = cost - zh.weight
            local loss = zh.other and zh.weight - zh.other_weight
            if loss and (not swap_loss or loss < swap_loss) then
                swap_at, swap_text, swap_loss = #pieces, zh.other, loss
            end
        end
    end
    local score = W.bias + W.english * english + W.chunks * chunks + W.words * #words + W.short * short
                  + W.fix * fixes - bonus(words)
    if whole then
        local worse = cost + whole.weight
        score = score + W.margin * margin + W.host * worse + W.host_worse * math.max(worse, 0)
    elseif whole == false then
        score = score + W.unread + W.unread_margin * margin
    else
        score = score + W.margin * margin + W.host * cost
    end
    local res = { score = score, text = join(pieces), words = words, head = head, head_end = head_end }
    trace('split', input, line, score, res.text)
    if swap_at then
        pieces[swap_at] = swap_text
        res.other = join(pieces)
    end
    return res
end

-- Text the user has already picked for the letters before `start`, or nil.
local function text_before(ctx, start)
    if start == 0 then return nil end
    for _, s in ipairs(ctx.composition:toSegmentation():get_segments()) do
        if s._end == start then
            local cand = s:get_selected_candidate()
            return cand and cand.text
        end
    end
end

local function gap(before, text)
    local needed = before and not before:find('%s$') and (before:find('%a$') or text:find('^%a'))
    return needed and ' ' or ''
end

function M.func(input, seg, env)
    local ctx = env.engine.context
    if not env.split or not env.zh or seg._end ~= #ctx.input or not seg:has_tag('abc')
       or ctx:get_option('ascii_mode') or ctx:get_option('mixed_input_off')
       or (env.has_english_switch and not ctx:get_option('english')) then return end
    env.offer, heads = nil, nil
    refresh_cache(env, input)
    local lines = env.split(input)
    trace('native', input, lines and lines:gsub('\n', ' | ') or '-')
    if not lines then return end
    local lead = tonumber(lines:match('^[^\t]+'))
    local whole = nil -- not asked; false means the host cannot read all of it as pinyin
    if lead >= CERTAIN then whole = convert(env, input) end
    local splits = {}
    for line in lines:gmatch('[^\n]+') do
        local near = tonumber(line:match('^[^\t]+')) <= lead + GAP
        local s = near and read_split(env, input, line, whole)
        if s then splits[#splits + 1] = s end
    end
    table.sort(splits, function(a, b) return a.score < b.score end)
    local best = splits[1]
    trace('whole', input, whole == nil and 'unasked' or whole and whole.text or 'unread', whole and whole.weight or '-')
    if not best then return end
    local primary = whole == nil or best.score < PRIMARY
    trace('offer', input, best.text, best.score, primary)
    -- Rime ranks longer candidates first whatever their quality, so a fallback would take the
    -- first place whenever the host can only read part of the input.
    if not primary and not whole then return end
    local offer = { typed = ctx.input, primary = primary, best }
    if primary then
        offer[#offer + 1] = splits[2]
        if best.other then offer[#offer + 1] = { text = best.other, words = best.words } end
    end
    env.offer = offer
    local before = text_before(ctx, seg.start)
    if best.head_end and best.head_end < #input then
        heads = { typed = ctx.input, start = seg.start, stop = seg.start + best.head_end,
                  text = gap(before, best.head) .. best.head }
    end
    for i, o in ipairs(offer) do
        local cand = Candidate('mixed_input', seg.start, seg._end, gap(before, o.text) .. o.text, '')
        cand.quality = (primary and i == 1) and 0.5 or -1
        yield(cand)
    end
end

-- Rime sorts partial candidates by length, which can bury the first part under dozens of
-- others. This filter puts it right after the candidates that cover everything.
M.F = {}
function M.F.func(input, env)
    local ctx = env.engine.context
    local shown = false
    for cand in input:iter() do
        local h = heads
        if h and (h.typed ~= ctx.input or h.start ~= cand.start) then h = nil end
        if h and not shown and cand._end < #ctx.input then
            shown = true
            local part = Candidate('mixed_input', h.start, h.stop, h.text, '')
            part.preedit = ctx.input:sub(h.start + 1, h.stop)
            yield(part)
        end
        if not (h and cand._end == h.stop and cand.text == h.text) then yield(cand) end
    end
    -- No other partial candidate exists, for example when the host cannot read the input.
    local h = heads
    if h and not shown and h.typed == ctx.input then
        yield(Candidate('mixed_input', h.start, h.stop, h.text, ''))
    end
end

return M
