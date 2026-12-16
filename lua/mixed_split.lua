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

-- English words the user picked (positive) or turned down (negative) in mixed candidates.
-- Shared by all sessions and kept in memory. Only words and small counts are stored, never
-- sentences, and only written to disk when the schema sets `mixed_input/remember: true`.
local learned, learned_size, learned_file = {}, 0, nil
local STEP, CAP, WORD_LIMIT = 2, 2, 2000

-- A frequent function word should not displace unrelated pinyin (you, in, ...).
local COMMON = {}
for w in ([[a an the i me my we us our you your he him his she her it its they them their this that these
those who what which when where how why and or but if so as at by for from in into of off on out over to up with
without is am are was were be been do does did has have had can could will would shall should may might must not no
yes too very then than just here there]]):gmatch('%a+') do COMMON[w] = true end
local guard_common = true

local function learn(words, change)
    local changed = false
    for _, word in ipairs(words) do
        word = word:lower()
        local old = learned[word] or 0
        if old ~= 0 or learned_size < WORD_LIMIT then
            local new = math.max(-3, math.min(3, old + change))
            if guard_common and COMMON[word] then new = math.min(new, 0) end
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
        if word and not learned[word] and learned_size < WORD_LIMIT
           and not (guard_common and COMMON[word] and tonumber(n) > 0) then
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
    -- A sentence being revised is never a choice to learn from, whatever commits it.
    if not cand or cand.type == 'mixed_revise' then return end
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
            unread = 2.575, unread_margin = 0.46, short = -0.637, host_worse = 0.113 }
local PRIMARY = -0.5
-- Below this margin the mixed reading wins whatever the host says about the whole input, so
-- the slowest query is skipped. Splits far behind the best one are not converted either.
local CERTAIN, GAP = -12, 6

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

