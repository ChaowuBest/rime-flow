local M = {}
local decode
function M.init(env)
    if decode ~= nil then env.decode = decode; return end
    decode = false
    local root = rime_api.get_user_data_dir() .. '/mixed-input'
    if type(package.loadlib) ~= 'function' then return end
    local loader = package.loadlib(root .. '/rime_mixed_input.dll', 'luaopen_rime_mixed_input')
    if loader then decode = loader(root) or false end
    env.decode = decode
end
function M.func(input, seg, env)
    local ctx = env.engine.context
    if not env.decode or seg.start ~= 0 or input ~= ctx.input or not seg:has_tag('abc')
       or ctx:get_option('ascii_mode') or not ctx:get_option('english')
       or ctx:get_option('mixed_input_off') then return end
    local text = env.decode(input)
    if text then
        local candidate = Candidate('mixed_input', seg.start, seg._end, text, '')
        -- Above automatic pinyin sentences (0), below word corrections (1).
        candidate.quality = 0.5
        yield(candidate)
    end
end
return M
