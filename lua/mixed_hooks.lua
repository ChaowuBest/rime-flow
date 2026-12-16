-- A registered but missing filter empties the entire Rime menu. Keep the host usable
-- if mixed_split.lua was removed or rolled back before the schema was redeployed.
local ok, mod = pcall(require, 'mixed_split')
if not ok or type(mod) ~= 'table' then mod = {} end
local passthrough = { func = function(input)
    for cand in input:iter() do yield(cand) end
end }
return {
    P = mod.P or { func = function() return 2 end }, -- kNoop
    D = mod.D or passthrough,
    F = mod.F or passthrough,
}
