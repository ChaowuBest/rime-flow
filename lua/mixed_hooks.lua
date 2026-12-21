-- A registered but missing filter empties the entire Rime menu. Keep the host usable
-- if mixed_split.lua was removed or rolled back before the schema was redeployed.
local ok, mod = pcall(require, 'mixed_split')
if not ok or type(mod) ~= 'table' then mod = {} end
-- The recent-choice layer is optional too; it stays inert unless mixed_input/recent is set.
local has_recent, recent = pcall(require, 'mixed_recent')
if not has_recent or type(recent) ~= 'table' then recent = nil end
local has_emoji, emoji = pcall(require, 'mixed_emoji')
if not has_emoji or type(emoji) ~= 'table' then emoji = nil end
-- Windows speech results shown in Rime's window (lua/mixed_voice.lua); inert elsewhere.
local has_voice, voice = pcall(require, 'mixed_voice')
if not has_voice or type(voice) ~= 'table' then voice = nil end
-- The sentence model (lua/mixed_rank.lua); inert without its model file.
local has_rank, rank = pcall(require, 'mixed_rank')
if not has_rank or type(rank) ~= 'table' then rank = nil end
local P = mod.P or { func = function() return 2 end } -- kNoop
if voice then P = voice.wrap(P) end
local passthrough = { func = function(input)
    for cand in input:iter() do yield(cand) end
end }
local D = mod.D or passthrough
if rank then D = rank.wrap(D) end
return {
    P = P,
    D = D,
    F = mod.F or passthrough,
    R = recent or passthrough,
    E = emoji or passthrough,
}
