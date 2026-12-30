-- wezterm, dressed as an IRIX winterm to match the fvwm 4Dwm setup.
-- Pale slate background, black text, rose cursor and selection.
local wezterm = require 'wezterm'
local config = wezterm.config_builder()

config.colors = {
  foreground    = '#101418',
  background    = '#dfe4e8',
  cursor_bg     = '#8a3f33',
  cursor_fg     = '#ffffff',
  cursor_border = '#8a3f33',
  selection_bg  = '#d2aaa0',
  selection_fg  = '#000000',
  scrollbar_thumb = '#9fabb5',
  split         = '#6c7a84',
  ansi = {
    '#1c1c24', '#a8322a', '#3d7a34', '#8a6a10',
    '#2c4f8f', '#7b3f86', '#2a7480', '#9fabb5',
  },
  brights = {
    '#5c6873', '#c9503f', '#4f9a44', '#a8841c',
    '#4a6fb5', '#9a5aa6', '#3e93a0', '#f0f3f5',
  },
  tab_bar = {
    background = '#9fabb5',
    active_tab   = { bg_color = '#d2aaa0', fg_color = '#000000', italic = true },
    inactive_tab = { bg_color = '#b4c0c8', fg_color = '#1c1c24', italic = true },
    inactive_tab_hover = { bg_color = '#c7d2d9', fg_color = '#000000', italic = true },
    new_tab       = { bg_color = '#9fabb5', fg_color = '#1c1c24' },
    new_tab_hover = { bg_color = '#c7d2d9', fg_color = '#000000' },
  },
}

-- The CoW session names its theme in a file. FVWM has none and stays light.
local run = os.getenv 'INDIGO_RUN'
if run then
  local path = run .. '/theme'
  wezterm.add_to_config_reload_watch_list(path)
  local file = io.open(path)
  if file then
    if file:read '*l' == 'dark' then
      config.colors = {
        foreground    = '#d5dbe0',
        background    = '#1b2026',
        cursor_bg     = '#d2aaa0',
        cursor_fg     = '#000000',
        cursor_border = '#d2aaa0',
        selection_bg  = '#7d4f49',
        selection_fg  = '#ffffff',
        scrollbar_thumb = '#3f4852',
        split         = '#56616c',
        ansi = {
          '#2e353d', '#e07a6c', '#86bd7c', '#d0ae5c',
          '#7fa3dc', '#c08fcb', '#74b9c4', '#c3ccd3',
        },
        brights = {
          '#7b8894', '#f09a8c', '#a2d498', '#e6c878',
          '#a0bdec', '#d6abdf', '#93d0da', '#f0f3f5',
        },
        tab_bar = {
          background = '#242b36',
          active_tab   = { bg_color = '#7d4f49', fg_color = '#ffffff', italic = true },
          inactive_tab = { bg_color = '#2e353d', fg_color = '#aab4bd', italic = true },
          inactive_tab_hover = { bg_color = '#46505b', fg_color = '#ffffff', italic = true },
          new_tab       = { bg_color = '#242b36', fg_color = '#aab4bd' },
          new_tab_hover = { bg_color = '#46505b', fg_color = '#ffffff' },
        },
      }
    end
    file:close()
  end
end

config.font = wezterm.font_with_fallback { 'DejaVu Sans Mono' }
config.font_size = 10.5

-- fvwm draws the frame and title; keep wezterm's own chrome minimal.
config.hide_tab_bar_if_only_one_tab = true
config.use_fancy_tab_bar = false
config.window_padding = { left = 4, right = 4, top = 2, bottom = 2 }
config.initial_cols = 80
config.initial_rows = 24
config.audible_bell = 'Disabled'
config.visual_bell = { fade_in_duration_ms = 40, fade_out_duration_ms = 80 }
config.colors.visual_bell = config.colors.selection_bg
config.check_for_updates = false

return config
