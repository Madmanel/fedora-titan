project(
    'titan-decoration',
    'c',
    'cpp',
    version: '0.1',
    license: 'MIT',
    meson_version: '>=0.51.0',
    default_options: [
        'cpp_std=c++17',
        'c_std=c11',
        'buildtype=release',
        'b_ndebug=false',
        'warning_level=2',
        'werror=false',
    ],
)

wayfire = dependency('wayfire')
# Fedora trae Wayfire 0.10 (wlroots 0.19); Debian 14 lleva la 0.11 (wlroots 0.20), con otra API
wayfire_011 = wayfire.version().version_compare('>=0.11')
wlroots = dependency(wayfire_011 ? 'wlroots-0.20' : 'wlroots-0.19')
src = wayfire_011 ? 'src-0.11' : 'src'
wfconfig = dependency('wf-config')
cairo = dependency('cairo')
pango = dependency('pango')
pangocairo = dependency('pangocairo')

add_project_arguments(['-DWLR_USE_UNSTABLE', '-DWAYFIRE_PLUGIN'], language: ['cpp', 'c'])
add_project_link_arguments(['-rdynamic'], language: 'cpp')

# deco-theme.cpp incluye config.h, que solo existe dentro del árbol de Wayfire
configure_file(output: 'config.h', configuration: configuration_data())

shared_module('decoration',
    [src / 'decoration.cpp', src / 'deco-subsurface.cpp', src / 'deco-button.cpp',
     src / 'deco-layout.cpp', src / 'deco-theme.cpp'],
    include_directories: include_directories('.'),
    dependencies: [wayfire, wlroots, wfconfig, cairo, pango, pangocairo],
    install: true, install_dir: wayfire.get_variable(pkgconfig: 'plugindir'))
