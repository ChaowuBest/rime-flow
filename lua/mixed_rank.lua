-- Picks the best of the host's whole sentences with a small character model.
--
-- Rime scores a sentence by its words alone, so among sentences that read the same letters it
-- often prefers a string of common words that makes no sense. With `translator/max_sentences`
-- above 1 (librime 1.17 or later) it offers several; this layer scores them as text and keeps
-- the best ones, together with the sentences mixed_split made by repairing a mistyped key. It
-- only reorders composed sentences: an entry of a dictionary or of the user's own words that
-- covers the whole input stays where it is, and so does a mixed sentence with English in it.
--
-- Needs `mixed-input/sentence.model` and the native library; without them the order is Rime's.
local M = {}

-- A runtime option that stops the layer at once, without a redeploy.
local OFF = 'sentence_rank_off'
-- Rows looked at, sentences kept, and the share of Rime's own score, which carries the words
-- the user has taught it.
local SCAN, KEEP, HOST = 14, 3, 0.3
-- Taken off a repaired sentence, so that a near tie goes to the letters as typed.
local REPAIRED = 2
-- Text longer than this is left to the host, so that one key never waits for the model.
local MOST_BYTES = 90

local score

local function load()
    if score ~= nil then return score end
    score = false
    if type(package.loadlib) ~= 'function' then return score end
    local shared = rime_api.get_shared_data_dir() .. '/mixed-input'
    local own = rime_api.get_user_data_dir() .. '/mixed-input'
    local model
    for _, root in ipairs({ own, shared }) do
        local f = io.open(root .. '/sentence.model', 'rb')
        if f then f:close() model = root .. '/sentence.model' break end
    end
    if not model then return score end
    local paths
    if _VERSION == 'Lua 5.5' then
        paths = { own .. '/librime_mixed_input.so' }
    else
        paths = { own .. '/rime_mixed_input.dll', own .. '/librime_mixed_input.so', 'librime_mixed_input.so' }
    end
    for _, path in ipairs(paths) do
        local open = package.loadlib(path, 'luaopen_rime_mixed_rank')
        if open then
            score = open(model) or false
            if score then break end
        end
    end
    return score
end

-- 'typed' for a sentence the host composed, 'repaired' for a Chinese one from mixed_split.
local function kind(cand)
    if #cand.text > MOST_BYTES then return nil end
    if cand.type == 'mixed_input' then return not cand.text:find('%w') and 'repaired' or nil end
    return cand:get_genuine().type == 'sentence' and 'typed' or nil
end

-- The given rows best first, or nil to leave the order alone.
local function ranked(rows, slots, kinds)
    local texts, order, host = {}, {}, nil
    for i, at in ipairs(slots) do
        local cand = rows[at]
        texts[i] = cand.text
        local phrase = kinds[at] == 'typed' and cand:get_genuine():to_phrase()
        local weight = phrase and phrase.weight
        if weight then host = math.max(host or weight, weight) end
        order[i] = { cand = cand, at = i, weight = weight }
    end
    local n, out = 0, score(table.concat(texts, '\n'))
    for line in (out or ''):gmatch('[^\n]+') do
        n = n + 1
        local o = order[n]
        if not o then return nil end
        -- Rime has no comparable score for a repaired sentence; it gets the best one here.
        o.value = tonumber(line) * utf8.len(o.cand.text) + HOST * (o.weight or host or 0)
                  - (o.weight and 0 or REPAIRED)
    end
    if n ~= #order then return nil end
    table.sort(order, function(a, b)
        if a.value ~= b.value then return a.value > b.value end
        return a.at < b.at
    end)
    return order
end

local function rerank(source, fn)
    local rows, kinds, slots, stop, more = {}, {}, {}, nil, nil
    local english = false
    for cand in source do
        -- Every sentence reads the same letters, and Rime lists longer candidates first.
        if #rows >= SCAN or (stop and cand._end ~= stop) then more = cand break end
        stop = stop or cand._end
        local n = #rows + 1
        rows[n] = cand
        local what = kind(cand)
        if n == 1 and not what then english = cand.type == 'mixed_input' end
        if english and what == 'repaired' then what = nil end
        kinds[n] = what
        if what then
            slots[#slots + 1] = n
        elseif #slots == 0 and cand.type ~= 'mixed_input' then
            break -- a whole word leads
        end
    end
    local order = #slots > 1 and ranked(rows, slots, kinds)
    local n = 0
    for i, cand in ipairs(rows) do
        if kinds[i] then
            n = n + 1
            if n <= KEEP then fn(order and order[n].cand or cand) end
        else
            fn(cand)
        end
    end
    if more then fn(more) end
    for cand in source do fn(cand) end
end

-- Wraps the first filter, so that no schema needs another entry.
function M.wrap(inner)
    local W = {}
    function W.init(env)
        if inner.init then inner.init(env) end
        local n = env.engine.schema.config:get_int('translator/max_sentences') or 1
        env.rank = n > 1 and load() and true or false
    end
    function W.fini(env)
        if inner.fini then inner.fini(env) end
    end
    local function wanted(seg, env)
        return not inner.tags_match or inner.tags_match(seg, env)
    end
    function W.tags_match(seg, env)
        return env.rank or wanted(seg, env)
    end
    function W.func(input, env)
        local ctx = env.engine.context
        if not env.rank or ctx:get_option(OFF) then return inner.func(input, env) end
        rerank(coroutine.wrap(function() inner.func(input, env) end), yield)
    end
    return W
end

return M
