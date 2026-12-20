-- R8-B: rebuild the revision menu in place when only the revision state changed.
--
-- While a sentence is being revised the input does not change on most keys (moving the focus,
-- paging, opening a cut). Asking the host to recompose then runs every segmentor and translator
-- on the whole input again, and the last filter throws that work away to show the revision rows.
-- Here the active segment keeps its range and tags and only gets a new menu holding the same rows
-- the last filter would yield, as librime's own Switcher does for its menu.
--
-- Used only when `mixed_input/revise_fast_menu: true`. The host recomposes as before whenever
-- the input, the caret or the segment may differ from the last host composition of this revision.
local M = {}

-- `rows(st, seg)` yields the revision candidates (mixed_split's revision_menu).
M.rows = nil

-- The host composed `input` while revising `st`: the segment it made is the one to reuse.
function M.composed(ctx, st)
    local seg = ctx.composition:back()
    st.fast_mark = seg and seg.start == 0 and seg._end == #ctx.input and ctx.caret_pos == #ctx.input
                   and ctx.input or nil
end

-- True when the menu was rebuilt in place; false means the caller must ask the host.
function M.rebuild(ctx, st)
    if not M.rows or st.fast_mark ~= ctx.input then return false end
    local seg = ctx.composition:back()
    if not seg or seg.start ~= 0 or seg._end ~= #ctx.input or ctx.caret_pos ~= #ctx.input then return false end
    if seg.status ~= 'kGuess' then return false end
    local menu = Menu()
    menu:add_translation(Translation(M.rows, st, seg))
    seg.menu = menu
    seg.selected_index = 0
    return true
end

return M
