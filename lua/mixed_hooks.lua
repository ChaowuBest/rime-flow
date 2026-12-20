-- A registered but missing filter empties the entire Rime menu. Keep the host usable
-- if mixed_split.lua was removed or rolled back before the schema was redeployed.
local ok, mod = pcall(require, 'mixed_split')
if not ok or type(mod) ~= 'table' then mod = {} end
-- The recent-choice layer is optional too; it stays inert unless mixed_input/recent is set.
local has_recent, recent = pcall(require, 'mixed_recent')
if not has_recent or type(recent) ~= 'table' then recent = nil end
local has_emoji, emoji = pcall(require, 'mixed_emoji')
if not has_emoji or type(emoji) ~= 'table' then emoji = nil end
local passthrough = { func = function(input)
    for cand in input:iter() do yield(cand) end
end }
return {
    P = mod.P or { func = function() return 2 end }, -- kNoop
    D = mod.D or passthrough,
    F = mod.F or passthrough,
    R = recent or passthrough,
    E = emoji or passthrough,
}
