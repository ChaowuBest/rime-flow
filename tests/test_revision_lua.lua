-- Pure helpers of the local revision mode, run with a plain Lua 5.4 (no Rime host).
-- Usage: lua5.4 tests/test_revision_lua.lua lua/mixed_split.lua
local M = dofile(arg[1])
local R = M.revise
local failed = 0

local function eq(name, got, want)
    if got ~= want then
        failed = failed + 1
        io.stderr:write(('FAIL %s\n  got:  %s\n  want: %s\n'):format(name, tostring(got), tostring(want)))
    end
end

local function state(shown, input, list)
    local pieces = {}
    for i, p in ipairs(list) do pieces[i] = { a = p[1], b = p[2], code = input:sub(p[1] + 1, p[2]), text = p[3] } end
    local seps = assert(R.align(shown, pieces), 'align ' .. shown)
    return { input = input, pieces = pieces, seps = seps }
end

local INPUT = 'yongpythonxiegjiaobenbazhgeapiceyixia'
local SHOWN = '用 python 写个脚本吧这个 API 测一下'
local function sample()
    return state(SHOWN, INPUT, {
        { 0, 4, '用' }, { 4, 10, 'python' }, { 10, 14, '写个' }, { 14, 21, '脚本' }, { 21, 23, '吧' },
        { 23, 27, '这个' }, { 27, 30, 'api' }, { 30, 32, '测' }, { 32, 37, '一下' },
    })
end

-- Aligning keeps the spelling and the spaces the user saw.
local st = sample()
eq('align keeps case', st.pieces[7].text, 'API')
eq('align seps', table.concat(st.seps, '|'), '| | |||| | ||')
eq('render unchanged', (R.render(st)), SHOWN)
eq('align refuses missing piece', R.align(SHOWN, { { text = '整个' } }), nil)
eq('align refuses extra text', R.align(SHOWN .. '了', { { text = SHOWN } }), nil)

-- Only the focused span changes; brackets mark it in the preedit.
local plain, marked = R.render(st, 5, 5, '把')
eq('render swap', plain, '用 python 写个脚本把这个 API 测一下')
eq('render marked', marked, '用 python 写个脚本〔把〕这个 API 测一下')
eq('render empty keeps seps', (R.render(st, 7, 7, '')), '用 python 写个脚本吧这个  测一下')
eq('render english to chinese drops spaces', (R.render(st, 7, 7, '阿皮')), '用 python 写个脚本吧这个阿皮测一下')
eq('span', R.span(st, 6, 8), '这个 API 测')
eq('render mixed text gets spaces at its English edges', (R.render(st, 6, 6, 'zhe 个')), '用 python 写个脚本吧 zhe 个 API 测一下')
eq('render chinese edge stays tight', (R.render(st, 6, 6, '整个')), SHOWN:gsub('这个', '整个'))
local m = state('代码已经提交到买奶粉只', 'daimayijingtijiaodaomainfenzhi', {
    { 0, 5, '代码' }, { 5, 11, '已经' }, { 11, 17, '提交' }, { 17, 20, '到' }, { 20, 23, '买' },
    { 23, 27, '奶粉' }, { 27, 30, '只' } })
R.replace(m, 5, 7, 'main 分支')
eq('replace english-led span', (R.render(m)), '代码已经提交到 main 分支')
eq('replace keeps letters', m.input, 'daimayijingtijiaodaomainfenzhi')

-- Replacing with retyped letters shifts every later range and the input.
R.replace(st, 5, 5, '将', 'jiang')
eq('replace input', st.input, 'yongpythonxiegjiaobenjiangzhgeapiceyixia')
eq('replace range', st.pieces[5].b, 26)
eq('replace shifts later', st.pieces[6].a .. ':' .. st.pieces[9].b, '26:40')
eq('replace keeps rest', (R.render(st)), '用 python 写个脚本将这个 API 测一下')
eq('replace keeps later code', st.input:sub(st.pieces[6].a + 1, st.pieces[6].b), 'zhge')

