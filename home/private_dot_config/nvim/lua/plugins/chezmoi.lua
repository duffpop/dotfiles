-- Filetype detection for chezmoi source files: dot_zshrc -> zsh,
-- private_config under dot_ssh -> sshconfig, *.tmpl -> base type + Go
-- template highlighting.
return {
  {
    "alker0/chezmoi.vim",
    lazy = false,
    init = function()
      -- Required with lazy.nvim: removes the load-order constraint.
      vim.g["chezmoi#use_tmp_buffer"] = 1
      -- Ask `chezmoi source-path` for the source dir. That handles
      -- .chezmoiroot and repos outside ~/.local/share/chezmoi
      -- (~/dev/dotfiles here, ~/.config/coderv2/dotfiles on Coder).
      vim.g["chezmoi#use_external"] = 1
    end,
  },
  {
    -- Ghostty ships its own ftdetect/syntax for */ghostty/config (macOS only).
    dir = "/Applications/Ghostty.app/Contents/Resources/vim/vimfiles",
    name = "ghostty",
    lazy = false,
    cond = vim.fn.isdirectory("/Applications/Ghostty.app/Contents/Resources/vim/vimfiles") == 1,
  },
}