-- Give each English part of a split a letter range. A lone word takes the whole gap between
-- its Chinese neighbours. Several words in one gap are split by length only when they spell
-- the gap exactly; otherwise they stay one part, because a corrected spelling can be longer
-- or shorter than what was typed. A word that the splitter reports as `E:a:b:word` already
-- has its range and is taken as it is.
local function english_spans(parts, length)
    local out, i = {}, 1
    while i <= #parts do
        local p = parts[i]
        if not p.en or p.a then
            out[#out + 1] = { a = p.a, b = p.b, text = p.text, en = p.en, corrected = p.corrected }
            i = i + 1
        else
            local j = i
            while j < #parts and parts[j + 1].en and not parts[j + 1].a do j = j + 1 end
            local a = (out[#out] and out[#out].b) or 0
            local b = parts[j + 1] and parts[j + 1].a or length
            local group, total = {}, 0
            for k = i, j do
                group[#group + 1] = parts[k].text
                total = total + #parts[k].text
            end
            if total == b - a then
                for k = i, j do
                    local w = parts[k].text
                    out[#out + 1] = { a = a, b = a + #w, text = w, en = true }
                    a = a + #w
                end
            else
                out[#out + 1] = { a = a, b = b, text = table.concat(group, ' '), en = true }
            end
            i = j + 1
        end
    end
    return out
end

local function read_split(env, input, line, whole)
    local fields = {}
    for f in line:gmatch('[^\t]+') do fields[#fields + 1] = f end
    local margin, english = tonumber(fields[1]), tonumber(fields[2])
    local pieces, words, cost, chunks, short, fixes = {}, {}, 0, 0, 0, 0
    local head, head_end -- the leading English words, or the leading Chinese chunk
    local swap_at, swap_text, swap_loss
    -- Letter range of every piece, kept for local revision. English words carry no range in
    -- the splitter's output, so they take the gap between Chinese chunks (see english_spans).
    local parts = {}
    for i = 3, #fields do
        local f = fields[i]
        if f:sub(1, 2) == 'E:' then
            -- `E:word`, or `E:a:b:word` from a splitter that reports the letter range.
            local ea, eb, ranged = f:match('^E:(%d+):(%d+):(.+)$')
            local word = ranged or f:sub(3)
            pieces[#pieces + 1], words[#words + 1] = word, word
            parts[#parts + 1] = { text = word, en = true, a = tonumber(ea), b = tonumber(eb) }
            if #word <= 3 then short = short + 1 end
        else
            local a, b = f:match('^P:(%d+):(%d+)$')
            local code
            if not a then
                a, b, code = f:match('^P:(%d+):(%d+):([a-z]+)$')
                if not code then return nil end
                fixes = fixes + 1
            end
            if tonumber(a) >= tonumber(b) or tonumber(b) > #input then return nil end
            local zh = convert(env, code or input:sub(tonumber(a) + 1, tonumber(b)))
            if not zh then return nil end
            if #pieces == 0 then
                head, head_end = zh.text, tonumber(b)
            elseif chunks == 0 then
                head, head_end = join(pieces) .. ' ', tonumber(a)
            end
            pieces[#pieces + 1] = zh.text
            parts[#parts + 1] = { a = tonumber(a), b = tonumber(b), text = zh.text, corrected = code }
            chunks = chunks + 1
            cost = cost - zh.weight
            local loss = zh.other and zh.weight - zh.other_weight
            if loss and (not swap_loss or loss < swap_loss) then
                swap_at, swap_text, swap_loss = #pieces, zh.other, loss
            end
        end
    end
    local score = W.bias + W.english * english + W.chunks * chunks + W.words * #words + W.short * short
                  - fixes - bonus(words) -- -1 per corrected chunk (opt-in segment.params)
    if whole then
        local worse = cost + whole.weight
        score = score + W.margin * margin + W.host * worse + W.host_worse * math.max(worse, 0)
    elseif whole == false then
        score = score + W.unread + W.unread_margin * margin
    else
        score = score + W.margin * margin + W.host * cost
    end
    local res = { score = score, text = join(pieces), words = words, head = head, head_end = head_end,
                  parts = english_spans(parts, #input) }
    if swap_at then
        pieces[swap_at] = swap_text
        res.other = join(pieces)
        -- swap_at indexes the original pieces. Mapping can collapse several English words.
        parts[swap_at].text = swap_text
        res.other_parts = english_spans(parts, #input)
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

-- Local revision: change one word of a sentence that is still being composed.
--
-- The entry key (mixed_input/revise_key, default Control+r) turns the highlighted sentence
-- into pieces that each know their typed letters. Only the focused piece is ever converted
-- again; every other piece keeps its exact text, including case and spaces, because nothing
-- re-reads it. The menu shows the focused piece's choices, so the host's own paging keys work.
-- Nothing is committed until Space (or the first select key) in the sentence view, and then
-- the whole sentence is committed once with commit_text, which teaches neither the host's
-- user dictionary nor this plugin. Escape restores the composition as it was before the key.
--
-- State lives per input context (an id kept in a context property), never in globals that
-- another session could see, and is dropped as soon as the input changes under it.
local R = {}
M.revise = R
R.english_spans = english_spans
local sessions, next_id = {}, 0
local ID = 'mixed_input.session'
local CJK = '[\228-\233][\128-\191][\128-\191]'

local function session_of(ctx, create)
    local id = ctx:get_property(ID)
    if id == '' then
        if not create then return nil end
        next_id = next_id + 1
        id = tostring(next_id)
        ctx:set_property(ID, id)
    end
    local s = sessions[id]
    if not s and create then
        s = { id = id }
        sessions[id] = s
    end
    return s
end

local function editing(ctx)
    local s = session_of(ctx)
    local st = s and s.edit
    if st and st.input == ctx.input then return st end
end
R.editing = editing

-- Pure helpers, also used by tests/test_revision_lua.lua without a Rime host. ---------------

local function ascii(text) return not text:find('[\128-\255]') end
R.ascii = ascii

-- Separator rule of `join`: a space next to English, none between Chinese pieces.
local function separator(left, right)
    if not left or not right then return '' end
    return (ascii(left) or ascii(right)) and ' ' or ''
end

-- Find each piece's text in the sentence the user saw, in order, so that the separators
-- between pieces are taken from that sentence rather than recomputed. Returns the separators
-- (seps[1] before the first piece, seps[n + 1] after the last), or nil when a piece cannot be
-- found. English is matched without regard to case and the shown spelling is kept.
function R.align(shown, pieces)
    local seps, pos, lower = {}, 1, shown:lower()
    for i, p in ipairs(pieces) do
        local s, e = lower:find(p.text:lower(), pos, true)
        if not s then return nil end
        local between = shown:sub(pos, s - 1)
        if between:find('%S') then return nil end
        seps[i] = between
        p.text = shown:sub(s, e)
        pos = e + 1
    end
    local tail = shown:sub(pos)
    if tail:find('%S') then return nil end
    seps[#pieces + 1] = tail
    return seps
end

local function first_char(t) return t:match('^[\1-\127\194-\244][\128-\191]*') or '' end
local function last_char(t) return t:match('[\1-\127\194-\244][\128-\191]*$') or '' end

-- Separators around a span whose text becomes `text`: kept unless the script at that edge
-- changes, then set by the rule of `join` from the characters that now meet.
local function span_seps(st, i, j, text)
    local n, left, right = #st.pieces, st.seps[i], st.seps[j + 1]
    if i > 1 and ascii(first_char(text)) ~= ascii(first_char(st.pieces[i].text)) then
        left = separator(last_char(st.pieces[i - 1].text), first_char(text))
    end
    if j < n and ascii(last_char(text)) ~= ascii(last_char(st.pieces[j].text)) then
        right = separator(last_char(text), first_char(st.pieces[j + 1].text))
    end
    return left, right
end

-- Text of pieces i..j as shown, with the separators between them.
function R.span(st, i, j)
    local inner = {}
    for m = i, j do
        inner[#inner + 1] = st.pieces[m].text
        if m < j then inner[#inner + 1] = st.seps[m + 1] end
    end
    return table.concat(inner)
end

-- The sentence with pieces i..j shown as `text` (default: as they are), and the same
-- sentence with that span in brackets, for the preedit.
function R.render(st, i, j, text)
    local n = #st.pieces
    if not i then
        local out = {}
        for k = 1, n do out[#out + 1] = st.seps[k]; out[#out + 1] = st.pieces[k].text end
        out[#out + 1] = st.seps[n + 1]
        local s = table.concat(out)
        return s, s
    end
    local left, right = st.seps[i], st.seps[j + 1]
    if not text then text = R.span(st, i, j) elseif text ~= '' then left, right = span_seps(st, i, j, text) end
    local head, tail = {}, {}
    for k = 1, i - 1 do head[#head + 1] = st.seps[k]; head[#head + 1] = st.pieces[k].text end
    head[#head + 1] = left
    tail[1] = right
    for k = j + 1, n do tail[#tail + 1] = st.pieces[k].text; tail[#tail + 1] = st.seps[k + 1] end
    local h, t = table.concat(head), table.concat(tail)
    return h .. text .. t, h .. '〔' .. text .. '〕' .. t
end

-- Replace pieces i..j by one piece. `code` is set when the letters themselves were retyped.
function R.replace(st, i, j, text, code)
    local n = #st.pieces
    local a, b = st.pieces[i].a, st.pieces[j].b
    if not code then
        local codes = {}
        for k = i, j do codes[#codes + 1] = st.pieces[k].code end
        code = table.concat(codes)
    end
    local left, right = span_seps(st, i, j, text)
    local pieces, seps = {}, {}
    for k = 1, i - 1 do pieces[k], seps[k] = st.pieces[k], st.seps[k] end
    pieces[i], seps[i], seps[i + 1] = { a = a, b = a + #code, code = code, text = text }, left, right
    local shift = (a + #code) - b
    for k = j + 1, n do
        local p = st.pieces[k]
        pieces[#pieces + 1] = { a = p.a + shift, b = p.b + shift, code = p.code, text = p.text }
        seps[#pieces + 1] = st.seps[k + 1]
    end
    st.pieces, st.seps = pieces, seps
    st.input = st.input:sub(1, a) .. code .. st.input:sub(b + 1)
end

-- First piece, from `from` on and then from the start, whose letters (running on into the
-- following pieces) begin with `prefix`.
function R.find(st, prefix, from)
    local n = #st.pieces
    for step = 0, n - 1 do
        local k = (from - 1 + step) % n + 1
        if st.input:sub(st.pieces[k].a + 1, st.pieces[k].a + #prefix) == prefix then return k end
    end
end

local function snapshot_pieces(st)
    local copy = {}
    for k, p in ipairs(st.pieces) do copy[k] = { a = p.a, b = p.b, code = p.code, text = p.text } end
    local seps = {}
    for k, s in ipairs(st.seps) do seps[k] = s end
    return { pieces = copy, seps = seps, input = st.input }
end
R.snapshot_pieces = snapshot_pieces

-- Rime glue. -----------------------------------------------------------------------------

-- Candidates of the host translator that read all of `code`, best first.
local function readings(env, code, limit)
    local seg = Segment(0, #code)
    seg.tags = Set({ 'abc' })
    local ok, t = pcall(env.zh.query, env.zh, code, seg)
    local out = {}
    if not ok or not t then return out end
    local n = 0
    for cand in t:iter() do
        if cand._end == #code then out[#out + 1] = cand end
        n = n + 1
        if #out >= limit or n >= limit * 3 then break end
    end
    return out
end

local function chars(text) return select(2, text:gsub('[^\128-\191]', '')) end

-- Split a word of three or more characters into shorter words the host also reads from the
-- same letters, longest first part first, e.g. 以下代码 -> 以下 代码. Returns nil when the
-- parts do not spell the word exactly.
local function subdivide(env, code, text, depth)
    if chars(text) < 3 or depth > 3 then return nil end
    for k = #code - 1, 1, -1 do
        for _, cand in ipairs(readings(env, code:sub(1, k), 6)) do
            local t = cand.text
            if #t < #text and text:sub(1, #t) == t then
                local rest_code, rest_text = code:sub(k + 1), text:sub(#t + 1)
                local rest = subdivide(env, rest_code, rest_text, depth + 1)
                if not rest then
                    for _, c2 in ipairs(readings(env, rest_code, 6)) do
                        if c2.text == rest_text then rest = { { len = #rest_code, text = rest_text } } break end
                    end
                end
                if rest then
                    table.insert(rest, 1, { len = k, text = t })
                    return rest
                end
            end
        end
    end
end

-- Words of a Chinese text as the host built it: {length in letters, text} per word. A text the
-- host does not rebuild from `code` stays one piece.
local function words_of(env, code, text)
    local out
    for _, cand in ipairs(readings(env, code, 4)) do
        if cand.text == text then
            local g = cand:get_genuine()
            if g:get_dynamic_type() == 'Sentence' then
                local s = g:to_sentence()
                local lens, entries, sum, joined = s.word_lengths, s.entrys, 0, {}
                out = {}
                for k, len in ipairs(lens) do
                    out[k] = { len = len, text = entries[k].text }
                    sum, joined[k] = sum + len, entries[k].text
                end
                if sum ~= #code or table.concat(joined) ~= text then out = nil end
            end
            break
        end
    end
    out = out or { { len = #code, text = text } }
    local fine = {}
    for _, w in ipairs(out) do
        local a = 0
        for _, prev in ipairs(fine) do a = a + prev.len end
        local parts = subdivide(env, code:sub(a + 1, a + w.len), w.text, 1)
        for _, x in ipairs(parts or { w }) do fine[#fine + 1] = x end
    end
    return fine
end

-- Append the pieces of letters [a, b) shown as `text`.
local function add_block(env, pieces, input, a, b, text, en, corrected)
    local code = input:sub(a + 1, b)
    -- A length-changing correction cannot be projected onto raw letters by character count.
    if (corrected and #corrected ~= #code) or en or ascii(text) or not text:find('^[\128-\255]+$') then
        local t = text:gsub('^%s+', ''):gsub('%s+$', '')
        pieces[#pieces + 1] = { a = a, b = b, code = code, text = t }
        return
    end
    for _, w in ipairs(words_of(env, corrected or code, text)) do
        pieces[#pieces + 1] = { a = a, b = a + w.len, code = input:sub(a + 1, a + w.len), text = w.text }
        a = a + w.len
    end
end

-- Pieces of the composition as shown, or nil (with a reason) when it cannot be revised.
local function build(env, ctx)
    local input = ctx.input
    if ctx.caret_pos ~= #input then return nil, 'caret' end
    local segs = ctx.composition:toSegmentation():get_segments()
    local last = segs[#segs]
    if not last or last._end ~= #input then return nil, 'segment' end
    local cand = last:get_selected_candidate()
    if not cand or cand._end ~= #input then return nil, 'candidate' end
    local pieces, shown, kept = {}, {}, {}
    for k = 1, #segs - 1 do
        local s = segs[k]
        local c = s:get_selected_candidate()
        if not c or (s.status ~= 'kSelected' and s.status ~= 'kConfirmed') then return nil, 'prefix' end
        add_block(env, pieces, input, s.start, s._end, c.text)
        shown[#shown + 1] = c.text
        kept[#kept + 1] = { start = s.start, stop = s._end, text = c.text }
    end
    shown[#shown + 1] = cand.text
    local offer, parts = session_of(ctx) and session_of(ctx).offer, nil
    if offer and offer.typed == input and offer.start == last.start then
        for _, o in ipairs(offer) do
            if o.parts and plain(o.text) == plain(cand.text) then parts = o.parts end
        end
    end
    if parts then
        for _, p in ipairs(parts) do
            add_block(env, pieces, input, last.start + p.a, last.start + p.b, p.text, p.en, p.corrected)
        end
    else
        add_block(env, pieces, input, last.start, last._end, cand.text)
    end
    local st = { input = input, pieces = pieces }
    st.shown = table.concat(shown)
    st.seps = R.align(st.shown, pieces)
    if not st.seps then
        -- Fall back to one piece per block so nothing the user saw is rewritten.
        return nil, 'align'
    end
    st.restore = { input = input, kept = kept, highlight = last.selected_index }
    return st
end

local function case_variants(word)
    local out = { word, word:lower(), word:sub(1, 1):upper() .. word:sub(2):lower(), word:upper() }
    return out
end

-- Choices for the focused span: the current text first, then other readings of its letters.
local LIMIT = 36
local function choices(env, st)
    local f = st.focus
    local list, seen = {}, {}
    local function add(t)
        if t and t ~= '' and not seen[t] then seen[t], list[#list + 1] = true, t end
    end
    local code
    if st.retype then
        code = st.retype
    else
        add(R.span(st, f.i, f.j))
        local codes = {}
        for m = f.i, f.j do codes[#codes + 1] = st.pieces[m].code end
        code = table.concat(codes)
        if f.i == f.j and ascii(st.pieces[f.i].text) and st.pieces[f.i].text:find('^%a+$') then
            for _, v in ipairs(case_variants(st.pieces[f.i].text)) do add(v) end
        end
    end
    if code == '' then return list, code end
    local host = readings(env, code, LIMIT)
    if host[1] then add(host[1].text) end
    -- Readings with English in them, from the splitter and the host, right after the host's
    -- best reading: "mainfenzhi" can become "main 分支" here, not only in the first sentence.
    if env.split and #code >= 6 and #code <= 64 then
        local lines, n = env.split(code), 0
        for line in (lines or ''):gmatch('[^\n]+') do
            local s = line:find('\tE:') and read_split(env, code, line, nil)
            if s then add(s.text) end
            n = n + 1
            if n >= 3 then break end
        end
    end
    for k = 2, #host do
        add(host[k].text)
        -- The letters as typed, at the end of the first page: a short English word such as
        -- "bug" that the splitter does not consider (it reads six letters or more).
        if #list == 5 and #code <= 8 then add(code) end
    end
    add(code)
    return list, code
end

-- Read-only view of a revision for tests and for a candidate window that wants to draw it:
-- "focus i j" (0 0 in the sentence view), then one line per piece: start, end, text.
-- No behaviour depends on it.
local VIEW = 'mixed_input.revision'
local function describe(st)
    local f = st.focus or { i = 0, j = 0 }
    local out = { ('focus %d %d%s'):format(f.i, f.j, st.retype and (' retype ' .. st.retype) or '') }
    for _, p in ipairs(st.pieces) do out[#out + 1] = ('%d\t%d\t%s'):format(p.a, p.b, p.text) end
    return table.concat(out, '\n')
end

local function refresh(env, st)
    if st.focus then st.list, st.code = choices(env, st) end
    st.busy = true
    local ctx = env.engine.context
    ctx:set_property(VIEW, describe(st))
    ctx:refresh_non_confirmed_composition()
    st.busy = false
end

local function drop(ctx)
    local s = session_of(ctx)
    if s then s.edit = nil end
    if ctx:get_property(VIEW) ~= '' then ctx:set_property(VIEW, '') end
end

local function select_index(env, seg, repr)
    local size = env.engine.schema.page_size
    if repr == 'space' then return seg.selected_index end
    local keys = env.select_keys
    local pos = keys:find(repr, 1, true)
    if #repr ~= 1 or not pos or pos > size then return nil end
    return math.floor(seg.selected_index / size) * size + pos - 1
end

local function restore(env, ctx, st)
    local r = st.restore
    drop(ctx)
    st.busy = true
    if #r.kept == 0 and ctx.input == r.input then
        ctx:refresh_non_confirmed_composition()
    else
        ctx:clear()
        ctx:push_input(r.input)
        for _, k in ipairs(r.kept) do
            local seg = ctx.composition:back()
            local found
            for idx = 0, 199 do
                local c = seg and seg:get_candidate_at(idx)
                if not c then break end
                if c.start == k.start and c._end == k.stop and c.text == k.text then found = idx break end
            end
            if not found or not ctx:select(found) then break end
        end
    end
    local seg = ctx.composition:back()
    if seg and r.highlight and seg:get_candidate_at(r.highlight) then seg.selected_index = r.highlight end
    st.busy = false
end

local function commit(env, ctx, st)
    local text = R.render(st)
    drop(ctx)
    st.busy = true
    env.engine:commit_text(text)
    ctx:clear()
    st.busy = false
end

local function start(env, ctx)
    local st, why = build(env, ctx)
    if not st then return false, why end
    st.undo, st.search = {}, ''
    local s = session_of(ctx, true)
    s.edit = st
    if #st.restore.kept > 0 then
        -- One segment for the whole input, so that the preedit can mark any piece.
        st.busy = true
        ctx:clear()
        ctx:push_input(st.input)
        st.busy = false
    end
    refresh(env, st)
    return true
end

local function apply(env, ctx, st, text)
    local f = st.focus
    local before = snapshot_pieces(st)
    if st.retype then
        st.undo[#st.undo + 1] = before
        R.replace(st, f.i, f.j, text, st.retype)
        st.busy = true
        ctx.input = st.input
        st.busy = false
    elseif text ~= R.span(st, f.i, f.j) then
        st.undo[#st.undo + 1] = before
        R.replace(st, f.i, f.j, text)
    end
    st.last_focus = f.i
    st.focus, st.retype, st.search = nil, nil, ''
end

local function letter(key)
    return key.modifier == 0 and key.keycode >= 0x61 and key.keycode <= 0x7a
end

-- Keys the host keeps handling while revising: highlight and paging of the focused choices.
-- By key code: librime names 0xff56 "Next", not "Page_Down". minus and equal are Wanxiang's
-- paging keys; key_binder turns them into Page_Up and Page_Down.
local PASS = { [0xff52] = true, [0xff54] = true, [0xff55] = true, [0xff56] = true, [0xff97] = true,
               [0xff99] = true, [0xff9a] = true, [0xff9b] = true, [0x2d] = true, [0x3d] = true,
               [0xff0d] = true, [0xff8d] = true }

M.P = {}
function M.P.init(env)
    local config = env.engine.schema.config
    env.enabled = config:get_bool('mixed_input/revise') ~= false
    env.has_english_switch = has_switch(config, 'english')
    env.revise_key = config:get_string('mixed_input/revise_key') or 'Control+r'
    env.select_keys = config:get_string('menu/alternative_select_keys') or '1234567890'
    env.split = load(env)
    env.cache = {}
    local ok, tr = pcall(Component.Translator, env.engine, 'translator', 'script_translator')
    env.zh = ok and tr or nil
    local ctx = env.engine.context
    session_of(ctx, true)
    env.updates = ctx.update_notifier:connect(function(c)
        local s = session_of(c)
        local st = s and s.edit
        if st and not st.busy and c.input ~= st.input then drop(c) end
    end)
    env.commits = ctx.commit_notifier:connect(function(c)
        local s = session_of(c)
        if s and s.edit and not s.edit.busy then drop(c) end
    end)
    -- Switching the plugin or the input mode off mid-revision cancels it, as Escape would,
    -- so that a stale menu of single words can never be committed afterwards.
    env.options = ctx.option_update_notifier:connect(function(c, name)
        if name ~= 'ascii_mode' and name ~= 'mixed_input_off' and name ~= 'english' then return end
        local st = editing(c)
        if st and not st.busy then restore(env, c, st) else drop(c) end
    end)
end

function M.P.fini(env)
    for _, conn in ipairs({ env.updates, env.commits, env.options }) do conn:disconnect() end
    local s = session_of(env.engine.context)
    if s then sessions[s.id] = nil end
end

local kAccepted, kNoop = 1, 2

function M.P.func(key, env)
    local ctx = env.engine.context
    if key:release() or not env.enabled or not env.zh then return kNoop end
    local repr = key:repr()
    local st = editing(ctx)
    if not st then
        drop(ctx)
        if repr ~= env.revise_key or not ctx:is_composing() then return kNoop end
        if ctx:get_option('ascii_mode') or ctx:get_option('mixed_input_off')
           or (env.has_english_switch and not ctx:get_option('english')) then return kNoop end
        -- Swallowed even when nothing can be revised, so the host application never sees it
        -- in the middle of a composition.
        start(env, ctx)
        return kAccepted
    end
    if key.modifier == 0 and PASS[key.keycode] then return kNoop end
    local f = st.focus
    if repr == 'Escape' then
        if st.retype then
            st.retype = nil
            refresh(env, st)
        else
            restore(env, ctx, st)
        end
        return kAccepted
    end
    if repr == env.revise_key then
        st.focus, st.retype, st.search = nil, nil, ''
        refresh(env, st)
        return kAccepted
    end
    local n = #st.pieces
    if st.retype then
        if letter(key) then
            st.retype = st.retype .. string.char(key.keycode)
        elseif repr == 'BackSpace' then
            st.retype = st.retype:sub(1, -2)
        elseif repr == 'space' or (#repr == 1 and env.select_keys:find(repr, 1, true)) then
            local seg = ctx.composition:back()
            local idx = seg and select_index(env, seg, repr)
            local text = idx and st.list[idx + 1]
            if text and st.retype ~= '' then apply(env, ctx, st, text) end
        end
        refresh(env, st)
        return kAccepted
    end
    if letter(key) then
        local prefix = st.search .. string.char(key.keycode)
        local k = R.find(st, prefix, 1)
        if k then
            st.search, st.focus = prefix, { i = k, j = k }
            refresh(env, st)
        end
        return kAccepted
    end
    local moved = true
    if repr == 'Left' then
        local k = f and math.max(1, f.i - 1) or n
        st.focus = { i = k, j = k }
    elseif repr == 'Right' then
        local k = f and math.min(n, f.j + 1) or 1
        st.focus = { i = k, j = k }
    elseif repr == 'Home' then
        st.focus = { i = 1, j = 1 }
    elseif repr == 'End' then
        st.focus = { i = n, j = n }
    elseif repr == 'Tab' then
        local from = f and f.i % n + 1 or 1
        local k = st.search ~= '' and R.find(st, st.search, from) or from
        st.focus = { i = k, j = k }
    elseif repr == 'Shift+Left' and f then
        st.focus = { i = math.max(1, f.i - 1), j = f.j }
    elseif repr == 'Shift+Right' and f then
        st.focus = { i = f.i, j = math.min(n, f.j + 1) }
    elseif repr == 'BackSpace' then
        if f then
            local codes = {}
            for m = f.i, f.j do codes[#codes + 1] = st.pieces[m].code end
            st.retype = table.concat(codes):sub(1, -2)
        elseif #st.undo > 0 then
            local u = table.remove(st.undo)
            st.pieces, st.seps = u.pieces, u.seps
            if u.input ~= st.input then
                st.input = u.input
                st.busy = true
                ctx.input = st.input
                st.busy = false
            end
        end
    elseif repr == 'space' or (#repr == 1 and env.select_keys:find(repr, 1, true)) then
        if not f then
            if repr == 'space' or repr == env.select_keys:sub(1, 1) then commit(env, ctx, st) end
            return kAccepted
        end
        local seg = ctx.composition:back()
        local idx = seg and select_index(env, seg, repr)
        local text = idx and st.list and st.list[idx + 1]
        if text then apply(env, ctx, st, text) end
    else
        moved = false
    end
    if repr ~= 'Tab' and not letter(key) then st.search = '' end
    if moved then refresh(env, st) end
    -- Everything else is swallowed: punctuation or a partial-commit shortcut would otherwise
    -- commit a single choice in the middle of the sentence.
    return kAccepted
end

-- The menu while revising: the focused span's choices, each previewed in the whole sentence,
-- or the whole sentence alone.
local function revision_menu(st, seg)
    if not st.focus then
        local text = R.render(st)
        local cand = Candidate('mixed_revise', seg.start, seg._end, text, '改词')
        cand.preedit = text
        yield(cand)
        return
    end
    local f = st.focus
    -- RimeCommitComposition bypasses the key handler. Every row must therefore
    -- commit a complete sentence, even while the user is editing one word.
    if #st.list == 0 then
        local cand = Candidate('mixed_revise', seg.start, seg._end, R.render(st), '改词')
        cand.preedit = select(2, R.render(st, f.i, f.j, st.code))
        yield(cand)
        return
    end
    for _, text in ipairs(st.list) do
        local full, preview = R.render(st, f.i, f.j, text)
        local cand = Candidate('mixed_revise', seg.start, seg._end, full, '〔' .. text .. '〕')
        cand.preedit = preview
        yield(cand)
    end
end

-- Set by the translator when the host's reading of the whole input is needed. The host has
-- already made that sentence for the same key, so the filter reads it from the candidates
-- instead of asking the host to make it a second time.
-- Short inputs are cheap for the host to read, and there English words from other translators
-- compete for the first places in an order that cannot be rebuilt after merging.
local DEFER_MIN = 10

-- The mixed candidates for `input`; also sets what is offered for learning and the head part.
local function offer_for(env, ctx, input, start, stop, lines, lead, whole)
    local splits = {}
    for line in lines:gmatch('[^\n]+') do
        local near = tonumber(line:match('^[^\t]+')) <= lead + GAP
        local s = near and read_split(env, input, line, whole)
        if s then splits[#splits + 1] = s end
    end
    table.sort(splits, function(a, b) return a.score < b.score end)
    local best = splits[1]
    if not best then return end
    local primary = whole == nil or best.score < PRIMARY
    -- Rime ranks longer candidates first whatever their quality, so a fallback would take the
    -- first place whenever the host can only read part of the input.
    if not primary and not whole then return end
    local offer = { typed = ctx.input, primary = primary, best }
    if primary then
        offer[#offer + 1] = splits[2]
        if best.other then offer[#offer + 1] = { text = best.other, words = best.words, parts = best.other_parts } end
    end
    env.offer = offer
    offer.start = start
    local state = session_of(ctx)
    if state then state.offer = offer end
    local before = text_before(ctx, start)
    if state and best.head_end and best.head_end < #input then
        state.head = { typed = ctx.input, start = start, stop = start + best.head_end,
                  text = gap(before, best.head) .. best.head }
    end
    local out = {}
    for i, o in ipairs(offer) do
        local cand = Candidate('mixed_input', start, stop, gap(before, o.text) .. o.text, '')
        cand.quality = (primary and i == 1) and 0.5 or -1
        out[i] = cand
    end
    return out
end

function M.func(input, seg, env)
    local ctx = env.engine.context
    local state = session_of(ctx)
    if state then state.pending, state.offer = nil, nil end
    env.offer = nil
    if editing(ctx) then
        yield(Candidate('mixed_revise', seg.start, seg._end, '', ''))
        return
    end
    if not env.split or not env.zh or ctx:get_option('ascii_mode') or ctx:get_option('mixed_input_off')
       or (env.has_english_switch and not ctx:get_option('english')) then
        if state then state.head = nil end
        return
    end
    -- Moving the caret queries a shorter segment. Keep the existing partial choice then.
    if seg._end ~= #ctx.input or not seg:has_tag('abc') then return end
    if state then state.head = nil end
    refresh_cache(env, input)
    local lines = env.split(input)
    if not lines then return end
    local lead = tonumber(lines:match('^[^\t]+'))
    local whole = nil -- not asked; false means the host cannot read all of it as pinyin
    if lead >= CERTAIN then
        if state and state.defer and env.cache[input] == nil and #input >= DEFER_MIN then
            state.pending = { env = env, typed = ctx.input, input = input, start = seg.start, stop = seg._end,
                        lines = lines, lead = lead }
            return
        end
        whole = convert(env, input)
    end
    for _, cand in ipairs(offer_for(env, ctx, input, seg.start, seg._end, lines, lead, whole) or {}) do
        yield(cand)
    end
end

local HOST_READING = { sentence = true, phrase = true, user_phrase = true }

-- Passes every candidate to `fn` in the order Rime would have merged them had the translator
-- yielded the pending mixed candidates itself: longer first, then higher quality, and the
-- mixed ones first on a tie. It runs as the first filter, so the qualities are still the ones
-- Rime merged by and the host's filters treat the mixed candidates as before.
local function with_pending(input, p, ctx, fn)
    if not p or p.typed ~= ctx.input then
        for cand in input:iter() do fn(cand) end
        return
    end
    local ahead, host = {}, nil
    for cand in input:iter() do
        ahead[#ahead + 1] = cand
        if cand._end < p.stop then break end
        if cand._end == p.stop then host = cand break end
    end
    local g = host and host:get_genuine()
    local whole
    if g and HOST_READING[g.type] then
        local phrase = g:to_phrase()
        whole = { text = g.text, weight = phrase and phrase.weight or -50 }
    else
        -- The first full reading is not the host's sentence, for example an English word.
        whole = convert(p.env, p.input)
    end
    local mine = offer_for(p.env, ctx, p.input, p.start, p.stop, p.lines, p.lead, whole) or {}
    local i, emit = 1, fn
    local function place(cand)
        while mine[i] and (cand._end < mine[i]._end
                           or (cand._end == mine[i]._end and cand.quality <= mine[i].quality)) do
            emit(mine[i])
            i = i + 1
        end
        emit(cand)
    end
    for _, cand in ipairs(ahead) do place(cand) end
    for cand in input:iter() do place(cand) end
    while mine[i] do
        emit(mine[i])
        i = i + 1
    end
end

-- Rime sorts partial candidates by length, which can bury the first part under dozens of
-- others. This filter puts it right after the candidates that cover everything.
M.F = {}
-- Older schemas register only F, so it also owns the per-context partial candidate.
function M.F.init(env)
    session_of(env.engine.context, true)
end
function M.F.fini(env)
    local s = session_of(env.engine.context)
    if s then sessions[s.id] = nil end
end
function M.F.func(input, env)
    local ctx = env.engine.context
    local state = session_of(ctx)
    local st = editing(ctx)
    local seg = st and ctx.composition:back()
    if seg and seg.start == 0 and seg._end == #ctx.input then return revision_menu(st, seg) end
    local shown = false
    for cand in input:iter() do
        local h = state and state.head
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
    local h = state and state.head
    if h and not shown and h.typed == ctx.input then
        yield(Candidate('mixed_input', h.start, h.stop, h.text, ''))
    end
end

-- Keep the early filter separate from the revision processor M.P. Older schemas
-- that only register F still use the synchronous translator.
M.D = {}
function M.D.init(env)
    local state = session_of(env.engine.context, true)
    state.defer = env.engine.schema.config:get_bool('mixed_input/defer') ~= false
end
function M.D.tags_match(seg, env)
    local state = session_of(env.engine.context)
    local p = state and state.pending
    return p ~= nil and seg.start == p.start and seg._end == p.stop
end
function M.D.func(input, env)
    local ctx = env.engine.context
    local state = session_of(ctx)
    local p = state and state.pending
    if state then state.pending = nil end
    with_pending(input, p, ctx, yield)
end

return M
