project(
	'wayfire-rounded-corners',
    'c',
	'cpp',
	version: '0.1',
	license: 'MIT',
	meson_version: '>=0.51.0',
	default_options: [
		'cpp_std=c++17',
        'c_std=c11',
		'warning_level=2',
		'werror=false',
	],
)

wayfire = dependency('wayfire')
# Fedora trae Wayfire 0.10 (wlroots 0.19); Debian 14 lleva la 0.11 (wlroots 0.20), con otra API
wayfire_011 = wayfire.version().version_compare('>=0.11')
wlroots = dependency(wayfire_011 ? 'wlroots-0.20' : 'wlroots-0.19')
if wayfire_011
    add_project_arguments(['-DTITAN_WAYFIRE_011'], language: ['cpp', 'c'])
endif
wfconfig = dependency('wf-config')

add_project_arguments(['-DWLR_USE_UNSTABLE'], language: ['cpp', 'c'])
add_project_arguments(['-DWAYFIRE_PLUGIN'], language: ['cpp', 'c'])
add_project_link_arguments(['-rdynamic'], language:'cpp')

subdir('src')
subdir('metadata')

summary = [
	'',
	'----------------',
	'wayfire-plugins @0@'.format(meson.project_version()),
	'----------------',
	''
]
message('\n'.join(summary))