-- Merging two pieces into one keeps their letters.
st = sample()
R.replace(st, 8, 9, '测一下')
eq('merge count', #st.pieces, 8)
eq('merge code', st.pieces[8].code, 'ceyixia')
eq('merge input unchanged', st.input, INPUT)

-- Letter search starts at the focus and wraps; letters may run into the next piece.
st = sample()
eq('find ba', R.find(st, 'ba', 1), 5)
eq('find wraps', R.find(st, 'yo', 3), 1)
eq('find across pieces', R.find(st, 'bazh', 1), 5)
eq('find none', R.find(st, 'qq', 1), nil)

-- Repeated words: the search moves on from the focus.
st = state('这个问题和这个办法', 'zhgewentihezhgebanfa', {
    { 0, 4, '这个' }, { 4, 9, '问题' }, { 9, 11, '和' }, { 11, 15, '这个' }, { 15, 20, '办法' } })
eq('find first repeat', R.find(st, 'zhge', 1), 1)
eq('find second repeat', R.find(st, 'zhge', 2), 4)
eq('swap second only', (R.render(st, 4, 4, '整个')), '这个问题和整个办法')

-- Snapshots are deep copies, so undo survives later replacements.
st = sample()
local snap = R.snapshot_pieces(st)
R.replace(st, 2, 2, 'Python')
eq('snapshot untouched', snap.pieces[2].text, 'python')
eq('snapshot input', snap.input, INPUT)

-- English word spans: one word fills the gap; several split only when lengths add up.
local spans = R.english_spans({ { a = 0, b = 4, text = '用' }, { en = true, text = 'python' },
    { a = 10, b = 14, text = '写个' } }, 14)
eq('lone english range', spans[2].a .. ':' .. spans[2].b, '4:10')
spans = R.english_spans({ { a = 0, b = 2, text = '在' }, { en = true, text = 'git' }, { en = true, text = 'hub' },
    { a = 8, b = 10, text = '上' } }, 10)
eq('two english split', #spans .. ' ' .. spans[3].a .. ':' .. spans[3].b, '4 5:8')
spans = R.english_spans({ { en = true, text = 'git' }, { en = true, text = 'hub' } }, 7)
eq('two english merged when lengths differ', #spans .. ' ' .. spans[1].text, '1 git hub')
-- Ranges reported by the splitter (`E:a:b:word`) are kept, even when spellings differ in length.
spans = R.english_spans({ { en = true, a = 0, b = 2, text = 'VS' }, { en = true, a = 2, b = 6, text = 'Code' },
    { a = 6, b = 8, text = '里' } }, 8)
eq('ranged english kept', #spans .. ' ' .. spans[1].b .. ' ' .. spans[2].a .. ':' .. spans[2].b
    .. ' ' .. tostring(spans[2].en), '3 2 2:6 true')
spans = R.english_spans({ { en = true, a = 0, b = 3, text = 'git' }, { en = true, text = 'hubb' } }, 7)
eq('unranged after ranged', #spans .. ' ' .. spans[2].a .. ':' .. spans[2].b .. ' ' .. spans[2].text, '2 3:7 hubb')

eq('ascii', R.ascii('API') and not R.ascii('吧'), true)

-- The two corrected English words share a single span. The alternate Chinese reading
-- still indexes the third original piece, not the third (nonexistent) mapped span.
local ctx = { input = 'githbba', get_property = function() return '' end, get_option = function() return false end }
local env = { engine = { context = ctx }, zh = {}, last = ctx.input,
              split = function() return '-20\t1\tE:git\tE:hub\tP:5:7\n' end,
              cache = { ba = { text = '吧', weight = 1, other = '把', other_weight = 0 } } }
local rows = {}
function Candidate(_, _, _, text) return { text = text } end
function yield(cand) rows[#rows + 1] = cand.text end
M.func(ctx.input, { start = 0, _end = #ctx.input, has_tag = function() return true end }, env)
eq('collapsed English before primary', env.offer[1].parts[2].text, '吧')
eq('collapsed English before alternate', env.offer[2].parts[2].text, '把')
eq('alternate still offered', rows[2], 'git hub 把')

if failed > 0 then
    io.stderr:write(failed .. ' failed\n')
    os.exit(1)
end
print('ok')
