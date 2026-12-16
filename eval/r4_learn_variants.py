"""Box settings of the round 4 learning variants, by name (see eval/r4_learn_history.py)."""

MEMORY, FILE = '  mixed_input/recent_file: false\n', '  mixed_input/recent_file: true\n'
CONFIRM, NO_CONFIRM = '  mixed_input/recent_confirm: true\n', '  mixed_input/recent_confirm: false\n'

VARIANTS = {
    # The plugin as it is: its English counts never touch a Chinese choice.
    'host': {},
    'noplugin': {'plugin_on': False},
    # The recent-choice layer (lua/mixed_recent.lua) next to the plugin. Every setting is spelled
    # out, so that a change of the layer's defaults cannot change a variant.
    'count3': {'recent': f'{MEMORY}{NO_CONFIRM}'},
    'streak3': {'recent': f'{MEMORY}{NO_CONFIRM}  mixed_input/recent_mode: streak\n'},
    'count2': {'recent': f'{MEMORY}{NO_CONFIRM}  mixed_input/recent_k: 2\n'},
    'count3-file': {'recent': f'{FILE}{NO_CONFIRM}'},
    # The defaults: K 3, the file, and space on the first row of a contested input counts.
    'count3c-file': {'recent': f'{FILE}{CONFIRM}'},
    'count2-file': {'recent': f'{FILE}{NO_CONFIRM}  mixed_input/recent_k: 2\n'},
    'streak3-file': {'recent': f'{FILE}{NO_CONFIRM}  mixed_input/recent_mode: streak\n'},
    # Registered but switched off, as every installed copy would be after integration.patch.
    'inert': {'recent': '  mixed_input/recent: false\n'},
    'count3-noplugin': {'plugin_on': False, 'recent': f'{FILE}{NO_CONFIRM}'},
    'count3c-noplugin': {'plugin_on': False, 'recent': f'{FILE}{CONFIRM}'},
}
