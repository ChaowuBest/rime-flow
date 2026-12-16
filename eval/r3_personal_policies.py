"""Candidate learning rules as patches on the `common` copy of lua/mixed_split.lua.

common   what the plugin does now: every accepted English word +1, every word of a refused
         first candidate -1, any non-zero sum moves the score by the full 2 points.
off      nothing is learned.
patient  common+patient of personal_common: a count of -1 has no effect, but it is stored, so
         the next accept only brings the word back to 0.
soft     a single refusal weighs half of a second one.
diff     only words that differ from the first candidate gain; accepting what was already first
         just clears a penalty.
place    a refusal counts only beside the same letters; a second place makes it general.
shown    a refusal counts only if the mixed sentence really was the first candidate. With the
         host's user dictionary on, a remembered Chinese phrase can stand above it.
rise     a mixed sentence with a word the user chose (sum above 0) may pass such a phrase.
"""
from r3_personal_common import ACCEPT, REJECT, patched, replace

BONUS = '    return math.max(-CAP, math.min(CAP, STEP * sum))\n'
SOFT = [(BONUS, '    if sum == -1 then return -STEP / 2 end\n' + BONUS)]
DIFF = [(ACCEPT, """    for i, o in ipairs(offer) do
        if plain(o.text) == text then
            local shown, new = {}, {}
            for _, w in ipairs(offer.primary and offer[1].words or {}) do shown[w:lower()] = true end
            for _, w in ipairs(o.words) do
                if not shown[w:lower()] or (learned[w:lower()] or 0) < 0 then new[#new + 1] = w end
            end
            return learn(new, 1)
        end
""")]


def place(near=4):
    """Refusals are kept in memory by word and up to `near` letters on each side, never on disk."""
    return [
        ('local function bonus(words)\n', f"""-- Refused word by neighbouring letters: refused[mark], and in how many places per word.
local refused, refused_size, places = {{}}, 0, {{}}
local NEAR, MARK_LIMIT = {near}, 500
function lab_reset() refused, refused_size, places = {{}}, 0, {{}} end
local function marks_of(parts, input)
    local out = {{}}
    local function letters(p) return not p and '' or p.en and p.text:lower() or input:sub(p.a + 1, p.b) end
    for i, p in ipairs(parts) do
        if p.en then
            out[#out + 1] = letters(parts[i - 1]):sub(-NEAR) .. '<' .. p.text:lower() .. '>' .. letters(parts[i + 1]):sub(1, NEAR)
        end
    end
    return out
end
local function refuse(o)
    for i, mark in ipairs(o.marks) do
        local word = o.words[i]:lower()
        if not refused[mark] and refused_size < MARK_LIMIT then
            refused[mark], refused_size, places[word] = true, refused_size + 1, (places[word] or 0) + 1
            if places[word] >= 2 then learn({{ word }}, -1) end
        end
    end
end
local function forgive(o)
    for i, mark in ipairs(o.marks) do
        local word = o.words[i]:lower()
        if refused[mark] then refused[mark], refused_size, places[word] = nil, refused_size - 1, places[word] - 1 end
    end
end

local function bonus(words, marks)
    for _, mark in ipairs(marks) do if refused[mark] then return -CAP end end
"""),
        ("    local score = W.bias + W.english * english", "    local marks = marks_of(parts, input)\n    local score = W.bias + W.english * english"),
        ('- fixes - bonus(words) --', '- fixes - bonus(words, marks) --'),
        ('local res = { score = score,', 'local res = { marks = marks, score = score,'),
        ('{ text = best.other, words = best.words,', '{ text = best.other, words = best.words, marks = best.marks,'),
        (REJECT, '    if offer.primary and cand._end == #offer.typed then refuse(offer[1]) end\n'),
        ('        if plain(o.text) == text then', '        if plain(o.text) == text then\n            forgive(o)'),
    ]


SHOWN = [(REJECT, """    local seg = ctx.composition:back()
    local top = seg and seg:get_candidate_at(0)
    if offer.primary and cand._end == #offer.typed and top and plain(top.text) == plain(offer[1].text) then
        learn(offer[1].words, -1)
    end
""")]
# Rime gives a phrase of the user dictionary a quality of 2.5 here, a mixed first candidate 0.5.
RISE = [('        cand.quality = (primary and i == 1) and 0.5 or -1\n',
         '        cand.quality = (primary and i == 1) and (bonus(o.words) > 0 and 3 or 0.5) or -1\n')]

POLICIES = {'off': ('off', []), 'common': ('common', []), 'patient': ('common+patient', []), 'soft': ('common', SOFT),
            'diff': ('common', DIFF), 'diff+soft': ('common', DIFF + SOFT), 'place': ('common', place()),
            'diff+place': ('common', DIFF + place()), 'place2': ('common', place(2)), 'place8': ('common', place(8)),
            'shown': ('common', SHOWN), 'rise': ('common', RISE), 'shown+rise': ('common', SHOWN + RISE)}


def patches(name):
    """(base policy, patches) for r3_personal_common.lab."""
    base, extra = POLICIES[name]
    replace(patched(base), extra)
    return base, extra
